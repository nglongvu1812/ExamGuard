"""Losing the connection never locks a student out unless the teacher asked for that."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from app.db.models import Attempt, Exam, Incident
from app.services.monitoring_service import evaluate_room_presence
from sqlalchemy import select

from conftest import Room, StudentSession


def _silent_for(room: Room, seconds: int) -> None:
    with room.db() as db:
        evaluate_room_presence(
            db, exam_id=room.exam_id, now=datetime.now(UTC) + timedelta(seconds=seconds)
        )


def _attempt(room: Room, s: StudentSession) -> Attempt:
    with room.db() as db:
        attempt = db.get(Attempt, s.attempt_id)
        assert attempt is not None
        return attempt


def _summary(room: Room) -> dict[str, Any]:
    body: dict[str, Any] = room.teacher("GET", f"/monitoring/exams/{room.exam_id}").json()["summary"]
    return body


def test_default_never_locks(room: Room) -> None:
    s = room.students[0]
    _silent_for(room, 600)
    attempt = _attempt(room, s)
    assert (attempt.presence_state, attempt.state) == ("DISCONNECTED", "ACTIVE")
    with room.db() as db:
        assert db.execute(select(Incident)).scalars().all() == []
    assert room.save(s).json()["status"] == "saved"


def test_policy_request_without_lock_value_keeps_lock_off(room: Room) -> None:
    res = room.teacher("PATCH", f"/monitoring/exams/{room.exam_id}/policy", json={"heartbeat_s": 3})
    assert res.status_code == 200
    _silent_for(room, 600)
    assert _attempt(room, room.students[0]).state == "ACTIVE"


def test_auto_lock_still_works_when_enabled(room: Room) -> None:
    res = room.teacher("PATCH", f"/monitoring/exams/{room.exam_id}/policy", json={"lock_after_s": 60})
    assert res.status_code == 200
    _silent_for(room, 61)
    assert _attempt(room, room.students[0]).state == "LOCKED_PENDING_REVIEW"


def test_manual_lock_still_works(room: Room) -> None:
    s = room.students[0]
    res = room.teacher(
        "POST",
        f"/monitoring/exams/{room.exam_id}/attempts/{s.attempt_id}/lock",
        json={"reason": "kiểm tra thiết bị"},
    )
    assert res.status_code == 200
    assert room.save(s).headers["X-ExamGuard-Code"] == "ATTEMPT_LOCKED"


def test_time_up_counts(room: Room) -> None:
    s1 = room.students[0]
    assert _summary(room)["time_up_unsubmitted_count"] == 0
    with room.db() as db:
        db.get(Attempt, s1.attempt_id).extra_time_s = 300
        db.commit()
    room.set_deadline(-10)
    summary = _summary(room)
    assert (summary["time_up_unsubmitted_count"], summary["extra_time_running_count"]) == (1, 1)

    with room.db() as db:
        db.get(Exam, room.exam_id).paused_at = datetime.now(UTC)
        db.commit()
    summary = _summary(room)
    assert (summary["time_up_unsubmitted_count"], summary["extra_time_running_count"]) == (0, 0)
