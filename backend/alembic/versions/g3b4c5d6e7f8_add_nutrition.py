"""F3: Naehrwerte je Zutat und je Rezept

Zwei Tabellen, weil zwei Rhythmen:

* `ingredient_nutrition` — gepflegte Werte je Zutat (pro 100 g), Herkunft und
  Trefferqualitaet. Wird selten geschrieben (Datenlauf), oft gelesen.
* `recipe_nutrition` — Cache der Rezeptwerte pro Portion. Wird bei jeder
  Rezepterstellung/-aenderung neu berechnet, nicht in der Anzeige.

`grams_per_unit` (JSON) haelt die Umrechnung, die die Einkaufsliste schon
probt: die Kuechenmasse je Stueck, je Essloeffel, je Teeloeffel, je Bund.
Beispiel: `{"EL": 13.5, "Stück": 80}` fuer Zwiebeln.

`coverage` sagt, wie viel des Rezepts belegt ist (“85 % der Zutaten”). Ist der
Wert niedrig, zeigt die Anzeige “Schaetzung” statt einer Zahl.

Revision ID: g3b4c5d6e7f8
Revises: f2a3b4c5d6e7
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "g3b4c5d6e7f8"
down_revision = "f2a3b4c5d6e7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ingredient_nutrition",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
        sa.Column("ingredient_id", sa.UUID(as_uuid=True), nullable=False, index=True),
        # Werte je 100 g.
        sa.Column("kcal_100g", sa.Float(), nullable=True),
        sa.Column("protein_100g", sa.Float(), nullable=True),
        sa.Column("carbs_100g", sa.Float(), nullable=True),
        sa.Column("fat_100g", sa.Float(), nullable=True),
        sa.Column("fiber_100g", sa.Float(), nullable=True),
        sa.Column("sugar_100g", sa.Float(), nullable=True),
        sa.Column("sodium_mg_100g", sa.Float(), nullable=True),
        # Kuechenmasse je Einheit, z. B. {"EL": 13.5, "Stueck": 80, "Bund": 60}
        sa.Column("grams_per_unit", sa.JSON(), nullable=True),
        sa.Column("specific_gravity", sa.Float(), nullable=True),
        # Herkunft: nachpruefbar statt “irgendwoher”.
        sa.Column("source", sa.String(120), nullable=True),
        sa.Column("source_url", sa.String(400), nullable=True),
        sa.Column("matched_name", sa.String(200), nullable=True),
        sa.Column("confidence", sa.String(20), nullable=False, server_default="estimated"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("ingredient_id", name="uq_ingredient_nutrition_ingredient"),
        sa.ForeignKeyConstraint(["ingredient_id"], ["ingredients.id"], ondelete="CASCADE"),
    )

    op.create_table(
        "recipe_nutrition",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
        sa.Column("recipe_id", sa.UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("kcal_per_serving", sa.Float(), nullable=True),
        sa.Column("protein_per_serving", sa.Float(), nullable=True),
        sa.Column("carbs_per_serving", sa.Float(), nullable=True),
        sa.Column("fat_per_serving", sa.Float(), nullable=True),
        # 0..1 — Anteil der Zutaten mit belastbaren Werten (Mengengewicht).
        sa.Column("coverage", sa.Float(), nullable=True),
        sa.Column("is_estimate", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("recipe_id", name="uq_recipe_nutrition_recipe"),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipes.id"], ondelete="CASCADE"),
    )


def downgrade() -> None:
    op.drop_table("recipe_nutrition")
    op.drop_table("ingredient_nutrition")
