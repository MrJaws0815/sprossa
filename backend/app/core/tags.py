"""F-05: Kontrolliertes Tag-Vokabular.

Vorher waren Tag-Slugs roh im UI sichtbar ("cook_once", "laktose"), es gab
Dubletten (ei/eier, haehnchen/huhn, burrito/burritos, dessert/nachtisch) und
einen Tippfehler (jucatan). Jeder Tag hat jetzt:

- slug:    stabiler Wert in der Datenbank
- label:   Anzeigename im UI
- gruppe:  kueche | diaet | zeit | saison | eigenschaft | allgern | gericht

Aliase werden beim Normalisieren auf den kanonischen Slug abgebildet.
"""

from __future__ import annotations

# slug -> (Anzeigename, Gruppe)
VOKABULAR: dict[str, tuple[str, str]] = {
    # Kuechen
    "deutsch": ("Deutsch", "kueche"),
    "bayerisch": ("Bayerisch", "kueche"),
    "süddeutsch": ("Süddeutsch", "kueche"),
    "alpen": ("Alpenküche", "kueche"),
    "italienisch": ("Italienisch", "kueche"),
    "neapel": ("Neapel", "kueche"),
    "sizilien": ("Sizilien", "kueche"),
    "piemont": ("Piemont", "kueche"),
    "toskana": ("Toskana", "kueche"),
    "griechisch": ("Griechisch", "kueche"),
    "türkei": ("Türkisch", "kueche"),
    "libanon": ("Libanesisch", "kueche"),
    "marokko": ("Marokkanisch", "kueche"),
    "ägypten": ("Ägyptisch", "kueche"),
    "orientalisch": ("Orientalisch", "kueche"),
    "asiatisch": ("Asiatisch", "kueche"),
    "chinesisch": ("Chinesisch", "kueche"),
    "japanisch": ("Japanisch", "kueche"),
    "koreanisch": ("Koreanisch", "kueche"),
    "thai": ("Thailändisch", "kueche"),
    "vietnam": ("Vietnamesisch", "kueche"),
    "indisch": ("Indisch", "kueche"),
    "indonesisch": ("Indonesisch", "kueche"),
    "malaysia": ("Malaysisch", "kueche"),
    "singapur": ("Singapur", "kueche"),
    "mexikanisch": ("Mexikanisch", "kueche"),
    "yucatan": ("Yucatán", "kueche"),
    "amerikanisch": ("Amerikanisch", "kueche"),
    "hawaii": ("Hawaiianisch", "kueche"),
    "soulfood": ("Soulfood", "kueche"),
    "fusion": ("Fusion", "kueche"),
    # Diaet
    "vegetarisch": ("Vegetarisch", "diaet"),
    "vegan": ("Vegan", "diaet"),
    "fleisch": ("Fleisch", "diaet"),
    "fisch": ("Fisch", "diaet"),
    # Zeit
    "schnell": ("Schnell", "zeit"),
    "meal_prep": ("Meal-Prep", "zeit"),
    "low-and-slow": ("Low and Slow", "zeit"),
    # Saison
    "frühling": ("Frühling", "saison"),
    "sommer": ("Sommer", "saison"),
    "herbst": ("Herbst", "saison"),
    "winter": ("Winter", "saison"),
    "saisonal": ("Saisonal", "saison"),
    # Eigenschaften
    "kinderfreundlich": ("Kinderfreundlich", "eigenschaft"),
    "familie": ("Familie", "eigenschaft"),
    "gesund": ("Gesund", "eigenschaft"),
    "leicht": ("Leicht", "eigenschaft"),
    "scharf": ("Scharf", "eigenschaft"),
    "süss-sauer": ("Süß-sauer", "eigenschaft"),
    "cook_once": ("Cook-Once", "eigenschaft"),
    "festtag": ("Festtag", "eigenschaft"),
    "sonntagsessen": ("Sonntagsessen", "eigenschaft"),
    "party": ("Party", "eigenschaft"),
    "grillen": ("Grillen", "eigenschaft"),
    "schmoren": ("Schmoren", "eigenschaft"),
    "frittiert": ("Frittiert", "eigenschaft"),
    "paniert": ("Paniert", "eigenschaft"),
    "backen": ("Backen", "eigenschaft"),
    "snack": ("Snack", "eigenschaft"),
    "brunch": ("Brunch", "eigenschaft"),
    "süss": ("Süß", "eigenschaft"),
    "süßspeise": ("Süßspeise", "eigenschaft"),
    # Gerichtarten
    "hauptgericht": ("Hauptgericht", "gericht"),
    "vorspeise": ("Vorspeise", "gericht"),
    "beilage": ("Beilage", "gericht"),
    "suppe": ("Suppe", "gericht"),
    "eintopf": ("Eintopf", "gericht"),
    "auflauf": ("Auflauf", "gericht"),
    "ofengericht": ("Ofengericht", "gericht"),
    "pfanne": ("Pfannengericht", "gericht"),
    "wok": ("Wok", "gericht"),
    "bowl": ("Bowl", "gericht"),
    "salat": ("Salat", "gericht"),
    "sandwich": ("Sandwich", "gericht"),
    "burger": ("Burger", "gericht"),
    "pizza": ("Pizza", "gericht"),
    "pasta": ("Pasta", "gericht"),
    "nudeln": ("Nudeln", "gericht"),
    "reis": ("Reis", "gericht"),
    "risotto": ("Risotto", "gericht"),
    "kartoffeln": ("Kartoffeln", "gericht"),
    "polenta": ("Polenta", "gericht"),
    "couscous": ("Couscous", "gericht"),
    "quinoa": ("Quinoa", "gericht"),
    "dumplings": ("Dumplings", "gericht"),
    "curry": ("Curry", "gericht"),
    "tajine": ("Tajine", "gericht"),
    "burrito": ("Burrito", "gericht"),
    "enchiladas": ("Enchiladas", "gericht"),
    "fajitas": ("Fajitas", "gericht"),
    "quesadillas": ("Quesadillas", "gericht"),
    "tacos": ("Tacos", "gericht"),
    "shawarma": ("Shawarma", "gericht"),
    "pie": ("Pie", "gericht"),
    "kuchen": ("Kuchen", "gericht"),
    "gebäck": ("Gebäck", "gericht"),
    "brot": ("Brot", "gericht"),
    "dessert": ("Dessert", "gericht"),
    "frühstück": ("Frühstück", "gericht"),
    "sauce": ("Sauce", "gericht"),
    "dip": ("Dip", "gericht"),
    "gemüse": ("Gemüse", "gericht"),
    "gefüllt": ("Gefüllt", "gericht"),
    # Zutaten-Schlagworte
    "huhn": ("Huhn", "zutat"),
    "hähnchen": ("Hähnchen", "zutat"),
    "rind": ("Rind", "zutat"),
    "schwein": ("Schwein", "zutat"),
    "lamm": ("Lamm", "zutat"),
    "kalb": ("Kalb", "zutat"),
    "schinken": ("Schinken", "zutat"),
    "fisch": ("Fisch", "zutat"),
    "lachs": ("Lachs", "zutat"),
    "thunfisch": ("Thunfisch", "zutat"),
    "garnelen": ("Garnelen", "zutat"),
    "meeresfrüchte": ("Meeresfrüchte", "zutat"),
    "tofu": ("Tofu", "zutat"),
    "soja": ("Soja", "zutat"),
    "hülsenfrüchte": ("Hülsenfrüchte", "zutat"),
    "pilze": ("Pilze", "zutat"),
    "tomaten": ("Tomaten", "zutat"),
    "paprika": ("Paprika", "zutat"),
    "mais": ("Mais", "zutat"),
    "kohl": ("Kohl", "zutat"),
    "spargel": ("Spargel", "zutat"),
    "joghurt": ("Joghurt", "zutat"),
    "obst": ("Obst", "zutat"),
    "mole": ("Mole", "zutat"),
    "bbq": ("BBQ", "zutat"),
}

# Alias -> kanonischer Slug (F-05: Dubletten und Tippfehler)
ALIASE: dict[str, str] = {
    "eier": "ei",
    "hähnchen": "huhn",
    "hühnchen": "huhn",
    "nachtisch": "dessert",
    "burritos": "burrito",
    "jucatan": "yucatan",
    "veggie": "vegetarisch",
    "hühnchen": "huhn",
}


def kanonisch(tag: str) -> str:
    """Normalisiert einen Tag-Slug auf den kanonischen Wert."""
    t = (tag or "").strip().lower()
    return ALIASE.get(t, t)


def anzeige(tag: str) -> str:
    """Anzeigename eines Tags (Fallback: der Slug selbst)."""
    return VOKABULAR.get(kanonisch(tag), (tag, "sonstig"))[0]


def gruppe(tag: str) -> str:
    return VOKABULAR.get(kanonisch(tag), (tag, "sonstig"))[1]
