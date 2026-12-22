"""F1: Gericht ueberspringen.

Kernzusage: Ein uebersprungener Slot bleibt im Plan, zaehlt aber nicht fuer die
Einkaufsliste. Die Aggregation ist der einzige Pfad, ueber den Listen entstehen
(SPR-036) - deshalb reicht es, sie hier zu pruefen.

Reine Unit-Tests ohne Datenbank:
    cd backend && ../venv/bin/python -m pytest tests/test_slot_skip.py -v
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from app.services import grocery_engine  # noqa: E402
from app.services.grocery_engine import (  # noqa: E402
    aggregate_plan_slots,
    slot_counts_for_shopping,
)


# ─── Entscheidung pro Slot ────────────────────────────────────────────────

def test_geplanter_slot_zaehlt() -> None:
    assert slot_counts_for_shopping(SimpleNamespace(is_repeat=False, status="planned"))


def test_uebersprungener_slot_zaehlt_nicht() -> None:
    assert not slot_counts_for_shopping(SimpleNamespace(is_repeat=False, status="skipped"))


def test_restetag_zaehlt_nicht() -> None:
    assert not slot_counts_for_shopping(SimpleNamespace(is_repeat=True, status="planned"))


def test_alte_slots_ohne_status_zaehlen() -> None:
    """Bestandsdaten vor der Migration haben kein Feld - sie muessen zaehlen."""
    assert slot_counts_for_shopping(SimpleNamespace(is_repeat=False))


# ─── Aggregation ──────────────────────────────────────────────────────────

def _zutat(name: str, menge: float, einheit: str = "g"):
    zutat_id = uuid4()
    return zutat_id, SimpleNamespace(
        ingredient_id=zutat_id, quantity=menge, unit=einheit,
        substitution_note=None, is_optional=False,
    )


def _rezept(titel: str, zutaten: list) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(), title=titel, servings=4,
        ingredients=[z[1] for z in zutaten],
    )


def _woche(slots: list) -> SimpleNamespace:
    return SimpleNamespace(meal_slots=slots)


@pytest.mark.asyncio
async def test_uebersprungenes_gericht_faellt_aus_der_liste(monkeypatch) -> None:
    """Zwei Gerichte mit derselben Zutat: nur das geplante bleibt in der Liste."""
    zwiebel_id, zwiebel_gulasch = _zutat("Zwiebel", 200.0)
    _zid2, zwiebel_salat = _zutat("Zwiebel", 50.0)
    # gleiche Zutat, gleiche ID im Lookup
    zwiebel_salat.ingredient_id = zwiebel_id

    gulasch = _rezept("Gulasch", [(zwiebel_id, zwiebel_gulasch)])
    salat = _rezept("Salat", [(zwiebel_id, zwiebel_salat)])

    slot_gulasch = SimpleNamespace(
        recipe_id=gulasch.id, servings_multiplier=1.0, is_repeat=False, status="skipped"
    )
    slot_salat = SimpleNamespace(
        recipe_id=salat.id, servings_multiplier=1.0, is_repeat=False, status="planned"
    )

    async def fake_load(_weekly, _db):
        return {gulasch.id: gulasch, salat.id: salat}, {
            zwiebel_id: {"name": "Zwiebel", "category": "gemuese"}
        }

    monkeypatch.setattr(grocery_engine, "_load_plan_recipes", fake_load)

    rows = await aggregate_plan_slots(_woche([slot_gulasch, slot_salat]), db=None)
    summe = sum(r["quantity"] for r in rows if r["ingredient_id"] == zwiebel_id)

    assert summe == 50.0, "nur die Zutat des geplanten Gerichts darf uebrig bleiben"


@pytest.mark.asyncio
async def test_rueckgaengig_bringt_zutaten_zurueck(monkeypatch) -> None:
    """Status zurueck auf 'planned' -> volle Menge wieder in der Liste."""
    zutat_id, zutat = _zutat("Zwiebel", 200.0)
    rezept = _rezept("Gulasch", [(zutat_id, zutat)])
    slot = SimpleNamespace(
        recipe_id=rezept.id, servings_multiplier=1.0, is_repeat=False, status="skipped"
    )

    async def fake_load(_weekly, _db):
        return {rezept.id: rezept}, {zutat_id: {"name": "Zwiebel", "category": "gemuese"}}

    monkeypatch.setattr(grocery_engine, "_load_plan_recipes", fake_load)

    rows = await aggregate_plan_slots(_woche([slot]), db=None)
    assert not [r for r in rows if r["ingredient_id"] == zutat_id]

    slot.status = "planned"
    rows = await aggregate_plan_slots(_woche([slot]), db=None)
    summe = sum(r["quantity"] for r in rows if r["ingredient_id"] == zutat_id)
    assert summe == 200.0
