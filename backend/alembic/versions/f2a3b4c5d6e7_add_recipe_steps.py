"""REZ-018: Schritte als Liste am Rezept

`instructions` war ein Rohtext; Kochmodus und Timer-Erkennung mussten ihn bei
jeder Anzeige neu interpretieren. Neu steht die Zubereitung zusaetzlich als

    [{"index": 1, "text": "Zwiebeln anbraten.", "timer_minutes": null}, …]

in `recipes.steps`. Der Rohtext bleibt unveraendert (eine Zeile pro Schritt),
damit Suche, Exporte und alte Clients weiter funktionieren.

Revision ID: f2a3b4c5d6e7
Revises: e1f2a3b4c5d6
"""
from __future__ import annotations

import json

import sqlalchemy as sa
from alembic import op

revision = "f2a3b4c5d6e7"
down_revision = "e1f2a3b4c5d6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("recipes", sa.Column("steps", sa.JSON(), nullable=True))

    # Bestehende Rezepte einmalig aus dem Rohtext ableiten, damit Kochmodus und
    # Timer sofort strukturierte Daten haben.
    from app.services.schritte import zerlege_schritte

    bind = op.get_bind()
    zeilen = bind.execute(
        sa.text("SELECT id, instructions FROM recipes WHERE instructions IS NOT NULL")
    ).fetchall()
    for id_, instructions in zeilen:
        schritte = zerlege_schritte(instructions)
        if not schritte:
            continue
        bind.execute(
            sa.text("UPDATE recipes SET steps = CAST(:s AS json) WHERE id = :i"),
            {"s": json.dumps(schritte), "i": id_},
        )


def downgrade() -> None:
    op.drop_column("recipes", "steps")
