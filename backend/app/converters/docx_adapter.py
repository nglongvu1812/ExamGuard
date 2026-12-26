"""DOCX OOXML adapter extracting ordered ContentNodes (text, math, images, tables, formatting clues)."""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.converters.chart_image import render_chart_png
from app.converters.ingest import store_media_asset
from app.converters.mathtype import read_mathtype
from app.converters.omml import ACCENTED_LETTERS, convert_omml_to_latex, escape_math
from app.converters.symbol_font import read_symbol
from app.converters.word_numbering import WordNumbering, read_word_numbering
from lxml import etree
from sqlalchemy.orm import Session

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
V_NS = "urn:schemas-microsoft-com:vml"
O_NS = "urn:schemas-microsoft-com:office:office"
C_NS = "http://schemas.openxmlformats.org/drawingml/2006/chart"
VML_SHAPES = {"shape", "line", "rect", "roundrect", "oval", "polyline", "curve", "arc"}

SAFE_XML_PARSER = etree.XMLParser(
    resolve_entities=False,
    no_network=True,
    dtd_validation=False,
    load_dtd=False,
)


@dataclass
class RunStyleClue:
    bold: bool = False
    underline: bool = False
    highlight: bool = False
    colored: bool = False
    italic: bool = False
    script: str = ""  # "sub" | "sup" | ""


@dataclass
class ContentBlock:
    type: str  # "text" | "math" | "image" | "table"
    data: dict[str, Any]
    # For letters turned into a formula: what was typed, and how it reads as plain text.
    typed: str = ""
    plain: str = ""


@dataclass
class _Letters:
    """Neighbouring letters with the same position and slant."""

    text: str
    script: str
    italic: bool


