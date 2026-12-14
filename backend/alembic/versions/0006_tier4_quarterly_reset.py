"""Add spent_quarter_key to users and seed tier 4 in reward_tiers

Revision ID: 0006_tier4_quarterly_reset
Revises: 0005_qave_club_v2
Create Date: 2026-12-14 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_tier4_quarterly_reset"
down_revision: str | None = "0005_qave_club_v2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("spent_quarter_key", sa.String(length=10), nullable=True),
    )

    op.execute(
        """
        INSERT INTO reward_tiers (tier, min_spent_uzs, title, drinks_description)
        VALUES (4, 500000, 'Премиум', 'Любой напиток из меню + сезонный спешл')
        ON CONFLICT (tier) DO NOTHING
        """
    )


def downgrade() -> None:
    op.drop_column("users", "spent_quarter_key")
