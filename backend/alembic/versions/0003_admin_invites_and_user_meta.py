"""Add user profile metadata and role to invite_tokens

Revision ID: 0003_admin_invites_and_user_meta
Revises: 0002_add_last_reminder_at
Create Date: 2026-12-07 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_admin_invites_and_user_meta"
down_revision: str | None = "0002_add_last_reminder_at"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("first_name", sa.String(length=128), nullable=True))
    op.add_column("users", sa.Column("last_name", sa.String(length=128), nullable=True))
    op.add_column("users", sa.Column("username", sa.String(length=64), nullable=True))
    op.add_column(
        "users",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column(
        "invite_tokens",
        sa.Column(
            "role",
            sa.String(length=16),
            server_default="barista",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("invite_tokens", "role")
    op.drop_column("users", "created_at")
    op.drop_column("users", "username")
    op.drop_column("users", "last_name")
    op.drop_column("users", "first_name")
