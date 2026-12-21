"""When the laptop dies or sleeps mid-exam, the clock stops until the teacher decides about the lost time."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from app.db.models import Attempt, AuditEvent, Exam
from app.services.interruption_service import mark_alive_or_interrupted
from desktop.launcher import find_available_port
from sqlalchemy import select

from conftest import Room, launch_token


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def _exam(room: Room) -> Exam:
    with room.db() as db:
        exam = db.get(Exam, room.exam_id)
        assert exam is not None
        return exam


def _deadline(room: Room) -> datetime:
    deadline = _exam(room).deadline_at
    assert deadline is not None
    return _aware(deadline)


def _go_down_for(room: Room, seconds: int, deadline_in: int | None = None) -> None:
    """Restart the server as if it had last been alive `seconds` ago."""
    now = datetime.now(UTC)
    with room.db() as db:
        exam = db.get(Exam, room.exam_id)
        exam.last_alive_at = now - timedelta(seconds=seconds)
        if deadline_in is not None:
            exam.deadline_at = now + timedelta(seconds=deadline_in)
        db.commit()
    room.reopen()


def _detail(room: Room) -> dict[str, Any]:
    body: dict[str, Any] = room.teacher("GET", f"/exams/{room.exam_id}").json()
    return body


def test_restart_pauses_and_reports_gap(room: Room) -> None:
    _go_down_for(room, 240, deadline_in=300)

    detail = _detail(room)

    assert detail["is_paused"] is True
    assert 240 <= detail["interruption"]["gap_s"] <= 250
    assert abs(detail["remaining_s"] - 540) <= 2
    monitoring = room.teacher("GET", f"/monitoring/exams/{room.exam_id}").json()
    assert monitoring["interruption"] == detail["interruption"]
    with room.db() as db:
        event = db.execute(select(AuditEvent).where(AuditEvent.action == "EXAM_INTERRUPTED")).scalar_one()
        assert event.actor_type == "system"


def test_resume_with_compensation(room: Room) -> None:
    _go_down_for(room, 240)
    before = _deadline(room)
    res = room.teacher("POST", f"/exams/{room.exam_id}/resume")
    assert (res.status_code, res.json()["interruption"], res.json()["is_paused"]) == (200, None, False)
    assert 240 <= (_deadline(room) - before).total_seconds() <= 250


def test_resume_without_compensation(room: Room) -> None:
    _go_down_for(room, 240)
    with room.db() as db:  # the teacher took 60 seconds to answer
        exam = db.get(Exam, room.exam_id)
        exam.interrupted_at = _aware(exam.interrupted_at) - timedelta(seconds=60)
        db.commit()
    before = _deadline(room)
    res = room.teacher(
        "POST", f"/exams/{room.exam_id}/resume", json={"compensate_interruption": False}
    )
    assert res.status_code == 200
    assert 60 <= (_deadline(room) - before).total_seconds() <= 70
    with room.db() as db:
        event = db.execute(select(AuditEvent).where(AuditEvent.action == "RESUME_EXAM")).scalar_one()
        details = json.loads(event.details_json)
    assert details["compensated"] is False
    assert 180 <= details["interruption_s"] <= 190


def test_deadline_passed_while_down(room: Room) -> None:
    s = room.students[0]
    _go_down_for(room, 240, deadline_in=-60)

    auto = room.client.post(
        f"/api/v1/attempts/{s.attempt_id}/submit", headers=s.headers, json={"trigger": "deadline"}
    )
    assert (auto.status_code, auto.headers["X-ExamGuard-Code"]) == (409, "TIME_REMAINING")
    assert room.save(s).headers["X-ExamGuard-Code"] == "EXAM_PAUSED"

    room.teacher("POST", f"/exams/{room.exam_id}/resume", json={"compensate_interruption": True})
    assert room.save(s).json()["status"] == "saved"


def test_manual_pause_survives_restart(room: Room) -> None:
    room.teacher("POST", f"/exams/{room.exam_id}/pause", json={"reason": "nghỉ giữa giờ"})
    _go_down_for(room, 240)
    exam = _exam(room)
    assert exam.paused_at is not None
    assert exam.interrupted_from is None
    assert _detail(room)["interruption"] is None


def test_closing_an_interrupted_exam_clears_the_question(room: Room) -> None:
    _go_down_for(room, 240)
    closed = room.teacher("POST", f"/exams/{room.exam_id}/close", json={"reason": "đóng luôn"})
    assert (closed.status_code, closed.json()["interruption"]) == (200, None)


def test_sleep_is_treated_as_interruption(room: Room) -> None:
    now = datetime.now(UTC)
    with room.db() as db:
        exam = db.get(Exam, room.exam_id)
        exam.last_alive_at = now - timedelta(seconds=12)
        db.commit()
        assert mark_alive_or_interrupted(db, now=now, startup=False) == []
        assert _aware(db.get(Exam, room.exam_id).last_alive_at) == now
        assert mark_alive_or_interrupted(db, now=now + timedelta(seconds=120), startup=False) == [
            room.exam_id
        ]
        assert _aware(db.get(Exam, room.exam_id).interrupted_from) == now


def test_nothing_is_judged_before_the_sleep_is_noticed(room: Room) -> None:
    """The laptop wakes past the deadline and a phone gets through before the sweeper's next tick."""
    s = room.students[0]
    now = datetime.now(UTC)
    with room.db() as db:
        exam = db.get(Exam, room.exam_id)
        exam.last_alive_at = now - timedelta(seconds=240)
        exam.deadline_at = now - timedelta(seconds=60)
        db.commit()

    auto = room.client.post(
        f"/api/v1/attempts/{s.attempt_id}/submit", headers=s.headers, json={"trigger": "deadline"}
    )
    saved = room.save(s)

    assert (auto.status_code, auto.headers.get("X-ExamGuard-Code")) == (409, "TIME_REMAINING")
    assert (saved.status_code, saved.headers.get("X-ExamGuard-Code")) == (409, "EXAM_PAUSED")
    assert room.submission(s) is None
    with room.db() as db:
        mark_alive_or_interrupted(db, now=datetime.now(UTC), startup=False)
    room.teacher("POST", f"/exams/{room.exam_id}/resume", json={"compensate_interruption": True})
    assert room.save(s).json()["status"] == "saved"


