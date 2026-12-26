"""Đợt 5: formulas read from Word are either right or flagged, never silently wrong."""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any

import pytest
from app.converters.docx_adapter import extract_docx_elements
from app.converters.omml import OmmlConvertResult, convert_omml_to_latex
from app.converters.segmenter import SegmentedQuestionDraft, segment_elements
from docx import Document
from docx.document import Document as DocxDocument
from docx.oxml import parse_xml
from docx.text.paragraph import Paragraph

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
