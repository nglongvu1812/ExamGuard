"""Read a scanned page with Tesseract, offline. What it cannot be trusted with stays a picture.

Tesseract reads "1/2" set as a fraction as "3" and is 85% sure of it, so formulas, odd symbols and unsure words
are never written out: the whole line after "Câu 1." or "A." is cut out of the page instead. Its confidence does
not show wrong accents either ("thể" read as "thẻ", 96%): a teacher has to compare every question from a scan.
"""

from __future__ import annotations

import contextlib
import io
import logging
import math
import os
import re
import sys
import threading
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from statistics import median
from typing import Any

import numpy as np
from app.converters.layout_atoms import read_mark
from PIL import Image

log = logging.getLogger(__name__)

FIRST_PICTURE = 0xE000  # private characters standing for the pictures of a page inside its text
_DPI = 200  # sharper scans are not read better, only slower
_SURE_WORD = 60
_SURE_SYMBOLS = 85  # numbers and signs: no dictionary helps there
_SURE_ANSWER = 80
_opening = threading.Lock()  # the working folder belongs to the whole program
_one_at_a_time = threading.Lock()  # a second import waits instead of taking the CPU from a running exam

_OPTION_RE = re.compile(r"[*(\[]?[A-Ha-h]\s?[.):/\]]")
_PART_RE = re.compile(r"\s*(?:câu|question|bài|phần|part)\s*[\dIVX]|\s*[(\[]?[A-Ha-h]\s?[.):/\]]", re.IGNORECASE)
_QUESTION_RE = re.compile(r"\s*(?:câu(?:\s+hỏi)?|question|bài)\s*\d", re.IGNORECASE)
# Signs of a formula, and letters next to digits: "x2" may well be x².
_FORMULA_RE = re.compile(
    r"[=+<>^√∫∑π∞≤≥≠±×÷→⇒°|\\{}~*¿¡§¥£¢®™Ÿ\u00b2\u00b3\u00b9]"
    r"|[^\W\d_]\d|\d[^\W\d_]|\w[?”“’'\"]\w"
)
_KEY_WORD_RE = re.compile(
    r"\d{1,3}|[A-H?]|\d{1,3}\s?[.\-:)–]*\s?[A-H?][.,;]?"
    r"|câu|đáp|án|mã|đề|key|answers?|[:|]",
    re.IGNORECASE,
)
_PAIR_RE = re.compile(r"\d{1,3}[.\-:)–]?[A-H][.,;]?")
_KEY_HEAD_RE = re.compile(r"(?:câu|đáp\s*án|đ/?a|mã(?:\s*đề)?|question|key|answers?)\s*:?", re.IGNORECASE)
_ANSWER_LINE_RE = re.compile(r"\s*(?:đáp\s*án|answer|key|chọn)\b", re.IGNORECASE)
_FOOTER_RE = re.compile(r"\s*(?:trang|page)\s*\d", re.IGNORECASE)
_REPAIRS = [
    (re.compile(r"^[\[{|]{1,2}([A-Ha-h])[ỊIl1|Í]?\]?$"), r"[\1]"),
    (re.compile(r"^([(\[]?)[ÄÂÁÀẢÃẠĂÅ](?=\s?[.):/\]])"), r"\1A"),
    (re.compile(r"^([(\[]?)[€Œ©Ć](?=\s?[.):/\]])"), r"\1C"),
    (re.compile(r"^([(\[]?)[Đ](?=\s?[.):/\]])"), r"\1D"),
    (re.compile(r"^([(\[]?)[đ](?=\s?[.):/\]])"), r"\1d"),
    (re.compile(r"^C[aâăáàấầ][uưúù]$"), "Câu"),
    (re.compile(r"^Đ[áắấàâ]p$"), "Đáp"),
    (re.compile(r"^Đ[ÁẮẤÀÂ]P$"), "ĐÁP"),
]


@dataclass
class Span:
    """Text with its place on the page in points, y going up from the bottom as in a PDF."""

    x: float
    y: float
    right: float
    top: float
    bottom: float
    text: str
    size: float


