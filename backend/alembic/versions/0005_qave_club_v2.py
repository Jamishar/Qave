"""Add reward tiers, coupons, cycle spent, broadcast clicks, and auto-broadcast slots

Revision ID: 0005_qave_club_v2
Revises: 0004_broadcast_history
Create Date: 2026-12-08 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_qave_club_v2"
down_revision: str | None = "0004_broadcast_history"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("current_cycle_spent_uzs", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "transactions",
        sa.Column("amount_uzs", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "broadcasts",
        sa.Column("image_file_id", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "broadcasts",
        sa.Column("source_slot", sa.String(length=16), nullable=True),
    )
    op.add_column(
        "broadcasts",
        sa.Column("clicks_count", sa.Integer(), server_default="0", nullable=False),
    )

    op.create_table(
        "reward_tiers",
        sa.Column("tier", sa.Integer(), nullable=False),
        sa.Column("min_spent_uzs", sa.Integer(), server_default="0", nullable=False),
        sa.Column("title", sa.String(length=64), nullable=False),
        sa.Column("drinks_description", sa.Text(), server_default="", nullable=False),
        sa.PrimaryKeyConstraint("tier"),
    )

    op.execute(
        """
        INSERT INTO reward_tiers (tier, min_spent_uzs, title, drinks_description)
        VALUES
            (1, 0, 'Базовый', 'Эспрессо / Американо'),
            (2, 180000, 'Классика', 'Капучино / Латте / Флэт Уайт'),
            (3, 280000, 'Авторский', 'Раф / Айс-латте / Авторские напитки')
        """
    )

    op.create_table(
        "reward_coupons",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("tier", sa.Integer(), nullable=False),
        sa.Column("is_used", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tier"], ["reward_tiers.tier"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_reward_coupons_user_id"), "reward_coupons", ["user_id"], unique=False)

    op.create_table(
        "broadcast_clicks",
        sa.Column("broadcast_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column(
            "clicked_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["broadcast_id"], ["broadcasts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("broadcast_id", "user_id"),
    )

    op.create_table(
        "auto_broadcast_slots",
        sa.Column("slot_time", sa.String(length=5), nullable=False),
        sa.Column("text", sa.Text(), server_default="", nullable=False),
        sa.Column("image_file_id", sa.String(length=255), nullable=True),
        sa.Column("is_enabled", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_sent_date", sa.String(length=10), nullable=True),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("slot_time"),
    )

    op.execute(
        """
        INSERT INTO auto_broadcast_slots (slot_time, text, is_enabled)
        VALUES
            ('08:00', '', false),
            ('12:00', '', false),
            ('18:00', '', false)
        """
    )


def downgrade() -> None:
    op.drop_table("auto_broadcast_slots")
    op.drop_table("broadcast_clicks")
    op.drop_index(op.f("ix_reward_coupons_user_id"), table_name="reward_coupons")
    op.drop_table("reward_coupons")
    op.drop_table("reward_tiers")
    op.drop_column("broadcasts", "clicks_count")
    op.drop_column("broadcasts", "source_slot")
    op.drop_column("broadcasts", "image_file_id")
    op.drop_column("transactions", "amount_uzs")
    op.drop_column("users", "current_cycle_spent_uzs")
