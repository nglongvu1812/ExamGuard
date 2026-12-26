"""v1.0: the layouts of real national-exam papers. Every exam here is made up."""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any

from app.converters.docx_adapter import extract_docx_elements
from app.converters.layout_reader import ReadExam, read_exams
from app.converters.pdf_adapter import extract_pdf_elements
from app.converters.segmenter import SegmentedQuestionDraft
from app.services.export_service import ensure_pdf_fonts
from docx import Document
from docx.document import Document as DocxDocument
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session


def test_pdf_words_written_in_pieces_are_put_together(tmp_path: Path) -> None:
    """Word writes "Chọn đáp án" as "Ch" "ọ" "n đáp án" when the font of the exam lacks a letter."""
    regular, bold = ensure_pdf_fonts()
    out = io.BytesIO()
    page = canvas.Canvas(out)
    for row, pieces in enumerate((["Ch", "ọ", "n k", "ế", "t qu", "ả", " đúng"], ["S", "ố", " m", "ộ", "t"])):
        x = 60.0
        for n, piece in enumerate(pieces):
            font = bold if n % 2 else regular
            width = pdfmetrics.stringWidth(piece, font, 12)
            page.setFont(font, 12)
            # A space at the edge of a piece is left out of the file and shows only as a gap.
            shift = pdfmetrics.stringWidth(" ", font, 12) if piece.startswith(" ") else 0
            page.drawString(x + shift, 760 - 30 * row, piece.strip())
            x += width
    page.save()
    with Session() as db:
        elements, _ = extract_pdf_elements(out.getvalue(), db=db, assets_dir=tmp_path)
    assert [e.paragraph.plain_text for e in elements if e.paragraph] == ["Chọn kết quả đúng", "Số một"]


# ---------------------------------------------------------------- papers in three parts


def _table(doc: DocxDocument, rows: list[list[str]]) -> None:
    table = doc.add_table(rows=len(rows), cols=len(rows[0]))
    for row, cells in zip(table.rows, rows, strict=True):
        for cell, text in zip(row.cells, cells, strict=True):
            cell.text = text


def _read(doc: DocxDocument, tmp_path: Path) -> list[ReadExam]:
    out = io.BytesIO()
    doc.save(out)
    with Session() as db:
        return read_exams(extract_docx_elements(out.getvalue(), db=db, assets_dir=tmp_path))


def _text(blocks: list[dict[str, Any]]) -> str:
    return "".join(b.get("text", "") for b in blocks)


FRONT = [
    "PHẦN I. Thí sinh trả lời từ câu 1 đến câu 3. Mỗi câu hỏi thí sinh chỉ chọn một phương án.",
    "Câu 1. Thủ đô của nước Việt Nam là thành phố nào?",
    "A. Huế. B. Hà Nội. C. Đà Nẵng. D. Cần Thơ.",
    "Câu 2. Cho các phát biểu sau:",
    "(1) Nước sôi ở 100 độ.",
    "(2) Nước đá nổi trên nước.",
    "(3) Nước là đơn chất.",
    "Số phát biểu đúng là",
    "A. 1. B. 2. C. 3. D. 0.",
    "Câu 3. Kim loại nào sau đây nhẹ nhất?",
    "A. Sắt.",
    "B. Đồng.",
    "C. Vàng.",
    "D. Nhôm.",
    "PHẦN II. Thí sinh trả lời từ câu 1 đến câu 2. Trong mỗi ý a), b), c), d), thí sinh chọn đúng hoặc sai.",
    "Câu 1. Bạn An đun một ấm nước trên bếp.",
    "Sau 5 phút thì nước sôi.",
    "a) Nước nhận nhiệt từ bếp.",
    "b) Khi sôi, nhiệt độ của nước vẫn tăng.",
    "c) Hơi nước bay ra từ vòi ấm.",
    "d) Bếp không tỏa nhiệt.",
    "Câu 2. Xét số tự nhiên 12.",
    "a) 12 chia hết cho 5.",
    "b) 12 chia hết cho 4.",
    "c) 12 là số lẻ.",
    "d) 12 lớn hơn 10.",
    "PHẦN III. Thí sinh trả lời từ câu 1 đến câu 3.",
    "Câu 1. Một lớp có 20 bạn nam và 15 bạn nữ. Lớp có bao nhiêu bạn?",
    "Dùng thông tin sau cho Câu 2 và Câu 3: Một xe đi 60 km trong 1,5 giờ.",
    "Câu 2. Tốc độ của xe là bao nhiêu km/h?",
    "Câu 3. Sau 0,5 giờ xe đi được bao nhiêu km?",
    "-------- HẾT --------",
    "Thí sinh không được sử dụng tài liệu.",
]
STEMS = [
    "Thủ đô của nước Việt Nam là thành phố nào?",
    "Cho các phát biểu sau:\n(1) Nước sôi ở 100 độ.\n(2) Nước đá nổi trên nước.\n(3) Nước là đơn chất.\n"
    "Số phát biểu đúng là",
    "Kim loại nào sau đây nhẹ nhất?",
    "Bạn An đun một ấm nước trên bếp.\nSau 5 phút thì nước sôi.",
    "Xét số tự nhiên 12.",
    "Một lớp có 20 bạn nam và 15 bạn nữ. Lớp có bao nhiêu bạn?",
    "Dùng thông tin sau cho Câu 2 và Câu 3: Một xe đi 60 km trong 1,5 giờ.\nTốc độ của xe là bao nhiêu km/h?",
    "Dùng thông tin sau cho Câu 2 và Câu 3: Một xe đi 60 km trong 1,5 giờ.\nSau 0,5 giờ xe đi được bao nhiêu km?",
]
KINDS = ["single_choice"] * 3 + ["true_false"] * 2 + ["short_answer"] * 3


