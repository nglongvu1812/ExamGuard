"""Đợt 3: students join by tapping their name; no personal invite codes."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from alembic import command
from app.core.config import Settings
from app.db.migrate import alembic_config, upgrade_to_head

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
