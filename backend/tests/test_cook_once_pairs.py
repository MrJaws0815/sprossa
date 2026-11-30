"""S-02: Cook-Once-Paare - genau N Kochtage, Reste-Tag am Folgetag.

Befund (Beta-Review): In manchen Wochen standen **drei** Reste-Tage, und der
Reste-Tag lag nicht am Folgetag des Kochtags. Ursache: Ein Cook-Once-Rezept
konnte auch auf einem normalen Tag landen und erzeugte dort ein drittes Paar;
der Ausweich-Mechanismus schob den Reste-Tag dann auf einen spaeteren Tag.

Diese Tests sichern:
  * genau N Kochtage pro Woche (Default 2),
  * der Reste-Tag ist der Folgetag des Kochtags (Mo/Di + Mi/Do),
  * kein Cook-Once-Rezept auf einem normalen Tag (solange Alternativen da sind),
  * im Monatsplan wiederholt sich kein Cook-Once-Rezept beliebig oft.
"""
import uuid
from datetime import date

from app.services.plan_generator import (
    GeneratorConfig,
    generate_and_persist_monthly_plan,
    generate_balanced_weekly_slots,
)


class FakeRecipe:
    def __init__(self, n: int, cook_once: bool = False):
        self.id = uuid.uuid4()
        self.title = f"Gericht {n}"
        self.servings = 4.0
        self.cook_once_eat_twice = cook_once
        self.tags: list[str] = []


def _woche(cook_once_count: int = 2, start: date = date(2026, 11, 30), n_cook_once: int = 12):
    recipes = [
        FakeRecipe(i, cook_once=(i < n_cook_once)) for i in range(30)
    ]
    return generate_balanced_weekly_slots(
        week_number=1,
        start_date=start,
        available_recipes=recipes,
        cook_once_ids=[r.id for r in recipes if r.cook_once_eat_twice],
        recipe_map={r.id: r for r in recipes},
        total_portions=4.0,
        cook_once_enabled=True,
        cook_once_count=cook_once_count,
    ), {r.id: r for r in recipes}


def test_genau_zwei_kochtage_und_zwei_restetage():
    slots, _ = _woche(cook_once_count=2)
    koch = [s for s in slots if s.get("cook_once_tag")]
    reste = [s for s in slots if s.get("is_repeat")]
    assert len(slots) == 7
    assert len(koch) == 2, f"Genau 2 Kochtage erwartet, waren {len(koch)}"
    assert len(reste) == 2, f"Genau 2 Reste-Tage erwartet, waren {len(reste)}"


def test_reste_tag_ist_der_folgetag():
    slots, _ = _woche(cook_once_count=2)
    koch_tage = {s["day_of_week"] for s in slots if s.get("cook_once_tag")}
    reste_tage = {s["day_of_week"]: s for s in slots if s.get("is_repeat")}
    assert koch_tage == {1, 3}, f"Kochtage Mo+Mi erwartet, waren {sorted(koch_tage)}"
    for tag, slot in reste_tage.items():
        assert tag - 1 in koch_tage, (
            f"Reste-Tag {tag} liegt nicht am Folgetag eines Kochtags {sorted(koch_tage)}"
        )
        # Der Reste-Tag traegt dasselbe Gericht wie der Kochtag davor.
        koch_slot = next(s for s in slots if s["day_of_week"] == tag - 1)
        assert slot["recipe_id"] == koch_slot["recipe_id"]


def test_kein_cook_once_auf_normalem_tag():
    """Sonst entsteht ein drittes Paar und der Reste-Tag rutscht weg."""
    slots, recipe_map = _woche(cook_once_count=2, n_cook_once=8)
    cook_once_ids = {r.id for r in recipe_map.values() if r.cook_once_eat_twice}
    for s in slots:
        if s["day_of_week"] in (1, 3):  # reservierte Kochtage
            continue
        if s.get("is_repeat"):
            continue
        assert s["recipe_id"] not in cook_once_ids, (
            f"Cook-Once-Rezept auf Tag {s['day_of_week']} - erzeugt ein drittes Paar"
        )


def test_ohne_cook_once_keine_paare():
    # Ohne Cook-Once-Rezepte im Pool gibt es keine Koch-/Reste-Tage.
    slots, _ = _woche(cook_once_count=0, n_cook_once=0)
    assert not [s for s in slots if s.get("is_repeat")]
    assert not [s for s in slots if s.get("cook_once_tag")]
    assert len(slots) == 7


def test_drei_kochtage_wenn_konfiguriert():
    """3 Cook-Once-Paare nur, wenn ausdruecklich so konfiguriert."""
    slots, _ = _woche(cook_once_count=3, n_cook_once=12)
    assert len([s for s in slots if s.get("cook_once_tag")]) == 3
    reste_tage = sorted(s["day_of_week"] for s in slots if s.get("is_repeat"))
    assert reste_tage == [2, 4, 6], f"Reste-Tage direkt nach Kochtag erwartet: {reste_tage}"


# ── Monatsplan: Wiederholung ueber die Wochen ──────────────────────────────

import pytest  # noqa: E402

from app.core.database import async_session_factory  # noqa: E402
from app.models.database import (  # noqa: E402
    Household, Ingredient, MealSlot, MonthlyPlan, Recipe, RecipeIngredient,
    User, WeeklyPlan,
)


@pytest.fixture
async def db():
    async with async_session_factory() as session:
        yield session
        await session.rollback()


