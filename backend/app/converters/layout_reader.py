"""Turn the labelled pieces of an exam into question drafts. Answers come only from what the file says."""

from __future__ import annotations

import logging
import re
import uuid
from collections import Counter
from dataclasses import dataclass, field

from app.converters.answer_key import AnswerKey, read_answer_key
from app.converters.docx_adapter import ContentBlock, ExtractedElement, ExtractedParagraph
from app.converters.exam_parts import CHOICE, SHORT, TRUE_FALSE, PartKey, read_back, split_exams
from app.converters.layout_atoms import LABELS, Atom, cut_into_atoms, describe, is_page_furniture
from app.converters.layout_model import label_pieces
from app.converters.segmenter import (
    SegmentedOption,
    SegmentedQuestionDraft,
    _blocks_to_dicts,
    _strip_prefix_from_blocks,
    segment_elements,
)

log = logging.getLogger(__name__)

SURE = 0.8  # below this the teacher is asked to look
_ANSWER_LETTER_RE = re.compile(r"(?:đáp\s*án|answer|key|chọn|đúng|là)\s*[:.]?\s*([A-H])(?!\w)", re.IGNORECASE)
_EXAM_CODE_RE = re.compile(r"mã\s*đề(?:\s*thi)?\s*[:.]?\s*(\d{3,4})\b", re.IGNORECASE)
# Rows of an answer table typed, or read from a PDF, as plain lines:
# "Câu   1   2   3", "Đáp án   A   C   B", "ĐÁP ÁN: 1B 2C".
# "1.A 2.B 3.C" is a table of answers, however short.
_ONLY_PAIRS_RE = re.compile(r"(?:\s*\d{1,3}\s*[.:)\-–]?\s*[A-H][.,;]?(?=\s|$)){2,}\s*")
_KEY_ROW_RE = re.compile(
    r"\s*(?:câu(?:\s+\d{1,3}){2,}|(?:đáp\s*án|đ\.?\s*án|đ/?a)\s*:?(?:\s+[A-H?]){2,}"
    r"|(?:bảng\s+)?(?:đáp\s*án(?:\s+tham\s+khảo)?|answers?|key|answer\s*key)\s*:?"
    r"(?:\s*\d{1,3}\s*[.:)\-–]?\s*[A-H?][.,;]?(?=\s|$))+)\s*",
    re.IGNORECASE,
)
_RANGE_RE = re.compile(
    r"(?:từ|from|questions?|câu)\s*(?:câu\s*)?(\d{1,3})\s*(-|–|đến|to|và|and|,)\s*(?:câu\s*)?(\d{1,3})",
    re.IGNORECASE,
)
_INSTRUCTION_RE = re.compile(r"\b(?:mark|choose|read|circle|complete|rewrite|fill)\s+(?:the|in)\b", re.IGNORECASE)
_LEAD_RE = re.compile(
    r"\s*(?:đọc|sử\s+dụng|dùng|dựa\s+vào|dữ\s+kiện|cho\s+(?:đoạn|thông\s+tin|bảng|biểu))\b", re.IGNORECASE
)
_SECTION_RE = re.compile(
    r"\s*(?:phần|part|section)\s+(?-i:[IVX\dA-E]+)\b|\s*(?-i:[IVX]{1,4})\s*[.:]|.*(?:trắc\s+nghiệm|tự\s+luận|trả\s+lời\s+ngắn)",
    re.IGNORECASE,
)


# Lines that look like the edge of a page but say something about the question.
_THE_END_RE = re.compile(r"\W*(?:hết|the\s+end)\W*", re.IGNORECASE)
_KEEP_RE = re.compile(r"\?|=")


@dataclass
class _Shared:
    """A heading, or a text that several questions ask about."""

    blocks: list[ContentBlock] = field(default_factory=list)
    text: str = ""
    anchors: list[str] = field(default_factory=list)

    @property
    def for_students(self) -> bool:
        if _INSTRUCTION_RE.search(self.text) or _LEAD_RE.match(self.text):
            return True
        return not _SECTION_RE.match(self.text) and bool(_RANGE_RE.search(self.text))

    def covers(self, number: int | None) -> bool:
        m = _RANGE_RE.search(self.text)
        if m is None or number is None:
            return True
        if re.search(rf"\(\s*{number}\s*\)\s*[_.…]", self.text):
            return True  # the gap is in the text, whatever the instruction above it says
        first, last = int(m[1]), int(m[3])
        return number in {first, last} if m[2].lower() in {"và", "and", ","} else first <= number <= last