def _answers(drafts: list[SegmentedQuestionDraft]) -> list[str]:
    """ "B" for a choice, "ĐSĐS" for true or false, the text of a short answer, "" when none is known."""
    out = []
    for d in drafts:
        if d.kind == "true_false":
            said = dict(a.rsplit(":", 1) for a in d.correct_option_ids)
            out.append("".join({"true": "Đ", "false": "S"}[said[o.option_id]] for o in d.options if said))
        elif d.kind == "short_answer":
            out.append("|".join(d.correct_option_ids))
        else:
            out.append("".join(o.label for o in d.options if o.option_id in d.correct_option_ids))
    return out


def _front() -> DocxDocument:
    doc = Document()
    for line in FRONT:
        doc.add_paragraph(line)
    return doc


def _check(exams: list[ReadExam], answers: list[str]) -> None:
    [exam] = exams
    assert [d.kind for d in exam.drafts] == KINDS
    assert [_text(d.blocks) for d in exam.drafts] == STEMS
    assert [len(d.options) for d in exam.drafts] == [4, 4, 4, 4, 4, 0, 0, 0]
    assert _text(exam.drafts[3].options[3].blocks) == "Bếp không tỏa nhiệt."
    assert _answers(exam.drafts) == answers


def test_three_parts_with_answer_tables_and_worked_solutions(tmp_path: Path) -> None:
    doc = _front()
    doc.add_paragraph("ĐÁP ÁN VÀ LỜI GIẢI THAM KHẢO")
    doc.add_paragraph("Phần I. Trắc nghiệm nhiều phương án lựa chọn")
    _table(doc, [["Câu", "1", "2", "3"], ["Đáp án", "B", "B", "D"]])
    doc.add_paragraph("Phần II. Trắc nghiệm đúng – sai")
    _table(doc, [["Câu", "a)", "b)", "c)", "d)"], ["1", "Đúng", "Sai", "Đúng", "Sai"], ["2", "S", "Đ", "S", "Đ"]])
    doc.add_paragraph("Phần III. Trắc nghiệm trả lời ngắn")
    _table(doc, [["Câu", "1", "2", "3"], ["Đáp án", "35", "40", "20"]])
    doc.add_paragraph("LỜI GIẢI CHI TIẾT")
    doc.add_paragraph("PHẦN I")
    _table(
        doc, [["Câu", "Đáp án", "Lời giải"], ["1", "B", "Hà Nội là thủ đô."], ["2", "B", "(1), (2) đúng. Chọn B."]]
    )
    doc.add_paragraph("PHẦN II")
    doc.add_paragraph("Câu 1.")
    doc.add_paragraph("a) Đúng. Bếp nóng hơn nước.")
    doc.add_paragraph("PHẦN III")
    doc.add_paragraph("Câu 1.")
    doc.add_paragraph("20 + 15 = 35. Vậy đáp án là 35.")
    _check(_read(doc, tmp_path), ["B", "B", "D", "ĐSĐS", "SĐSĐ", "35", "40", "20"])


