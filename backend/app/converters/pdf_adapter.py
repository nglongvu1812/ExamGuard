"""Pure-Python offline PDF adapter (pypdf BSD): 2-column reading order, raster & vector/OCR guards."""

from __future__ import annotations

import io
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pypdf
from app.converters.docx_adapter import (
    ContentBlock,
    ExtractedElement,
    ExtractedParagraph,
)
from app.converters.ingest import store_media_asset
from fastapi import HTTPException
from sqlalchemy.orm import Session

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
    r"\s*(?:(?:câu(?:\s+hỏi)?(?:\s+số)?|question|bài)\s*\d|[(\[]?[Aa]\s?[.):/\]]|\d{1,3}\s?[.):/](?!\s*[A-H]\b))",
    re.IGNORECASE,
)


@dataclass
class _TextSpan:
    x: float
    y: float
    text: str
    size: float = 10.0

    @property
    def end(self) -> float:
        # Real widths are not at hand; half the letter height per letter is close for the usual exam fonts.
        return self.x + len(self.text) * self.size * 0.5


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
        rows[-1].spans.append(_TextSpan(sp.x, sp.y, text, sp.size))
    for row in rows:
        row.spans.sort(key=lambda s: s.x)
    return rows


def _join_near(row: _Row, above: list[_TextSpan]) -> list[_TextSpan]:
    """The cells of a row: text with wide gaps between, or starting where an option or a cell above starts."""
    cells: list[_TextSpan] = []
    edges = [cell.x for cell in above[1:]]
    for sp in row.spans:
        new = _OPTION_START_RE.match(sp.text) or any(abs(sp.x - x) < 2 for x in edges)
        if cells and not new and sp.x - cells[-1].end <= 2.2 * sp.size:
            cells[-1].text += " " + sp.text
        else:
            cells.append(_TextSpan(sp.x, sp.y, sp.text, sp.size))
    return cells


def _lines_of(spans: list[_TextSpan]) -> list[str]:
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
        if len(above) > 1 and last_y - row.y < 1.8 * cells[0].size:
            for cell in cells:
                for i, home in enumerate(above):
                    room = above[i + 1].x - home.x if i + 1 < len(above) else home.x - above[i - 1].x
                    wrapped = side_by_side or home.end - home.x >= 0.6 * room
                    new = _OPTION_START_RE if side_by_side and i else _NEW_PART_RE
                    if abs(home.x - cell.x) < 3 and wrapped and not new.match(cell.text):
                        homes.append(home)
        if len(homes) == len(cells):
            for cell, home in zip(cells, homes, strict=True):
                home.text += " " + cell.text
        else:
            lines.append(cells)
        last_y = row.y
    return ["   ".join(cell.text for cell in cells) for cells in lines]


def _order_page_lines_reading_order(spans: list[_TextSpan], page_width: float) -> tuple[list[str], bool]:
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
            lines: list[str] = []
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

    page_spans: list[list[_TextSpan]] = []
    for page in reader.pages:
        spans: list[_TextSpan] = []

        def _make_visitor(target_spans: list[_TextSpan]) -> Any:
            def _visitor(text: Any, cm: Any, tm: Any, _fd: Any, size: Any) -> None:
                txt = str(text or "")
                if not txt.strip():
                    return
                x, y = _matrix_transform(list(cm), list(tm))
                height = abs(float(size or 0) * float(tm[3] or 1) * float(cm[3] or 1))
                target_spans.append(_TextSpan(x, y, txt, height if 4 <= height <= 40 else 10.0))

            return _visitor

        try:
            page.extract_text(visitor_text=_make_visitor(spans))
        except Exception:
            fallback_txt = page.extract_text() or ""
            for line_i, ln in enumerate(fallback_txt.splitlines()):
                if ln.strip():
                    spans.append(_TextSpan(x=50.0, y=800.0 - line_i * 14.0, text=ln))
        page_spans.append(spans)
    running_lines = _drop_running_lines(page_spans)

    for page_num, (page, spans) in enumerate(zip(reader.pages, page_spans, strict=True), start=1):
        box = page.mediabox
        page_width = float(box.width) if box and float(box.width) > 0 else 595.0
        ordered_lines, is_two_col = _order_page_lines_reading_order(spans, page_width)
        if is_two_col:
            two_col_pages.append(page_num)

        has_vector = _has_vector_diagrams(page)
        if has_vector:
            vector_pages.append(page_num)

        total_chars = sum(len(ln) for ln in ordered_lines)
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

        for ln in ordered_lines:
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
        "extracted_images": extracted_image_count,
        "running_lines": list(dict.fromkeys(running_lines)),
    }
    return elements, diagnostics
