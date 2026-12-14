"""SPR-043: Tausch am Cook-once-Kochtag darf am Folgetag nicht dieselbe
Mahlzeit ohne Kennzeichnung hinterlassen.

- unabhaengiges Gericht verfuegbar -> Folgetag bekommt ein anderes Rezept
- kein freies Gericht -> Folgetag bleibt "Reste" (is_repeat=True), doppelte Menge
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import uuid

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
from app.services.swap_service import swap_slot_recipe

async def _user_household(db):
    suffix = uuid.uuid4().hex[:8]
    user = User(email=f"spr43_{suffix}@example.com", password_hash="x", display_name="SPR-043")
    db.add(user)
    await db.flush()
    household = Household(name=f"SPR43-{suffix}", user_id=user.id, dietary_profile={})
    db.add(household)
    await db.flush()
    db.add(Member(household_id=household.id, name="Kind", age=7, weight_kg=25.0,
                  allergies=[], is_active=True))
    await db.flush()
    return user, household


async def _recipe(db, household, title, *, tags, cook_once, ing_name, cat):
    r = Recipe(household_id=household.id, title=title, servings=4, tags=tags,
               cook_once_eat_twice=cook_once, prep_time_minutes=0, cook_time_minutes=45)
    db.add(r)
    await db.flush()
    ing = Ingredient(name=f"{ing_name}-{uuid.uuid4().hex[:6]}", category=cat, unit_default="g")
    db.add(ing)
    await db.flush()
    db.add(RecipeIngredient(recipe_id=r.id, ingredient_id=ing.id, quantity=200, unit="g"))
    await db.flush()
    return r


async def _setup(db, *, with_independent: bool):
    user, household = await _user_household(db)
    old = await _recipe(db, household, "Alt-CookOnce", tags=["cook_once", "saisonal"],
                        cook_once=True, ing_name="Kartoffel", cat="Gemuese")
    new = await _recipe(db, household, "Neu-NichtCookOnce", tags=["saisonal"],
                        cook_once=False, ing_name="Kichererbse", cat="Huelle")
    extra = None
    if with_independent:
        extra = await _recipe(db, household, "Unabhaengig", tags=["saisonal"],
                              cook_once=False, ing_name="Reis", cat="Getreide")

    # eager-load ingredients (Service filtert darueber)
    ids = [old.id, new.id] + ([extra.id] if extra else [])
    await db.execute(
        select(Recipe).where(Recipe.id.in_(ids)).options(
            selectinload(Recipe.ingredients).selectinload(RecipeIngredient.ingredient)
        )
    )

    plan = MonthlyPlan(household_id=household.id, month=12, year=2026,
                       status="draft", total_portions=2.0)
    db.add(plan)
    await db.flush()
    weekly = WeeklyPlan(monthly_plan_id=plan.id, household_id=household.id,
                        week_number=1, start_date=None)
    db.add(weekly)
    await db.flush()
    cook = MealSlot(weekly_plan_id=weekly.id, day_of_week=3, meal_type="dinner",
                    recipe_id=old.id, servings_multiplier=6.7, is_repeat=False)
    repeat = MealSlot(weekly_plan_id=weekly.id, day_of_week=4, meal_type="dinner",
                      recipe_id=old.id, servings_multiplier=6.7, is_repeat=True)
    db.add_all([cook, repeat])
    await db.flush()
    return user, plan, cook, repeat, old, new, extra


@pytest.mark.asyncio
async def test_spr043_folgetag_bekommt_unabhaengiges_gericht():
    async with async_session_factory() as db:
        user, plan, cook, repeat, old, new, extra = await _setup(db, with_independent=True)
        await swap_slot_recipe(db, str(user.id), plan.id, cook.id, new.id)
        await db.flush()
        await db.refresh(repeat)

        assert cook.recipe_id == new.id
        assert repeat.recipe_id != new.id, \
            "Folgetag zeigt dasselbe Gericht als eigenstaendige Mahlzeit"
        assert repeat.recipe_id != old.id, "Altes Gericht wird nicht mehr gekocht"
        assert repeat.is_repeat is False
        await db.rollback()


@pytest.mark.asyncio
async def test_spr043_ohne_freies_gericht_wird_folgetag_als_reste_verdoppelt():
    """Leerer Ersatz-Pool -> Folgetag bleibt Reste mit doppelter Menge."""
    from app.services.swap_service import (
        _household_multiplier,
        _sync_dependent_repeat_slots,
    )

    async with async_session_factory() as db:
        user, plan, cook, repeat, old, new, _ = await _setup(db, with_independent=False)
        household_portions = 2.0
        # Was der Tausch tun wuerde ...
        cook.recipe_id = new.id
        cook.is_repeat = False
        cook.servings_multiplier = _household_multiplier(new, household_portions)
        # ... und der Folgetag ohne jeden freien Kandidaten.
        await _sync_dependent_repeat_slots(
            db, slot=cook, old_recipe_id=old.id, new_recipe=new,
            household_portions=household_portions,
            replacement_pool=[], used_recipe_ids={old.id, new.id},
        )
        await db.flush()
        await db.refresh(repeat)

        assert repeat.recipe_id == new.id
        assert repeat.is_repeat is True, \
            "Ohne freies Gericht muss der Folgetag als Reste markiert sein"
        assert repeat.servings_multiplier == pytest.approx(
            cook.servings_multiplier * 2, abs=0.01
        ), "Reste-Tag braucht die doppelte Menge des Kochtags"
        await db.rollback()
