"""S-01: Jeder MealSlot traegt sein Kalenderdatum.

Bug: Das Dashboard verglich Wochentags-NAMEN ("Montag") statt Datumsangaben.
An Monatsgrenzen (Novemberplan laeuft bis 6.12., Dezemberplan beginnt am 30.11.)
zeigte "Heute" dadurch das Gericht der falschen Woche, und Altplaene
beschrifteten den 29.11. (Sonntag) als "Montag".

Diese Tests sichern:
  * der Generator setzt `date` = Wochenstart + (Wochentag - 1),
  * innerhalb eines Plans hat kein Datum zwei Slots,
  * der Wochenstart ist Montag-aligned (Dez 2026 -> 30.11.2026),
  * die Tagesabfrage bevorzugt bei Ueberschneidung den neueren Plan.
"""
import uuid
from datetime import date, timedelta

import pytest

from app.services.plan_generator import (
    GeneratorConfig,
    generate_and_persist_monthly_plan,
    generate_balanced_weekly_slots,
    weeks_in_month,
)
from app.models.database import (
    Household, Ingredient, MealSlot, MonthlyPlan, Recipe, RecipeIngredient,
    User, WeeklyPlan,
)
from app.core.database import async_session_factory
from app.services.today import find_slot_for_date


class FakeRecipe:
    def __init__(self, n: int, cook_once: bool = False):
        self.id = uuid.uuid4()
        self.title = f"Gericht {n}"
        self.servings = 4.0
        self.cook_once_eat_twice = cook_once
        self.tags: list[str] = []


# ── Reine Logik ────────────────────────────────────────────────────────────

def test_balanced_weekly_slots_setzen_datum():
    """date == start_date + (day_of_week - 1), luecken- und dublettenfrei."""
    recipes = [FakeRecipe(i, cook_once=(i < 2)) for i in range(20)]
    start = date(2026, 11, 30)  # Montag
    slots = generate_balanced_weekly_slots(
        week_number=1,
        start_date=start,
        available_recipes=recipes,
        cook_once_ids=[r.id for r in recipes if r.cook_once_eat_twice],
        recipe_map={r.id: r for r in recipes},
        total_portions=4.0,
        cook_once_enabled=True,
        cook_once_count=2,
    )

    assert len(slots) == 7
    daten = [s["date"] for s in slots]
    assert len(set(daten)) == 7, f"Doppelte Daten in einer Woche: {daten}"
    for s in slots:
        assert s["date"] == start + timedelta(days=s["day_of_week"] - 1)
    # Samstag/Sonntag der Woche
    assert max(daten) == start + timedelta(days=6)


def test_dezember_2026_startet_am_30_11():
    """Die erste Planwoche beginnt am Montag der Woche mit dem 1. (F-03/S-01)."""
    assert weeks_in_month(12, 2026) == 5
    erster = date(2026, 12, 1)
    first_day = erster - timedelta(days=erster.weekday())
    assert first_day == date(2026, 11, 30)
    assert first_day.weekday() == 0


# ── Mit Datenbank ──────────────────────────────────────────────────────────

@pytest.fixture
async def db():
    """Eine gemeinsame Session für Fixture und Test (kein Commit nötig)."""
    async with async_session_factory() as session:
        yield session
        await session.rollback()


@pytest.fixture
async def haushalt_mit_rezepten(db):
    suffix = uuid.uuid4().hex[:6]
    user = User(email=f"datum_{suffix}@test.de", password_hash="x", display_name="Datum")
    db.add(user)
    await db.flush()
    household = Household(name=f"Haushalt {suffix}", user_id=user.id)
    db.add(household)
    await db.flush()

    ing = Ingredient(name=f"Zutat_{suffix}", category="vegetables", unit_default="g")
    db.add(ing)
    await db.flush()

    recipes = []
    for i in range(8):
        r = Recipe(
            household_id=household.id,
            title=f"Datumstest {i + 1}",
            servings=4,
            cook_once_eat_twice=(i < 3),
            tags=["schnell"],
        )
        db.add(r)
        await db.flush()
        db.add(RecipeIngredient(
            recipe_id=r.id, ingredient_id=ing.id, quantity=100.0, unit="g",
        ))
        recipes.append(r)
    await db.flush()

    return {"user": user, "household": household, "recipes": recipes}


