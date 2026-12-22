"""Đề: ordered lists of approved questions, and moving the old question groups into them."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from alembic import command
from app.core.config import Settings
from app.db.migrate import alembic_config, upgrade_to_head

from test_v02_schema import _assert_evidence_intact, _v011_database

BEFORE = "0010_join_by_name"


def _settings(tmp_path: Path) -> Settings:
    s = Settings(data_dir=tmp_path / "Data")
    s.ensure_data_dirs()
    return s


def _old_database(s: Settings) -> None:
    """Two question groups as v0.2 stored them before Đề existed, plus one question never approved."""
    command.upgrade(alembic_config(s), BEFORE)
    conn = sqlite3.connect(s.db_path)
    conn.execute(
        "INSERT INTO teacher_profiles (id, display_name, settings_json, created_at)"
        " VALUES (1, 'GV', '{}', '2026-12-01 07:00:00')"
    )
    # Listed out of order on purpose: the set must follow the approval time, then the id.
    for qid, bank, minute in [
        ("m3", "Toán 12", 3),
        ("m1", "Toán 12", 1),
        ("l2", "Lý", 5),
        ("m2", "Toán 12", 2),
        ("l1", "Lý", 5),
    ]:
        stamp = f"2026-12-01 08:0{minute}:00"
        conn.execute(
            "INSERT INTO questions (id, bank_name, active_version_id, created_at) VALUES (?, ?, ?, ?)",
            (qid, bank, f"v-{qid}", stamp),
        )
        conn.execute(
            "INSERT INTO question_versions (id, question_id, version_number, content_blocks_json,"
            " options_json, provenance_json, approved_by, approved_at) VALUES (?, ?, 1, '[]', '[]', '{}', 1, ?)",
            (f"v-{qid}", qid, stamp),
        )
    conn.execute(
        "INSERT INTO questions (id, bank_name, active_version_id, created_at)"
        " VALUES ('orphan', 'Trống', NULL, '2026-12-01 09:00:00')"
    )
    conn.commit()
    conn.close()


def _sets(s: Settings) -> dict[str, list[tuple[int, str]]]:
    with sqlite3.connect(s.db_path) as conn:
        rows = conn.execute(
            "SELECT s.title, i.position, i.question_version_id FROM question_sets s"
            " JOIN question_set_items i ON i.question_set_id = s.id ORDER BY s.title, i.position"
        ).fetchall()
        titles = [r[0] for r in conn.execute("SELECT title FROM question_sets")]
    out: dict[str, list[tuple[int, str]]] = {t: [] for t in titles}
    for title, position, version_id in rows:
        out[title].append((position, version_id))
    return out


def test_old_groups_become_sets(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    _old_database(s)

    upgrade_to_head(s)

    assert _sets(s) == {
        "Toán 12": [(1, "v-m1"), (2, "v-m2"), (3, "v-m3")],
        "Lý": [(1, "v-l1"), (2, "v-l2")],
    }


def test_upgrade_cut_off_before_the_groups_moved(tmp_path: Path) -> None:
    """The tables can already exist, empty, with the old version recorded."""
    s = _settings(tmp_path)
    _old_database(s)
    upgrade_to_head(s)
    with sqlite3.connect(s.db_path) as conn:
        conn.execute("DELETE FROM question_set_items")
        conn.execute("DELETE FROM question_sets")
        conn.execute("UPDATE alembic_version SET version_num = ?", (BEFORE,))

    upgrade_to_head(s)

    assert {title: len(items) for title, items in _sets(s).items()} == {"Toán 12": 3, "Lý": 2}


def test_downgrade_keeps_questions(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    _old_database(s)

    def counts() -> list[int]:
        with sqlite3.connect(s.db_path) as conn:
            return [
                conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                for t in ("questions", "question_versions", "exams")
            ]

    before = counts()
    upgrade_to_head(s)
    command.downgrade(alembic_config(s), BEFORE)
    assert counts() == before == [6, 5, 0]
    upgrade_to_head(s)
    assert len(_sets(s)) == 2


def test_old_audit_chain_still_verifies(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    _v011_database(s)
    upgrade_to_head(s)
    with sqlite3.connect(s.db_path) as conn:
        assert conn.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0011_question_sets"
    _assert_evidence_intact(s)
