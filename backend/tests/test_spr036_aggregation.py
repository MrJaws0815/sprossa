"""SPR-036: Nach Tausch/Neuplanung sind Rundung und Einheiten kaputt.

Befund (E2E 14.12.2026): "Karotten (251,25 g + 3,35 Stück)",
"67 g + 2,51 Stück", "Tomatenmark (10 TL)", "Naturjoghurt (3, 5%)".
Ursache: Swap/Generate nutzten einen ANDEREN Aggregations-Codepfad als die
initiale Listenerstellung.

AK: identische Formatierungsregeln vor/nach einem Tausch, keine Werte mit
mehr als einer Nachkommastelle.

    cd backend && ../venv/bin/python -m pytest tests/test_spr036_aggregation.py -v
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
    GroceryList,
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
from app.services.grocery_engine import (
    GroceryAggregator,
    aggregate_plan_slots,
    build_grocery_list,
    generate_and_persist_grocery_list,
    register_dummy_recipe,
)


def _rows(items):
    agg = GroceryAggregator()
    for name, category, quantity, unit in items:
        agg.add(uuid.uuid4(), name, category, quantity, unit)
    return agg.finish()


def _dezimale(value: float) -> int:
    """Anzahl Nachkommastellen eines gerundeten Werts."""
    text = f"{float(value):.4f}".rstrip("0")
    return len(text.split(".")[1]) if "." in text else 0


# ─── Rundung und Einheiten ────────────────────────────────────────────────

def test_keine_werte_mit_mehr_als_einer_nachkommastelle() -> None:
    rows = _rows([
        ("Karotten", "Gemüse", 251.25, "g"),
        ("Karotten", "Gemüse", 3.35, "Stück"),
        ("Zwiebeln", "Gemüse", 66.67, "g"),
        ("Zwiebeln", "Gemüse", 2.51, "Stück"),
        ("Sahne", "Milchprodukte & Eier", 133.333, "ml"),
        ("Tomatenmark", "Vorrat & Konserven", 3.333, "TL"),
    ])
    for row in rows:
        assert _dezimale(row["quantity"]) <= 1, row
        assert "+" not in str(row["unit"]) or row["base_name"] not in {"Karotten", "Zwiebeln"}


def test_karotten_gemischte_einheiten_ergeben_eine_gerundete_menge() -> None:
    rows = _rows([
        ("Karotten", "Gemüse", 251.25, "g"),
        ("Karotten", "Gemüse", 3.35, "Stück"),
    ])
    # 251,25 g + 3,35 Karotten à 70 g = 485,75 g → 500 g (50-g-Schritt)
    assert rows[0]["unit"] == "g"
    assert rows[0]["quantity"] == 500.0


def test_tomatenmark_10_tl_wird_el() -> None:
    rows = _rows([("Tomatenmark", "Vorrat & Konserven", 10, "TL")])
    assert rows[0]["unit"] == "EL"
    assert rows[0]["quantity"] == 3.3


def test_naturjoghurt_wird_nicht_am_komma_zerlegt() -> None:
    rows = _rows([("Naturjoghurt (3,5%)", "Milchprodukte & Eier", 3, "EL")])
    assert rows[0]["name"] == "Naturjoghurt"
    assert rows[0]["unit"] == "EL"


def test_gleiche_formatierung_in_beiden_wegen() -> None:
    """SPR-036: EIN Aggregationspfad – Legacy- und Persist-Format sind gleich."""
    rid = uuid.uuid4()
    register_dummy_recipe(rid, [
        {"ingredient_id": uuid.uuid4(), "quantity": 251.25, "unit": "g", "name": "Karotten"},
        {"ingredient_id": uuid.uuid4(), "quantity": 3.35, "unit": "Stück", "name": "Karotten"},
        {"ingredient_id": uuid.uuid4(), "quantity": 10, "unit": "TL", "name": "Tomatenmark"},
    ])
    from app.services.grocery_engine import _get_recipe_ingredients

    lookup = {
        ri["ingredient_id"]: {"name": ri["name"], "category": "Gemüse"}
        for ri in _get_recipe_ingredients(rid)
    }
    plan = {"meal_slots": [{"recipe_id": rid, "servings_multiplier": 1.0, "is_repeat": False}]}
    legacy = build_grocery_list(plan, lookup)

    agg = GroceryAggregator()
    for ri in _get_recipe_ingredients(rid):
        agg.add(ri["ingredient_id"], ri["name"], "Gemüse", ri["quantity"], ri["unit"])
    persist_rows = agg.finish()

    legacy_paare = {(i["name"], i["unit"]) for i in legacy["items"]}
    persist_paare = {(r["name"], r["unit"]) for r in persist_rows}
    assert legacy_paare == persist_paare
    for item in legacy["items"]:
        assert item["unit"] in {"g", "EL"}


# ─── Integration: Liste vor und nach einem Tausch ─────────────────────────

@pytest.fixture
async def db():
    from app.core.database import async_session_factory

    async with async_session_factory() as session:
        yield session
        await session.rollback()


async def _haushalt(db):
    suffix = uuid.uuid4().hex[:8]
    user = User(email=f"spr036_{suffix}@example.com", password_hash="x", display_name="SPR036")
    db.add(user)
    await db.flush()
    household = Household(
        name=f"SPR036-{suffix}", user_id=user.id,
        dietary_profile={"shopping_days": [6], "preferred_supermarket": "Rewe"},
    )
    db.add(household)
    await db.flush()
    db.add(Member(household_id=household.id, name="Erwachsener", allergies=[], is_active=True))
    await db.flush()
    return user, household


async def _rezept(db, household_id, title: str, zutaten):
    """zutaten: list[(name, category, qty, unit)]"""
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
    suffix = uuid.uuid4().hex[:6]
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


@pytest.mark.asyncio
async def test_liste_nach_tausch_hat_gleiche_formatierungsregeln(db):
    """Vor und nach dem Tausch: max. eine Nachkommastelle, saubere Einheiten."""
    user, household = await _haushalt(db)
    r_karotten = await _rezept(db, household.id, "Karottenpfanne", [
        ("Karotten", "Gemüse", 251.25, "g"),
        ("Tomatenmark", "Vorrat & Konserven", 10, "TL"),
    ])
    r_zwiebeln = await _rezept(db, household.id, "Zwiebelsuppe", [
        ("Zwiebeln", "Gemüse", 66.67, "g"),
    ])
    r_neu = await _rezept(db, household.id, "Ofengemüse", [
        ("Möhren", "Gemüse", 3.35, "Stück"),
        ("Naturjoghurt (3,5%)", "Milchprodukte & Eier", 3, "EL"),
    ])
    plan, weekly, slots = await _plan(db, household.id, [r_karotten, r_zwiebeln])

    weekly_full = await weekly_full_laden(db, weekly.id)
    gl = await generate_and_persist_grocery_list(
        weekly_full, db, household_id=household.id,
        monthly_plan_id=plan.id, week_number=51,
    )

    def _formatierte_zeilen(items):
        return [(i.ingredient.name, i.quantity_total, i.unit) for i in items]

    vorher = _formatierte_zeilen(await _items(db, gl.id))
    assert vorher, "Liste muss Einträge haben"

    from app.services.swap_service import swap_slot_recipe

    with patch(
        "app.services.swap_service._load_all_recipes_with_ingredients",
        return_value=[r_karotten, r_zwiebeln, r_neu],
    ):
        await swap_slot_recipe(
            db=db, user_id=str(user.id), plan_id=plan.id,
            slot_id=slots[1].id, requested_recipe_id=r_neu.id,
        )

    # Formatierung der (ggf. neu erzeugten) Wochenliste prüfen – ob dabei
    # dieselbe Listenzeile weiterverwendet wird, ist SPR-035.
    liste_nachher = (
        await db.execute(
            select(GroceryList).where(
                GroceryList.monthly_plan_id == plan.id, GroceryList.week_number == 51
            ).order_by(GroceryList.generated_at.desc()).limit(1)
        )
    ).scalars().first()
    nachher = _formatierte_zeilen(await _items(db, liste_nachher.id))
    assert nachher, "Liste muss nach dem Tausch noch Einträge haben"

    for name, qty, unit in vorher + nachher:
        assert _dezimale(qty) <= 1, (name, qty, unit)
        assert "+" not in str(unit), (name, qty, unit)
    # Keine Dubletten (Ei/Eier, Paprika/Paprikapulver …) nach dem Tausch
    namen = [n for n, _q, _u in nachher]
    assert len(namen) == len(set(namen)), namen
    # Tomatenmark bleibt in EL, nicht in TL
    tomate = [z for z in nachher if z[0].startswith("Tomatenmark")]
    assert tomate and tomate[0][2] == "EL", tomate


async def _items(db, list_id):
    from app.repositories.grocery import GroceryItemRepository

    return await GroceryItemRepository(db).get_by_list(list_id)


async def weekly_full_laden(db, weekly_id):
    from app.repositories.plan import WeeklyPlanRepository

    return await WeeklyPlanRepository(db).get_with_slots(weekly_id)