def test_three_parts_answered_only_in_the_solutions(tmp_path: Path) -> None:
    doc = _front()
    for line in [
        "HƯỚNG DẪN GIẢI",
        "PHẦN I",
        "Câu 1.",
        "Phương pháp: Nhớ lại bài học.",
        "Chọn B.",
        "Câu 2. Chọn B. 2.",
        "Lời giải: Phát biểu (3) sai vì nước là hợp chất.",
        "Câu 3. Chọn D.",
        "PHẦN II",
        "Câu 1",
        "Đáp án: a) Đúng; b) Sai; c) Đúng; d) Sai.",
        "Câu 2",
        "Kết luận:",
        "a) Sai   b) Đúng   c) Sai   d) Đúng",
        "PHẦN III",
        "Câu 1.",
        "Đáp số: 35",
        "Câu 2.",
        "Tốc độ bằng 60 : 1,5. Đáp án: 40.",
        "Câu 3.",
        "Quãng đường là 40 . 0,5.",
    ]:
        doc.add_paragraph(line)
    # Nothing says plainly what the last answer is, so nothing is chosen.
    _check(_read(doc, tmp_path), ["B", "B", "D", "ĐSĐS", "SĐSĐ", "35", "40", ""])


def test_two_answers_that_differ_are_left_to_the_teacher(tmp_path: Path) -> None:
    doc = _front()
    doc.add_paragraph("ĐÁP ÁN")
    doc.add_paragraph("PHẦN II")
    _table(doc, [["Câu", "a", "b", "c", "d"], ["1", "Đ", "S", "Đ", "S"], ["2", "Đ", "", "S", "Đ"]])
    doc.add_paragraph("PHẦN III")
    _table(doc, [["Câu", "Đáp án"], ["1", "35"], ["2", "40"]])
    doc.add_paragraph("LỜI GIẢI")
    doc.add_paragraph("PHẦN II")
    doc.add_paragraph("Câu 1. a) Sai. Vì bếp tắt.")
    doc.add_paragraph("PHẦN III")
    doc.add_paragraph("Câu 1. Đáp số: 36")
    doc.add_paragraph("Câu 2. Đáp số: 40,0")
    [exam] = _read(doc, tmp_path)
    assert _answers(exam.drafts) == ["", "", "", "", "", "", "40", ""]
    warned = [d.warnings for d in exam.drafts]
    assert "ANSWERS_CLASH" in warned[3] and "ANSWERS_CLASH" in warned[5]
    # Three of four answers are not an answer.
    assert "ANSWER_NOT_FOUND" in warned[4]


def test_a_file_of_several_exams_gives_several(tmp_path: Path) -> None:
    doc = Document()

    def paper(n: int, *, solved: bool) -> None:
        _table(doc, [[f"ĐỀ {n}", "ĐÁP ÁN VÀ LỜI GIẢI" if solved else "ĐỀ THI THỬ\nMÔN: TIẾNG ANH"]])
        if solved and n == 1:
            doc.add_paragraph("BẢNG ĐÁP ÁN")
            _table(doc, [["1.B", "2.C"]])
        for q, (stem, right) in enumerate(((f"She ____ to school in exam {n}.", "A"), ("They are ____.", "D")), 1):
            doc.add_paragraph(f"Question {q}: {stem}")
            doc.add_paragraph("A. goes B. go C. going D. gone")
            if solved and n == 2:
                doc.add_paragraph("Giải thích:")
                doc.add_paragraph("A. goes: động từ thêm es")
                doc.add_paragraph(f"→ Chọn đáp án {right}")

    paper(1, solved=False)
    paper(2, solved=False)
    doc.add_paragraph("ĐÁP ÁN VÀ LỜI GIẢI CHI TIẾT")
    paper(1, solved=True)
    paper(2, solved=True)
    exams = _read(doc, tmp_path)
    assert [e.name for e in exams] == ["Đề 1", "Đề 2"]
    assert [[_text(d.blocks) for d in e.drafts] for e in exams] == [
        ["She ____ to school in exam 1.", "They are ____."],
        ["She ____ to school in exam 2.", "They are ____."],
    ]
    assert [_answers(e.drafts) for e in exams] == [["B", "C"], ["A", "D"]]


