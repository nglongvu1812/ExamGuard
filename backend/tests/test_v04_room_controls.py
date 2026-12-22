"""Time for the whole class, and the teacher's own default thresholds."""

from __future__ import annotations

import json
import threading
from datetime import datetime
from typing import Any

import httpx
from app.db.models import Attempt, AuditEvent, Exam
from app.services.audit_service import verify_audit_chain
from sqlalchemy import select

from conftest import Room, join_by_name, roster_ids

LONGER = {"suspected_s": 20, "disconnect_s": 60}


def _extend(room: Room, minutes: int = 5, request_id: str = "bam-lan-1", **extra: Any) -> httpx.Response:
    body = {"minutes": minutes, "reason": "Mất điện", "request_id": request_id, **extra}
    return room.teacher("POST", f"/exams/{room.exam_id}/extend", json=body)


def _deadline(room: Room) -> datetime:
    with room.db() as db:
        deadline = db.get(Exam, room.exam_id).deadline_at
    assert deadline is not None
    return deadline  # type: ignore[no-any-return]


def _remaining(room: Room, i: int) -> int:
    s = room.students[i]
    return int(room.phone.get("/api/v1/attempts/me/paper", headers=s.headers).json()["remaining_s"])


def test_extend_adds_time_to_running_attempts_only(room: Room) -> None:
    done, working = room.students
    assert room.client.post(f"/api/v1/attempts/{done.attempt_id}/submit", headers=done.headers).status_code == 200
    before = room.submission(done)
    assert before is not None

    res = _extend(room, 5)

    assert (res.status_code, res.json()) == (200, {"extended_count": 1})
    assert 1190 <= _remaining(room, 1) <= 1200
    after = room.submission(done)
    assert after is not None
    assert (after.snapshot_hash, after.submitted_at) == (before.snapshot_hash, before.submitted_at)
    with room.db() as db:
        assert db.get(Attempt, done.attempt_id).state == "SUBMITTED"
    assert room.save(working).status_code == 200


def test_a_student_who_comes_in_later_gets_the_time_too(room: Room) -> None:
    room.teacher(
        "POST", f"/classes/{room.class_id}/students", json={"roster_code": "HS403", "full_name": "Thí sinh 3"}
    )
    _extend(room, 5)
    room_code = room.teacher("GET", f"/exams/{room.exam_id}").json()["room_code"]
    student_id = roster_ids(room.client, room.headers, room.class_id)["HS403"]
    joined = join_by_name(room.client, room_code, student_id, "browser-late").json()
    attempt_id = joined["attempt"]["attempt_id"]
    room.teacher("POST", f"/rooms/{room.exam_id}/attempts/{attempt_id}/approve")
    headers = {"Authorization": f"Bearer {joined['attempt_token']}"}
    assert room.phone.get("/api/v1/attempts/me/paper", headers=headers).json()["remaining_s"] > 1100


def test_same_request_id_extends_once(room: Room) -> None:
    start = _deadline(room)
    first, second = _extend(room, 5), _extend(room, 5)
    assert first.json() == second.json() == {"extended_count": 2}
    assert (_deadline(room) - start).total_seconds() == 300
    assert _extend(room, 5, request_id="bam-lan-2").status_code == 200
    assert (_deadline(room) - start).total_seconds() == 600
    with room.db() as db:
        events = db.execute(
            select(AuditEvent).where(AuditEvent.action == "EXTEND_EXAM_FOR_ALL")
        ).scalars().all()
        assert [json.loads(e.details_json)["minutes"] for e in events] == [5, 5]
        assert verify_audit_chain(db)[0] is True


def test_extend_when_not_running_refused(room: Room) -> None:
    for bad in ({"minutes": 0}, {"minutes": 61}, {"reason": "x"}):
        assert _extend(room, **bad).status_code == 422, bad  # type: ignore[arg-type]
    assert room.teacher("POST", f"/exams/{room.exam_id}/close").status_code == 200
    assert _extend(room).status_code == 409
    assert room.teacher(
        "POST", "/exams/khong-co/extend", json={"minutes": 5, "reason": "Mất điện", "request_id": "bam-lan-1"}
    ).status_code == 404


def test_extend_works_while_paused(room: Room) -> None:
    assert room.teacher("POST", f"/exams/{room.exam_id}/pause", json={"reason": "Mất điện"}).status_code == 200
    left = room.teacher("GET", f"/exams/{room.exam_id}").json()["remaining_s"]
    assert _extend(room, 5).status_code == 200
    assert room.teacher("GET", f"/exams/{room.exam_id}").json()["remaining_s"] == left + 300


def test_extend_too_short_after_time_ran_out(room: Room) -> None:
    room.set_deadline(-150)
    res = _extend(room, 2)
    assert (res.status_code, res.json()["detail"]) == (
        409,
        "Đã quá giờ. Hãy cộng ít nhất 3 phút để các em làm tiếp được.",
    )
    assert _extend(room, 5).status_code == 200
    assert 0 < _remaining(room, 0) <= 150
    room.set_deadline(-3700)
    assert "đóng phòng" in _extend(room, 60, request_id="bam-lan-3").json()["detail"]


def test_extend_racing_close(room: Room) -> None:
    results: list[int] = []
    go = threading.Barrier(5)

    def extend(i: int) -> None:
        go.wait()
        results.append(_extend(room, 5, request_id=f"dua-nhau-{i}").status_code)

    def close() -> None:
        go.wait()
        assert room.teacher("POST", f"/exams/{room.exam_id}/close").status_code == 200

    threads = [threading.Thread(target=extend, args=(i,)) for i in range(4)] + [threading.Thread(target=close)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(results) == 4 and set(results) <= {200, 409}
    with room.db() as db:
        exam = db.get(Exam, room.exam_id)
        states = db.execute(select(Attempt.state).where(Attempt.exam_id == room.exam_id)).scalars().all()
    assert exam.status == "CLOSED"
    assert "ACTIVE" not in states


def test_defaults_apply_to_new_exam_only(room: Room) -> None:
    before = room.teacher("GET", "/system/monitoring-defaults").json()
    assert before == {
        "heartbeat_s": 3,
        "suspected_s": 5,
        "disconnect_s": 15,
        "lock_after_s": 0,
        "grace_submit_s": 30,
    }
    assert room.teacher("PUT", "/system/monitoring-defaults", json=LONGER).status_code == 200
    assert room.teacher("GET", "/system/monitoring-defaults").json() == {**before, **LONGER}
    assert room.teacher("GET", f"/exams/{room.exam_id}").json()["policy"]["disconnect_s"] == 15

    qids = [q["version_id"] for q in room.teacher("GET", "/questions/bank").json()]
    body = {"classroom_id": room.class_id, "title": "Mới", "question_version_ids": qids, "open_waiting": False}
    new = room.teacher("POST", "/exams", json=body).json()["exam"]
    assert new["policy"] == {**before, **LONGER}
    own = room.teacher("POST", "/exams", json={**body, "policy": {"disconnect_s": 90}}).json()["exam"]
    assert (own["policy"]["suspected_s"], own["policy"]["disconnect_s"]) == (20, 90)

    bad = room.teacher("PUT", "/system/monitoring-defaults", json={"suspected_s": 60, "disconnect_s": 15})
    assert bad.status_code == 400
    assert room.teacher("GET", "/system/monitoring-defaults").json() == {**before, **LONGER}
