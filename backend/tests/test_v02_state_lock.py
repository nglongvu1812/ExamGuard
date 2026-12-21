"""Closing, pausing and saving never overlap: an acknowledged answer is always in the submission."""

from __future__ import annotations

import threading
import time
from datetime import UTC, datetime

import pytest
from app.api import exams, ws
from app.db.locks import EXAM_WRITE_LOCK
from app.db.models import AnswerRevision, Attempt, Exam, Submission
from app.services import exam_service, monitoring_service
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


@pytest.mark.parametrize("action", ["submit", "event", "heartbeat", "ws_event", "pause", "approve", "grade"])
def test_waiting_for_the_exam_lock_does_not_stop_the_server(room: Room, action: str) -> None:
    """A slow disk write makes others wait for the lock; that wait must not hold up every other phone."""
    s = room.students[0]
    attempt = f"/api/v1/attempts/{s.attempt_id}"
    with room.db() as db:
        row = db.get(Attempt, s.attempt_id)
        row.presence_state = "DISCONNECTED"  # so that the heartbeat has something to write
        if action == "grade":
            db.get(Exam, room.exam_id).status = "CLOSED"
        db.commit()

    def ws_event() -> None:
        token = s.headers["Authorization"].removeprefix("Bearer ")
        with room.client.websocket_connect(f"ws://127.0.0.1/ws/v1/room/{room.exam_id}?token={token}") as sock:
            sock.receive_json()
            sock.send_json({"type": "client_event", "event_type": "APP_HIDDEN"})
            while sock.receive_json()["type"] != "event_ack":
                pass

    act = {
        "submit": lambda: room.client.post(f"{attempt}/submit", headers=s.headers),
        "event": lambda: room.client.post(
            f"{attempt}/events", json={"event_type": "APP_HIDDEN"}, headers=s.headers
        ),
        "heartbeat": lambda: room.client.post(f"{attempt}/heartbeat", headers=s.headers),
        "ws_event": ws_event,
        "pause": lambda: room.teacher("POST", f"/exams/{room.exam_id}/pause", json={"reason": "Mất điện"}),
        "approve": lambda: room.teacher("POST", f"/rooms/{room.exam_id}/attempts/{s.attempt_id}/approve"),
        "grade": lambda: room.teacher("POST", f"/results/exams/{room.exam_id}/grade", json={"reason": "Chấm"}),
    }[action]
    waiting = threading.Thread(target=act)
    others = threading.Thread(target=lambda: room.client.get(f"{attempt}/sync", headers=s.headers))
    with EXAM_WRITE_LOCK:
        waiting.start()
        waiting.join(0.5)
        others.start()
        others.join(3)
        stuck = others.is_alive()
    waiting.join(10)
    others.join(10)
    assert not stuck


def test_students_do_not_wait_for_the_teacher_screen(room: Room, monkeypatch: pytest.MonkeyPatch) -> None:
    """When time runs out the whole class submits at once: answer them first, refresh the teacher once."""
    built = []
    original = monitoring_service.get_room_monitoring_snapshot

    def slow_snapshot(db: object, **kwargs: object) -> object:
        built.append(1)
        time.sleep(1)
        return original(db, **kwargs)  # type: ignore[arg-type]

    token = room.headers["Authorization"].removeprefix("Bearer ")
    with room.client.websocket_connect(f"ws://127.0.0.1/ws/v1/room/{room.exam_id}?token={token}") as teacher:
        assert teacher.receive_json()["type"] == "welcome"
        for module in (ws, exams):
            monkeypatch.setattr(module, "get_room_monitoring_snapshot", slow_snapshot)
        started = time.perf_counter()
        for s in room.students:
            reply = room.client.post(f"/api/v1/attempts/{s.attempt_id}/submit", headers=s.headers)
            assert reply.status_code == 200
        assert time.perf_counter() - started < 1
        message = teacher.receive_json()
        assert message["type"] == "room_snapshot"
        assert message["snapshot"]["summary"]["submitted_count"] == 2
    assert len(built) == 1