def test_sentences_to_put_in_order_are_not_the_options(tmp_path: Path) -> None:
    doc = Document()
    doc.add_paragraph("Mark the letter A, B, C or D to indicate the best arrangement of sentences.")
    for q, first in enumerate(("Dear Sir,", "a. Nam: Fine, thanks."), 1):
        doc.add_paragraph(f"Question {q}:")
        doc.add_paragraph(first)
        doc.add_paragraph("b. I am writing to ask about the trip.")
        doc.add_paragraph("c. I look forward to hearing from you.")
        doc.add_paragraph("A. a-b-c B. c-b-a C. b-c-a D. b-a-c")
    doc.add_paragraph("Question 3: The sun ____ in the east.")
    doc.add_paragraph("A. rises B. rise C. rising D. rose")
    [exam] = _read(doc, tmp_path)
    assert [d.source_number for d in exam.drafts] == [1, 2, 3]
    assert [[o.label for o in d.options] for d in exam.drafts] == [["A", "B", "C", "D"]] * 3
    assert _text(exam.drafts[0].blocks).endswith(
        "Dear Sir,\nb. I am writing to ask about the trip.\nc. I look forward to hearing from you."
    )
    assert "a. Nam: Fine, thanks.\nb. I am" in _text(exam.drafts[1].blocks)


def test_solutions_under_every_question_stay_as_they_were(tmp_path: Path) -> None:
    """ "Lời giải" after each question is no end of the exam."""
    doc = Document()
    for n, right in ((1, "A"), (2, "C"), (3, "B")):
        doc.add_paragraph(f"Câu {n}. Kết quả của phép tính {n} + {n} là bao nhiêu?")
        for letter, value in zip("ABCD", (2 * n, 7, 9, 11), strict=True):
            doc.add_paragraph(f"{letter}. {value}")
        doc.add_paragraph("Lời giải")
        doc.add_paragraph(f"Chọn {right}")
    [exam] = _read(doc, tmp_path)
    assert _answers(exam.drafts) == ["A", "C", "B"]


def test_a_lost_heading_and_a_misread_letter_do_not_lose_the_parts(tmp_path: Path) -> None:
    """A scan may lose the headings of parts I and III and read "c)" as "e)"."""
    doc = Document()
    for line in FRONT[1:]:
        if not line.startswith("PHẦN III"):
            doc.add_paragraph(
                line.replace("PHẦN II.", "PHẢN I.").replace("c)", "e)", 1) if line[0] in "Pc" else line
            )
    for line in ("HƯỚNG DẪN GIẢI", "PHẦN I", "Câu 1. Chọn B.", "PHẦN II", "Câu 1. a) Đúng b) Sai c) Đúng d) Sai"):
        doc.add_paragraph(line)
    [exam] = _read(doc, tmp_path)
    assert [d.kind for d in exam.drafts] == KINDS
    assert [o.label for o in exam.drafts[3].options] == ["a", "b", "c", "d"]
    assert _answers(exam.drafts) == ["B", "", "", "ĐSĐS", "", "", "", ""]


def test_words_about_other_options_in_a_solution_are_not_the_answer(tmp_path: Path) -> None:
    doc = Document()
    for n in (1, 2, 3):
        doc.add_paragraph(f"Question {n}: The word number {n} is ____.")
        doc.add_paragraph("A. goes B. go C. going D. gone")
    doc.add_paragraph("ĐÁP ÁN VÀ LỜI GIẢI CHI TIẾT")
    _table(doc, [["1.A", "2.B", "3.C"]])
    doc.add_paragraph("Question 1:")
    doc.add_paragraph("Đáp án B không chia động từ. Cần động từ: chọn B hoặc A.")
    doc.add_paragraph("In 1. A long time, 2. Both sides and 3. Can we, 1 B, 2 C, 3 D are only words of a passage.")
    doc.add_paragraph("→ Chọn đáp án A")
    doc.add_paragraph("Question 2:")
    doc.add_paragraph("→ Chọn đáp án D")
    [exam] = _read(doc, tmp_path)
    assert _answers(exam.drafts) == ["A", "", "C"]
    assert "ANSWERS_CLASH" in exam.drafts[1].warnings


