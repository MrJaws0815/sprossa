"""SPR-050: persistierter Tausch-Verlauf.

Revision ID: a4b5c6d7e8f9
Revises: d1e2f3a4b5c6
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision: str = "a4b5c6d7e8f9"
down_revision: Union[str, Sequence[str], None] = "d1e2f3a4b5c6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "swap_history",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("plan_id", UUID(as_uuid=True), nullable=False),
        sa.Column("slot_id", UUID(as_uuid=True), nullable=False),
        sa.Column("from_recipe_id", UUID(as_uuid=True), nullable=True),
        sa.Column("to_recipe_id", UUID(as_uuid=True), nullable=False),
        sa.Column("actor_id", UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["plan_id"], ["monthly_plans.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_swap_history_plan_id", "swap_history", ["plan_id"])
    op.create_index("ix_swap_history_created_at", "swap_history", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_swap_history_created_at", table_name="swap_history")
    op.drop_index("ix_swap_history_plan_id", table_name="swap_history")
    op.drop_table("swap_history")
