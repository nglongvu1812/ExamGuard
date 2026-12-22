"""Question sets ("Đề"): ordered lists of approved questions; old question groups move into them.

Revision ID: 0011_question_sets
Revises: 0010_join_by_name
Create Date: 2026-12-22 22:00:00
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_question_sets"
down_revision: str | Sequence[str] | None = "0010_join_by_name"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # SQLite keeps each step at once, so after a power cut some of them may already be done.
    bind = op.get_bind()
    if "question_set_id" not in {column["name"] for column in sa.inspect(bind).get_columns("exams")}:
        op.add_column("exams", sa.Column("question_set_id", sa.String(length=36), nullable=True))
    op.create_table(
        "question_sets",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column(
            "import_job_id",
            sa.String(length=36),
            sa.ForeignKey("import_jobs.id"),
            nullable=True,
            unique=True,
        ),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        if_not_exists=True,
    )
    op.create_table(
        "question_set_items",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "question_set_id", sa.String(length=36), sa.ForeignKey("question_sets.id"), nullable=False
        ),
        sa.Column(
            "question_version_id",
            sa.String(length=36),
            sa.ForeignKey("question_versions.id"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("part", sa.String(length=8), nullable=False),
        sa.Column("points", sa.Float(), nullable=False),
        sa.UniqueConstraint("question_set_id", "question_version_id", name="uq_set_question"),
        if_not_exists=True,
    )
    for column in ("question_set_id", "question_version_id"):
        op.create_index(
            f"ix_question_set_items_{column}", "question_set_items", [column], if_not_exists=True
        )
    _move_groups(bind)


def _move_groups(bind: sa.Connection) -> None:
    """Each old group name becomes one set, in the order its questions were approved."""
    if bind.execute(sa.text("SELECT COUNT(*) FROM question_sets")).scalar():
        return  # already moved: these inserts are kept or lost together
    rows = bind.execute(
        sa.text(
            "SELECT q.bank_name, q.active_version_id, q.created_at FROM questions q"
            " JOIN question_versions v ON v.id = q.active_version_id ORDER BY q.created_at, q.id"
        )
    ).all()
    sets: dict[str, tuple[str, int]] = {}
    for title, version_id, created_at in rows:
        if title not in sets:
            sets[title] = (str(uuid.uuid4()), 0)
            bind.execute(
                sa.text("INSERT INTO question_sets (id, title, created_at) VALUES (:id, :title, :at)"),
                {"id": sets[title][0], "title": title, "at": created_at},
            )
        set_id, last = sets[title]
        sets[title] = (set_id, last + 1)
        bind.execute(
            sa.text(
                "INSERT INTO question_set_items"
                " (id, question_set_id, question_version_id, position, part, points)"
                " VALUES (:id, :set_id, :version_id, :position, 'I', 1.0)"
            ),
            {
                "id": str(uuid.uuid4()),
                "set_id": set_id,
                "version_id": version_id,
                "position": last + 1,
            },
        )


def downgrade() -> None:
    op.drop_table("question_set_items")
    op.drop_table("question_sets")
    op.drop_column("exams", "question_set_id")
