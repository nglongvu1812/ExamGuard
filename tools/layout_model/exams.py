"""Made-up exams in many layouts, with the right reading of each one known."""

from __future__ import annotations

import random
import unicodedata
from dataclasses import dataclass, field, replace

from content import EN_INSTRUCTIONS, SUBJECTS, Writer

LETTERS = "ABCD"


@dataclass
class Piece:
    text: str
    label: str = "I"  # what starts here: see docs/superpowers/plans/2026-12-26-ai-doc-de.md
    mark: str = ""  # u(nderline) | b(old) | c(olour)


@dataclass
class Para:
    pieces: list[Piece]
    auto: tuple[str, str] | None = None  # (which Word list, its format) when Word writes the number itself

    @property
    def text(self) -> str:
        return "".join(p.text for p in self.pieces)


@dataclass
class Grid:
    rows: list[list[Para]]
    borders: bool = True


@dataclass
class Truth:
    stem: str
    options: list[str]
    answer: int | None
    kind: str = "single"


@dataclass
class Exam:
    items: list[Para | Grid] = field(default_factory=list)
    truths: list[Truth] = field(default_factory=list)
    header: str = ""
    footer: str = ""
    columns: int = 1
    secrets: list[str] = field(default_factory=list)  # solution text that students must never see
    style: dict[str, str] = field(default_factory=dict)


# Layouts seen while training, and layouts kept aside to measure on.
QUESTION_MARKS = {
    "train": ["Câu {n}:", "Câu {n}.", "Câu {n})", "CÂU {n}:", "Câu {n:02d}.", "Câu {n}. ({d} điểm)", "Question {n}:", "Question {n}.",
              "{n}.", "{n})", "Bài {n}:", "Bài {n}.", "Câu {n}", "Câu {n} (NB):", "Câu {n}-", "Câu hỏi {n}.", "câu {n}:"],
    "test": ["Câu {n}/", "{n}/", "Câu hỏi số {n}:", "Câu {n} [TH].", "Question {n} -", "Câu {n}. [VD]", "Câu số {n}."],
}  # fmt: skip
OPTION_MARKS = {
    "train": ["{L}.", "{L})", "({L})", "{l}.", "{l})", "{L}:", "{L} ."],
    "test": ["{L}/", "[{L}]", "{L} -", "{L}.)"],
}
OPTION_LAYOUTS = {
    "train": ["row", "row", "two", "each", "each", "table22", "table14", "same_line", "break"],
    "test": ["table41", "tabs", "table_label"],
}
KEYS = {
    "train": ["none", "pairs", "pairs_dash", "grid", "grid_multi", "columns", "inline", "underline", "colour", "bold_label",
              "after_each", "solutions_end"],
    "test": ["star", "codes", "grid_pairs", "chosen"],
}  # fmt: skip


def _pick(rng: random.Random, table: dict[str, list[str]], unseen: bool) -> str:
    return rng.choice(table["test"] if unseen else table["train"])


