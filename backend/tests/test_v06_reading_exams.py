"""V6: reading exams in many layouts (Word's own numbering, the layout model, answer tables)."""

from __future__ import annotations

import io
import time
from pathlib import Path
from typing import Any

import pytest
from app.converters import layout_reader
from app.converters.answer_key import read_answer_key
from app.converters.docx_adapter import extract_docx_elements
from app.converters.layout_model import model_path
from app.converters.layout_reader import read_exam
from app.converters.pdf_adapter import extract_pdf_elements
from app.services.export_service import ensure_pdf_fonts
from docx import Document
from docx.document import Document as DocxDocument
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from reportlab.pdfgen import canvas


def word_list(doc: DocxDocument, list_id: int, *levels: tuple[str, str], same_as: int | None = None) -> None:
    root = doc.part.numbering_part.element
    if same_as is None:
        lvls = "".join(
            f'<w:lvl w:ilvl="{i}"><w:start w:val="1"/><w:numFmt w:val="{fmt}"/><w:lvlText w:val="{text}"/></w:lvl>'
            for i, (fmt, text) in enumerate(levels)
        )
        xml = f'<w:abstractNum {nsdecls("w")} w:abstractNumId="{list_id}">{lvls}</w:abstractNum>'
        root.insert(0, parse_xml(xml))
    restart = "" if same_as is None else '<w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride>'
    base = list_id if same_as is None else same_as
    root.append(
        parse_xml(
            f'<w:num {nsdecls("w")} w:numId="{list_id}"><w:abstractNumId w:val="{base}"/>{restart}</w:num>'
        )
    )


def listed(doc: DocxDocument, text: str, list_id: int, level: int = 0) -> None:
    props = doc.add_paragraph(text)._p.get_or_add_pPr()
    props.append(
        parse_xml(
            f'<w:numPr {nsdecls("w")}><w:ilvl w:val="{level}"/><w:numId w:val="{list_id}"/></w:numPr>'
        )
    )


def elements_of(doc: DocxDocument) -> list[Any]:
    buf = io.BytesIO()
    doc.save(buf)
    # No pictures in these files, so nothing reaches the database.
    return extract_docx_elements(buf.getvalue(), db=None, assets_dir=Path("/nonexistent"))  # type: ignore[arg-type]


def test_numbers_written_by_word_itself_are_read() -> None:
    doc = Document()
    word_list(doc, 90, ("decimal", "Câu %1."), ("upperLetter", "%2)"), ("lowerRoman", "%1.%3"))
    word_list(doc, 91, same_as=90)
    listed(doc, "Hỏi một", 90)
    listed(doc, "đúng", 90, 1)
    listed(doc, "sai", 90, 1)
    listed(doc, "Hỏi hai", 90)
    listed(doc, "đúng", 90, 1)
    listed(doc, "nhỏ", 90, 2)
    listed(doc, "Hỏi lại từ đầu", 91)
    doc.add_paragraph("Đoạn thường")
    assert [e.paragraph.plain_text for e in elements_of(doc)] == [
        "Câu 1. Hỏi một", "A) đúng", "B) sai", "Câu 2. Hỏi hai", "A) đúng", "2.i nhỏ", "Câu 1. Hỏi lại từ đầu",
        "Đoạn thường",
    ]  # fmt: skip


@pytest.mark.parametrize("list_id", ["0", "777", "x"])
def test_a_list_that_is_switched_off_or_missing_adds_nothing(list_id: str) -> None:
    doc = Document()
    listed(doc, "Chữ", list_id)  # type: ignore[arg-type]
    assert [e.paragraph.plain_text for e in elements_of(doc)] == ["Chữ"]


def read(*lines: str | tuple[str, ...]) -> list[Any]:
    """Drafts of an exam typed as paragraphs; a tuple is one row of a table."""
    doc = Document()
    for line in lines:
        if isinstance(line, str):
            doc.add_paragraph(line)
        else:
            table = doc.add_table(rows=1, cols=len(line))
            for cell, text in zip(table.rows[0].cells, line, strict=True):
                cell.text = text
    return read_exam(elements_of(doc))


def text_of(blocks: list[dict[str, Any]]) -> str:
    return "".join(b.get("text", "") for b in blocks)


def answers(drafts: list[Any]) -> list[str | None]:
    return [next((o.label for o in d.options if o.option_id in d.correct_option_ids), None) for d in drafts]


def four(*texts: str) -> tuple[str, ...]:
    return tuple(f"{label}. {text}" for label, text in zip("ABCD", texts, strict=False))


ASK = "Phát biểu nào sau đây đúng?"


