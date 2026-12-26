"""Write a made-up exam as a real Word or PDF file."""

from __future__ import annotations

import io
from xml.sax.saxutils import escape

from docx import Document
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import RGBColor
from exams import Exam, Para
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import BaseDocTemplate, Frame, PageTemplate, Paragraph, Table


def _fill(paragraph, para: Para) -> None:  # type: ignore[no-untyped-def]
    for piece in para.pieces:
        run = paragraph.add_run(piece.text)
        run.underline = True if piece.mark == "u" else None
        run.bold = True if piece.mark == "b" else None
        if piece.mark == "c":
            run.font.color.rgb = RGBColor(0xFF, 0, 0)


class _Lists:
    """Word lists whose numbers are not in the text."""

    def __init__(self, doc) -> None:  # type: ignore[no-untyped-def]
        self.part = doc.part.numbering_part.element
        self.ids: dict[str, int] = {}

    def use(self, paragraph, name: str, mark: str) -> None:  # type: ignore[no-untyped-def]
        if name not in self.ids:
            i = self.ids[name] = 500 + len(self.ids)
            fmt = "upperLetter" if "{L}" in mark else "lowerLetter" if "{l}" in mark else "decimal"
            text = mark.replace("{L}", "%1").replace("{l}", "%1").replace("{n}", "%1")
            abstract = parse_xml(
                f'<w:abstractNum {nsdecls("w")} w:abstractNumId="{i}"><w:lvl w:ilvl="0"><w:start w:val="1"/>'
                f'<w:numFmt w:val="{fmt}"/><w:lvlText w:val="{text}"/></w:lvl></w:abstractNum>'
            )
            self.part.insert(0, abstract)
            self.part.append(parse_xml(f'<w:num {nsdecls("w")} w:numId="{i}"><w:abstractNumId w:val="{i}"/></w:num>'))
        props = paragraph._p.get_or_add_pPr()
        num = OxmlElement("w:numPr")
        for tag, value in (("w:ilvl", 0), ("w:numId", self.ids[name])):
            el = OxmlElement(tag)
            el.set(qn("w:val"), str(value))
            num.append(el)
        props.append(num)


def to_docx(exam: Exam) -> bytes:
    doc = Document()
    lists = _Lists(doc)
    for item in exam.items:
        if isinstance(item, Para):
            paragraph = doc.add_paragraph()
            _fill(paragraph, item)
            if item.auto:
                lists.use(paragraph, *item.auto)
        else:
            table = doc.add_table(rows=len(item.rows), cols=len(item.rows[0]))
            for row, cells in zip(table.rows, item.rows, strict=True):
                for cell, para in zip(row.cells, cells, strict=True):
                    _fill(cell.paragraphs[0], para)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def to_pdf(exam: Exam, font: str) -> bytes:
    style = ParagraphStyle("p", fontName=font, fontSize=10, leading=14)

    small = ParagraphStyle("s", parent=style, fontSize=7, leading=10)

    def flow(para: Para, number: str = "", style: ParagraphStyle = style):  # type: ignore[no-untyped-def]
        markup = escape(number)
        for piece in para.pieces:
            text = escape(piece.text.replace("\t", "        "))
            markup += f"<u>{text}</u>" if piece.mark == "u" else f'<font color="red">{text}</font>' if piece.mark == "c" else text
        if "   " in markup and "\n" not in markup:
            # Paragraph would squeeze the gaps between options written on one line.
            markup = markup.replace("  ", "\u00a0 ")
        return Paragraph(markup.replace("\n", "<br/>"), style)

    counters: dict[str, int] = {}
    story = []
    for item in exam.items:
        if isinstance(item, Para):
            number = ""
            if item.auto:
                name, mark = item.auto
                counters[name] = counters.get(name, 0) + 1
                i = counters[name]
                number = mark.format(n=i, L="ABCDEFGH"[(i - 1) % 8], l="abcdefgh"[(i - 1) % 8]) + " "
            story.append(flow(item, number))
        else:
            total = (A4[0] - 90) / exam.columns - 10
            columns = len(item.rows[0])
            many = columns > 5  # an answer table, not options
            look = [("VALIGN", (0, 0), (-1, -1), "TOP"), *([("LEFTPADDING", (0, 0), (-1, -1), 1), ("RIGHTPADDING", (0, 0), (-1, -1), 1)] if many else [])]
            cells = [[flow(c, style=small if many else style) for c in row] for row in item.rows]
            story.append(Table(cells, colWidths=[total / columns] * columns, style=look))
    out = io.BytesIO()
    width, height = A4
    column = (width - 90) / exam.columns

    def decorate(canvas, doc) -> None:  # type: ignore[no-untyped-def]
        canvas.setFont(font, 9)
        if exam.header:
            canvas.drawString(45, height - 28, exam.header)
        if exam.footer:
            canvas.drawCentredString(width / 2, 22, exam.footer.replace("{p}", str(doc.page)))

    frames = [Frame(45 + i * column, 40, column - 6, height - 80, 2, 2, 2, 2) for i in range(exam.columns)]
    BaseDocTemplate(out, pagesize=A4, pageTemplates=[PageTemplate(frames=frames, onPage=decorate)]).build(story)
    return out.getvalue()
