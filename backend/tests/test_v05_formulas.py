"""Đợt 5: formulas read from Word are either right or flagged, never silently wrong."""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
from typing import Any

import pytest
from app.converters.chart_image import render_chart_png
from app.converters.docx_adapter import extract_docx_elements
from app.converters.omml import UNICODE_TO_LATEX, OmmlConvertResult, convert_omml_to_latex
from app.converters.segmenter import SegmentedQuestionDraft, segment_elements
from app.converters.typed_tex import split_typed_tex
from app.core.config import Settings
from app.main import create_app
from app.services.export_service import ensure_pdf_fonts, load_offline_pil_font
from app.services.latex_markup import latex_to_markup
from app.services.paper_service import _blocks_to_markup
from docx import Document
from docx.document import Document as DocxDocument
from docx.oxml import parse_xml
from docx.text.paragraph import Paragraph
from fastapi.testclient import TestClient
from PIL import Image
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph as PrintedParagraph

from conftest import teacher_token

M = 'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"'


def r(text: str, props: str = "") -> str:
    return f"<m:r>{props}<m:t>{text}</m:t></m:r>"


def omml(inner: str) -> OmmlConvertResult:
    return convert_omml_to_latex(parse_xml(f"<m:oMath {M}>{inner}</m:oMath>"))


def d(beg: str | None, end: str | None, inner: str) -> str:
    beg_el = "" if beg is None else f'<m:begChr m:val="{beg}"/>'
    end_el = "" if end is None else f'<m:endChr m:val="{end}"/>'
    return f"<m:d><m:dPr>{beg_el}{end_el}</m:dPr><m:e>{inner}</m:e></m:d>"


MATRIX = f"<m:m><m:mr><m:e>{r('1')}</m:e><m:e>{r('2')}</m:e></m:mr></m:m>"
SYSTEM = f"<m:eqArr><m:e>{r('x+y=1')}</m:e><m:e>{r('x-y=3')}</m:e></m:eqArr>"


