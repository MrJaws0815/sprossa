"""F1: Gericht ueberspringen ("heute kochen wir selbst").

Ein Slot bekommt den Status `skipped`; die Einkaufsliste der Woche wird
inkrementell nachgezogen (derselbe Weg wie beim Tausch, SPR-035/SPR-036):
Haken unbetroffener Artikel bleiben stehen, Mengen sinken, wegfallende
Artikel verschwinden.

Warum der Slot bestehen bleibt: Rueckgaengig muss ohne Datenverlust moeglich
sein, und im Plan soll sichtbar bleiben, dass fuer diesen Tag etwas geplant
war (sonst wirkt die Woche wie eine Luecke).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ownership import require_plan_owner
from app.models.database import (
    GroceryItem,
    GroceryList,
    Ingredient,
    MealSlot,
    Recipe,
    WeeklyPlan,
)
from app.repositories.plan import MonthlyPlanRepository, WeeklyPlanRepository
from app.services.grocery_engine import iso_year_week, sync_grocery_list_for_week

STATUS_PLANNED = "planned"
STATUS_SKIPPED = "skipped"


def _slot_payload(slot: MealSlot, recipe: Optional[Recipe] = None) -> dict:
    return {
        "id": str(slot.id),
        "day_of_week": slot.day_of_week,
        "date": slot.date.isoformat() if slot.date else None,
        "meal_type": slot.meal_type,
        "recipe_id": str(slot.recipe_id),
        "recipe_title": recipe.title if recipe else None,
        "servings_multiplier": slot.servings_multiplier,
        "is_repeat": slot.is_repeat,
        "status": getattr(slot, "status", STATUS_PLANNED),
        "skipped_at": slot.skipped_at.isoformat() if getattr(slot, "skipped_at", None) else None,
    }


async def _lade_slot(db: AsyncSession, plan_id: UUID, slot_id: UUID) -> tuple[MealSlot, WeeklyPlan]:
    slot = (
        await db.execute(select(MealSlot).where(MealSlot.id == slot_id))
    ).scalar_one_or_none()
    if slot is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Slot nicht gefunden.")
    weekly = (
        await db.execute(select(WeeklyPlan).where(WeeklyPlan.id == slot.weekly_plan_id))
    ).scalar_one_or_none()
    if weekly is None or weekly.monthly_plan_id != plan_id:
        # Slot gehoert nicht zu diesem Plan - keine Auskunft ueber fremde Plaene.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Slot nicht gefunden.")
    return slot, weekly


async def set_slot_skipped(
    db: AsyncSession,
    user_id: str,
    plan_id: UUID,
    slot_id: UUID,
    skipped: bool,
) -> dict:
    """Setzt bzw. loescht die Uebersprung-Markierung eines Slots.

    Idempotent: mehrfaches Ueberspringen aendert nichts und loest keine
    zweite Listen-Aktualisierung aus.
    """
    plan = await MonthlyPlanRepository(db).get(plan_id)
    await require_plan_owner(db, user_id, plan)

    slot, weekly = await _lade_slot(db, plan_id, slot_id)
    ziel = STATUS_SKIPPED if skipped else STATUS_PLANNED
    war = getattr(slot, "status", STATUS_PLANNED)

    if war == ziel:
        recipe = (
            await db.execute(select(Recipe).where(Recipe.id == slot.recipe_id))
        ).scalar_one_or_none()
        return _slot_payload(slot, recipe)

    slot.status = ziel
    slot.skipped_at = datetime.now(timezone.utc) if skipped else None

    # Einkaufsliste der betroffenen Woche nachziehen - gleiche KW-Logik wie im
    # Tausch (Task 74): massgeblich ist das Startdatum der Woche.
    _iso_year, iso_week = iso_year_week(weekly.start_date)
    if iso_week is None:
        iso_week = weekly.week_number

    # Haken sichern: beim Ueberspringen fallen Artikel aus der Liste, ihre
    # Zeilen werden geloescht. Wer die Avocado schon gekauft hat, soll sie
    # nach dem Rueckgaengigmachen nicht erneut abhaken muessen - deshalb
    # merken wir uns die Namen an der Liste selbst.
    liste = (
        await db.execute(
            select(GroceryList).where(
                GroceryList.household_id == plan.household_id,
                GroceryList.week_number == iso_week,
            )
        )
    ).scalar_one_or_none()

    erledigt: set[str] = set(liste.paused_checks or []) if liste is not None else set()
    if liste is not None:
        aktuell = {
            name
            for (name,) in (
                await db.execute(
                    select(Ingredient.name)
                    .join(GroceryItem, GroceryItem.ingredient_id == Ingredient.id)
                    .where(
                        GroceryItem.grocery_list_id == liste.id,
                        GroceryItem.is_checked.is_(True),
                    )
                )
            ).all()
        }
        # Beim Skip sammeln, beim Unskip anwenden und danach vergessen.
        liste.paused_checks = sorted(erledigt | aktuell) if skipped else None
        erledigt = erledigt | aktuell

    weekly_full = await WeeklyPlanRepository(db).get_with_slots(weekly.id)
    if weekly_full is not None:
        await sync_grocery_list_for_week(
            weekly_full,
            db,
            household_id=plan.household_id,
            monthly_plan_id=plan_id,
            week_number=iso_week,
        )

    if erledigt:
        wieder = (
            await db.execute(
                select(GroceryItem)
                .join(GroceryList, GroceryList.id == GroceryItem.grocery_list_id)
                .join(Ingredient, Ingredient.id == GroceryItem.ingredient_id)
                .where(
                    GroceryList.household_id == plan.household_id,
                    GroceryList.week_number == iso_week,
                    Ingredient.name.in_(erledigt),
                    GroceryItem.is_checked.is_(False),
                )
            )
        ).scalars().all()
        for item in wieder:
            item.is_checked = True

    await db.flush()
    await db.refresh(slot)
    recipe = (
        await db.execute(select(Recipe).where(Recipe.id == slot.recipe_id))
    ).scalar_one_or_none()
    return _slot_payload(slot, recipe)
