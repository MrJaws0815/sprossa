"""F1/BUG-1: skip_source_slot_id auf meal_slots

Ein uebersprungener Kochtag nimmt seinen Restetag mit (sonst bleibt ein
"Reste von Mittwoch" ohne Zutaten stehen). Die Spalte merkt sich, wer den
Restetag mitgenommen hat, damit "Doch kochen" genau diesen Tag zurueckholt.

Revision ID: f1b2c3d4e5a6
Revises: e8f9a0b1c2d3
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "f1b2c3d4e5a6"
down_revision = "e8f9a0b1c2d3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("meal_slots", sa.Column("skip_source_slot_id", sa.UUID(), nullable=True))


def downgrade() -> None:
    op.drop_column("meal_slots", "skip_source_slot_id")