@dataclass
class ScannedPage:
    spans: list[Span]
    pictures: list[bytes]  # PNG; the n-th one is chr(FIRST_PICTURE + n) in the text
    sheet: bytes  # the straightened page as JPEG, for the teacher to compare with
    width: float  # of the sheet, in points
    height: float


@dataclass
class _Word:
    text: str
    x0: int
    y0: int
    x1: int
    y1: int
    sure: float
    ends: list[int] = field(default_factory=list)  # right edge of every character


@dataclass
class _Line:
    words: list[_Word]
    base: float
    height: float


def _data_dir() -> Path:
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return root / "app" / "assets" / "models"


def _open_engine(folder: Path) -> Any:
    """Tesseract on Windows cannot open a path with Vietnamese letters: there it reads from the working folder."""
    import tesserocr

    if sys.platform != "win32" or str(folder).isascii():
        return tesserocr.PyTessBaseAPI(path=str(folder), lang="vie")
    with _opening, contextlib.chdir(folder):  # the data is in memory once the engine is open
        return tesserocr.PyTessBaseAPI(path=".", lang="vie")


@contextmanager
def scan_engine() -> Iterator[Any]:
    """Tesseract with Vietnamese, or None where it cannot run (macOS before 15, a missing data file)."""
    engine = None
    try:
        os.environ.setdefault("OMP_THREAD_LIMIT", "1")
        engine = _open_engine(_data_dir())
    except Exception:
        log.exception("Scanned pages cannot be read on this computer")
    if engine is None:
        yield None
        return
    try:
        with _one_at_a_time:
            yield engine
    finally:
        engine.End()


