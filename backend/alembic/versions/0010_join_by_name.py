"""Join by name: review flags on attempts; plaintext invite codes wiped (add-only schema).

Revision ID: 0010_join_by_name
Revises: 0009_no_lost_answers
Create Date: 2026-12-21 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_join_by_name"
down_revision: str | Sequence[str] | None = "0009_no_lost_answers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # SQLite keeps each step at once, so after a power cut the column may already be there.
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("attempts")}
    if "join_flags" not in columns:
        op.add_column("attempts", sa.Column("join_flags", sa.JSON(), nullable=False, server_default="[]"))
    # Codes are no longer used to join; upgrade_to_head has already backed up the database.
    op.execute("UPDATE student_invites SET invite_code = NULL")


def downgrade() -> None:
    # The wiped codes are not restored: they only live in the pre-upgrade backup.
    with op.batch_alter_table("attempts") as batch:
        batch.drop_column("join_flags")
