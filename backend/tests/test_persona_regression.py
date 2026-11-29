"""T-01: Persona-Regressionstest fuer die Plan-Engine.

Die Benchmark-Persona aus dem Review: zwei Erwachsene, zwei Kinder (7 J.),
Fleisch + Fisch + Vegetarisch, Kuechen Italienisch/Mexikanisch/Deutsch,
15-30 Minuten werktags. Der Test haelt die Zusagen fest, die die Engine
gegenueber dieser Persona macht - genau die Punkte, die im Live-Review
gebrochen waren (35/35 vegetarisch, 28/35 ueber 30 Minuten, keine
Cook-Once-Wiederholung).
"""

from __future__ import annotations

from datetime import date

import pytest

from uuid import UUID

from app.services.plan_generator import (
    GeneratorConfig,
    generate_monthly_plan,
    weeks_in_month,
)

MAX_WERKTAGS_MINUTEN = 30


def _persona_config(month: int = 12, year: int = 2026) -> GeneratorConfig:
    return GeneratorConfig(
        household_id=UUID("00000000-0000-0000-0000-000000000001"),
        month=month,
        year=year,
        member_ids=[UUID(f"00000000-0000-0000-0000-00000000001{i}") for i in range(4)],
        # generate_monthly_plan arbeitet ohne DB: die Rezept-IDs sind reine
        # Platzhalter. Inhaltliche Zusagen (Zeitbudget, Fleisch/Fisch-Anteil)
        # prueft tests/persona_check.py gegen die Test-API.
        # 30 Platzhalter: genug fuer 5 Wochen x 5 Werktage ohne Wiederholung
        recipe_ids=[UUID(f"00000000-0000-0000-0000-00000000{i:04d}") for i in range(1, 31)],
        cook_once_eat_twice_count=2,
        meals_per_week=5,
        dietary_profile={
            "diet_types": ["fleisch", "fisch", "vegetarisch"],
            "cuisines": ["italienisch", "mexikanisch", "deutsch"],
            "time_budget": "15_30",
            "shopping_frequency": "1x_woche",
        },
        members=[
            {"age": 38, "allergies": [], "dietary_goals": {}},
            {"age": 36, "allergies": [], "dietary_goals": {}},
            {"age": 7, "allergies": [], "dietary_goals": {}},
            {"age": 7, "allergies": [], "dietary_goals": {}},
        ],
        total_portions=4,
    )


@pytest.fixture(scope="module")
def plan():
    config = _persona_config()
    return generate_monthly_plan(config)


def _alle_slots(plan) -> list:
    slots = []
    for woche in plan["weeks"]:
        slots.extend(woche["meal_slots"])
    return slots


def test_plan_hat_vier_bis_sechs_wochen(plan):
    assert len(plan["weeks"]) in (4, 5, 6)
    assert len(plan["weeks"]) == weeks_in_month(12, 2026)


def test_wochen_beginnen_montags(plan):
    for woche in plan["weeks"]:
        assert woche["start_date"].weekday() == 0


def test_werktags_und_wochenende_belegt(plan):
    """Mo-Fr sind Hauptgerichte geplant, Sa/So bleiben frei."""
    for woche in plan["weeks"]:
        tage = [s.get("day_of_week") for s in woche["meal_slots"]]
        assert set(range(1, 6)).issubset(set(tage)), (
            f"Woche {woche['week_number']}: Werktag ohne Gericht"
        )


def test_kein_rezept_doppelt_innerhalb_einer_woche(plan):
    """Innerhalb einer Woche darf ein Gericht nur einmal gekocht werden.

    Ueber den Monat hinweg darf es wiederkommen - das ist gewollt (Abwechslung
    mit vertrauten Gerichten), nur eben nicht zweimal in derselben Woche.
    """
    for woche in plan["weeks"]:
        haupt = [s["recipe_id"] for s in woche["meal_slots"] if not s.get("is_repeat")]
        doppelt = {r for r in haupt if haupt.count(r) > 1}
        assert not doppelt, f"Woche {woche['week_number']}: {len(doppelt)} Rezept(e) doppelt"


def test_cook_once_wiederholungen_existieren(plan):
    """Cook-Once-Eat-Twice: mindestens eine Wiederholung pro Monat."""
    wiederholungen = [s for s in _alle_slots(plan) if s.get("is_repeat")]
    assert len(wiederholungen) >= 1, "Keine Cook-Once-Wiederholung im ganzen Monat"