"""SPR-002b: Regeln der Allergen-Erkennung, die zu Fehl-Taggungen geführt haben.

Jeder Fall hier war ein echter Fehler in den Daten (14.12.2026):
 * Komposita mit dem Allergen am Wortende wurden gar nicht erkannt
   ("Naturjoghurt", "Fleischbrühe", "Apfelessig") — fehlende Allergene.
 * Kurze Stichwörter trafen fremde Wörter ("Salbei"/"Weißkohl" → Ei,
   "Erdnussbutter" → Milch, "Erdnüsse" → Schalenfrüchte) — falsche Allergene,
   die milchfreie Haushalte Rezepte kosteten.
 * ß/Umlaute wurden bei der Normalisierung zu Leerzeichen und erzeugten
   Phantom-Wörter ("Weißkohl" → "wei kohl" → Treffer auf "ei").
"""
import pytest

from app.core.allergens import erkenne_allergene, _normalisiere


def hat(zutaten, key):
    return key in erkenne_allergene(zutaten)


@pytest.mark.parametrize("zutat,key,erwartet", [
    # Komposita am Wortende müssen erkannt werden
    ("Naturjoghurt", "milch", True),
    ("Fleischbrühe", "sellerie", True),
    ("Gemüsebrühe", "sellerie", True),
    ("Apfelessig", "sulfite", True),
    ("Reisessig", "sulfite", True),
    ("Mirin (japanischer Reiswein)", "sulfite", True),
    ("Weißweinessig", "sulfite", True),
    ("Weizentortillas", "gluten", True),
    ("Eiernudeln", "ei", True),
    ("Naturtofu, fest", "soja", True),
    ("Speisequark (20%)", "milch", True),
    # ... aber nicht über eine Wortmitte
    ("Schweinefleisch", "sulfite", False),
    # Pflanzenmilch ist keine Milch
    ("Kokosmilch", "milch", False),
    ("Sojamilch", "milch", False),
    ("Mandelmilch", "milch", False),
    ("Hafermilch", "milch", False),
    ("Kokosmilch und Milch", "milch", True),
    ("Buttermilch", "milch", True),
    ("Butternut-Kürbis", "milch", False),
    ("Sojajoghurt", "milch", False),
    # kurze Stichwörter treffen keine fremden Wörter
    ("Salbei", "ei", False),
    ("Frischer Salbei", "ei", False),
    ("Weißkohl", "ei", False),
    ("Eisbergsalat", "ei", False),
    ("Ei", "ei", True),
    ("Eier", "ei", True),
    # Erdnuss ist ein eigenes Allergen, keine Schalenfrucht
    ("Erdnüsse", "schalenfruechte", False),
    ("Erdnüsse", "erdnuss", True),
    ("Erdnussbutter", "milch", False),
    ("Erdnussbutter (cremig)", "erdnuss", True),
    ("Mandeln", "schalenfruechte", True),
    ("Muskatnuss", "schalenfruechte", False),
    # Ausnahme bleibt Ausnahme
    ("Dashi-Brühe", "sellerie", False),
])
def test_allergen_matching(zutat, key, erwartet):
    assert hat([zutat], key) is erwartet


def test_normalisierung_behaelt_umlaute_als_buchstaben():
    # Vorher wurde "Weißkohl" zu "wei kohl": Phantom-Wort "wei", das auf "ei" traf.
    assert _normalisiere("Weißkohl") == "weisskohl"
    assert _normalisiere("Gemüsebrühe") == "gemuesebruehe"
    assert _normalisiere("Erdnüsse") == "erdnuesse"


def test_veganes_kokoscurry_ist_milchfrei():
    zutaten = ["Kokosmilch", "Rote Currypaste", "Tofu", "Brokkoli", "Reis"]
    erkannt = erkenne_allergene(zutaten)
    assert "milch" not in erkannt
    assert "soja" in erkannt