def test_header_footer_and_solutions_stay_out_of_the_questions() -> None:
    drafts = read(
        "SỞ GIÁO DỤC VÀ ĐÀO TẠO", "Môn: VẬT LÍ 12", "Thời gian làm bài: 45 phút", "Mã đề thi 132",
        "Họ và tên: ................ Lớp: ........",
        f"Câu 1: {ASK}", *four("Vật nặng tăng dần", "Con lắc chậm lại", "Dòng điện không đổi", "Sóng cơ ổn định"),
        "Lời giải:", "Ta có con lắc dao động chậm dần nên chọn phương án thứ hai.", "Chọn B",
        "Trang 1/4 - Mã đề 132",
        f"Câu 2: {ASK}", *four("Một", "Hai", "Ba", "Bốn"),
        "Lời giải:", "Đếm từ trái sang phải.", "Chọn D",
        "--- HẾT ---",
    )  # fmt: skip
    assert [text_of(d.blocks) for d in drafts] == [ASK, ASK]
    assert [text_of(o.blocks) for o in drafts[1].options] == ["Một", "Hai", "Ba", "Bốn"]
    assert answers(drafts) == ["B", "D"]
    # Nothing is thrown away unseen: the teacher finds it next to the question.
    assert "Đếm từ trái sang phải." in drafts[1].raw_preview


def test_question_and_options_on_one_line() -> None:
    drafts = read(
        "Câu 1. Giá trị của biểu thức bằng A. 12   B. 15   C. 18   D. 20",
        "Câu 2. Từ điểm A. kẻ đường thẳng vuông góc, độ dài bằng A. 2 cm   B. 3 cm   C. 4 cm   D. 5 cm",
        "Câu 3. Nghiệm của phương trình là A. 1   B. 2   C. 3   D. 4",
    )
    assert [len(d.options) for d in drafts] == [4, 4, 4]
    assert text_of(drafts[0].blocks) == "Giá trị của biểu thức bằng"
    assert text_of(drafts[1].blocks).startswith("Từ điểm A. kẻ đường thẳng")


KEY_TABLES = [
    ([("Câu", "1", "2", "3"), ("Đáp án", "C", "A", "D")], None, {1: "C", 2: "A", 3: "D"}),
    ([["Câu", "Đáp án"], ["1", "C"], ["2", "A"]], None, {1: "C", 2: "A"}),
    ([["1.C", "2.A"], ["3.D", ""]], None, {1: "C", 2: "A", 3: "D"}),
    ([["ĐÁP ÁN: 1C 2-A; 3. D"]], None, {1: "C", 2: "A", 3: "D"}),
    ([["Câu/ĐA", "1: C", "2: A"]], None, {1: "C", 2: "A"}),
    ([["Câu", "101", "102"], ["1", "A", "C"], ["2", "B", "D"]], "102", {1: "C", 2: "D"}),
    ([["Câu", "101", "102"], ["1", "A", "C"], ["2", "B", "D"]], None, {}),
    ([["Mã đề", "1", "2"], ["101", "A", "B"], ["102", "C", "D"]], "102", {1: "C", 2: "D"}),
    ([["Mã đề", "1", "2"], ["101", "A", "B"], ["102", "C", "D"]], None, {}),
    ([["Câu", "1", "2", "3"], ["Đáp án", "C", "A"]], None, {}),  # a letter is missing: whose is whose?
    ([["1.A", "1.B", "2.C"]], None, {2: "C"}),
]


@pytest.mark.parametrize(("rows", "code", "expected"), KEY_TABLES)
def test_answer_tables(rows: list[list[str]], code: str | None, expected: dict[int, str]) -> None:
    key = read_answer_key([list(row) for row in rows], code)
    assert key.letters == expected
    assert key.unknown_code == (not expected and len(rows) == 3)


def test_a_first_letter_close_to_its_heading_keeps_its_column() -> None:
    assert read_answer_key([["Câu", "1", "2", "3"], ["Đáp án C", "A", "B"]]).letters == {1: "C", 2: "A", 3: "B"}
    # One letter short: nobody can tell which one is missing.
    assert read_answer_key([["Câu", "1", "2", "3"], ["Đáp án C", "A"]]).letters == {}


def exam_of(count: int, start: int = 1) -> list[str]:
    lines = []
    for n in range(start, start + count):
        lines += [f"Câu {n}: Số {n} cộng {n} bằng bao nhiêu?", *four(f"{n}1", f"{n}2", f"{n}3", f"{n}4")]
    return lines


def test_a_table_of_answers_under_its_own_heading() -> None:
    drafts = read(*exam_of(3), "BẢNG ĐÁP ÁN THAM CHIẾU", ("Câu", "1", "2", "3"), ("Đáp án", "C", "A", "D"))
    assert answers(drafts) == ["C", "A", "D"]
    assert [d.warnings for d in drafts] == [[], [], []]


def test_answers_that_disagree_are_left_to_the_teacher() -> None:
    lines = exam_of(3)
    lines.insert(5, "Đáp án: A")
    drafts = read(*lines, "BẢNG ĐÁP ÁN", ("Câu", "1", "2", "3"), ("Đáp án", "C", "A", "D"))
    assert answers(drafts) == [None, "A", "D"]
    assert "ANSWERS_CLASH" in drafts[0].warnings


def test_numbers_that_start_again_do_not_borrow_answers() -> None:
    drafts = read(*exam_of(3), "PHẦN II. TRẮC NGHIỆM", *exam_of(2), "BẢNG ĐÁP ÁN", "1.A  2.B  3.C")
    assert answers(drafts) == [None, None, "C", None, None]
    assert "QUESTION_NUMBER_REPEATED" in drafts[3].warnings


