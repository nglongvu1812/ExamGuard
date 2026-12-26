"""Read the formula inside an old MathType / Equation Editor object. Right or None, never silently wrong.

Word keeps such a formula as an OLE file with a picture for show. The stream "Equation Native" in it holds
the formula itself in MTEF, a format MathType has published. Only version 5 is read (MathType 4 and later):
the older one numbers its templates in another way, and there was no file to check a reader against.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

from app.converters.omml import DELIMITERS, FUNCTION_NAMES, UNICODE_TO_LATEX, escape_math, escape_text

_MAX_BYTES = 2_000_000
_FREE = 0xFFFFFFFA  # sector numbers from here on are markers, not places


class _NotRead(Exception):
    """Something this reader does not know for certain."""


# ---------------------------------------------------------------- the OLE file around it


def _native_stream(data: bytes) -> bytes | None:
    """The stream "Equation Native" of a compound file."""
    if not data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1") or not 512 <= len(data) <= _MAX_BYTES:
        return None
    size, mini_size = 1 << struct.unpack_from("<H", data, 30)[0], 1 << struct.unpack_from("<H", data, 32)[0]
    first_dir, _, cutoff, first_mini_fat = struct.unpack_from("<4I", data, 48)

    def sector(n: int) -> bytes:
        return data[(n + 1) * size : (n + 2) * size]

    def chain(start: int, table: list[int]) -> list[int]:
        out: list[int] = []
        while start < _FREE:
            if start >= len(table) or len(out) > len(table):
                raise _NotRead
            out.append(start)
            start = table[start]
        return out

    def numbers(raw: bytes) -> list[int]:
        return list(struct.unpack(f"<{len(raw) // 4}I", raw[: len(raw) // 4 * 4]))

    # The first 109 places are in the header; a formula never needs more.
    fat = [n for s in struct.unpack_from("<109I", data, 76) if s < _FREE for n in numbers(sector(s))]
    directory = b"".join(sector(n) for n in chain(first_dir, fat))
    entries = [directory[i : i + 128] for i in range(0, len(directory) - 127, 128)]
    root = entries[0]
    for entry in entries:
        name = entry[: max(0, struct.unpack_from("<H", entry, 64)[0] - 2)].decode("utf-16-le", "replace")
        if name != "Equation Native":
            continue
        start, length = struct.unpack_from("<2I", entry, 116)
        if length >= cutoff:
            return b"".join(sector(n) for n in chain(start, fat))[:length]
        mini_fat = numbers(b"".join(sector(n) for n in chain(first_mini_fat, fat)))
        small = b"".join(sector(n) for n in chain(struct.unpack_from("<I", root, 116)[0], fat))
        parts = [small[n * mini_size : (n + 1) * mini_size] for n in chain(start, mini_fat)]
        return b"".join(parts)[:length]
    return None


# ---------------------------------------------------------------- MTEF records


@dataclass
class _Char:
    code: int
    face: int
    marks: list[int] = field(default_factory=list)


@dataclass
class _Line:
    items: list[_Char | _Template | _Pile | _Matrix] = field(default_factory=list)


@dataclass
class _Template:
    kind: int
    variation: int
    slots: list[_Line | _Pile | _Char]


@dataclass
class _Pile:
    align: int
    lines: list[_Line]


@dataclass
class _Matrix:
    columns: int
    cells: list[_Line]
    align: int


_Item = _Char | _Line | _Template | _Pile | _Matrix


class _Records:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.at = 0

    def byte(self) -> int:
        if self.at >= len(self.data):
            raise _NotRead
        self.at += 1
        return self.data[self.at - 1]

    def word(self) -> int:
        return self.byte() | self.byte() << 8

    def count(self) -> int:
        n = self.byte()
        return self.word() if n == 255 else n

    def text(self) -> None:
        while self.byte():
            pass

    def nudge(self) -> None:
        near = self.byte(), self.byte()
        if near == (128, 128):
            self.at += 4  # further than one byte can say

    def header(self) -> None:
        if self.byte() != 5:
            raise _NotRead
        self.at += 4  # platform, product, version, subversion
        self.text()  # the program that made it
        self.byte()

    def objects(self, depth: int = 0) -> list[_Item]:
        """Objects up to the END record."""
        if depth > 60:
            raise _NotRead
        out: list[_Item] = []
        while True:
            if depth == 0 and self.at >= len(self.data):
                return out
            tag = self.byte()
            if tag == 0:
                return out
            opts = self.byte() if tag <= 6 else 0
            item = self.one(tag, opts, depth)
            if item is not None:
                out.append(item)

    def one(self, tag: int, opts: int, depth: int) -> _Item | None:
        if tag <= 6 and opts & 0x08:
            self.nudge()
        if tag == 1:
            if opts & 0x04:
                self.word()
            if opts & 0x02:
                self.ruler()
            return _Line([] if opts & 0x01 else self.inline(depth))
        if tag == 2:
            return self.char(opts)
        if tag == 3:
            kind = self.byte()
            variation = self.byte()
            if variation & 0x80:
                variation = variation & 0x7F | self.byte() << 8
            self.byte()
            slots = [s for s in self.objects(depth + 1) if isinstance(s, _Line | _Pile | _Char)]
            return _Template(kind, variation, slots)
        if tag == 4:
            align = self.byte()
            self.byte()
            if opts & 0x02:
                self.ruler()
            return _Pile(align, [s for s in self.objects(depth + 1) if isinstance(s, _Line)])
        if tag == 5:
            self.byte()
            align = self.byte()
            self.byte()
            rows, columns = self.byte(), self.byte()
            self.at += (rows + 4) // 4 + (columns + 4) // 4  # two bits for every rule between them
            cells = [s for s in self.objects(depth + 1) if isinstance(s, _Line)]
            if len(cells) != rows * columns or not cells:
                raise _NotRead
            return _Matrix(columns, cells, align)
        if tag == 7:
            self.ruler()
        elif tag == 8:
            self.count()
            self.byte()
        elif tag == 9:
            size = self.byte()
            self.at += 2 if size == 101 else 3 if size == 100 else 1
        elif 10 <= tag <= 14:
            pass
        elif tag == 15:
            self.count()
        elif tag == 16:
            kind = self.byte()
            self.at += 8 if kind & 0x01 else 6
            if kind & 0x04:
                self.text()
        elif tag == 17:
            self.count()
            self.text()
        elif tag == 18:
            self.preferences()
        elif tag == 19:
            self.text()
        elif tag >= 100:
            length = self.count()  # moves the place itself
            self.at += length
        else:
            raise _NotRead
        return None

    def inline(self, depth: int) -> list[_Char | _Template | _Pile | _Matrix]:
        out: list[_Char | _Template | _Pile | _Matrix] = []
        for item in self.objects(depth + 1):
            if isinstance(item, _Line):
                out.extend(item.items)
            else:
                out.append(item)
        return out

    def ruler(self) -> None:
        stops = self.byte()
        self.at += 3 * stops

    def char(self, opts: int) -> _Char:
        face = self.byte() - 128
        if opts & 0x20:
            raise _NotRead  # only a place in some font: nobody can say which letter
        char = _Char(self.word(), face)
        if opts & 0x04:
            self.byte()
        if opts & 0x10:
            self.word()
        if opts & 0x01:
            char.marks = self.marks()
        return char

    def marks(self) -> list[int]:
        out: list[int] = []
        while True:
            tag = self.byte()
            if tag == 0:
                return out
            if tag != 6:
                raise _NotRead
            if self.byte() & 0x08:
                self.nudge()
            out.append(self.byte())

    def preferences(self) -> None:
        self.byte()
        for _ in range(2):  # sizes, then spaces: numbers written as half bytes, "F" ends each
            left = self.byte()
            high = True
            current = 0
            while left:
                if high:
                    current = self.byte()
                half = current >> 4 if high else current & 0x0F
                high = not high
                left -= half == 0x0F
        for _ in range(self.byte()):
            if self.byte():
                self.byte()


# ---------------------------------------------------------------- LaTeX

_TEXT, _FUNCTION, _VARIABLE, _VECTOR, _NUMBER = 1, 2, 3, 7, 8
_SPACES = {
    0xEF00: "", 0xEF01: "", 0xEF02: r"\,", 0xEF03: r"\:", 0xEF04: r"\;", 0xEF05: r"\quad ", 0xEF06: r"\!",
    0xEF08: "",
}  # fmt: skip
# Marks over one letter; primes follow it.
_OVER = {
    2: r"\dot", 3: r"\ddot", 4: r"\dddot", 8: r"\tilde", 9: r"\hat", 11: r"\vec", 12: r"\overleftarrow",
    13: r"\overleftrightarrow", 17: r"\bar", 10: r"\not",
}  # fmt: skip
_PRIMES = {5: "'", 6: "''", 18: "'''"}
_FENCES = {
    0: ("⟨", "⟩"), 1: ("(", ")"), 2: ("{", "}"), 3: ("[", "]"), 4: ("|", "|"), 5: ("‖", "‖"), 6: ("⌊", "⌋"),
    7: ("⌈", "⌉"),
}  # fmt: skip
_BIG = {
    15: r"\int", 16: r"\sum", 17: r"\prod", 18: r"\coprod", 19: r"\bigcup", 20: r"\bigcap", 21: r"\int",
    22: r"\sum",
}  # fmt: skip
_INTEGRALS = {1: r"\int", 2: r"\iint", 3: r"\iiint"}
_ROOM = {0x2009, 0x200A, 0x200B, 0x2002, 0x2003, 0xA0, 0x20}


def _tex(node: _Line | _Pile | _Char) -> str:
    if isinstance(node, _Line):
        return _line(node.items)
    return _pile(node) if isinstance(node, _Pile) else _line([node])


def _pile(pile: _Pile) -> str:
    rows = [_line(line.items) for line in pile.lines]
    if len(rows) == 1:
        return rows[0]
    side = {1: "l", 3: "r"}.get(pile.align, "c" if pile.align == 2 else "l")
    return rf"\begin{{array}}{{{side}}}" + r" \\ ".join(rows) + r"\end{array}"


def _line(items: list[_Char | _Template | _Pile | _Matrix]) -> str:
    out: list[str] = []
    i = 0
    while i < len(items):
        item = items[i]
        if isinstance(item, _Char):
            # Letters typed as words stay upright together: "mol", "sin", "NaCl".
            word = ""
            while (
                i < len(items)
                and isinstance(ch := items[i], _Char)
                and not ch.marks
                and ch.face in {_TEXT, _FUNCTION}
                and (chr(ch.code).isalpha() or (word and ch.code in _ROOM))
            ):
                word += " " if ch.code in _ROOM else chr(ch.code)
                i += 1
            if word:
                out.append(_word(word))
                continue
            out.append(_char(item))
        elif isinstance(item, _Template):
            out.append(_template(item))
        elif isinstance(item, _Pile):
            out.append(_pile(item))
        else:
            cells = [_line(cell.items) for cell in item.cells]
            rows = [" & ".join(cells[n : n + item.columns]) for n in range(0, len(cells), item.columns)]
            side = {1: "l", 3: "r"}.get(item.align, "c")
            out.append(rf"\begin{{array}}{{{side * item.columns}}}" + r" \\ ".join(rows) + r"\end{array}")
        i += 1
    return "".join(out)


def _word(word: str) -> str:
    name = word.strip()
    if name in FUNCTION_NAMES:
        return rf"\{name} "
    if name.isascii() and " " not in word:
        return rf"\mathrm{{{word}}}"
    return rf"\text{{{escape_text(word)}}}"


def _char(char: _Char) -> str:
    if char.code in _SPACES:
        return _SPACES[char.code]
    if char.code in _ROOM:
        return "~"
    if 0xE000 <= char.code <= 0xF8FF or char.code < 0x20:
        raise _NotRead  # a sign of MathType's own fonts with no public meaning
    tex, guessed = escape_math(chr(char.code))
    if guessed:
        raise _NotRead
    if char.face == _VECTOR:
        tex = rf"\mathbf{{{tex}}}"
    elif char.face in {_TEXT, _FUNCTION} and chr(char.code).isalpha():
        tex = rf"\mathrm{{{tex}}}"
    primes = ""
    for mark in char.marks:
        if mark in _PRIMES:
            primes += _PRIMES[mark]
        elif mark in _OVER:
            tex = rf"{_OVER[mark]}{{{tex}}}"
        else:
            raise _NotRead
    return tex + primes


def _slot(t: _Template, n: int) -> str:
    return _tex(t.slots[n]) if n < len(t.slots) else ""


def _limits(under: str, over: str) -> str:
    # A degree sign alone up there is raised already.
    over = r"\circ " if over == UNICODE_TO_LATEX["°"] else over
    return (f"_{{{under}}}" if under else "") + (f"^{{{over}}}" if over else "")


def _fence_sign(t: _Template, n: int, usual: str, there: bool) -> str:
    sign = usual
    if n < len(t.slots) and isinstance(ch := t.slots[n], _Char) and ch.code < 0xE000:
        sign = chr(ch.code)
    if not there:
        return "."
    if sign not in DELIMITERS:
        raise _NotRead
    return DELIMITERS[sign]


def _template(t: _Template) -> str:
    kind, v = t.kind, t.variation
    if kind in _FENCES:
        left, right = _FENCES[kind]
        first = _fence_sign(t, 1, left, bool(v & 1))
        # The sign of the right side comes next, or first when there is no left one.
        last = _fence_sign(t, 2 if v & 1 else 1, right, bool(v & 2))
        return rf"\left{first}{_slot(t, 0)}\right{last}"
    if kind == 9:
        signs = {0: "(", 1: ")", 2: "[", 3: "]"}
        begin, end = signs.get(v & 0x0F), signs.get(v >> 4 & 0x0F)
        if begin is None or end is None:
            raise _NotRead
        return rf"\left{begin}{_slot(t, 0)}\right{end}"
    if kind == 10:
        index = _slot(t, 1)
        return (rf"\sqrt[{index}]" if index else r"\sqrt") + f"{{{_slot(t, 0)}}}"
    if kind == 11:
        if v & 2:
            return f"{{{_slot(t, 0)}}}/{{{_slot(t, 1)}}}"
        return rf"\frac{{{_slot(t, 0)}}}{{{_slot(t, 1)}}}"
    if kind in {12, 13}:
        if v & 1:
            raise _NotRead  # a double line
        return rf"\{'underline' if kind == 12 else 'overline'}{{{_slot(t, 0)}}}"
    if kind == 14:
        return _arrow(t)
    if kind in _BIG:
        sign = _INTEGRALS.get(v & 3, r"\int") if kind == 15 else _BIG[kind]
        if kind == 15 and v & 0x0C:
            sign = r"\oint"
        under, over = _slot(t, 1), _slot(t, 2)
        # Limits straight above and below, as the author set them.
        place = r"\limits" if kind in {15, 21} and v & 0x40 else ""
        return sign + (place if under or over else "") + _limits(under, over) + f" {_slot(t, 0)}"
    if kind == 23:
        name = _slot(t, 0).strip()
        # "lim" knows where its limits go; anything else has to be told.
        name = name if name.removeprefix("\\") in FUNCTION_NAMES else rf"\mathop{{{name}}}"
        return rf"{name}\limits{_limits(_slot(t, 1), _slot(t, 2))}"
    if kind in {24, 25}:
        if kind == 25:
            raise _NotRead  # KaTeX has no square one
        note = _slot(t, 1)
        name, limits = ("over", _limits("", note)) if v & 1 else ("under", _limits(note, ""))
        return rf"\{name}brace{{{_slot(t, 0)}}}{limits}"
    if kind in {27, 28, 29}:
        lead = "{}" if v & 1 else ""  # in front of the letter, as in an isotope
        return lead + _limits(_slot(t, 0), _slot(t, 1))
    if kind == 31:
        if v & ~3:
            raise _NotRead  # below the letters, or with half a head
        vector = {1: "overleftarrow", 2: "overrightarrow", 3: "overleftrightarrow"}.get(v & 3)
        if vector is None:
            raise _NotRead
        return rf"\{vector}{{{_slot(t, 0)}}}"
    if kind in {32, 33, 34}:
        return rf"\{('widetilde', 'widehat', 'overgroup')[kind - 32]}{{{_slot(t, 0)}}}"
    if kind == 37:
        return rf"\boxed{{{_slot(t, 0)}}}"
    raise _NotRead


def _arrow(t: _Template) -> str:
    sides = t.variation & 0x30
    if t.variation & 3 == 0:
        name = {0x10: "xleftarrow", 0x20: "xrightarrow", 0x30: "xleftrightarrow"}.get(sides)
    else:
        name = {1: "xrightleftarrows", 2: "xrightleftharpoons"}.get(t.variation & 3) if not sides else None
    if name is None:
        raise _NotRead
    below = _slot(t, 1)
    return rf"\{name}" + (f"[{below}]" if below else "") + f"{{{_slot(t, 0)}}}"


def read_mathtype(ole: bytes) -> str | None:
    """LaTeX of the formula, or None when any part of it is not understood."""
    try:
        native = _native_stream(ole)
        if native is None or len(native) < 28:
            return None
        records = _Records(native[struct.unpack_from("<H", native, 0)[0] :])
        records.header()
        latex = "".join(_tex(i) if isinstance(i, _Line | _Pile | _Char) else _line([i]) for i in records.objects())
        return latex.strip(" ~") or None
    except (_NotRead, struct.error, IndexError):
        return None
