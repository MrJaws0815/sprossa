"""SPR-045: Neuplanung mit `only_from_tomorrow`, `keep_swaps` und Undo.

Befund: "Aktualisieren" plante den ganzen Monat neu – vergangene Tage und
manuell getauschte Slots waren weg. Zusätzlich fehlte ein Undo.

Regeln:
* `only_from_tomorrow=true`: vergangene Tage und die laufende Woche bleiben
  unverändert, neu geplant wird ab nächster Woche.
* `keep_swaps=true`: manuell getauschte Slots bleiben erhalten.
* Der alte Planstand wird 24 h gehalten und ist per
  `POST /plans/{id}/restore` wiederherstellbar.

    cd backend && ../venv/bin/python -m pytest tests/test_spr045_neuplanung.py -v
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import select, text

from app.core.database import async_session_factory
from app.models.database import (
    Household,
    Ingredient,
    MealSlot,
    Member,
    MonthlyPlan,
    PlanSnapshot,
    Recipe,
    RecipeIngredient,
    User,
    WeeklyPlan,
)
from app.routes.family import generate_plan, restore_plan
from app.schemas.api import MonthlyPlanCreate


def _haushalts_ende() -> date:
    """Sonntag der laufenden Woche (Ende des geschützten Zeitraums)."""
    heute = date.today()
    return heute + timedelta(days=7 - heute.isoweekday())


@pytest.fixture
async def db():
    async with async_session_factory() as session:
        yield session
        await session.rollback()


@pytest.fixture
async def haushalt(db):
    suffix = uuid.uuid4().hex[:8]
    user = User(
        email=f"spr045_{suffix}@example.com",
        password_hash="x",
        display_name="SPR045",
    )
    db.add(user)
    await db.flush()
    household = Household(
        name=f"SPR045-{suffix}",
        user_id=user.id,
        dietary_profile={
            "shopping_frequency": "1x_woche",
            "shopping_days": [6],
            "preferred_supermarket": "Rewe",
        },
    )
    db.add(household)
    await db.flush()
    db.add(
        Member(household_id=household.id, name="Erwachsener", age=35, is_active=True)
    )

    zutaten = []
    for name, cat in [
        ("Karotten", "vegetables"),
        ("Kartoffeln", "vegetables"),
        ("Hähnchen", "meat"),
        ("Sahne", "dairy"),
        ("Mehl", "grains"),
        ("Butter", "dairy"),
        ("Tomaten", "vegetables"),
        ("Reis", "grains"),
    ]:
        ing = Ingredient(
            name=f"{name}_{suffix}", category=cat, unit_default="g"
        )
        db.add(ing)
        zutaten.append(ing)
    await db.flush()

    rezepte = []
    for i in range(8):
        recipe = Recipe(
            household_id=household.id,
            title=f"SPR045-Gericht {i + 1}",
            servings=4,
            cook_once_eat_twice=(i < 2),
            tags=["schnell"],
        )
        db.add(recipe)
        await db.flush()
        for j in range(2):
            db.add(
                RecipeIngredient(
                    recipe_id=recipe.id,
                    ingredient_id=zutaten[(i * 2 + j) % len(zutaten)].id,
                    quantity=200.0,
                    unit="g",
                )
            )
        rezepte.append(recipe)
    await db.flush()
    await db.commit()

    yield {
        "user": user,
        "household": household,
        "recipes": rezepte,
        "suffix": suffix,
    }

    hid, uid = household.id, user.id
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
    await db.execute(text("DELETE FROM plan_snapshots WHERE household_id = :hid"), {"hid": hid})
    await db.execute(text("DELETE FROM monthly_plans WHERE household_id = :hid"), {"hid": hid})
    await db.execute(
        text(
            "DELETE FROM recipe_ingredients WHERE recipe_id IN "
            "(SELECT id FROM recipes WHERE household_id = :hid)"
        ),
        {"hid": hid},
    )
    await db.execute(text("DELETE FROM recipes WHERE household_id = :hid"), {"hid": hid})
    await db.execute(text("DELETE FROM ingredients WHERE name LIKE :p"), {"p": f"%_{suffix}"})
    await db.execute(text("DELETE FROM members WHERE household_id = :hid"), {"hid": hid})
    await db.execute(text("DELETE FROM households WHERE id = :hid"), {"hid": hid})
    await db.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": uid})
    await db.commit()


async def _slots(db, plan_id) -> dict[date, dict]:
    rows = (
        await db.execute(
            select(MealSlot)
            .join(WeeklyPlan, MealSlot.weekly_plan_id == WeeklyPlan.id)
            .where(WeeklyPlan.monthly_plan_id == plan_id)
            .order_by(MealSlot.date)
        )
    ).scalars().all()
    return {
        s.date: {
            "recipe_id": s.recipe_id,
            "servings_multiplier": s.servings_multiplier,
            "is_repeat": s.is_repeat,
            "swapped": s.manually_swapped_at,
        }
        for s in rows
        if s.date is not None
    }


async def _generieren(db, user_id, **flags):
    body = MonthlyPlanCreate(
        month=date.today().month, year=date.today().year, **flags
    )
    return await generate_plan(body=body, user_id=str(user_id), db=db)


@pytest.mark.asyncio
async def test_undo_snapshot_wird_angelegt(db, haushalt):
    """Nach einer Neuplanung existiert ein 24-h-Snapshot des alten Stands."""
    erste = await _generieren(db, haushalt["user"].id)
    assert erste["undo"]["available"] is False  # erster Plan: nichts zu sichern

    zweite = await _generieren(db, haushalt["user"].id, reshuffle=True)
    assert zweite["undo"]["available"] is True
    assert zweite["undo"]["expires_in_hours"] == 24

    snapshot = (
        await db.execute(
            select(PlanSnapshot).where(
                PlanSnapshot.monthly_plan_id == uuid.UUID(zweite["plan_id"])
            )
        )
    ).scalars().first()
    assert snapshot is not None
    assert snapshot.payload["weeks"], "Snapshot muss Wochen/Slots enthalten"


@pytest.mark.asyncio
async def test_only_from_tomorrow_und_keep_swaps(db, haushalt):
    """AK: vergangene Tage identisch, getauschter Slot bleibt bei keep_swaps."""
    uid = haushalt["user"].id
    erste = await _generieren(db, uid)
    plan_id = uuid.UUID(erste["plan_id"])
    vorher = await _slots(db, plan_id)
    assert vorher, "Erster Plan muss Slots haben"

    ende = _haushalts_ende()
    # Einen Slot NACH der laufenden Woche manuell tauschen.
    from sqlalchemy.orm import selectinload  # noqa: F401

    ziel_datum = next(
        (d for d in sorted(vorher) if d > ende), None
    )
    assert ziel_datum is not None, "Plan braucht Slots nach der laufenden Woche"
    ziel = (
        await db.execute(
            select(MealSlot)
            .join(WeeklyPlan, MealSlot.weekly_plan_id == WeeklyPlan.id)
            .where(
                WeeklyPlan.monthly_plan_id == plan_id,
                MealSlot.date == ziel_datum,
            )
        )
    ).scalars().first()
    assert ziel is not None
    altes_rezept = ziel.recipe_id
    neues_rezept = next(
        r.id for r in haushalt["recipes"] if r.id != altes_rezept
    )
    ziel.recipe_id = neues_rezept
    await db.commit()
    await db.refresh(ziel)
    assert ziel.manually_swapped_at is not None, "Tausch muss markiert werden"

    zweite = await _generieren(
        db, uid, reshuffle=True, only_from_tomorrow=True, keep_swaps=True
    )
    assert zweite["kept_days"] >= 1
    assert zweite["kept_swaps"] >= 1

    nachher = await _slots(db, plan_id)
    # Vergangene Tage und laufende Woche: identische Rezepte.
    for d, s in vorher.items():
        if d <= ende:
            assert nachher[d]["recipe_id"] == s["recipe_id"], d
    # Getauschter Slot (nach der laufenden Woche) bleibt erhalten.
    assert nachher[ziel_datum]["recipe_id"] == neues_rezept


@pytest.mark.asyncio
async def test_restore_stellt_alten_plan_wieder_her(db, haushalt):
    """AK: Restore bringt exakt den Stand vor der Neuplanung zurück."""
    uid = haushalt["user"].id
    erste = await _generieren(db, uid)
    plan_id = uuid.UUID(erste["plan_id"])
    vorher = await _slots(db, plan_id)

    await _generieren(db, uid, reshuffle=True)

    ergebnis = await restore_plan(plan_id=plan_id, user_id=str(uid), db=db)
    assert ergebnis["restored"] is True
    assert ergebnis["meal_slots_total"] == len(vorher)

    nachher = await _slots(db, plan_id)
    assert set(nachher) == set(vorher)
    for d, s in vorher.items():
        assert nachher[d]["recipe_id"] == s["recipe_id"], d
        assert nachher[d]["is_repeat"] == s["is_repeat"], d

    # Snapshot ist verbraucht → zweiter Restore ohne Stand.
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as fehler:
        await restore_plan(plan_id=plan_id, user_id=str(uid), db=db)
    assert fehler.value.status_code == 404


@pytest.mark.asyncio
async def test_snapshot_laeuft_nach_24h_ab(db, haushalt):
    """Abgelaufene Snapshots sind nicht mehr wiederherstellbar."""
    uid = haushalt["user"].id
    erste = await _generieren(db, uid)
    await _generieren(db, uid, reshuffle=True)
    plan_id = uuid.UUID(erste["plan_id"])

    snapshot = (
        await db.execute(
            select(PlanSnapshot).where(PlanSnapshot.monthly_plan_id == plan_id)
        )
    ).scalars().first()
    from datetime import UTC, datetime

    snapshot.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await db.commit()

    from fastapi import HTTPException

    with pytest.raises(HTTPException) as fehler:
        await restore_plan(plan_id=plan_id, user_id=str(uid), db=db)
    assert fehler.value.status_code == 404
