"""Offline PDF adapter (pypdf BSD): 2-column reading order, scanned pages through scan_reader, vector guards."""

from __future__ import annotations

import io
import logging
import math
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import pypdf
from app.converters.docx_adapter import (
    ContentBlock,
    ExtractedElement,
    ExtractedParagraph,
)
from app.converters.ingest import store_media_asset
from app.converters.layout_atoms import SOLUTION_START_RE
from app.converters.scan_reader import FIRST_PICTURE, ScannedPage, read_scan, scan_engine
from fastapi import HTTPException
from PIL import Image
from pypdf.generic._font import Font
from sqlalchemy.orm import Session

log = logging.getLogger(__name__)

# About ten minutes on a slow computer. The pages after that are reported as not read.
MAX_SCANNED_PAGES = 60

# Regex matching PDF vector drawing operators in uncompressed page content streams
_VECTOR_DRAW_RE = re.compile(rb"(?:^|[\s\r\n])(?:-?\d+(?:\.\d+)?\s+){2,}(?:re|m|l|c)(?:$|[\s\r\n])")
# A new question, option or heading: never the rest of the line above.
_NEW_PART_RE = re.compile(
    r"\s*(?:(?:câu(?:\s+hỏi)?(?:\s+số)?|question|bài|phần|part)\s*[\dIVX]|[(\[]?(?:[A-Ha-h]|\d{1,3})\s?[.):/\]])",
    re.IGNORECASE,
)
_OPTION_START_RE = re.compile(r"\s*[*(\[]?[A-Ha-h]\s?[.):/\]]")
# What only a real second column has at its left edge: options side by side put B, C or D there.
_COLUMN_START_RE = re.compile(
    r"\s*(?:(?:câu(?:\s+hỏi)?(?:\s+số)?|question|bài)\s*\d|[(\[]?[Aa]\s?[.):/\]]|\d{1,3}\s?[.):/](?!\s*[A-H]\b|\d))",
    re.IGNORECASE,
)


