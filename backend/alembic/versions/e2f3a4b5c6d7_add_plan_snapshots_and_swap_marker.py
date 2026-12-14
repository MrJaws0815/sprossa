"""plan_snapshots + meal_slots.manually_swapped_at (SPR-045)

Undo-Fenster für "Neu planen": Der Planstand vor jeder Neuplanung wird 24 h
als JSON gesichert und ist per POST /plans/{id}/restore wiederherstellbar.
`meal_slots.manually_swapped_at` markiert manuell getauschte Slots, damit
`keep_swaps=true` sie nach einer Neuplanung zurückholen kann.

Revision ID: e2f3a4b5c6d7
Revises: c3d4e5f6a7b8
Create Date: 2026-12-14
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e2f3a4b5c6d7"
down_revision: Union[str, Sequence[str], None] = "c3d4e5f6a7b8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "meal_slots",
        sa.Column("manually_swapped_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "plan_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "household_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("households.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "monthly_plan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("monthly_plans.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.String(length=40), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=False),
    )
    op.create_index(
        "ix_plan_snapshots_household_id", "plan_snapshots", ["household_id"]
    )
    op.create_index(
        "ix_plan_snapshots_monthly_plan_id", "plan_snapshots", ["monthly_plan_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_plan_snapshots_monthly_plan_id", table_name="plan_snapshots")
    op.drop_index("ix_plan_snapshots_household_id", table_name="plan_snapshots")
    op.drop_table("plan_snapshots")
    op.drop_column("meal_slots", "manually_swapped_at")
