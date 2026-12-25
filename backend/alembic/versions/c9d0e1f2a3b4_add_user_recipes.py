"""F2: Eigene Rezepte – Herkunft, Urheber und Bildquelle

F2 erlaubt Haushalten, eigene Rezepte mit Foto anzulegen. Dafuer braucht die
Tabelle `recipes` drei Angaben, die bisher fehlten:

* `created_by`      – welcher Nutzer das Rezept angelegt hat (nullable, weil
                      Katalogrezepte keinen Urheber haben)
* `is_user_created` – Filterflag: eigene Rezepte duerfen nur im eigenen
                      Haushalt erscheinen und nicht in den Katalog-Workflows
* `image_source`    – `catalog` = von uns erzeugt/geliefert, `household` =
                      selbst hochgeladen, NULL = kein Bild. Damit laesst sich
                      ein eigenes Foto spaeter gezielt ersetzen, ohne die
                      Rezepte anzufassen.

Alle Spalten sind additiv und nullable bzw. mit Server-Default versehen,
bestehende 512 Katalogrezepte bleiben unveraendert.

Revision ID: c9d0e1f2a3b4
Revises: b8c9d0e1f2a3
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "c9d0e1f2a3b4"
down_revision = "b8c9d0e1f2a3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("recipes", sa.Column("created_by", sa.UUID(as_uuid=True), nullable=True))
    op.add_column(
        "recipes",
        sa.Column("is_user_created", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("recipes", sa.Column("image_source", sa.String(length=20), nullable=True))
    op.create_foreign_key(
        "fk_recipes_created_by_users",
        "recipes",
        "users",
        ["created_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_recipes_household_user_created", "recipes", ["household_id", "is_user_created"])
    # Katalogrezepte haben bereits ein Bild: als geliefert markieren.
    op.execute("UPDATE recipes SET image_source = 'catalog' WHERE image_url IS NOT NULL")


def downgrade() -> None:
    op.drop_index("ix_recipes_household_user_created", table_name="recipes")
    op.drop_constraint("fk_recipes_created_by_users", "recipes", type_="foreignkey")
    op.drop_column("recipes", "image_source")
    op.drop_column("recipes", "is_user_created")
    op.drop_column("recipes", "created_by")
