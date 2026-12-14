"""SPR-012: Dubletten, Normalisierung, Plural, Kategorien, Pantry-Abgleich.

Befund (E2E 14.12.2026): "Ei (1 Stück)" + "Eier (3 Stück)",
"Paprika edelsüß" + "Paprikapulver (edelsüß)", Öl/Olivenöl/Rapsöl/Pflanzenöl
als vier Zeilen, "Schwarzer Pfeffer" gleichzeitig auf Liste und in
"Hast du da", "Kaese (geriebener käse)", "5 Dose", "10 Zehe",
"Karotten (250 g + 3 Stück)", Knoblauch mal Sonstiges mal Gemüse,
Zitronensaft unter Obst, Rinderbrühe unter Gewürze, Kabeljau unter Fleisch.

AK: keine Zutat doppelt, alle Mengen pluralisiert, keine
ae/oe/ue-Ersatzschreibungen.

    cd backend && ../venv/bin/python -m pytest tests/test_spr012_normalisierung.py -v
"""
from __future__ import annotations

import uuid

import pytest

from app.services.grocery_engine import (
    GroceryAggregator,
    canonical_category,
    canonical_ingredient,
    is_pantry_staple,
)


def _rows(items):
    agg = GroceryAggregator()
    for name, category, quantity, unit in items:
        agg.add(uuid.uuid4(), name, category, quantity, unit)
    return agg.finish()


def _by_name(rows):
    return {row["name"]: row for row in rows}


# ─── 1. Keine Zutat erscheint zweimal ─────────────────────────────────────

def test_ei_und_eier_sind_eine_zeile() -> None:
    rows = _rows([
        ("Ei", "Milchprodukte & Eier", 1, "Stück"),
        ("Eier", "Milchprodukte & Eier", 3, "Stück"),
    ])
    assert len(rows) == 1
    assert rows[0]["name"] == "Eier"
    assert rows[0]["quantity"] == 4.0


def test_paprikapulver_schreibweisen_sind_eine_zeile() -> None:
    rows = _rows([
        ("Paprika edelsüß", "Gewürze", 1, "TL"),
        ("Paprikapulver (edelsüß)", "Gewürze", 2, "TL"),
        ("Paprikapulver edelsüß", "Gewürze", 1, "TL"),
    ])
    assert len(rows) == 1, rows
    assert rows[0]["name"] == "Paprikapulver (edelsüß)"
    assert rows[0]["quantity"] == 4.0


def test_gemuesepaprika_bleibt_eigener_artikel() -> None:
    """Die Gemüsepaprika darf NICHT im Gewürz landen."""
    rows = _by_name(_rows([
        ("Paprika", "Gemüse", 2, "Stück"),
        ("Paprikapulver (edelsüß)", "Gewürze", 1, "TL"),
    ]))
    assert "Paprika" in rows
    assert "Paprikapulver (edelsüß)" in rows


def test_oele_sind_eine_zeile_mit_varianten() -> None:
    rows = _rows([
        ("Öl", "Vorrat & Konserven", 2, "EL"),
        ("Olivenöl", "Vorrat & Konserven", 3, "EL"),
        ("Rapsöl", "Vorrat & Konserven", 1, "EL"),
        ("Pflanzenöl", "Vorrat & Konserven", 100, "ml"),
    ])
    assert len(rows) == 1, rows
    assert rows[0]["name"].startswith("Öl")
    assert "Olivenöl" in rows[0]["name"] and "Rapsöl" in rows[0]["name"]
    # 100 ml + 6 EL (= 90 ml) = 190 ml, gerundet auf 50-ml-Schritte → 200 ml
    assert rows[0]["unit"] == "ml"
    assert rows[0]["quantity"] == 200.0


def test_pfeffer_schreibweisen_sind_eine_zeile() -> None:
    rows = _rows([
        ("Pfeffer", "Gewürze", 1, "TL"),
        ("Schwarzer Pfeffer", "Gewürze", 1, "TL"),
        ("Pfeffer (grob)", "Gewürze", 1, "Prise"),
    ])
    assert len(rows) == 1, rows
    assert rows[0]["name"] == "Pfeffer"


def test_kreuzkuemmelsamen_ist_kreuzkuemmel() -> None:
    rows = _rows([
        ("Kreuzkümmel", "Gewürze", 1, "TL"),
        ("Kreuzkümmelsamen", "Gewürze", 1, "TL"),
    ])
    assert len(rows) == 1
    assert rows[0]["name"] == "Kreuzkümmel"


# ─── 2. Keine ae/oe/ue-Ersatzschreibungen ────────────────────────────────

