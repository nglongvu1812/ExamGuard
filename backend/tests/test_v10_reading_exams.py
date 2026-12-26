"""v1.0: the layouts of real national-exam papers. Every exam here is made up."""

from __future__ import annotations

import io
from pathlib import Path

from app.converters.pdf_adapter import extract_pdf_elements
from app.services.export_service import ensure_pdf_fonts
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session


def test_pdf_words_written_in_pieces_are_put_together(tmp_path: Path) -> None:
    """Word writes "Chọn đáp án" as "Ch" "ọ" "n đáp án" when the font of the exam lacks a letter."""
    regular, bold = ensure_pdf_fonts()
    out = io.BytesIO()
    page = canvas.Canvas(out)
    for row, pieces in enumerate((["Ch", "ọ", "n k", "ế", "t qu", "ả", " đúng"], ["S", "ố", " m", "ộ", "t"])):
        x = 60.0
        for n, piece in enumerate(pieces):
            font = bold if n % 2 else regular
            width = pdfmetrics.stringWidth(piece, font, 12)
            page.setFont(font, 12)
            # A space at the edge of a piece is left out of the file and shows only as a gap.
            shift = pdfmetrics.stringWidth(" ", font, 12) if piece.startswith(" ") else 0
            page.drawString(x + shift, 760 - 30 * row, piece.strip())
            x += width
    page.save()
    with Session() as db:
        elements, _ = extract_pdf_elements(out.getvalue(), db=db, assets_dir=tmp_path)
    assert [e.paragraph.plain_text for e in elements if e.paragraph] == ["Chọn kết quả đúng", "Số một"]
