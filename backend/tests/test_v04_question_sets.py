"""Đề: ordered lists of approved questions, and moving the old question groups into them."""

from __future__ import annotations

import io
import sqlite3
import unicodedata
from pathlib import Path
from typing import Any

import httpx
from alembic import command
from app.core.config import Settings
from app.db.migrate import alembic_config, upgrade_to_head
from app.db.models import AuditEvent, Exam, ExamQuestion, QuestionDraft
from app.services.audit_service import verify_audit_chain
from docx import Document
from fastapi.testclient import TestClient
from sqlalchemy import select

from conftest import DOCX_MIME, Room
from test_v02_schema import _assert_evidence_intact, _v011_database

BEFORE = "0010_join_by_name"


def _settings(tmp_path: Path) -> Settings:
    s = Settings(data_dir=tmp_path / "Data")
    s.ensure_data_dirs()
    return s


def _old_database(s: Settings) -> None:
    """Two question groups as v0.2 stored them before Đề existed, plus one question never approved."""
    command.upgrade(alembic_config(s), BEFORE)
    conn = sqlite3.connect(s.db_path)
    conn.execute(
        "INSERT INTO teacher_profiles (id, display_name, settings_json, created_at)"
        " VALUES (1, 'GV', '{}', '2026-12-01 07:00:00')"
    )
    # Listed out of order on purpose: the set must follow the approval time, then the id.
    for qid, bank, minute in [
        ("m3", "Toán 12", 3),
        ("m1", "Toán 12", 1),
        ("l2", "Lý", 5),
        ("m2", "Toán 12", 2),
        ("l1", "Lý", 5),
    ]:
        stamp = f"2026-12-01 08:0{minute}:00"
        conn.execute(
            "INSERT INTO questions (id, bank_name, active_version_id, created_at) VALUES (?, ?, ?, ?)",
            (qid, bank, f"v-{qid}", stamp),
        )
        conn.execute(
            "INSERT INTO question_versions (id, question_id, version_number, content_blocks_json,"
            " options_json, provenance_json, approved_by, approved_at) VALUES (?, ?, 1, '[]', '[]', '{}', 1, ?)",
            (f"v-{qid}", qid, stamp),
        )
    conn.execute(
        "INSERT INTO questions (id, bank_name, active_version_id, created_at)"
        " VALUES ('orphan', 'Trống', NULL, '2026-12-01 09:00:00')"
    )
    conn.commit()
    conn.close()


def _sets(s: Settings) -> dict[str, list[tuple[int, str]]]:
    with sqlite3.connect(s.db_path) as conn:
        rows = conn.execute(
            "SELECT s.title, i.position, i.question_version_id FROM question_sets s"
            " JOIN question_set_items i ON i.question_set_id = s.id ORDER BY s.title, i.position"
        ).fetchall()
        titles = [r[0] for r in conn.execute("SELECT title FROM question_sets")]
    out: dict[str, list[tuple[int, str]]] = {t: [] for t in titles}
    for title, position, version_id in rows:
        out[title].append((position, version_id))
    return out


