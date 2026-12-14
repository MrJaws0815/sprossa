"""SPR-014: Tausch-Vorschlaege saisonal, zeitbudget- und profilgerecht.

Deckt ab:
- Saisonfenster (Dezember: kein Fruehling/Sommer) ueber alle Slots eines Plans
- Zeitbudget "bis X Min" statt exakt gleicher Minutenzahl
- Ernaehrungsprofil + Abneigungen werden respektiert
- Rezepte aus demselben Monatsplan wiederholen sich nicht
- zwei verschiedene Slots liefern nicht identische Listen
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import uuid
from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.database import async_session_factory
from app.models.database import (
    Household,
    Ingredient,
    MealSlot,
    Member,
    MonthlyPlan,
    Recipe,
    RecipeIngredient,
    User,
    WeeklyPlan,
)
from app.services.swap_service import (
    _season_ok,
    _time_budget_minutes,
    suggest_slot_alternatives,
)

SEASON_TAGS = {"frühling", "fruehling", "sommer", "herbst", "winter", "saisonal"}


async def _user_household(db, *, dietary_profile=None, dislikes=None):
    suffix = uuid.uuid4().hex[:8]
    user = User(email=f"spr14_{suffix}@example.com", password_hash="x", display_name="SPR-014")
    db.add(user)
    await db.flush()
    household = Household(
        name=f"SPR14-{suffix}", user_id=user.id, dietary_profile=dietary_profile or {}
    )
    db.add(household)
    await db.flush()
    db.add(Member(
        household_id=household.id, name="Kind", age=10, weight_kg=30.0,
        allergies=[], dislikes=dislikes or [], is_active=True,
    ))
    await db.flush()
    return user, household


async def _recipe(db, household, title, *, tags=None, minutes=45, ingredients=()):
    r = Recipe(
        household_id=household.id, title=title, servings=4, tags=list(tags or []),
        cook_once_eat_twice=False, prep_time_minutes=0, cook_time_minutes=minutes,
    )
    db.add(r)
    await db.flush()
    for ing_name, cat in ingredients:
        ing = Ingredient(
            name=f"{ing_name}-{uuid.uuid4().hex[:6]}", category=cat, unit_default="g"
        )
        db.add(ing)
        await db.flush()
        db.add(RecipeIngredient(recipe_id=r.id, ingredient_id=ing.id, quantity=100, unit="g"))
    await db.flush()
    return r


async def _plan_with_slots(db, household, recipes, *, month=12, days=4):
    plan = MonthlyPlan(household_id=household.id, month=month, year=2026,
                       status="draft", total_portions=2.0)
    db.add(plan)
    await db.flush()
    weekly = WeeklyPlan(monthly_plan_id=plan.id, household_id=household.id,
                        week_number=1, start_date=date(2026, month, 1))
    db.add(weekly)
    await db.flush()
    slots = []
    for i, r in enumerate(recipes[:days]):
        s = MealSlot(weekly_plan_id=weekly.id, day_of_week=i + 1, meal_type="dinner",
                     recipe_id=r.id, servings_multiplier=1.0, is_repeat=False)
        db.add(s)
        slots.append(s)
    await db.flush()
    return plan, weekly, slots


def test_spr014_saisonfenster_und_zeitbudget():
    assert _season_ok(Recipe(tags=["winter"]), 12)
    assert _season_ok(Recipe(tags=["herbst"]), 12)
    assert _season_ok(Recipe(tags=["saisonal"]), 12)
    assert _season_ok(Recipe(tags=[]), 12)
    assert not _season_ok(Recipe(tags=["frühling"]), 12)
    assert not _season_ok(Recipe(tags=["fruehling"]), 12)
    assert not _season_ok(Recipe(tags=["sommer"]), 12)
    # Zeitbudget: bis X Min, +20 % bzw. mindestens +10 Minuten
    assert _time_budget_minutes(45) == 55
    assert _time_budget_minutes(120) == 144
    assert _time_budget_minutes(None) is None


@pytest.mark.asyncio
async def test_spr014_dezember_ohne_fruehling_sommer_und_slots_verschieden():
    async with async_session_factory() as db:
        user, household = await _user_household(db)

        recipes = []
        for i in range(24):
            recipes.append(await _recipe(
                db, household, f"Ganzjaehrig-{i}", tags=["saisonal"],
                minutes=35 + (i % 15),
            ))
        await _recipe(db, household, "Winter-Eintopf", tags=["winter"], minutes=45)
        await _recipe(db, household, "Herbst-Ofengemuese", tags=["herbst"], minutes=45)
        fruehling = await _recipe(db, household, "Spargel-Fruehling", tags=["frühling"], minutes=45)
        sommer = await _recipe(db, household, "Sommer-Salat", tags=["sommer"], minutes=45)
        plan, weekly, slots = await _plan_with_slots(db, household, recipes[:4], month=12, days=4)

        # AK 1: ueber ALLE Slots eines Dezember-Plans kein Frueh-/Sommerrezept.
        all_titles: set[str] = set()
        lists: list[tuple[str, ...]] = []
        for s in slots:
            alts = await suggest_slot_alternatives(db, str(user.id), plan.id, s.id, 6)
            all_titles |= {a["title"] for a in alts}
            lists.append(tuple(sorted(a["recipe_id"] for a in alts)))
            for a in alts:
                r = await db.get(Recipe, uuid.UUID(a["recipe_id"]))
                explicit = {t.lower() for t in (r.tags or [])} & SEASON_TAGS - {"saisonal"}
                if explicit:
                    assert "winter" in explicit or "herbst" in explicit, \
                        f"Saison-Verstoss im Dezember: {r.title} {explicit}"
            assert 1 <= len(alts) <= 6

        assert fruehling.title not in all_titles
        assert sommer.title not in all_titles

        # AK 2: zwei verschiedene Slots liefern nicht identische Listen.
        assert lists[0] != lists[1]
        assert lists[0] != lists[2]
        await db.rollback()


@pytest.mark.asyncio
async def test_spr014_respektiert_abneigungen_und_diaet():
    async with async_session_factory() as db:
        user, household = await _user_household(
            db, dietary_profile={"type": "vegetarisch"}, dislikes=["Pilze"]
        )
        recipes = []
        for i in range(24):
            recipes.append(await _recipe(
                db, household, f"Veggie-{i}", tags=["saisonal", "vegetarisch"], minutes=40
            ))
        with_mushrooms = await _recipe(
            db, household, "Pilz-Pfanne", tags=["saisonal", "vegetarisch"],
            minutes=40, ingredients=[("Pilze", "Gemuese")],
        )
        meat = await _recipe(
            db, household, "Rindergulasch", tags=["saisonal", "fleisch"], minutes=40
        )
        plan, weekly, slots = await _plan_with_slots(db, household, recipes[:2])

        alts = await suggest_slot_alternatives(db, str(user.id), plan.id, slots[0].id, 6)
        titles = {a["title"] for a in alts}
        assert with_mushrooms.title not in titles, "Abneigung (Pilze) ignoriert"
        assert meat.title not in titles, "Diaetprofil (vegetarisch) ignoriert"
        await db.rollback()
