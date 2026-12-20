"""Saved answers reach the disk, heartbeats stay cheap, and the audit chain never forks."""

from __future__ import annotations

import socket
import sys
import threading
from datetime import UTC, datetime, timedelta

from app.db.models import Attempt
from app.services import monitoring_service
from app.services.audit_service import record_audit_event, verify_audit_chain
from desktop.launcher import find_available_port
from sqlalchemy import event, text

from conftest import Room


def _audit(db: object, action: str) -> None:
    record_audit_event(
        db,  # type: ignore[arg-type]
        actor_type="teacher",
        actor_id="1",
        action=action,
        target_type="exam",
        target_id="e1",
    )


def test_concurrent_audit_events_keep_one_chain(room: Room) -> None:
    with room.db() as db:
        ok, before = verify_audit_chain(db)
        assert ok
    errors: list[BaseException] = []

    def other_session() -> None:
        try:
            with room.db() as db2:
                _audit(db2, "TWO")
                db2.commit()
        except BaseException as exc:
            errors.append(exc)

    with room.db() as db:
        _audit(db, "ONE")
        worker = threading.Thread(target=other_session)
        worker.start()
        worker.join(timeout=0.3)  # give it time to read the chain tail while ONE is uncommitted
        _audit(db, "ONE-AGAIN")
        db.commit()
    worker.join(timeout=10)

    assert errors == []
    with room.db() as db:
        assert verify_audit_chain(db) == (True, before + 3)


def test_pragmas(room: Room) -> None:
    with room.db() as db:
        assert db.execute(text("PRAGMA synchronous")).scalar() == 2
        if sys.platform == "darwin":
            assert db.execute(text("PRAGMA fullfsync")).scalar() == 1


def _heartbeat(room: Room, i: int = 0) -> dict[str, object]:
    s = room.students[i]
    res = room.client.post(f"/api/v1/attempts/{s.attempt_id}/heartbeat", headers=s.headers)
    assert res.status_code == 200
    body: dict[str, object] = res.json()
    return body


def test_steady_heartbeat_does_not_write(room: Room) -> None:
    _heartbeat(room)
    commits: list[int] = []
    engine = room.app.state.engine

    @event.listens_for(engine, "commit")
    def _count(_conn: object) -> None:
        commits.append(1)

    for _ in range(10):
        _heartbeat(room)
    event.remove(engine, "commit", _count)
    assert commits == []


def test_flush_presence_persists(room: Room) -> None:
    s = room.students[0]
    with room.db() as db:
        db.get(Attempt, s.attempt_id).last_heartbeat_at = datetime.now(UTC) - timedelta(minutes=5)
        db.commit()
    started = datetime.now(UTC)
    _heartbeat(room)
    with room.db() as db:
        assert monitoring_service.flush_presence(db) == 1
        assert monitoring_service.flush_presence(db) == 0
    with room.db() as db:
        stored = db.get(Attempt, s.attempt_id).last_heartbeat_at
        assert stored.replace(tzinfo=UTC) >= started


def test_reconnect_is_written_immediately(room: Room) -> None:
    s = room.students[0]
    with room.db() as db:
        db.get(Attempt, s.attempt_id).presence_state = "DISCONNECTED"
        db.commit()
    assert _heartbeat(room)["state_changed"] is True
    with room.db() as db:
        att = db.get(Attempt, s.attempt_id)
        assert att.presence_state == "ACTIVE"
        assert att.reconnect_count == 1


def test_a_whole_class_at_once_never_waits_for_a_database_connection(room: Room) -> None:
    """Some handlers query on the event loop. If that waits for a connection, the requests holding them
    cannot finish either, and the whole server stands still."""
    open_sessions = [room.db() for _ in range(60)]
    done = threading.Event()

    def use_them_all() -> None:
        for db in open_sessions:
            db.execute(text("SELECT 1"))
        done.set()

    threading.Thread(target=use_them_all, daemon=True).start()
    try:
        assert done.wait(5)
    finally:
        for db in open_sessions:
            db.close()


def test_restart_right_after_a_crash_keeps_the_port_students_are_using():
    """Phones keep calling the old address; connections left over from the crash must not move the server."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        with socket.create_connection(("127.0.0.1", port)):
            conn, _ = server.accept()
            conn.close()  # the server side closes first, as it does when the process dies

    assert find_available_port(port, "127.0.0.1") == port


def test_port_taken_by_another_program_is_not_shared():
    with socket.create_server(("127.0.0.1", 0)) as other:
        port = other.getsockname()[1]
        for host in ("127.0.0.1", "0.0.0.0"):
            assert find_available_port(port, host) != port
