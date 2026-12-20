"""Answers arriving after time is up are kept apart and never scored on their own."""

from __future__ import annotations

from datetime import UTC, datetime

from app.db.models import AnswerRevision, Attempt, Exam, LateAnswer
from httpx import Response
from sqlalchemy import func, select

from conftest import Room, StudentSession

CODE = "X-ExamGuard-Code"


def _late(room: Room) -> list[LateAnswer]:
    with room.db() as db:
        return list(db.execute(select(LateAnswer).order_by(LateAnswer.received_at)).scalars().all())


def _revisions(room: Room) -> int:
    with room.db() as db:
        return int(db.execute(select(func.count()).select_from(AnswerRevision)).scalar_one())


def _submit(room: Room, s: StudentSession, trigger: str | None = None) -> Response:
    body = {"json": {"trigger": trigger}} if trigger else {}
    return room.client.post(f"/api/v1/attempts/{s.attempt_id}/submit", headers=s.headers, **body)


def _close(room: Room) -> None:
    res = room.teacher("POST", f"/exams/{room.exam_id}/close", json={"reason": "hết giờ"})
    assert res.status_code == 200


def test_after_deadline_is_stored_apart(room: Room) -> None:
    s = room.students[0]
    room.set_deadline(-60)

    res = room.save(s)

    assert res.status_code == 200
    assert res.json()["status"] == "late"
    assert res.json()["server_revision"] == 0
    assert _revisions(room) == 0
    (late,) = _late(room)
    assert (late.reason, late.decision, late.attempt_id) == ("AFTER_DEADLINE", "PENDING", s.attempt_id)


def test_after_close_is_stored_apart(room: Room) -> None:
    s = room.students[0]
    assert room.save(s, q=0, opt=0).json()["status"] == "saved"
    _close(room)
    before = room.submission(s)

    assert room.save(s, q=0, opt=1).json()["status"] == "late"

    after = room.submission(s)
    assert before is not None and after is not None
    assert after.answer_snapshot_json == before.answer_snapshot_json
    assert after.snapshot_hash == before.snapshot_hash
    assert [row.reason for row in _late(room)] == ["EXAM_CLOSED"]


def test_replay_of_acked_answer_after_close_is_saved(room: Room) -> None:
    s = room.students[0]
    assert room.save(s, key="once").json()["status"] == "saved"
    _close(room)

    replay = room.save(s, key="once").json()

    assert (replay["status"], replay["duplicate"]) == ("saved", True)
    assert _late(room) == []


def test_late_replay_is_idempotent(room: Room) -> None:
    room.set_deadline(-60)
    first = room.save(room.students[0], key="late-1").json()
    second = room.save(room.students[0], key="late-1").json()
    assert (first["duplicate"], second["duplicate"], second["status"]) == (False, True, "late")
    assert len(_late(room)) == 1


def test_extra_time_is_respected(room: Room) -> None:
    s1, s2 = room.students
    with room.db() as db:
        db.get(Attempt, s1.attempt_id).extra_time_s = 300
        db.commit()
    room.set_deadline(-60)
    assert room.save(s1).json()["status"] == "saved"
    assert room.save(s2).json()["status"] == "late"


def test_self_submitted_cannot_add_late(room: Room) -> None:
    s = room.students[0]
    assert _submit(room, s).status_code == 200
    while_running = room.save(s)
    _close(room)
    after_close = room.save(s)
    for res in (while_running, after_close):
        assert (res.status_code, res.headers[CODE]) == (409, "ATTEMPT_SUBMITTED")
    assert _late(room) == []


def test_reviewed_exam_refuses_late(room: Room) -> None:
    _close(room)
    room.teacher("POST", f"/results/exams/{room.exam_id}/review", json={})
    res = room.save(room.students[0])
    assert (res.status_code, res.headers[CODE]) == (409, "EXAM_REVIEWED")
    assert "báo giáo viên" in res.json()["detail"]
    assert _late(room) == []


def test_invalid_option_is_refused_even_when_late(room: Room) -> None:
    s = room.students[0]
    room.set_deadline(-60)
    res = room.client.post(
        f"/api/v1/attempts/{s.attempt_id}/answers",
        json={
            "question_version_id": s.questions[0]["question_version_id"],
            "selected_option_ids": ["khong-co"],
            "idempotency_key": "bad-1",
        },
        headers=s.headers,
    )
    assert res.status_code == 400
    assert _late(room) == []


def test_deadline_submit_refused_while_time_remains(room: Room) -> None:
    s = room.students[0]
    early = _submit(room, s, "deadline")
    assert (early.status_code, early.headers[CODE]) == (409, "TIME_REMAINING")
    assert room.submission(s) is None

    room.set_deadline(-1)
    with room.db() as db:
        db.get(Exam, room.exam_id).paused_at = datetime.now(UTC)
        db.commit()
    assert _submit(room, s, "deadline").headers[CODE] == "TIME_REMAINING"
    with room.db() as db:
        db.get(Exam, room.exam_id).paused_at = None
        db.commit()

    done = _submit(room, s, "deadline")
    assert (done.status_code, done.json()["submission_mode"]) == (200, "deadline_auto")


def test_late_allowed_after_deadline_auto_submit(room: Room) -> None:
    s = room.students[0]
    room.set_deadline(-60)
    assert _submit(room, s, "deadline").status_code == 200
    assert room.save(s).json()["status"] == "late"