def _lean(dark: np.ndarray) -> float:
    """How many degrees the lines of text lean, from -3 to 3."""
    ys, xs = np.nonzero(dark[::2, ::2])
    if len(ys) < 500:
        return 0.0
    step = max(1, len(ys) // 60_000)
    ys, xs = ys[::step], xs[::step]

    def sharpness(angle: float) -> float:
        rows = np.round(ys - xs * math.tan(math.radians(angle))).astype(int)
        counts = np.bincount(rows - rows.min())
        return float((np.diff(counts) ** 2).sum())

    rough = max(np.arange(-3, 3.01, 0.25), key=sharpness)
    return float(max(np.arange(rough - 0.25, rough + 0.26, 0.05), key=sharpness))


def _recognise(engine: Any, picture: Image.Image, mode: int) -> list[_Line]:
    from tesserocr import PT, RIL, iterate_level

    drawings = {PT.FLOWING_IMAGE, PT.HEADING_IMAGE, PT.PULLOUT_IMAGE, PT.HORZ_LINE, PT.VERT_LINE}
    engine.SetPageSegMode(mode)
    engine.SetImage(picture)
    engine.SetSourceResolution(_DPI)
    if not engine.Recognize():
        return []
    lines: list[_Line] = []
    word: _Word | None = None
    for it in iterate_level(engine.GetIterator(), RIL.SYMBOL):
        box = it.BoundingBox(RIL.WORD)
        if it.Empty(RIL.SYMBOL) or box is None or it.BlockType() in drawings:
            continue
        if it.IsAtBeginningOf(RIL.TEXTLINE) or not lines:
            line = it.Baseline(RIL.TEXTLINE)
            base = (line[0][1] + line[1][1]) / 2 if line else box[3]
            lines.append(_Line([], base, 0))
        if it.IsAtBeginningOf(RIL.WORD) or word is None:
            word = _Word("", box[0], box[1], box[2], box[3], it.Confidence(RIL.WORD))
            lines[-1].words.append(word)
        letter = it.GetUTF8Text(RIL.SYMBOL)
        edge = it.BoundingBox(RIL.SYMBOL)
        word.text += letter
        word.ends += [edge[2] if edge else word.x1] * len(letter)
    for ln in lines:
        ln.words = [_repaired(w) for w in ln.words if w.text.strip(" _-—|") or w.sure > _SURE_WORD]
        ln.words = _with_dots(ln.words)
        # In a line of one or two digits Tesseract often puts the baseline at half their height.
        ln.base = max(ln.base, min((w.y1 for w in ln.words if re.search(r"\w", w.text)), default=0))
        ln.height = median(w.y1 - w.y0 for w in ln.words) if ln.words else 0
    return [ln for ln in lines if ln.words]


def _with_dots(words: list[_Word]) -> list[_Word]:
    """Put "B" and "." typed apart together: they are one mark."""
    out: list[_Word] = []
    for w in words:
        last = out[-1] if out else None
        near = last is not None and 0 <= w.x0 - last.x1 < 0.6 * (last.y1 - last.y0)
        if last and near and re.fullmatch(r"[A-Ha-h]", last.text) and re.match(r"[.):/]", w.text):
            sure = min(last.sure, w.sure) if len(w.text) > 1 else last.sure
            top, bottom = min(last.y0, w.y0), max(last.y1, w.y1)
            out[-1] = _Word(last.text + w.text, last.x0, top, w.x1, bottom, sure, last.ends + w.ends)
        else:
            out.append(w)
    return out


def _repaired(word: _Word) -> _Word:
    lead = len(word.text) - len(word.text.lstrip("_"))
    text, ends = word.text[lead:], word.ends[lead:]
    for pattern, better in _REPAIRS:
        text = pattern.sub(better, text)
    return replace(word, text=text, ends=ends if len(ends) == len(text) else [word.x1] * len(text))


def _trust(lines: list[_Line]) -> float:
    letters = [(len(w.text), w.sure) for ln in lines for w in ln.words]
    total = sum(n for n, _ in letters)
    average = sum(n * sure for n, sure in letters) / total if total else 0.0
    # A few letters read well may be the end of an answer table, read badly they are dust.
    return average if total > 20 or (total > 5 and average > _SURE_ANSWER) else 0.0


def _regions(ink: np.ndarray, cell: int) -> list[tuple[int, int, int, int]]:
    """Boxes around ink that lies together; gaps of up to three cells sideways are bridged."""
    height, width = ink.shape[0] // cell, ink.shape[1] // cell
    grid = ink[: height * cell, : width * cell].reshape(height, cell, width, cell).sum(axis=(1, 3)) > 2
    left = set(zip(*(axis.tolist() for axis in np.nonzero(grid)), strict=True))
    near = [(dy, dx) for dy in (-1, 0, 1) for dx in range(-3, 4) if dy == 0 or abs(dx) < 2]
    boxes = []
    while left:
        queue = deque([left.pop()])
        found = []
        while queue:
            y, x = queue.popleft()
            found.append((y, x))
            for dy, dx in near:
                if (y + dy, x + dx) in left:
                    left.remove((y + dy, x + dx))
                    queue.append((y + dy, x + dx))
        rows, columns = zip(*found, strict=True)
        y0, x0 = min(rows) * cell, min(columns) * cell
        part = ink[y0 : (max(rows) + 1) * cell, x0 : (max(columns) + 1) * cell]
        ys, xs = np.nonzero(part)
        boxes.append((x0 + int(xs.min()), y0 + int(ys.min()), x0 + int(xs.max()) + 1, y0 + int(ys.max()) + 1))
    return boxes


def _rules(dark: np.ndarray, length: int) -> list[tuple[int, int, int, int]]:
    """Thin horizontal lines at least this long."""
    total = np.cumsum(np.pad(dark, ((0, 0), (1, 0))), axis=1, dtype=np.int32)
    full = total[:, length:] - total[:, :-length] >= 0.95 * length
    boxes: list[list[int]] = []
    for y in np.nonzero(full.any(axis=1))[0]:
        starts = np.nonzero(full[y])[0]
        for run in np.split(starts, np.nonzero(np.diff(starts) > length)[0] + 1):
            x0, x1 = int(run[0]), int(run[-1]) + length
            for box in boxes:
                if y - box[3] <= 2 and x0 < box[2] and x1 > box[0]:
                    box[0], box[2], box[3] = min(box[0], x0), max(box[2], x1), int(y) + 1
                    break
            else:
                boxes.append([x0, int(y), x1, int(y) + 1])
    return [(b[0], b[1], b[2], b[3]) for b in boxes if b[3] - b[1] <= 0.04 * _DPI]


def _home(lines: list[_Line], y0: int, y1: int, x0: int, x1: int) -> _Line | None:
    """The line of text level with this box, the nearest one sideways when the page has two columns."""
    level = [ln for ln in lines if ln.words and y0 < ln.base - 0.2 * ln.height and y1 > ln.base - 0.6 * ln.height]
    return _nearest(level, x0, x1)


def _nearest(lines: list[_Line], x0: int, x1: int) -> _Line | None:
    return min(lines, key=lambda ln: min(max(w.x0 - x1, x0 - w.x1, 0) for w in ln.words), default=None)


def _unsure(word: _Word, usual: float) -> bool:
    text = word.text.strip(".,;:!?()[]\"'“”‘’…-–")
    if not word.text or word.y1 - word.y0 > 1.8 * usual:
        return True
    if not text or set(text) <= {"_", "."}:
        return word.sure < 30 and word.text.strip("._…-–") != ""
    if _FORMULA_RE.search(text):
        return True
    if len(text) == 1 and text in "ABCDEFGH":
        return word.sure < _SURE_ANSWER  # perhaps a cell of the answer table
    return word.sure < (_SURE_WORD if text.replace("-", "").isalpha() else _SURE_SYMBOLS)


def _cells(line: _Line) -> list[list[_Word]]:
    """The line cut at wide gaps and before "A.", "B." and so on."""
    cells: list[list[_Word]] = []
    letter = ""
    for word in sorted(line.words, key=lambda w: w.x0):
        gap = word.x0 - cells[-1][-1].x1 if cells else 0
        mark = word.text.lstrip("*([")[:1] if _OPTION_RE.match(word.text) else ""
        # "B." after "A." starts an option however close it is; the A in "từ điểm A. kẻ" does not.
        follows = bool(mark and letter) and ord(mark) == ord(letter) + 1
        if not cells or gap > (1.0 if mark else 1.8) * line.height or follows:
            cells.append([])
            letter = mark or letter
        cells[-1].append(word)
    # "Đáp án A   C   B": the first letter stands close to the heading of its row.
    first = cells[0] if len(cells) > 2 else []
    if (
        len(first) > 1
        and len(first[-1].text) == 1
        and _KEY_HEAD_RE.fullmatch(" ".join(w.text for w in first[:-1]))
    ):
        cells[:1] = [first[:-1], first[-1:]]
    return cells


def _extent(filled: np.ndarray) -> int:
    """How far the first block of ink reaches, 0 when it does not begin close by."""
    rows = np.nonzero(filled)[0]
    if not len(rows) or rows[0] > 0.06 * _DPI:
        return 0
    gaps = np.nonzero(np.diff(rows) > 0.03 * _DPI)[0]
    return int(rows[gaps[0]] if len(gaps) else rows[-1]) + 1


class _Sheet:
    def __init__(self, engine: Any, picture: Image.Image, dark: np.ndarray, lines: list[_Line]) -> None:
        self.engine, self.picture, self.dark, self.lines = engine, picture, dark, lines
        self.pictures: list[bytes] = []
        self.spans: list[Span] = []
        self.usual = median([ln.height for ln in lines]) if lines else 0.11 * _DPI
        for ln in lines:
            ln.height = min(ln.height, 1.3 * self.usual)  # a line of fractions has tall "words"
            # Dust or a drawing taken for a huge letter would hide the real letters under it.
            ln.words = [w for w in ln.words if w.y1 - w.y0 < (1.6 if w.sure < _SURE_WORD else 2.6) * self.usual]
            if all(w.y1 - w.y0 < 0.35 * self.usual and w.sure < _SURE_WORD for w in ln.words):
                ln.words = []

    def cut(self, x0: float, y0: float, x1: float, y1: float) -> str:
        pad = 3
        right, bottom = min(self.picture.width, int(x1) + pad), min(self.picture.height, int(y1) + pad)
        box = (max(0, int(x0) - pad), max(0, int(y0) - pad), right, bottom)
        out = io.BytesIO()
        self.picture.crop(box).save(out, "PNG", optimize=True)
        self.pictures.append(out.getvalue())
        return chr(FIRST_PICTURE + len(self.pictures) - 1)

    def span(self, x0: float, y0: float, x1: float, y1: float, base: float, text: str) -> Span:
        k = 72 / _DPI
        up = self.picture.height
        size = min(40.0, max(4.0, self.usual * k * 1.4))
        return Span(x0 * k, (up - base) * k, x1 * k, (up - y0) * k, (up - y1) * k, text, size)

    def blanks(self) -> None:
        """Lines to write on, which Tesseract leaves out: "She ______ to school"."""
        for x0, y0, x1, y1 in _rules(self.dark, int(0.22 * _DPI)):
            line = _home(self.lines, y0 - int(self.usual), y1, x0, x1)
            wide = x1 - x0 > 0.5 * self.picture.width
            if line is None or wide or abs(y0 - line.base) > 0.4 * line.height:
                continue
            if any(min(w.x1, x1) - max(w.x0, x0) > 0.3 * (w.x1 - w.x0) for w in line.words):
                continue  # an underlined word
            if any(not w.text and w.x0 < x1 and w.x1 > x0 for w in line.words):
                continue  # the bar of a fraction
            line.words.append(_Word("______", x0, y0 - 4, x1, y1, 100, [x1] * 6))
            self.dark[max(0, y0 - 3) : y1 + 3, max(0, x0 - 3) : x1 + 3] = False

    def fractions(self) -> None:
        """A bar at half the height of the line with something right above and right below."""
        reach = int(1.7 * self.usual)
        for x0, y0, x1, y1 in _rules(self.dark, int(0.8 * self.usual)):
            level = [ln for ln in self.lines if ln.words and 0.1 < (ln.base - y0) / self.usual < 0.9]
            line = _nearest(level, x0, x1)
            if line is None:
                continue
            above = self.dark[max(0, y0 - reach) : max(0, y0 - 1), x0:x1].any(axis=1)[::-1]
            below = self.dark[y1 + 1 : y1 + reach, x0:x1].any(axis=1)
            up, down = _extent(above), _extent(below)
            # In a letter such as B the strokes touch the bar.
            over, under = self.dark[max(0, y0 - 3), x0:x1], self.dark[min(y1 + 2, len(self.dark) - 1), x0:x1]
            touching = max(over.mean(), under.mean())
            if min(up, down) < 0.4 * self.usual or touching > 0.2:
                continue
            top, bottom = y0 - 1 - up, y1 + 1 + down
            for ln in self.lines:
                # What was read across the fraction is wrong; its other letters are read again in missed().
                ln.words = [
                    w
                    for w in ln.words
                    if w.x1 <= x0 + 2 or w.x0 >= x1 - 2 or w.y1 <= top + 4 or w.y0 >= bottom - 4
                ]
            line.words.append(_Word("", x0, top, x1, bottom, 0))

    def missed(self) -> list[tuple[int, int, int, int]]:
        """Ink that is in no word: figures, and parts of a line passed over, which get a second look."""
        from tesserocr import PSM

        ink = self.dark.copy()
        for line in self.lines:
            for w in line.words:
                ink[max(0, w.y0 - 3) : w.y1 + 4, max(0, w.x0 - 3) : w.x1 + 4] = False
        figures = []
        for x0, y0, x1, y1 in sorted(_regions(ink, max(4, _DPI // 25)), key=lambda b: b[0]):
            if x1 - x0 >= 0.45 * _DPI and y1 - y0 >= 0.45 * _DPI:
                figures.append((x0, y0, x1, y1))
                continue
            if y1 - y0 < 0.6 * self.usual or x1 - x0 < 0.2 * self.usual:
                continue
            home = _home(self.lines, y0, y1, x0, x1)
            again = self.look_again(x0, y0, x1, y1, PSM.SINGLE_LINE)
            again = again or [_Word("", x0, y0, x1, y1, 0)]
            if home:
                home.words += again
            else:
                self.lines.append(_Line(again, y1, self.usual))
        return figures

    def look_again(self, x0: int, y0: int, x1: int, y1: int, mode: int, larger: int = 1) -> list[_Word]:
        edge = 12
        piece = Image.new("L", (x1 - x0 + 2 * edge, y1 - y0 + 2 * edge), 255)
        piece.paste(self.picture.crop((x0, y0, x1, y1)), (edge, edge))
        if larger > 1:
            piece = piece.resize((piece.width * larger, piece.height * larger), Image.Resampling.BICUBIC)
        words = [w for ln in _recognise(self.engine, piece, mode) for w in ln.words]
        dx, dy = x0 - edge, y0 - edge
        return [
            replace(w, x0=w.x0 + dx, x1=w.x1 + dx, y0=w.y0 + dy, y1=w.y1 + dy, ends=[e + dx for e in w.ends])
            for w in words
        ]

    def figure(self, x0: int, y0: int, x1: int, y1: int) -> None:
        near = 0.15 * _DPI
        own: list[tuple[_Line, _Word]] = []
        for line, cell in [(ln, cell) for ln in self.lines for cell in _cells(ln)]:
            label = len(" ".join(w.text for w in cell)) < 5
            for w in cell:
                inside = x0 < (w.x0 + w.x1) / 2 < x1 and y0 < (w.y0 + w.y1) / 2 < y1
                close = w.x0 < x1 + near and w.x1 > x0 - near and w.y0 < y1 + near and w.y1 > y0 - near
                if inside or (close and label and not _OPTION_RE.match(w.text)):
                    own.append((line, w))
        text = " ".join(w.text for _, w in own)
        if len(text) > 60 or any(_PART_RE.match(w.text) and len(w.text) > 1 for _, w in own):
            return  # a table or a frame around text, not a drawing
        for line, w in own:
            line.words.remove(w)
            x0, y0, x1, y1 = min(x0, w.x0), min(y0, w.y0), max(x1, w.x1), max(y1, w.y1)
        beside = [
            ln
            for ln in self.lines
            if ln.words
            and y0 - self.usual < ln.base < y1
            and ln.words[0].x0 < x1 + 2 * _DPI
            and ln.words[-1].x1 > x0 - 3 * _DPI
        ]
        # Next to the text, a drawing goes with the question that starts there and not with its option B.
        first = [ln for ln in beside if _QUESTION_RE.match(" ".join(w.text for w in ln.words))] or beside
        base = min((ln.base for ln in first), default=(y0 + y1) / 2)
        self.spans.append(self.span(x0, y0, x1, y1, base, self.cut(x0, y0, x1, y1)))

    def after_mark(self, word: _Word, edge: int) -> int:
        """Where the text starts after "A." written close to it: past the widest gap near the dot."""
        left = max(word.x0, edge - int(0.3 * self.usual))
        empty = ~self.dark[word.y0 : word.y1, left : min(word.x1, edge + int(self.usual))].any(axis=0)
        best, run, start = 0, 0, edge - left + 1
        for i, blank in enumerate(empty):
            run = run + 1 if blank else 0
            if run > best:
                best, start = run, i + 1
        return left + start

    def answer_cells(self, line: _Line) -> None:
        """Letters alone in the cells of an answer table are read badly as a line; read them one by one."""
        cells = _cells(line)
        if len(cells) < 2:
            return
        headed = bool(_KEY_HEAD_RE.fullmatch(" ".join(w.text for w in cells[0])))
        if headed:
            cells = cells[1:]
        if any(len(c) > 1 or c[0].x1 - c[0].x0 > 2.5 * self.usual for c in cells):
            return
        words = [c[0] for c in cells]
        if not headed and any(_OPTION_RE.match(w.text) for w in words):
            return
        sure = [w.sure >= _SURE_ANSWER and bool(re.fullmatch(r"\d{1,3}|[A-H]", w.text)) for w in words]
        if sum(sure) < 0.3 * len(words) and not headed:
            return
        for i, w in enumerate(words):
            if sure[i]:
                continue
            text = self.one_letter(w)
            before = words[i - 1].text if i else ""
            after = words[i + 1].text if i + 1 < len(words) else ""
            # A number has to fit between its neighbours: the row "1 2 3" and not a table of measurements.
            in_order = text.isdecimal() and (str(int(text) - 1) == before or str(int(text) + 1) == after)
            if not text.isalpha() and not in_order:
                if not headed and not _KEY_WORD_RE.fullmatch(w.text):
                    continue  # perhaps no answer table at all: it stays a picture
                text = "?"
            better = replace(w, text=text, sure=100)
            line.words[next(j for j, own in enumerate(line.words) if own is w)] = words[i] = better
        # "Câu 6 7 ? 9 10": in the row of numbers the place says which one it is. Never done for letters.
        starts = [int(w.text) - i for i, w in enumerate(words) if w.text.isdecimal()]
        if headed and len(starts) >= 3 and len(set(starts)) == 1:
            for i, w in enumerate(words):
                line.words[next(j for j, own in enumerate(line.words) if own is w)] = replace(
                    w, text=str(starts[0] + i), sure=100
                )

    def one_letter(self, word: _Word) -> str:
        """A letter from A to H or a number, "" when it is not clear."""
        from tesserocr import PSM

        # The box of a word that was not understood is seldom right; take the ink in and around it.
        side = int(0.3 * self.usual)
        left, top = max(0, word.x0 - side), max(0, word.y0 - side)
        ys, xs = np.nonzero(self.dark[top : word.y1 + side, left : word.x1 + side])
        if not len(ys):
            return ""
        box = (left + int(xs.min()), top + int(ys.min()), left + int(xs.max()) + 1, top + int(ys.max()) + 1)
        found = set()
        self.engine.SetVariable("tessedit_char_whitelist", "ABCDEFGH0123456789")
        try:
            for larger in (1, 2):
                seen = self.look_again(*box, PSM.SINGLE_CHAR, larger)
                if (
                    len(seen) == 1
                    and seen[0].sure >= _SURE_ANSWER
                    and re.fullmatch(r"\d{1,3}|[A-H]", seen[0].text)
                ):
                    found.add(seen[0].text)
        finally:
            self.engine.SetVariable("tessedit_char_whitelist", "")
        return found.pop() if len(found) == 1 else ""

    def write(self) -> None:
        level = -math.inf
        for line in sorted(self.lines, key=lambda ln: ln.base):
            # Parts of one row found apart, such as the cells of an answer table, stand on one level.
            line.base = level = level if line.base - level < 0.3 * self.usual else line.base
        for line in self.lines:
            if not line.words:
                continue
            self.answer_cells(line)
            tokens = " ".join(w.text for w in line.words).split()
            keyed = sum(bool(_KEY_WORD_RE.fullmatch(t.strip(".,;"))) for t in tokens)
            options = any(_OPTION_RE.fullmatch(t) for t in tokens) or not all(w.text for w in line.words)
            pairs = sum(bool(_PAIR_RE.fullmatch(t)) for t in tokens)
            is_key = (len(tokens) >= 4 or pairs >= 2) and keyed >= 0.6 * len(tokens) and not options
            for cell in _cells(line):
                self.write_cell(line, cell, is_key)

    def read_alone(self, cell: list[_Word]) -> list[_Word]:
        """An unsure cell once more without its neighbours: wide gaps in a line make words run together."""
        from tesserocr import PSM

        box = min(w.x0 for w in cell), min(w.y0 for w in cell), max(w.x1 for w in cell), max(w.y1 for w in cell)
        again = self.look_again(*box, PSM.SINGLE_LINE)
        before, after = (re.sub(r"\W", "", "".join(w.text for w in words)) for words in (cell, again))
        if len(cell) == len(again) == 1 and cell[0].sure < 30 and again[0].sure >= _SURE_SYMBOLS:
            return again  # the first reading was no more than a guess
        plain = after.replace("_", "").isalpha() and all(w.text for w in cell)
        clear = not any(_unsure(w, self.usual) for w in again)
        # Two readings that differ much are both in doubt.
        return again if plain and clear and abs(len(after) - len(before)) < 3 else cell

    def write_cell(self, line: _Line, cell: list[_Word], is_key: bool) -> None:
        from tesserocr import PSM

        if not is_key and any(_unsure(w, self.usual) or w.sure < 30 for w in cell):
            cell = self.read_alone(cell)
        x0, y0 = cell[0].x0, min(w.y0 for w in cell)
        x1, y1 = max(w.x1 for w in cell), max(w.y1 for w in cell)
        # Noise before a mark is read as a P. Only at the start of a cell: "(PA; PB)" is a formula.
        cell[0].text = re.sub(r"^P(?=[B-H]\)$)", "", cell[0].text)
        text = " ".join(w.text for w in cell)
        if is_key or _ANSWER_LINE_RE.match(text):
            if any(w.sure < _SURE_ANSWER for w in cell):
                again = self.look_again(x0, y0, x1, y1, PSM.SINGLE_LINE)
                first, second = ([re.sub(r"\W", "", w.text) for w in words] for words in (cell, again))
                if first == second:  # the same letters both times
                    cell = [max(pair, key=lambda w: w.sure) for pair in zip(cell, again, strict=True)]
            # A letter that is not clear is no answer; nothing here may be guessed.
            text = " ".join(
                w.text if w.sure >= _SURE_ANSWER else re.sub(r"(?<![^\W\d_])[A-HĐ]\b", "?", w.text) for w in cell
            )
            text = re.sub(r"(?<!\S)(\d{1,3})(?=[A-H]\b)", r"\1.", text)  # the dot of "1.A" is easily lost
            self.spans.append(self.span(x0, y0, x1, y1, line.base, text))
            return
        mark = read_mark(text)
        end = mark.end if mark.kind not in {"", "bullet"} else 0
        start: float = x0
        rest: list[_Word] = []
        at = 0
        for w in cell:
            if at >= end:
                rest.append(w)
            elif at + len(w.text) > end:  # "A.enzim": the mark is part of the word
                cut = end - at
                start = self.after_mark(w, w.ends[cut - 1])
                rest.append(replace(w, text=w.text[cut:], ends=w.ends[cut:]))
            at += len(w.text) + 1
        if rest and rest[0] is cell[-len(rest)]:
            start = rest[0].x0
        if any(_unsure(w, self.usual) for w in rest) and not _FOOTER_RE.match(text):
            top, bottom = min(w.y0 for w in rest), max(w.y1 for w in rest)
            text = text[:end].rstrip() + (" " if end else "") + self.cut(start, top, x1, bottom)
        self.spans.append(self.span(x0, y0, x1, y1, line.base, text))


def read_scan(engine: Any, picture: Image.Image, page_width: float) -> ScannedPage | None:
    """The text and pictures of one scanned page, or None when it cannot be read well enough to be of use."""
    from tesserocr import PSM

    scale = page_width / 72 * _DPI / picture.width
    if picture.width * picture.height * scale * scale > 30_000_000:
        return None  # no sheet of paper
    grey = picture.convert("L")
    if not 0.98 < scale < 1.02:
        grey = grey.resize((round(grey.width * scale), round(grey.height * scale)), Image.Resampling.LANCZOS)
    values = np.asarray(grey)
    paper, black = np.percentile(values, 80), np.percentile(values, 0.01)
    if paper - black < 40:
        return None  # an empty page
    grey = grey.point([int(min(255, max(0, (v - black) * 255 / (paper - black)))) for v in range(256)])
    lean = _lean(np.asarray(grey) < 128)
    if abs(lean) > 0.1:
        grey = grey.rotate(lean, Image.Resampling.BICUBIC, fillcolor=255)
    lines = _recognise(engine, grey, PSM.AUTO)
    if _trust(lines) < _SURE_WORD:
        # Perhaps there are only a few words far apart, or the sheet lay sideways or upside down.
        for turn, mode in ((0, PSM.SPARSE_TEXT), (180, PSM.AUTO), (90, PSM.AUTO), (270, PSM.AUTO)):
            turned = grey.rotate(turn, expand=True)
            other = _recognise(engine, turned, mode)
            if _trust(other) > max(_trust(lines), _SURE_WORD):
                grey, lines = turned, other
                break
        else:
            return None
    sheet = _Sheet(engine, grey, np.asarray(grey) < 128, lines)
    sheet.fractions()  # first: a bar is no line to write on
    sheet.blanks()
    for box in sheet.missed():
        sheet.figure(*box)
    sheet.write()
    out = io.BytesIO()
    grey.save(out, "JPEG", quality=60, optimize=True)
    k = 72 / _DPI
    return ScannedPage(sheet.spans, sheet.pictures, out.getvalue(), grey.width * k, grey.height * k)
