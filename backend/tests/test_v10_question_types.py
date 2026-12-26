"""v1.0: true or false and short answers, from the imported file to the published result. Made-up exam."""

from __future__ import annotations

import io
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from app.core.config import Settings
from app.db.models import ExamQuestion
from app.main import create_app
from app.services.answer_format import answer_share, same_value
from docx import Document
from fastapi.testclient import TestClient
from sqlalchemy import select

from conftest import DOCX_MIME, join_by_name, roster_ids, teacher_headers
from test_v10_reading_exams import FRONT, _table

KEY = {"I": "BBD", "II": ["ĐSĐS", "SĐSĐ"], "III": ["35", "40", "0,75"]}


def exam_file(copies: int = 1) -> bytes:
    doc = Document()
    for n in range(1, copies + 1):
        if copies > 1:
            doc.add_paragraph(f"ĐỀ {n}")
        for line in FRONT:
            doc.add_paragraph(line)
        doc.add_paragraph("ĐÁP ÁN")
        doc.add_paragraph("PHẦN I")
        _table(doc, [["Câu", "1", "2", "3"], ["Đáp án", *KEY["I"]]])
        doc.add_paragraph("PHẦN II")
        _table(doc, [["Câu", "a", "b", "c", "d"], *([str(i), *row] for i, row in enumerate(KEY["II"], 1))])
        doc.add_paragraph("PHẦN III")
        _table(doc, [["Câu", "1", "2", "3"], ["Đáp án", *KEY["III"]]])
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


@pytest.fixture
def api(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(Settings(data_dir=tmp_path / "Data")), base_url="http://127.0.0.1") as client:
        client.headers.update(teacher_headers(client))
        yield client


def upload(api: Any, content: bytes) -> dict[str, Any]:
    files = {"file": ("de-gia.docx", content, DOCX_MIME)}
    answer = api.post("/api/v1/questions/import", files=files)
    assert answer.status_code == 201, answer.text
    return answer.json()


def approve_all(api: Any, job: dict[str, Any]) -> str:
    for draft in job["drafts"]:
        done = api.post(f"/api/v1/questions/drafts/{draft['id']}/approve")
        assert done.status_code == 200, done.text
    return job["question_set_id"]


@pytest.fixture
def paper(api: Any) -> dict[str, Any]:
    """A running exam of three parts with one student in it."""
    set_id = approve_all(api, upload(api, exam_file()))
    class_id = api.post("/api/v1/classes", json={"name": "12A1", "academic_year": "2026-2027"}).json()["id"]
    student = {"roster_code": "HS1", "full_name": "Thí sinh Một"}
    api.post(f"/api/v1/classes/{class_id}/students", json=student)
    made = api.post(
        "/api/v1/exams",
        json={
            "classroom_id": class_id,
            "title": "Thi thử",
            "duration_s": 900,
            "question_set_id": set_id,
            "open_waiting": True,
        },
    )
    assert made.status_code == 201, made.text
    exam = made.json()["exam"]
    student_id = roster_ids(api, dict(api.headers), class_id)["HS1"]
    joined = join_by_name(api, exam["room_code"], student_id, "browser-1").json()
    assert api.post(f"/api/v1/rooms/{exam['exam_id']}/approve-all").status_code == 200
    assert api.post(f"/api/v1/exams/{exam['exam_id']}/start").status_code == 200
    phone = {"Authorization": f"Bearer {joined['attempt_token']}"}
    seen = api.get("/api/v1/attempts/me/paper", headers=phone)
    return {
        "exam_id": exam["exam_id"],
        "attempt_id": joined["attempt"]["attempt_id"],
        "phone": phone,
        "student_id": student_id,
        "raw": seen.text,
        "questions": seen.json()["questions"],
    }


def send(api: Any, paper: dict[str, Any], question: dict[str, Any], ids: list[str]) -> Any:
    return api.post(
        f"/api/v1/attempts/{paper['attempt_id']}/answers",
        json={
            "question_version_id": question["question_version_id"],
            "selected_option_ids": ids,
            "idempotency_key": str(uuid.uuid4()),
        },
        headers=paper["phone"],
    )


