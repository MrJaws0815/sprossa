"""NUT-001/NUT-002: Einheiten in Stück, Dose, Scheibe müssen zählen.

Der Befund aus dem Testbericht war eindeutig: Ein Rührei aus 8 Eiern kam auf
0,1 g Protein, weil „Stück" nicht in Gramm umgerechnet werden konnte — und die
Zutat fiel dann auch noch aus der Abdeckung, sodass das Rezept „100 % belegt"
meldete. Diese Tests halten beides fest.
"""

from __future__ import annotations

import pytest

from app.services.nutrition import gramm, gramm_mit_quelle, haushaltsgewicht, rezept_naehrwerte

EI = {"kcal_100g": 154.0, "protein_100g": 12.6, "fat_100g": 10.9, "carbs_100g": 0.7}
BOHNEN = {"kcal_100g": 91.0, "protein_100g": 6.0, "fat_100g": 0.5, "carbs_100g": 12.0}
TOAST = {"kcal_100g": 260.0, "protein_100g": 8.5, "fat_100g": 3.6, "carbs_100g": 48.0}


def test_ei_in_stueck_wiegt_55_gramm() -> None:
    assert gramm(1, "Stück", {}, None, "Ei") == 55.0
    assert gramm(1, "Stueck", {}, None, "Hühnerei") == 55.0
    assert gramm(2, "Stk", {}, None, "Bio-Eier") == 110.0


def test_dose_und_scheibe_haben_ein_gewicht() -> None:
    # Abtropfgewicht einer üblichen Dose Bohnen/Mais.
    assert gramm(1, "Dose", {}, None, "Schwarze Bohnen") == 250.0
    assert gramm(1, "Scheibe", {}, None, "Toastbrot") == 25.0
    assert gramm(2, "Scheiben", {}, None, "Käse") == 50.0


def test_das_haushaltsmass_ist_als_schaetzung_gekennzeichnet() -> None:
    """Bei „1 Ei" rechnen wir — aber wir sagen auch, dass es geschätzt ist."""
    wert, geschaetzt = gramm_mit_quelle(1, "Stück", {}, None, "Ei")
    assert wert == 55.0 and geschaetzt is True
    # Gramm bleibt belegt, nicht geschätzt.
    wert, geschaetzt = gramm_mit_quelle(250, "g", {}, None, "Reis")
    assert wert == 250.0 and geschaetzt is False


def test_eigene_tabelle_der_zutat_hat_vorrang() -> None:
    """Steht ein Gewicht in der Datenbank, gilt es — nicht das Küchenmaß."""
    assert gramm(1, "Stück", {"Stück": 42.0}, None, "Ei") == 42.0


def test_ruehrei_hat_wenigstens_12_gramm_protein_pro_portion() -> None:
    """AK aus NUT-001. Vorher: 0,1 g."""
    ergebnis = rezept_naehrwerte(
        [
            {"ingredient_id": "ei", "name": "Eier", "quantity": 8, "unit": "Stück"},
            {"ingredient_id": "tomate", "name": "Tomaten", "quantity": 2, "unit": "Stück"},
        ],
        {
            "ei": EI,
            "tomate": {"kcal_100g": 18.0, "protein_100g": 0.9, "fat_100g": 0.2, "carbs_100g": 3.0},
        },
        portionen=2,
    )
    assert ergebnis["protein_per_serving"] >= 12.0


def test_toast_hawaii_zaehlt_alle_zutaten() -> None:
    ergebnis = rezept_naehrwerte(
        [
            {"ingredient_id": "toast", "name": "Toastbrot", "quantity": 4, "unit": "Scheibe"},
            {"ingredient_id": "ananas", "name": "Ananas", "quantity": 1, "unit": "Dose"},
        ],
        {
            "toast": TOAST,
            "ananas": {"kcal_100g": 50.0, "protein_100g": 0.5, "fat_100g": 0.1, "carbs_100g": 12.0},
        },
        portionen=2,
    )
    assert ergebnis["kcal_per_serving"] > 100.0, "4 Scheiben Toast sind keine 36 kcal"
    assert ergebnis["coverage"] >= 0.99


def test_unbekannte_einheit_senkt_die_abdeckung_nicht_die_zahl() -> None:
    """NUT-002: keine Umrechnung → nicht abgedeckt, nicht 0."""
    ergebnis = rezept_naehrwerte(
        [
            {"ingredient_id": "bohnen", "name": "Bohnen", "quantity": 2, "unit": "Dose"},
            {"ingredient_id": "raetsel", "name": "Rätselzutat", "quantity": 3, "unit": "Kelle"},
        ],
        {"bohnen": BOHNEN},
        portionen=2,
    )
    assert ergebnis["coverage"] < 0.7
    assert "Rätselzutat" in ergebnis["missing"]
    assert ergebnis["is_estimate"] is True