@pytest.mark.parametrize(
    "roh,kanonisch",
    [
        ("Kaese", "Käse"),
        ("Kaese (geriebener käse)", "Käse"),
        ("Süsskartoffeln", "Süßkartoffeln"),
        ("Aepfel", "Äpfel"),
        ("Moehren", "Karotten"),
        ("Gemuesebruehe", "Gemüsebrühe"),
        ("Kidneybohnen (dose) (1 Dose)", "Kidneybohnen"),
    ],
)
def test_keine_ersatzschreibungen(roh: str, kanonisch: str) -> None:
    name, _cat = canonical_ingredient(roh)
    assert name == kanonisch
    assert "ae" not in name or name in {"Käse"}
    assert "oe" not in name.lower()
    assert "ue" not in name.lower()


# ─── 3. Grammatik: Mengen pluralisiert ───────────────────────────────────

@pytest.mark.parametrize(
    "name,menge,einheit,erwartete_einheit",
    [
        ("Kidneybohnen", 5, "Dose", "Dosen"),
        ("Knoblauch", 10, "Zehe", "Zehen"),
        ("Eier", 3, "Stück", "Stück"),
        ("Salz", 2, "Prise", "Prisen"),
        ("Kartoffeln", 2, "Packung", "Packungen"),
        ("Kidneybohnen", 1, "Dose", "Dose"),
    ],
)
def test_einheiten_werden_pluralisiert(name, menge, einheit, erwartete_einheit) -> None:
    # Die Anzeige ist "{Menge} {Einheit}" – hier zählt die Einheitenform.
    rows = _rows([(name, "Vorrat & Konserven", menge, einheit)])
    assert rows[0]["unit"] == erwartete_einheit, rows[0]
    assert rows[0]["quantity"] == float(menge), rows[0]
    assert f"{rows[0]['quantity']:g} {rows[0]['unit']}" == f"{menge} {erwartete_einheit}"


# ─── 4. Gemischte Einheiten → eine Einheit ───────────────────────────────

def test_karotten_gemischte_einheiten_werden_gramm() -> None:
    rows = _rows([
        ("Karotten", "Gemüse", 250, "g"),
        ("Karotten", "Gemüse", 3, "Stück"),
    ])
    assert len(rows) == 1
    assert rows[0]["unit"] == "g"
    assert "+" not in rows[0]["unit"]


def test_zwiebeln_gemischte_einheiten_werden_gramm() -> None:
    rows = _rows([
        ("Zwiebeln", "Gemüse", 75, "g"),
        ("Zwiebeln", "Gemüse", 4, "Stück"),
    ])
    assert len(rows) == 1
    assert rows[0]["unit"] == "g"


# ─── 5. Kategorien ───────────────────────────────────────────────────────

@pytest.mark.parametrize(
    "name,roh_kategorie,erwartet",
    [
        ("Knoblauch", "Sonstiges", "Gemüse"),
        ("Knoblauch", "Gemüse", "Gemüse"),
        ("Zitronensaft", "Obst", "Vorrat & Konserven"),
        ("Rinderbrühe", "Gewürze", "Vorrat & Konserven"),
        ("Kabeljaufilet", "Fleisch", "Fisch"),
        ("Lachsfilet ohne Haut", "Fleisch", "Fisch"),
        ("Hähnchenbrustfilet", "Fleisch", "Fleisch"),
        ("Fischsauce", "Vorrat & Konserven", "Vorrat & Konserven"),
    ],
)
def test_kategorien_werden_korrigiert(name, roh_kategorie, erwartet) -> None:
    assert canonical_category(name, roh_kategorie) == erwartet


# ─── 6. Pantry: gleiche Zutat nicht auf Liste UND in "Hast du da" ────────

@pytest.mark.parametrize(
    "a,b",
    [
        ("Schwarzer Pfeffer", "Pfeffer"),
        ("Pfeffer (grob)", "Pfeffer"),
        ("Kreuzkümmelsamen", "Kreuzkümmel"),
        ("Olivenöl", "Öl"),
    ],
)
def test_pantry_treffer_sind_kanonisch_gleich(a: str, b: str) -> None:
    assert is_pantry_staple(a) == is_pantry_staple(b)


def test_gekochter_reis_ist_kein_einkaufsposten() -> None:
    rows = _rows([
        ("Gekochter Reis (vom Vortag)", "Vorrat & Konserven", 220, "g"),
        ("Reis", "Vorrat & Konserven", 150, "g"),
    ])
    namen = [r["name"] for r in rows]
    assert namen == ["Reis"], namen


def test_zubereitungshinweis_ist_keine_variante() -> None:
    """Frühlingszwiebeln (zum garnieren, optional)” bleibt der reine Artikel."""
    rows = _rows([("Frühlingszwiebeln (zum garnieren, optional)", "Gemüse", 1, "Bund")])
    assert rows[0]["name"] == "Frühlingszwiebeln", rows[0]["name"]


def test_echte_variante_bleibt_erhalten() -> None:
    """Kartoffeln (festkochend)ist eine echte Sorte – Zusatz bleibt."""
    rows = _rows([("Kartoffeln (festkochend)", "Gemüse", 500, "g")])
    assert rows[0]["name"] == "Kartoffeln (festkochend)", rows[0]["name"]