@dataclass
class _Open:
    """The question being read."""

    number: int | None = None
    stem: list[ContentBlock] = field(default_factory=list)
    # label, text, marked by underline or colour, marked by a star
    options: list[tuple[str, list[ContentBlock], bool, bool]] = field(default_factory=list)
    anchors: list[str] = field(default_factory=list)
    raw: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    letters: set[str] = field(default_factory=set)  # answers written next to the question
    sure: float = 1.0
    shared_blocks: int = 0  # how many blocks at the start of the stem are the text shared with other questions


_OPTION_LETTER_RE = re.compile(r"[A-Da-d]\s*[.)]|[A-D]$")
_GAP_RE = re.compile(r"_{3,}|\.{5,}|…{2,}")
_ABOUT_UNDERLINE_RE = re.compile(r"\bunderlined?\b|gạch (?:chân|dưới)", re.IGNORECASE)


def _add(target: list[ContentBlock], blocks: list[ContentBlock], gap: str) -> None:
    if target and blocks:
        target.append(ContentBlock(type="text", data={"text": gap}))
    target.extend(blocks)


def _tidy(blocks: list[ContentBlock]) -> list[ContentBlock]:
    """Neighbouring texts that look alike in one block, with no space at either end."""
    out: list[ContentBlock] = []
    for b in blocks:
        last = out[-1] if out and out[-1].type == b.type == "text" else None
        if last is not None and last.data.get("underline") == b.data.get("underline"):
            out[-1] = ContentBlock(type="text", data={**b.data, "text": last.data["text"] + b.data["text"]})
        else:
            out.append(b)
    for at, cut in ((0, str.lstrip), (-1, str.rstrip)):
        if out and out[at].type == "text":
            out[at] = ContentBlock(type="text", data={**out[at].data, "text": cut(out[at].data["text"])})
    return [b for b in out if b.type != "text" or b.data["text"]]


def _without_underlines(blocks: list[ContentBlock], only: re.Pattern[str] | None = None) -> list[ContentBlock]:
    return _tidy(
        [
            ContentBlock(type="text", data={"text": b.data["text"]})
            if b.data.get("underline") and (only is None or only.match(b.data["text"].strip()))
            else b
            for b in blocks
        ]
    )


def _shown_options(q: _Open) -> list[list[ContentBlock]]:
    """The options as students see them. An underline can be the author's mark on the right answer, so it is
    kept only when every option has a part underlined, as in questions about how a word is said."""
    options = [_tidy(blocks) for _, blocks, _, _ in q.options]
    if all({bool(b.data.get("underline")) for b in blocks} == {True, False} for blocks in options):
        return options
    return [_without_underlines(blocks) for blocks in options]


def _shown_stem(q: _Open, options: list[list[ContentBlock]]) -> tuple[list[ContentBlock], list[str]]:
    """The question as students see it, and what the teacher has to look at."""
    stem = _without_underlines(q.stem, _OPTION_LETTER_RE)  # options the reader did not tell apart
    warnings: list[str] = []
    text = " ".join(str(b.data.get("text", "")) for b in stem)
    if q.shared_blocks and q.number is not None and not _tidy(q.stem[q.shared_blocks :]):
        # Only options: students get the questions in another order, so say which gap this is.
        if re.search(rf"[(\[]\s*{q.number}\s*[)\]]", text):
            stem.append(ContentBlock(type="text", data={"text": f"\nChỗ trống ({q.number})"}))
        elif _GAP_RE.search(text):
            warnings.append("GAP_UNKNOWN")
    underlined = any(b.data.get("underline") for blocks in (stem, *options) for b in blocks)
    if _ABOUT_UNDERLINE_RE.search(text) and not underlined:
        warnings.append("UNDERLINE_LOST")
    return _tidy(stem), warnings


def _is_marked(atom: Atom) -> bool:
    """The author underlined or coloured the letter of the option, or all of its text.

    A partly marked option is no answer: pronunciation questions underline a sound in every word.
    """
    head = "".join(atom.text[: atom.mark.end].split())
    at = next((i for i, ch in enumerate(head) if ch.isalnum()), None)
    body = atom.marked[len(head) :]
    return (at is not None and atom.marked[at]) or (bool(body) and all(body))


