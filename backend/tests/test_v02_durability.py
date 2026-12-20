"""Saved answers reach the disk, heartbeats stay cheap, and the audit chain never forks."""

from __future__ import annotations

import sys
import threading
from datetime import UTC, datetime, timedelta

from app.db.models import Attempt
from app.services import monitoring_service
from app.services.audit_service import record_audit_event, verify_audit_chain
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
