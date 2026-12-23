"""F4: Tabelle recipe_favorite

Favoriten sind haushaltsweit und von der Bewertung (recipe_rating) getrennt.

Revision ID: a7b8c9d0e1f2
Revises: f1b2c3d4e5a6
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "a7b8c9d0e1f2"
down_revision = "f1b2c3d4e5a6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "recipe_favorite",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("household_id", sa.UUID(), sa.ForeignKey("households.id"), nullable=False),
        sa.Column("recipe_id", sa.UUID(), sa.ForeignKey("recipes.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("household_id", "recipe_id", name="uq_favorite_household_recipe"),
    )
    op.create_index("ix_recipe_favorite_household_id", "recipe_favorite", ["household_id"])
    op.create_index("ix_recipe_favorite_recipe_id", "recipe_favorite", ["recipe_id"])


def downgrade() -> None:
    op.drop_index("ix_recipe_favorite_recipe_id", table_name="recipe_favorite")
    op.drop_index("ix_recipe_favorite_household_id", table_name="recipe_favorite")
    op.drop_table("recipe_favorite")
