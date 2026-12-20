"""The only place that creates or upgrades the database schema."""

from __future__ import annotations

import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from app.core.config import Settings
from app.db.session import backup_sqlite_file
from sqlalchemy import create_engine, inspect, text


def _script_location() -> Path:
    bundle = getattr(sys, "_MEIPASS", None)
    if isinstance(bundle, str):
        return Path(bundle) / "alembic"
    return Path(__file__).resolve().parents[2] / "alembic"


def alembic_config(settings: Settings) -> Config:
    # No .ini file: reading it would replace the app's logging setup.
    cfg = Config()
    cfg.set_main_option("script_location", str(_script_location()))
    cfg.set_main_option("sqlalchemy.url", settings.database_url)
    return cfg


def _current_revision(settings: Settings) -> str | None:
    """None for a missing or empty database; raises when tables exist without a recorded version."""
    if not settings.db_path.exists():
        return None
    engine = create_engine(settings.database_url)
    try:
        with engine.connect() as conn:
            tables = inspect(conn).get_table_names()
            if "alembic_version" in tables:
                revision = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
                if revision is not None:
                    return str(revision)
            if set(tables) - {"alembic_version"}:
                raise RuntimeError(
                    "Cơ sở dữ liệu không có thông tin phiên bản nên không thể nâng cấp an toàn. "
                    "Dữ liệu chưa bị thay đổi."
                )
            return None
    finally:
        engine.dispose()


def upgrade_to_head(settings: Settings) -> Path | None:
    """Upgrade to the newest schema. Returns the backup taken first, or None when there was nothing to back up."""
    settings.ensure_data_dirs()
    cfg = alembic_config(settings)
    current = _current_revision(settings)
    if current == ScriptDirectory.from_config(cfg).get_current_head():
        return None
    backup = None
    if current is not None:
        backup = backup_sqlite_file(settings.db_path, settings.backups_dir, label="pre_migrate")
    command.upgrade(cfg, "head")
    return backup
