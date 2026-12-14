"""SPR-048: Einkaufs-Archiv nach (ISO-Jahr, KW) statt KW allein.

Befund: Das Frontend sortierte/filterte nur nach `week_number`. Die
Januar-2027-Listen (KW 1–4) haben kleinere KW-Zahlen als die Dezember-Listen
(KW 50–53) und landeten deshalb im "Archiv (ältere Wochen)" statt vorn.

Backend liefert jetzt:
* `is_archive` serverseitig – nur wenn die Woche komplett vorbei ist
  (`covers_until < heute`), nicht nur weil die KW-Zahl kleiner ist.
* Sortierung absteigend nach Einkaufstag, dann (ISO-Jahr, KW).

    cd backend && ../venv/bin/python -m pytest tests/test_spr048_archiv.py -v
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import text

from app.core.database import async_session_factory
from app.models.database import (
    GroceryItem,
    GroceryList,
    Household,
    Ingredient,
    MealSlot,
    MonthlyPlan,
    Recipe,
    User,
    WeeklyPlan,
)
from app.routes.family import list_grocery_lists


@pytest.fixture
async def db():
    async with async_session_factory() as session:
        yield session
        await session.rollback()


async def _liste(
    db,
    household,
    recipe,
    gericht_zutat,
    *,
    jahr: int,
    monat: int,
    woche_start: date,
    kw: int,
    generated_at=None,
):
    """Legt einen Mini-Plan mit einer Einkaufsliste an."""
    plan = MonthlyPlan(
        household_id=household.id, month=monat, year=jahr, status="draft"
    )
    db.add(plan)
    await db.flush()
    weekly = WeeklyPlan(
        household_id=household.id,
        monthly_plan_id=plan.id,
        week_number=1,
        start_date=woche_start,
    )
    db.add(weekly)
    await db.flush()
    for i in range(7):
        db.add(
            MealSlot(
                weekly_plan_id=weekly.id,
                day_of_week=i + 1,
                date=woche_start + timedelta(days=i),
                meal_type="dinner",
                recipe_id=recipe.id,
                servings_multiplier=1.0,
                is_repeat=False,
            )
        )
    gl = GroceryList(
        household_id=household.id,
        monthly_plan_id=plan.id,
        week_number=kw,
        is_master_list=False,
    )
    if generated_at is not None:
        gl.generated_at = generated_at
    db.add(gl)
    await db.flush()
    db.add(
        GroceryItem(
            grocery_list_id=gl.id,
            ingredient_id=gericht_zutat.id,
            quantity_total=500.0,
            unit="g",
            is_checked=False,
            category_override="vegetables",
        )
    )
    await db.flush()
    return plan, gl


@pytest.fixture
async def archiv_haushalt(db):
    suffix = uuid.uuid4().hex[:8]
    user = User(
        email=f"spr048_{suffix}@example.com",
        password_hash="x",
        display_name="SPR048",
    )
    db.add(user)
    await db.flush()
    household = Household(
        name=f"SPR048-{suffix}",
        user_id=user.id,
        dietary_profile={"shopping_frequency": "1x_woche", "shopping_days": [6]},
    )
    db.add(household)
    await db.flush()
    recipe = Recipe(
        household_id=household.id, title=f"SPR048-Gericht {suffix}", servings=4
    )
    db.add(recipe)
    await db.flush()
    zutat = Ingredient(name=f"Karotten_{suffix}", category="vegetables")
    db.add(zutat)
    await db.flush()
    await db.commit()

    yield {"user": user, "household": household, "recipe": recipe, "zutat": zutat}

    hid = household.id
    await db.execute(
        text(
            "DELETE FROM grocery_items WHERE grocery_list_id IN "
            "(SELECT id FROM grocery_lists WHERE household_id = :hid)"
        ),
        {"hid": hid},
    )
    await db.execute(text("DELETE FROM grocery_lists WHERE household_id = :hid"), {"hid": hid})
    await db.execute(
        text(
            "DELETE FROM meal_slots WHERE weekly_plan_id IN "
            "(SELECT id FROM weekly_plans WHERE household_id = :hid)"
        ),
        {"hid": hid},
    )
    await db.execute(text("DELETE FROM weekly_plans WHERE household_id = :hid"), {"hid": hid})
    await db.execute(text("DELETE FROM monthly_plans WHERE household_id = :hid"), {"hid": hid})
    await db.execute(text("DELETE FROM recipes WHERE household_id = :hid"), {"hid": hid})
    await db.execute(text("DELETE FROM ingredients WHERE name = :n"), {"n": zutat.name})
    await db.execute(text("DELETE FROM households WHERE id = :hid"), {"hid": hid})
    await db.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": user.id})
    await db.commit()


@pytest.mark.asyncio
async def test_januar_2027_nicht_im_archiv_kw50_schon(db, archiv_haushalt):
    """AK: Januar-2027-Listen nicht im Archiv; KW 50/2026 schon."""
    hh = archiv_haushalt
    # KW 50/2026: 07.–13.12.2026 – komplett vorbei.
    _, alt = await _liste(
        db, hh["household"], hh["recipe"], hh["zutat"],
        jahr=2026, monat=12, woche_start=date(2026, 12, 7), kw=50,
    )
    # KW 1/2027: 04.–10.01.2027 – Zukunft, obwohl KW-Zahl klein.
    _, neu = await _liste(
        db, hh["household"], hh["recipe"], hh["zutat"],
        jahr=2027, monat=1, woche_start=date(2027, 1, 4), kw=1,
    )
    await db.commit()

    listen = await list_grocery_lists(user_id=str(hh["user"].id), db=db)
    nach_id = {x.id: x for x in listen}

    januar = nach_id[neu.id]
    dezember = nach_id[alt.id]
    assert januar.iso_year == 2027 and januar.week_number == 1
    assert januar.is_archive is False, "Januar-2027-Liste gehört nicht ins Archiv"
    assert dezember.is_archive is True, "KW 50/2026 ist komplett vorbei"

    # Sortierung: Zukunft (Januar 2027) steht vor der alten Woche.
    ids = [x.id for x in listen]
    assert ids.index(neu.id) < ids.index(alt.id)


@pytest.mark.asyncio
async def test_sortiert_nach_jahr_nicht_nur_kw(db, archiv_haushalt):
    """KW 1 aus 2026 und KW 1 aus 2027 sind verschiedene Wochen."""
    hh = archiv_haushalt
    _, alt = await _liste(
        db, hh["household"], hh["recipe"], hh["zutat"],
        jahr=2026, monat=1, woche_start=date(2025, 12, 29), kw=1,
    )
    _, neu = await _liste(
        db, hh["household"], hh["recipe"], hh["zutat"],
        jahr=2027, monat=1, woche_start=date(2027, 1, 4), kw=1,
    )
    await db.commit()

    listen = await list_grocery_lists(user_id=str(hh["user"].id), db=db)
    ids = [x.id for x in listen]
    assert ids.index(neu.id) < ids.index(alt.id)
    assert all(gl.iso_year is not None for gl in listen)


@pytest.mark.asyncio
async def test_laufende_woche_ist_kein_archiv(db, archiv_haushalt):
    """Eine Liste, deren Woche noch läuft oder beginnt, ist kein Archiv."""
    hh = archiv_haushalt
    heute = date.today()
    montag = heute - timedelta(days=heute.weekday())
    _, laufend = await _liste(
        db, hh["household"], hh["recipe"], hh["zutat"],
        jahr=heute.year, monat=heute.month, woche_start=montag,
        kw=montag.isocalendar()[1],
    )
    await db.commit()

    listen = await list_grocery_lists(user_id=str(hh["user"].id), db=db)
    treffer = next(x for x in listen if x.id == laufend.id)
    assert treffer.is_archive is False