@dataclass
class ExtractedParagraph:
    index: int
    source_anchor: str
    blocks: list[ContentBlock] = field(default_factory=list)
    plain_text: str = ""
    style_clues: list[tuple[str, RunStyleClue]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class ExtractedTable:
    index: int
    source_anchor: str
    rows: list[list[ExtractedParagraph]]


@dataclass
class ExtractedElement:
    kind: str  # "paragraph" | "table"
    paragraph: ExtractedParagraph | None = None
    table: ExtractedTable | None = None


def _local(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _read_relationships(zf: zipfile.ZipFile) -> dict[str, tuple[str, str]]:
    rels: dict[str, tuple[str, str]] = {}
    if "word/_rels/document.xml.rels" not in zf.namelist():
        return rels
    xml_bytes = zf.read("word/_rels/document.xml.rels")
    root = etree.fromstring(xml_bytes, parser=SAFE_XML_PARSER)
    for rel in root:
        rid = rel.get("Id")
        target = rel.get("Target")
        mode = rel.get("TargetMode") or "Internal"
        if rid and target:
            rels[rid] = (target, mode)
    return rels


def _extract_run_style(r_el: etree._Element) -> RunStyleClue:
    rpr = r_el.find(f"{{{W_NS}}}rPr")
    if rpr is None:
        return RunStyleClue()

    def _is_on(tag_name: str) -> bool:
        el = rpr.find(f"{{{W_NS}}}{tag_name}")
        if el is None:
            return False
        val = el.get(f"{{{W_NS}}}val")
        return val not in {"0", "false", "none"}

    bold = _is_on("b")
    underline = _is_on("u")
    highlight = _is_on("highlight")
    color_el = rpr.find(f"{{{W_NS}}}color")
    colored = False
    if color_el is not None:
        cval = (color_el.get(f"{{{W_NS}}}val") or "").lower()
        if cval and cval not in {"auto", "000000", "000"}:
            colored = True
    vert = rpr.find(f"{{{W_NS}}}vertAlign")
    script = {"subscript": "sub", "superscript": "sup"}.get(
        "" if vert is None else (vert.get(f"{{{W_NS}}}val") or ""), ""
    )
    return RunStyleClue(
        bold=bold,
        underline=underline,
        highlight=highlight,
        colored=colored,
        italic=_is_on("i"),
        script=script,
    )


def _member_name(target: str) -> str:
    name = target.lstrip("/")
    return (name if name.startswith("word/") else f"word/{name}").replace("word/../", "")


def _read_formula_object(
    zf: zipfile.ZipFile, rels: dict[str, tuple[str, str]], node: etree._Element
) -> str | None:
    """LaTeX of a MathType object, None when it is something else or not understood."""
    ole = next(node.iter(f"{{{O_NS}}}OLEObject"), None)
    target, mode = rels.get("" if ole is None else (ole.get(f"{{{R_NS}}}id") or ""), ("", ""))
    member = _member_name(target)
    if mode != "Internal" or member not in zf.namelist():
        return None
    return read_mathtype(zf.read(member))


def _extract_image_from_rid(
    zf: zipfile.ZipFile,
    rels: dict[str, tuple[str, str]],
    rid: str,
    db: Session,
    assets_dir: Path,
) -> tuple[ContentBlock | None, str | None]:
    rel = rels.get(rid)
    if not rel:
        return None, "MISSING_IMAGE_RELATION"
    target, mode = rel
    if mode.lower() == "external" or target.lower().startswith(("http://", "https://")):
        return None, "EXTERNAL_IMAGE_BLOCKED"
    zip_member = _member_name(target)
    if zip_member not in zf.namelist():
        return None, "MISSING_IMAGE_BINARY"

    img_bytes = zf.read(zip_member)
    asset = store_media_asset(db, assets_dir=assets_dir, filename=zip_member, content=img_bytes)
    warn = "LEGACY_VECTOR_IMAGE" if asset.mime_type in {"image/x-wmf", "image/x-emf"} else None
    return ContentBlock(
        type="image",
        data={
            "asset_id": asset.id,
            "mime_type": asset.mime_type,
            "alt": Path(zip_member).name,
        },
    ), warn


_LETTER = f"[A-Za-z0-9{ACCENTED_LETTERS}]"
# What a raised or lowered letter hangs on: the end of the word before it, brackets included.
_BASE_RE = re.compile(rf"(?:{_LETTER}|[(\[]|\([^()\s]*\)|\[[^\[\]\s]*\])+$|[)\]]$")
_REST_RE = re.compile(rf"(?:{_LETTER}|[()\[\]])+")
_BRACKET_LABEL_RE = re.compile(r"\([A-E]\)(?=.)")
_LABEL_END_RE = re.compile(r"(?:^|\s)\(?[A-E][.)]$")
_SUP = str.maketrans("0123456789+-−=()n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁼⁽⁾ⁿ")
_SUB = str.maketrans("0123456789+-−=()n", "₀₁₂₃₄₅₆₇₈₉₊₋₋₌₍₎ₙ")


def _script_block(letters: list[_Letters]) -> tuple[ContentBlock, bool]:
    """'H', lowered '2', 'O' as one formula."""
    latex = "{}" if letters[0].script else ""
    plain = ""
    used: set[str] = set()
    guessed = False
    for part in letters:
        tex, guess = escape_math(part.text)
        guessed = guessed or guess
        upright = not part.italic and any(ch.isalpha() for ch in part.text)
        tex = rf"\mathrm{{{tex}}}" if upright else tex
        if not part.script:
            latex += tex if upright else f"{{{tex}}}"
            plain += part.text
            used.clear()
            continue
        if part.script in used:
            latex += "{}"
            used.clear()
        used.add(part.script)
        mark, table = ("_", _SUB) if part.script == "sub" else ("^", _SUP)
        latex += f"{mark}{{{tex}}}"
        small = part.text.translate(table)
        plain += small if all(a != b for a, b in zip(small, part.text, strict=True)) else f"{mark}({part.text})"
    typed = "".join(part.text for part in letters)
    return ContentBlock(type="math", data={"latex": latex, "tight": True}, typed=typed, plain=plain), guessed


def _join_letters(items: list[ContentBlock | _Letters]) -> tuple[list[ContentBlock], bool]:
    """Plain letters become text blocks; words with raised or lowered letters become formulas."""
    blocks: list[ContentBlock] = []
    guessed = False
    i = 0
    while i < len(items):
        item = items[i]
        if isinstance(item, ContentBlock):
            blocks.append(item)
            i += 1
            continue
        if not item.script:
            if blocks and blocks[-1].type == "text":
                blocks[-1].data["text"] += item.text
            else:
                blocks.append(ContentBlock(type="text", data={"text": item.text}))
            i += 1
            continue

        word: list[_Letters] = []
        before = items[i - 1] if i else None
        if isinstance(before, _Letters) and not before.script and blocks and blocks[-1].type == "text":
            m = _BASE_RE.search(before.text)
            if m:
                base = m.group()
                if _BRACKET_LABEL_RE.match(base) and before.text[: m.start()].strip() == "":
                    base = base[3:]
                word.append(_Letters(base, "", before.italic))
                blocks[-1].data["text"] = blocks[-1].data["text"][: -len(base)]
                if not blocks[-1].data["text"]:
                    blocks.pop()
        while i < len(items):
            part = items[i]
            if not isinstance(part, _Letters):
                break
            if not part.script:
                rest = _REST_RE.match(part.text)
                if rest is None:
                    break
                word.append(_Letters(rest.group(), "", part.italic))
                if rest.end() < len(part.text):
                    items[i] = _Letters(part.text[rest.end() :], "", part.italic)
                    break
            else:
                word.append(part)
            i += 1
        block, guess = _script_block(word)
        blocks.append(block)
        guessed = guessed or guess
    return blocks, guessed


def _plain_text(blocks: list[ContentBlock]) -> str:
    out = ""
    for block in blocks:
        if block.type == "text":
            out += block.data["text"]
        elif block.plain:
            # Keep "A." readable as a label when a formula touches it.
            out += (" " if _LABEL_END_RE.search(out) else "") + block.plain
        elif block.data.get("latex"):
            out += f" {block.data['latex']} "
    return out.strip()


def _extract_paragraph(
    p_el: etree._Element,
    *,
    anchor: str,
    index: int,
    zf: zipfile.ZipFile,
    rels: dict[str, tuple[str, str]],
    db: Session,
    assets_dir: Path,
    numbering: WordNumbering,
) -> ExtractedParagraph:
    items: list[ContentBlock | _Letters] = []
    style_clues: list[tuple[str, RunStyleClue]] = []
    warnings: list[str] = []

    def add_text(txt: str, clue: RunStyleClue) -> None:
        if not txt:
            return
        style_clues.append((txt, clue))
        core = txt.strip()
        lead = len(txt) - len(txt.lstrip())
        parts = [(txt, "")]
        if clue.script and core:
            # A raised space is only a space.
            parts = [(txt[:lead], ""), (core, clue.script), (txt[lead + len(core) :], "")]
        for part, script in parts:
            if not part:
                continue
            last = items[-1] if items else None
            if isinstance(last, _Letters) and (last.script, last.italic) == (script, clue.italic):
                last.text += part
            else:
                items.append(_Letters(part, script, clue.italic))

    def add_picture(rid: str | None) -> None:
        if not rid:
            return
        img_block, warn = _extract_image_from_rid(zf, rels, rid, db, assets_dir)
        if img_block:
            items.append(img_block)
        if warn:
            warnings.append(warn)

    def add_chart(rid: str | None) -> None:
        member = f"word/{rels.get(rid or '', ('', ''))[0]}".replace("word//word/", "word/")
        png = render_chart_png(zf.read(member)) if member in zf.namelist() else None
        if png is None:
            warnings.append("CHART_NOT_IMPORTED")
            return
        asset = store_media_asset(db, assets_dir=assets_dir, filename="chart.png", content=png)
        data = {"asset_id": asset.id, "mime_type": asset.mime_type, "alt": "Biểu đồ"}
        items.append(ContentBlock(type="image", data=data))
        warnings.append("CHART_REDRAWN")

    def add_drawing(node: etree._Element) -> None:
        # Lines, arrows and text boxes drawn in Word have no picture to take.
        if any(_local(el.tag) in {"wsp", "cxnSp", "relIds"} for el in node.iter("{*}*")):
            warnings.append("SHAPE_NOT_IMPORTED")
        for chart in node.iter(f"{{{C_NS}}}chart"):
            add_chart(chart.get(f"{{{R_NS}}}id"))
        # Handle both inline & anchored drawing blips + VML imagedata
        for blip in node.iter(f"{{{A_NS}}}blip"):
            add_picture(blip.get(f"{{{R_NS}}}embed") or blip.get(f"{{{R_NS}}}link"))
        for vimg in node.iter(f"{{{V_NS}}}imagedata"):
            add_picture(vimg.get(f"{{{R_NS}}}id"))

    def add_run(run: etree._Element) -> None:
        clue = _extract_run_style(run)
        fonts = run.find(f"{{{W_NS}}}rPr/{{{W_NS}}}rFonts")
        font = "" if fonts is None else (fonts.get(f"{{{W_NS}}}ascii") or "")
        for sub in run:
            sub_tag = _local(sub.tag)
            if sub_tag == "t":
                text, known = read_symbol(sub.text or "", font)
                add_text(text, clue)
                if not known:
                    warnings.append("SYMBOL_NOT_READ")
            elif sub_tag == "sym":
                code = sub.get(f"{{{W_NS}}}char") or ""
                char = chr(int(code, 16)) if re.fullmatch(r"[0-9A-Fa-f]{1,5}", code) else ""
                text, known = read_symbol(char, sub.get(f"{{{W_NS}}}font") or font)
                add_text(text if known else "", clue)
                if not known or not char:
                    warnings.append("SYMBOL_NOT_READ")
            elif sub_tag == "tab":
                add_text(" ", clue)
            elif sub_tag == "br":
                add_text("\n", clue)
            elif sub_tag == "noBreakHyphen":
                add_text("-", clue)
            elif sub_tag == "drawing":
                add_drawing(sub)
            elif sub_tag == "AlternateContent":
                # The same drawing twice, for new and for old versions of Word: take it once.
                choices = [part for part in sub if len(part)]
                if choices:
                    add_drawing(choices[0])
            elif sub_tag == "pict":
                add_drawing(sub)
                drawn = [el for el in sub.iter(f"{{{V_NS}}}*") if _local(el.tag) in VML_SHAPES]
                if any(el.get(f"{{{O_NS}}}hr") is None for el in drawn) and not list(
                    sub.iter(f"{{{V_NS}}}imagedata")
                ):
                    warnings.append("SHAPE_NOT_IMPORTED")
            elif sub_tag == "object":
                latex = _read_formula_object(zf, rels, sub)
                if latex is not None:
                    items.append(ContentBlock(type="math", data={"latex": latex}))
                else:
                    # At least the picture Word keeps of it.
                    add_drawing(sub)
                    warnings.append("MATH_FALLBACK_IMAGE")

    def walk(node: etree._Element) -> None:
        for child in node:
            tag = _local(child.tag)
            if tag == "r":
                add_run(child)
            elif tag in {"oMath", "oMathPara"}:
                res = convert_omml_to_latex(child)
                if res.parse_warning:
                    warnings.append("MATH_PARSE_WARNING")
                data = {"latex": res.latex, "omml_xml": res.omml_xml, "parse_warning": res.parse_warning}
                if tag == "oMathPara":
                    data["display"] = True
                items.append(ContentBlock(type="math", data=data))
            elif tag in {"hyperlink", "ins", "moveTo", "smartTag", "sdt", "sdtContent", "fldSimple"}:
                walk(child)

    number = numbering.label(p_el)
    if number:
        add_text(f"{number} ", RunStyleClue())
    walk(p_el)
    if number and len(items) == 1 and isinstance(items[0], _Letters) and items[0].text == f"{number} ":
        items.clear()  # an empty line of a list
        style_clues.clear()
    blocks, guessed = _join_letters(items)
    if guessed:
        warnings.append("MATH_PARSE_WARNING")
    return ExtractedParagraph(
        index=index,
        source_anchor=anchor,
        blocks=blocks,
        plain_text=_plain_text(blocks),
        style_clues=style_clues,
        warnings=list(dict.fromkeys(warnings)),
    )


def extract_docx_elements(
    content: bytes,
    *,
    db: Session,
    assets_dir: Path,
) -> list[ExtractedElement]:
    """Parse word/document.xml preserving exact paragraph and table order."""
    elements: list[ExtractedElement] = []
    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        rels = _read_relationships(zf)
        doc_xml = zf.read("word/document.xml")
        root = etree.fromstring(doc_xml, parser=SAFE_XML_PARSER)
        numbering = read_word_numbering(zf, SAFE_XML_PARSER)
        body = root.find(f"{{{W_NS}}}body")
        if body is None:
            return elements

        p_counter = 0
        t_counter = 0
        # A content control (cover page, form field) only wraps ordinary paragraphs and tables.
        wrapped = f"{{{W_NS}}}sdtContent"
        parts = [(child, child.find(wrapped)) for child in body]
        for child in [el for part, inner in parts for el in ([part] if inner is None else inner)]:
            tag = _local(child.tag)
            if tag == "p":
                para = _extract_paragraph(
                    child,
                    anchor=f"p:{p_counter}",
                    index=p_counter,
                    zf=zf,
                    rels=rels,
                    db=db,
                    assets_dir=assets_dir,
                    numbering=numbering,
                )
                elements.append(ExtractedElement(kind="paragraph", paragraph=para))
                p_counter += 1
            elif tag == "tbl":
                rows: list[list[ExtractedParagraph]] = []
                for r_idx, tr in enumerate(child.findall(f"{{{W_NS}}}tr")):
                    row_cells: list[ExtractedParagraph] = []
                    for c_idx, tc in enumerate(tr.findall(f"{{{W_NS}}}tc")):
                        cell_paras = [
                            _extract_paragraph(
                                p_el,
                                anchor=f"tbl:{t_counter}:r{r_idx}:c{c_idx}",
                                index=p_counter,
                                zf=zf,
                                rels=rels,
                                db=db,
                                assets_dir=assets_dir,
                                numbering=numbering,
                            )
                            for p_el in tc.findall(f"{{{W_NS}}}p")
                        ]
                        # Merge paragraphs in same cell cleanly preserving order
                        merged_blocks: list[ContentBlock] = []
                        merged_clues: list[tuple[str, RunStyleClue]] = []
                        merged_warnings: list[str] = []
                        merged_text: list[str] = []
                        for cp in cell_paras:
                            if merged_blocks and cp.blocks:
                                merged_blocks.append(ContentBlock(type="text", data={"text": "\n"}))
                                merged_clues.append(("\n", RunStyleClue()))
                            merged_blocks.extend(cp.blocks)
                            merged_clues.extend(cp.style_clues)
                            merged_warnings.extend(cp.warnings)
                            if cp.plain_text:
                                merged_text.append(cp.plain_text)
                        row_cells.append(
                            ExtractedParagraph(
                                index=p_counter,
                                source_anchor=f"tbl:{t_counter}:r{r_idx}:c{c_idx}",
                                blocks=merged_blocks,
                                plain_text="\n".join(merged_text).strip(),
                                style_clues=merged_clues,
                                warnings=list(dict.fromkeys(merged_warnings)),
                            )
                        )
                    rows.append(row_cells)
                elements.append(
                    ExtractedElement(
                        kind="table",
                        table=ExtractedTable(index=t_counter, source_anchor=f"tbl:{t_counter}", rows=rows),
                    )
                )
                t_counter += 1
    return elements
