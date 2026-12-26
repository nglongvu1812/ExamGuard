"""True or false questions and short answers: the kind of an approved question (add-only schema).

Revision ID: 0012_question_types
Revises: 0011_question_sets
Create Date: 2026-12-26 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_question_types"
down_revision: str | Sequence[str] | None = "0011_question_sets"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # SQLite keeps each step at once, so after a power cut the column may already be there.
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("question_versions")}
    if "question_type" not in columns:
        op.add_column(
            "question_versions",
            sa.Column("question_type", sa.String(length=32), nullable=False, server_default="single_choice"),
        )


def downgrade() -> None:
    with op.batch_alter_table("question_versions") as batch:
        batch.drop_column("question_type")
