"""AP-08: share_slug auf grocery_lists (Bring!-/Link-Freigabe einer Liste).

Revision ID: a8b9c0d1e2f3
Revises: f3a4b5c6d7e8
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "a8b9c0d1e2f3"
down_revision: Union[str, Sequence[str], None] = "f3a4b5c6d7e8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "grocery_lists",
        sa.Column("share_slug", sa.String(length=64), nullable=True),
    )
    op.create_unique_constraint("uq_grocery_lists_share_slug", "grocery_lists", ["share_slug"])


def downgrade() -> None:
    op.drop_constraint("uq_grocery_lists_share_slug", "grocery_lists", type_="unique")
    op.drop_column("grocery_lists", "share_slug")
