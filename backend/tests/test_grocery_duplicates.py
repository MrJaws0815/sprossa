#!/usr/bin/env python3
"""Tests: Einkaufsliste darf keine Dubletten zeigen (Befund 01.12.2026).

Drei Fälle, alle aus einer echten Liste gemeldet:

1. Salz und Öl standen gleichzeitig in der Einkaufsliste UND unter
   "Hast du wahrscheinlich da" -> Vorrats-Erkennung muss Klammerzusätze
   ("Salz (grob)", "Pflanzenöl (zum Frittieren)") mitnehmen.
2. Karotten standen doppelt in der Liste, weil Rezepte sie in Gramm und in
   Stück angeben ("800 g" + "2 Stück") -> eine Zeile, Mengen kombiniert.
3. Liter/Milliliter und kg/Gramm derselben Zutat ("1,68 l" + "350 ml")
   -> eine Zeile in einer Einheit.

Reine Unit-Tests, keine Datenbank nötig:
    cd backend && ../venv/bin/python -m pytest tests/test_grocery_duplicates.py -v
"""
from __future__ import annotations

import sys
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.grocery_engine import (  # noqa: E402
    build_grocery_list,
    is_pantry_staple,
    register_dummy_recipe,
    round_to_purchasable,
)


# ─── 1. Vorrat ────────────────────────────────────────────────────────────

def test_salzvarianten_sind_vorrat() -> None:
    for name in ["Salz", "Salz (grob)", "Meersalz", "Salz, fein", "Jodsalz"]:
        assert is_pantry_staple(name), f"{name} müsste Vorrat sein"


def test_oelvarianten_sind_vorrat() -> None:
    for name in ["Öl", "Oel", "Olivenöl", "Pflanzenöl", "Pflanzenöl (zum Frittieren)", "Rapsöl (kaltgepresst)"]:
        assert is_pantry_staple(name), f"{name} müsste Vorrat sein"


def test_frische_zutaten_bleiben_auf_der_liste() -> None:
    for name in ["Karotten", "Hähnchenbrust", "Basilikum", "Sahne", "Joghurt", "Kartoffeln"]:
        assert not is_pantry_staple(name), f"{name} darf nicht als Vorrat gelten"


def test_getrocknete_kraeuter_sind_vorrat_trotz_klammer() -> None:
    # Trocken-Marker greifen nur bei Vorrats-Einheiten (TL/EL/Prise) -
    # sonst würde "Sahne 2 EL" zum Vorrat (Review B7).
    assert is_pantry_staple("Koriander (getrocknet)", "TL")
    assert is_pantry_staple("Petersilie, getrocknet", "Prise")
    assert not is_pantry_staple("Koriander")


def test_vorrat_nie_in_der_einkaufsliste() -> None:
    """Der eigentliche Befund: Salz/Öl tauchten in Liste UND Vorrat auf."""
    rid = uuid4()
    register_dummy_recipe(rid, [
        {"ingredient_id": uuid4(), "quantity": 1, "unit": "TL", "name": "Salz"},
        {"ingredient_id": uuid4(), "quantity": 2, "unit": "EL", "name": "Öl"},
        {"ingredient_id": uuid4(), "quantity": 500, "unit": "g", "name": "Karotten"},
    ])
    plan = {"meal_slots": [{"recipe_id": rid, "servings_multiplier": 1.0, "is_repeat": False}]}
    from app.services.grocery_engine import _get_recipe_ingredients  # noqa: PLC0415

    lookup = {
        ri["ingredient_id"]: {"name": ri["name"], "category": "Gemüse"}
        for ri in _get_recipe_ingredients(rid)
    }
    result = build_grocery_list(plan, lookup)

    namen = [i["name"] for i in result["items"]]
    # Jede Zutat genau einmal - darum ging es beim Befund: Salz stand doppelt
    # (einmal Liste, einmal Vorrat), weil "Salz" und "Salz (grob)" zwei Zeilen
    # waren. Der Vorrat selbst wird im Frontend aus dieser einen Zeile gebaut.
    assert len(namen) == len(set(namen)), f"Doppelte Zutaten in der Liste: {namen}"
    salz = [i for i in result["items"] if i["name"].lower().startswith("salz")]
    assert len(salz) == 1, f"Salz doppelt: {salz}"
    oel = [i for i in result["items"] if i["name"].lower() in {"öl", "oel"}]
    assert len(oel) == 1, f"Öl doppelt: {oel}"
    assert any("Karotte" in n for n in namen)


# ─── 2./3. Mengen derselben Zutat zusammenfassen ─────────────────────────

def _liste(items: list[dict]) -> list[dict]:
    rid = uuid4()
    register_dummy_recipe(rid, [
        {"ingredient_id": uuid4(), "quantity": q, "unit": u, "name": name}
        for name, q, u in items
    ])
    from app.services.grocery_engine import _get_recipe_ingredients  # noqa: PLC0415

    lookup = {
        ri["ingredient_id"]: {"name": ri["name"], "category": "Gemüse"}
        for ri in _get_recipe_ingredients(rid)
    }
    plan = {"meal_slots": [{"recipe_id": rid, "servings_multiplier": 1.0, "is_repeat": False}]}
    return build_grocery_list(plan, lookup)["items"]


def test_gramm_und_stueck_werden_eine_zeile() -> None:
    # SPR-012: gemischte Einheiten werden in EINE Einheit umgerechnet
    # (vorher stand "800 g + 2 Stück" in der Liste).
    eintraege = _liste([
        ("Karotten", 800, "g"),
        ("Karotten", 2, "Stück"),
    ])
    karotten = [i for i in eintraege if "Karotte" in i["name"]]
    assert len(karotten) == 1, f"Karotten doppelt: {karotten}"
    assert karotten[0]["unit"] == "g", karotten[0]
    # 2 Karotten à ~70 g → 800 g + 140 g
    assert 900 <= karotten[0]["total_quantity"] <= 950, karotten[0]


def test_gramm_und_kilo_werden_summiert() -> None:
    eintraege = _liste([
        ("Kartoffeln", 400, "g"),
        ("Kartoffeln", 1, "kg"),
    ])
    kartoffeln = [i for i in eintraege if "Kartoffel" in i["name"]]
    assert len(kartoffeln) == 1, f"Kartoffeln doppelt: {kartoffeln}"
    assert kartoffeln[0]["total_quantity"] == 1400
    assert kartoffeln[0]["unit"] == "g"


def test_liter_und_milliliter_werden_summiert() -> None:
    eintraege = _liste([
        ("Rinderbrühe", 1.68, "l"),
        ("Rinderbrühe", 350, "ml"),
    ])
    bruehe = [i for i in eintraege if "brühe" in i["name"].lower()]
    assert len(bruehe) == 1, f"Brühe doppelt: {bruehe}"
    assert bruehe[0]["total_quantity"] == 2030
    assert bruehe[0]["unit"] == "ml"


def test_el_und_tl_werden_summiert() -> None:
    eintraege = _liste([
        ("Senf", 2, "EL"),
        ("Senf", 1, "TL"),
    ])
    senf = [i for i in eintraege if "Senf" in i["name"]]
    assert len(senf) == 1
    # SPR-036: Löffelmengen erscheinen ab 2 EL in EL (2 EL + 1 TL = 7 TL
    # = 2,3 EL) – eine Zeile, eine Einheit.
    assert senf[0]["unit"] == "EL"
    assert senf[0]["total_quantity"] == 2.3


def test_kombinierte_einheit_wird_nicht_gerundet() -> None:
    assert round_to_purchasable(800, "g + 2 Stück") == 800
