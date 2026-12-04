"""grocery_items.unit auf 60 Zeichen erweitern.

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-12-01

Seit die Einkaufsliste Einheiten-Varianten zu einer Zeile zusammenfasst
("250 g + 3 Stück", "375 ml + 1,5 EL") kann der Einheitentext deutlich länger
werden als die bisherigen 20 Zeichen. Ohne diese Erweiterung scheitert die
Plan-Generierung mit "value too long for type character varying(20)" (500).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c3d4e5f6a7b8"
down_revision: Union[str, Sequence[str], None] = "b2c3d4e5f6a7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "grocery_items",
        "unit",
        existing_type=sa.String(length=20),
        type_=sa.String(length=60),
        existing_nullable=False,
    )


def downgrade() -> None:
    # Lange kombinierte Einheiten würden beim Zurückdrehen abgeschnitten -
    # deshalb vorher auf den alten Maximalwert kürzen.
    op.execute("UPDATE grocery_items SET unit = left(unit, 20) WHERE length(unit) > 20")
    op.alter_column(
        "grocery_items",
        "unit",
        existing_type=sa.String(length=60),
        type_=sa.String(length=20),
        existing_nullable=False,
    )
