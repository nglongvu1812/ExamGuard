"""Student work cannot be deleted, only hidden; backups run by themselves and never stop an exam."""

from __future__ import annotations

import errno
import json
import sqlite3
import zipfile
from pathlib import Path

import pytest
from app.db.models import AnswerRevision, AuditEvent, Exam, ScoreVersion, Submission
from app.services import backup_service
from sqlalchemy import func, select

from conftest import Room, seed_questions


def _close(room: Room) -> dict[str, object]:
    res = room.teacher("POST", f"/exams/{room.exam_id}/close", json={"reason": "hết giờ"})
    assert res.status_code == 200
    body: dict[str, object] = res.json()
    return body


def _counts(room: Room) -> list[int]:
    with room.db() as db:
        return [
            int(db.execute(select(func.count()).select_from(table)).scalar_one())
            for table in (Submission, AnswerRevision, ScoreVersion)
        ]


def _new_waiting_exam(room: Room) -> str:
    """Close the running exam and open an empty one nobody has joined."""
    _close(room)
    created = room.teacher(
        "POST",
        "/exams",
        json={
            "classroom_id": room.class_id,
            "title": "Phòng trống",
            "duration_s": 900,
            "question_version_ids": seed_questions(room.client, room.headers),
            "open_waiting": True,
        },
    )
    assert created.status_code == 201
    exam_id: str = created.json()["exam"]["exam_id"]
    return exam_id


def _backups(room: Room, label: str) -> list[Path]:
    return sorted(room.settings.backups_dir.glob(f"examguard_{label}_*.zip"))


def test_delete_refused_when_students_joined(room: Room) -> None:
    assert room.save(room.students[0]).status_code == 200
    _close(room)
    room.teacher("POST", f"/results/exams/{room.exam_id}/grade", json={})
    before = _counts(room)
    assert min(before) > 0

    res = room.teacher("DELETE", f"/exams/{room.exam_id}")

    assert res.status_code == 409
    assert res.json()["detail"] == (
        "Buổi thi đã có học sinh vào nên không thể xóa. Thầy/cô có thể ẩn buổi thi khỏi danh sách."
    )
    assert _counts(room) == before


def test_delete_allowed_for_empty_room(room: Room) -> None:
    exam_id = _new_waiting_exam(room)
    assert room.teacher("DELETE", f"/exams/{exam_id}").status_code == 200
    with room.db() as db:
        assert db.get(Exam, exam_id) is None


def test_archive_and_restore(room: Room) -> None:
    _close(room)

    def listed(query: str = "") -> list[bool]:
        return [
            room.exam_id in {e["exam_id"] for e in room.teacher("GET", f"/{name}{query}").json()}
            for name in ("exams", "rooms")
        ]

    archived = room.teacher("POST", f"/exams/{room.exam_id}/archive")
    assert archived.status_code == 200
    assert archived.json()["archived_at"]
    assert archived.json()["status"] == "CLOSED"
    assert listed() == [False, False]
    assert listed("?include_archived=true") == [True, True]
    assert room.teacher("GET", f"/results/exams/{room.exam_id}").status_code == 200

    restored = room.teacher("POST", f"/exams/{room.exam_id}/restore")
    assert (restored.status_code, restored.json()["archived_at"]) == (200, None)
    assert listed() == [True, True]
    with room.db() as db:
        actions = set(db.execute(select(AuditEvent.action)).scalars().all())
    assert {"ARCHIVE_EXAM", "RESTORE_EXAM"} <= actions


def test_archive_refused_while_running(room: Room) -> None:
    assert room.teacher("POST", f"/exams/{room.exam_id}/archive").status_code == 409
    waiting = _new_waiting_exam(room)
    assert room.teacher("POST", f"/exams/{waiting}/archive").status_code == 409


def test_backup_before_start_and_after_close(room: Room, tmp_path: Path) -> None:
    assert len(_backups(room, "before_start")) == 1
    assert room.save(room.students[0]).status_code == 200
    assert _close(room)["backup_warning"] is None

    (after,) = _backups(room, "after_close")
    with zipfile.ZipFile(after) as zf:
        zf.extract("examguard.db", tmp_path / "restored")
        assert json.loads(zf.read("manifest.json"))["record_counts"]["submissions"] == 2
    with sqlite3.connect(tmp_path / "restored" / "examguard.db") as conn:
        assert conn.execute("SELECT COUNT(*) FROM submissions").fetchone()[0] == 2


def test_refused_start_makes_no_backup(room: Room) -> None:
    assert room.teacher("POST", f"/exams/{room.exam_id}/start").status_code == 409
    assert len(_backups(room, "before_start")) == 1


def test_backup_failure_does_not_block_exam(room: Room, monkeypatch: pytest.MonkeyPatch) -> None:
    waiting = _new_waiting_exam(room)

    def disk_full(*_args: object, **_kwargs: object) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(backup_service.zipfile, "ZipFile", disk_full)
    started = room.teacher("POST", f"/exams/{waiting}/start")

    assert started.status_code == 200
    assert started.json()["status"] == "RUNNING"
    assert started.json()["backup_warning"].startswith("Chưa sao lưu được: ")
    assert started.json()["backup_warning"].endswith("Buổi thi vẫn diễn ra bình thường.")
    closed = room.teacher("POST", f"/exams/{waiting}/close", json={"reason": "đóng"})
    assert (closed.status_code, bool(closed.json()["backup_warning"])) == (200, True)