@pytest.fixture
async def haushalt_mit_cook_once(db):
    suffix = uuid.uuid4().hex[:6]
    user = User(email=f"pairs_{suffix}@test.de", password_hash="x", display_name="Pairs")
    db.add(user)
    await db.flush()
    household = Household(name=f"Haushalt {suffix}", user_id=user.id)
    db.add(household)
    await db.flush()

    ing = Ingredient(name=f"Zutat_{suffix}", category="vegetables", unit_default="g")
    db.add(ing)
    await db.flush()

    # 14 Cook-Once-Rezepte: genug fuer 2 Paare/Woche ueber 5 Wochen.
    recipes = []
    for i in range(14):
        r = Recipe(
            household_id=household.id,
            title=f"COTest {i + 1}",
            servings=4,
            cook_once_eat_twice=True,
            tags=["schnell"],
        )
        db.add(r)
        await db.flush()
        db.add(RecipeIngredient(
            recipe_id=r.id, ingredient_id=ing.id, quantity=100.0, unit="g",
        ))
        recipes.append(r)
    await db.flush()
    return {"household": household, "recipes": recipes}


@pytest.mark.asyncio
async def test_kein_gericht_mehr_als_zweimal_im_monat(db):
    """Trotz nur einer gewaehlten Kueche darf sich kein Gericht haeufen.

    Befund: Bei einem Haushalt mit der Kueche 'italienisch' kamen einzelne
    Gerichte 3-5x im Monat - der Kuechenfilter verengte den Pool so stark,
    dass Wiederholungen unvermeidbar schienen.
    """
    from sqlalchemy import func, select

    suffix = uuid.uuid4().hex[:6]
    user = User(email=f"div_{suffix}@test.de", password_hash="x", display_name="Div")
    db.add(user)
    await db.flush()
    household = Household(name=f"Div {suffix}", user_id=user.id)
    db.add(household)
    await db.flush()

    ing = Ingredient(name=f"Zutat_div_{suffix}", category="vegetables", unit_default="g")
    db.add(ing)
    await db.flush()

    recipes = []
    # 44 Rezepte (14 Cook-Once + 30 normale): 25 freie Slots pro Monat
    # brauchen mehr als 16 Kandidaten, sonst ist "max. 2x" rechnerisch nicht
    # erreichbar und der Test prueft nicht mehr die Rotation.
    for i in range(44):
        r = Recipe(
            household_id=household.id,
            title=f"Italia {i + 1}",
            servings=4,
            # 14 Cook-Once-Rezepte: 5 Wochen x 2 Paare = 10 Paare, also reicht
            # der Vorrat, damit kein Rezept als Paar wiederholt werden muss.
            cook_once_eat_twice=(i < 14),
            tags=["italienisch", "schnell"],
        )
        db.add(r)
        await db.flush()
        db.add(RecipeIngredient(
            recipe_id=r.id, ingredient_id=ing.id, quantity=100.0, unit="g",
        ))
        recipes.append(r)
    await db.flush()

    config = GeneratorConfig(
        household_id=household.id,
        month=12,
        year=2026,
        member_ids=[],
        recipe_ids=[r.id for r in recipes],
        cook_once_eat_twice_count=2,
        meals_per_week=5,
        dietary_profile={"preferred_cuisines": ["italienisch"]},
    )
    monthly = await generate_and_persist_monthly_plan(config, db)
    await db.flush()

    haeufigste = (
        await db.execute(
            select(MealSlot.recipe_id, func.count().label("n"))
            .join(WeeklyPlan, WeeklyPlan.id == MealSlot.weekly_plan_id)
            .where(WeeklyPlan.monthly_plan_id == monthly.id)
            .group_by(MealSlot.recipe_id)
            .order_by(func.count().desc())
        )
    ).all()
    maximum = max(n for _, n in haeufigste)
    assert maximum <= 2, (
        f"Ein Gericht kommt {maximum}x im Monat vor - Wiederholungen sollen "
        f"erst die letzte Wahl sein ({[(str(rid)[:8], n) for rid, n in haeufigste[:5]]})"
    )


@pytest.mark.asyncio
async def test_monatsplan_hat_zwei_restetage_pro_woche(db, haushalt_mit_cook_once):
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    config = GeneratorConfig(
        household_id=haushalt_mit_cook_once["household"].id,
        month=12,
        year=2026,
        member_ids=[],
        recipe_ids=[r.id for r in haushalt_mit_cook_once["recipes"]],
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

    koch_einsaetze: dict = {}
    for wp in monthly.weekly_plans:
        slots = sorted(wp.meal_slots, key=lambda s: s.day_of_week)
        reste = [s for s in slots if s.is_repeat]
        # S-08: Faellt der Kochtag einer Randwoche in den Vor-/Folgemonat,
        # wird sein Reste-Tag zum normalen Slot (kein "Reste" ohne Kochtag).
        # Betroffen ist nur die erste Woche eines Monats, der nicht am Montag
        # beginnt.
        erwartet = (1, 2) if wp.week_number == 1 else (2,)
        assert len(reste) in erwartet, (
            f"Woche {wp.week_number}: {len(reste)} Reste-Tage statt {erwartet}"
        )
        tage = {s.day_of_week for s in slots}
        for r in reste:
            assert r.day_of_week - 1 in tage, (
                f"Woche {wp.week_number}: Reste-Tag {r.day_of_week} ohne Vortag im Plan"
            )
        # Jedes Cook-Once-Rezept zaehlt einmal pro Paar.
        for r in reste:
            koch_einsaetze[r.recipe_id] = koch_einsaetze.get(r.recipe_id, 0) + 1

    # 10 Paare im Monat (5 Wochen x 2) - abzueglich der Monatsgrenze.
    assert sum(koch_einsaetze.values()) >= len(monthly.weekly_plans) * 2 - 1
    max_einsaetze = max(koch_einsaetze.values())
    assert max_einsaetze <= 2, (
        f"Ein Cook-Once-Gericht {max_einsaetze}x im Monat - Rotation greift nicht "
        f"({koch_einsaetze})"
    )
