"""AP-09: quality_hints (redaktionelle Qualitätshinweise zur Einkaufsliste).

Revision ID: b9c0d1e2f3a4
Revises: a8b9c0d1e2f3
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision: str = "b9c0d1e2f3a4"
down_revision: Union[str, Sequence[str], None] = "a8b9c0d1e2f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "quality_hints",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        # 'ingredient' = match_value ist ein Zutatenname (klein), 'gang' = Gang-Label
        sa.Column("match_type", sa.String(length=20), nullable=False),
        sa.Column("match_value", sa.String(length=120), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("source_name", sa.String(length=120), nullable=False),
        sa.Column("source_url", sa.String(length=300), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("match_type", "match_value", name="uq_quality_hints_match"),
    )
    op.create_index("ix_quality_hints_match_type", "quality_hints", ["match_type"])


def downgrade() -> None:
    op.drop_index("ix_quality_hints_match_type", table_name="quality_hints")
    op.drop_table("quality_hints")