def _same_cell(a: Atom, b: Atom) -> bool:
    return a.paragraph is b.paragraph or (a.cell is not None and a.cell == b.cell)


class _Reader:
    def __init__(self) -> None:
        self.questions: list[_Open] = []
        self.q: _Open | None = None
        self.target: list[ContentBlock] | None = None  # where a following line belongs
        self.shared: _Shared | None = None
        self.shared_open = False
        self.shared_before: _Shared | None = None
        self.doubt = 1.0  # how sure the model was of the lines between two questions
        self.key_rows: list[list[str]] = []
        self.key_cell: tuple[int, int] | None = None
        self.key_line: ExtractedParagraph | None = None
        self.solved: dict[int, set[str]] = {}
        self.solving: int | None = None
        self.in_solution = False
        self.exam_code: str | None = None
        self.key_scanned = False  # the answers come from a picture of a page, where a letter may be read wrongly
        self.early_raw: list[str] = []
        self.last: Atom | None = None

    def gap(self, atom: Atom) -> str:
        before = self.last
        if before is None or (atom.paragraph is before.paragraph and not atom.first_of_line):
            return ""
        if atom.cell and before.cell and atom.cell[:2] == before.cell[:2] and atom.cell != before.cell:
            return "   "
        return " " if atom.pdf and atom.mark.kind == "" else "\n"

    def take(self, atom: Atom, label: str, sure: float) -> None:
        if m := _EXAM_CODE_RE.search(atom.text):
            self.exam_code = self.exam_code or m[1]
        if _KEY_ROW_RE.fullmatch(atom.paragraph.plain_text):
            label = "K"
        if label in "HNS" and self.awaits_option_text(atom):
            label = "I"
        if self.shared_open and self.shared and (label == "I" or (label == "S" and self.shared.for_students)):
            label = "H"  # goes on with the heading or the shared text just above
        if label != "H":
            self.shared_open = False
        if label in "KAE" and "SCANNED_PAGE" in atom.paragraph.warnings:
            self.key_scanned = True
        if label in "HNK":
            self.doubt = min(self.doubt, sure)
        if label == "Q":
            self.start_question(atom)
        q = self.q
        # The teacher can always see what was in the file around the question, used or not.
        raw = q.raw if q else self.early_raw
        if self.last is None or atom.paragraph is not self.last.paragraph or label == "Q":
            raw.append(atom.paragraph.plain_text.strip() or "[hình]")
        if q and label not in "NKH":
            q.sure = min(q.sure, sure)
            if atom.paragraph.source_anchor not in q.anchors:
                q.anchors.append(atom.paragraph.source_anchor)
            q.warnings.extend(atom.paragraph.warnings)
        if label == "O":
            self.option(atom)
        elif label in "SI":
            self.more(atom, label)
        elif label == "H":
            self.heading(atom)
        elif label == "K":
            self.key(atom)
        elif label == "A":
            self.answer(atom)
        elif label == "E":
            self.solution(atom)
        elif label == "N" and q and not is_page_furniture(atom.text):
            q.warnings.append("TEXT_LEFT_OUT")
        self.last = atom

    def awaits_option_text(self, atom: Atom) -> bool:
        """The line before was only "A.": what comes now is that option, in the next cell or on the next line."""
        return (
            self.q is not None
            and bool(self.q.options)
            and self.target is self.q.options[-1][1]
            and not _tidy(self.target)
            and atom.mark.kind != "word"
        )

    def start_question(self, atom: Atom) -> None:
        number = atom.mark.number if atom.mark.kind in {"word", "num", "bnum"} else None
        self.q = q = _Open(number=number, sure=self.doubt)
        self.doubt = 1.0
        self.questions.append(q)
        if self.early_raw:
            q.raw, self.early_raw = self.early_raw, []
        shared = self.shared
        is_section = shared is not None and bool(_SECTION_RE.match(shared.text))
        if shared is not None and not shared.for_students:
            before = self.shared_before
            shared = self.shared = None
            if not is_section:
                # Not a new part of the exam, so a text shared by several questions still holds.
                q.warnings.append("HEADING_LEFT_OUT")
                shared = self.shared = before if before is not None and before.for_students else None
        if shared is not None and shared.covers(number):
            q.stem.extend(shared.blocks)
            q.shared_blocks = len(q.stem)
            q.anchors.extend(shared.anchors)
            if len(shared.text) > 250 and not _RANGE_RE.search(shared.text):
                q.warnings.append("SHARED_TEXT_UNSURE")
        elif shared is not None:
            self.shared = None
        body = _strip_prefix_from_blocks(atom.blocks, atom.mark.end if number is not None else 0)
        _add(q.stem, body, "\n")
        self.target = q.stem
        self.in_solution = False

    def option(self, atom: Atom) -> None:
        if self.q is None or self.in_solution:
            return self.more(atom, "I")
        lettered = atom.mark.kind in {"upper", "lower"}
        label = chr(64 + atom.mark.number) if lettered else chr(65 + len(self.q.options))
        if not lettered:
            self.q.warnings.append("LAYOUT_UNSURE")
        blocks = _strip_prefix_from_blocks(atom.blocks, atom.mark.end if lettered else 0)
        self.q.options.append((label, blocks, _is_marked(atom), atom.mark.star))
        self.target = blocks

    def more(self, atom: Atom, label: str) -> None:
        if self.q is None:
            return
        if self.in_solution:
            self.note_solved(atom)
        elif self.target is None:
            self.q.warnings.append("TEXT_LEFT_OUT")
        else:
            if label == "S":
                if self.q.options:
                    self.q.warnings.append("LAYOUT_UNSURE")
                self.target = self.q.stem
            in_table = (atom.cell is not None and atom.cell[3] > 1) or (atom.pdf and "   " in atom.text.strip())
            if in_table and self.target is self.q.stem:
                self.q.warnings.append("TABLE_FLATTENED")
            if self.q.options and self.target is self.q.options[-1][1] and _is_marked(atom):
                name, blocks, _, star = self.q.options[-1]
                self.q.options[-1] = (name, blocks, True, star)
            _add(self.target, atom.blocks, self.gap(atom))

    def heading(self, atom: Atom) -> None:
        text = atom.text.strip()
        starts = _SECTION_RE.match(text) or _LEAD_RE.match(text) or _INSTRUCTION_RE.match(text)
        if self.shared is None or not self.shared_open or (starts and atom.first_of_line):
            self.shared_before, self.shared = self.shared, _Shared()
        self.shared_open = True
        _add(self.shared.blocks, atom.blocks, self.gap(atom) if self.shared.blocks else "")
        self.shared.text += (" " if self.shared.text else "") + atom.text
        if atom.paragraph.source_anchor not in self.shared.anchors:
            self.shared.anchors.append(atom.paragraph.source_anchor)
        self.target = None
        self.in_solution = False

    def key(self, atom: Atom) -> None:
        self.target = None
        self.in_solution = False
        if atom.cell is None:
            if atom.paragraph is not self.key_line:
                self.key_rows += [re.split(r"\s{2,}|\t", ln) for ln in atom.paragraph.plain_text.split("\n")]
            self.key_line = atom.paragraph
            return
        table, row, column, _, width = atom.cell
        if self.key_cell != (table, row):
            self.key_cell = (table, row)
            self.key_rows.append([""] * width)
        self.key_rows[-1][column] += atom.text

    def answer(self, atom: Atom) -> None:
        if self.in_solution and self.solving is not None:
            self.note_solved(atom)
        elif self.q and (m := _ANSWER_LETTER_RE.search(atom.text)):
            self.q.letters.add(m[1].upper())
        self.target = None

    def solution(self, atom: Atom) -> None:
        self.in_solution = True
        self.target = None
        if atom.mark.kind in {"word", "num"}:
            self.solving = atom.mark.number
        self.note_solved(atom)

    def note_solved(self, atom: Atom) -> None:
        if self.solving is not None and (m := _ANSWER_LETTER_RE.search(atom.text)):
            self.solved.setdefault(self.solving, set()).add(m[1].upper())