class Maker:
    def __init__(self, seed: int, *, unseen: bool = False, questions: int | None = None) -> None:
        # unseen: use layouts that evaluate.py keeps apart from the training ones
        r = self.rng = random.Random(seed)
        self.exam = Exam(columns=r.choice([1, 1, 1, 2]))
        self.subject = r.choice([*SUBJECTS, "anh"])
        self.write = Writer(r, self.subject)
        # An unseen exam differs from the training ones in one to three ways.
        odd = set(r.sample(["q", "o", "layout", "key"], r.randint(1, 3))) if unseen else set()
        self.q_mark = _pick(r, QUESTION_MARKS, "q" in odd)
        self.o_mark = _pick(r, OPTION_MARKS, "o" in odd)
        self.layout = _pick(r, OPTION_LAYOUTS, "layout" in odd)
        self.key = _pick(r, KEYS, "key" in odd)
        if self.key == "after_each" and self.q_mark == "Câu {n}":
            self.q_mark = "Câu {n}:"
        self.count = questions or r.choice([1, 2, 3, 5, 8, 10, 12, 20, 25, 40])
        self.auto_q = not unseen and self.q_mark in {"Câu {n}:", "Câu {n}.", "{n}.", "{n})"} and r.random() < 0.15
        self.auto_o = not unseen and self.o_mark in {"{L}.", "{L})", "{l}.", "{l})"} and r.random() < 0.15
        if self.auto_o:
            self.layout = "each"
        self.answers: list[tuple[int, int | None]] = []
        self.shared: tuple[range, str] = (range(0), "")  # text that belongs to several questions
        self.code = str(r.randint(101, 499))
        self.exam.style = {
            "q": self.q_mark, "o": self.o_mark, "layout": self.layout, "key": self.key, "auto": f"{self.auto_q}{self.auto_o}",
        }  # fmt: skip

    # --- small helpers ------------------------------------------------------
    def add(self, *pieces: Piece) -> Para:
        para = Para(list(pieces))
        self.exam.items.append(para)
        return para

    def noise(self, text: str) -> None:
        self.add(Piece(text, "N"))

    def make(self) -> Exam:
        r = self.rng
        self.front()
        sections = r.random() < 0.45
        shared = r.random() < 0.3
        for n in range(1, self.count + 1):
            if n == 1 and sections:
                self.section(1)
            if shared and n + 3 <= self.count and r.random() < 0.1:
                self.passage(n)
            self.question(n)
        if sections and r.random() < 0.6 and self.subject != "anh":
            self.section(2)
            restart = r.random() < 0.6
            for i in range(1, r.randint(2, 5)):
                self.true_false(i if restart else self.count + i)
            if r.random() < 0.6:
                self.section(3)
                for i in range(1, r.randint(2, 5)):
                    self.short_answer(i if restart else self.count + 10 + i)
        if r.random() < 0.7:
            self.noise(r.choice(["--- HẾT ---", "----------- HẾT ----------", "HẾT", "- Hết -", "--- THE END ---", "……… Hết ………"]))
        if r.random() < 0.3:
            self.noise(r.choice(["Thí sinh không được sử dụng tài liệu. Cán bộ coi thi không giải thích gì thêm.",
                                 "Học sinh không sử dụng tài liệu, giáo viên không giải thích gì thêm."]))  # fmt: skip
        self.back()
        return self.exam

    # --- parts of the paper -------------------------------------------------
    def front(self) -> None:
        r, e = self.rng, self.exam
        subject = SUBJECTS[self.subject]
        grade = r.randint(6, 12)
        if r.random() < 0.8:
            left = r.choice(["SỞ GIÁO DỤC VÀ ĐÀO TẠO", "PHÒNG GD&ĐT QUẬN 1", "TRƯỜNG THPT NGUYỄN VĂN A", "TRƯỜNG THCS SỐ 2"])
            right = r.choice([f"ĐỀ KIỂM TRA GIỮA KÌ {r.randint(1, 2)}", "KỲ THI THỬ TỐT NGHIỆP THPT", f"ĐỀ KIỂM TRA MÔN {subject}", "ĐỀ THI HỌC KÌ I"])
            if r.random() < 0.5:
                sep = "\n" if r.random() < 0.6 else ""
                extra = [Piece(sep + "(Đề gồm 04 trang)", "N")] if sep else []
                e.items.append(Grid([[Para([Piece(left, "N"), *extra]), Para([Piece(right, "N")])]], borders=False))
            else:
                self.noise(left)
                self.noise(right)
        if r.random() < 0.6:
            self.noise(f"Môn: {subject} {grade}")
        if r.random() < 0.7:
            self.noise(r.choice([f"Thời gian làm bài: {r.choice([15, 45, 50, 90])} phút, không kể thời gian phát đề", f"Thời gian: {r.choice([15, 45, 60])} phút", "Đề thi gồm 40 câu trắc nghiệm"]))
        if r.random() < 0.5 or self.key == "codes":
            self.noise(r.choice(["Mã đề thi {c}", "Mã đề: {c}", "MÃ ĐỀ {c}"]).format(c=self.code))
        if r.random() < 0.6:
            self.noise(r.choice(["Họ và tên thí sinh: ................................ Số báo danh: ............",
                                 "Họ, tên học sinh:............................ Lớp: ........", "Họ và tên: ______________________ Lớp: _______"]))  # fmt: skip
        if r.random() < 0.15:
            self.noise("――――――――――――――――――――――")
        if r.random() < 0.6:
            e.footer = r.choice(["Trang {p}/4 - Mã đề {c}", "Trang {p}", "{p}", "Trang {p}/4", "Mã đề {c}      Trang {p}/4", "- {p} -"]).replace("{c}", self.code)
        if r.random() < 0.2:
            e.header = r.choice([f"Đề ôn tập {subject.lower()} {grade}", "Tài liệu ôn thi nội bộ", "Giáo viên: Nguyễn Văn A"])

    def section(self, which: int) -> None:
        r = self.rng
        roman = ["", "I", "II", "III"][which]
        head = r.choice([f"PHẦN {roman}.", f"Phần {roman}:", f"{roman}.", f"PHẦN {roman}"]) if self.subject != "anh" else r.choice([f"PART {roman}.", f"{roman}.", "SECTION A:"])
        if which == 1:
            text = r.choice(["Câu trắc nghiệm nhiều phương án lựa chọn. Thí sinh trả lời từ câu 1 đến câu {k}. Mỗi câu hỏi thí sinh chỉ chọn một phương án.",
                             "TRẮC NGHIỆM ({k} câu)", "TRẮC NGHIỆM KHÁCH QUAN (7,0 điểm)", "PHẦN TRẮC NGHIỆM"])  # fmt: skip
            if self.subject == "anh":
                text = r.choice(EN_INSTRUCTIONS) + "."
        elif which == 2:
            text = r.choice(["Câu trắc nghiệm đúng sai. Thí sinh trả lời từ câu 1 đến câu 4. Trong mỗi ý a), b), c), d) ở mỗi câu, thí sinh chọn đúng hoặc sai.",
                             "TRẮC NGHIỆM ĐÚNG SAI", "Câu hỏi đúng/sai (4,0 điểm)"])  # fmt: skip
        else:
            text = r.choice(["Câu trắc nghiệm trả lời ngắn. Thí sinh trả lời từ câu 1 đến câu 6.", "TRẢ LỜI NGẮN", "TỰ LUẬN (3,0 điểm)"])
        title = f"{head} {text}".replace("{k}", str(self.count))
        self.add(Piece(title, "H"))
        self.shared = (range(1, 1000), title) if self.subject == "anh" else (range(0), "")

    def passage(self, n: int) -> None:
        r = self.rng
        last = min(self.count, n + r.randint(1, 4))
        if self.subject == "anh":
            lead = f"{r.choice(EN_INSTRUCTIONS)} from {n} to {last}."
        else:
            lead = r.choice([f"Đọc đoạn tư liệu sau và trả lời các câu hỏi từ {n} đến {last}:", f"Sử dụng dữ kiện sau để trả lời câu {n} {'và' if last == n + 1 else 'đến'} câu {last}.",
                             f"Dựa vào thông tin dưới đây, trả lời các câu từ câu {n} đến câu {last}"])  # fmt: skip
        self.add(Piece(lead, "H"))
        body = self.write.passage()
        for text in body:
            self.add(Piece(text, "I"))
        self.shared = (range(n, last + 1), " ".join([lead, *body]))

    def _question_start(self, n: int, stem: str, *more: Piece) -> Para:
        r = self.rng
        mark = self.q_mark.format(n=n, d=r.choice(["0,25", "0,5", "1"]))
        bold = r.random() < 0.7
        if self.auto_q:
            para = self.add(Piece(stem, "Q"), *more)
            para.auto = ("q", self.q_mark)
            return para
        gap = r.choice([" ", " ", " ", "  ", ""]) if not mark[-1].isalnum() else " "
        return self.add(Piece(mark, "Q", "b" if bold else ""), Piece(gap + stem, "-"), *more)

    def _label(self, i: int, marked: bool) -> Piece:
        text = self.o_mark.format(L=LETTERS[i], l=LETTERS[i].lower())
        style = ""
        if marked and self.key == "star":
            text = "*" + text
        if marked and self.key in {"underline", "colour", "bold_label"}:
            style = "u" if self.key == "underline" else "c"
        return Piece(text, "O", style)

    def question(self, n: int) -> None:
        r = self.rng
        stem = self.write.stem()
        size = r.choice(["tiny", "tiny", "short", "sentence", "long"])
        if self.layout in {"row", "table14", "same_line", "tabs"}:
            size = r.choice(["tiny", "tiny", "short"])
        options: list[str] = []
        while len(options) < 4:
            text = self.write.option(size)
            if text not in options:
                options.append(text)
        answer = r.randrange(4)
        known = self.key != "none"
        extra: list[Para] = []
        if r.random() < 0.12:
            style = r.choice(["({i})", "{i}.", "{i})", "I", "-", "a)"])
            for i, s in enumerate(self.write.statements()):
                mark = {"I": ["I.", "II.", "III.", "IV.", "V."][i], "-": "-", "a)": f"{'abcde'[i]})"}.get(style, style.format(i=i + 1))
                if style == "a)" and self.o_mark[1] == "l":
                    mark = "-"
                extra.append(Para([Piece(f"{mark} {s}", "S")]))
        elif r.random() < 0.08:
            extra.append(Para([Piece(self.write.stem(), "I")]))
        elif r.random() < 0.04:
            head = [Para([Piece(t, "I")]) for t in ("Năm", "2010", "2015", "2020")]
            body = [Para([Piece(t, "I")]) for t in ("Sản lượng", self.write.number(), self.write.number(), self.write.number())]
            self._pending_table = Grid([head, body])
        first = self._question_start(n, stem)
        self.exam.items.extend(extra)
        table = getattr(self, "_pending_table", None)
        if table is not None:
            self.exam.items.append(table)
            del self._pending_table
        self._options(first if not extra and table is None else None, options, answer)
        full = " ".join([stem, *(p.text for p in extra)])
        if table is not None:
            full += " " + " ".join(c.text for row in table.rows for c in row)
        if n in self.shared[0]:
            full = f"{self.shared[1]} {full}"
        self.exam.truths.append(Truth(full, options, answer if known else None))
        self.answers.append((n, answer))
        letter = LETTERS[answer]
        if self.key == "inline":
            self.add(Piece(r.choice(["Đáp án: {a}", "Đáp án đúng: {a}", "ĐÁP ÁN {a}", "Answer: {a}", "Đáp án: {a}."]).format(a=letter), "A"))
        elif self.key == "chosen":
            self.add(Piece(r.choice(["=> Chọn {a}", "Chọn đáp án {a}.", "Chọn {a}."]).format(a=letter), "A"))
        elif self.key == "after_each":
            self._solution(letter)

    def _solution(self, letter: str) -> None:
        r = self.rng
        lines = self.write.solution()
        self.exam.secrets += lines
        head = r.choice(["Lời giải:", "Lời giải", "Hướng dẫn giải:", "Giải thích:", "HDG:", "Hướng dẫn giải", "Giải:"])
        choose = r.choice([f"Chọn {letter}", f"Chọn {letter}.", f"Đáp án: {letter}", f"Đáp án {letter}"])
        if r.random() < 0.5:
            self.add(Piece(head, "E"))
            if r.random() < 0.5:
                self.add(Piece(choose, "A"))
                choose = ""
            for line in lines:
                self.add(Piece(line, "I" if choose or line != lines[0] else "E"))
        else:
            self.add(Piece(f"{head} {lines[0]}", "E"))
            for line in lines[1:]:
                self.add(Piece(line, "I"))
        if choose:
            self.add(Piece(choose, "A"))

    def _options(self, stem: Para | None, options: list[str], answer: int) -> None:
        r = self.rng
        gap = r.choice(["   ", "     ", "\t", "          "])
        body_mark = {"colour": "c", "underline": "u"}.get(self.key, "") if r.random() < 0.5 else ""

        def cell(i: int) -> list[Piece]:
            space = "" if options[i][0].isalpha() and r.random() < 0.03 else " "
            return [self._label(i, i == answer), Piece(space + options[i], "-", body_mark if i == answer else "")]

        if self.layout in {"row", "tabs", "same_line", "break"}:
            pieces: list[Piece] = []
            sep = {"tabs": "\t", "break": "\n"}.get(self.layout, gap)
            for i in range(4):
                pieces += ([Piece(sep, "-")] if i else []) + cell(i)
            if self.layout in {"same_line", "break"} and stem is not None:
                stem.pieces += [Piece("\n" if self.layout == "break" else r.choice(["\n", "  ", " "]), "-"), *pieces]
            else:
                self.add(*pieces)
        elif self.layout == "two":
            self.add(*cell(0), Piece(gap, "-"), *cell(1))
            self.add(*cell(2), Piece(gap, "-"), *cell(3))
        elif self.layout == "each":
            for i in range(4):
                para = self.add(*cell(i))
                if self.auto_o:
                    para.pieces = [replace(para.pieces[1], text=options[i], label="O")]
                    para.auto = (f"o{len(self.exam.truths)}", self.o_mark)
        elif self.layout == "table22":
            order = [[0, 1], [2, 3]]
            self.exam.items.append(Grid([[Para(cell(i)) for i in row] for row in order], borders=False))
        elif self.layout == "table14":
            self.exam.items.append(Grid([[Para(cell(i)) for i in range(4)]], borders=False))
        elif self.layout == "table41":
            self.exam.items.append(Grid([[Para(cell(i))] for i in range(4)], borders=False))
        else:  # the label in one cell, the text in the next
            self.exam.items.append(
                Grid([[Para([self._label(i, i == answer)]), Para([Piece(options[i], "I", body_mark if i == answer else "")])] for i in range(4)], borders=False)
            )

    def true_false(self, n: int) -> None:
        stem = self.write.fill("Cho {n} {a}. Mỗi phát biểu sau đúng hay sai?")
        self._question_start(n, stem)
        statements = self.write.statements()[:4]
        style = self.rng.choice(["{}) ", "{}. "])
        for i, s in enumerate(statements):
            statements[i] = style.format("abcd"[i]) + s
            self.add(Piece(statements[i], "S"))
        self.exam.truths.append(Truth(" ".join([stem, *statements]), [], None, "tf"))

    def short_answer(self, n: int) -> None:
        stem = self.write.fill("Cho {n} có giá trị {x}. Tính {m} (làm tròn đến hàng phần mười).")
        self._question_start(n, stem)
        if self.rng.random() < 0.3:
            self.add(Piece("Trả lời: ............", "N"))
        self.exam.truths.append(Truth(stem, [], None, "short"))

    def back(self) -> None:
        r = self.rng
        key = self.key
        if key not in {"pairs", "pairs_dash", "grid", "grid_multi", "columns", "solutions_end", "codes", "grid_pairs"}:
            return
        heading = r.choice(["ĐÁP ÁN", "BẢNG ĐÁP ÁN", "Đáp án", "ĐÁP ÁN THAM KHẢO", "BẢNG ĐÁP ÁN THAM CHIẾU", "ANSWER KEY", "ĐÁP ÁN ĐỀ THI"])
        if key == "solutions_end":
            self.add(Piece(r.choice(["HƯỚNG DẪN GIẢI CHI TIẾT", "LỜI GIẢI CHI TIẾT", "ĐÁP ÁN VÀ LỜI GIẢI"]), "E"))
            for n, a in self.answers:
                lines = self.write.solution()
                self.exam.secrets += lines
                mark = self.q_mark.format(n=n, d="0,25")
                choose = f"Chọn {LETTERS[a or 0]}"
                self.add(Piece(f"{mark} {choose}", "E"))
                for line in lines:
                    self.add(Piece(line, "I"))
            return
        letters = [(n, LETTERS[a or 0]) for n, a in self.answers]
        if key == "pairs" and (len(letters) <= 12 or r.random() < 0.2) and r.random() < 0.6:
            fmt = r.choice(["{n}{a}", "{n}.{a}", "{n}-{a}", "{n}. {a}"])
            text = r.choice([" ", "  ", ", ", "; "]).join(fmt.format(n=n, a=a) for n, a in letters)
            self.add(Piece(f"{r.choice([heading, 'KEY', 'Key'])}{r.choice([': ', ' ', ':'])}{text}", "K"))
            return
        self.add(Piece(heading, "K"))
        if key in {"pairs", "pairs_dash"}:
            fmt = r.choice(["{n}.{a}", "{n}. {a}", "{n}{a}", "{n}: {a}"] if key == "pairs" else ["{n}-{a}", "{n} - {a}", "Câu {n}: {a}"])
            size = r.choice([5, 10, 10])
            for i in range(0, len(letters), size):
                self.add(Piece(r.choice(["  ", "   ", ", ", "\t"]).join(fmt.format(n=n, a=a) for n, a in letters[i : i + size]), "K"))
            return
        wide = r.choice([5, 10])
        rows: list[list[str]] = []
        if key == "columns":
            rows = [["Câu", "Đáp án"], *([str(n), a] for n, a in letters)]
        elif key == "codes":
            codes = sorted({self.code, *(str(int(self.code) + i) for i in range(1, 4))})
            rows = [["Câu", *codes]]
            for n, a in letters:
                rows.append([str(n), *(a if c == self.code else r.choice(LETTERS) for c in codes)])
        elif key == "grid_pairs":
            fmt = r.choice(["{n}: {a}", "{n}.{a}", "{n}-{a}"])
            for i in range(0, len(letters), wide):
                rows.append([fmt.format(n=n, a=a) for n, a in letters[i : i + wide]])
        else:
            named = r.random() < 0.7
            for i in range(0, len(letters), wide):
                part = letters[i : i + wide]
                pad = [""] * (wide - len(part))
                rows.append([*(["Câu"] if named else []), *(str(n) for n, _ in part), *pad])
                rows.append([*(["Đáp án"] if named else []), *(a for _, a in part), *pad])
        width = max(len(row) for row in rows)
        self.exam.items.append(Grid([[Para([Piece(t, "K")]) for t in [*row, *[""] * (width - len(row))]] for row in rows]))


def make_exam(seed: int, *, unseen: bool = False, questions: int | None = None) -> Exam:
    exam = Maker(seed, unseen=unseen, questions=questions).make()
    # Vietnamese typed on a Mac sometimes keeps its accents apart from the letters.
    if seed % 23 == 0:
        for item in exam.items:
            for para in [item] if isinstance(item, Para) else [c for row in item.rows for c in row]:
                for piece in para.pieces:
                    piece.text = unicodedata.normalize("NFD", piece.text)
    return exam
