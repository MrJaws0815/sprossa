"""SPR-006 / SPR-037: Einkaufstag liegt VOR den Gerichten, die er versorgt.

Befund (E2E 14.12.2026): Liste "Einkauf Sa 19.12. – für Sa–Fr" enthielt die
Zutaten für Mo 14.12.–So 20.12. – der Einkauf lag also nach den Gerichten.
Systematisch in KW 51/52/53/1.

Regel: Einkaufsdatum = jüngster Einkaufstag am oder vor der frühesten
Mahlzeit der Liste. Sa 12.12. für 14.–20.12.

    cd backend && ../venv/bin/python -m pytest tests/test_spr006_einkaufsdatum.py -v
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta

import pytest

from app.models.database import (
    GroceryList,
    Household,
    Ingredient,
    MealSlot,
    Member,
    MonthlyPlan,
    Recipe,
    User,
    WeeklyPlan,
)
from app.services.grocery_engine import (
    compute_shopping_date,
    schedule_for_grocery_list,
    shopping_days_from_profile,
)

SAMSTAG = [6]
MONTAG = [1]


def _woche(start: date) -> list[date]:
    return [start + timedelta(days=i) for i in range(7)]


# ─── Unit-Tests: Wochen-, Monats- und Jahresgrenzen ────────────────────────

@pytest.mark.parametrize(
    "start,erwartet",
    [
        # KW 51: Mo 14.12. – So 20.12. → Einkauf Sa 12.12.
        (date(2026, 12, 14), date(2026, 12, 12)),
        # KW 52: Mo 21.12. – So 27.12. → Einkauf Sa 19.12.
        (date(2026, 12, 21), date(2026, 12, 19)),
        # KW 53: Mo 28.12. – So 03.01. → Samstag 26.12. ist 2. Weihnachtstag,
        # deshalb seit SPR-007 auf Do 24.12. vorgezogen.
        (date(2026, 12, 28), date(2026, 12, 24)),
        # KW 1/2027: Mo 04.01. – So 10.01. → Einkauf Sa 02.01.2027
        (date(2027, 1, 4), date(2027, 1, 2)),
        # Monatsgrenze: Woche ab Mo 30.11.2026 → Einkauf Sa 28.11.2026
        (date(2026, 11, 30), date(2026, 11, 28)),
    ],
)
def test_einkaufsdatum_liegt_vor_der_woche(start: date, erwartet: date) -> None:
    assert compute_shopping_date(_woche(start), SAMSTAG) == erwartet


def test_alle_gerichte_liegen_am_oder_nach_dem_einkaufstag() -> None:
    """AK von SPR-006 als Eigenschaft über mehrere Wochen."""
    for start in (
        date(2026, 11, 30),
        date(2026, 12, 7),
        date(2026, 12, 14),
        date(2026, 12, 21),
        date(2026, 12, 28),
        date(2027, 1, 4),
        date(2027, 1, 25),
    ):
        gerichte = _woche(start)
        einkauf = compute_shopping_date(gerichte, SAMSTAG)
        assert einkauf is not None
        assert all(g >= einkauf for g in gerichte), (start, einkauf)
        # Der Einkauf liegt höchstens 6 Tage vor dem ersten Gericht.
        assert (min(gerichte) - einkauf).days <= 6


def test_einkaufstag_montag_bleibt_am_ersten_gericht() -> None:
    gerichte = _woche(date(2026, 12, 14))
    assert compute_shopping_date(gerichte, MONTAG) == date(2026, 12, 14)


def test_mehrere_einkaufstage_je_segment() -> None:
    """Mi+Sa: Segment Mo–Di wird vom Samstag davor versorgt."""
    assert compute_shopping_date([date(2026, 12, 14), date(2026, 12, 15)], [3, 6]) == date(2026, 12, 12)
    assert compute_shopping_date([date(2026, 12, 16)], [3, 6]) == date(2026, 12, 16)


def test_ohne_einkaufstag_oder_gerichte_kein_datum() -> None:
    assert compute_shopping_date([date(2026, 12, 14)], []) is None
    assert compute_shopping_date([], SAMSTAG) is None


def test_shopping_days_aus_profil() -> None:
    assert shopping_days_from_profile({"shopping_days": [6]}) == [6]
    assert shopping_days_from_profile({"shopping_day": "6"}) == [6]
    assert shopping_days_from_profile({"shopping_days": [6, 3, 6]}) == [3, 6]
    assert shopping_days_from_profile({}) == []
    assert shopping_days_from_profile(None) == []


# ─── Integration: gespeicherte Liste trägt den richtigen Einkaufstag ───────

@pytest.fixture
async def db():
    from app.core.database import async_session_factory

    async with async_session_factory() as session:
        yield session
        await session.rollback()


async def _wochenplan_mit_gerichten(db, start: date, *, kalenderwoche: int):
    suffix = uuid.uuid4().hex[:8]
    user = User(
        email=f"spr006_{suffix}@example.com",
        password_hash="x",
        display_name="SPR006",
    )
    db.add(user)
    await db.flush()
    household = Household(
        name=f"SPR006-{suffix}",
        user_id=user.id,
        dietary_profile={"shopping_days": [6]},
    )
    db.add(household)
    await db.flush()
    db.add(Member(household_id=household.id, name="Erwachsener", allergies=[], is_active=True))
    await db.flush()

    recipe = Recipe(household_id=household.id, title=f"Gericht {suffix}", servings=4)
    db.add(recipe)
    await db.flush()
    zutat = Ingredient(name=f"Karotten_{suffix}", category="Gemüse", unit_default="g")
    db.add(zutat)
    await db.flush()

    plan = MonthlyPlan(
        household_id=household.id, month=start.month, year=start.year,
        status="draft", total_portions=2.0,
    )
    db.add(plan)
    await db.flush()
    weekly = WeeklyPlan(
        household_id=household.id, monthly_plan_id=plan.id,
        week_number=1, start_date=start,
    )
    db.add(weekly)
    await db.flush()
    for i in range(7):
        db.add(MealSlot(
            weekly_plan_id=weekly.id,
            day_of_week=i + 1,
            date=start + timedelta(days=i),
            meal_type="dinner",
            recipe_id=recipe.id,
            servings_multiplier=1.0,
            is_repeat=False,
        ))
    await db.flush()

    gl = GroceryList(
        household_id=household.id, monthly_plan_id=plan.id,
        week_number=kalenderwoche, is_master_list=False,
    )
    db.add(gl)
    await db.flush()
    return user, household, weekly, gl


@pytest.mark.asyncio
async def test_liste_traegt_einkaufstag_vor_den_gerichten(db):
    """KW 51/2026: Liste 14.–20.12. trägt Sa 12.12., nicht Sa 19.12."""
    user, household, weekly, gl = await _wochenplan_mit_gerichten(
        db, date(2026, 12, 14), kalenderwoche=51
    )
    schedule = await schedule_for_grocery_list(
        db, gl, shopping_days_from_profile(household.dietary_profile)
    )
    assert schedule["covers_from"] == date(2026, 12, 14)
    assert schedule["covers_until"] == date(2026, 12, 20)
    assert schedule["shopping_date"] == date(2026, 12, 12)
    # AK: kein Gericht liegt vor dem Einkaufstag.
    assert schedule["shopping_date"] <= schedule["covers_from"]

    # Und die API liefert das Datum (Frontend-Kopfzeile "Einkauf Sa 12.12.").
    from app.routes.family import get_grocery_list, list_grocery_lists

    einzeln = await get_grocery_list(gl.id, user_id=str(user.id), db=db)
    assert einzeln.shopping_date == date(2026, 12, 12)
    assert einzeln.covers_from == date(2026, 12, 14)
    alle = await list_grocery_lists(user_id=str(user.id), db=db)
    treffer = [x for x in alle if x.id == gl.id]
    assert treffer and treffer[0].shopping_date == date(2026, 12, 12)


@pytest.mark.asyncio
async def test_liste_ueber_den_jahreswechsel(db):
    """KW 53/2026 → Samstag 26.12. ist Feiertag, Einkauf Do 24.12.2026."""
    user, household, weekly, gl = await _wochenplan_mit_gerichten(
        db, date(2026, 12, 28), kalenderwoche=53
    )
    schedule = await schedule_for_grocery_list(
        db, gl, shopping_days_from_profile(household.dietary_profile)
    )
    assert schedule["shopping_date"] == date(2026, 12, 24)
    assert schedule["shopping_date_unshifted"] == date(2026, 12, 26)
    assert schedule["shopping_date_shifted_reason"] == "feiertag"
    assert schedule["shopping_date_holiday"] == "2. Weihnachtstag"
    assert schedule["covers_from"] == date(2026, 12, 28)
    assert schedule["covers_until"] == date(2027, 1, 3)
