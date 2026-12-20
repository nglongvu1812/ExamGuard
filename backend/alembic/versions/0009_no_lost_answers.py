"""Late answers, exam archiving and interruption tracking (add-only).

Revision ID: 0009_no_lost_answers
Revises: 0008_student_invite_plaintext_code
Create Date: 2026-12-20 23:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_no_lost_answers"
down_revision: str | Sequence[str] | None = "0008_student_invite_plaintext_code"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EXAM_COLUMNS = ("archived_at", "last_alive_at", "interrupted_from", "interrupted_at")


def upgrade() -> None:
    # SQLite keeps each step at once, so after a power cut some of them may already be done.
    existing = sa.inspect(op.get_bind())
    exam_columns = {column["name"] for column in existing.get_columns("exams")}
    for name in EXAM_COLUMNS:
        if name not in exam_columns:
            op.add_column("exams", sa.Column(name, sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "late_answers",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("exam_id", sa.String(length=36), sa.ForeignKey("exams.id"), nullable=False),
        sa.Column("attempt_id", sa.String(length=36), sa.ForeignKey("attempts.id"), nullable=False),
        sa.Column(
            "question_version_id",
            sa.String(length=36),
            sa.ForeignKey("question_versions.id"),
            nullable=False,
        ),
        sa.Column("selected_option_ids_json", sa.Text(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=100), nullable=False),
        sa.Column("client_timestamp", sa.String(length=64), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.String(length=32), nullable=False),
        sa.Column("decision", sa.String(length=16), nullable=False),
        sa.Column("decided_by", sa.Integer(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_reason", sa.String(length=300), nullable=True),
        sa.UniqueConstraint("attempt_id", "idempotency_key", name="uq_late_attempt_idempotency"),
        if_not_exists=True,
    )
    for column in ("exam_id", "attempt_id", "question_version_id"):
        op.create_index(f"ix_late_answers_{column}", "late_answers", [column], if_not_exists=True)


def downgrade() -> None:
    op.drop_table("late_answers")
    for name in reversed(EXAM_COLUMNS):
        op.drop_column("exams", name)
