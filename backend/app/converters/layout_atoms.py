"""Cut an exam into pieces that may start a question, an option and so on, and describe each piece in numbers."""

from __future__ import annotations

import re
import unicodedata
import zlib
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from itertools import groupby

import numpy as np
from app.converters.docx_adapter import ContentBlock, ExtractedElement, ExtractedParagraph

# What the model says a piece is. See docs/superpowers/plans/2026-12-26-ai-doc-de.md.
LABELS = "QOSIHNKAE"
HASH_SIZE = 768
OBJECT = "\ufffc"  # stands for a formula or a picture

_END = r"(?=$|\s|[^\W\d_]|[\d(\[\-+−√∠" + OBJECT + r"\"“‘'.…_])"
_QUESTION_WORD = (
    r"(?P<word>câu\s+hỏi\s+số|câu\s+hỏi|câu\s+số|câu|cau|question|bài\s+tập|bài|ví\s+dụ)\s*(?P<wnum>\d{1,3})"
    r"(?:\s*(?:\[[^\]\n]{1,8}\]|\((?:\d+(?:[.,]\d+)?\s*(?:đ|điểm|points?)|[A-ZĐ]{2,4})\))){0,2}"
    r"(?P<wpunct>\s*[.:)/\-–]{0,2})(?:\s*\[[^\]\n]{1,8}\])?(?:\s*\(\d+(?:[.,]\d+)?\s*(?:đ|điểm|points?)\)\s*[:.]?)?"
)
_LINE_MARK_RE = re.compile(
    r"\s*(?P<star>[*#✓✔]\s?)?(?:" + _QUESTION_WORD + r"(?:(?<=[.:)/\]\-–])|(?!\w))"
    r"|(?P<num>\d{1,3})\s*(?P<npunct>[.)/:])(?!\d)"
    r"|(?P<bnum>[(\[]\d{1,3}[)\]])"
    r"|(?P<roman>[IVX]{1,4})\s*(?P<rpunct>[.):/])(?=\s|$)"
    r"|(?P<open>[(\[])?(?P<letter>[A-Ha-h])\s?(?P<lpunct>[.):/\]][.):]?|[-–](?=\s))" + _END +
    r"|(?P<bullet>[-–•+●▪])\s+)",
    re.IGNORECASE,
)
_ANSWER = (
    r"(?:đáp\s*án(?:\s+đúng)?|answer|key|(?:=>|⇒|→)?\s*(?:vậy\s+)?chọn(?:\s+đáp\s*án)?)"
    r"\s*(?:là)?\s*[:.]?\s*[A-H](?![\w])"
)
_SOLVE = r"(?:lời\s+giải|hướng\s+dẫn\s+giải|giải\s+thích|giải\s+chi\s+tiết|hdg)\b"
# Where a new part may start in the middle of a line.
_INSIDE_RE = re.compile(
    r"(?<=\s)(?:(?P<opt>(?:[*#✓✔]\s?)?(?:[(\[][A-Ha-h][)\]]|[A-Ha-h]\s?[.):/]\)?)" + _END + r"|[A-H]\s[-–]\s)"
    r"|(?P<q>(?i:câu|question|bài)\s*\d{1,3}\s*[.:)/])"
    rf"|(?P<ans>(?i:{_ANSWER}))|(?P<sol>(?i:{_SOLVE})))"
)