def test_old_groups_become_sets(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    _old_database(s)

    upgrade_to_head(s)

    assert _sets(s) == {
        "Toán 12": [(1, "v-m1"), (2, "v-m2"), (3, "v-m3")],
        "Lý": [(1, "v-l1"), (2, "v-l2")],
    }


def test_upgrade_cut_off_before_the_groups_moved(tmp_path: Path) -> None:
    """The tables can already exist, empty, with the old version recorded."""
    s = _settings(tmp_path)
    _old_database(s)
    upgrade_to_head(s)
    with sqlite3.connect(s.db_path) as conn:
        conn.execute("DELETE FROM question_set_items")
        conn.execute("DELETE FROM question_sets")
        conn.execute("UPDATE alembic_version SET version_num = ?", (BEFORE,))

    upgrade_to_head(s)

    assert {title: len(items) for title, items in _sets(s).items()} == {"Toán 12": 3, "Lý": 2}


def test_downgrade_keeps_questions(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    _old_database(s)

    def counts() -> list[int]:
        with sqlite3.connect(s.db_path) as conn:
            return [
                conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                for t in ("questions", "question_versions", "exams")
            ]

    before = counts()
    upgrade_to_head(s)
    command.downgrade(alembic_config(s), BEFORE)
    assert counts() == before == [6, 5, 0]
    upgrade_to_head(s)
    assert len(_sets(s)) == 2


def test_old_audit_chain_still_verifies(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    _v011_database(s)
    upgrade_to_head(s)
    with sqlite3.connect(s.db_path) as conn:
        assert conn.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0012_question_types"
    _assert_evidence_intact(s)


# --- API -------------------------------------------------------------------------------------


def _import(client: TestClient, headers: dict[str, str], *, n: int = 4, name: str = "Giữa kỳ 1.docx") -> str:
    doc = Document()
    for i in range(1, n + 1):
        doc.add_paragraph(f"Câu {i}: Số {i} + 1 bằng?")
        doc.add_paragraph(f"A. {i}   B. {i + 1}   C. {i + 2}   D. {i + 3}")
    doc.add_paragraph("ĐÁP ÁN: " + " ".join(f"{i}B" for i in range(1, n + 1)))
    buf = io.BytesIO()
    doc.save(buf)
    res = client.post(
        "/api/v1/questions/import", files={"file": (name, buf.getvalue(), DOCX_MIME)}, headers=headers
    )
    assert res.status_code == 201
    return str(res.json()["job_id"])


def _drafts(room: Room, job_id: str) -> list[dict[str, Any]]:
    drafts: list[dict[str, Any]] = room.teacher("GET", f"/questions/import/{job_id}").json()["drafts"]
    return drafts


def _set_named(room: Room, title: str) -> dict[str, Any]:
    found = [s for s in room.teacher("GET", "/question-sets").json() if s["title"] == title]
    assert len(found) == 1
    detail: dict[str, Any] = room.teacher("GET", f"/question-sets/{found[0]['id']}").json()
    return {**found[0], **detail}


def _texts(detail: dict[str, Any]) -> list[str]:
    return ["".join(b.get("text", "") for b in q["blocks"]) for q in detail["questions"]]


def _ready_set(room: Room, *, n: int = 4, name: str = "Giữa kỳ 1.docx") -> dict[str, Any]:
    job = _import(room.client, room.headers, n=n, name=name)
    assert room.teacher("POST", f"/questions/import/{job}/approve-ready").status_code == 200
    return _set_named(room, name.rsplit(".", 1)[0])


def _create(room: Room, **extra: Any) -> httpx.Response:
    body = {"classroom_id": room.class_id, "title": "Bài mới", "duration_s": 900, "open_waiting": False}
    return room.teacher("POST", "/exams", json={**body, **extra})


def test_approving_an_import_builds_one_set(room: Room) -> None:
    job = _import(room.client, room.headers)
    waiting = _set_named(room, "Giữa kỳ 1")
    assert (waiting["question_count"], waiting["waiting_count"]) == (0, 4)
    assert waiting["import_job_id"] == job

    third = _drafts(room, job)[2]["id"]
    assert room.teacher("POST", f"/questions/drafts/{third}/approve").status_code == 200
    partly = _set_named(room, "Giữa kỳ 1")
    assert (partly["question_count"], partly["waiting_count"]) == (1, 3)

    room.teacher("POST", f"/questions/import/{job}/approve-ready", json={"set_title": "Giữa kỳ I"})
    done = _set_named(room, "Giữa kỳ I")
    assert (done["question_count"], done["waiting_count"]) == (4, 0)
    assert [q["position"] for q in done["questions"]] == [1, 2, 3, 4]
    assert [t.split()[1] for t in _texts(done)] == ["1", "2", "3", "4"]


def test_import_says_which_set_it_made(room: Room) -> None:
    job = _import(room.client, room.headers)
    body = room.teacher("GET", f"/questions/import/{job}").json()
    assert body["question_set_id"] == _set_named(room, "Giữa kỳ 1")["id"]


def test_doubtful_questions_wait_for_the_teacher(room: Room) -> None:
    """Approving everything that is ready leaves out what the converter was unsure of."""
    job = _import(room.client, room.headers)
    second = _drafts(room, job)[1]["id"]
    with room.client.app.state.session_factory() as db:  # type: ignore[attr-defined]
        draft = db.get(QuestionDraft, second)
        draft.warnings_json = '["MATH_PARSE_WARNING"]'
        db.commit()

    res = room.teacher("POST", f"/questions/import/{job}/approve-ready").json()
    assert res == {"approved_count": 3, "skipped_count": 1}
    assert room.teacher("POST", f"/questions/drafts/{second}/approve").status_code == 200
    assert _set_named(room, "Giữa kỳ 1")["question_count"] == 4


def test_late_approval_keeps_the_teachers_order(room: Room) -> None:
    job = _import(room.client, room.headers)
    drafts = _drafts(room, job)
    for i in (0, 1, 3):
        room.teacher("POST", f"/questions/drafts/{drafts[i]['id']}/approve")
    s = _set_named(room, "Giữa kỳ 1")
    ids = [q["version_id"] for q in s["questions"]]
    room.teacher("PATCH", f"/question-sets/{s['id']}", json={"version_ids": [ids[1], ids[0], ids[2]]})

    room.teacher("POST", f"/questions/drafts/{drafts[2]['id']}/approve")

    assert [t.split()[1] for t in _texts(_set_named(room, "Giữa kỳ 1"))] == ["2", "1", "3", "4"]


def test_reorder_and_remove(room: Room) -> None:
    s = _ready_set(room)
    ids = [q["version_id"] for q in s["questions"]]
    changed = room.teacher(
        "PATCH", f"/question-sets/{s['id']}", json={"title": " Đề lẻ ", "version_ids": [ids[3], ids[0]]}
    )
    assert changed.status_code == 200
    detail = _set_named(room, "Đề lẻ")
    assert [q["version_id"] for q in detail["questions"]] == [ids[3], ids[0]]
    assert [q["position"] for q in detail["questions"]] == [1, 2]
    # Removed from the set, not from the database.
    assert ids[1] in {q["version_id"] for q in room.teacher("GET", "/questions/bank").json()}


def test_duplicate_or_unknown_question_refused(room: Room) -> None:
    s = _ready_set(room)
    ids = [q["version_id"] for q in s["questions"]]
    for bad in ([ids[0], ids[0]], [ids[0], "khong-co"]):
        assert room.teacher("PATCH", f"/question-sets/{s['id']}", json={"version_ids": bad}).status_code == 400
    assert room.teacher("PATCH", f"/question-sets/{s['id']}", json={"title": "   "}).status_code == 400
    assert [q["version_id"] for q in _set_named(room, "Giữa kỳ 1")["questions"]] == ids
    assert room.teacher("GET", "/question-sets/khong-co").status_code == 404


def test_exam_follows_the_set_order(room: Room) -> None:
    s = _ready_set(room)
    ids = [q["version_id"] for q in s["questions"]]
    whole = _create(room, question_set_id=s["id"]).json()["exam"]["exam_id"]
    part = _create(room, question_set_id=s["id"], question_version_ids=[ids[3], ids[1]]).json()
    assert _exam_questions(room, whole) == ids
    assert _exam_questions(room, part["exam"]["exam_id"]) == [ids[1], ids[3]]
    with room.db() as db:
        assert db.get(Exam, whole).question_set_id == s["id"]


def _exam_questions(room: Room, exam_id: str) -> list[str]:
    with room.db() as db:
        return list(
            db.execute(
                select(ExamQuestion.question_version_id)
                .where(ExamQuestion.exam_id == exam_id)
                .order_by(ExamQuestion.position)
            ).scalars()
        )


def test_empty_set_cannot_open_room(room: Room) -> None:
    s = _ready_set(room)
    assert _create(room, question_set_id=s["id"], question_version_ids=[]).status_code == 400
    room.teacher("PATCH", f"/question-sets/{s['id']}", json={"version_ids": []})
    res = _create(room, question_set_id=s["id"])
    assert (res.status_code, res.json()["detail"]) == (400, "Đề chưa có câu nào đã duyệt.")


def test_archived_set_cannot_open_room(room: Room) -> None:
    s = _ready_set(room)
    room.teacher("PATCH", f"/question-sets/{s['id']}", json={"archived": True})
    assert s["id"] not in {x["id"] for x in room.teacher("GET", "/question-sets").json()}
    assert s["id"] in {x["id"] for x in room.teacher("GET", "/question-sets?archived=true").json()}
    assert _create(room, question_set_id=s["id"]).status_code == 409
    room.teacher("PATCH", f"/question-sets/{s['id']}", json={"archived": False})
    assert _create(room, question_set_id=s["id"]).status_code == 201


def test_exam_question_outside_the_set_refused(room: Room) -> None:
    s = _ready_set(room)
    other = _ready_set(room, n=1, name="Đề khác.docx")
    outside = other["questions"][0]["version_id"]
    res = _create(room, question_set_id=s["id"], question_version_ids=[outside])
    assert res.status_code == 400
    assert _create(room, question_set_id="khong-co").status_code == 404


def test_editing_a_set_does_not_change_an_old_exam(room: Room) -> None:
    s = _ready_set(room)
    ids = [q["version_id"] for q in s["questions"]]
    exam_id = _create(room, question_set_id=s["id"]).json()["exam"]["exam_id"]
    room.teacher("PATCH", f"/question-sets/{s['id']}", json={"version_ids": ids[:1]})
    assert _exam_questions(room, exam_id) == ids


def test_set_changes_are_in_the_audit_log(room: Room) -> None:
    s = _ready_set(room)
    room.teacher("PATCH", f"/question-sets/{s['id']}", json={"title": "Tên mới"})
    room.teacher("PATCH", f"/question-sets/{s['id']}", json={"archived": True})
    with room.db() as db:
        actions = list(
            db.execute(select(AuditEvent.action).where(AuditEvent.target_id == s["id"])).scalars()
        )
        assert verify_audit_chain(db)[0] is True
    assert actions == ["UPDATE_QUESTION_SET", "ARCHIVE_QUESTION_SET"]


def test_mac_file_name_keeps_its_accents(room: Room) -> None:
    """macOS can hand over names with the accents split off from the letters."""
    _import(room.client, room.headers, name=unicodedata.normalize("NFD", "Đề Toán.docx"))
    assert _set_named(room, "Đề Toán")["waiting_count"] == 4


def test_a_key_changed_in_another_exam_leaves_this_one_alone(room: Room) -> None:
    """Two exams share the same questions: correcting a key in the second must not move marks in the first."""
    student = room.students[0]
    first = f"/results/exams/{room.exam_id}"
    keys = room.teacher("GET", first).json()["questions"]
    right = {q["question_version_id"]: q["correct_option_ids"][0] for q in keys}
    for i, q in enumerate(student.questions):
        options = [o["option_id"] for o in q["options"]]
        assert room.save(student, i, options.index(right[q["question_version_id"]])).status_code == 200
    assert room.teacher("POST", f"/exams/{room.exam_id}/close", json={"reason": "Hết giờ"}).status_code == 200
    room.teacher("POST", f"{first}/grade", json={"reason": "Chấm lần đầu"})

    def seen() -> tuple[float, list[bool], list[list[str]], list[list[str]]]:
        overview = room.teacher("GET", first).json()
        row = next(s for s in overview["students"] if s["attempt_id"] == student.attempt_id)
        trace = room.teacher("GET", f"{first}/students/{row['student_id']}/trace").json()["questions"]
        keys = [q["correct_option_ids"] for q in overview["questions"]]
        return row["score_10"], [q["is_correct"] for q in trace], [q["correct_option_ids"] for q in trace], keys

    before = seen()
    assert before[0] == 10.0
    questions = room.teacher("GET", first).json()["questions"]
    ids = [q["question_version_id"] for q in questions]
    wrong = next(o["option_id"] for o in questions[0]["options"] if o["option_id"] != right[ids[0]])
    created = room.teacher(
        "POST",
        "/exams",
        json={
            "classroom_id": room.class_id,
            "title": "Buổi thứ hai",
            "duration_s": 900,
            "question_version_ids": ids,
            "open_waiting": True,
        },
    ).json()
    second_id = created["exam"]["exam_id"]
    assert room.teacher("POST", f"/exams/{second_id}/start").status_code == 200
    assert room.teacher("POST", f"/exams/{second_id}/close", json={"reason": "Hết giờ"}).status_code == 200
    change = {"reason": "Đáp án in sai", "updated_keys": {ids[0]: [wrong]}}
    assert room.teacher("POST", f"/results/exams/{second_id}/grade", json=change).status_code == 200

    assert seen() == before
    again = room.teacher("POST", f"{first}/grade", json={"reason": "Chấm lại cho chắc"})
    assert again.status_code == 200
    assert seen() == before

    # Choosing the other key here on purpose works, and says so in the marks.
    assert room.teacher("POST", f"{first}/grade", json=change).status_code == 200
    after = seen()
    assert after[0] == 6.67
    assert after[3][0] == [wrong]