def _find_answer(q: _Open, listed: set[str]) -> tuple[str | None, str, str | None, list[str]]:
    """Letter, status, where it came from, warnings."""
    styled = [label for label, _, marked, _ in q.options if marked]
    stars = {label for label, _, _, star in q.options if star}
    if len(styled) == len(q.options) and (q.letters or listed or stars):
        styled = []  # the same look on every option is only decoration when the answer is given elsewhere
    said = [
        ("inline_key_marker", q.letters),
        ("end_answer_table", listed),
        ("star_marker", stars),
        ("run_style_clue", set(styled)),
    ]
    said = [(name, letters) for name, letters in said if letters]
    if not said:
        return None, "unknown", None, ["ANSWER_NOT_FOUND"]
    if any(len(letters) > 1 for _, letters in said):
        name = "multiple_styled_options" if len(styled) > 1 else said[0][0]
        return None, "ambiguous", name, ["MULTIPLE_KEYS_DETECTED"]
    every = set.union(*(letters for _, letters in said))
    if len(every) > 1:
        return None, "ambiguous", "clashing_answers", ["ANSWERS_CLASH"]
    letter = every.pop()
    if [label for label, *_ in q.options].count(letter) != 1:
        return None, "unknown", None, ["ANSWER_NOT_FOUND"]
    return letter, "confirmed", said[0][0], []


