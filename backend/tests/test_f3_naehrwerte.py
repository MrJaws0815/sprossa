#!/usr/bin/env python3
"""F3: Nährwert-Rechnung — Umrechnung und Abdeckung.

Die Rechnung ist trivial, die Umrechnung nicht: „2 EL Olivenöl" sind 28 g,
„3 Stück Karotten" 210 g, „1 Prise Salz" 0,5 g — und „1 Bund Petersilie" ist
unbekannt. Genau das prüfen die Tests.
"""
from __future__ import annotations

import pytest

from app.services.nutrition import gramm, rezept_naehrwerte


def test_masse_und_volumen() -> None:
    assert gramm(250, "g") == 250
    assert gramm(1, "kg") == 1000
    assert gramm(100, "ml", None, 1.0) == 100
    # Öl: 0,92 g/ml
    assert round(gramm(100, "ml", None, 0.92), 1) == 92.0
    assert gramm(1, "l", None, 1.0) == 1000


def test_zutatentabelle_und_prise() -> None:
    gpu = {"EL": 14.0, "TL": 4.7, "Stück": 80.0}
    assert gramm(2, "EL", gpu) == 28.0
    assert gramm(1, "TL", gpu) == 4.7
    assert gramm(3, "Stück", gpu) == 240.0
    # Mehrzahlform trifft die Grundform
    assert gramm(4, "Stueck", {"Stück": 60.0}) == 240.0
    assert gramm(2, "Prisen") == 1.0


def test_unbekannte_einheit_ist_none() -> None:
    # NUT-001: „Bund" hat jetzt ein Haushaltsmaß (30 g). Nicht belegbar sind
    # nur noch Einheiten, für die weder Datenbank noch Küchenmaß etwas wissen.
    assert gramm(1, "Bund", {"EL": 10.0}) == 30.0
    assert gramm(1, "Kelle", {"EL": 10.0}) is None
    assert gramm(1, "nach Geschmack") is None
    assert gramm(None, "g") is None


def test_frittieroel_wird_nicht_mitgegessen() -> None:
    """500 ml Öl in der Zutatenliste sind ein Bad, kein Nährwert."""
    werte = {
        "oel": {"kcal_100g": 900, "fat_100g": 100, "grams_per_unit": {}, "specific_gravity": 0.92},
        "reis": {"kcal_100g": 350, "protein_100g": 7, "carbs_100g": 78, "fat_100g": 1},
    }
    zutaten = [
        {"ingredient_id": "oel", "quantity": 500, "unit": "ml", "name": "Sonnenblumenöl"},
        {"ingredient_id": "reis", "quantity": 250, "unit": "g", "name": "Risottoreis"},
    ]
    ergebnis = rezept_naehrwerte(zutaten, werte, portionen=4)

    # 500 ml × 0,92 = 460 g Öl; davon 12 % = 55,2 g → 497 kcal, plus Reis 875
    # 460 g Öl × 10 % = 46 g → 414 kcal, plus Reis 875 kcal = 1.289 / 4 = 322.
    # Ohne die Regel wären es über 1.900.
    assert ergebnis["kcal_per_serving"] == pytest.approx(322.2, abs=1.5)
    assert ergebnis["is_estimate"] is True, "Frittieröl ist immer eine Schätzung"

    # Kleine Ölmenge bleibt echte Zutat (Anbraten, Dressing).
    klein = rezept_naehrwerte(
        [{"ingredient_id": "oel", "quantity": 2, "unit": "EL", "name": "Olivenöl"}],
        {"oel": {"kcal_100g": 900, "fat_100g": 100, "grams_per_unit": {"EL": 14.0}}},
        portionen=1,
    )
    assert klein["is_estimate"] is False


def test_rezept_naehrwerte_und_abdeckung() -> None:
    werte = {
        "zutat-a": {"kcal_100g": 900, "protein_100g": 0, "carbs_100g": 0, "fat_100g": 100,
                    "grams_per_unit": {"EL": 14.0}, "specific_gravity": 0.92},
        "zutat-b": {"kcal_100g": 40, "protein_100g": 1.2, "carbs_100g": 7.6, "fat_100g": 0.4,
                    "grams_per_unit": {"Stück": 70.0}},
    }
    zutaten = [
        {"ingredient_id": "zutat-a", "quantity": 2, "unit": "EL", "name": "Olivenöl"},   # 28 g
        {"ingredient_id": "zutat-b", "quantity": 3, "unit": "Stück", "name": "Karotten"},  # 210 g
    ]
    ergebnis = rezept_naehrwerte(zutaten, werte, portionen=2)

    # 28 g Öl = 252 kcal, 210 g Karotten = 84 kcal → zusammen 336 kcal / 2 = 168
    assert ergebnis["kcal_per_serving"] == 168.0
    assert ergebnis["coverage"] == 1.0
    assert ergebnis["is_estimate"] is False
    # 28 g Öl (100 % Fett) + 210 g Karotten (0,4 % Fett) = 28,84 g Fett / 2
    assert ergebnis["fat_per_serving"] == pytest.approx(14.4)

    # Eine Zutat ohne Werte senkt die Abdeckung, statt die Zahl zu verfälschen.
    ohne = rezept_naehrwerte(
        zutaten + [{"ingredient_id": "zutat-c", "quantity": 1, "unit": "Bund", "name": "Petersilie"}],
        werte,
        portionen=2,
    )
    # NUT-002: Petersilie hat keine hinterlegten Werte — sie MUSS die Abdeckung
    # senken. Früher fiel sie aus Zähler und Nenner, und das Rezept meldete
    # 100 % belegt, obwohl eine Zutat völlig unbekannt war.
    assert ohne["coverage"] < 1.0, "unbekannte Zutat senkt die Abdeckung"
    assert ohne["is_estimate"] is True
    # Petersilie ist jetzt in Gramm umrechenbar (Haushaltsmaß „Bund"), fehlt
    # aber weiter in den Nährwertdaten — sie senkt die Abdeckung, ohne in
    # `missing` (nicht umrechenbar) zu stehen.

    # Halb belegt: Öl fehlt komplett → Hinweis „Schätzung"
    halb = rezept_naehrwerte(
        [
            {"ingredient_id": "zutat-b", "quantity": 3, "unit": "Stück", "name": "Karotten"},
            {"ingredient_id": "zutat-x", "quantity": 200, "unit": "g", "name": "Rätselzutat"},
        ],
        werte,
        portionen=1,
    )
    assert halb["coverage"] < 0.7 and halb["is_estimate"] is True