def text(blocks: list[dict[str, Any]]) -> str:
    return "".join(b.get("text", "") for b in blocks)


def find(paper: dict[str, Any], words: str) -> dict[str, Any]:
    return next(q for q in paper["questions"] if words in text(q["blocks"]))


def test_share_of_the_points() -> None:
    four = [f"{s}:true" for s in "wxyz"]

    def right(n: int) -> list[str]:
        return four[:n] + [f"{s}:false" for s in "wxyz"[n:]]

    assert [answer_share("true_false", right(n), four) for n in range(5)] == [0, 0.1, 0.25, 0.5, 1]
    assert answer_share("true_false", four[:3], four) == 0.5  # one statement left open
    assert answer_share("true_false", [], four) == 0
    assert answer_share("short_answer", ["-1.50"], ["−1,5"]) == 1
    assert answer_share("short_answer", ["3/4"], ["0,75", "3/4"]) == 1
    assert answer_share("short_answer", [], ["0"]) == 0
    assert answer_share("short_answer", ["0"], []) == 0
    assert answer_share("single_choice", ["a"], ["a"]) == 1
    assert answer_share("single_choice", ["a", "b"], ["a"]) == 0


@pytest.mark.parametrize(
    ("given", "key", "same"),
    [
        ("1,5", "1.5", True),
        ("6500", "6.500", True),
        ("6.500", "6500", True),
        ("6,5", "6500", False),
        (" Hà  nội ", "Hà Nội", True),
        ("+2", "2", True),
        ("-0", "0", True),
        ("2", "3", False),
    ],
)
def test_two_ways_to_write_one_value(given: str, key: str, same: bool) -> None:
    assert same_value(given, key) is same


def test_import_keeps_the_kind_and_the_answers(api: Any) -> None:
    job = upload(api, exam_file())
    drafts = job["drafts"]
    assert [d["question_type"] for d in drafts] == (
        ["single_choice"] * 3 + ["true_false"] * 2 + ["short_answer"] * 3
    )
    assert job["summary"]["unknown_key_count"] == 0
    assert drafts[7]["answer"]["correct_option_ids"] == ["0,75"]


def test_a_draft_is_approved_only_with_a_whole_answer(api: Any) -> None:
    drafts = upload(api, exam_file())["drafts"]
    truth, short = drafts[3], drafts[5]
    url = "/api/v1/questions/drafts/"
    whole = truth["answer"]["correct_option_ids"]
    for bad in (whole[:3], [], [*whole[:3], "nobody:true"], [*whole, whole[0].replace("true", "false")]):
        assert api.patch(url + truth["id"], json={"correct_option_ids": bad}).status_code == 200
        assert api.post(f"{url}{truth['id']}/approve").status_code == 400
    for bad in ([], ["  "], ["x" * 60]):
        assert api.patch(url + short["id"], json={"correct_option_ids": bad}).status_code == 200
        assert api.post(f"{url}{short['id']}/approve").status_code == 400
    assert api.patch(url + short["id"], json={"correct_option_ids": ["35", "35,0"]}).status_code == 200
    assert api.post(f"{url}{short['id']}/approve").status_code == 200


def test_the_teacher_can_change_the_kind_of_a_draft(api: Any) -> None:
    draft = upload(api, exam_file())["drafts"][0]
    url = f"/api/v1/questions/drafts/{draft['id']}"
    changed = api.patch(url, json={"question_type": "short_answer"}).json()
    assert changed["question_type"] == "short_answer"
    assert changed["options"] == draft["options"]  # kept, so the change can be taken back
    assert changed["answer"]["correct_option_ids"] == [] and "ANSWER_NOT_FOUND" in changed["warnings"]
    assert "INSUFFICIENT_OPTIONS" not in changed["warnings"]
    assert api.patch(url, json={"question_type": "essay"}).status_code == 422
    api.patch(url, json={"correct_option_ids": ["Hà Nội"]})
    api.post(f"{url}/approve")
    assert api.get("/api/v1/questions/bank").json()[0]["options"] == []


