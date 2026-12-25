"""REZ-001: Zutaten gehoeren einem Haushalt (oder dem Katalog)

Bisher war `ingredients.name` global eindeutig. Eine Zutat, die ein Haushalt
im Wizard neu anlegt („E2E Testgewürz Zauberpulver"), waere damit fuer alle
sichtbar geworden — und zwei Haushalte haetten denselben Namen nicht anlegen
koennen.

Neu:
* `household_id` NULL  = Katalogzutat (von uns gepflegt, fuer alle sichtbar)
* `household_id` gesetzt = eigene Zutat, nur im eigenen Haushalt sichtbar

Die globale Eindeutigkeit wird durch zwei partielle Indizes ersetzt:
Katalognamen bleiben eindeutig, eigene Namen sind je Haushalt eindeutig.

Revision ID: d0e1f2a3b4c5
Revises: c9d0e1f2a3b4
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "d0e1f2a3b4c5"
down_revision = "c9d0e1f2a3b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ingredients", sa.Column("household_id", sa.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_ingredients_household",
        "ingredients",
        "households",
        ["household_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_constraint("ingredients_name_key", "ingredients", type_="unique")
    op.create_index(
        "uq_ingredients_catalog_name",
        "ingredients",
        ["name"],
        unique=True,
        postgresql_where=sa.text("household_id IS NULL"),
    )
    op.create_index(
        "uq_ingredients_household_name",
        "ingredients",
        ["household_id", "name"],
        unique=True,
        postgresql_where=sa.text("household_id IS NOT NULL"),
    )
    op.create_index("ix_ingredients_household", "ingredients", ["household_id"])


def downgrade() -> None:
    op.drop_index("ix_ingredients_household", table_name="ingredients")
    op.drop_index("uq_ingredients_household_name", table_name="ingredients")
    op.drop_index("uq_ingredients_catalog_name", table_name="ingredients")
    op.drop_constraint("fk_ingredients_household", "ingredients", type_="foreignkey")
    # Eigene Zutaten gehen beim Rueckbau verloren (Katalog bleibt).
    op.execute("DELETE FROM ingredients WHERE household_id IS NOT NULL")
    op.drop_column("ingredients", "household_id")
    op.create_unique_constraint("ingredients_name_key", "ingredients", ["name"])
