"""F1: paused_checks auf grocery_lists

Beim Ueberspringen eines Gerichts verschwinden Artikel aus der Woche. Waren
sie schon abgehakt (gekauft), merken wir uns den Namen, damit das
Rueckgaengigmachen den Haken wieder setzen kann.

Revision ID: e8f9a0b1c2d3
Revises: d7e8f9a0b1c2
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "e8f9a0b1c2d3"
down_revision = "d7e8f9a0b1c2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("grocery_lists", sa.Column("paused_checks", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("grocery_lists", "paused_checks")
