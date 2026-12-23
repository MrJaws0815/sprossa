"""F4/BUG-11: Zustandssicherung vor einem Tausch (swap_history.before_state)

Der Nutzertest 23.12. zeigte: „Original wiederherstellen" nach einem Reload
setzte ein beliebiges Gericht ein, weil das Originalgericht nur im Browser-
Speicher lag. Und ein Tausch am Kochtag halbierte die Portionen, ohne dass
"Rueckgaengig" das Paar (Kochtag + Restetag) wiederherstellen konnte.

`before_state` haelt die betroffenen Slots (der getauschte Slot und seine
Paar-Partner) mit Rezept, is_repeat und Multiplikator fest. Damit kann ein
Undo den Zustand exakt zuruecksetzen - auch Tage spaeter.

Revision ID: b8c9d0e1f2a3
Revises: a7b8c9d0e1f2
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "b8c9d0e1f2a3"
down_revision = "a7b8c9d0e1f2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("swap_history", sa.Column("before_state", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("swap_history", "before_state")
