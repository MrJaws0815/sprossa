"""add date to meal_slots

S-01: Jeder MealSlot bekommt sein konkretes Kalenderdatum. Vorher war nur der
Wochentag (day_of_week) bekannt; das Dashboard verglich deshalb Wochentags-
NAMEN ("Montag") und zeigte an Monatsgrenzen das falsche Gericht. Mit dem
Datum gehoert jeder Tag genau einem Slot, und die Zuordnung in Dashboard,
Plan und Einkaufsliste laeuft ueber das Datum.

Revision ID: a7b1c2d3e4f5
Revises: f6a7b8c9d0e1
Create Date: 2026-11-30 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'a7b1c2d3e4f5'
down_revision: Union[str, None] = 'c1d2e3f4a5b6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'meal_slots',
        sa.Column('date', sa.Date(), nullable=True),
    )
    op.create_index('ix_meal_slots_date', 'meal_slots', ['date'])

    # S-01: Bestandsdaten korrigieren.
    # 1) Wochen-Start auf den Montag der Woche ausrichten. Aeltere Plaene
    #    starteten am Monatsersten (z.B. Dienstag 01.12.), wodurch Wochentag
    #    und Datum auseinanderliefen.
    op.execute(
        """
        UPDATE weekly_plans wp
        SET start_date = (
            make_date(mp.year, mp.month, 1)
            - (EXTRACT(ISODOW FROM make_date(mp.year, mp.month, 1))::int - 1)
            + (wp.week_number - 1) * 7
        )
        FROM monthly_plans mp
        WHERE mp.id = wp.monthly_plan_id
        """
    )
    # 2) Jedem Slot sein konkretes Datum geben (Wochenstart + Wochentag-Offset).
    op.execute(
        """
        UPDATE meal_slots ms
        SET date = wp.start_date + (ms.day_of_week - 1)
        FROM weekly_plans wp
        WHERE wp.id = ms.weekly_plan_id
          AND wp.start_date IS NOT NULL
        """
    )


def downgrade() -> None:
    op.drop_index('ix_meal_slots_date', table_name='meal_slots')
    op.drop_column('meal_slots', 'date')
