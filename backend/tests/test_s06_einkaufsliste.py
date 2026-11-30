"""S-06: Einkaufsliste - Normalisierung von Artikelnamen und Mengen.

Befund aus der Beta-Pruefung: Die Liste enthielt Zubereitungsangaben als Teil
des Artikelnamens und dadurch Dubletten
  "Knoblauch" + "Knoblauchzehe, gehackt"
  "Gemüsebrühe" + "Gemüsebrühe (Pulver)"
  "Gouda" + "Gouda (gerieben)"
sowie unkaufbare Mengen wie "Zwiebeln 0,5 Stück".
"""
from app.services.grocery_engine import _group_key, round_to_purchasable


def test_zubereitungsangabe_erzeugt_keine_dublette():
    assert _group_key("Knoblauch") == _group_key("Knoblauchzehe, gehackt")
    assert _group_key("Gouda") == _group_key("Gouda (gerieben)")
    assert _group_key("Parmesan") == _group_key("Parmesan (gerieben)")
    assert _group_key("Kreuzkümmel") == _group_key("Kreuzkümmel (gemahlen)")
    assert _group_key("Rote Linsen") == _group_key("Rote Linsen (getrocknet)")
    assert _group_key("Koriander") == _group_key("Frischer Koriander, gehackt (optional)")


def test_artikelname_bleibt_ohne_klammerzusatz():
    assert _group_key("Gouda (gerieben)") == "Gouda"
    assert _group_key("Gemüsebrühe (Pulver)") == "Gemüsebrühe"
    assert _group_key("Naturtofu, fest") == "Naturtofu"


def test_synonyme_werden_zusammengefuehrt():
    # Porree = Lauch
    assert _group_key("Porree") == _group_key("Lauch") == _group_key("Lauch (Porree)")
    # Sauerrahm = Sour Cream
    assert _group_key("Sauerrahm") == _group_key("Sour Cream")
    # Brühe-Varianten
    assert _group_key("Brühe") == _group_key("Gemüsebrühe")
    # Karotten = Möhren (bereits vorhandene Regel, hier abgesichert)
    assert _group_key("Karotten") == _group_key("Möhren")


def test_stueck_mengen_sind_kaufbar():
    assert round_to_purchasable(0.5, "Stück") == 1.0
    assert round_to_purchasable(0.25, "Stück") == 1.0
    assert round_to_purchasable(2.4, "Stück") == 2.0
    assert round_to_purchasable(0.5, "Zehen") == 1.0
    assert round_to_purchasable(1.2, "Bund") == 1.0


def test_gebinde_werden_aufgerundet():
    # "Kresse 0,46 Schale" / "Sauerteigbrot 3,7 Scheiben" waren unkaufbar
    assert round_to_purchasable(0.46, "Schale") == 1.0
    assert round_to_purchasable(3.7, "Scheiben") == 4.0
    assert round_to_purchasable(1.85, "Zweig") == 2.0
    assert round_to_purchasable(0.4, "Portion") == 1.0


def test_vortagsreste_sind_kein_einkaufsposten():
    from app.services.grocery_engine import _is_leftover_ingredient

    assert _is_leftover_ingredient("Chili-Reste") is True
    assert _is_leftover_ingredient("Hähnchen-Curry-Reste") is True
    assert _is_leftover_ingredient("Reste") is True
    # echte Zutaten bleiben
    assert _is_leftover_ingredient("Restekartoffeln") is False
    assert _is_leftover_ingredient("Paniermehl") is False