def _to_drafts(reader: _Reader, key: AnswerKey) -> list[SegmentedQuestionDraft]:
    questions = [q for q in reader.questions if _tidy(q.stem) or q.options]
    with_options = Counter(q.number for q in questions if q.options)
    sizes = Counter(len(q.options) for q in questions if q.options)
    usual = next((n for n, count in sizes.items() if count >= 3 and count > 0.6 * sizes.total()), None)
    drafts: list[SegmentedQuestionDraft] = []
    before: int | None = None
    for q in questions:
        labels = [label for label, *_ in q.options]
        warnings = list(q.warnings)
        in_order = [chr(65 + i) for i in range(len(labels))]
        if labels != in_order:
            warnings.append("OPTIONS_OUT_OF_ORDER")
            if sorted(labels) == in_order:
                q.options.sort(key=lambda option: option[0])
        shown = _shown_options(q)
        stem, more = _shown_stem(q, shown)
        warnings += more
        if len(labels) < 2:
            warnings.append("INSUFFICIENT_OPTIONS")
        elif usual and len(labels) != usual:
            warnings.append("OPTION_COUNT_UNUSUAL")
        if not stem or not all(shown):
            warnings.append("EMPTY_QUESTION_BODY")
        if q.number is not None and before is not None and q.number not in {before + 1, 1}:
            warnings.append("QUESTION_NUMBER_GAP")
        before = q.number if q.number is not None else before
        if q.sure < SURE:
            warnings.append("LAYOUT_UNSURE")

        listed: set[str] = set()
        if q.number is not None and q.options:
            listed = set(reader.solved.get(q.number, set()))
            if q.number in key.letters:
                listed.add(key.letters[q.number])
            if listed and with_options[q.number] > 1:
                # Part II starts again from 1: whose answer this is cannot be told.
                listed = set()
                warnings.append("QUESTION_NUMBER_REPEATED")
        letter, status, provenance, more = _find_answer(q, listed)
        if q.number in key.clashes and q.options:
            letter, status, provenance, more = None, "ambiguous", "clashing_answers", ["ANSWERS_CLASH"]
        warnings += more
        if letter and reader.key_scanned:
            warnings.append("SCANNED_PAGE")
        if letter is None and key.unknown_code:
            warnings.append("KEY_SEVERAL_CODES")

        options = [
            SegmentedOption(str(uuid.uuid4()), label, _blocks_to_dicts(blocks), marked)
            for (label, _, marked, _), blocks in zip(q.options, shown, strict=True)
        ]
        drafts.append(
            SegmentedQuestionDraft(
                position=len(drafts) + 1,
                source_number=q.number,
                blocks=_blocks_to_dicts(stem),
                options=options,
                correct_option_ids=[o.option_id for o in options if o.label == letter],
                answer_status=status,
                answer_provenance=provenance,
                source_anchors=q.anchors,
                raw_preview="\n".join(q.raw),
                warnings=list(dict.fromkeys(warnings)),
                confidence={"segmentation": round(q.sure, 3), "answer_detection": 0.9 if letter else 0.0},
            )
        )
    return drafts


def _begins_question(atom: Atom, last: int | None) -> bool:
    """ "Câu 5." at the start of a line, and in its turn. "Câu 4 và câu 5 dùng ..." is about two questions."""
    if atom.mark.kind != "word" or not atom.first_of_line or _RANGE_RE.match(atom.text.strip()):
        return False
    return last is None or atom.mark.number == 1 or last < atom.mark.number <= last + 3


