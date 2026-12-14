"""SPR-033/034: Swap-Semantik fuer Cook-once- und Reste-Tage.

SPR-033 – Tausch am Cook-once-Tag: der verknuepfte Reste-Slot darf nicht
          weiter ein Gericht zeigen, das niemand mehr kocht.
SPR-034 – Tausch am Reste-Tag: der Slot ist danach ein normales Gericht
          (is_repeat=False) mit Haushaltsfaktor, nicht 2x Cook-once.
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


async def _setup(db, *, old_tags, new_tags):
    suffix = uuid.uuid4().hex[:8]
    user = User(
        email=f"spr33_{suffix}@example.com",
        password_hash="x",
        display_name="SPR-033",
    )
    db.add(user)
    await db.flush()

    household = Household(name=f"SPR33-{suffix}", user_id=user.id, dietary_profile={})
    db.add(household)
    await db.flush()

    db.add(Member(
        household_id=household.id, name="Kind", age=7, weight_kg=25.0,
        allergies=[], is_active=True,
    ))
    await db.flush()

    async def make_recipe(title, tags):
        r = Recipe(
            household_id=household.id, title=f"{title}-{suffix}", servings=4,
            tags=tags, cook_once_eat_twice="cook_once" in tags,
        )
        db.add(r)
        await db.flush()
        ing = Ingredient(name=f"Zutat-{uuid.uuid4().hex[:6]}", category="Gemuese", unit_default="g")
        db.add(ing)
        await db.flush()
        db.add(RecipeIngredient(recipe_id=r.id, ingredient_id=ing.id, quantity=200, unit="g"))
        await db.flush()
        return r

    old_recipe = await make_recipe("Alt", old_tags)
    new_recipe = await make_recipe("Neu", new_tags)

    plan = MonthlyPlan(
        household_id=household.id, month=6, year=2026, status="draft", total_portions=2.0,
    )
    db.add(plan)
    await db.flush()
    weekly = WeeklyPlan(
        monthly_plan_id=plan.id, household_id=household.id, week_number=1, start_date=None,
    )
    db.add(weekly)
    await db.flush()

    cook_slot = MealSlot(
        weekly_plan_id=weekly.id, day_of_week=3, meal_type="dinner",
        recipe_id=old_recipe.id, servings_multiplier=6.7, is_repeat=False,
    )
    repeat_slot = MealSlot(
        weekly_plan_id=weekly.id, day_of_week=4, meal_type="dinner",
        recipe_id=old_recipe.id, servings_multiplier=6.7, is_repeat=True,
    )
    db.add_all([cook_slot, repeat_slot])
    await db.flush()

    # Recipes mit Zutaten eager-loaden (Service filtert darueber)
    ids = [old_recipe.id, new_recipe.id]
    loaded = (await db.execute(
        select(Recipe).where(Recipe.id.in_(ids)).options(
            selectinload(Recipe.ingredients).selectinload(RecipeIngredient.ingredient)
        )
    )).scalars().all()
    return user, household, plan, weekly, cook_slot, repeat_slot, old_recipe, new_recipe, loaded


@pytest.mark.asyncio
async def test_spr034_swap_am_reste_tag_setzt_is_repeat_zurueck():
    async with async_session_factory() as db:
        user, household, plan, weekly, cook_slot, repeat_slot, old, new, _ = await _setup(
            db, old_tags=["cook_once"], new_tags=["schnell"],
        )
        await swap_slot_recipe(db, str(user.id), plan.id, repeat_slot.id, new.id)
        await db.flush()
        await db.refresh(repeat_slot)

        assert repeat_slot.recipe_id == new.id
        assert repeat_slot.is_repeat is False, "Reste-Status muss beim Tausch fallen"
        assert repeat_slot.servings_multiplier != pytest.approx(6.7), \
            "Cook-once-Multiplikator darf nicht kleben bleiben"
        assert 0 < repeat_slot.servings_multiplier <= 3.0
        await db.rollback()


@pytest.mark.asyncio
async def test_spr033_swap_am_cook_once_tag_zieht_reste_slot_mit():
    async with async_session_factory() as db:
        user, household, plan, weekly, cook_slot, repeat_slot, old, new, _ = await _setup(
            db, old_tags=["cook_once"], new_tags=["cook_once", "schnell"],
        )
        await swap_slot_recipe(db, str(user.id), plan.id, cook_slot.id, new.id)
        await db.flush()
        await db.refresh(repeat_slot)

        assert repeat_slot.recipe_id == new.id, \
            "Reste-Slot zeigt weiter das Gericht, das nicht mehr gekocht wird"
        assert repeat_slot.is_repeat is True, "cook_once-taugliches Gericht bleibt Reste"
        await db.rollback()


@pytest.mark.asyncio
async def test_spr043_ohne_freies_gericht_wird_folgetag_als_reste_verdoppelt():
    """SPR-043: Ist kein unabhaengiges Gericht frei, muss der Folgetag
    ausdruecklich als Reste (is_repeat=True) mit doppelter Menge stehen —
    nicht als eigenstaendige Dublette des Kochtags."""
    from app.services.swap_service import (
        _household_multiplier,
        _sync_dependent_repeat_slots,
    )

    async with async_session_factory() as db:
        user, household, plan, weekly, cook_slot, repeat_slot, old, new, _ = await _setup(
            db, old_tags=["cook_once"], new_tags=["schnell"],
        )
        household_portions = 2.0
        cook_slot.recipe_id = new.id
        cook_slot.is_repeat = False
        cook_slot.servings_multiplier = _household_multiplier(new, household_portions)
        await _sync_dependent_repeat_slots(
            db, slot=cook_slot, old_recipe_id=old.id, new_recipe=new,
            household_portions=household_portions,
            replacement_pool=[], used_recipe_ids={old.id, new.id},
        )
        await db.flush()
        await db.refresh(repeat_slot)

        assert repeat_slot.recipe_id == new.id
        assert repeat_slot.is_repeat is True, \
            "Ohne freies Gericht muss der Folgetag als Reste markiert sein"
        assert repeat_slot.servings_multiplier == pytest.approx(
            cook_slot.servings_multiplier * 2, abs=0.01
        ), "Reste-Tag braucht die doppelte Menge des Kochtags"
        await db.rollback()
