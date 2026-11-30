"""S-01: Das Gericht eines konkreten Tages ermitteln.

Die Zuordnung laeuft ueber `meal_slots.date` - nicht ueber den Wochentagsnamen.
Ueberschneiden sich zwei Monatsplaene (der Dezemberplan beginnt z.B. am 30.11.,
der Novemberplan laeuft noch bis 6.12.), gewinnt der neuere Plan: sortiert nach
(Jahr, Monat) absteigend, dann Wochennummer absteigend. So liefert jeder Tag
genau ein Gericht - identisch in Dashboard, Plan und Einkaufsliste.
"""
from datetime import date
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.database import MealSlot, MonthlyPlan, WeeklyPlan


async def find_slot_for_date(
    db: AsyncSession,
    household_ids: list[UUID],
    ziel: date,
) -> Optional[MealSlot]:
    """Gibt den MealSlot fuer `ziel` zurueck (oder None, wenn keiner existiert)."""
    if not household_ids:
        return None
    stmt = (
        select(MealSlot)
        .join(WeeklyPlan, WeeklyPlan.id == MealSlot.weekly_plan_id)
        .join(MonthlyPlan, MonthlyPlan.id == WeeklyPlan.monthly_plan_id)
        .where(
            MonthlyPlan.household_id.in_(household_ids),
            MealSlot.date == ziel,
        )
        .options(selectinload(MealSlot.recipe))
        .order_by(
            MonthlyPlan.year.desc(),
            MonthlyPlan.month.desc(),
            WeeklyPlan.week_number.desc(),
        )
        .limit(1)
    )
    return (await db.execute(stmt)).scalar_one_or_none()