def _settle(atoms: list[Atom], labels: list[str]) -> list[str]:
    """What the model said, put right where the numbering of the exam leaves no doubt."""
    labels = list(labels)
    asked = [i for i, a in enumerate(atoms) if labels[i] == "Q"]
    by_word = [i for i in asked if atoms[i].mark.kind == "word"]
    if len(by_word) < 2 or 2 * len(by_word) < len(asked):
        return labels
    last: int | None = None
    for i, atom in enumerate(atoms):
        if labels[i] in "QHSI" and _begins_question(atom, last):
            labels[i] = "Q"
        elif labels[i] == "Q" and atom.mark.kind != "word":
            labels[i] = "S"  # "(1)" and "1." are lines of a question here
        if labels[i] == "Q":
            last = atom.mark.number
    starts = [i for i, label in enumerate(labels) if label == "Q"]
    for start, end in zip(starts, [*starts[1:], len(atoms)], strict=True):
        uppers = [i for i in range(start, end) if labels[i] == "O" and atoms[i].mark.kind == "upper"]
        order = [atoms[i].mark.number for i in uppers]
        # The last A, B, C in a row are the options. Letters before them are speakers or sentences to arrange.
        first = next((k for k in reversed(range(len(order))) if order[k : k + 3] == [1, 2, 3]), None)
        if first is None and order[:2] != [1, 2]:
            continue
        options = uppers[first or 0 :]
        for i in range(start + 1, options[0]):
            if labels[i] in "HOI":
                labels[i] = "S"
        over = next((i for i in range(options[0], end) if labels[i] == "H"), end)
        for i in range(options[0], end):
            if labels[i] == "O" and (i > over or atoms[i].mark.kind == "lower"):
                labels[i] = "H" if i > over else "I"
    return labels


def _part_labels(atoms: list[Atom], kind: str) -> list[str]:
    """Labels for true or false and for short answers, where numbers and a), b), c), d) say everything."""
    labels: list[str] = []
    words = any(_begins_question(a, None) for a in atoms)
    last: int | None = None
    statements = 0
    shared = True  # the heading of the part comes first
    over = False
    for atom in atoms:
        mark, text = atom.mark, atom.text.strip()
        numbered = mark.kind == "num" and atom.first_of_line and mark.number == (last or 0) + 1
        begins = _begins_question(atom, last) if words else numbered
        if begins:
            labels.append("Q")
            last, statements, shared = mark.number, 0, False
        elif over or (len(text) < 100 and is_page_furniture(text) and not _KEEP_RE.search(text)):
            labels.append("N")
            over = over or bool(_THE_END_RE.fullmatch(text))
        elif atom.first_of_line and _LEAD_RE.match(text) and _RANGE_RE.search(text):
            labels.append("H")
            shared = True
        elif shared:
            labels.append("H")
        elif (
            kind == TRUE_FALSE
            and mark.kind in {"lower", "upper"}
            and (")" in mark.punct or (atom.first_of_line and mark.kind == "lower"))
            # A scan reads "c)" as "e)".
            and (mark.number == statements + 1 or (statements == 2 and mark.number == 5))
        ):
            labels.append("O")
            statements += 1
        else:
            labels.append("I" if statements else "S")
    return labels


def _read_part(elements: list[ExtractedElement], kind: str, key: PartKey) -> list[SegmentedQuestionDraft]:
    """The questions of a part with statements that are true or false, or with short answers."""
    atoms = cut_into_atoms(elements)
    reader = _Reader()
    for atom, label in zip(atoms, _part_labels(atoms, kind), strict=True):
        reader.take(atom, label, 1.0)
    times = Counter(q.number for q in reader.questions)
    drafts: list[SegmentedQuestionDraft] = []
    before = 0
    for q in reader.questions:
        statements = [_without_underlines(blocks) for _, blocks, _, _ in q.options]
        stem, more = _shown_stem(q, statements)
        warnings = q.warnings + more
        options = [
            SegmentedOption(str(uuid.uuid4()), chr(97 + i), _blocks_to_dicts(blocks))
            for i, blocks in enumerate(statements)
        ]
        if not stem or any(not o.blocks for o in options):
            warnings.append("EMPTY_QUESTION_BODY")
        if kind == TRUE_FALSE and len(options) != 4:
            warnings.append("STATEMENT_COUNT_UNUSUAL")
        if q.number is not None and q.number != before + 1:
            warnings.append("QUESTION_NUMBER_GAP")
        before = q.number or before + 1
        answers: list[str] = []
        if q.number is None or times[q.number] > 1:
            warnings.append("QUESTION_NUMBER_REPEATED")
        elif q.number in key.clashes:
            warnings.append("ANSWERS_CLASH")
        elif kind == SHORT:
            answers = [key.values[q.number]] if q.number in key.values else []
        else:
            truths = key.truths.get(q.number, {})
            if options and set(truths) == set(range(len(options))):
                answers = [f"{o.option_id}:{str(truths[i]).lower()}" for i, o in enumerate(options)]
        if not answers:
            warnings.append("ANSWER_NOT_FOUND")
        drafts.append(
            SegmentedQuestionDraft(
                position=len(drafts) + 1,
                source_number=q.number,
                blocks=_blocks_to_dicts(stem),
                options=options,
                correct_option_ids=answers,
                answer_status="confirmed" if answers else "unknown",
                answer_provenance="end_answer_table" if answers else None,
                source_anchors=q.anchors,
                raw_preview="\n".join(q.raw),
                warnings=list(dict.fromkeys(warnings)),
                confidence={"segmentation": 1.0, "answer_detection": 0.9 if answers else 0.0},
                kind=kind,
            )
        )
    return drafts


