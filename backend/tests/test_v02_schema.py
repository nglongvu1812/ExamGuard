"""Schema is owned by Alembic alone; upgrading v0.1.1 data must keep every hash valid."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import app.db.models  # noqa: F401
import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from app.core.config import Settings
from app.db.base import Base
from app.db.migrate import alembic_config, upgrade_to_head
from app.db.session import create_session_factory, create_sqlite_engine
from app.main import create_app
from app.services.audit_service import verify_audit_chain
from app.services.backup_service import restore_backup_archive
from fastapi.testclient import TestClient

from conftest import teacher_headers

V011 = "0008_student_invite_plaintext_code"
HEAD = "0009_no_lost_answers"
SNAPSHOT = json.dumps({"qv-1": ["opt-a"]}, sort_keys=True)
SNAPSHOT_HASH = hashlib.sha256(SNAPSHOT.encode()).hexdigest()


def _settings(tmp_path: Path, name: str = "Data") -> Settings:
    s = Settings(data_dir=tmp_path / name)
    s.ensure_data_dirs()
    return s


def _version(s: Settings) -> str:
    with sqlite3.connect(s.db_path) as conn:
        return str(conn.execute("SELECT version_num FROM alembic_version").fetchone()[0])


def _v011_database(s: Settings) -> None:
    """A v0.1.1 database holding one real-shaped submission and a two-event audit chain."""
    command.upgrade(alembic_config(s), V011)
    now = datetime.now(UTC)
    stamp = now.replace(tzinfo=None).isoformat(sep=" ")
    conn = sqlite3.connect(s.db_path)
    conn.execute("INSERT INTO teacher_profiles (id, display_name, settings_json, created_at)"
        " VALUES (1, 'GV', '{}', ?)",
        (stamp,),)
    conn.execute(
        "INSERT INTO classrooms (id, name, academic_year, teacher_id, created_at) "
        "VALUES ('c1', '12A1', '2026', 1, ?)",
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
        "INSERT INTO submissions (id, attempt_id, exam_id, student_id, answer_snapshot_json, snapshot_hash,"
        " submission_mode, submitted_at) VALUES ('sub1', 'a1', 'e1', 's1', ?, ?, 'student_submit', ?)",
        (SNAPSHOT, SNAPSHOT_HASH, stamp),
    )
    prev = "GENESIS"
    for action in ("ONE", "TWO"):
        canonical = "|".join([prev, "teacher", "1", action, "exam", "e1", "{}", "", "", now.isoformat()])
        digest = hashlib.sha256(canonical.encode()).hexdigest()
        conn.execute(
            "INSERT INTO audit_events (actor_type, actor_id, action, target_type, target_id, details_json,"
            " before_hash, after_hash, prev_hash, event_hash, created_at)"
            " VALUES ('teacher', '1', ?, 'exam', 'e1', '{}', '', '', ?, ?, ?)",
            (action, prev, digest, stamp),
        )
        prev = digest
    conn.commit()
    conn.close()


def _assert_evidence_intact(s: Settings) -> None:
    with sqlite3.connect(s.db_path) as conn:
        snap, digest = conn.execute(
            "SELECT answer_snapshot_json, snapshot_hash FROM submissions"
        ).fetchone()
    assert hashlib.sha256(snap.encode()).hexdigest() == digest == SNAPSHOT_HASH
    engine = create_sqlite_engine(s)
    try:
        with create_session_factory(engine)() as db:
            assert verify_audit_chain(db) == (True, 2)
    finally:
        engine.dispose()


def test_upgrade_continues_after_being_cut_off(tmp_path: Path) -> None:
    """SQLite keeps each step, so a power cut can leave some columns added but the old version recorded."""
    s = _settings(tmp_path)
    _v011_database(s)
    upgrade_to_head(s)
    with sqlite3.connect(s.db_path) as conn:
        conn.execute("DROP INDEX ix_late_answers_question_version_id")
        conn.execute("ALTER TABLE exams DROP COLUMN interrupted_at")
        conn.execute("UPDATE alembic_version SET version_num = ?", (V011,))

    upgrade_to_head(s)

    assert _version(s) == HEAD
    _assert_evidence_intact(s)
    engine = create_sqlite_engine(s)
    try:
        with engine.connect() as conn2:
            assert compare_metadata(MigrationContext.configure(conn2), Base.metadata) == []
    finally:
        engine.dispose()


def test_models_match_migrations(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    upgrade_to_head(s)
    engine = create_sqlite_engine(s)
    try:
        with engine.connect() as conn:
            assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []
    finally:
        engine.dispose()


def test_app_startup_uses_alembic(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    with TestClient(create_app(s), base_url="http://127.0.0.1"):
        assert _version(s) == HEAD


def test_upgrade_v011_keeps_hashes(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    _v011_database(s)

    backup = upgrade_to_head(s)

    assert backup is not None and backup.is_file()
    with sqlite3.connect(backup) as conn:
        assert conn.execute("SELECT version_num FROM alembic_version").fetchone()[0] == V011
    assert _version(s) == HEAD
    _assert_evidence_intact(s)

    command.downgrade(alembic_config(s), V011)
    _assert_evidence_intact(s)
    upgrade_to_head(s)
    _assert_evidence_intact(s)


def test_no_backup_when_current(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    assert upgrade_to_head(s) is None
    before = list(s.backups_dir.iterdir())
    assert upgrade_to_head(s) is None
    assert list(s.backups_dir.iterdir()) == before


def test_restore_v011_backup(tmp_path: Path) -> None:
    old = _settings(tmp_path, "Old")
    _v011_database(old)
    db_bytes = old.db_path.read_bytes()
    archive = tmp_path / "v011.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("examguard.db", db_bytes)
        zf.writestr(
            "manifest.json",
            json.dumps(
                {
                    "schema_version": V011,
                    "file_hashes": {"examguard.db": hashlib.sha256(db_bytes).hexdigest()},
                }
            ),
        )

    new = _settings(tmp_path, "New")
    restore_backup_archive(settings=new, archive_path=archive)

    assert _version(new) == HEAD
    _assert_evidence_intact(new)
    with TestClient(create_app(new), base_url="http://127.0.0.1") as client:
        listed = client.get("/api/v1/exams", headers=teacher_headers(client))
        assert [e["room_code"] for e in listed.json()] == ["ROOM01"]


def test_unversioned_db_is_refused(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    with sqlite3.connect(s.db_path) as conn:
        conn.execute("CREATE TABLE exams (id TEXT)")
    before = s.db_path.read_bytes()
    with pytest.raises(RuntimeError, match="không có thông tin phiên bản"):
        upgrade_to_head(s)
    assert s.db_path.read_bytes() == before
