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


def test_korrigierte_zuordnungen_20_12():
    """Aus der Quellenprüfung korrigierte Zuordnungen (netto/lidl/norma/penny)."""
    assert markt_passung("Beste Ernte", None, "netto")[0] == STUFE_PASST
    assert markt_passung("Beste Ernte", None, "aldi")[0] == STUFE_FREMD
    assert markt_passung("Vitakrone", None, "lidl")[0] == STUFE_PASST
    assert markt_passung("Vitakrone", None, "kaufland")[0] == STUFE_FREMD
    assert markt_passung("Bio Sonne", None, "norma")[0] == STUFE_PASST
    assert markt_passung("Bio Sonne", None, "netto")[0] == STUFE_FREMD
    assert markt_passung("Wilhelm Brandenburg", None, "penny")[0] == STUFE_PASST
    assert markt_passung("Milprima", None, "penny")[0] == STUFE_PASST
    assert markt_passung("EDEKA Selection", None, "edeka")[0] == STUFE_PASST


def test_nicht_belegbare_marken_sind_entfernt():
    """„sanugo" und „vorteil" waren nicht belegbar und dürfen nichts auslösen."""
    assert markt_passung("Sanugo", None, "penny")[0] == STUFE_UNBEKANNT
    assert markt_passung("Vorteil", None, "rewe")[0] == STUFE_UNBEKANNT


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


def test_qualitaet_entscheidet_ueber_den_ersten_platz():
    """Höchste Punktzahl steht vorn — auch gegen die Eigenmarke der Kette."""
    produkte = [
        _produkt("Gut & Günstig Butter", marke="Gut & Günstig", punkte=55),
        _produkt("Kerrygold Butter", marke="Kerrygold", punkte=95),
    ]
    ergebnis = sortiere_und_filtere(produkte, "edeka", limit=4)
    assert ergebnis[0]["name"] == "Kerrygold Butter"


def test_marktpassung_bricht_gleichstand():
    produkte = [
        _produkt("Kerrygold Butter", marke="Kerrygold", punkte=75),
        _produkt("Gut & Günstig Butter", marke="Gut & Günstig", punkte=75),
    ]
    ergebnis = sortiere_und_filtere(produkte, "edeka", limit=4)
    assert ergebnis[0]["name"] == "Gut & Günstig Butter"
    assert ergebnis[0]["markt_hinweis"] == "Eigenmarke Edeka"


def test_qualitaet_ohne_marktangabe():
    produkte = [
        _produkt("schlecht", punkte=31),
        _produkt("gut", punkte=75),
    ]
    ergebnis = sortiere_und_filtere(produkte, None, limit=4)
    assert [p["name"] for p in ergebnis] == ["gut", "schlecht"]
