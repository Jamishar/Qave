"""Add shift_state table for manual shift open/close control.

Revision ID: 0007_shift_control
Revises: 0006_tier4_quarterly_reset
Create Date: 2026-12-18 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_shift_control"
down_revision: str | None = "0006_tier4_quarterly_reset"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "shift_state",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("is_open", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.execute("INSERT INTO shift_state (id, is_open) VALUES (1, true)")


def downgrade() -> None:
    op.drop_table("shift_state")