@pytest.mark.asyncio
async def test_generierter_plan_hat_eindeutige_daten(db, haushalt_mit_rezepten):
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    config = GeneratorConfig(
        household_id=haushalt_mit_rezepten["household"].id,
        month=12,
        year=2026,
        member_ids=[],
        recipe_ids=[r.id for r in haushalt_mit_rezepten["recipes"]],
        cook_once_eat_twice_count=2,
        meals_per_week=5,
    )
    monthly = await generate_and_persist_monthly_plan(config, db)
    await db.flush()

    monthly = (
        await db.execute(
            select(MonthlyPlan)
            .where(MonthlyPlan.id == monthly.id)
            .options(
                selectinload(MonthlyPlan.weekly_plans).selectinload(WeeklyPlan.meal_slots)
            )
        )
    ).scalar_one()

    alle_daten: list[date] = []
    for wp in monthly.weekly_plans:
        assert wp.start_date.weekday() == 0, (
            f"Woche {wp.week_number} startet nicht am Montag: {wp.start_date}"
        )
        for slot in wp.meal_slots:
            assert slot.date is not None, "Jeder Slot braucht ein Datum"
            assert slot.date == wp.start_date + timedelta(days=slot.day_of_week - 1)
            alle_daten.append(slot.date)

    assert len(alle_daten) == len(set(alle_daten)), (
        "Ein Datum darf innerhalb eines Plans nur einen Slot haben"
    )
    assert min(alle_daten) == date(2026, 11, 30)


@pytest.mark.asyncio
async def test_tagesabfrage_bevorzugt_neueren_plan(db, haushalt_mit_rezepten):
    """Der 30.11. liegt in November- UND Dezemberplan -> Dezember gewinnt."""
    from sqlalchemy import select

    hh = haushalt_mit_rezepten["household"]
    recipe_ids = [r.id for r in haushalt_mit_rezepten["recipes"]]

    for month in (11, 12):
        config = GeneratorConfig(
            household_id=hh.id,
            month=month,
            year=2026,
            member_ids=[],
            recipe_ids=recipe_ids,
            cook_once_eat_twice_count=2,
            meals_per_week=5,
        )
        await generate_and_persist_monthly_plan(config, db)
    await db.flush()

    # Sicherstellen, dass beide Plaene den 30.11. enthalten.
    treffer = await find_slot_for_date(db, [hh.id], date(2026, 11, 30))
    assert treffer is not None

    dez_plan = (
        await db.execute(
            select(MonthlyPlan).where(
                MonthlyPlan.household_id == hh.id,
                MonthlyPlan.month == 12,
                MonthlyPlan.year == 2026,
            )
        )
    ).scalar_one()
    dez_recipes = set(
        (
            await db.execute(
                select(MealSlot.recipe_id)
                .join(WeeklyPlan, WeeklyPlan.id == MealSlot.weekly_plan_id)
                .where(
                    WeeklyPlan.monthly_plan_id == dez_plan.id,
                    MealSlot.date == date(2026, 11, 30),
                )
            )
        ).scalars().all()
    )
    assert dez_recipes, "Dezemberplan muss den 30.11. enthalten"
    assert treffer.recipe_id in dez_recipes, (
        "Am 30.11. muss der Dezemberplan (neuerer Plan) gewinnen"
    )


@pytest.mark.asyncio
async def test_tagesabfrage_ohne_plan_liefert_none(db, haushalt_mit_rezepten):
    hh = haushalt_mit_rezepten["household"]
    assert await find_slot_for_date(db, [hh.id], date(2030, 1, 1)) is None
    assert await find_slot_for_date(db, [], date(2026, 11, 30)) is None