def test_several_exams_in_a_file_become_several_sets(api: Any) -> None:
    job = upload(api, exam_file(copies=3))
    assert job["summary"]["exams_in_file"] == 3
    assert len(job["drafts"]) == 8
    sets = api.get("/api/v1/question-sets").json()
    assert sorted(s["title"] for s in sets) == ["de-gia – Đề 1", "de-gia – Đề 2", "de-gia – Đề 3"]
    assert [s["waiting_count"] for s in sets] == [8, 8, 8]


def test_the_paper_has_its_parts_in_order_and_no_answers(paper: dict[str, Any]) -> None:
    kinds = [q["question_type"] for q in paper["questions"]]
    assert kinds == ["single_choice"] * 3 + ["true_false"] * 2 + ["short_answer"] * 3
    for q in paper["questions"][3:5]:
        # Statements often build on each other, so they keep their order.
        assert [o["display_label"] for o in q["options"]] == ["a", "b", "c", "d"]
    boiling = find(paper, "đun một ấm nước")
    assert text(boiling["options"][0]["blocks"]) == "Nước nhận nhiệt từ bếp."
    assert all(q["options"] == [] for q in paper["questions"][5:])
    for secret in ("0,75", "correct", ':true"', ':false"', "answer_key"):
        assert secret not in paper["raw"]


def test_answers_that_do_not_fit_the_question_are_refused(api: Any, paper: dict[str, Any]) -> None:
    choice = paper["questions"][0]
    truth = find(paper, "đun một ấm nước")
    short = find(paper, "bao nhiêu bạn")
    first = truth["options"][0]["option_id"]
    for question, ids in (
        (truth, [first]),
        (truth, [f"{first}:maybe"]),
        (truth, [f"{first}:true", f"{first}:false"]),
        (truth, ["nobody:true"]),
        (short, ["1", "2"]),
        (short, ["9" * 41]),
        (choice, [choice["options"][0]["option_id"] + ":true"]),
    ):
        assert send(api, paper, question, ids).status_code == 400, ids
    assert send(api, paper, short, []).json()["selected_option_ids"] == []
    assert send(api, paper, short, [" 35 "]).json()["selected_option_ids"] == ["35"]


def test_grading_publishing_and_correcting_the_key(api: Any, paper: dict[str, Any]) -> None:
    def right_choice(words: str, option: str) -> None:
        q = find(paper, words)
        oid = next(o["option_id"] for o in q["options"] if text(o["blocks"]) == option)
        assert send(api, paper, q, [oid]).status_code == 200

    right_choice("Thủ đô", "Hà Nội.")
    right_choice("phát biểu sau", "2.")
    right_choice("nhẹ nhất", "Sắt.")  # wrong
    boiling, number = find(paper, "đun một ấm nước"), find(paper, "số tự nhiên 12")
    said = [f"{o['option_id']}:{v}" for o, v in zip(boiling["options"], ("true", "false", "true"), strict=False)]
    assert send(api, paper, boiling, said).status_code == 200  # three right, one left open
    truths = ("false", "true", "false", "true")
    said = [f"{o['option_id']}:{v}" for o, v in zip(number["options"], truths, strict=True)]
    assert send(api, paper, number, said).status_code == 200
    assert send(api, paper, find(paper, "bao nhiêu bạn"), ["35.0"]).status_code == 200
    assert send(api, paper, find(paper, "Tốc độ"), ["41"]).status_code == 200  # wrong
    submitted = api.post(f"/api/v1/attempts/{paper['attempt_id']}/submit", headers=paper["phone"])
    assert submitted.status_code == 200, submitted.text

    exam = f"/api/v1/results/exams/{paper['exam_id']}"
    assert api.post(f"/api/v1/exams/{paper['exam_id']}/close", json={"confirm": True}).status_code == 200
    graded = api.post(f"{exam}/grade", json={"reason": "Chấm lần đầu"})
    assert graded.status_code == 200, graded.text
    # Points of the three-part paper: 3 x 0.25 + 2 x 1 + 3 x 0.25 = 3.5. Got 0.5 + (0.5 + 1) + 0.25 = 2.25.
    over = api.get(exam).json()
    student = over["students"][0]
    assert (student["score_10"], student["raw_correct"]) == (round(2.25 / 3.5 * 10, 2), 4)
    assert [q["question_type"] for q in over["questions"]][3:6] == ["true_false"] * 2 + ["short_answer"]

    speed = next(q for q in over["questions"] if "Tốc độ" in text(q["blocks"]))
    fix = {"reason": "Đề in sai số liệu", "updated_keys": {speed["question_version_id"]: ["40", "41"]}}
    assert api.post(f"{exam}/grade", json=fix).status_code == 200
    bad = {"reason": "Sai", "updated_keys": {over["questions"][3]["question_version_id"]: ["a"]}}
    assert api.post(f"{exam}/grade", json=bad).status_code == 400

    assert api.post(f"{exam}/review", json={"reason": "Đã xem"}).status_code == 200
    assert api.post(f"{exam}/publish", json={"confirm": True}).status_code == 200
    result = api.get("/api/v1/attempts/me/result", headers=paper["phone"]).json()
    assert result["score_10"] == round(2.5 / 3.5 * 10, 2)
    shown = {text(q["blocks"])[:14]: q for q in result["questions"]}
    half = next(q for k, q in shown.items() if k.startswith("Bạn An"))
    assert (half["question_type"], half["is_correct"], half["earned_points"], half["weight"]) == (
        "true_false",
        False,
        0.5,
        1.0,
    )
    trace = api.get(f"{exam}/students/{paper['student_id']}/trace")
    assert trace.status_code == 200
    kinds = {q["question_type"] for q in trace.json()["questions"]}
    assert kinds == {"single_choice", "true_false", "short_answer"}