def test_letters_inside_sentences_and_orders_are_not_options(tmp_path: Path) -> None:
    doc = Document()
    doc.add_paragraph("Question 1: The sun ____ in the east.")
    doc.add_paragraph("A. rises B. rise C. rising D. rose")
    doc.add_paragraph("Question 2.")
    doc.add_paragraph("a. B: No, it is a boring job.")
    doc.add_paragraph("b. A: Would you like to be a baker?")
    doc.add_paragraph("c. B: I would rather teach.")
    doc.add_paragraph("A. b-a-c B. a-b-c C. c-b-a D. b-c-a")
    doc.add_paragraph("Question 3.")
    doc.add_paragraph("a. Tom: I agree with you.")
    doc.add_paragraph("b. Lan: We need to act now.")
    doc.add_paragraph("c. Lan: Every effort counts.")
    doc.add_paragraph("A. a. b. c B. c. a. b C. b. a. c D. c. b. a")
    doc.add_paragraph("Question 4. Where does this sentence best fit?")
    doc.add_paragraph("A. I B. II С. III D. IV")  # the third letter is a Russian one
    doc.add_paragraph("Read the following passage and mark the letter A, B, C or D from 5 to 6.")
    doc.add_paragraph("We received many (5)____ and a/an (6)____ of thanks.")
    for n in (5, 6):
        doc.add_paragraph(f"Question {n}. A. letters B. ideas C. note D. word")
    [exam] = _read(doc, tmp_path)
    assert [[o.label for o in d.options] for d in exam.drafts] == [["A", "B", "C", "D"]] * 6
    orders = [re.sub(r"\s", "", _text(o.blocks)) for o in exam.drafts[2].options]
    assert orders == ["a.b.c", "c.a.b", "b.a.c", "c.b.a"]
    assert "a. B: No, it is a boring job.\nb. A: Would" in _text(exam.drafts[1].blocks)
    assert "a/an (6)____ of thanks." in _text(exam.drafts[4].blocks)


def test_choices_with_small_letters_are_no_statements(tmp_path: Path) -> None:
    doc = Document()
    doc.add_paragraph("PHẦN I TRẮC NGHIỆM (6 câu)")
    for n in range(1, 7):
        doc.add_paragraph(f"Câu {n}: Số {n} cộng 2 bằng bao nhiêu?")
        for letter, value in zip("abcd", (n, n + 1, n + 2, n + 3), strict=True):
            doc.add_paragraph(f"{letter}) {value}")
    doc.add_paragraph("II. Câu hỏi đúng/sai (4,0 điểm)")
    doc.add_paragraph("Câu 7. Xét số 12.")
    for letter in "abcd":
        doc.add_paragraph(f"{letter}. Số 12 lớn hơn số {ord(letter) - 90}.")
    doc.add_paragraph("ĐÁP ÁN THAM KHẢO")
    doc.add_paragraph("Câu 1: C, Câu 2: C, Câu 3: C")
    doc.add_paragraph("Câu 4: A")
    doc.add_paragraph("5. B 6. D")
    [exam] = _read(doc, tmp_path)
    assert [d.kind for d in exam.drafts] == ["single_choice"] * 6 + ["true_false"]
    assert [len(d.options) for d in exam.drafts] == [4] * 7
    assert _answers(exam.drafts) == ["C", "C", "C", "A", "B", "D", ""]


def test_parts_of_an_exam_with_bare_numbers(tmp_path: Path) -> None:
    doc = Document()
    doc.add_paragraph("Phần I: TRẮC NGHIỆM KHÁCH QUAN (7,0 điểm)")
    for n in range(1, 5):
        doc.add_paragraph(f"{n}. Số {n} cộng 2 bằng bao nhiêu?")
        doc.add_paragraph("   ".join(f"({letter}) {n + k}" for k, letter in enumerate("ABCD")))
    doc.add_paragraph("Phần II: TRẮC NGHIỆM ĐÚNG SAI")
    doc.add_paragraph("1. Xét số 12.")
    for letter in "abcd":
        doc.add_paragraph(f"{letter}. Số 12 lớn hơn số {ord(letter) - 90}.")
    doc.add_paragraph("Phần III: TRẢ LỜI NGẮN")
    doc.add_paragraph("1. Tính 40 cộng 2.")
    doc.add_paragraph("- Hết -")
    doc.add_paragraph("Học sinh không dùng tài liệu, giáo viên không giải thích gì thêm.")
    doc.add_paragraph("BẢNG ĐÁP ÁN")
    _table(doc, [["Câu", "1", "2", "3", "4"], ["Đáp án", "C", "C", "C", "A"]])
    [exam] = _read(doc, tmp_path)
    assert [d.kind for d in exam.drafts] == ["single_choice"] * 4 + ["true_false", "short_answer"]
    assert _answers(exam.drafts) == ["C", "C", "C", "A", "", ""]
    assert _text(exam.drafts[5].blocks) == "Tính 40 cộng 2."


