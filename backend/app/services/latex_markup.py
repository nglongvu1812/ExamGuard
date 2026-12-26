"""LaTeX formulas on one line of a printed paper exam, as ReportLab paragraph markup."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from xml.sax.saxutils import escape

from app.converters.omml import FUNCTION_NAMES

_RELATIONS = {
    "=": "=", "<": "<", ">": ">", "le": "≤", "leq": "≤", "leqslant": "≤", "ge": "≥", "geq": "≥", "geqslant": "≥",
    "lt": "<", "gt": ">", "ne": "≠", "neq": "≠", "approx": "≈", "equiv": "≡", "sim": "∼", "simeq": "≃",
    "cong": "≅",
    "propto": "∝", "ll": "≪", "gg": "≫", "to": "→", "rightarrow": "→", "longrightarrow": "→", "leftarrow": "←",
    "gets": "←", "leftrightarrow": "↔", "Rightarrow": "⇒", "implies": "⇒", "Longrightarrow": "⇒", "Leftarrow": "⇐",
    "Leftrightarrow": "⇔", "iff": "⇔", "Longleftrightarrow": "⇔", "mapsto": "↦", "rightleftharpoons": "⇌",
    "rightleftarrows": "⇄", "in": "∈", "notin": "∉", "ni": "∋", "subset": "⊂", "subseteq": "⊆", "supset": "⊃",
    "supseteq": "⊇", "perp": "⊥", "parallel": "∥", "mid": "|", "vdots": "⋮",
}  # fmt: skip
_OPERATORS = {
    "+": "+", "-": "−", "*": "∗", "/": "/", ",": ",", ";": ";", ":": ":", "times": "×", "div": "÷", "cdot": "·",
    "pm": "±", "mp": "∓", "cup": "∪", "cap": "∩", "setminus": "∖", "backslash": "\\", "wedge": "∧", "land": "∧",
    "vee": "∨", "lor": "∨", "oplus": "⊕", "otimes": "⊗", "ast": "∗", "bullet": "•", "circ": "∘",
}  # fmt: skip
_LETTERS = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ϵ", "varepsilon": "ε", "zeta": "ζ",
    "eta": "η", "theta": "θ", "vartheta": "ϑ", "iota": "ι", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν",
    "xi": "ξ", "pi": "π", "rho": "ρ", "sigma": "σ", "tau": "τ", "upsilon": "υ", "phi": "ϕ", "varphi": "φ",
    "chi": "χ", "psi": "ψ", "omega": "ω", "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ",
    "Pi": "Π", "Sigma": "Σ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω", "infty": "∞", "partial": "∂", "nabla": "∇",
    "emptyset": "∅", "varnothing": "∅", "angle": "∠", "triangle": "△", "degree": "°", "ell": "ℓ", "hbar": "ℏ",
    "forall": "∀", "exists": "∃", "neg": "¬", "lnot": "¬", "prime": "′", "ldots": "…", "dots": "…", "cdots": "⋯",
    "uparrow": "↑", "downarrow": "↓", "%": "%", "&": "&", "#": "#", "$": "$", "_": "_",
    "textbackslash": "\\", "textasciicircum": "^", "textasciitilde": "~",
}  # fmt: skip
_BIG = {
    "sum": "∑", "prod": "∏", "coprod": "∐", "int": "∫", "iint": "∬", "iiint": "∭", "oint": "∮", "bigcup": "⋃",
    "bigcap": "⋂", "bigvee": "⋁", "bigwedge": "⋀",
}  # fmt: skip
_OPENERS = {"(": "(", "[": "[", "{": "{", "langle": "⟨", "lfloor": "⌊", "lceil": "⌈"}
_CLOSERS = {")": ")", "]": "]", "}": "}", "rangle": "⟩", "rfloor": "⌋", "rceil": "⌉", "!": "!"}
_BARS = {"|": "‖", "Vert": "‖", "lVert": "‖", "rVert": "‖", "vert": "|", "lvert": "|", "rvert": "|"}
_ARROWS = {
    "xrightarrow": "→", "xleftarrow": "←", "xleftrightarrow": "↔", "xrightleftharpoons": "⇌",
    "xrightleftarrows": "⇄", "xRightarrow": "⇒", "xLeftarrow": "⇐", "xLeftrightarrow": "⇔",
}  # fmt: skip
_MARKS = {
    "vec": "\u20d7", "hat": "\u0302", "widehat": "\u0302", "tilde": "\u0303", "widetilde": "\u0303",
    "dot": "\u0307", "ddot": "\u0308", "acute": "\u0301", "grave": "\u0300", "breve": "\u0306", "check": "\u030c",
    "widecheck": "\u030c",
}  # fmt: skip
_WORDS = frozenset({"text", "textrm", "textbf", "textit", "mbox"})
_PLAIN_GROUPS = frozenset(
    {"mathrm", "mathbf", "mathit", "mathsf", "boldsymbol", "mathcal", "mathfrak", "boxed", "mathop"}
)
_IGNORED = frozenset({"limits", "nolimits", "displaystyle", "textstyle", "big", "Big", "bigg", "Bigg", "!"})
_SPACES = frozenset({" ", ",", ";", ":", "quad", "qquad"})
_DOUBLE_STRUCK = str.maketrans("CNPQRZ", "ℂℕℙℚℝℤ")
_BRACKETS = {"pmatrix": "()", "bmatrix": "[]", "Bmatrix": "{}", "vmatrix": "||", "Vmatrix": "‖‖", "cases": "{ "}

_TOKEN_RE = re.compile(r"\\[A-Za-z]+\s*|\\.|\s+|.", re.DOTALL)
_SIMPLE_RE = re.compile(r"(?:\d+(?:[.,]\d+)?|\w)(?:<(super|sub)>[^<]*</\1>)*′*")
_CE_RE = re.compile(
    r"(?P<arrow><=>|<->|->|<-)(?:\[(?P<above>[^\]]*)\])?(?:\[(?P<below>[^\]]*)\])?"
    r"|(?<=\s)(?P<fate>[v^])(?=\s|$)|\^\{(?P<sup>[^}]*)\}|\^(?P<sup2>\d*[+-]|\w+)|_\{(?P<sub>[^}]*)\}|_(?P<sub2>\w)"
    r"|(?<=[A-Za-z)\]])(?P<count>\d+)|(?<=[A-Za-z0-9)\]}])(?P<charge>[+-])(?=\s|$|[)\]])|."
)
_CE_ARROWS = {"<=>": "⇌", "<->": "↔", "->": "→", "<-": "←"}


@dataclass
class _Piece:
    text: str
    kind: str = "letter"  # letter | words | relation | operator | function | open | close | space
    # The same thing when a neighbour touches it: "1/2" next to "x" has to read "(1/2)x".
    closed: str = ""
    # Only what follows can be misread: "√2" then "x", but not "x" then "√2".
    ends_open: bool = False


def _script(text: str, tag: str) -> str:
    return f"<{tag}>{text}</{tag}>" if text else ""


def _wrap(text: str) -> str:
    return text if _SIMPLE_RE.fullmatch(text) else f"({text})"


def _chemistry(source: str) -> str:
    """The \\ce{...} notation: H2SO4, SO4^2-, ->[t^o]."""
    out = ""
    for m in _CE_RE.finditer(source):
        if m["arrow"]:
            above, below = _chemistry(m["above"] or ""), _chemistry(m["below"] or "")
            out += f" {_CE_ARROWS[m['arrow']]}{_script(above, 'super')}{_script(below, 'sub')} "
        elif m["fate"]:
            out += "↓" if m["fate"] == "v" else "↑"
        elif m["sup"] or m["sup2"] or m["charge"]:
            out += _script(escape(m["sup"] or m["sup2"] or m["charge"]).replace("-", "−"), "super")
        elif m["sub"] or m["sub2"] or m["count"]:
            out += _script(escape(m["sub"] or m["sub2"] or m["count"]), "sub")
        else:
            out += escape(m.group())
    return re.sub(r" {2,}", " ", out).strip()


class _Reader:
    def __init__(self, latex: str) -> None:
        self.tokens = _TOKEN_RE.findall(latex)
        self.at = 0

    def peek(self) -> str:
        while self.at < len(self.tokens) and self.tokens[self.at].isspace():
            self.at += 1
        return self.tokens[self.at].rstrip() if self.at < len(self.tokens) else ""

    def take(self) -> str:
        token = self.peek()
        self.at += 1
        # "\ " is a command whose name is a space.
        return "\\ " if token == "\\" else token

    def raw_group(self) -> str:
        """Everything up to the matching brace, untouched."""
        if self.peek() != "{":
            return self.take()
        self.at += 1
        depth, start = 1, self.at
        while self.at < len(self.tokens):
            depth += {"{": 1, "}": -1}.get(self.tokens[self.at], 0)
            self.at += 1
            if depth == 0:
                return "".join(self.tokens[start : self.at - 1])
        raise ValueError("unbalanced braces")

    def group(self, *, small: bool = False) -> str:
        if self.peek() == "{":
            self.at += 1
            text = self.sequence("}", small=small)
            self.at += 1
            return text
        piece = self.piece(small)
        return piece.text if piece else ""

    def optional(self) -> str:
        if self.peek() != "[":
            return ""
        self.at += 1
        text = self.sequence("]", small=True)
        self.at += 1
        return text

    def sequence(self, *ends: str, small: bool = False) -> str:
        """Pieces up to, and not including, one of the end tokens."""
        pieces: list[_Piece] = []
        while (token := self.peek()) not in ends:
            if not token:
                raise ValueError("formula ends too early")
            if token in {"^", "_"}:
                self.take()
                self._attach(pieces, "super" if token == "^" else "sub")
            elif token == "'":
                self.take()
                pieces[-1:] = [_Piece((pieces[-1].closed or pieces[-1].text) + "′")] if pieces else [_Piece("′")]
            elif token == "\\atop":
                self.take()
                rest = self.sequence(*ends, small=small)
                return f"{_join(pieces, small)}; {rest}"
            elif (piece := self.piece(small)) is not None:
                pieces.append(piece)
        return _join(pieces, small)

    def _attach(self, pieces: list[_Piece], tag: str) -> None:
        text = self.group(small=True)
        base = pieces.pop() if pieces else _Piece("")
        if text == "∘":
            text = "°"
        raised = text if tag == "super" and re.fullmatch("[°′]+", text) else _script(text, tag)
        kind = base.kind if base.kind in {"function", "close"} else "letter"
        pieces.append(_Piece((base.closed or base.text) + raised, kind))

    def piece(self, small: bool) -> _Piece | None:
        token = self.take()
        if token == "{":
            text = self.sequence("}", small=small)
            self.at += 1
            return _Piece(text)
        if token == "~":
            return _Piece(" ", "space")
        if not token.startswith("\\"):
            for table, kind in (
                (_RELATIONS, "relation"),
                (_OPERATORS, "operator"),
                (_OPENERS, "open"),
                (_CLOSERS, "close"),
            ):
                if token in table:
                    return _Piece(escape(table[token]), kind)
            return _Piece(escape(token))
        return self.command(token[1:], small)

    def command(self, name: str, small: bool) -> _Piece | None:
        if name in _IGNORED:
            return None
        if name in _SPACES:
            return _Piece(" ", "space")
        if name in _WORDS:
            words = self.raw_group()
            words = re.sub(r"\\([A-Za-z]+ ?|.)", lambda m: _LETTERS.get(m[1].strip(), m[1]), words)
            return _Piece(escape(words), "words")
        if name == "ce":
            return _Piece(_chemistry(self.raw_group()))
        if name in {"frac", "dfrac", "tfrac", "cfrac"}:
            top, bottom = self.group(small=small), self.group(small=small)
            text = f"{_wrap(top)}/{_wrap(bottom)}"
            return _Piece(text, closed=f"({text})")
        if name in {"binom", "dbinom", "tbinom"}:
            return _Piece(f"({self.group(small=small)}; {self.group(small=small)})")
        if name == "sqrt":
            index, body = self.optional(), _wrap(self.group(small=small))
            text = f"{_script(index, 'super')}√{body}"
            return _Piece(text, closed=f"({text})", ends_open=not index and not body.startswith("("))
        if name in FUNCTION_NAMES:
            return _Piece(name, "function")
        if name == "operatorname":
            return _Piece(self.group(), "function")
        if name in _BIG:
            return _Piece(_BIG[name], "function")
        if name == "mathbb":
            return _Piece(self.group().translate(_DOUBLE_STRUCK))
        if name in _PLAIN_GROUPS:
            return _Piece(self.group(small=small))
        if name in _ARROWS:
            below = self.optional()
            above = self.group(small=True)
            return _Piece(f"{_ARROWS[name]}{_script(above, 'super')}{_script(below, 'sub')}", "relation")
        if name in _MARKS:
            return _Piece(self.marked(name, self.group()))
        if name in {"bar", "overline"}:
            return _Piece(f'<u offset="0.85*F">{self.group()}</u>')
        if name == "underline":
            return _Piece(f"<u>{self.group()}</u>")
        if name == "overrightarrow":
            return _Piece(self.marked("vec", self.group()))
        if name in {"overset", "underset"}:
            mark, base = self.group(small=True), self.group(small=small)
            return _Piece(base + _script(mark, "super" if name == "overset" else "sub"))
        if name in {"underbrace", "overbrace", "overgroup"}:
            body = self.group(small=small)
            return _Piece(body, closed=f"({body})")
        if name == "left":
            return self.fenced(small)
        if name == "begin":
            return self.environment(small)
        for table, kind in ((_RELATIONS, "relation"), (_OPERATORS, "operator"), (_LETTERS, "letter")):
            if name in table:
                return _Piece(escape(table[name]), kind)
        for table, kind in ((_OPENERS, "open"), (_CLOSERS, "close"), (_BARS, "letter")):
            if name in table:
                return _Piece(table[name], kind)
        raise ValueError(f"unknown command {name}")

    @staticmethod
    def marked(name: str, body: str) -> str:
        if len(body) > 1 and name == "vec":
            return f'<u offset="0.85*F">{body}</u><super rise="6" size="10">›</super>'
        if not body.isalnum():
            raise ValueError("accent over a long formula")
        middle = (len(body) + 1) // 2
        letter = unicodedata.normalize("NFC", body[middle - 1] + _MARKS[name])
        if len(letter) > 1 and not letter[0].islower():
            # The font draws a loose accent at the height of small letters.
            letter = f'{letter[0]}<super rise="3" size="10">{letter[1]}</super>'
        return body[: middle - 1] + letter + body[middle:]

    def fence(self) -> str:
        token = self.take()
        name = token.removeprefix("\\")
        if token == ".":
            return ""
        return escape((_OPENERS | _CLOSERS | {"|": "|"} | (_BARS if token != name else {})).get(name, name))

    def fenced(self, small: bool) -> _Piece:
        text = self.fence()
        while True:
            text += self.sequence("\\right", "\\middle", small=small)
            is_end = self.take() == "\\right"
            text += self.fence()
            if is_end:
                return _Piece(text)

    def environment(self, small: bool) -> _Piece:
        name = self.raw_group().rstrip("*")
        if name == "array":
            self.raw_group()
        rows, cells = [], []
        while True:
            cells.append(self.sequence("&", "\\\\", "\\end", small=small).strip())
            token = self.take()
            if token != "&":
                rows.append(" ".join(cell for cell in cells if cell))
                cells = []
            if token == "\\end":
                self.raw_group()
                break
        fences = _BRACKETS.get(name, "  ")
        return _Piece(f"{fences[0]}{'; '.join(row for row in rows if row)}{fences[1]}".strip())


def _join(pieces: list[_Piece], small: bool) -> str:
    out = ""
    for i, piece in enumerate(pieces):
        before = pieces[i - 1] if i else None
        after = pieces[i + 1] if i + 1 < len(pieces) else None
        text = piece.text
        if piece.closed:
            touched = after is not None and after.kind in {"letter", "open", "function", "space"}
            if before is not None and not piece.ends_open:
                if before.text.isdigit() and re.fullmatch(r"\d+/\d+", text):
                    text = f" {text}"  # a whole number and a fraction: 2 1/2
                elif before.kind in {"letter", "close", "function", "space"} or before.text in {"/", ":", "÷"}:
                    touched = True
            text = piece.closed if touched else text
        if piece.kind == "relation" and not small:
            text = f" {text} "
        if piece.kind == "function":
            text = (" " if before and before.kind in {"letter", "close"} else "") + text
            text += " " if after and after.kind in {"letter", "function"} else ""
        out += text
    return re.sub(r" {2,}", " ", out)


def latex_to_markup(latex: str) -> str:
    """Escaped text with <sub>, <super> and <u>. A formula it cannot read is printed as it was typed."""
    # shortcut: fractions and matrices are written on one line, draw them stacked when teachers need that on paper.
    try:
        reader = _Reader(latex)
        return reader.sequence("").strip()
    except (ValueError, IndexError, RecursionError):
        return escape(latex)
