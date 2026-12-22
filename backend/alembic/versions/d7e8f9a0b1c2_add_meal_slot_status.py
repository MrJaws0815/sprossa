"""meal_slots: Status (uebersprungen) + Zeitstempel

Revision ID: d7e8f9a0b1c2
Revises: a4b5c6d7e8f9
Create Date: 2026-12-22

F1: Ein Gericht kann uebersprungen werden ("heute kochen wir selbst").
Der Slot bleibt bestehen (Nachvollziehbarkeit, Rueckgaengig), faellt aber aus
der Einkaufsliste heraus. Default 'planned' haelt alle Bestandsdaten gueltig.
"""
from alembic import op
import sqlalchemy as sa

revision = "d7e8f9a0b1c2"
down_revision = "a4b5c6d7e8f9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "meal_slots",
        sa.Column("status", sa.String(length=20), nullable=False, server_default="planned"),
    )
    op.add_column(
        "meal_slots",
        sa.Column("skipped_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_check_constraint(
        "ck_meal_slots_status", "meal_slots", "status in ('planned', 'skipped')"
    )


def downgrade() -> None:
    op.drop_constraint("ck_meal_slots_status", "meal_slots", type_="check")
    op.drop_column("meal_slots", "skipped_at")
    op.drop_column("meal_slots", "status")
