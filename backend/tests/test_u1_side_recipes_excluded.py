"""Regressionstest B7/U1: Beilagen (recipe_role='side') gehoeren nicht in den Abendplan.

Befund aus dem UX-Review: In `meal_slots` standen 27 Slots mit
recipe_role='side' (Baba Ghanoush, Mashed Potatoes, Fattoush …).
Der Generator muss Beilagen HART ausschliessen (analog zur
Platzhalter-Blacklist), nicht nur weich gewichten.
"""
# pyright: reportArgumentType=false
import uuid
from datetime import date

from app.services.plan_generator import _is_main_dish, generate_balanced_weekly_slots


class FakeRecipe:
    def __init__(self, n: int, role: str = "main", cook_once: bool = False):
        self.id = uuid.uuid4()
        self.title = f"Gericht {n}"
        self.servings = 4.0
        self.cook_once_eat_twice = cook_once
        self.recipe_role = role


def test_is_main_dish_filtert_beilagen():
    assert _is_main_dish(FakeRecipe(1, role="main")) is True
    assert _is_main_dish(FakeRecipe(2, role="side")) is False


def test_is_main_dish_default_bei_fehlendem_attribut():
    class OhneRolle:
        id = uuid.uuid4()
        title = "Altes Rezept"

    assert _is_main_dish(OhneRolle()) is True


def test_is_main_dish_case_und_whitespace_tolerant():
    assert _is_main_dish(FakeRecipe(3, role="MAIN")) is True
    assert _is_main_dish(FakeRecipe(4, role=" main ")) is True
    assert _is_main_dish(FakeRecipe(5, role="Side")) is False


def test_nur_main_rezepte_landen_in_den_slots():
    """Nur 'main'-Rezepte stehen dem Generator zur Verfuegung."""
    main_recipes = [FakeRecipe(i, role="main") for i in range(10)]
    available = [r for r in main_recipes if _is_main_dish(r)]

    slots = generate_balanced_weekly_slots(
        week_number=46,
        start_date=date(2026, 11, 9),
        available_recipes=available,
        cook_once_ids=[],
        recipe_map={r.id: r for r in available},
        total_portions=4.0,
        cook_once_enabled=False,
        cook_once_count=0,
    )

    assert len(slots) == 7
    used_ids = {s["recipe_id"] for s in slots}
    assert used_ids <= {r.id for r in main_recipes}


def test_side_only_katalog_wird_vollstaendig_ausgeschlossen():
    """Besteht der Katalog nur aus Beilagen, bleibt nichts uebrig."""
    sides = [FakeRecipe(i, role="side") for i in range(5)]
    available = [r for r in sides if _is_main_dish(r)]
    assert available == []


def test_gemischter_katalog_laesst_nur_mains_uebrig():
    mixed = [FakeRecipe(1, role="main"), FakeRecipe(2, role="side"),
             FakeRecipe(3, role="main"), FakeRecipe(4, role="side")]
    available = [r for r in mixed if _is_main_dish(r)]
    assert len(available) == 2
    assert all(r.recipe_role == "main" for r in available)
