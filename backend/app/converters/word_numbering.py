"""The numbers Word writes itself ("Câu 1.", "A."): they are list settings, not text in the paragraph."""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field

from lxml import etree

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_ROMAN = [(100, "c"), (90, "xc"), (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")]


def _roman(n: int) -> str:
    out = ""
    for value, sign in _ROMAN:
        out += sign * (n // value)
        n %= value
    return out


def _letters(n: int) -> str:
    # Word goes on after Z with AA, BB, CC.
    return chr(97 + (n - 1) % 26) * ((n - 1) // 26 + 1)


def _shown(n: int, fmt: str) -> str | None:
    if fmt in {"decimal", "decimalZero"}:
        return f"{n:02d}" if fmt == "decimalZero" else str(n)
    if n < 1:
        return None
    if fmt in {"upperLetter", "lowerLetter"}:
        return _letters(n).upper() if fmt == "upperLetter" else _letters(n)
    if fmt in {"upperRoman", "lowerRoman"}:
        return _roman(n).upper() if fmt == "upperRoman" else _roman(n)
    return None


def _val(node: etree._Element | None, default: str = "") -> str:
    return default if node is None else str(node.get(f"{W}val", default))


def _int(text: str, default: int) -> int:
    return int(text) if re.fullmatch(r"-?\d{1,6}", text) else default


@dataclass
class _Level:
    start: int
    fmt: str
    text: str


@dataclass
class _List:
    name: str  # lists that share an abstract list go on counting together
    levels: dict[int, _Level]
    restarts: dict[int, int]


@dataclass
class WordNumbering:
    lists: dict[str, _List] = field(default_factory=dict)
    styles: dict[str, tuple[str, int]] = field(default_factory=dict)
    counts: dict[tuple[str, int], int] = field(default_factory=dict)
    _restarted: set[tuple[str, int]] = field(default_factory=set)

    def label(self, paragraph: etree._Element) -> str:
        """What Word prints in front of this paragraph, such as "Câu 3." Call once per paragraph, in order."""
        props = paragraph.find(f"{W}pPr")
        if props is None:
            return ""
        list_id, level = self.styles.get(_val(props.find(f"{W}pStyle")), ("", 0))
        own = props.find(f"{W}numPr")
        if own is not None:
            list_id = _val(own.find(f"{W}numId"), list_id)
            level = _int(_val(own.find(f"{W}ilvl")), level)
        used = self.lists.get(list_id)
        if used is None or level not in used.levels:
            return ""
        spec = used.levels[level]
        key = (used.name, level)
        if level in used.restarts and (list_id, level) not in self._restarted:
            self._restarted.add((list_id, level))
            self.counts[key] = used.restarts[level]
        else:
            self.counts[key] = self.counts.get(key, spec.start - 1) + 1
        for name, deeper in list(self.counts):
            if name == used.name and deeper > level:
                del self.counts[(name, deeper)]

        def number(match: re.Match[str]) -> str:
            i = int(match.group(1)) - 1
            other = used.levels.get(i)
            if other is None:
                return ""
            return _shown(self.counts.get((used.name, i), other.start), other.fmt) or ""

        if spec.fmt in {"bullet", "none"}:
            return ""
        return re.sub(r"%(\d)", number, spec.text).strip()


def _based_on(styles: etree._Element) -> dict[str, tuple[str, int]]:
    own: dict[str, tuple[str, int]] = {}
    parent: dict[str, str] = {}
    for style in styles.iter(f"{W}style"):
        name = str(style.get(f"{W}styleId", ""))
        parent[name] = _val(style.find(f"{W}basedOn"))
        num = style.find(f"{W}pPr/{W}numPr")
        if num is not None and num.find(f"{W}numId") is not None:
            own[name] = (_val(num.find(f"{W}numId")), _int(_val(num.find(f"{W}ilvl")), 0))
    found = {}
    for name in parent:
        at, seen = name, set()
        while at and at not in own and at not in seen:
            seen.add(at)
            at = parent.get(at, "")
        if at in own:
            found[name] = own[at]
    return found


def read_word_numbering(zf: zipfile.ZipFile, parser: etree.XMLParser) -> WordNumbering:
    names = set(zf.namelist())
    if "word/numbering.xml" not in names:
        return WordNumbering()
    root = etree.fromstring(zf.read("word/numbering.xml"), parser=parser)

    def read_level(node: etree._Element) -> _Level:
        return _Level(
            start=_int(_val(node.find(f"{W}start")), 1),
            fmt=_val(node.find(f"{W}numFmt"), "decimal"),
            text=_val(node.find(f"{W}lvlText")),
        )

    abstract = {
        str(node.get(f"{W}abstractNumId")): {
            _int(str(lvl.get(f"{W}ilvl", "0")), 0): read_level(lvl) for lvl in node.findall(f"{W}lvl")
        }
        for node in root.findall(f"{W}abstractNum")
    }
    lists: dict[str, _List] = {}
    for num in root.findall(f"{W}num"):
        base = _val(num.find(f"{W}abstractNumId"))
        levels = dict(abstract.get(base, {}))
        restarts: dict[int, int] = {}
        for change in num.findall(f"{W}lvlOverride"):
            i = _int(str(change.get(f"{W}ilvl", "0")), 0)
            whole = change.find(f"{W}lvl")
            if whole is not None:
                levels[i] = read_level(whole)
            start = change.find(f"{W}startOverride")
            if start is not None:
                restarts[i] = _int(_val(start), 1)
        lists[str(num.get(f"{W}numId"))] = _List(base, levels, restarts)
    styles: dict[str, tuple[str, int]] = {}
    if "word/styles.xml" in names:
        styles = _based_on(etree.fromstring(zf.read("word/styles.xml"), parser=parser))
    return WordNumbering(lists=lists, styles=styles)
