"""B7/U5: Vorratsartikel-Klassifikation fuer die Einkaufsliste.

Befund: Salz, Pfeffer, Zucker, Muskat, Olivenoel, Honig, Senf, Essig
erschienen mit TL/EL in der Haupteinkaufsliste und verstopften sie
("Zucker 0,9 TL").
"""
import pytest

from app.services.grocery_engine import is_pantry_staple


@pytest.mark.parametrize("name,unit", [
    ("Salz", "TL"),
    ("Pfeffer", "Prise"),
    ("Zucker", "TL"),
    ("Muskat", "Prise"),
    ("Olivenoel", "EL"),
    ("Oliven\u00f6l", "EL"),
    ("Honig", "EL"),
    ("Senf", "TL"),
    ("Essig", "EL"),
    ("Backpulver", "TL"),
    ("Sojasauce", "EL"),
    ("Mehl", "g"),
])
def test_bekannte_vorratsartikel(name, unit):
    assert is_pantry_staple(name, unit) is True


@pytest.mark.parametrize("name,unit", [
    ("Haehnchenbrust", "g"),
    ("Kartoffeln", "kg"),
    ("Karotten", "St\u00fcck"),
    ("Lachsfilet", "g"),
    ("Brokkoli", "St\u00fcck"),
    ("Reis", "g"),
    ("Zwiebel", "St\u00fcck"),
])
def test_echte_zutaten_sind_kein_vorrat(name, unit):
    assert is_pantry_staple(name, unit) is False


def test_frische_zutat_in_loeffel_bleibt_echte_zutat():
    """Knoblauch/Zitrone in EL sind echte Zutaten, kein Grundvorrat."""
    assert is_pantry_staple("Knoblauch", "EL") is False
    assert is_pantry_staple("Zitronensaft", "EL") is False
    assert is_pantry_staple("Petersilie", "EL") is False


def test_loessel_einheit_macht_nicht_vorrat_aus_allem():
    """Tahini ist kein Grundvorrat im engeren Sinn, wird aber als
    Krumelmenge behandelt, weil es nur in EL anfaellt."""
    assert is_pantry_staple("Tahini", "EL") is True


def test_getrocknete_ware_ist_vorrat_auch_bei_frischen_kraeutern():
    """Korianderpulver ist ein Gewuerz, frischer Koriander nicht."""
    assert is_pantry_staple("Korianderpulver", "TL") is True
    assert is_pantry_staple("Thymian (getrocknet)", "TL") is True
    assert is_pantry_staple("Koriander", "EL") is False


def test_leerer_name_ist_kein_vorrat():
    assert is_pantry_staple(None) is False
    assert is_pantry_staple("", "g") is False


def test_gross_klein_egal():
    assert is_pantry_staple("SALZ", "tl") is True
    assert is_pantry_staple("  Oliven\u00f6l  ", " el ") is True
