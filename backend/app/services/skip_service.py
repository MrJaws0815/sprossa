"""F1: Gericht ueberspringen ("heute kochen wir selbst").

Ein Slot bekommt den Status `skipped`; die Einkaufsliste der Woche wird
inkrementell nachgezogen (derselbe Weg wie beim Tausch, SPR-035/SPR-036):
Haken unbetroffener Artikel bleiben stehen, Mengen sinken, wegfallende
Artikel verschwinden.

Warum der Slot bestehen bleibt: Rueckgaengig muss ohne Datenverlust moeglich
sein, und im Plan soll sichtbar bleiben, dass fuer diesen Tag etwas geplant
war (sonst wirkt die Woche wie eine Luecke).

Regeln, die hier zusammenlaufen:
- BUG-1: Ein uebersprungener Kochtag nimmt seinen Restetag mit. Sonst steht
  am Folgetag "Reste von Mittwoch" ohne Zutaten in der Liste.
- BUG-2: Steigt die Menge eines abgehakten Artikels (z. B. Gouda 100 -> 350 g
  beim Rueckgaengigmachen), wird der Haken geoeffnet - sonst fehlt die
  Differenz im Einkauf.
- BUG-4: Nur Artikel, die beim Ueberspringen wirklich aus der Liste fielen,
  bekommen beim Rueckgaengigmachen ihren Haken zurueck - ein spaeter vom
  Nutzer entfernter Haken bleibt entfernt.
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

# Mengen sind Floats aus Rezeptdaten - Vergleich mit Toleranz statt ==.
_EPS = 1e-6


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


async def _liste_der_woche(
    db: AsyncSession, household_id: UUID, iso_week: int
) -> Optional[GroceryList]:
    return (
        await db.execute(
            select(GroceryList).where(
                GroceryList.household_id == household_id,
                GroceryList.week_number == iso_week,
            )
        )
    ).scalar_one_or_none()


async def _artikel_stand(db: AsyncSession, list_id: UUID) -> dict[str, dict]:
    """{Zutat: {id, menge, abgehakt}} - Vergleichsbasis vor/nach dem Sync."""
    rows = (
        await db.execute(
            select(
                Ingredient.name,
                GroceryItem.id,
                GroceryItem.quantity_total,
                GroceryItem.is_checked,
            )
            .join(GroceryItem, GroceryItem.ingredient_id == Ingredient.id)
            .where(GroceryItem.grocery_list_id == list_id)
        )
    ).all()
    return {name: {"id": iid, "qty": qty, "checked": checked} for name, iid, qty, checked in rows}


async def _restetage(db: AsyncSession, slot: MealSlot) -> list[MealSlot]:
    """Reste-Slots desselben Gerichts in derselben Woche.

    Verknuepfung wie im Tausch (SPR-033): gleiche Woche, is_repeat=True,
    gleiches Rezept. Zusaetzlich alles, was dieser Slot schon einmal
    mitgenommen hat.
    """
    rows = (
        await db.execute(
            select(MealSlot).where(
                MealSlot.weekly_plan_id == slot.weekly_plan_id,
                MealSlot.id != slot.id,
                ((MealSlot.is_repeat.is_(True)) & (MealSlot.recipe_id == slot.recipe_id))
                | (MealSlot.skip_source_slot_id == slot.id),
            )
        )
    ).scalars().all()
    return list(rows)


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

    # Einkaufsliste der betroffenen Woche nachziehen - gleiche KW-Logik wie im
    # Tausch (Task 74): massgeblich ist das Startdatum der Woche.
    _iso_year, iso_week = iso_year_week(weekly.start_date)
    if iso_week is None:
        iso_week = weekly.week_number

    liste = await _liste_der_woche(db, plan.household_id, iso_week)
    vorher = await _artikel_stand(db, liste.id) if liste is not None else {}

    # BUG-1: Restetag mitnehmen bzw. beim Rueckgaengigmachen mit zurueckholen.
    restetage = await _restetage(db, slot)
    # BUG-10: Ein Restetag ohne Kochtag ergibt keinen Sinn („Reste von Montag",
    # obwohl Montag selbst uebersprungen ist). Wird der Restetag wieder
    # eingeplant, kommt sein Kochtag mit - sonst fehlen die Zutaten.
    kochtag: Optional[MealSlot] = None
    if not skipped and getattr(slot, "is_repeat", False):
        kochtag = (
            await db.execute(
                select(MealSlot).where(
                    MealSlot.weekly_plan_id == slot.weekly_plan_id,
                    MealSlot.day_of_week == slot.day_of_week - 1,
                    MealSlot.is_repeat.is_(False),
                    MealSlot.recipe_id == slot.recipe_id,
                )
            )
        ).scalar_one_or_none()
    mitgenommen: list[MealSlot] = []
    zurueckgeholt: list[MealSlot] = []
    if skipped:
        mitgenommen = [
            dep
            for dep in restetage
            if getattr(dep, "status", STATUS_PLANNED) != STATUS_SKIPPED
        ]
    else:
        zurueckgeholt = [
            dep
            for dep in restetage
            if getattr(dep, "skip_source_slot_id", None) == slot.id
            and getattr(dep, "status", STATUS_PLANNED) == STATUS_SKIPPED
        ]

    slot.status = ziel
    slot.skipped_at = datetime.now(timezone.utc) if skipped else None

    for dep in mitgenommen:
        dep.status = STATUS_SKIPPED
        dep.skipped_at = slot.skipped_at
        dep.skip_source_slot_id = slot.id
    for dep in zurueckgeholt:
        dep.status = STATUS_PLANNED
        dep.skipped_at = None
        dep.skip_source_slot_id = None
    if (
        kochtag is not None
        and getattr(kochtag, "status", STATUS_PLANNED) == STATUS_SKIPPED
    ):
        kochtag.status = STATUS_PLANNED
        kochtag.skipped_at = None
        kochtag.skip_source_slot_id = None
        zurueckgeholt.append(kochtag)

    weekly_full = await WeeklyPlanRepository(db).get_with_slots(weekly.id)
    if weekly_full is not None:
        await sync_grocery_list_for_week(
            weekly_full,
            db,
            household_id=plan.household_id,
            monthly_plan_id=plan_id,
            week_number=iso_week,
        )

    # Liste nach dem Sync neu lesen: der Sync legt Zeilen neu an.
    liste = await _liste_der_woche(db, plan.household_id, iso_week)
    nachher = await _artikel_stand(db, liste.id) if liste is not None else {}

    # BUG-2: Menge eines abgehakten Artikels gestiegen -> Haken oeffnen.
    for name, jetzt in nachher.items():
        vorher_wert = vorher.get(name)
        if (
            jetzt["checked"]
            and vorher_wert is not None
            and jetzt["qty"] > vorher_wert["qty"] + _EPS
        ):
            item = await db.get(GroceryItem, jetzt["id"])
            if item is not None:
                item.is_checked = False
                jetzt["checked"] = False

    if liste is not None:
        if skipped:
            # Haken der Artikel sichern, die jetzt verschwinden (BUG-4: nur die).
            gemerkt: dict[str, dict] = {
                eintrag.get("name"): eintrag
                for eintrag in (liste.paused_checks or [])
                if isinstance(eintrag, dict) and eintrag.get("name")
            }
            for name, wert in vorher.items():
                if wert["checked"] and name not in nachher:
                    gemerkt[name] = {"name": name, "qty": wert["qty"]}
            liste.paused_checks = sorted(gemerkt.values(), key=lambda e: e["name"]) or None
        else:
            # Zurueckgeholte Artikel wieder abhaken - aber nur, wenn die Menge
            # den damals gekauften Stand nicht uebersteigt (BUG-2).
            for eintrag in liste.paused_checks or []:
                if not isinstance(eintrag, dict):
                    continue
                jetzt = nachher.get(eintrag.get("name"))
                if jetzt is None or jetzt["checked"]:
                    continue
                try:
                    gekauft = float(eintrag.get("qty"))
                except (TypeError, ValueError):
                    continue
                if jetzt["qty"] <= gekauft + _EPS:
                    item = await db.get(GroceryItem, jetzt["id"])
                    if item is not None:
                        item.is_checked = True
            liste.paused_checks = None

    await db.flush()
    await db.refresh(slot)
    recipe = (
        await db.execute(select(Recipe).where(Recipe.id == slot.recipe_id))
    ).scalar_one_or_none()
    payload = _slot_payload(slot, recipe)
    # Die UI erklaert damit, warum der Folgetag mit verschwindet.
    payload["cascaded"] = [
        {
            "id": str(dep.id),
            "date": dep.date.isoformat() if dep.date else None,
            "day_of_week": dep.day_of_week,
            "recipe_title": recipe.title if recipe else None,
        }
        for dep in mitgenommen
    ]
    payload["restored"] = [str(dep.id) for dep in zurueckgeholt]
    return payload
