"""Tests für die Marktausrichtung der Produktvorschläge (AP-21)."""
from app.services.supermarkets import (
    STUFE_FREMD,
    STUFE_PASST,
    STUFE_UNBEKANNT,
    markt_passung,
    sortiere_und_filtere,
)


def _produkt(name, marke=None, punkte=80, im_markt=None, relevanz=0):
    return {
        "name": name,
        "marke": marke,
        "punkte": punkte,
        "im_markt": im_markt,
        "warnungen": [],
        "_relevanz": relevanz,
    }


def test_eigenmarke_passend_und_fremd():
    assert markt_passung("ja!", None, "rewe")[0] == STUFE_PASST
    assert markt_passung("ja!", None, "penny")[0] == STUFE_PASST
    assert markt_passung("ja!", None, "edeka")[0] == STUFE_FREMD
    assert markt_passung("Gut & Günstig", None, "edeka")[0] == STUFE_PASST
    assert markt_passung("Gut & Günstig", None, "rewe")[0] == STUFE_FREMD
    assert markt_passung("K-Classic", None, "kaufland")[0] == STUFE_PASST


def test_teilmarken_werden_erkannt():
    assert markt_passung("ja! Bio", None, "rewe")[0] == STUFE_PASST
    assert markt_passung("Rewe Beste Wahl", None, "rewe")[0] == STUFE_PASST


def test_fremdmarke_bleibt_unbekannt():
    assert markt_passung("Weihenstephan", None, "edeka")[0] == STUFE_UNBEKANNT
    assert markt_passung("Alnatura", None, "rewe")[0] == STUFE_UNBEKANNT


def test_off_bestaetigung_wird_genutzt():
    assert markt_passung("Weihenstephan", True, "edeka")[0] == STUFE_PASST
    assert markt_passung("Weihenstephan", None, "edeka")[0] == STUFE_UNBEKANNT


def test_off_schreibweise_gut_gunstig():
    """OFF pflegt die Marke als „gut-gunstig" – muss trotzdem erkannt werden."""
    assert markt_passung("gut-gunstig", None, "edeka")[0] == STUFE_PASST
    assert markt_passung("gut-gunstig", None, "rewe")[0] == STUFE_FREMD
    assert markt_passung("Gut und Günstig", None, "edeka")[0] == STUFE_PASST


def test_ohne_markt_keine_aenderung():
    assert markt_passung("ja!", None, None) == (STUFE_UNBEKANNT, None)


def test_fremde_eigenmarke_wird_aussortiert():
    produkte = [
        _produkt("ja! Butter", marke="ja!", punkte=90),
        _produkt("Weihenstephan Butter", marke="Weihenstephan", punkte=70),
        _produkt("Kerrygold Butter", marke="Kerrygold", punkte=60),
    ]
    ergebnis = sortiere_und_filtere(produkte, "edeka", limit=4)
    namen = [p["name"] for p in ergebnis]
    assert "ja! Butter" not in namen
    assert len(ergebnis) == 2


def test_wenn_zu_wenig_alternativen_bleibt_alles_erhalten():
    produkte = [
        _produkt("ja! Butter", marke="ja!", punkte=90),
        _produkt("ja! Süßrahmbutter", marke="ja!", punkte=85),
    ]
    ergebnis = sortiere_und_filtere(produkte, "edeka", limit=4)
    assert len(ergebnis) == 2
    assert all(p["markt_stufe"] == STUFE_FREMD for p in ergebnis)


def test_passende_eigenmarke_steht_vorn():
    produkte = [
        _produkt("Kerrygold Butter", marke="Kerrygold", punkte=95),
        _produkt("Gut & Günstig Butter", marke="Gut & Günstig", punkte=55),
    ]
    ergebnis = sortiere_und_filtere(produkte, "edeka", limit=4)
    assert ergebnis[0]["name"] == "Gut & Günstig Butter"
    assert ergebnis[0]["markt_hinweis"] == "Eigenmarke Edeka"
