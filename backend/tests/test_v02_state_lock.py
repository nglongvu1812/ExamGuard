"""Closing, pausing and saving never overlap: an acknowledged answer is always in the submission."""

from __future__ import annotations

import threading
import time
from datetime import UTC, datetime

import pytest
from app.db.locks import EXAM_WRITE_LOCK
from app.db.models import AnswerRevision, Exam, Submission
from app.services import exam_service
from sqlalchemy import func, select

from conftest import Room

CODE = "X-ExamGuard-Code"


def _revision_count(room: Room) -> int:
    with room.db() as db:
        return int(db.execute(select(func.count()).select_from(AnswerRevision)).scalar_one())


def test_ack_during_close_is_never_lost(room: Room, monkeypatch: pytest.MonkeyPatch) -> None:
    s = room.students[0]
    qv = s.questions[0]["question_version_id"]
    original = exam_service._build_canonical_answers_for_attempt
    responses = []
    saver = threading.Thread(target=lambda: responses.append(room.save(s)))

    def save_in_the_gap(db: object, attempt_id: str) -> dict[str, list[str]]:
        answers = original(db, attempt_id)  # type: ignore[arg-type]
        if attempt_id == s.attempt_id:
            saver.start()
            saver.join(timeout=1.0)
        return answers

    monkeypatch.setattr(exam_service, "_build_canonical_answers_for_attempt", save_in_the_gap)
    with room.db() as db:
        exam_service.close_exam_session(db, exam_id=room.exam_id, reason="hết giờ", teacher_id=1)
    saver.join(timeout=10)

    assert len(responses) == 1
    assert responses[0].json().get("status") != "saved" or qv in room.snapshot(s)


def test_double_close_gives_one_submission_each(room: Room) -> None:
    codes: list[int] = []
    barrier = threading.Barrier(2)

    def close() -> None:
        with room.db() as db:
            barrier.wait()
            try:
                exam_service.close_exam_session(db, exam_id=room.exam_id, reason="đóng", teacher_id=1)
                codes.append(200)
            except exam_service.HTTPException as exc:
                codes.append(exc.status_code)

    threads = [threading.Thread(target=close) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)

    assert sorted(codes) == [200, 409]
    with room.db() as db:
        assert len(db.execute(select(Submission)).scalars().all()) == 2


def test_pause_between_check_and_write(room: Room) -> None:
    before = _revision_count(room)
    responses = []
    saver = threading.Thread(target=lambda: responses.append(room.save(room.students[0])))
    with EXAM_WRITE_LOCK:
        saver.start()
        time.sleep(0.3)  # the save is now waiting for the lock we hold
        with room.db() as db:
            db.get(Exam, room.exam_id).paused_at = datetime.now(UTC)
            db.commit()
    saver.join(timeout=10)

    assert responses[0].status_code == 409
    assert responses[0].headers[CODE] == "EXAM_PAUSED"
    assert _revision_count(room) == before


def test_error_codes(room: Room) -> None:
    s1, s2 = room.students
    room.teacher("POST", f"/exams/{room.exam_id}/pause", json={"reason": "thử tạm dừng"})
    paused = room.save(s1)
    assert (paused.status_code, paused.headers[CODE]) == (409, "EXAM_PAUSED")
    room.teacher("POST", f"/exams/{room.exam_id}/resume")

    room.teacher(
        "POST",
        f"/monitoring/exams/{room.exam_id}/attempts/{s1.attempt_id}/lock",
        json={"reason": "kiểm tra thiết bị"},
    )
    locked = room.save(s1)
    assert (locked.status_code, locked.headers[CODE]) == (403, "ATTEMPT_LOCKED")

    assert room.client.post(f"/api/v1/attempts/{s2.attempt_id}/submit", headers=s2.headers).status_code == 200
    submitted = room.save(s2)
    assert (submitted.status_code, submitted.headers[CODE]) == (409, "ATTEMPT_SUBMITTED")

    room.teacher(
        "POST",
        f"/monitoring/exams/{room.exam_id}/attempts/{s1.attempt_id}/resolve",
        json={"action": "terminate", "reason": "kết thúc bài"},
    )
    ended = room.save(s1)
    assert (ended.status_code, ended.headers[CODE]) == (403, "ATTEMPT_ENDED")


def test_cancelled_exam_code(room: Room) -> None:
    assert room.teacher("POST", f"/exams/{room.exam_id}/cancel", json={"reason": "hủy"}).status_code == 200
    res = room.save(room.students[0])
    assert (res.status_code, res.headers[CODE]) == (409, "EXAM_NOT_RUNNING")