def test_nur_eine_prise_senkt_die_abdeckung_nicht() -> None:
    """Eine Prise Salz ist keine Lücke in der Bilanz."""
    ergebnis = rezept_naehrwerte(
        [
            {"ingredient_id": "bohnen", "name": "Bohnen", "quantity": 500, "unit": "g"},
            {"ingredient_id": "salz", "name": "Salz", "quantity": 1, "unit": "Prise"},
            {"ingredient_id": "unbekannt", "name": "Rätsel", "quantity": 0.4, "unit": "g"},
        ],
        {"bohnen": BOHNEN, "salz": {"kcal_100g": 0.0, "protein_100g": 0.0}},
        portionen=2,
    )
    assert ergebnis["coverage"] == 1.0


def test_tortillas_und_broetchen_in_stueck() -> None:
    """„Weizen-Tortillas" beginnt nicht mit „tortilla" — mit Anker traf die
    Regel nie, 8 Stück wurden zu 800 g Teig (Fajita-Pfanne: 1.142 kcal)."""
    assert gramm(8, "Stück", {}, None, "Weizen-Tortillas") == 360.0
    assert gramm(1, "Stück", {}, None, "altbackenes Brötchen") == 60.0
    # Gewürznelken sind ein Gewürz: 1 „Stück" ist ein Zehntelgramm.
    assert gramm(1, "Stück", {}, None, "Nelken") == 0.1


def test_konserve_gilt_als_verzehrfertig() -> None:
    """Eine Dose Kichererbsen enthält gekochte Ware, nicht Trockenware."""
    from app.services.nutrition import konservenwerte

    dose = konservenwerte("Kichererbsen", "Dose")
    assert dose is not None and dose["kcal_100g"] == 139.0
    assert konservenwerte("Kichererbsen", "g") is None, "Gramm bleibt Trockenware"
    assert konservenwerte("Schlagsahne", "Dose") is None


def test_falafel_mit_konserve_bleibt_im_rahmen() -> None:
    """AK NUT-008/017: kein 1.377-kcal-Teller durch Trockenware in der Dose."""
    ergebnis = rezept_naehrwerte(
        [
            {"ingredient_id": "kicher", "name": "Kichererbsen", "quantity": 2, "unit": "Dose"},
            {"ingredient_id": "oel", "name": "Pflanzenöl", "quantity": 200, "unit": "ml"},
            {"ingredient_id": "tortilla", "name": "Weizen-Tortillas", "quantity": 8, "unit": "Stück"},
        ],
        {
            "kicher": {"kcal_100g": 338.0, "protein_100g": 19.3},
            "oel": {"kcal_100g": 900.0, "fat_100g": 100.0, "specific_gravity": 0.92},
            "tortilla": {"kcal_100g": 382.0, "protein_per_100g": 8.7},
        },
        portionen=4,
    )
    assert ergebnis["kcal_per_serving"] < 900


def test_oel_im_frittierbad_wird_anteilig_gerechnet() -> None:
    """NUT-008: 500 ml Pflanzenöl waren 122 g Fett pro Portion."""
    ergebnis = rezept_naehrwerte(
        [
            {"ingredient_id": "oel", "name": "Pflanzenöl", "quantity": 500, "unit": "ml"},
            {"ingredient_id": "mehl", "name": "Mehl", "quantity": 200, "unit": "g"},
        ],
        {
            "oel": {"kcal_100g": 900.0, "fat_100g": 100.0, "specific_gravity": 0.92},
            "mehl": {"kcal_100g": 350.0, "protein_100g": 10.0, "fat_100g": 1.0, "carbs_100g": 70.0},
        },
        portionen=4,
    )
    # NUT-023: 460 g Öl ergeben 116 g Aufnahme → 29 g Fett je Portion. Ohne
    # die Regel wären es 115 g — die Portion wäre ungenießbar.
    assert ergebnis["fat_per_serving"] < 35.0
    assert ergebnis["is_estimate"] is True


def test_mehr_oel_ergibt_nie_weniger_kalorien() -> None:
    """NUT-023: 100 ml ergaben 414 kcal je Portion, 500 ml nur 207."""
    werte = {"oel": {"kcal_100g": 900.0, "fat_100g": 100.0, "specific_gravity": 0.92}}
    for menge in (100, 200, 300, 500, 800):
        ergebnis = rezept_naehrwerte(
            [{"ingredient_id": "oel", "name": "Pflanzenöl", "quantity": menge, "unit": "ml"}],
            werte,
            portionen=2,
        )
        assert ergebnis["kcal_per_serving"] > 0
        if menge > 100:
            assert ergebnis["kcal_per_serving"] > vorher, f"{menge} ml war nicht mehr"
        vorher = ergebnis["kcal_per_serving"]
