"""What an answer looks like for each kind of question, and how much of the points it earns.

Keys and students' answers are lists of texts for every kind, so they are stored, sent and versioned alike:
- single_choice: ids of options
- true_false: "<id of the statement>:true" or "...:false", at most one for each statement
- short_answer: what is written; a key may accept several ways to write it
"""

from __future__ import annotations

import re
from typing import Any, Literal, get_args

from app.converters.exam_parts import CHOICE, SHORT, TRUE_FALSE, plain_number

QuestionType = Literal["single_choice", "true_false", "short_answer"]
KINDS: tuple[str, ...] = get_args(QuestionType)  # in the order of the parts of a national exam
PART_OF_KIND = dict(zip(KINDS, ("I", "II", "III"), strict=True))
MAX_SHORT_ANSWER = 40

# Share of the points for the number of right statements out of four, as in the national exam since 2025.
FOUR_STATEMENTS = (0.0, 0.1, 0.25, 0.5, 1.0)

_THOUSANDS_RE = re.compile(r"[-−–+]?\d{1,3}(?:\.\d{3})+")


def _clean(answer: list[str]) -> list[str]:
    return list(dict.fromkeys(text for a in answer if (text := re.sub(r"\s+", " ", str(a)).strip())))


def checked_answer(kind: str, options: list[dict[str, Any]], answer: list[str]) -> list[str]:
    """A student's answer, tidied. Raises ValueError when it does not fit the question."""
    clean = _clean(answer)
    if kind == SHORT:
        if len(clean) > 1 or any(len(a) > MAX_SHORT_ANSWER for a in clean):
            raise ValueError("Câu trả lời ngắn chỉ nhận một đáp án, tối đa 40 ký tự.")
        return clean
    ids = [str(o["option_id"]) for o in options]
    if kind == TRUE_FALSE:
        pairs = [a.rpartition(":") for a in clean]
        statements = [p[0] for p in pairs]
        if any(p[2] not in {"true", "false"} for p in pairs) or len(set(statements)) != len(statements):
            raise ValueError("Mỗi ý chỉ chọn một trong hai: đúng hoặc sai.")
        chosen = statements
    else:
        chosen = clean
    if any(oid not in ids for oid in chosen):
        raise ValueError("Phương án lựa chọn không hợp lệ cho câu hỏi này.")
    return clean


def checked_key(kind: str, options: list[dict[str, Any]], key: list[str]) -> list[str]:
    """A key the teacher confirms. Raises ValueError when it does not answer the whole question."""
    clean = _clean(key)
    if not clean:
        raise ValueError("chưa có đáp án đúng được giáo viên xác nhận.")
    if kind == SHORT:
        if any(len(a) > MAX_SHORT_ANSWER for a in clean):
            raise ValueError(f"có đáp án dài quá {MAX_SHORT_ANSWER} ký tự.")
        return clean
    clean = checked_answer(kind, options, clean)
    if kind == TRUE_FALSE and len(clean) != len(options):
        raise ValueError("cần chọn đúng hoặc sai cho mọi ý.")
    return clean


def same_value(given: str, key: str) -> bool:
    """The same number or the same words, however they are written."""
    a, b = plain_number(given), plain_number(key)
    if a == b:
        return True
    # "6.500" is 6500 in Vietnamese books and 6,5 on a calculator: taken for either.
    without_dots = [
        plain_number(t.replace(".", "")) if _THOUSANDS_RE.fullmatch(t.strip()) else None for t in (given, key)
    ]
    return without_dots[0] == b or without_dots[1] == a


def answer_share(kind: str, given: list[str], key: list[str]) -> float:
    """From 0 to 1: how much of the points of a question an answer earns."""
    if not given or not key:
        return 0.0
    if kind == SHORT:
        return float(any(same_value(given[0], k) for k in key))
    if kind == TRUE_FALSE:
        right = len(set(given) & set(key))
        return FOUR_STATEMENTS[right] if len(key) == 4 else round(right / len(key), 4)
    return float(set(given) == set(key))


def points_for(kinds: list[str]) -> list[float]:
    """Points of every question of an exam. Only the proportions matter: the score is out of ten."""
    if len(set(kinds)) < 2:
        return [1.0] * len(kinds)
    # National exams give 0.5 for a short answer in Maths and 0.25 in the other subjects; both add up to 10.
    choices, truths, shorts = (kinds.count(k) for k in (CHOICE, TRUE_FALSE, SHORT))
    maths = 0.25 * choices + truths + 0.5 * shorts == 10
    points = {CHOICE: 0.25, TRUE_FALSE: 1.0, SHORT: 0.5 if maths else 0.25}
    return [points[k] for k in kinds]


def display_label(kind: str, index: int) -> str:
    letters = "ABCDEFGHIJ"
    label = letters[index] if index < len(letters) else str(index + 1)
    return label.lower() if kind == TRUE_FALSE else label
