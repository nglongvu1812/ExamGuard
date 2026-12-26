"""OOXML OMML (<m:oMath> / <m:oMathPara>) converter to LaTeX. Right or flagged, never silently wrong."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from lxml import etree

OMML_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

NARY_SYMBOLS: dict[str, str] = {
    "∑": r"\sum",
    "∏": r"\prod",
    "∐": r"\coprod",
    "∫": r"\int",
    "∬": r"\iint",
    "∭": r"\iiint",
    "∮": r"\oint",
    "⋃": r"\bigcup",
    "⋂": r"\bigcap",
    "⋁": r"\bigvee",
    "⋀": r"\bigwedge",
}

UNICODE_TO_LATEX: dict[str, str] = {
    "≤": r"\le ",
    "≥": r"\ge ",
    "≠": r"\ne ",
    "≈": r"\approx ",
    "±": r"\pm ",
    "∓": r"\mp ",
    "×": r"\times ",
    "÷": r"\div ",
    "⋅": r"\cdot ",
    "∞": r"\infty ",
    "→": r"\to ",
    "⇒": r"\Rightarrow ",
    "⇔": r"\Leftrightarrow ",
    "∈": r"\in ",
    "∉": r"\notin ",
    "⊂": r"\subset ",
    "⊆": r"\subseteq ",
    "∪": r"\cup ",
    "∩": r"\cap ",
    "∀": r"\forall ",
    "∃": r"\exists ",
    "π": r"\pi ",
    "α": r"\alpha ",
    "β": r"\beta ",
    "γ": r"\gamma ",
    "δ": r"\delta ",
    "Δ": r"\Delta ",
    "θ": r"\theta ",
    "λ": r"\lambda ",
    "φ": r"\varphi ",
    "ω": r"\omega ",
    "Ω": r"\Omega ",
    "°": r"{}^\circ ",
    "%": r"\%",
    "&": r"\&",
    "#": r"\#",
    "$": r"\$",
    "{": r"\{",
    "}": r"\}",
    "\\": r"\backslash ",
    "~": r"\sim ",
}

FUNCTION_NAMES = frozenset({
    "sin", "cos", "tan", "cot", "sec", "csc", "tg", "cotg", "ctg", "arcsin", "arccos", "arctan", "arctg",
    "arcctg", "sinh", "cosh", "tanh", "coth", "log", "ln", "lg", "exp", "lim", "max", "min", "sup", "inf",
    "det", "gcd", "dim", "ker", "deg", "arg",
})

# Stretchy arrows that carry a condition above or below them, as in chemical equations.
ARROWS: dict[str, str] = {
    "→": r"\xrightarrow",
    "⟶": r"\xrightarrow",
    "←": r"\xleftarrow",
    "⟵": r"\xleftarrow",
    "↔": r"\xleftrightarrow",
    "⇌": r"\xrightleftharpoons",
    "⇄": r"\xrightleftarrows",
    "⇒": r"\xRightarrow",
    "⇐": r"\xLeftarrow",
    "⇔": r"\xLeftrightarrow",
}
OVER_ARROWS: dict[str, str] = {
    "→": r"\overrightarrow",
    "←": r"\overleftarrow",
    "↔": r"\overleftrightarrow",
}

# Accent character: (over one symbol, over several symbols)
ACCENTS: dict[str, tuple[str, str]] = {
    "\u20d7": (r"\vec", r"\overrightarrow"),
    "→": (r"\vec", r"\overrightarrow"),
    "\u20d6": (r"\overleftarrow", r"\overleftarrow"),
    "\u20e1": (r"\overleftrightarrow", r"\overleftrightarrow"),
    "\u0304": (r"\bar", r"\overline"),
    "\u0305": (r"\bar", r"\overline"),
    "¯": (r"\bar", r"\overline"),
    "\u0302": (r"\hat", r"\widehat"),
    "^": (r"\hat", r"\widehat"),
    "\u0303": (r"\tilde", r"\widetilde"),
    "~": (r"\tilde", r"\widetilde"),
    "\u0307": (r"\dot", r"\dot"),
    "\u0308": (r"\ddot", r"\ddot"),
    "\u0301": (r"\acute", r"\acute"),
    "\u0300": (r"\grave", r"\grave"),
    "\u0306": (r"\breve", r"\breve"),
    "\u030c": (r"\check", r"\widecheck"),
    "⏜": (r"\overgroup", r"\overgroup"),
}

DELIMITERS: dict[str, str] = {
    "": ".",
    "(": "(",
    ")": ")",
    "[": "[",
    "]": "]",
    "{": r"\{",
    "}": r"\}",
    "|": "|",
    "∣": "|",
    "‖": r"\|",
    "∥": r"\|",
    "/": "/",
    "⌊": r"\lfloor ",
    "⌋": r"\rfloor ",
    "⌈": r"\lceil ",
    "⌉": r"\rceil ",
    "<": r"\langle ",
    ">": r"\rangle ",
    "⟨": r"\langle ",
    "⟩": r"\rangle ",
    "〈": r"\langle ",
    "〉": r"\rangle ",
}

TRANSPARENT_TAGS = frozenset({
    "oMathPara", "oMath", "e", "num", "den", "sub", "sup", "deg", "fName", "lim", "box", "ins", "moveTo",
    "sdt", "sdtContent", "smartTag", "hyperlink",
})
IGNORED_TAGS = frozenset({
    "del", "moveFrom", "proofErr", "bookmarkStart", "bookmarkEnd", "commentRangeStart", "commentRangeEnd",
})
RUN_PARTS = frozenset({
    "t", "rPr", "br", "tab", "lastRenderedPageBreak",
})
ALPHABETS = {"double-struck": r"\mathbb", "script": r"\mathcal", "fraktur": r"\mathfrak"}
STYLES = {"p": r"\mathrm", "b": r"\mathbf", "bi": r"\boldsymbol"}

ACCENTED_LETTERS = "\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u024f\u1ea0-\u1ef9"
_WORD = rf"(?:[A-Za-z{ACCENTED_LETTERS}]{{2,}}|[{ACCENTED_LETTERS}])"
# Vietnamese words, or a one-line ^ and _ that Word never built up, or any single character.
_MATH_TOKEN_RE = re.compile(
    rf"(?P<words>\s*{_WORD}(?:\s+{_WORD})*\s*)|(?P<script>[\^_](?:\d+|[A-Za-z]))|.", re.DOTALL
)
_HAS_ACCENTED_RE = re.compile(f"[{ACCENTED_LETTERS}]")
# LaTeX spaces operators itself, so only a space between words or symbols is worth keeping.
_IDLE_SPACE_RE = re.compile(r"(?<=[^\w)\]}°%])\s+|\s+(?=[^\w(\[{\s])")
_INVISIBLE_RE = re.compile("[\u200b\u2060-\u2064\ufeff]")
_TEXT_ESCAPES = {
    "\\": r"\textbackslash ",
    "^": r"\textasciicircum ",
    "~": r"\textasciitilde ",
    **{c: f"\\{c}" for c in "{}%&#$_"},
}


def _local(tag: object) -> str:
    text = str(tag)
    return text.split("}", 1)[-1] if "}" in text else text


def _get_val(node: etree._Element | None, default: str = "") -> str:
    if node is None:
        return default
    for attr_name in (f"{{{OMML_NS}}}val", "val"):
        val = node.get(attr_name)
        if val is not None:
            return str(val)
    return default


def escape_text(text: str) -> str:
    """Plain words for inside \\text{...}."""
    return "".join(_TEXT_ESCAPES.get(ch, ch) for ch in text)


def escape_math(text: str) -> tuple[str, bool]:
    """Typed characters as LaTeX showing the same characters; True when ^ or _ had to be interpreted."""
    text = _INVISIBLE_RE.sub("", unicodedata.normalize("NFC", text))
    text = _IDLE_SPACE_RE.sub("", text)
    guessed = False
    out: list[str] = []
    for m in _MATH_TOKEN_RE.finditer(text):
        token = m.group()
        if m.lastgroup == "words" and _HAS_ACCENTED_RE.search(token):
            out.append(rf"\text{{{escape_text(token)}}}")
        elif m.lastgroup == "words":
            out.append(re.sub(r"\s+", "~", token))
        elif m.lastgroup == "script":
            guessed = True
            out.append(f"{token[0]}{{{token[1:]}}}")
        elif token in "^_":
            guessed = True
            out.append(rf"\text{{{escape_text(token)}}}")
        elif token.isspace():
            out.append("~")
        else:
            out.append(UNICODE_TO_LATEX.get(token, token))
    return "".join(out), guessed


def _plain(node: etree._Element | None) -> str:
    if node is None:
        return ""
    return "".join(el.text or "" for el in node.iter() if _local(el.tag) == "t").strip()


def _child_by_local(element: etree._Element | None, name: str) -> etree._Element | None:
    if element is not None:
        for child in element:
            if _local(child.tag) == name:
                return child
    return None


def _prop(node: etree._Element, props: str, name: str, default: str) -> str:
    return _get_val(_child_by_local(_child_by_local(node, props), name), default)


def _part(node: etree._Element, name: str, *, required: bool = False) -> tuple[str, bool]:
    child = _child_by_local(node, name)
    return _omml_children_to_latex(child) if child is not None else ("", required)


def _omml_children_to_latex(element: etree._Element) -> tuple[str, bool]:
    parts: list[str] = []
    had_warning = False
    for child in element:
        latex, warn = _node_to_latex(child)
        parts.append(latex)
        had_warning = had_warning or warn
    return "".join(parts), had_warning


def _run_to_latex(node: etree._Element) -> tuple[str, bool]:
    # A symbol font character or a drawing inside the formula is content this reader cannot show.
    lost = any(_local(child.tag) not in RUN_PARTS for child in node)
    text = "".join(el.text or "" for el in node.iter() if _local(el.tag) == "t")
    if text.strip() in FUNCTION_NAMES:
        return rf"\{text.strip()} ", lost

    props = node.find(f"{{{OMML_NS}}}rPr")
    if _child_by_local(props, "nor") is not None:
        return (rf"\text{{{escape_text(text)}}}" if text else ""), lost
    latex, guessed = escape_math(text)
    if any(ch.isalpha() for ch in text) and not latex.startswith(r"\text{"):
        command = ALPHABETS.get(_get_val(_child_by_local(props, "scr"))) or STYLES.get(
            _get_val(_child_by_local(props, "sty"))
        )
        if command:
            latex = f"{command}{{{latex}}}"
    return latex, lost or guessed


def _delimited(node: etree._Element) -> tuple[str, bool]:
    marks = [
        _prop(node, "dPr", "begChr", "("),
        _prop(node, "dPr", "sepChr", "|"),
        _prop(node, "dPr", "endChr", ")"),
    ]
    warn = any(mark not in DELIMITERS for mark in (marks[0], marks[2]))
    cells = [_omml_children_to_latex(ch) for ch in node if _local(ch.tag) == "e"]
    separator = r"\middle|" if marks[1] == "|" else escape_math(marks[1])[0]
    body = separator.join(tex for tex, _ in cells)
    warn = warn or any(w for _, w in cells)
    return rf"\left{DELIMITERS.get(marks[0], '.')}{body}\right{DELIMITERS.get(marks[2], '.')}", warn


def _equation_array(node: etree._Element) -> tuple[str, bool]:
    rows = [_omml_children_to_latex(ch) for ch in node if _local(ch.tag) == "e"]
    # Inside an array Word uses "&" as an invisible alignment mark. Without any, lines start at the left.
    lines = [tex.replace(r"\&", "&") for tex, _ in rows]
    if not any("&" in line for line in lines):
        lines = [f"&{line}" for line in lines]
    return rf"\begin{{aligned}}{r'\\'.join(lines)}\end{{aligned}}", any(w for _, w in rows)


def _grouped(node: etree._Element) -> tuple[str, bool]:
    mark = _prop(node, "groupChrPr", "chr", "⏟")
    top = _prop(node, "groupChrPr", "pos", "bot") == "top"
    body, warn = _part(node, "e", required=True)
    if mark in ARROWS and not top:
        return f"{ARROWS[mark]}{{{body}}}", warn
    if mark in OVER_ARROWS:
        return f"{OVER_ARROWS[mark]}{{{body}}}", warn
    if mark == "⏟" and not top:
        return rf"\underbrace{{{body}}}", warn
    if mark == "⏞" and top:
        return rf"\overbrace{{{body}}}", warn
    return rf"\{'over' if top else 'under'}set{{{escape_math(mark)[0]}}}{{{body}}}", warn


def _limit(node: etree._Element, *, above: bool) -> tuple[str, bool]:
    base, w1 = _part(node, "e", required=True)
    limit, w2 = _part(node, "lim")
    warn = w1 or w2
    base, limit = base.strip(), limit.strip()
    name = _plain(_child_by_local(node, "e"))
    if name in ARROWS and not base.startswith(r"\x"):
        base = f"{ARROWS[name]}{{}}"
    if base.startswith(r"\x"):
        # An arrow takes the text above it in {...} and the text below it in [{...}].
        command = re.match(r"\\[A-Za-z]+", base)
        assert command is not None
        if above and base.endswith("{}"):
            return f"{base[:-2]}{{{limit}}}", warn
        if not above:
            return f"{command.group()}[{{{limit}}}]{base[command.end():]}", warn
    if name in FUNCTION_NAMES:
        return rf"{base}\limits{'^' if above else '_'}{{{limit}}}", warn
    return rf"\{'over' if above else 'under'}set{{{limit}}}{{{base}}}", warn


def _accented(node: etree._Element) -> tuple[str, bool]:
    body, warn = _part(node, "e", required=True)
    commands = ACCENTS.get(_prop(node, "accPr", "chr", "\u0302"))
    if commands is None:
        return f"{{{body}}}", True
    return f"{commands[len(_plain(node)) > 1]}{{{body}}}", warn


def _nary(node: etree._Element) -> tuple[str, bool]:
    # Word leaves m:chr out for a plain integral.
    mark = _prop(node, "naryPr", "chr", "∫")
    sub, w1 = _part(node, "sub")
    sup, w2 = _part(node, "sup")
    body, w3 = _part(node, "e", required=True)
    limits = r"\limits" if _prop(node, "naryPr", "limLoc", "") == "undOvr" and mark in NARY_SYMBOLS else ""
    if sub.strip():
        limits += f"_{{{sub.strip()}}}"
    if sup.strip():
        limits += f"^{{{sup.strip()}}}"
    if limits == r"\limits":
        limits = ""
    return f"{NARY_SYMBOLS.get(mark, mark)}{limits} {body}", mark not in NARY_SYMBOLS or w1 or w2 or w3


def _fraction(node: etree._Element) -> tuple[str, bool]:
    num, w1 = _part(node, "num", required=True)
    den, w2 = _part(node, "den", required=True)
    kind = _prop(node, "fPr", "type", "bar")
    if kind == "noBar":
        return f"{{{{{num}}}\\atop{{{den}}}}}", w1 or w2
    if kind in {"lin", "skw"}:
        return f"{{{num}}}/{{{den}}}", w1 or w2
    return rf"\frac{{{num}}}{{{den}}}", w1 or w2


def _function(node: etree._Element) -> tuple[str, bool]:
    name, w1 = _part(node, "fName", required=True)
    body, w2 = _part(node, "e")
    plain = _plain(_child_by_local(node, "fName"))
    if plain not in FUNCTION_NAMES and plain.isascii() and plain.isalpha() and len(plain) > 1:
        name = rf"\operatorname{{{plain}}}"
    return f"{name.strip()} {body}", w1 or w2


def _matrix(node: etree._Element) -> tuple[str, bool]:
    rows: list[str] = []
    warn = False
    for mr in node:
        if _local(mr.tag) == "mr":
            cells = [_omml_children_to_latex(cell) for cell in mr if _local(cell.tag) == "e"]
            rows.append(" & ".join(tex.strip() for tex, _ in cells))
            warn = warn or any(w for _, w in cells)
    # No brackets of its own: Word wraps the matrix in m:d when it has them.
    return rf"\begin{{matrix}}{r' \\ '.join(rows)}\end{{matrix}}", warn


def _scripts(node: etree._Element, *names: str) -> tuple[str, bool]:
    base, warn = _part(node, "e", required=True)
    out = f"{{{base}}}"
    for name in names:
        tex, w = _part(node, name, required=True)
        # A degree sign is already raised.
        tex = tex.replace(r"{}^\circ ", r"\circ ", 1) if tex.startswith(r"{}^\circ ") else tex
        out += f"{'_' if name == 'sub' else '^'}{{{tex}}}"
        warn = warn or w
    return out, warn


def _node_to_latex(node: etree._Element) -> tuple[str, bool]:
    if not isinstance(node.tag, str):  # XML comment
        return "", False
    tag = _local(node.tag)
    if tag == "r":
        return _run_to_latex(node)
    if tag in TRANSPARENT_TAGS:
        return _omml_children_to_latex(node)
    if tag in IGNORED_TAGS or tag.endswith("Pr"):
        return "", False
    if tag == "f":
        return _fraction(node)
    if tag == "rad":
        body, w1 = _part(node, "e", required=True)
        degree, w2 = _part(node, "deg")
        index = f"[{{{degree.strip()}}}]" if "]" in degree else f"[{degree.strip()}]"
        return rf"\sqrt{index if degree.strip() else ''}{{{body}}}", w1 or w2
    if tag == "sSup":
        return _scripts(node, "sup")
    if tag == "sSub":
        return _scripts(node, "sub")
    if tag == "sSubSup":
        return _scripts(node, "sub", "sup")
    if tag == "sPre":
        sub, w1 = _part(node, "sub", required=True)
        sup, w2 = _part(node, "sup", required=True)
        body, w3 = _part(node, "e", required=True)
        return f"{{}}_{{{sub}}}^{{{sup}}}{{{body}}}", w1 or w2 or w3
    if tag == "d":
        return _delimited(node)
    if tag == "eqArr":
        return _equation_array(node)
    if tag == "nary":
        return _nary(node)
    if tag == "func":
        return _function(node)
    if tag in {"limLow", "limUpp"}:
        return _limit(node, above=tag == "limUpp")
    if tag == "acc":
        return _accented(node)
    if tag == "bar":
        body, warn = _part(node, "e", required=True)
        side = "over" if _prop(node, "barPr", "pos", "bot") == "top" else "under"
        return rf"\{side}line{{{body}}}", warn
    if tag == "groupChr":
        return _grouped(node)
    if tag == "borderBox":
        body, warn = _part(node, "e", required=True)
        return rf"\boxed{{{body}}}", warn
    if tag == "phant":
        body, warn = _part(node, "e", required=True)
        hidden = _prop(node, "phantPr", "show", "1") in {"0", "off", "false"}
        return (rf"\phantom{{{body}}}" if hidden else body), warn
    if tag == "m":
        return _matrix(node)

    # A structure this reader does not know: keep its characters and have the teacher look.
    return _omml_children_to_latex(node)[0], True


@dataclass(frozen=True)
class OmmlConvertResult:
    latex: str
    omml_xml: str
    parse_warning: bool


def convert_omml_to_latex(omml_element: etree._Element) -> OmmlConvertResult:
    """Convert an OMML element to LaTeX while preserving raw XML provenance."""
    raw_xml = etree.tostring(omml_element, encoding="unicode")
    try:
        latex, warn = _node_to_latex(omml_element)
    except Exception:
        return OmmlConvertResult(latex="", omml_xml=raw_xml, parse_warning=True)
    clean = latex.strip()
    return OmmlConvertResult(latex=clean, omml_xml=raw_xml, parse_warning=warn or not clean)
