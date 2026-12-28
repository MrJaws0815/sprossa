"""F3: Die Nährwert-Vorliebe darf die Planung nur weich verengen.

Der Kern dieser Tests ist nicht "es funktioniert", sondern die Grenze: eine
Vorliebe darf nie dazu führen, dass Rezepte ohne hinterlegte Werte in einer
verengten Auswahl landen (dann wäre "proteinreich" das Gegenteil) und sie darf
nie so weit verengen, dass die Woche nicht mehr gefüllt werden kann.
"""

from __future__ import annotations

import uuid

from app.services.plan_generator import _median, _nach_naehrwert_vorliebe


class _Rezept:
    def __init__(self, titel: str) -> None:
        self.id = uuid.uuid4()
        self.title = titel


def _rezepte(anzahl: int) -> list:
    return [_Rezept(f"Rezept {i}") for i in range(anzahl)]


def test_median_gerade_und_ungerade() -> None:
    assert _median([3.0, 1.0, 2.0]) == 2.0
    assert _median([1.0, 2.0, 3.0, 4.0]) == 2.5
    assert _median([]) == 0.0


def test_ohne_vorliebe_bleibt_alles() -> None:
    rezepte = _rezepte(20)
    assert _nach_naehrwert_vorliebe(rezepte, {}, None) == rezepte
    assert _nach_naehrwert_vorliebe(rezepte, {}, {"protein_level": "mittel"}) == rezepte


def test_protein_viel_bevorzugt_die_obere_haelfte() -> None:
    rezepte = _rezepte(40)
    # 10, 11, 12 … 49 g Protein — Median 29,5
    nutrition = {
        r.id: {"protein_per_serving": 10.0 + i, "kcal_per_serving": 400.0}
        for i, r in enumerate(rezepte)
    }
    ergebnis = _nach_naehrwert_vorliebe(
        rezepte, nutrition, {"protein_level": "viel"}, min_alternativen=15
    )
    assert len(ergebnis) == 20
    assert all(nutrition[r.id]["protein_per_serving"] >= 29.5 for r in ergebnis)


def test_rezepte_ohne_werte_landen_nicht_in_der_verengung() -> None:
    """Das ist der eigentliche Punkt: unbekannt ≠ passend."""
    bekannt = _rezepte(40)
    unbekannt = _rezepte(10)
    nutrition = {
        r.id: {"protein_per_serving": 10.0 + i, "kcal_per_serving": 400.0}
        for i, r in enumerate(bekannt)
    }
    ergebnis = _nach_naehrwert_vorliebe(
        bekannt + unbekannt, nutrition, {"protein_level": "viel"}, min_alternativen=15
    )
    assert not any(r.id in {u.id for u in unbekannt} for r in ergebnis)


def test_zu_wenig_auswahl_hebt_die_verengung_auf() -> None:
    """Lieber Rezepte ausserhalb der Vorliebe als eine Woche mit Luecken."""
    rezepte = _rezepte(20)
    nutrition = {
        r.id: {"protein_per_serving": 10.0 + i, "kcal_per_serving": 400.0}
        for i, r in enumerate(rezepte)
    }
    ergebnis = _nach_naehrwert_vorliebe(
        rezepte, nutrition, {"protein_level": "viel"}, min_alternativen=15
    )
    # Oberere Hälfte sind nur 10 Rezepte — unter der Mindestauswahl von 15.
    assert ergebnis == rezepte


def test_kalorien_viel_und_protein_viel_kombinierbar() -> None:
    rezepte = _rezepte(60)
    nutrition = {
        r.id: {
            "protein_per_serving": 20.0 + i * 0.5,
            "kcal_per_serving": 300.0 + i * 10.0,
        }
        for i, r in enumerate(rezepte)
    }
    ergebnis = _nach_naehrwert_vorliebe(
        rezepte,
        nutrition,
        {"calorie_level": "viel", "protein_level": "viel"},
        min_alternativen=15,
    )
    assert ergebnis, "es muss eine Auswahl bleiben"
    assert all(nutrition[r.id]["kcal_per_serving"] >= 595.0 for r in ergebnis)
    assert all(nutrition[r.id]["protein_per_serving"] >= 34.75 for r in ergebnis)


def test_kalorien_wenig_spiegelt_viel() -> None:
    rezepte = _rezepte(40)
    nutrition = {
        r.id: {"kcal_per_serving": 300.0 + i * 10.0} for i, r in enumerate(rezepte)
    }
    wenig = _nach_naehrwert_vorliebe(
        rezepte, nutrition, {"calorie_level": "wenig"}, min_alternativen=15
    )
    viel = _nach_naehrwert_vorliebe(
        rezepte, nutrition, {"calorie_level": "viel"}, min_alternativen=15
    )
    assert max(nutrition[r.id]["kcal_per_serving"] for r in wenig) <= min(
        nutrition[r.id]["kcal_per_serving"] for r in viel
    )