def test_true_false_parts_are_statements() -> None:
    drafts = read(
        *exam_of(4),
        "PHẦN II. Câu trắc nghiệm đúng sai. Trong mỗi ý a), b), c), d) ở mỗi câu, thí sinh chọn đúng hoặc sai.",
        "Câu 1: Cho con lắc đơn chậm lại. Mỗi phát biểu sau đúng hay sai?",
        "a) Con lắc quyết định vật nặng.", "b) Sóng cơ phụ thuộc vào ánh sáng.", "c) Dòng điện hạn chế từ trường.",
        "d) Vật nặng phản ánh nguyên tử.",
    )  # fmt: skip
    assert [d.kind for d in drafts] == ["single_choice"] * 4 + ["true_false"]
    assert text_of(drafts[-1].blocks) == "Cho con lắc đơn chậm lại. Mỗi phát biểu sau đúng hay sai?"
    assert text_of(drafts[-1].options[3].blocks) == "Vật nặng phản ánh nguyên tử."
    assert drafts[-1].correct_option_ids == [] and "ANSWER_NOT_FOUND" in drafts[-1].warnings


def test_a_text_for_several_questions_goes_with_each_of_them() -> None:
    lines = exam_of(4)
    shared = ["Đọc đoạn tư liệu sau và trả lời các câu hỏi từ 2 đến 3:", "Năm 1954, hiệp định được ký ở hội nghị."]
    drafts = read(*lines[:5], *shared, *lines[5:])
    assert ["hiệp định được ký" in text_of(d.blocks) for d in drafts] == [False, True, True, False]
    assert text_of(drafts[1].blocks).endswith("Số 2 cộng 2 bằng bao nhiêu?")


def test_a_missing_question_is_pointed_out() -> None:
    drafts = read(*exam_of(2), *exam_of(2, start=4))
    assert "QUESTION_NUMBER_GAP" in drafts[2].warnings


def test_without_the_model_the_old_rules_still_read_the_exam(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_: object) -> None:
        raise FileNotFoundError("layout.npz")

    monkeypatch.setattr(layout_reader, "label_pieces", broken)
    assert [len(d.options) for d in read(*exam_of(2))] == [4, 4]


def test_empty_and_odd_files_do_not_stop_the_reader() -> None:
    assert read() == []
    assert read("Chỉ có một dòng chữ.") == []
    read("Câu 999: " + "A. " * 400, ("", ""), "\u0301\u0301", "Câu")


def pdf_lines(*sheets: list[tuple[float, float, str]]) -> list[str]:
    buf = io.BytesIO()
    sheet = canvas.Canvas(buf, pagesize=(595, 842))
    font = ensure_pdf_fonts()[0]
    for lines in sheets:
        sheet.setFont(font, 10)
        for x, y, text in lines:
            sheet.drawString(x, y, text)
        sheet.showPage()
    sheet.save()
    elements, _ = extract_pdf_elements(buf.getvalue(), db=None, assets_dir=Path("/nonexistent"))  # type: ignore[arg-type]
    return [e.paragraph.plain_text for e in elements]


def test_pdf_options_side_by_side_keep_their_wrapped_lines() -> None:
    assert pdf_lines([
        (50, 780, "Câu 1: Phát biểu nào sau đây đúng khi nói về con lắc đơn dao động điều hòa ở Hà Nội?"),
        (50, 760, "A. Con lắc dao động chậm lại khi đưa"), (300, 760, "B. Con lắc dao động nhanh lên khi đưa"),
        (50, 746, "lên cao."), (300, 746, "xuống thấp."),
        (50, 730, "C. Chu kì không đổi."), (300, 730, "D. Tần số không đổi."),
    ])[1:] == [
        "A. Con lắc dao động chậm lại khi đưa lên cao.   B. Con lắc dao động nhanh lên khi đưa xuống thấp.",
        "C. Chu kì không đổi.   D. Tần số không đổi.",
    ]  # fmt: skip


def test_pdf_page_numbers_are_not_part_of_the_exam() -> None:
    def page(n: int) -> list[tuple[float, float, str]]:
        lines = [(50, 780 - 20 * i, line) for i, line in enumerate(exam_of(3, start=n))]
        return [*lines, (280, 20, f"Trang {n}/9")]

    assert not [line for line in pdf_lines(page(1), page(4)) if "Trang" in line]
    # The last options of two pages look alike too, and must stay.
    short = [[(50, 780 - 20 * i, t) for i, t in enumerate(["Câu 1: Hỏi", *four("1", "2", "3", "4")])]] * 2
    assert pdf_lines(*short).count("D. 4") == 2


def test_the_model_is_small_and_quick() -> None:
    assert model_path().stat().st_size < 1_000_000
    elements = [e for _ in range(10) for e in elements_of(_typed(exam_of(5)))]
    start = time.perf_counter()
    read_exam(elements)
    assert time.perf_counter() - start < 3


def _typed(lines: list[str]) -> DocxDocument:
    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    return doc