@pytest.mark.parametrize(
    ("inner", "latex"),
    [
        # Word leaves m:chr out when the operator is an integral.
        (
            f"<m:nary><m:naryPr/><m:sub>{r('0')}</m:sub><m:sup>{r('1')}</m:sup><m:e>{r('xdx')}</m:e></m:nary>",
            r"\int_{0}^{1} xdx",
        ),
        (d("{", "", SYSTEM), r"\left\{\begin{aligned}&x+y=1\\&x-y=3\end{aligned}\right."),
        (d("[", "]", MATRIX), r"\left[\begin{matrix}1 & 2\end{matrix}\right]"),
        (d(None, None, MATRIX), r"\left(\begin{matrix}1 & 2\end{matrix}\right)"),
        (d("|", "|", r("x")), r"\left|x\right|"),
        (d("‖", "‖", r("x")), r"\left\|x\right\|"),
        (d("⌊", "⌋", r("x")), r"\left\lfloor x\right\rfloor "),
        (
            f"<m:sPre><m:sub>{r('92')}</m:sub><m:sup>{r('238')}</m:sup><m:e>{r('U')}</m:e></m:sPre>",
            "{}_{92}^{238}{U}",
        ),
        (f'<m:bar><m:barPr><m:pos m:val="top"/></m:barPr><m:e>{r("AB")}</m:e></m:bar>', r"\overline{AB}"),
        (f"<m:bar><m:e>{r('AB')}</m:e></m:bar>", r"\underline{AB}"),
        (
            f'<m:groupChr><m:groupChrPr><m:chr m:val="→"/></m:groupChrPr><m:e>{r("xt")}</m:e></m:groupChr>',
            r"\xrightarrow{xt}",
        ),
        (
            '<m:groupChr><m:groupChrPr><m:chr m:val="→"/><m:pos m:val="top"/></m:groupChrPr>'
            f"<m:e>{r('AB')}</m:e></m:groupChr>",
            r"\overrightarrow{AB}",
        ),
        (f"<m:groupChr><m:e>{r('a+b')}</m:e></m:groupChr>", r"\underbrace{a+b}"),
        (f"<m:limUpp><m:e>{r('→')}</m:e><m:lim>{r('xt')}</m:lim></m:limUpp>", r"\xrightarrow{xt}"),
        (f"<m:limLow><m:e>{r('max')}</m:e><m:lim>{r('x')}</m:lim></m:limLow>", r"\max\limits_{x}"),
        (f"<m:limLow><m:e>{r('A')}</m:e><m:lim>{r('x')}</m:lim></m:limLow>", r"\underset{x}{A}"),
        (
            f"<m:func><m:fName><m:sSub><m:e>{r('log')}</m:e><m:sub>{r('2')}</m:sub></m:sSub></m:fName>"
            f"<m:e>{r('x')}</m:e></m:func>",
            r"{\log }_{2} x",
        ),
        (f"<m:func><m:fName>{r('arcsin')}</m:fName><m:e>{r('x')}</m:e></m:func>", r"\arcsin x"),
        # C(n, k) must not gain a fraction bar.
        (
            d(None, None, '<m:f><m:fPr><m:type m:val="noBar"/></m:fPr>'
              f"<m:num>{r('n')}</m:num><m:den>{r('k')}</m:den></m:f>"),
            r"\left({{n}\atop{k}}\right)",
        ),
        (
            "<m:limLow><m:e><m:limUpp>"
            f"<m:e>{r('⇌')}</m:e><m:lim>{r('t°')}</m:lim></m:limUpp></m:e><m:lim>{r('xt')}</m:lim></m:limLow>",
            r"\xrightleftharpoons[{xt}]{t{}^\circ}",
        ),
        (f"<m:borderBox><m:e>{r('x')}</m:e></m:borderBox>", r"\boxed{x}"),
        (f"<m:box><m:e>{r('x')}</m:e></m:box>", "x"),
        (r("50% &amp; 3"), r"50\%\&3"),
        (r("30°"), r"30{}^\circ "),
        (f"<m:sSup><m:e>{r('30')}</m:e><m:sup>{r('°')}</m:sup></m:sSup>", r"{30}^{\circ }"),
        (r("điều kiện x&gt;0"), r"\text{điều kiện }x>0"),
        (r("x khi y"), r"x~khi~y"),
        (r("H", '<m:rPr><m:sty m:val="p"/></m:rPr>'), r"\mathrm{H}"),
        (r("nếu x", "<m:rPr><m:nor/></m:rPr>"), r"\text{nếu x}"),
        (
            f'<m:acc><m:accPr><m:chr m:val="&#x20D7;"/></m:accPr><m:e>{r("AB")}</m:e></m:acc>',
            r"\overrightarrow{AB}",
        ),
        (f'<m:acc><m:accPr><m:chr m:val="&#x20D7;"/></m:accPr><m:e>{r("a")}</m:e></m:acc>', r"\vec{a}"),
    ],
)
def test_word_formula_becomes_the_same_formula(inner: str, latex: str) -> None:
    result = omml(inner)
    assert result.latex == latex.strip()
    assert not result.parse_warning


@pytest.mark.parametrize(
    ("inner", "latex"),
    [
        (f"<m:somethingNew><m:e>{r('x')}</m:e></m:somethingNew>", "x"),
        # Typed on one line and never built up by Word: a reading, so the teacher has to look.
        (r("x^10+a_n"), "x^{10}+a_{n}"),
        (f'<m:acc><m:accPr><m:chr m:val="☂"/></m:accPr><m:e>{r("a")}</m:e></m:acc>', "{a}"),
        (f'<m:nary><m:naryPr><m:chr m:val="☂"/></m:naryPr><m:e>{r("a")}</m:e></m:nary>', "☂ a"),
    ],
)
def test_formula_read_by_guessing_is_flagged(inner: str, latex: str) -> None:
    result = omml(inner)
    assert result.latex == latex
    assert result.parse_warning


def segmented(doc: DocxDocument) -> list[SegmentedQuestionDraft]:
    buf = io.BytesIO()
    doc.save(buf)
    # No pictures in these files, so nothing reaches the database.
    return segment_elements(extract_docx_elements(buf.getvalue(), db=None, assets_dir=Path("/nonexistent")))  # type: ignore[arg-type]


