"""Where one exam of a file ends and the next begins, its parts, and the answers printed after it.

National exams since 2025 have three parts, each numbered from 1: choices, true or false, short answers. This
module finds them by their headings before the layout model looks at single lines. A file without such headings
is left as it is.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from app.converters.answer_key import PAIR_RE, AnswerKey, read_answer_key
from app.converters.docx_adapter import ExtractedElement
from app.converters.layout_atoms import read_mark

CHOICE, TRUE_FALSE, SHORT = "single_choice", "true_false", "short_answer"

_EXAM_RE = re.compile(r"\s*đề(?:\s+(?:thi|ôn|tập|luyện|số|thử))*\s*[:.]?\s*(\d{1,2})\s*[:.]?\s*", re.IGNORECASE)
_BACK_RE = re.compile(
    r"\W*(?:(?:[A-E]|[IVX]+)\s*[.)]\s*)?(?:bảng\s+)?(?:đáp\s*án|lời\s+giải|hướng\s+dẫn\s+(?:giải|chấm)|answer\s*keys?)"
    r"(?:\s+[^\W\d_]{2,}){0,8}\s*[:.]?\s*",
    re.IGNORECASE,
)
# "PHẢN" and "PHAN": what is read from a scan.
_PART_RE = re.compile(r"\s*(?:ph[ầảâa]n|part)\s*(?-i:([IVX]{1,4})|(\d)|([A-D]))\b", re.IGNORECASE)
# "II. Câu hỏi đúng/sai": a heading only when it names a kind of question.
_ROMAN_RE = re.compile(r"\s*([IVX]{1,4})\s*[.:)\-–]\s*")
_ROMANS = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5}
_KIND_RES = (
    (re.compile(r"tự\s+luận", re.IGNORECASE), CHOICE),  # written answers: the teacher is told they have no options
    (
        re.compile(r"đúng\s*(?:/|hay|hoặc|,|[-–])?\s*sai|\ba\)\s*,\s*b\)|true\s*(?:/|or)\s*false", re.IGNORECASE),
        TRUE_FALSE,
    ),
    (re.compile(r"trả\s+lời\s+ngắn|điền\s+(?:đáp\s*án|kết\s*quả)|short\s+answer", re.IGNORECASE), SHORT),
    (re.compile(r"phương\s*án|một\s+đáp\s*án|lựa\s+chọn|multiple\s+choice|trắc\s+nghiệm", re.IGNORECASE), CHOICE),
)
_UPPER_OPTION_RE = re.compile(r"(?:^|\s)[(\[]?[A-D]\s?[.):/\]]", re.MULTILINE)
_STATEMENT_RE = re.compile(r"^\s*[a-d]\s?\)", re.MULTILINE | re.IGNORECASE)

_TRUTH = r"(đúng|sai|đ|s)(?!\w)"
_TRUTH_RE = re.compile(rf"\W*{_TRUTH}\W*", re.IGNORECASE)
_SAID_RE = re.compile(rf"(?:^|(?<=[\s;,(]))([a-d])\s*[).:\-–]\s*{_TRUTH}", re.IGNORECASE)
_LETTER_CELL_RE = re.compile(r"\(?([a-d])\s*[).]?", re.IGNORECASE)
_NUMBERS_RE = re.compile(r"\s*(?:câu|question)(?:\s+\d{1,3}){2,}\s*", re.IGNORECASE)
_NUMBER_CELL_RE = re.compile(r"(?:câu\s*)?(\d{1,3})\s*[.:]?", re.IGNORECASE)
_CHOICE = r"(?:\bchọn(?:\s+đáp\s*án)?|\bđáp\s*án(?:\s+đúng)?|\banswer)\s*(?:là)?\s*[:.]?\s*(?-i:([A-D]))"
# "Đáp án B không chia động từ" and "chọn B hoặc D" say nothing yet.
_CHOSEN_RE = re.compile(_CHOICE + r"\s*(?:[.;:)]|$)", re.IGNORECASE)
_CONCLUSION_RE = re.compile(r"\W*(?:vậy\W*)?" + _CHOICE + r"\W*", re.IGNORECASE)
_VALUE = r"([-−–]?\d+(?:[.,]\d+)?)(?![\w,.]*\d)"
_VALUE_RE = re.compile(rf"(?:đáp\s*(?:án|số)|trả\s+lời)\s*(?:là|bằng|[:=])\s*{_VALUE}", re.IGNORECASE)


@dataclass
class Part:
    kind: str
    elements: list[ExtractedElement]


@dataclass
class ExamText:
    name: str | None
    parts: list[Part]
    back: list[ExtractedElement] = field(default_factory=list)


@dataclass
class PartKey:
    """The answers of one part, by question number. What is given twice and differently is in ``clashes``."""

    letters: AnswerKey = field(default_factory=AnswerKey)
    truths: dict[int, dict[int, bool]] = field(default_factory=dict)
    values: dict[int, str] = field(default_factory=dict)
    clashes: set[int] = field(default_factory=set)

    def add_truth(self, number: int, statement: int, word: str) -> None:
        true = word[0].lower() == "đ"
        if self.truths.setdefault(number, {}).setdefault(statement, true) != true:
            self.clashes.add(number)

    def add_value(self, number: int, value: str) -> None:
        value = value.strip()
        if value and plain_number(self.values.setdefault(number, value)) != plain_number(value):
            self.clashes.add(number)


def plain_number(text: str) -> str:
    """One spelling for the same short answer: "−1,50", "-1.5" and " -1,5 " are all "-1.5"."""
    text = re.sub(r"\s+", "", text).replace("−", "-").replace("–", "-").replace(",", ".").lower()
    if not re.fullmatch(r"[-+]?\d+(?:\.\d+)?", text):
        return text
    sign = "-" if text[0] == "-" else ""
    whole, _, rest = text.lstrip("+-").partition(".")
    whole, rest = whole.lstrip("0") or "0", rest.rstrip("0")
    text = f"{whole}.{rest}" if rest else whole
    return text if text == "0" else sign + text


# ---------------------------------------------------------------- cutting the file


def _rows(element: ExtractedElement) -> list[list[str]]:
    if element.table is not None:
        return [[cell.plain_text for cell in row] for row in element.table.rows]
    return [[element.paragraph.plain_text]] if element.paragraph is not None else []


def _heading(element: ExtractedElement) -> str:
    """The text when the element is one line or one framed line, else nothing."""
    cells = [c for row in _rows(element) for c in row if c.strip()]
    return cells[0].strip() if len(cells) == 1 else ""


def _question_numbers(elements: list[ExtractedElement]) -> tuple[list[int | None], bool]:
    """The number each element starts a question with, and whether "Câu" or the like says that it is one."""
    texts = [next((c for row in _rows(e) for c in row if c.strip()), "") for e in elements]
    # "Câu   1   2   3" and "Câu 1: A, Câu 2: C" are answer tables.
    marks = [read_mark("" if _NUMBERS_RE.fullmatch(t) or _is_all_pairs(t) else t) for t in texts]
    by_word = sum(m.kind == "word" for m in marks) >= 2
    kind = "word" if by_word else "num"
    return [m.number if m.kind == kind else None for m in marks], by_word


def _exam_number(element: ExtractedElement) -> int | None:
    first = next((c for row in _rows(element)[:1] for c in row if c.strip()), "")
    m = _EXAM_RE.fullmatch(first.split("\n")[0])
    return int(m[1]) if m else None


def _is_back(element: ExtractedElement) -> bool:
    text = _heading(element)
    return len(text) < 90 and bool(_BACK_RE.fullmatch(text))


def _back_start(elements: list[ExtractedElement], *, sure: bool) -> int:
    """Index of the heading over the answers and solutions of the whole exam."""
    numbers, _ = _question_numbers(elements)
    asked = False
    for i, element in enumerate(elements):
        if numbers[i] is not None:
            asked = True
        elif asked and _is_back(element):
            following = next((n for n in numbers[i + 1 :] if n is not None), None)
            if following == 1 or (following is None and sure):
                return i
            if following is not None:
                break  # solutions under every question
    return len(elements)


def _part_number(element: ExtractedElement) -> int | None:
    text = _heading(element)
    m = _PART_RE.match(text)
    if m is None:
        m = _ROMAN_RE.match(text)
        named = m and len(text) < 200 and any(pattern.search(text) for pattern, _ in _KIND_RES)
        return _ROMANS.get(m[1]) if m and named else None
    if m[1]:
        return _ROMANS.get(m[1])
    return int(m[2]) if m[2] else ord(m[3]) - 64


def _kind_of(heading: str, elements: list[ExtractedElement], before: list[Part]) -> str:
    kind = next((kind for pattern, kind in _KIND_RES if pattern.search(heading)), None)
    if kind is not None or not before:
        return kind or CHOICE
    text = "\n".join("\n".join(row) for e in elements for row in _rows(e))
    questions = sum(n is not None for n in _question_numbers(elements)[0])
    if len(_UPPER_OPTION_RE.findall(text)) >= 2 * max(1, questions):
        return CHOICE
    if len(_STATEMENT_RE.findall(text)) >= 2 * max(1, questions):
        return TRUE_FALSE
    return SHORT if any(p.kind == TRUE_FALSE for p in before) else CHOICE


def _split_parts(elements: list[ExtractedElement]) -> list[Part]:
    starts = [i for i, e in enumerate(elements) if _part_number(e) is not None]
    if not starts:
        return [Part(CHOICE, elements)]
    # Sometimes a scan loses the heading of a part, and only its numbers start again.
    numbers, by_word = _question_numbers(elements)
    last = 0
    for i, number in enumerate(numbers if by_word else []):
        if i in starts:
            last = 0
        elif number is not None:
            if number == 1 and last >= 2:
                starts.append(i)
            last = number
    starts.sort()
    if any(n is not None for n in numbers[: starts[0]]):
        starts.insert(0, 0)
    starts[0] = 0
    parts: list[Part] = []
    for start, end in zip(starts, [*starts[1:], len(elements)], strict=True):
        own = elements[start:end]
        first = next((i for i, n in enumerate(numbers[start:end]) if n is not None), None)
        if first is None and parts:
            parts[-1].elements.extend(own)
            continue
        heading = "\n".join(c for e in own[:first] for row in _rows(e) for c in row)
        kind = _kind_of(heading, own, parts)
        if parts and parts[-1].kind == kind == CHOICE:
            parts[-1].elements.extend(own)  # the model knows headings between groups of choices
        else:
            parts.append(Part(kind, own))
    return parts or [Part(CHOICE, elements)]


def _exam(name: str | None, elements: list[ExtractedElement], more: list[ExtractedElement]) -> ExamText:
    """``more`` are answers found elsewhere in the file."""
    whole = _split_parts(elements)
    special = len(whole) > 1 or whole[0].kind != CHOICE
    at = _back_start(elements, sure=special or bool(more))
    if at == len(elements):
        return ExamText(name, whole if special else [Part(CHOICE, elements)], more)
    return ExamText(name, _split_parts(elements[:at]), elements[at:] + more)


def split_exams(elements: list[ExtractedElement]) -> list[ExamText]:
    numbered = [(i, n) for i, e in enumerate(elements) if (n := _exam_number(e)) is not None]
    numbers = [n for _, n in numbered]
    first = list(dict.fromkeys(numbers))
    if len(first) < 2 or first != list(range(first[0], first[0] + len(first))):
        return [_exam(None, elements, [])]
    fronts: dict[int, list[ExtractedElement]] = {}
    backs: dict[int, list[ExtractedElement]] = {n: [] for n in first}
    ends = [*(i for i, _ in numbered[1:]), len(elements)]
    for (start, number), end in zip(numbered, ends, strict=True):
        if number in fronts:
            backs[number].extend(elements[start:end])
        else:
            fronts[number] = elements[start:end]
    return [_exam(f"Đề {n}", own, backs[n]) for n, own in fronts.items()]


# ---------------------------------------------------------------- the answers after an exam


def _back_blocks(elements: list[ExtractedElement]) -> Iterator[tuple[ExtractedElement, list[list[str]], bool]]:
    """What stands after the exam: an element, its rows, and whether they are a table.

    A PDF has no tables, only lines with wide gaps; two such lines of short cells or more make one.
    """
    waiting: list[tuple[ExtractedElement, list[str]]] = []

    def flush() -> Iterator[tuple[ExtractedElement, list[list[str]], bool]]:
        if len(waiting) > 1:
            yield waiting[0][0], [cells for _, cells in waiting], True
        else:
            yield from ((e, [["   ".join(cells)]], False) for e, cells in waiting)
        waiting.clear()

    for element in elements:
        rows = [[c.strip() for c in row] for row in _rows(element) if any(c.strip() for c in row)]
        if element.table is None and rows:
            cells = re.split(r"\s{2,}", rows[0][0])
            if len(cells) >= 3 and max(map(len, cells)) <= 14 and not any(_SAID_RE.match(c) for c in cells):
                waiting.append((element, cells))
                continue
        yield from flush()
        if rows:
            yield element, rows, element.table is not None and len(rows) * len(rows[0]) > 1
    yield from flush()


def _is_all_pairs(line: str) -> bool:
    """ "1.A 2.B", "Câu 1: A, Câu 2: C" or "Câu 4: A", with nothing else but a word or two."""
    pairs = len(PAIR_RE.findall(line))
    rest = re.sub(r"câu|question|\W", "", PAIR_RE.sub("", line), flags=re.IGNORECASE)
    return pairs > 0 and len(rest) < (12 if pairs > 2 else 1)


def _table_shapes(rows: list[list[str]]) -> set[str]:
    """What kinds of part this table can hold the answers of."""
    cells = [c.strip() for row in rows for c in row if c.strip()]
    truths = sum(bool(_TRUTH_RE.fullmatch(c)) for c in cells)
    letters = sum(bool(re.fullmatch(r"(?:\d{1,3}\s*[.:)\-–]?\s*)?[A-D]", c)) for c in cells)
    if truths >= 2:
        return {TRUE_FALSE}
    return {CHOICE} if letters >= 2 else {SHORT}


def _truth_word(cell: str) -> str | None:
    m = _TRUTH_RE.fullmatch(cell)
    return m[1] if m else None


def _read_truth_table(key: PartKey, rows: list[list[str]], question: int | None) -> None:
    head = rows[0]
    across = [ord(m[1].lower()) - 97 if (m := _LETTER_CELL_RE.fullmatch(c)) else None for c in head]
    if sum(s is not None for s in across) >= 2:
        for row in rows[1:]:
            if m := _NUMBER_CELL_RE.fullmatch(row[0]):
                for statement, cell in zip(across, row, strict=False):
                    if statement is not None and (word := _truth_word(cell)):
                        key.add_truth(int(m[1]), statement, word)
        return
    numbers = [int(m[1]) if (m := _NUMBER_CELL_RE.fullmatch(c)) else None for c in head]
    for row in rows:
        letter = _LETTER_CELL_RE.fullmatch(row[0])
        if letter is None:
            continue
        statement = ord(letter[1].lower()) - 97
        if any(n is not None for n in numbers):
            for number, cell in zip(numbers, row, strict=False):
                if number is not None and (word := _truth_word(cell)):
                    key.add_truth(number, statement, word)
        elif question is not None and len(row) > 1 and (word := _truth_word(row[1])):
            key.add_truth(question, statement, word)  # "Ý | Đ/S | Giải thích" under "Câu 1"


def _read_value_table(rows: list[list[str]]) -> list[tuple[int, str]]:
    """Question numbers with what stands under them, or next to them."""
    out: list[tuple[int, str]] = []
    for at, row in enumerate(rows):
        numbers = [int(m[1]) if (m := _NUMBER_CELL_RE.fullmatch(c)) else None for c in row]
        below = rows[at + 1] if at + 1 < len(rows) else []
        heading = not _NUMBER_CELL_RE.fullmatch(row[0])
        if (
            heading
            and sum(n is not None for n in numbers) >= 2
            and re.match(r"đáp|đ/?a|trả\s+lời|kq", below[0] if below else "", re.I)
        ):
            out += [(n, v) for n, v in zip(numbers, below, strict=False) if n is not None]
        elif (
            not heading and at and len(row) >= 2 and re.search(r"đáp|đ/?a|trả\s+lời|kq", rows[0][1], re.IGNORECASE)
        ):
            step = (
                2
                if len(row) % 2 == 0 and re.match(r"câu", rows[0][2] if len(row) > 2 else "", re.IGNORECASE)
                else len(row)
            )
            out += [(n, row[i + 1]) for i in range(0, len(row) - 1, step) if (n := numbers[i]) is not None]
    return [(n, v.strip()) for n, v in out if 0 < len(v.strip()) <= 20]


def read_back(elements: list[ExtractedElement], kinds: list[str], exam_code: str | None) -> list[PartKey]:
    """The answers of every part, only where the file states them plainly."""
    keys = [PartKey() for _ in kinds]
    letter_rows: list[list[list[str]]] = [[] for _ in kinds]
    solved: list[dict[int, set[str]]] = [{} for _ in kinds]
    concluded: list[dict[int, set[str]]] = [{} for _ in kinds]  # "→ Chọn đáp án A", alone on its line
    current: int | None = 0 if len(kinds) == 1 else None
    question: int | None = None
    _, by_word = _question_numbers(elements)

    def part_for(shapes: set[str]) -> int | None:
        if current is not None:
            return current if kinds[current] in shapes else None
        return next((i for i, kind in enumerate(kinds) if kind in shapes), None)

    for element, rows, is_table in _back_blocks(elements):
        number = _part_number(element)
        if number is not None:
            # Part A and part B of the choices may have been read as one.
            current = min(number, len(kinds)) - 1 if len(kinds) > 1 else 0
            question = None
        if is_table:
            shapes = _table_shapes(rows)
            part = part_for(shapes)
            values = _read_value_table(rows)
            if part is not None and kinds[part] == TRUE_FALSE:
                _read_truth_table(keys[part], rows, question)
            elif part is not None and kinds[part] == SHORT:
                for n, value in values:
                    keys[part].add_value(n, value)
            elif part is not None and shapes == {CHOICE}:
                if max(len(c) for row in rows for c in row) <= 14:
                    letter_rows[part] += rows
                for n, value in values:
                    if re.fullmatch(r"[A-Da-d]", value):
                        solved[part].setdefault(n, set()).add(value.upper())
        for line in (ln for row in rows for cell in row for ln in cell.split("\n")):
            mark = read_mark(line)
            if not is_table and _is_all_pairs(line):
                part = part_for({CHOICE})
                if part is not None:
                    letter_rows[part].append([line])
                continue
            bare = not by_word and mark.kind == "num" and mark.number == (question or 0) + 1
            if (mark.kind == "word" or bare) and not is_table:
                if current is None and mark.number == 1:
                    current = 0
                elif question is not None and mark.number == 1 and question > 1 and current is not None:
                    current = min(current + 1, len(kinds) - 1) if number is None else current
                question = mark.number
                line = line[mark.end :]
            if current is None:
                continue
            kind = kinds[current]
            if question is None:
                continue
            if kind == CHOICE:
                if m := _CONCLUSION_RE.fullmatch(line):
                    concluded[current].setdefault(question, set()).add(m[1])
                for m in _CHOSEN_RE.finditer(line):
                    solved[current].setdefault(question, set()).add(m[1])
            elif kind == TRUE_FALSE:
                said = _SAID_RE.findall(line)
                # A single "b) S" may as well be about an area S.
                if len(said) > 1 or (said and len(said[0][1]) > 1 and _SAID_RE.match(line.lstrip())):
                    for letter, word in said:
                        keys[current].add_truth(question, ord(letter.lower()) - 97, word)
            else:
                for m in _VALUE_RE.finditer(line):
                    keys[current].add_value(question, m[1])
    for key, own, said_inside, last_words in zip(keys, letter_rows, solved, concluded, strict=True):
        chosen = {**said_inside, **last_words}
        key.letters = read_answer_key(own, exam_code)
        for n, letters in chosen.items():
            for letter in letters:
                # The table already gives two letters for this question, or gives another one.
                if n in key.letters.clashes or key.letters.letters.setdefault(n, letter) != letter:
                    key.letters.clashes.add(n)
        for n in key.letters.clashes:
            key.letters.letters.pop(n, None)
    return keys