def test_database_from_old_version_uses_last_heartbeat(room: Room) -> None:
    """v0.1.1 data has no last_alive_at."""
    heartbeat = datetime.now(UTC) - timedelta(seconds=90)
    with room.db() as db:
        exam = db.get(Exam, room.exam_id)
        exam.last_alive_at = None
        exam.start_at = heartbeat - timedelta(seconds=300)
        for attempt in db.execute(select(Attempt)).scalars():
            attempt.last_heartbeat_at = heartbeat
        db.commit()
        mark_alive_or_interrupted(db, now=datetime.now(UTC), startup=True)
        assert _aware(db.get(Exam, room.exam_id).interrupted_from) == heartbeat


def _wait_until_ready(base: str, proc: subprocess.Popen[bytes]) -> None:
    for _ in range(200):
        assert proc.poll() is None, "server stopped while starting"
        try:
            if httpx.get(f"{base}/api/v1/health", timeout=1).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.1)
    raise AssertionError("server did not start")


APP_KEY = "c" * 64


def _launch(data_dir: Path, port: int, admin_port: int) -> subprocess.Popen[bytes]:
    launcher = Path(__file__).resolve().parents[2] / "desktop" / "launcher.py"
    proc = subprocess.Popen(
        [sys.executable, str(launcher), "--app", "--data-dir", str(data_dir), "--host", "127.0.0.1",
         "--student-port", str(port), "--admin-port", str(admin_port)],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    assert proc.stdin is not None
    proc.stdin.write(f"{APP_KEY}\n".encode())
    proc.stdin.flush()
    return proc


def test_kill_server_keeps_every_ack(room: Room) -> None:
    """Guards against a killed process. It cannot prove anything about a power cut."""
    room.shutdown()
    data_dir = room.settings.data_dir
    port = find_available_port(0, "127.0.0.1")
    admin_port = find_available_port(0, "127.0.0.1")
    base = f"http://127.0.0.1:{port}"
    admin = f"http://127.0.0.1:{admin_port}"
    proc = _launch(data_dir, port, admin_port)
    acked: dict[str, list[str]] = {}
    try:
        _wait_until_ready(base, proc)
        with httpx.Client(base_url=admin) as teacher:
            token = launch_token(data_dir, APP_KEY)
            resumed = teacher.post(
                f"/api/v1/exams/{room.exam_id}/resume", headers={"Authorization": f"Bearer {token}"}
            )
            assert resumed.status_code == 200

        def answer_until_the_server_dies(index: int) -> None:
            s = room.students[index]
            with httpx.Client(base_url=base, timeout=5) as phone:
                for n in range(100_000):
                    question = s.questions[n % len(s.questions)]
                    key = str(uuid.uuid4())
                    chosen = [question["options"][n % 4]["option_id"]]
                    try:
                        res = phone.post(
                            f"/api/v1/attempts/{s.attempt_id}/answers",
                            json={
                                "question_version_id": question["question_version_id"],
                                "selected_option_ids": chosen,
                                "idempotency_key": key,
                            },
                            headers=s.headers,
                        )
                    except httpx.HTTPError:
                        return
                    if res.status_code == 200 and res.json()["status"] == "saved":
                        acked[key] = chosen

        phones = [threading.Thread(target=answer_until_the_server_dies, args=(i,)) for i in (0, 1)]
        for t in phones:
            t.start()
        give_up = time.monotonic() + 60
        while len(acked) < 50 and time.monotonic() < give_up:
            time.sleep(0.01)
        proc.kill()
        for t in phones:
            t.join(timeout=15)
    finally:
        proc.kill()
        proc.wait(timeout=10)

    assert len(acked) >= 50
    room._open()
    with sqlite3.connect(room.settings.db_path) as conn:
        stored = {
            key: json.loads(options)
            for key, options in conn.execute(
                "SELECT idempotency_key, selected_option_ids_json FROM answer_revisions"
            )
        }
        assert conn.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    assert {key: stored.get(key) for key in acked} == acked


def test_opening_the_app_twice_leaves_the_exam_alone(room: Room) -> None:
    room.shutdown()
    data_dir = room.settings.data_dir
    port = find_available_port(0, "127.0.0.1")
    admin_port = find_available_port(0, "127.0.0.1")
    base = f"http://127.0.0.1:{port}"
    admin = f"http://127.0.0.1:{admin_port}"
    first = _launch(data_dir, port, admin_port)
    second: subprocess.Popen[bytes] | None = None
    try:
        _wait_until_ready(base, first)
        with httpx.Client(base_url=admin) as teacher:
            token = launch_token(data_dir, APP_KEY)
            headers = {"Authorization": f"Bearer {token}"}
            assert teacher.post(f"/api/v1/exams/{room.exam_id}/resume", headers=headers).status_code == 200

            second = _launch(data_dir, port, admin_port)
            assert second.wait(timeout=20) == 0

            exam = teacher.get(f"/api/v1/exams/{room.exam_id}", headers=headers).json()
            assert (exam["is_paused"], exam["interruption"]) == (False, None)
    finally:
        for proc in (first, second):
            if proc is not None:
                proc.kill()
                proc.wait(timeout=10)
    # A crash must not leave the folder locked
    again = _launch(data_dir, port, admin_port)
    try:
        _wait_until_ready(base, again)
    finally:
        again.kill()
        again.wait(timeout=10)