_WORDS = {
    "solution": _SOLVE + r"|^\s*giải\s*[:.]?\s*$|^\s*giải\s*:",
    "answer": _ANSWER,
    "key": r"đáp\s*án|answer\s*key|bảng\s+trả\s+lời",
    "end": r"^\W*(?:hết|the\s+end|end)\W*$",
    "page": r"trang\s*\d|page\s*\d|^\W*\d{1,2}\W*$|mã\s*đề",
    "person": r"họ\s*(?:và|,)?\s*tên|số\s+báo\s+danh|\blớp\s*[:.]|thí\s+sinh\s+không|giám\s+thị|cán\s+bộ\s+coi",
    "front": r"thời\s+gian|kiểm\s+tra|đề\s+thi|kỳ\s+thi|sở\s+giáo|trường\s+th|phòng\s+gd|môn\s*[:.]|năm\s+học",
    "section": r"^\s*(?:phần|part|section)\b|trắc\s+nghiệm|tự\s+luận|trả\s+lời\s+ngắn",
    "shared": r"đọc\s+(?:đoạn|văn)|trả\s+lời\s+(?:các\s+)?câu|read\s+the|mark\s+the\s+letter|choose\s+the"
    r"|dữ\s+kiện\s+sau",
    "truefalse": r"đúng\s*(?:/|hay|hoặc|,)?\s*sai|true\s*(?:/|or)\s*false",
    "asks": r"\?|sau\s+đây|dưới\s+đây|_{3,}|\.{4,}|(?:là|bằng|gì|nào)\s*:?\s*$",
    "range": r"(?:từ|from|questions?|câu)\s*(?:câu\s*)?\d+\s*(?:-|–|đến|to|và|and)\s*(?:câu\s*)?\d+",
    "dots": r"\.{6,}|_{6,}|…{3,}|[―—\-_=*]{8,}",
}
_WORD_RES = {name: re.compile(pattern, re.IGNORECASE) for name, pattern in _WORDS.items()}
SOLUTION_START_RE = re.compile(rf"\s*(?:{_WORDS['solution']}|{_ANSWER})", re.IGNORECASE)
# The letter in "Chọn C." or "SECTION A:" does not start an option.
_NOT_OPTION_RE = re.compile(
    r"(?:^|\s)(?:đáp\s*án(?:\s+đúng)?(?:\s+là)?|chọn|answer|key|section|part|phần|điểm)\s*[:.]?\s*$", re.IGNORECASE
)
# "Dùng thông tin sau cho Câu 2 và Câu 3: ..." speaks about questions and starts none.
_ABOUT_QUESTION_RE = re.compile(r"(?:^|\s)(?:cho|và|từ|đến|tới|của|trong|and|for|from|to)\s*$", re.IGNORECASE)
_ANSWER_BEGUN_RE = re.compile(r"(?:=>|⇒|→|vậy|chọn|\s)*", re.IGNORECASE)  # "Chọn đáp án B" is one piece
_PAIR_RE = re.compile(r"(?<![\w,.])\d{1,3}\s*[.:)\-–]?\s*[A-H](?![\w])")


@dataclass
class Mark:
    kind: str  # word | num | bnum | roman | upper | lower | bullet | ""
    number: int = 0  # 1 for "Câu 1", "A", "a)", "I."
    end: int = 0  # length of the mark, spaces in front included
    punct: str = ""
    star: bool = False


@dataclass
class Atom:
    text: str
    blocks: list[ContentBlock]
    mark: Mark
    paragraph: ExtractedParagraph
    marked: list[bool]  # for every visible character: did the author underline or colour it
    first_of_line: bool = True
    first_of_paragraph: bool = True
    cell: tuple[int, int, int, int, int] | None = None  # table, row, column, rows, columns
    pdf: bool = False


def is_page_furniture(text: str) -> bool:
    """Page numbers, name lines, "HẾT" and the like: safe to leave out of the questions."""
    return any(_WORD_RES[name].search(text) for name in ("page", "person", "end", "front", "dots"))


def _roman_value(text: str) -> int:
    values = {"i": 1, "v": 5, "x": 10}
    digits = [values[c] for c in text.lower()]
    return sum(-d if any(d < e for e in digits[i + 1 :]) else d for i, d in enumerate(digits))


def read_mark(text: str) -> Mark:
    m = _LINE_MARK_RE.match(text)
    if m is None:
        return Mark("")
    star, end = bool(m["star"]), m.end()
    if m["wnum"]:
        return Mark("word", int(m["wnum"]), end, m["wpunct"].strip(), star)
    if m["num"]:
        return Mark("num", int(m["num"]), end, m["npunct"], star)
    if m["bnum"]:
        return Mark("bnum", int(m["bnum"][1:-1]), end, m["bnum"][0], star)
    if m["roman"] and m["roman"].isupper() and (len(m["roman"]) > 1 or m["roman"] in "IVX"):
        return Mark("roman", _roman_value(m["roman"]), end, m["rpunct"], star)
    if m["letter"]:
        kind = "upper" if m["letter"].isupper() else "lower"
        return Mark(kind, ord(m["letter"].lower()) - 96, end, (m["open"] or "") + m["lpunct"], star)
    if m["bullet"]:
        return Mark("bullet", 0, end, m["bullet"], star)
    return Mark("")


# Russian letters that look like А, В, С and Е, typed as the letter of an option.
_LOOKALIKE_RE = re.compile(r"(?<![\u0400-\u04ff\w])[\u0410\u0412\u0421\u0415](?=\s?[.)])")
_LOOKALIKES = str.maketrans("\u0410\u0412\u0421\u0415", "ABCE")


def _plain(text: str) -> str:
    """The same letters always written the same way, so that "Câu" is always the same four letters."""
    return _LOOKALIKE_RE.sub(lambda m: m[0].translate(_LOOKALIKES), unicodedata.normalize("NFC", text))


