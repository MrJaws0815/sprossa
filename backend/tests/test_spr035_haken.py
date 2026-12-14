"""SPR-035: Ein Tausch darf die Häkchen der Einkaufsliste nicht zurücksetzen.

Befund (E2E 14.12.2026): Tausch löschte Liste + Items und erzeugte sie neu –
alle Häkchen waren weg.

Soll: inkrementelles Update (Diff). Häkchen unbetroffener Artikel bleiben.
Wird die Menge eines abgehakten Artikels erhöht → Artikel wieder offen mit
Hinweis "+X nachkaufen".

    cd backend && ../venv/bin/python -m pytest tests/test_spr035_haken.py -v
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from unittest.mock import patch

import pytest
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models.database import (
    GroceryItem,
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
from app.repositories.grocery import GroceryItemRepository, GroceryListRepository
from app.services.grocery_engine import generate_and_persist_grocery_list


@pytest.fixture
async def db():
    from app.core.database import async_session_factory

    async with async_session_factory() as session:
        yield session
        await session.rollback()


async def _haushalt(db):
    suffix = uuid.uuid4().hex[:8]
    user = User(email=f"spr035_{suffix}@example.com", password_hash="x", display_name="SPR035")
    db.add(user)
    await db.flush()
    household = Household(
        name=f"SPR035-{suffix}", user_id=user.id,
        dietary_profile={"shopping_days": [6]},
    )
    db.add(household)
    await db.flush()
    db.add(Member(household_id=household.id, name="Erwachsener", allergies=[], is_active=True))
    await db.flush()
    return user, household


async def _rezept(db, household_id, title, zutaten):
    recipe = Recipe(household_id=household_id, title=title, servings=4, tags=[])
    db.add(recipe)
    await db.flush()
    for name, cat, qty, unit in zutaten:
        ing = Ingredient(name=name, category=cat, unit_default=unit)
        db.add(ing)
        await db.flush()
        db.add(RecipeIngredient(
            recipe_id=recipe.id, ingredient_id=ing.id, quantity=qty, unit=unit,
        ))
    await db.flush()
    stmt = (
        select(Recipe).where(Recipe.id == recipe.id)
        .options(selectinload(Recipe.ingredients).selectinload(RecipeIngredient.ingredient))
    )
    return (await db.execute(stmt)).scalars().one()


async def _plan(db, household_id, rezepte, start=date(2026, 12, 14)):
    plan = MonthlyPlan(
        household_id=household_id, month=start.month, year=start.year,
        status="draft", total_portions=2.0,
    )
    db.add(plan)
    await db.flush()
    weekly = WeeklyPlan(
        household_id=household_id, monthly_plan_id=plan.id,
        week_number=1, start_date=start,
    )
    db.add(weekly)
    await db.flush()
    slots = []
    for i, recipe in enumerate(rezepte):
        slot = MealSlot(
            weekly_plan_id=weekly.id, day_of_week=i + 1,
            date=start + timedelta(days=i),
            meal_type="dinner", recipe_id=recipe.id,
            servings_multiplier=1.0, is_repeat=False,
        )
        db.add(slot)
        slots.append(slot)
    await db.flush()
    return plan, weekly, slots


async def _liste(db, weekly, household, plan, week=51):
    from app.repositories.plan import WeeklyPlanRepository

    weekly_full = await WeeklyPlanRepository(db).get_with_slots(weekly.id)
    return await generate_and_persist_grocery_list(
        weekly_full, db, household_id=household.id,
        monthly_plan_id=plan.id, week_number=week,
    )


async def _items(db, gl):
    return await GroceryItemRepository(db).get_by_list(gl.id)


def _haken_setzen(items, namen):
    for item in items:
        if item.ingredient and item.ingredient.name in namen:
            item.is_checked = True


async def _swap(db, user, plan, slot, neues_rezept, alle):
    from app.services.swap_service import swap_slot_recipe

    with patch(
        "app.services.swap_service._load_all_recipes_with_ingredients",
        return_value=alle,
    ):
        return await swap_slot_recipe(
            db=db, user_id=str(user.id), plan_id=plan.id,
            slot_id=slot.id, requested_recipe_id=neues_rezept.id,
        )


@pytest.mark.asyncio
async def test_haken_nicht_betroffener_artikel_bleiben(db):
    """AK: Häkchen bei nicht betroffenen Artikeln bleiben erhalten."""
    user, household = await _haushalt(db)
    r_karotten = await _rezept(db, household.id, "Karottenpfanne", [
        ("Karotten", "Gemüse", 200, "g"),
        ("Sahne", "Milchprodukte & Eier", 100, "ml"),
    ])
    r_zwiebeln = await _rezept(db, household.id, "Zwiebelsuppe", [
        ("Zwiebeln", "Gemüse", 300, "g"),
    ])
    r_reis = await _rezept(db, household.id, "Reis mit Ei", [
        ("Reis", "Vorrat & Konserven", 200, "g"),
        ("Eier", "Milchprodukte & Eier", 2, "Stück"),
    ])
    plan, weekly, slots = await _plan(db, household.id, [r_karotten, r_zwiebeln])
    gl = await _liste(db, weekly, household, plan)

    items = await _items(db, gl)
    _haken_setzen(items, {"Zwiebeln", "Sahne"})
    await db.flush()
    ids_vorher = {i.id for i in items}
    assert sum(1 for i in items if i.is_checked) == 2

    # Tausch von Tag 1 (Karottenpfanne) gegen ein Gericht ohne Überschneidung
    await _swap(db, user, plan, slots[0], r_reis, [r_karotten, r_zwiebeln, r_reis])
    await db.refresh(gl)

    nachher = await _items(db, gl)
    namen = {i.ingredient.name for i in nachher if i.ingredient}
    assert "Zwiebeln" in namen and "Reis" in namen and "Eier" in namen
    assert "Karotten" not in namen, "weggefallene Zutat muss entfernt sein"

    zwiebeln = [i for i in nachher if i.ingredient.name == "Zwiebeln"][0]
    assert zwiebeln.is_checked is True, "Häkchen eines unbetroffenen Artikels muss bleiben"
    # Die Liste ist DIESELBE (inkrementelles Update, keine Neuanlage).
    assert gl.id in {i.grocery_list_id for i in nachher}
    # Nur eine Liste für die Woche
    alle = await GroceryListRepository(db).get_by_plan(plan.id, week_number=51)
    assert len(alle) == 1
    # Der Reis ist neu und offen
    reis = [i for i in nachher if i.ingredient.name == "Reis"][0]
    assert reis.is_checked is False


@pytest.mark.asyncio
async def test_erhoehte_menge_setzt_haken_zurueck_mit_hinweis(db):
    """Steigt die Menge eines abgehakten Artikels → offen + "+X nachkaufen"."""
    user, household = await _haushalt(db)
    r_karotten = await _rezept(db, household.id, "Karottenpfanne", [
        ("Karotten", "Gemüse", 200, "g"),
    ])
    r_zwiebeln = await _rezept(db, household.id, "Zwiebelsuppe", [
        ("Zwiebeln", "Gemüse", 300, "g"),
    ])
    r_mehr = await _rezept(db, household.id, "Karottensuppe", [
        ("Möhren", "Gemüse", 300, "g"),
    ])
    plan, weekly, slots = await _plan(db, household.id, [r_karotten, r_zwiebeln])
    gl = await _liste(db, weekly, household, plan)

    items = await _items(db, gl)
    _haken_setzen(items, {"Karotten"})
    await db.flush()
    karotten = [i for i in items if i.ingredient.name == "Karotten"][0]
    assert karotten.is_checked is True
    assert karotten.quantity_total == 200.0
    item_id = karotten.id

    # Tag 2 dazu: Möhren (= kanonisch Karotten) → Summe steigt
    # (Portionsfaktor des Tausch-Rezepts: Haushaltsportionen / Rezeptbasis).
    await _swap(db, user, plan, slots[1], r_mehr, [r_karotten, r_zwiebeln, r_mehr])

    nachher = await _items(db, gl)
    karotten_neu = [i for i in nachher if i.id == item_id][0]
    assert karotten_neu.quantity_total > 200.0, karotten_neu.quantity_total
    assert karotten_neu.is_checked is False, "erhöhte Menge muss wieder offen sein"
    delta = karotten_neu.quantity_total - 200.0
    assert karotten_neu.notes and "nachkaufen" in karotten_neu.notes, karotten_neu.notes
    assert f"+{delta:g} g nachkaufen" in karotten_neu.notes, karotten_neu.notes


@pytest.mark.asyncio
async def test_verringerte_menge_laesst_haken_stehen(db):
    """Wird weniger gebraucht, bleibt der Haken (schon gekauft reicht)."""
    user, household = await _haushalt(db)
    r_a = await _rezept(db, household.id, "Gericht A", [
        ("Karotten", "Gemüse", 200, "g"),
    ])
    r_b = await _rezept(db, household.id, "Gericht B", [
        ("Zwiebeln", "Gemüse", 300, "g"),
    ])
    r_c = await _rezept(db, household.id, "Gericht C", [
        ("Möhren", "Gemüse", 200, "g"),
    ])
    plan, weekly, slots = await _plan(db, household.id, [r_a, r_b])
    gl = await _liste(db, weekly, household, plan)

    items = await _items(db, gl)
    _haken_setzen(items, {"Karotten", "Zwiebeln"})
    await db.flush()
    ids_vorher = {i.id for i in items}
    mengen_vorher = {i.id: i.quantity_total for i in items}

    # A → C: dieselbe Zutat (Möhren = Karotten), aber kleinerer Portionsfaktor
    await _swap(db, user, plan, slots[0], r_c, [r_a, r_b, r_c])

    nachher = await _items(db, gl)
    assert {i.id for i in nachher} == ids_vorher, "keine Zeile darf ersetzt werden"
    assert all(i.is_checked for i in nachher), "Haken bleiben bei kleinerer Menge"
    for item in nachher:
        assert item.quantity_total <= mengen_vorher[item.id]