@dataclass
class _TextSpan:
    x: float
    y: float
    text: str
    size: float = 10.0
    box: tuple[float, float, float, float] | None = None  # left, bottom, right, top; known on scanned pages only
    right: float | None = None  # where the last letter ends, when the font of the file says so

    @property
    def end(self) -> float:
        if self.box:
            return self.box[2]
        # Real widths are not at hand; half the letter height per letter is close for the usual exam fonts.
        return self.x + len(self.text) * self.size * 0.5

    def touches(self, other: _TextSpan) -> bool:
        """Nothing between them: one word written in two pieces."""
        return self.right is not None and -0.3 * self.size < other.x - self.right < 0.1 * self.size

    def add(self, other: _TextSpan, gap: str = " ") -> None:
        self.text += gap + other.text
        self.right = other.right
        if self.box and other.box:
            a, b = self.box, other.box
            self.box = (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


@dataclass
class _Row:
    y: float
    spans: list[_TextSpan]


def _matrix_transform(cm: list[float], tm: list[float]) -> tuple[float, float]:
    """Compute PDF user-space (x, y) from transformation matrices cm and tm."""
    tx = float(tm[4])
    ty = float(tm[5])
    x = float(cm[0]) * tx + float(cm[2]) * ty + float(cm[4])
    y = float(cm[1]) * tx + float(cm[3]) * ty + float(cm[5])
    return x, y


def _group_rows(spans: list[_TextSpan], y_tol: float = 3.5) -> list[_Row]:
    rows: list[_Row] = []
    for sp in sorted(spans, key=lambda s: (-round(s.y, 1), s.x)):
        text = sp.text.replace("\r", "").replace("\n", " ").strip()
        if not text:
            continue
        if not rows or abs(rows[-1].y - sp.y) > y_tol:
            rows.append(_Row(sp.y, []))
        rows[-1].spans.append(replace(sp, text=text))
    for row in rows:
        row.spans.sort(key=lambda s: s.x)
    return rows


def _join_near(row: _Row, above: list[_TextSpan]) -> list[_TextSpan]:
    """The cells of a row: text with wide gaps between, or starting where an option or a cell above starts."""
    cells: list[_TextSpan] = []
    edges = [cell.x for cell in above[1:]]
    for sp in row.spans:
        new = _OPTION_START_RE.match(sp.text) or any(abs(sp.x - x) < 2 for x in edges)
        if cells and cells[-1].touches(sp):
            cells[-1].add(sp, "")
        elif cells and not new and sp.x - cells[-1].end <= 2.2 * sp.size:
            cells[-1].add(sp)
        else:
            cells.append(replace(sp))
    return cells


def _runs_on(cell: _TextSpan, above: list[_TextSpan]) -> bool:
    """Options on one line, not in a table: what stands under the first one does not belong to it."""
    if SOLUTION_START_RE.match(cell.text):
        return True  # must never end up inside an option
    if abs(cell.x - above[0].x) > 3:
        return False
    if not _OPTION_START_RE.match(above[0].text) and any(_OPTION_START_RE.match(c.text) for c in above[1:]):
        return True
    if cell.box is None:
        return False  # widths are only estimates there, too rough for what follows
    word = len(cell.text.split()[0]) * cell.size * 0.5
    # The first cell had room for this word, so the line was not broken there.
    return above[0].end + word < above[1].x - 0.7 * cell.size


def _lines_of(spans: list[_TextSpan]) -> list[_TextSpan]:
    """Lines from top to bottom. Text that wraps inside a table cell stays with its own cell."""
    lines: list[list[_TextSpan]] = []
    last_y = 0.0
    for row in _group_rows(spans):
        above = lines[-1] if lines else []
        cells = _join_near(row, above)
        homes: list[_TextSpan] = []
        # Under options side by side, text in line with a later option can only belong to it.
        side_by_side = len(above) > 1 and all(_OPTION_START_RE.match(c.text) for c in above)
        side_by_side = side_by_side and cells[-1].x > above[0].x + 3
        runs_on = len(above) > 1 and len(cells) == 1 and _runs_on(cells[0], above)
        if len(above) > 1 and last_y - row.y < 1.8 * cells[0].size and not runs_on:
            for cell in cells:
                for i, home in enumerate(above):
                    room = above[i + 1].x - home.x if i + 1 < len(above) else home.x - above[i - 1].x
                    wrapped = side_by_side or home.end - home.x >= 0.6 * room
                    new = _OPTION_START_RE if side_by_side and i else _NEW_PART_RE
                    if abs(home.x - cell.x) < 3 and wrapped and not new.match(cell.text):
                        homes.append(home)
        if len(homes) == len(cells):
            for cell, home in zip(cells, homes, strict=True):
                home.add(cell)
        else:
            lines.append(cells)
        last_y = row.y
    joined: list[_TextSpan] = []
    for cells in lines:
        text = "   ".join(cell.text for cell in cells)
        for cell in cells[1:]:
            cells[0].add(cell)
        joined.append(_TextSpan(cells[0].x, cells[0].y, text, cells[0].size, cells[0].box))
    return joined


def _order_page_lines_reading_order(spans: list[_TextSpan], page_width: float) -> tuple[list[_TextSpan], bool]:
    """Lines in reading order: the left column before the right one when the page has two."""
    rows = _group_rows(spans)
    starts = Counter(round(sp.x) for row in rows for sp in row.spans if 0.4 < sp.x / page_width < 0.65)
    if starts:
        common = max(starts, key=lambda x: (starts[x - 1] + starts[x] + starts[x + 1], -x))
        # Table cells sit a little further in than the paragraphs of the same column.
        gutter = min(x for x in starts if common - 15 <= x <= common and (x == common or starts[x] >= 3))
        # A line running well past the start of the right column belongs to a page (or a title) of one column.
        crossing = [
            any(sp.x < gutter - 5 and sp.end > gutter + 0.15 * page_width for sp in row.spans) for row in rows
        ]
        right_rows = [[sp for sp in row.spans if sp.x >= gutter - 5] for row in rows]
        own_lines = sum(bool(r) and r[0].x - gutter < 16 for r in right_rows)
        starts_parts = any(_COLUMN_START_RE.match(r[0].text) for r in right_rows if r)
        if own_lines >= 5 and sum(crossing) <= 0.2 * len(rows) and starts_parts:
            lines: list[_TextSpan] = []
            band: list[_Row] = []
            for row, crosses in [*zip(rows, crossing, strict=True), (None, True)]:
                if row is not None and not crosses:
                    band.append(row)
                    continue
                every = [sp for r in band for sp in r.spans]
                lines += _lines_of([sp for sp in every if sp.x < gutter - 5])
                lines += _lines_of([sp for sp in every if sp.x >= gutter - 5])
                band = []
                if row is not None:
                    lines += _lines_of(row.spans)
            return lines, True
    return _lines_of(spans), False


def _drop_running_lines(pages: list[list[_TextSpan]]) -> list[str]:
    """Take out page numbers and titles repeated at the top or bottom of the pages; return what was taken."""
    dropped: list[str] = []
    for edge in (0, -1):
        rows = [_group_rows(spans) for spans in pages]
        texts = [" ".join(sp.text for sp in r[edge].spans) if len(r) > 3 else "" for r in rows]
        shapes = Counter(re.sub(r"\d+", "0", t) for t in texts if t and not _NEW_PART_RE.match(t))
        for spans, own, text in zip(pages, rows, texts, strict=True):
            count = shapes[re.sub(r"\d+", "0", text)] if text else 0
            if count >= 2 and count >= 0.6 * len(pages):
                y = own[edge].y
                spans[:] = [sp for sp in spans if abs(sp.y - y) > 3.5]
                dropped.append(text)
    return dropped


@dataclass
class _Page:
    page: pypdf.PageObject
    spans: list[_TextSpan] = field(default_factory=list)
    # name and matrix of every picture drawn on the page
    placed: list[tuple[str, list[float]]] = field(default_factory=list)
    hidden_text: bool = False  # put there by the scanner's own reader, often without Vietnamese
    scan: ScannedPage | None = None

    @property
    def size(self) -> tuple[float, float]:
        box = self.page.mediabox
        width, height = (float(box.width), float(box.height)) if box else (0.0, 0.0)
        return (width, height) if width > 0 and height > 0 else (595.0, 842.0)


def _letter_widths(font_resource: Any) -> dict[str, float]:
    """Width of every letter of a font, in parts of its size. Empty when the file does not say."""
    try:
        font = Font.from_font_resource(font_resource)
        named = font.encoding.values() if isinstance(font.encoding, dict) else ()
        letters = {**{c: c for c in named}, **{raw: letter for raw, letter in font.character_map.items()}}
        widths = font.character_widths
        return {c: widths[raw] / 1000 for raw, c in letters.items() if raw in widths}
    except Exception:
        return {}  # the spaces are estimated then, as for any file without widths


def _read_page(page: pypdf.PageObject) -> _Page:
    own = _Page(page)
    fonts: dict[int, dict[str, float]] = {}

    def on_text(text: Any, cm: Any, tm: Any, font: Any, size: Any) -> None:
        txt = str(text or "").replace("\r", "").replace("\n", "")
        if not txt.strip():
            return
        x, y = _matrix_transform(list(cm), list(tm))
        height = abs(float(size or 0) * float(tm[3] or 1) * float(cm[3] or 1))
        if id(font) not in fonts:
            fonts[id(font)] = _letter_widths(font)
        widths = fonts[id(font)]
        scale = abs(float(size or 0) * float(tm[0] or 1) * float(cm[0] or 1))
        known = bool(widths) and all(c in widths for c in txt)
        lead = len(txt) - len(txt.lstrip())
        if known:
            x += scale * sum(widths[c] for c in txt[:lead])
        right = x + scale * sum(widths[c] for c in txt.strip()) if known else None
        own.spans.append(_TextSpan(x, y, txt, height if 4 <= height <= 40 else 10.0, right=right))

    def on_operator(op: Any, args: Any, cm: Any, _tm: Any) -> None:
        if op == b"Do" and args:
            own.placed.append((str(args[0]), [float(v) for v in cm]))
        elif op == b"Tr" and args and int(args[0]) == 3:
            own.hidden_text = True

    try:
        page.extract_text(visitor_text=on_text, visitor_operand_before=on_operator)
    except Exception:
        own.spans.clear()
        for line_i, ln in enumerate((page.extract_text() or "").splitlines()):
            if ln.strip():
                own.spans.append(_TextSpan(x=50.0, y=800.0 - line_i * 14.0, text=ln))
    return own


def _is_scan(own: _Page) -> bool:
    """One picture covers most of the page and there is no text, or only the hidden text of a scanner."""
    if sum(len(sp.text.strip()) for sp in own.spans) >= 35 and not own.hidden_text:
        return False
    width, height = own.size
    return any(abs(m[0] * m[3] - m[1] * m[2]) >= 0.5 * width * height for _, m in own.placed)


def _read_scanned_page(engine: Any, own: _Page) -> ScannedPage | None:
    name, m = max(own.placed, key=lambda item: abs(item[1][0] * item[1][3] - item[1][1] * item[1][2]))
    picture = own.page.images[name].image
    if picture is None or picture.width < 600 or picture.height < 600:
        return None
    if m[0] * m[3] - m[1] * m[2] < 0:
        picture = picture.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        m = [m[0], m[1], -m[2], -m[3], *m[4:]]
    turn = round(math.degrees(math.atan2(m[1], m[0])) / 90) * 90 - own.page.rotation
    width, height = math.hypot(m[0], m[1]), math.hypot(m[2], m[3])
    if turn % 360:
        picture = picture.rotate(turn, expand=True)
        width, height = (height, width) if turn % 180 else (width, height)
    short = min(width, height)
    if not 400 < short < 900:
        width *= 595 / short  # a phone app wrote pixels as points; take the sheet for A4
    return read_scan(engine, picture, width)


def _read_scanned_pages(pages: list[_Page]) -> None:
    waiting = [own for own in pages if _is_scan(own)]
    if not waiting:
        return
    with scan_engine() as engine:
        for own in waiting[:MAX_SCANNED_PAGES] if engine else []:
            try:
                own.scan = _read_scanned_page(engine, own)
            except Exception:
                log.exception("A scanned page could not be read")
            if own.scan:
                own.spans = [
                    _TextSpan(s.x, s.y, s.text, s.size, (s.x, s.bottom, s.right, s.top)) for s in own.scan.spans
                ]


def _with_pictures(text: str, pictures: list[ContentBlock]) -> list[ContentBlock]:
    """Text in which a private character stands for a picture, as blocks."""
    blocks: list[ContentBlock] = []
    for part in re.split(f"([{chr(FIRST_PICTURE)}-{chr(FIRST_PICTURE + len(pictures))}])", text):
        if len(part) == 1 and 0 <= ord(part) - FIRST_PICTURE < len(pictures):
            blocks.append(pictures[ord(part) - FIRST_PICTURE])
        elif part:
            blocks.append(ContentBlock(type="text", data={"text": part}))
    return blocks


def _has_vector_diagrams(page: pypdf.PageObject) -> bool:
    try:
        raw_bytes = page._get_contents_as_bytes()  # noqa: SLF001
    except Exception:
        return False
    if not raw_bytes:
        return False
    matches = _VECTOR_DRAW_RE.findall(raw_bytes)
    # A couple lines could be headers/underlines; > 8 vector drawing primitives likely signals geometry/charts
    return len(matches) > 8


def extract_pdf_elements(
    content: bytes,
    *,
    db: Session,
    assets_dir: Path,
) -> tuple[list[ExtractedElement], dict[str, Any]]:
    """Extract ordered ExtractedElements and diagnostics metadata from PDF bytes."""
    try:
        reader = pypdf.PdfReader(io.BytesIO(content))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Tệp PDF bị hỏng hoặc không thể đọc.") from exc

    if reader.is_encrypted:
        try:
            res = reader.decrypt("")
            if not res:
                raise HTTPException(
                    status_code=400,
                    detail="Tệp PDF đang khóa mật khẩu; vui lòng bỏ mật khẩu trước khi nhập.",
                )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=400,
                detail="Tệp PDF được bảo vệ mật khẩu; không thể trích xuất.",
            ) from exc

    if len(reader.pages) == 0:
        raise HTTPException(status_code=400, detail="Tệp PDF không có trang nào.")

    elements: list[ExtractedElement] = []
    elem_idx = 0
    two_col_pages: list[int] = []
    vector_pages: list[int] = []
    low_text_pages: list[int] = []
    extracted_image_count = 0

    pages = [_read_page(page) for page in reader.pages]
    # Reading scans takes seconds a page. It comes before anything is stored, so that the database is not
    # locked meanwhile: a class may be sitting an exam.
    _read_scanned_pages(pages)
    running_lines = _drop_running_lines([own.spans for own in pages])
    scanned_pages: list[int] = []

    for page_num, own in enumerate(pages, start=1):
        page, scan = own.page, own.scan
        page_width = scan.width if scan else own.size[0]
        ordered_lines, is_two_col = _order_page_lines_reading_order(own.spans, page_width)
        if is_two_col:
            two_col_pages.append(page_num)

        if scan:
            scanned_pages.append(page_num)
            sheet = store_media_asset(db, assets_dir=assets_dir, filename=f"p{page_num}.jpg", content=scan.sheet)
            cuts = [
                ContentBlock(
                    type="image",
                    data={
                        "asset_id": store_media_asset(
                            db, assets_dir=assets_dir, filename=f"p{page_num}_{i}.png", content=cut
                        ).id,
                        "alt": f"Phần cắt từ bản quét trang {page_num}",
                    },
                )
                for i, cut in enumerate(scan.pictures, start=1)
            ]
            extracted_image_count += len(cuts)
            for line in ordered_lines:
                left, low, right, top = line.box or (0.0, 0.0, scan.width, scan.height)
                place = (left / scan.width, 1 - top / scan.height, right / scan.width, 1 - low / scan.height)
                blocks = _with_pictures(line.text, cuts)
                cut_out = ["SCAN_PICTURE"] if any(b.type == "image" for b in blocks) else []
                elem_idx += 1
                elements.append(
                    ExtractedElement(
                        kind="paragraph",
                        paragraph=ExtractedParagraph(
                            index=elem_idx,
                            source_anchor=f"pdf:page={page_num}:sheet={sheet.id}:box="
                            + ",".join(f"{min(1.0, max(0.0, v)):.4f}" for v in place),
                            blocks=blocks,
                            # A picture still counts as a cell, or the answers next to it would move up a column.
                            plain_text="".join(str(b.data.get("text", "[hình]")) for b in blocks),
                            warnings=["SCANNED_PAGE", *cut_out],
                        ),
                    )
                )
            continue

        has_vector = _has_vector_diagrams(page)
        if has_vector:
            vector_pages.append(page_num)

        total_chars = sum(len(ln.text) for ln in ordered_lines)
        page_images: list[ContentBlock] = []
        try:
            for img_i, img in enumerate(page.images, start=1):
                data = getattr(img, "data", b"")
                name = getattr(img, "name", f"pdf_p{page_num}_img{img_i}.png")
                if not data:
                    continue
                asset = store_media_asset(
                    db,
                    assets_dir=assets_dir,
                    filename=str(name),
                    content=bytes(data),
                )
                extracted_image_count += 1
                page_images.append(
                    ContentBlock(
                        type="image",
                        data={
                            "asset_id": asset.id,
                            "alt": f"Hình trích từ PDF trang {page_num}",
                            "source_anchor": f"page={page_num}:img={img_i}",
                        },
                    )
                )
        except Exception:
            page_images = []

        page_warnings: list[str] = []
        if has_vector:
            page_warnings.append("PDF_VECTOR_OR_COMPLEX_LAYOUT")
        if total_chars < 35 and (page_images or page_num >= 1):
            low_text_pages.append(page_num)
            page_warnings.append("PDF_LOW_TEXT_DENSITY_OCR_NEEDED")

        for ln in (line.text for line in ordered_lines):
            elem_idx += 1
            elements.append(
                ExtractedElement(
                    kind="paragraph",
                    paragraph=ExtractedParagraph(
                        index=elem_idx,
                        source_anchor=f"pdf:page={page_num}",
                        blocks=[ContentBlock(type="text", data={"text": ln})],
                        plain_text=ln,
                        warnings=list(page_warnings),
                    ),
                )
            )

        # Attach extracted raster images from this page into element stream so reviewer can see/re-place them
        for img_block in page_images:
            elem_idx += 1
            elements.append(
                ExtractedElement(
                    kind="paragraph",
                    paragraph=ExtractedParagraph(
                        index=elem_idx,
                        source_anchor=f"pdf:page={page_num}:media",
                        blocks=[img_block],
                        plain_text="",
                        warnings=list(page_warnings),
                    ),
                )
            )

    diagnostics = {
        "page_count": len(reader.pages),
        "two_column_pages": two_col_pages,
        "vector_diagram_pages": vector_pages,
        "low_text_pages": low_text_pages,
        "scanned_pages": scanned_pages,
        "extracted_images": extracted_image_count,
        "running_lines": list(dict.fromkeys(running_lines)),
    }
    return elements, diagnostics
