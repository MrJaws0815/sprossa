"""REZ-021: Allergene je Zutat, Zutaten-Notiz, Vollstaendigkeits-Flag am Rezept

Vorher hatte nur das Rezept eine Allergenliste, die aus den Zutatennamen
abgeleitet wurde. Eigene Zutaten („E2E Retest Zauberpulver") galten damit
automatisch als allergenfrei und vegan — eine eigene Zutat wie „Omas
Nussmischung" waere unbemerkt durch den Allergiefilter gekommen.

Neu:
* `ingredients.allergens`       – kanonische Slugs (core/allergens.py)
* `ingredients.allergens_checked` – true nur bei gepflegten Katalogzutaten,
  bei eigenen Zutaten false, bis der Haushalt sie bestaetigt
* `ingredients.note`             – Klartext aus dem Katalognamen (REZ-011)
* `recipes.allergens_complete`   – false, sobald eine ungepruefte Zutat drin ist

Bestehende Katalogzutaten bekommen ihre Allergene aus dem Namen und gelten als
geprueft; bestehende eigene Zutaten bleiben bewusst „unbekannt".

Revision ID: e1f2a3b4c5d6
Revises: d0e1f2a3b4c5
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.core.allergens import erkenne_allergene

revision = "e1f2a3b4c5d6"
down_revision = "d0e1f2a3b4c5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ingredients", sa.Column("allergens", sa.JSON(), nullable=True))
    op.add_column(
        "ingredients",
        sa.Column("allergens_checked", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("ingredients", sa.Column("note", sa.String(255), nullable=True))
    op.add_column(
        "recipes",
        sa.Column("allergens_complete", sa.Boolean(), nullable=False, server_default=sa.true()),
    )

    bind = op.get_bind()
    import json

    # Katalogzutaten: Allergene aus dem Namen ableiten und als geprueft markieren.
    rows = bind.execute(
        sa.text("SELECT id, name FROM ingredients WHERE household_id IS NULL")
    ).fetchall()
    for id_, name in rows:
        bind.execute(
            sa.text(
                "UPDATE ingredients SET allergens = CAST(:a AS json), allergens_checked = true WHERE id = :i"
            ),
            {"a": json.dumps(erkenne_allergene([name or ""])), "i": id_},
        )

    # Eigene Zutaten: Status bleibt „unbekannt", Allergene leer.
    bind.execute(sa.text("UPDATE ingredients SET allergens = CAST('[]' AS json) WHERE allergens IS NULL"))
    bind.execute(sa.text("UPDATE ingredients SET allergens_checked = false WHERE household_id IS NOT NULL"))

    # Rezepte mit eigenen Zutaten sind nicht mehr als vollstaendig geprueft anzusehen.
    bind.execute(
        sa.text(
            """
            UPDATE recipes r SET allergens_complete = false
            WHERE EXISTS (
                SELECT 1 FROM recipe_ingredients ri
                JOIN ingredients i ON i.id = ri.ingredient_id
                WHERE ri.recipe_id = r.id AND i.allergens_checked = false
            )
            """
        )
    )


def downgrade() -> None:
    op.drop_column("recipes", "allergens_complete")
    op.drop_column("ingredients", "note")
    op.drop_column("ingredients", "allergens_checked")
    op.drop_column("ingredients", "allergens")