def test_bare_numbers_in_the_solutions_too(tmp_path: Path) -> None:
    doc = Document()
    for n in range(1, 5):
        doc.add_paragraph(f"{n}. Số {n} cộng 2 bằng bao nhiêu?")
        doc.add_paragraph("   ".join(f"{letter}. {n + k}" for k, letter in enumerate("ABCD")))
    doc.add_paragraph("HƯỚNG DẪN GIẢI")
    for n, right in enumerate("CCAD", 1):
        doc.add_paragraph(f"{n}. Chọn {right}")
        doc.add_paragraph("Phương án B sai vì cộng nhầm. Hai bước:")
        doc.add_paragraph("1. Viết phép tính.")
    [exam] = _read(doc, tmp_path)
    assert _answers(exam.drafts) == ["C", "C", "A", "D"]


def test_a_table_of_answers_typed_with_spaces_is_no_question(tmp_path: Path) -> None:
    doc = Document()
    for n in range(1, 7):
        doc.add_paragraph(f"{n}. Số {n} cộng 2 bằng bao nhiêu?")
        doc.add_paragraph("   ".join(f"{letter}. {n + k}" for k, letter in enumerate("ABCD")))
    for line in ("PHẦN II. ĐÚNG SAI", "1. Xét số 5.", "a) Số lẻ.", "b) Số chẵn.", "c) Lớn.", "d) Nhỏ."):
        doc.add_paragraph(line)
    doc.add_paragraph("BẢNG ĐÁP ÁN")
    for line in ("Câu   1   2   3", "Đáp án   C   C   A", "Câu   4   5   6", "Đáp án   D   C   B"):
        doc.add_paragraph(line)
    [exam] = _read(doc, tmp_path)
    assert _answers(exam.drafts) == ["C", "C", "A", "D", "C", "B", ""]


# ---------------------------------------------------------------- words underlined, gaps to fill


def _line(doc: DocxDocument, *runs: str) -> None:
    """One line; what is between underscores is underlined."""
    paragraph = doc.add_paragraph()
    for run in runs:
        paragraph.add_run(run.strip("_")).underline = run.startswith("_")


def _underlined(blocks: list[dict[str, Any]]) -> list[str]:
    return [b["text"] for b in blocks if b.get("underline")]


def test_words_the_question_is_about_stay_underlined(tmp_path: Path) -> None:
    doc = Document()
    _line(doc, "Read the passage and answer questions 1 to 2.")
    _line(doc, "The new road is ", "_feasible_", ", but it costs a lot. ", "_They_", " will vote soon.")
    _line(doc, "Question 1. ", "The underlined word ", "_They_", " refers to")
    for option in ("A. people", "B. roads", "C. costs", "D. votes"):
        _line(doc, option)
    _line(doc, "Question 2. The word feasible is closest in meaning to")
    for option in ("A. possible", "B. new", "C. long", "D. cheap"):
        _line(doc, option)
    _line(doc, "Question 3. Choose the word whose underlined part is said differently.")
    _line(doc, "A. h", "_a_", "t")
    _line(doc, "B. c", "_a_", "t")
    _line(doc, "C. l", "_a_", "te")
    _line(doc, "D. m", "_a_", "p")
    drafts = _read(doc, tmp_path)[0].drafts
    assert _underlined(drafts[0].blocks) == ["feasible", "They", "They"]
    assert "costs a lot. They will vote" in _text(drafts[0].blocks)
    assert [_underlined(o.blocks) for o in drafts[2].options] == [["a"]] * 4
    assert [_text(o.blocks) for o in drafts[2].options] == ["hat", "cat", "late", "map"]
    assert not any("UNDERLINE_LOST" in d.warnings for d in drafts)


def test_an_underlined_answer_is_never_shown(tmp_path: Path) -> None:
    doc = Document()
    for n in range(1, 4):
        _line(doc, f"Câu {n}. Số {n} cộng một bằng bao nhiêu?")
        _line(doc, "A. chín   ", f"_B. {n + 1}_", "   C. tám   D. bảy")
    _line(doc, "Câu 4. Chọn từ đúng.")
    _line(doc, "A. ba")
    _line(doc, "B. ", "_bốn_", " con")  # only part of the right option: no answer, and no hint either
    _line(doc, "C. năm")
    _line(doc, "D. sáu")
    drafts = _read(doc, tmp_path)[0].drafts
    assert [len(d.options) for d in drafts] == [4] * 4
    assert [d.correct_option_ids == [d.options[1].option_id] for d in drafts] == [True, True, True, False]
    for d in drafts:
        assert not _underlined(d.blocks)
        assert not any(_underlined(o.blocks) for o in d.options)


