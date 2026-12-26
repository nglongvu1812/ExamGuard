"""Read an answer table: across, down, "1.A 2.B", one column per exam code. Only letters that are there."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

PAIR_RE = re.compile(r"(?<![\w,.])(\d{1,3})\s*[.:)\-–]?\s*([A-H])(?!\w)")
_LETTER_RE = re.compile(r"[A-Ha-h]\.?")
_NUMBER_RE = re.compile(r"(?:câu\s*)?(\d{1,3})\s*[.:]?", re.IGNORECASE)
_HEAD_AND_LETTER_RE = re.compile(r"(đáp\s*án|đ/?a|answers?|key)\s*:?\s*([A-H?])", re.IGNORECASE)
_CODE_RE = re.compile(r"(?:mã\s*(?:đề)?\s*)?(\d{3,4})", re.IGNORECASE)


@dataclass
class AnswerKey:
    letters: dict[int, str] = field(default_factory=dict)
    clashes: set[int] = field(default_factory=set)  # given twice, not the same
    unknown_code: bool = False  # several exam codes and no telling which is this one

    def add(self, number: int, letter: str) -> None:
        letter = letter[0].upper()
        if self.letters.setdefault(number, letter) != letter:
            self.clashes.add(number)


def _is_letter(cell: str) -> bool:
    return bool(_LETTER_RE.fullmatch(cell))


def _numbers(row: list[str]) -> list[int | None]:
    return [int(m[1]) if (m := _NUMBER_RE.fullmatch(cell)) else None for cell in row]


def _codes(row: list[str]) -> list[str]:
    found = [_CODE_RE.fullmatch(cell) for cell in row[1:] if cell]
    return [m[1] for m in found if m] if found and all(found) else []


def read_answer_key(rows: list[list[str]], exam_code: str | None = None) -> AnswerKey:
    key = AnswerKey()
    rows = [[cell.strip() for cell in row] for row in rows if any(cell.strip() for cell in row)]
    # "Đáp án C   A   B" in a PDF: the first letter stands close to the heading of its row.
    heads = [_HEAD_AND_LETTER_RE.fullmatch(row[0]) if len(row) > 1 else None for row in rows]
    rows = [[m[1], m[2], *row[1:]] if m else row for m, row in zip(heads, rows, strict=True)]
    i = 0
    while i < len(rows):
        row = rows[i]
        following = rows[i + 1] if i + 1 < len(rows) else []
        codes = _codes(row)
        if codes and following and _numbers(following)[0] is not None and any(map(_is_letter, following[1:])):
            # Codes across, questions down.
            i += 1
            column = codes.index(exam_code) + 1 if exam_code in codes else 1 if len(codes) == 1 else None
            while i < len(rows) and (number := _numbers(rows[i])[0]) is not None:
                if column is None:
                    key.unknown_code = True
                elif len(rows[i]) == len(codes) + 1 and _is_letter(rows[i][column]):
                    key.add(number, rows[i][column])
                i += 1
            continue
        numbers = _numbers(row)
        if sum(n is not None for n in numbers) >= 2 or (len(row) == 2 and numbers[1] is not None):
            # Questions across, with one row of letters below, or one for every code.
            answers = []
            while i + 1 < len(rows) and any(map(_is_letter, rows[i + 1])):
                first = _numbers(rows[i + 1])[0]
                if first is not None and (first < 100 or numbers[0] is not None):
                    break  # "12  A" is a question with its answer; "102  A" under question numbers is an exam code
                i += 1
                answers.append(rows[i])
            if len(answers) > 1:
                own = [a for a in answers if exam_code and (m := _CODE_RE.fullmatch(a[0])) and m[1] == exam_code]
                key.unknown_code = key.unknown_code or not own
                answers = own
            for letters in answers:
                if len(letters) == len(row):  # otherwise nobody can tell which letter is whose
                    for n, cell in zip(numbers, letters, strict=True):
                        if n is not None and _is_letter(cell):
                            key.add(n, cell)
            if answers or sum(n is not None for n in numbers) == len(row):
                i += 1
                continue
        for number_text, letter in PAIR_RE.findall("  ".join(row)):
            key.add(int(number_text), letter)
        i += 1
    for number in key.clashes:
        del key.letters[number]
    return key
