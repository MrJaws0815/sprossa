"""feedback board: items + votes

Neue Tabellen fuer das oeffentliche Feedback-Board (Kanban mit Up-/Downvotes).

Revision ID: f1b2c3d4e5f6
Revises: a7b1c2d3e4f5
Create Date: 2026-12-01 12:10:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "f1b2c3d4e5f6"
down_revision: Union[str, None] = "a7b1c2d3e4f5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "feedback_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("type", sa.String(length=20), nullable=False, server_default="idee"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="waitlist"),
        sa.Column("author_name", sa.String(length=120), nullable=True),
        sa.Column("author_email", sa.String(length=255), nullable=True),
        sa.Column("ip_hash", sa.String(length=64), nullable=True),
        sa.Column("votes_up", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("votes_down", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_feedback_items_created_at", "feedback_items", ["created_at"])
    op.create_index("ix_feedback_items_type", "feedback_items", ["type"])
    op.create_index("ix_feedback_items_status", "feedback_items", ["status"])
    op.create_index("ix_feedback_items_ip_hash", "feedback_items", ["ip_hash"])

    op.create_table(
        "feedback_votes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "item_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("feedback_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("voter_hash", sa.String(length=64), nullable=False),
        sa.Column("direction", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("item_id", "voter_hash", name="uq_feedback_vote_item_voter"),
    )
    op.create_index("ix_feedback_votes_item_id", "feedback_votes", ["item_id"])
    op.create_index("ix_feedback_votes_voter_hash", "feedback_votes", ["voter_hash"])


def downgrade() -> None:
    op.drop_index("ix_feedback_votes_voter_hash", table_name="feedback_votes")
    op.drop_index("ix_feedback_votes_item_id", table_name="feedback_votes")
    op.drop_table("feedback_votes")
    op.drop_index("ix_feedback_items_ip_hash", table_name="feedback_items")
    op.drop_index("ix_feedback_items_status", table_name="feedback_items")
    op.drop_index("ix_feedback_items_type", table_name="feedback_items")
    op.drop_index("ix_feedback_items_created_at", table_name="feedback_items")
    op.drop_table("feedback_items")