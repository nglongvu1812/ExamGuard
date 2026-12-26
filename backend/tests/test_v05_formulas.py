"""Đợt 5: formulas read from Word are either right or flagged, never silently wrong."""

from __future__ import annotations

import pytest
from app.converters.omml import OmmlConvertResult, convert_omml_to_latex
from docx.oxml import parse_xml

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
