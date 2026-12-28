"""F3/NUT-005: Die Nährwert-Vorliebe darf nur gewichten, nicht auswählen.

Der Kern dieser Tests ist die Grenze: eine Vorliebe darf den Katalog nicht
verengen (sonst bleiben sechs Gerichte für einen Monat übrig) und Rezepte ohne
belastbare Werte müssen neutral bleiben (NUT-003) — nicht bevorzugt, nicht
benachteiligt.
"""

from __future__ import annotations

import uuid

from app.services.plan_generator import vorliebe_rang_map


class _Rezept:
    def __init__(self, titel: str) -> None:
        self.id = uuid.uuid4()
        self.title = titel


def _rezepte(anzahl: int) -> list:
    return [_Rezept(f"Rezept {i}") for i in range(anzahl)]


def test_ohne_vorliebe_gibt_es_keinen_rang() -> None:
    rezepte = _rezepte(5)
    assert vorliebe_rang_map(rezepte, {}, None) == {}
    assert vorliebe_rang_map(rezepte, {}, {"protein_level": "mittel"}) == {}


def test_protein_viel_gibt_hohen_werten_den_besten_rang() -> None:
    rezepte = _rezepte(20)
    nutrition = {
        r.id: {"protein_per_serving": 5.0 + i, "kcal_per_serving": 400.0, "coverage": 1.0}
        for i, r in enumerate(rezepte)
    }
    rang = vorliebe_rang_map(rezepte, nutrition, {"protein_level": "viel"})

    # 20 Rezepte -> 0, 1/19, … 1. Der beste Wert muss vorn stehen.
    assert rang[rezepte[-1].id] == 1.0
    assert rang[rezepte[0].id] == 0.0
    assert all(0.0 <= v <= 1.0 for v in rang.values())


def test_protein_wenig_ist_die_umkehr() -> None:
    rezepte = _rezepte(20)
    nutrition = {
        r.id: {"protein_per_serving": 5.0 + i, "coverage": 1.0} for i, r in enumerate(rezepte)
    }
    wenig = vorliebe_rang_map(rezepte, nutrition, {"protein_level": "wenig"})
    assert wenig[rezepte[0].id] == 1.0
    assert wenig[rezepte[-1].id] == 0.0


def test_zu_wenig_abdeckung_bleibt_neutral() -> None:
    """NUT-003: 7 % Abdeckung ist keine Grundlage für einen Bonus."""
    rezepte = _rezepte(10)
    nutrition = {
        r.id: {
            "protein_per_serving": 50.0,
            "kcal_per_serving": 90.0,
            "coverage": 0.07 if i % 2 else 0.95,
        }
        for i, r in enumerate(rezepte)
    }
    rang = vorliebe_rang_map(rezepte, nutrition, {"protein_level": "viel"})

    schwach = [r.id for i, r in enumerate(rezepte) if i % 2]
    assert all(rang[rid] == 0.5 for rid in schwach), "lückenhafte Werte bleiben neutral"
    stark = [r.id for i, r in enumerate(rezepte) if not i % 2]
    assert any(rang[rid] != 0.5 for rid in stark)


def test_beide_stufen_mitteln_sich() -> None:
    rezepte = _rezepte(11)
    nutrition = {
        r.id: {
            "protein_per_serving": 10.0 + i,
            "kcal_per_serving": 200.0 + i * 10.0,
            "coverage": 1.0,
        }
        for i, r in enumerate(rezepte)
    }
    rang = vorliebe_rang_map(
        rezepte, nutrition, {"protein_level": "viel", "calorie_level": "wenig"}
    )
    # Protein will oben, Kalorien wollen unten — hier laufen beide Wünsche
    # gegeneinander, deshalb liegt jeder Rang im Mittelfeld. Wichtig ist nur:
    # keine Ausnahme, keine Werte ausserhalb von [0, 1].
    assert all(0.0 <= wert <= 1.0 for wert in rang.values())
    assert 0.3 <= rang[rezepte[0].id] <= 0.7