def write(paragraph: Paragraph, text: str, *, underline: bool = False, italic: bool = False) -> None:
    """'H_2_O' puts 2 below the line, 'x^2^' above it, the way teachers format plain text in Word."""
    for i, part in enumerate(re.split(r"([_^][^_^]*[_^])", text)):
        run = paragraph.add_run(part.strip("_^") if i % 2 else part)
        run.underline = underline or None
        run.italic = italic or None
        if i % 2:
            setattr(run.font, "subscript" if part[0] == "_" else "superscript", True)


def shown(blocks: list[dict[str, Any]]) -> list[str]:
    return [b["text"] if b["type"] == "text" else f"<{b['latex']}>" for b in blocks]


@pytest.mark.parametrize(
    ("typed", "blocks"),
    [
        ("Dung dịch H_2_SO_4_ loãng", ["Dung dịch ", r"<\mathrm{H}_{2}\mathrm{SO}_{4}>", " loãng"]),
        ("ion SO_4_^2-^.", ["ion ", r"<\mathrm{SO}_{4}^{2-}>", "."]),
        ("Ca(OH)_2_ dư", [r"<\mathrm{Ca(OH)}_{2}>", " dư"]),
        ("[Cu(NH_3_)_4_]^2+^", [r"<\mathrm{[Cu(NH}_{3}{)}_{4}{]}^{2+}>"]),
        ("Hạt nhân ^238^_92_U bền", ["Hạt nhân ", r"<{}^{238}_{92}\mathrm{U}>", " bền"]),
        ("6,02.10^23^ hạt", ["6,02.", "<{10}^{23}>", " hạt"]),
        ("y=(x+1)^2^+3", ["y=", r"<\mathrm{(x+1)}^{2}>", "+3"]),
        ("x_1_^2^_3_", [r"<\mathrm{x}_{1}^{2}{}_{3}>"]),
    ],
)
def test_raised_and_lowered_letters_survive(typed: str, blocks: list[str]) -> None:
    doc = Document()
    write(doc.add_paragraph("Câu 1: "), typed)
    [question] = segmented(doc)
    assert shown(question.blocks) == blocks
    assert all(b.get("tight") for b in question.blocks if b["type"] == "math")


def test_italic_letters_stay_italic() -> None:
    doc = Document()
    write(doc.add_paragraph("Câu 1: "), "x^2^", italic=True)
    assert shown(segmented(doc)[0].blocks) == ["<{x}^{2}>"]


def test_options_on_one_line_keep_formulas_spaces_and_the_underlined_answer() -> None:
    doc = Document()
    doc.add_paragraph("Câu 1: Chất nào là oxit axit?")
    p = doc.add_paragraph()
    write(p, "A. H_2_O và nước\t")
    write(p, "B. CO_2_", underline=True)
    write(p, "\tC. Na_2_O\tD. 12")
    [question] = segmented(doc)
    assert [o.label for o in question.options] == ["A", "B", "C", "D"]
    assert shown(question.options[0].blocks) == [r"<\mathrm{H}_{2}\mathrm{O}>", " và nước"]
    assert shown(question.options[3].blocks) == ["12"]
    assert question.correct_option_ids == [question.options[1].option_id]


def test_a_label_touching_its_formula_is_still_a_label() -> None:
    doc = Document()
    doc.add_paragraph("Câu 1: Nước là")
    p = doc.add_paragraph()
    write(p, "A.H_2_O\tB.CO_2_")
    p = doc.add_paragraph("C.")
    p._p.append(parse_xml(f"<m:oMath {M}>{r('x')}</m:oMath>"))
    write(p, "\tD.O_2_")
    [question] = segmented(doc)
    assert [(o.label, shown(o.blocks)) for o in question.options] == [
        ("A", [r"<\mathrm{H}_{2}\mathrm{O}>"]),
        ("B", [r"<\mathrm{CO}_{2}>"]),
        ("C", ["<x>"]),
        ("D", [r"<\mathrm{O}_{2}>"]),
    ]