def _clean(paragraph: ExtractedParagraph) -> ExtractedParagraph:
    if all(_plain(t) == t for t in (str(b.data.get("text", "")) for b in paragraph.blocks)):
        return paragraph
    blocks = [
        b if b.type != "text" else replace(b, data={"text": _plain(b.data["text"])})
        for b in paragraph.blocks
    ]
    clues = [(_plain(text), clue) for text, clue in paragraph.style_clues]
    return replace(paragraph, blocks=blocks, style_clues=clues)


def _cuts(text: str) -> list[tuple[int, bool]]:
    """Where pieces start, and whether that is the start of a line."""
    found = {0: True}
    for i, ch in enumerate(text):
        if ch == "\n" and text[i + 1 :].strip():
            found[i + 1] = True
    for m in _INSIDE_RE.finditer(text):
        line = text[text.rfind("\n", 0, m.start()) + 1 : m.start()]
        inside = (m["opt"] and _NOT_OPTION_RE.search(line)) or (m["ans"] and _ANSWER_BEGUN_RE.fullmatch(line))
        inside = inside or (m["q"] and _ABOUT_QUESTION_RE.search(line))
        if line.strip() and not inside:
            found[m.start()] = False
    return sorted(found.items())


def _with_underlines(text: str, underlined: list[bool]) -> Iterator[ContentBlock]:
    """The text in pieces, so that "the underlined word" can still be seen."""
    start = 0
    for on, group in groupby(underlined):
        piece = text[start : start + len(list(group))]
        start += len(piece)
        # A line drawn under spaces is a gap to fill.
        shown = {"underline": True} if on and any(ch.isalnum() for ch in piece) else {}
        yield ContentBlock(type="text", data={"text": piece, **shown})


def _split(
    paragraph: ExtractedParagraph, cell: tuple[int, int, int, int, int] | None
) -> Iterator[Atom]:
    paragraph = _clean(paragraph)
    view = ""  # the paragraph as one string, each formula or picture being one character
    typed = 0
    spans: list[tuple[int, int, ContentBlock, int]] = []
    for block in paragraph.blocks:
        shown = str(block.data.get("text", "")) if block.type == "text" else OBJECT
        spans.append((len(view), len(view) + len(shown), block, typed))
        typed += len(shown) if block.type == "text" else len(block.typed)
        view += shown
    marks = [
        clue.underline or clue.highlight or clue.colored for text, clue in paragraph.style_clues for _ in text
    ]
    underlines = [clue.underline for text, clue in paragraph.style_clues for _ in text]
    if not view.strip():
        return
    cuts = _cuts(view)
    for i, (start, first) in enumerate(cuts):
        end = cuts[i + 1][0] if i + 1 < len(cuts) else len(view)
        blocks: list[ContentBlock] = []
        marked: list[bool] = []
        for a, b, block, at in spans:
            lo, hi = max(a, start), min(b, end)
            if lo >= hi:
                continue
            if block.type == "text":
                lines = underlines[at + lo - a : at + hi - a]
                blocks.extend(_with_underlines(view[lo:hi], lines + [False] * (hi - lo - len(lines))))
                letters = marks[at + lo - a : at + hi - a]
                letters += [False] * (hi - lo - len(letters))
            else:
                blocks.append(block)
                own = marks[at : at + len(block.typed)]
                letters = [bool(own) and all(own)]
            marked += [m for m, ch in zip(letters, view[lo:hi], strict=True) if not ch.isspace()]
        text = view[start:end]
        yield Atom(
            text=text,
            blocks=blocks,
            mark=read_mark(text),
            paragraph=paragraph,
            marked=marked,
            first_of_line=first,
            first_of_paragraph=i == 0,
            cell=cell,
            pdf=paragraph.source_anchor.startswith("pdf:"),
        )


def cut_into_atoms(elements: list[ExtractedElement]) -> list[Atom]:
    atoms: list[Atom] = []
    for element in elements:
        if element.kind == "paragraph" and element.paragraph is not None:
            atoms.extend(_split(element.paragraph, None))
        elif element.kind == "table" and element.table is not None:
            rows = element.table.rows
            for i, row in enumerate(rows):
                for j, cell in enumerate(row):
                    atoms.extend(_split(cell, (element.table.index, i, j, len(rows), len(row))))
    return atoms


# --- numbers for the model ---------------------------------------------------
_KINDS = ["", "word", "num", "bnum", "roman", "upper", "lower", "bullet"]
_PUNCTS = [".", ")", ":", "/", "(", "["]


@dataclass
class _Seen:
    """The marks met so far, by kind."""

    last: dict[str, int] = field(default_factory=dict)
    where: dict[str, int] = field(default_factory=dict)
    numbers: set[tuple[str, int]] = field(default_factory=set)
    key: int = -1
    solution: int = -1
    truefalse: int = -1
    choice: int = -1


