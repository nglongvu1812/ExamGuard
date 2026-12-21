"""Đợt 3: students join by tapping their name; no personal invite codes."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from alembic import command
from app.core.config import Settings
from app.db.migrate import alembic_config, upgrade_to_head
from app.db.models import Exam

from conftest import Room

V009 = "0009_no_lost_answers"


def _settings(tmp_path: Path) -> Settings:
    s = Settings(data_dir=tmp_path / "Data")
    s.ensure_data_dirs()
    return s


def _v009_database_with_invite(s: Settings) -> None:
    command.upgrade(alembic_config(s), V009)
    stamp = datetime.now(UTC).replace(tzinfo=None).isoformat(sep=" ")
    later = (datetime.now(UTC) + timedelta(hours=1)).replace(tzinfo=None).isoformat(sep=" ")
    with sqlite3.connect(s.db_path) as conn:
        conn.execute(
            "INSERT INTO teacher_profiles (id, display_name, settings_json, created_at) VALUES (1, 'GV', '{}', ?)",
            (stamp,),
        )
        conn.execute(
            "INSERT INTO classrooms (id, name, academic_year, teacher_id, created_at)"
            " VALUES ('c1', '12A1', '2026', 1, ?)",
            (stamp,),
        )
        conn.execute(
            "INSERT INTO students (id, roster_code, full_name, metadata_json, created_at, updated_at)"
            " VALUES ('s1', 'HS1', 'Em Giả', '{}', ?, ?)",
            (stamp, stamp),
        )
        conn.execute(
            "INSERT INTO exams (id, classroom_id, room_code, title, duration_s, status, seed, shuffle_questions,"
            " shuffle_options, paused_total_s, policy_json, created_at)"
            " VALUES ('e1', 'c1', 'ROOM01', 'Cũ', 900, 'CLOSED', 1, 1, 1, 0, '{}', ?)",
            (stamp,),
        )
        conn.execute(
            "INSERT INTO attempts (id, exam_id, student_id, session_id, state, presence_state, latest_revision,"
            " reconnect_count, hidden_event_count, extra_time_s, created_at, last_seen)"
            " VALUES ('a1', 'e1', 's1', 'sess', 'SUBMITTED', 'OFFLINE', 1, 0, 0, 0, ?, ?)",
            (stamp, stamp),
        )
        conn.execute(
            "INSERT INTO student_invites (id, exam_id, student_id, code_hash, invite_code, issued_at, expires_at)"
            " VALUES ('i1', 'e1', 's1', 'HASH', 'ABC123', ?, ?)",
            (stamp, later),
        )


def test_migration_0010_wipes_plaintext_invites(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    _v009_database_with_invite(s)

    backup = upgrade_to_head(s)

    with sqlite3.connect(s.db_path) as conn:
        assert conn.execute("SELECT invite_code, code_hash FROM student_invites").fetchone() == (None, "HASH")
        assert conn.execute("SELECT join_flags FROM attempts").fetchone() == ("[]",)
    assert backup is not None
    with sqlite3.connect(backup) as conn:
        assert conn.execute("SELECT invite_code FROM student_invites").fetchone() == ("ABC123",)


def test_migration_0010_downgrade(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    _v009_database_with_invite(s)
    upgrade_to_head(s)

    command.downgrade(alembic_config(s), V009)

    with sqlite3.connect(s.db_path) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(attempts)")}
        assert "join_flags" not in columns
        assert conn.execute("SELECT state FROM attempts").fetchone() == ("SUBMITTED",)


# --- Task 2: the names of an open room -------------------------------------------------------------


def open_waiting(room: Room, names: list[str]) -> tuple[str, str, list[str]]:
    """A new class holding ``names`` with a WAITING room; returns (exam_id, room_code, student_ids)."""
    class_id = room.teacher("POST", "/classes", json={"name": "12B", "academic_year": "2026-2027"}).json()["id"]
    student_ids = [
        room.teacher(
            "POST", f"/classes/{class_id}/students", json={"roster_code": f"B{i:02d}", "full_name": name}
        ).json()["id"]
        for i, name in enumerate(names)
    ]
    versions = [item["version_id"] for item in room.teacher("GET", "/questions/bank").json()]
    created = room.teacher(
        "POST",
        "/exams",
        json={
            "classroom_id": class_id,
            "title": "Phòng chờ",
            "duration_s": 600,
            "question_version_ids": versions,
            "open_waiting": True,
        },
    ).json()
    return created["exam"]["exam_id"], created["exam"]["room_code"], student_ids


def running_room_code(room: Room) -> str:
    with room.db() as db:
        return str(db.get(Exam, room.exam_id).room_code)


def test_names_only_for_open_room(room: Room) -> None:
    exam_id, code, _ = open_waiting(room, ["Lê An"])
    assert room.phone.get(f"/api/v1/room/{code}/names").status_code == 200
    running = running_room_code(room)
    assert room.phone.get(f"/api/v1/room/{running}/names").status_code == 200

    assert room.teacher("POST", f"/exams/{room.exam_id}/close").status_code == 200
    assert room.teacher("POST", f"/exams/{exam_id}/cancel").status_code == 200
    for gone in (running, code, "ZZZZZZ"):
        res = room.phone.get(f"/api/v1/room/{gone}/names")
        assert res.status_code == 404
        assert res.json()["detail"] == "Không tìm thấy phòng thi đang mở với mã này."


def test_names_fields_are_minimal(room: Room) -> None:
    _, code, ids = open_waiting(room, ["Trần Bình", "Lê An", "Lê An"])
    body = room.phone.get(f"/api/v1/room/{code}/names").json()
    assert body["exam_title"] == "Phòng chờ" and body["class_name"] == "12B" and body["exam_status"] == "WAITING"
    names = body["names"]
    assert [n["full_name"] for n in names] == ["Lê An", "Lê An", "Trần Bình"]
    assert all(set(n) == {"student_id", "full_name", "roster_code", "taken"} for n in names)
    assert {n["roster_code"] for n in names[:2]} == {"B01", "B02"}
    assert names[2]["roster_code"] is None
    assert {n["student_id"] for n in names} == set(ids)
    raw = room.phone.get(f"/api/v1/room/{code.lower()}/names").text
    for leak in ("join_flags", "answer", "score", "correct"):
        assert leak not in raw


def test_names_mark_taken(room: Room) -> None:
    names = room.phone.get(f"/api/v1/room/{running_room_code(room)}/names").json()["names"]
    assert [n["taken"] for n in names] == [True, True]

    s = room.students[0]
    reset = room.teacher(
        "POST", f"/rooms/{room.exam_id}/attempts/{s.attempt_id}/reset-device", json={"reason": "Đổi máy"}
    )
    assert reset.status_code == 200
    names = room.phone.get(f"/api/v1/room/{running_room_code(room)}/names").json()["names"]
    assert {n["student_id"]: n["taken"] for n in names}[s.principal.student_id] is False


def test_names_skip_archived_and_left_students(room: Room) -> None:
    _, code, ids = open_waiting(room, ["Lê An", "Trần Bình"])
    assert room.teacher("DELETE", f"/students/{ids[0]}").status_code == 200
    names = room.phone.get(f"/api/v1/room/{code}/names").json()["names"]
    assert [n["student_id"] for n in names] == [ids[1]]


def test_names_rate_limited(room: Room) -> None:
    for _ in range(10):
        assert room.phone.get("/api/v1/room/ZZZZZZ/names").status_code == 404
    assert room.phone.get("/api/v1/room/ZZZZZY/names").status_code == 429
    # A student reloading the list of a real room is never blocked by the guessing above.
    assert room.phone.get(f"/api/v1/room/{running_room_code(room)}/names").status_code == 200