def test_the_original_text_shows_raised_letters_too() -> None:
    doc = Document()
    write(doc.add_paragraph("Câu 1: "), "H_2_O và x^ab^")
    assert segmented(doc)[0].raw_preview == "Câu 1: H₂O và x^(ab)"


def test_formula_alone_on_its_line_is_marked_and_tracked_insertions_are_read() -> None:
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    doc = Document()
    p = doc.add_paragraph("Câu 1: Cho ")
    p._p.append(parse_xml(f'<w:ins {w} w:id="1" w:author="gv"><w:r><w:t>hàm số</w:t></w:r></w:ins>'))
    doc.add_paragraph()._p.append(parse_xml(f"<m:oMathPara {M}><m:oMath>{r('y=x')}</m:oMath></m:oMathPara>"))
    [question] = segmented(doc)
    assert question.blocks[0]["text"] == "Cho hàm số"
    assert question.blocks[1]["display"] is True


def test_symbol_font_letters_are_read_and_unknown_ones_are_flagged() -> None:
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    doc = Document()
    p = doc.add_paragraph("Câu 1: góc ")
    p._p.append(parse_xml(f'<w:r {w}><w:sym w:font="Symbol" w:char="F061"/></w:r>'))
    p.add_run(" ")
    p._p.append(parse_xml(f'<w:r {w}><w:rPr><w:rFonts w:ascii="Symbol"/></w:rPr><w:t>\uf0a3\uf070</w:t></w:r>'))
    q = doc.add_paragraph("Câu 2: ")
    q._p.append(parse_xml(f'<w:r {w}><w:sym w:font="Wingdings" w:char="F04A"/><w:t>x</w:t></w:r>'))
    first, second = segmented(doc)
    assert shown(first.blocks) == ["góc α ≤π"]
    assert "SYMBOL_NOT_READ" not in first.warnings
    assert shown(second.blocks) == ["x"]
    assert "SYMBOL_NOT_READ" in second.warnings


C = (
    'xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" '
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
)
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
WPS = 'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"'
MC = 'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'
R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
V = 'xmlns:v="urn:schemas-microsoft-com:vml"'


def points(tag: str, values: list[str]) -> str:
    cache = "strCache" if tag == "cat" else "numCache"
    pts = "".join(f'<c:pt idx="{i}"><c:v>{v}</c:v></c:pt>' for i, v in enumerate(values))
    return f"<c:{tag}><c:{cache}><c:ptCount val=\"{len(values)}\"/>{pts}</c:{cache}></c:{tag}>"


def chart_xml(kind: str, inner: str) -> bytes:
    plot = f"<c:plotArea><c:{kind}>{inner}</c:{kind}></c:plotArea>"
    return f"<c:chartSpace {C}><c:chart>{plot}</c:chart></c:chartSpace>".encode()


def series(name: str, *parts: str) -> str:
    label = f'<c:tx><c:strRef><c:strCache><c:pt idx="0"><c:v>{name}</c:v></c:pt></c:strCache></c:strRef></c:tx>'
    return f"<c:ser>{label}{''.join(parts)}</c:ser>"


YEARS = points("cat", ["2010", "2015", "2020"])


@pytest.mark.parametrize(
    "xml",
    [
        chart_xml("barChart", series("Lúa", YEARS, points("val", ["40", "45.2", "-3"]))),
        chart_xml(
            "barChart",
            '<c:grouping val="percentStacked"/>'
            + series("Nam", YEARS, points("val", ["1", "2", "3"]))
            + series("Nữ", YEARS, points("val", ["3", "2", "1"])),
        ),
        chart_xml("lineChart", series("Dân số", YEARS, points("val", ["88", "92", "97"]))),
        chart_xml("pieChart", series("Cơ cấu", YEARS, points("val", ["50", "30", "20"]))),
        chart_xml("scatterChart", series("y", points("xVal", ["-2", "0", "2"]), points("yVal", ["4", "0", "4"]))),
    ],
)
def test_chart_is_drawn_from_its_numbers(xml: bytes) -> None:
    png = render_chart_png(xml)
    assert png is not None
    image = Image.open(io.BytesIO(png)).convert("RGB")
    assert image.width >= 800
    assert len(image.getcolors(maxcolors=1 << 20) or []) > 3