def _shape(text: str) -> str:
    return re.sub(r"\d+", "0", re.sub(r"\s+", " ", text.strip().lower()))[:60]


def describe(atoms: list[Atom]) -> tuple[np.ndarray, np.ndarray]:
    """One row of numbers and up to eight hashed words for every piece."""
    n = len(atoms)
    kinds = Counter(a.mark.kind for a in atoms)
    lines = Counter(_shape(a.text) for a in atoms if a.first_of_line)
    total = max(1, n)
    rows: list[list[float]] = []
    hashes = np.zeros((n, 8), dtype=np.int32)
    seen = _Seen()
    for i, atom in enumerate(atoms):
        mark, text = atom.mark, atom.text
        body = text[mark.end :].strip()
        after = atoms[i + 1].mark if i + 1 < n else Mark("")
        before = atoms[i - 1].mark if i else Mark("")
        letters = sum(ch.isalpha() for ch in body)
        words = {name: bool(p.search(text)) for name, p in _WORD_RES.items()}
        last = seen.last.get(mark.kind, 0)
        gap = i - seen.where.get(mark.kind, -99)
        pairs = len(_PAIR_RE.findall(text))
        cell = atom.cell
        row = [
            *(mark.kind == k for k in _KINDS),
            *(p in mark.punct for p in _PUNCTS),
            mark.star,
            min(mark.number, 8) / 8,
            mark.number == 1,
            mark.kind != "" and mark.number == last + 1,
            mark.kind != "" and mark.number > last + 1,
            mark.kind != "" and mark.number == last,
            mark.kind != "" and (mark.kind, mark.number) in seen.numbers,
            min(gap, 12) / 12,
            after.kind == mark.kind and after.number == mark.number + 1,
            before.kind == mark.kind and before.number == mark.number - 1,
            after.kind in {"upper", "lower"} and after.number == 1,
            seen.last.get("upper", 0) / 8,
            seen.last.get("lower", 0) / 8,
            seen.last.get("num", 0) > 0 and mark.number == seen.last.get("num", 0) + 1,
            atom.first_of_line,
            atom.first_of_paragraph,
            atom.pdf,
            cell is not None,
            cell is not None and cell[1] == 0,
            cell is not None and cell[2] == 0,
            0.0 if cell is None else min(cell[3], 12) / 12,
            0.0 if cell is None else min(cell[4], 12) / 12,
            min(len(body), 200) / 200,
            len(body) == 0,
            len(body) == 1 and body in "ABCDEFGH",
            body.isdigit(),
            sum(ch.isupper() for ch in body) / max(1, letters),
            sum(ch.isdigit() for ch in body) / max(1, len(body)),
            body[:1].islower(),
            body[:1].isupper(),
            OBJECT in text,
            body.endswith("?"),
            body.endswith(":"),
            body.endswith((".", "…")),
            min(pairs, 5) / 5,
            pairs >= 2,
            *words.values(),
            any(atom.marked),
            bool(atom.marked) and all(atom.marked),
            min(lines[_shape(text)] - 1, 3) / 3 if atom.first_of_line else 0.0,
            i / total,
            (n - i) / total,
            *(min(1.0, 4 * kinds[k] / total) for k in ("word", "num", "upper", "lower")),
            kinds["word"] >= 3,
            seen.key >= 0,
            seen.key >= 0 and i - seen.key < 4,
            seen.solution >= 0,
            seen.solution >= 0 and i - seen.solution < 6,
            seen.truefalse > seen.choice,
        ]
        rows.append([float(v) for v in row])
        tokens = re.findall(r"[^\W\d_]+|\d|[^\w\s]", text.lower())[:7]
        tail = re.findall(r"[^\W\d_]+|[^\w\s]", text.lower())[-1:]
        for j, token in enumerate([*tokens, *(["$" + tail[0]] if tail else [])]):
            token = "0" if token.isdigit() else token
            place = min(j, 2) if not token.startswith("$") else 3
            hashes[i, j] = 1 + zlib.crc32(f"{place}:{token}".encode()) % (HASH_SIZE - 1)

        if mark.kind:
            seen.last[mark.kind] = mark.number
            seen.where[mark.kind] = i
            seen.numbers.add((mark.kind, mark.number))
        if mark.kind in {"word", "num"}:
            seen.last["upper"] = seen.last["lower"] = 0
        if words["key"] and not words["answer"] and len(body) < 60:
            seen.key = i
        if words["solution"]:
            seen.solution = i
        if words["section"] or words["truefalse"]:
            if words["truefalse"]:
                seen.truefalse = i
            else:
                seen.choice = i
    return np.array(rows, dtype=np.float32).reshape(n, -1), hashes