def _complete(drafts: list[SegmentedQuestionDraft]) -> int:
    labels = [[o.label for o in d.options] for d in drafts if d.blocks]
    return sum(len(own) > 1 and own == list("ABCDEFGH"[: len(own)]) for own in labels)


def _rules_do_better(rules: list[SegmentedQuestionDraft], model: list[SegmentedQuestionDraft]) -> bool:
    gain = _complete(rules) - _complete(model)
    # Many more questions without options are solutions taken for questions: students would get to see them.
    return gain > 0 and len(rules) - len(model) < 2 * gain


def _read_with_model(elements: list[ExtractedElement], given: PartKey | None) -> list[SegmentedQuestionDraft]:
    atoms = cut_into_atoms(elements)
    if not atoms:
        return []
    numbers, sure = label_pieces(*describe(atoms))
    labels = _settle(
        atoms,
        ["K" if _ONLY_PAIRS_RE.fullmatch(a.text) else LABELS[n] for a, n in zip(atoms, numbers, strict=True)],
    )
    reader = _Reader()
    for atom, label, chance in zip(atoms, labels, sure, strict=True):
        reader.take(atom, label, float(chance))
    return _to_drafts(reader, given.letters if given else read_answer_key(reader.key_rows, reader.exam_code))


def _read_choices(elements: list[ExtractedElement], given: PartKey | None) -> list[SegmentedQuestionDraft]:
    """Questions with options in many layouts; the old rules where they do better."""
    by_rules = segment_elements(elements)
    try:
        by_model = _read_with_model(elements, given)
    except Exception:
        # A missing or broken model file must not stop a teacher from importing an exam.
        log.exception("Layout model failed; the rules are used instead")
        return by_rules
    return by_rules if given is None and _rules_do_better(by_rules, by_model) else by_model


@dataclass
class ReadExam:
    name: str | None  # "Đề 2" in a file of several
    drafts: list[SegmentedQuestionDraft]


def read_exams(elements: list[ExtractedElement]) -> list[ReadExam]:
    """Every exam of a file with its questions, options and answers."""
    out: list[ReadExam] = []
    for exam in split_exams(elements):
        kinds = [part.kind for part in exam.parts]
        code = next(
            (m[1] for e in elements if e.paragraph and (m := _EXAM_CODE_RE.search(e.paragraph.plain_text))), None
        )
        # Without a separate section of answers the model finds them between the questions.
        apart = bool(exam.back) or kinds != [CHOICE]
        keys: list[PartKey | None] = [*read_back(exam.back, kinds, code)] if apart else [None]
        drafts: list[SegmentedQuestionDraft] = []
        for part, key in zip(exam.parts, keys, strict=True):
            if part.kind == CHOICE:
                drafts += _read_choices(part.elements, key)
            else:
                drafts += _read_part(part.elements, part.kind, key or PartKey())
        for position, draft in enumerate(drafts, start=1):
            draft.position = position
        if drafts:
            out.append(ReadExam(exam.name, drafts))
    return out


def read_exam(elements: list[ExtractedElement]) -> list[SegmentedQuestionDraft]:
    """The questions of a file that holds one exam."""
    return [draft for exam in read_exams(elements) for draft in exam.drafts]