@pytest.mark.parametrize(
    "xml",
    [
        chart_xml("radarChart", series("a", YEARS, points("val", ["1", "2", "3"]))),
        chart_xml("barChart", '<c:barDir val="bar"/>' + series("a", YEARS, points("val", ["1", "2", "3"]))),
        chart_xml("barChart", ""),
        # Twenty columns with their values printed: the numbers would cover each other.
        chart_xml(
            "barChart",
            series(
                "a",
                '<c:dLbls><c:showVal val="1"/></c:dLbls>',
                points("cat", [str(i) for i in range(20)]),
                points("val", ["12345.6"] * 20),
            ),
        ),
        chart_xml("lineChart", series("a", YEARS, points("val", ["1", "nan", "3"]))),
        chart_xml("pieChart", series("a", YEARS, points("val", ["0", "0", "0"]))),
        b"<broken",
    ],
)
def test_chart_that_cannot_be_drawn_faithfully_is_refused(xml: bytes) -> None:
    assert render_chart_png(xml) is None


def png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (2, 2), "red").save(buf, "PNG")
    return buf.getvalue()


def import_question(tmp_path: Path, run_xml: str, parts: dict[str, bytes], rels: str) -> dict[str, Any]:
    rel_type = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    docx = io.BytesIO()
    with zipfile.ZipFile(docx, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        items = "".join(
            f'<Relationship Id="{i}" Type="{rel_type}/x" Target="{t}"/>'
            for i, t in (x.split("=") for x in rels.split())
        )
        zf.writestr("word/_rels/document.xml.rels", f"<Relationships>{items}</Relationships>")
        for name, data in parts.items():
            zf.writestr(name, data)
        zf.writestr(
            "word/document.xml",
            f"<w:document {W} {C} {WPS} {MC} {R} {V}><w:body><w:p><w:r><w:t>Câu 1: Xem hình</w:t></w:r>"
            f"{run_xml}</w:p></w:body></w:document>",
        )
    with TestClient(create_app(Settings(data_dir=tmp_path / "Data")), base_url="http://127.0.0.1") as client:
        res = client.post(
            "/api/v1/questions/import",
            files={"file": ("de.docx", docx.getvalue(), "application/octet-stream")},
            headers={"Authorization": f"Bearer {teacher_token(client)}"},
        )
    assert res.status_code == 201, res.text
    return dict(res.json()["drafts"][0])


def test_word_chart_becomes_a_picture_the_teacher_has_to_check(tmp_path: Path) -> None:
    chart = '<w:r><w:drawing><c:chart r:id="c1"/></w:drawing></w:r>'
    good = chart_xml("lineChart", series("a", YEARS, points("val", ["1", "2", "3"])))
    draft = import_question(tmp_path / "a", chart, {"word/charts/chart1.xml": good}, "c1=charts/chart1.xml")
    assert [b["type"] for b in draft["blocks"]] == ["text", "image"]
    assert "CHART_REDRAWN" in draft["warnings"]

    odd = chart_xml("radarChart", series("a", YEARS, points("val", ["1", "2", "3"])))
    draft = import_question(tmp_path / "b", chart, {"word/charts/chart1.xml": odd}, "c1=charts/chart1.xml")
    assert [b["type"] for b in draft["blocks"]] == ["text"]
    assert "CHART_NOT_IMPORTED" in draft["warnings"]


def test_drawn_shape_is_reported_and_its_picture_is_taken_once(tmp_path: Path) -> None:
    run = (
        '<w:r><mc:AlternateContent><mc:Choice Requires="wps">'
        '<w:drawing><wps:wsp/><a:blip r:embed="p1"/></w:drawing></mc:Choice>'
        '<mc:Fallback><w:pict><v:shape><v:imagedata r:id="p1"/></v:shape></w:pict></mc:Fallback>'
        "</mc:AlternateContent></w:r>"
    )
    draft = import_question(tmp_path, run, {"word/media/i.png": png_bytes()}, "p1=media/i.png")
    assert [b["type"] for b in draft["blocks"]] == ["text", "image"]
    assert "SHAPE_NOT_IMPORTED" in draft["warnings"]


def test_mathtype_picture_that_phones_cannot_show_is_reported(tmp_path: Path) -> None:
    run = '<w:r><w:object><v:shape><v:imagedata r:id="p1"/></v:shape></w:object></w:r>'
    draft = import_question(tmp_path, run, {"word/media/i.wmf": b"\xd7\xcd\xc6\x9a"}, "p1=media/i.wmf")
    assert {"MATH_FALLBACK_IMAGE", "LEGACY_VECTOR_IMAGE"} <= set(draft["warnings"])


def test_picture_font_has_every_vietnamese_letter() -> None:
    font = load_offline_pil_font(20)
    missing = bytes(font.getmask("\uffff"))
    letters = "ăâđêôơưảạằẳẵắặầẩẫấậẻẽẹềểễếệỉịỏọồổỗốộờởỡớợủụừửữứựỳỷỹỵ"
    assert [ch for ch in letters + letters.upper() if bytes(font.getmask(ch)) == missing] == []


@pytest.mark.parametrize(
    ("typed", "blocks"),
    [
        (r"Tính $\frac{1}{2}$ của x", ["Tính ", r"<\frac{1}{2}>", " của x"]),
        (r"Chất \(\ce{H2SO4}\).", ["Chất ", r"<\ce{H2SO4}>", "."]),
        ("Cho $x$ và $y=f(x)$", ["Cho ", "<x>", " và ", "<y=f(x)>"]),
        ("The book costs $5 and the pen $10.", ["The book costs $5 and the pen $10."]),
        ("I paid $5 for it, she paid $x_1", ["I paid $5 for it, she paid $x_1"]),
        (r"Giá 5\$", [r"Giá 5\$"]),
    ],
)
def test_typed_latex_becomes_a_formula_and_money_does_not(typed: str, blocks: list[str]) -> None:
    assert shown(split_typed_tex([{"type": "text", "text": typed}])) == blocks


def test_typed_latex_on_its_own_line() -> None:
    [block] = split_typed_tex([{"type": "text", "text": "$$x^2$$"}])
    assert block == {"type": "math", "latex": "x^2", "display": True}


def test_typed_latex_is_read_on_import_and_when_the_teacher_corrects_the_text(tmp_path: Path) -> None:
    doc = Document()
    doc.add_paragraph("Câu 1: Tính $x^2$")
    doc.add_paragraph(r"A. $\sqrt{2}$   B. 2   C. 3   D. 4")
    buf = io.BytesIO()
    doc.save(buf)
    with TestClient(create_app(Settings(data_dir=tmp_path / "Data")), base_url="http://127.0.0.1") as client:
        headers = {"Authorization": f"Bearer {teacher_token(client)}"}
        files = {"file": ("de.docx", buf.getvalue(), "application/octet-stream")}
        draft = client.post("/api/v1/questions/import", files=files, headers=headers).json()["drafts"][0]
        assert shown(draft["blocks"]) == ["Tính ", "<x^2>"]
        assert shown(draft["options"][0]["blocks"]) == [r"<\sqrt{2}>"]
        edited = client.patch(
            f"/api/v1/questions/drafts/{draft['id']}",
            json={"blocks": [{"type": "text", "text": "Tính $x^3$"}]},
            headers=headers,
        )
    assert edited.status_code == 200, edited.text
    assert shown(edited.json()["blocks"]) == ["Tính ", "<x^3>"]


@pytest.mark.parametrize(
    ("latex", "markup"),
    [
        (r"\mathrm{H}_{2}\mathrm{SO}_{4}", "H<sub>2</sub>SO<sub>4</sub>"),
        (r"\frac{x+1}{2}", "(x+1)/2"),
        (r"\frac{1}{2}x", "(1/2)x"),
        (r"2\frac{1}{2}", "2 1/2"),
        (r"a:\frac{b}{c}", "a:(b/c)"),
        (r"\ln\frac{a}{b}", "ln (a/b)"),
        (r"\sqrt{2}x", "(√2)x"),
        (r"x\sqrt[3]{2}", "x(<super>3</super>√2)"),
        (r"\left\{\begin{aligned}&x+y=1\\&x-y=3\end{aligned}\right.", "{x+y = 1; x−y = 3"),
        (r"\lim\limits_{x\to 2} f(x)", "lim<sub>x→2</sub> f(x)"),
        (r"30{}^\circ ", "30°"),
        (r"a<b", "a &lt; b"),
        (r"\text{điều kiện }x>0", "điều kiện x &gt; 0"),
        (
            r"\ce{SO4^2- + Ba^2+ ->[t^o] BaSO4 v}",
            "SO<sub>4</sub><super>2−</super> + Ba<super>2+</super> "
            "→<super>t<super>o</super></super> BaSO<sub>4</sub> ↓",
        ),
        (r"\unknown{<}", r"\unknown{&lt;}"),
        (r"\frac{1", r"\frac{1"),
        ("{" * 5000, "{" * 5000),
    ],
)
def test_formula_on_paper_keeps_its_meaning_on_one_line(latex: str, markup: str) -> None:
    assert latex_to_markup(latex) == markup


def test_every_formula_the_word_reader_writes_can_be_printed() -> None:
    style = ParagraphStyle("p", fontName=ensure_pdf_fonts()[0])
    marks = (test_word_formula_becomes_the_same_formula, test_formula_read_by_guessing_is_flagged)
    cases = [case for test in marks for case in test.pytestmark[0].args[1]]  # type: ignore[attr-defined]
    formulas = [getattr(case, "values", case)[1] for case in cases]
    for latex in formulas + [f"x{v}y" for v in UNICODE_TO_LATEX.values()]:
        markup = latex_to_markup(latex)
        assert "\\" not in markup or "backslash" in latex, latex
        PrintedParagraph(markup, style).wrap(400, 400)


def test_question_on_paper_joins_words_and_formulas() -> None:
    text, assets = _blocks_to_markup(
        [
            {"type": "text", "text": "Cho "},
            {"type": "math", "latex": r"\mathrm{H}_{2}", "tight": True},
            {"type": "text", "text": "O & <b>"},
            {"type": "math", "latex": "x"},
            {"type": "text", "text": "."},
            {"type": "image", "asset_id": "a1"},
        ]
    )
    assert text == "Cho H<sub>2</sub>O &amp; &lt;b&gt; x. [Xem hình minh họa]"
    assert assets == ["a1"]


@pytest.mark.parametrize(
    ("options", "answer"),
    [
        # Pronunciation questions underline a part of each word: that marks a sound, not the answer.
        (["A. h_ea_t   B. gr_ea_t   C. m_ea_t   D. s_ea_t"], None),
        (["A. h_ea_t", "B. gr_ea_t", "C. m_ea_t", "D. s_ea_t"], None),
        (["A. heat   B. gr_ea_t   C. meat   D. seat"], None),
        (["A. heat", "B. gr_ea_t", "C. meat", "D. seat"], None),
        (["A. heat   _B_. great   C. meat   D. seat"], "B"),
        (["A. heat   B. _great_   C. meat   D. seat"], "B"),
        (["A. heat", "_B. great_", "C. meat", "D. seat"], "B"),
        (["A. heat", "(_B_) great", "C. meat", "D. seat"], "B"),
    ],
)
def test_only_a_marked_label_or_whole_option_is_an_answer(options: list[str], answer: str | None) -> None:
    doc = Document()
    doc.add_paragraph("Câu 1: Chọn từ có phần gạch chân phát âm khác")
    for line in options:
        paragraph = doc.add_paragraph()
        for i, part in enumerate(line.split("_")):
            paragraph.add_run(part).underline = bool(i % 2) or None
    [draft] = segmented(doc)
    assert [o.label for o in draft.options] == ["A", "B", "C", "D"]
    chosen = [o.label for o in draft.options if o.option_id in draft.correct_option_ids]
    assert chosen == ([answer] if answer else [])
    assert ("ANSWER_NOT_FOUND" in draft.warnings) == (answer is None)