def test_lost_underlines_are_reported(tmp_path: Path) -> None:
    doc = Document()
    for n in range(1, 4):
        _line(doc, f"Question {n}. What does the underlined word mean?")
        _line(doc, "A. one   B. two   C. three   D. four")
    assert all("UNDERLINE_LOST" in d.warnings for d in _read(doc, tmp_path)[0].drafts)


def test_a_question_with_only_options_says_which_gap_it_fills(tmp_path: Path) -> None:
    """Students get the questions in another order, so "(2)" has to be told."""
    doc = Document()
    _line(doc, "Read the text and choose the best word for each of the numbered blanks from 1 to 3.")
    _line(doc, "We (1)_____ to school by bus. The bus (2) ______ late, so we (3)____ home.")
    for n in range(1, 4):
        _line(doc, f"Question {n}. A. go   B. goes   C. went   D. gone")
    _line(doc, "Question 4. Pick a colour.")
    _line(doc, "A. red   B. blue   C. pink   D. grey")
    drafts = _read(doc, tmp_path)[0].drafts
    assert [_text(d.blocks).split("\n")[-1] for d in drafts] == [
        "Chỗ trống (1)",
        "Chỗ trống (2)",
        "Chỗ trống (3)",
        "Pick a colour.",
    ]


def test_a_gap_that_cannot_be_told_is_reported(tmp_path: Path) -> None:
    doc = Document()
    _line(doc, "Read the text and choose the best word for each blank from 1 to 3.")
    _line(doc, "We ______ to school by bus. The bus ______ late, so we ______ home.")
    for n in range(1, 4):
        _line(doc, f"Question {n}. A. go   B. goes   C. went   D. gone")
    assert all("GAP_UNKNOWN" in d.warnings for d in _read(doc, tmp_path)[0].drafts)


def test_a_list_inside_a_shared_text_stays_with_it(tmp_path: Path) -> None:
    doc = Document()
    _line(doc, "Question 1. Pick a colour.")
    _line(doc, "A. red   B. blue   C. pink   D. grey")
    _line(doc, "Read the following leaflet and choose the best word for each of the numbered blanks from 2 to 4.")
    _line(doc, "KEEP OUR SCHOOL CLEAN!")
    _line(doc, "Facts: every day we (2)______ many bags away.")
    _line(doc, "What you can do:")
    _line(doc, "• Bring a bottle! It is a simple way (3)______ less plastic at school.")
    _line(doc, "• Sort your rubbish! Paper and glass can be (4)______ again and again.")
    for n in range(2, 5):
        _line(doc, f"Question {n}. A. throw   B. to use   C. used   D. using")
    drafts = _read(doc, tmp_path)[0].drafts
    assert len(drafts) == 4
    for d in drafts[1:]:
        text = _text(d.blocks)
        assert "(3)______ less plastic" in text and "(4)______ again" in text
        assert text.endswith(f"Chỗ trống ({d.source_number})")
    assert not any("TEXT_LEFT_OUT" in d.warnings for d in drafts)


def test_a_shared_text_with_a_wrong_range_still_reaches_its_gaps(tmp_path: Path) -> None:
    """The author copied the instruction of another exam; the gaps in the text say whose text it is."""
    doc = Document()
    _line(doc, "Question 1. Pick a colour.")
    _line(doc, "A. red   B. blue   C. pink   D. grey")
    _line(doc, "Read the passage and mark the letter A, B, C or D to indicate the answers from 36 to 38.")
    _line(doc, "The river (2)_______ through the town. People (3)_______ along it every evening.")
    for n in range(2, 4):
        _line(doc, f"Question {n}. A. runs   B. walk   C. ran   D. walks")
    _line(doc, "Question 4. Pick a number.")
    _line(doc, "A. one   B. two   C. three   D. four")
    drafts = _read(doc, tmp_path)[0].drafts
    assert ["The river" in _text(d.blocks) for d in drafts] == [False, True, True, False]