def test_points_follow_the_three_part_paper(api: Any, paper: dict[str, Any]) -> None:
    with api.app.state.session_factory() as db:
        rows = select(ExamQuestion).where(ExamQuestion.exam_id == paper["exam_id"])
        weights = [q.weight for q in db.scalars(rows.order_by(ExamQuestion.position))]
    assert weights == [0.25] * 3 + [1.0] * 2 + [0.25] * 3


def test_no_answer_sheet_for_kinds_it_cannot_hold(api: Any, paper: dict[str, Any]) -> None:
    made = api.post(f"/api/v1/paper/exams/{paper['exam_id']}/versions", json={"count": 2})
    assert made.status_code == 400
    assert "đúng/sai" in made.json()["detail"]


def test_schema_upgrade_keeps_old_questions(tmp_path: Path) -> None:
    import sqlite3

    from alembic import command
    from app.db.migrate import alembic_config

    settings = Settings(data_dir=tmp_path)
    path = settings.db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    config = alembic_config(settings)
    command.upgrade(config, "0011_question_sets")
    with sqlite3.connect(path) as raw:
        raw.execute("PRAGMA foreign_keys=OFF")
        raw.execute(
            "INSERT INTO question_versions (id, question_id, version_number, content_blocks_json, options_json,"
            " provenance_json, approved_by, approved_at) VALUES ('v', 'q', 1, '[]', '[]', '{}', 1, '2026-01-01')"
        )
    command.upgrade(config, "head")
    with sqlite3.connect(path) as raw:
        assert raw.execute("SELECT question_type FROM question_versions").fetchall() == [("single_choice",)]


def test_an_unwanted_draft_can_be_left_out_and_taken_back(api: Any) -> None:
    job = upload(api, exam_file())
    draft = job["drafts"][0]
    url = f"/api/v1/questions/drafts/{draft['id']}"
    assert api.post(f"{url}/discard").json()["status"] == "DISCARDED"
    assert api.get("/api/v1/question-sets").json()[0]["waiting_count"] == 7
    done = api.post(f"/api/v1/questions/import/{job['job_id']}/approve-ready").json()
    assert (done["approved_count"], done["skipped_count"]) == (6, 1)  # the reader was unsure about one
    bank = api.get("/api/v1/questions/bank").json()
    assert not any("Thủ đô" in text(q["blocks"]) for q in bank)
    assert api.post(f"{url}/approve").status_code == 200
    assert api.post(f"{url}/discard").status_code == 409  # an approved question is taken out of its set instead
