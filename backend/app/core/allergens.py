"""F-06: Die 14 EU-Hauptallergene (Anhang II LMIV).

Vorher gab es nur fuenf Tags (Gluten, Laktose, Nuesse, Ei, Soja). Erdnuss war
nicht von Schalenfruechten getrennt, Fisch, Krebstiere, Sellerie, Senf, Sesam,
Lupinen, Weichtiere und Sulfite fehlten ganz.

Erkennung erfolgt auf Zutatenebene: Ein Rezept "enthaelt" ein Allergen, wenn
eine seiner Zutaten dem Schluesselwort zugeordnet ist. Reine Tags reichen
nicht - "Tomatensauce" kann Gluten enthalten, muss aber nicht.
"""

from __future__ import annotations

import re
import unicodedata

# Schluessel -> (Anzeigename, Schluesselwoerter)
ALLERGENE: dict[str, tuple[str, tuple[str, ...]]] = {
    "gluten": ("Gluten", (
        "weizen", "mehl", "brot", "broetchen", "brötchen", "semmel", "baguette",
        "nudel", "pasta", "spaghetti", "spagetti", "penne", "fusilli", "rigatoni",
        "tortellini", "gnocchi", "couscous", "bulgur", "gerste", "roggen", "dinkel",
        "hafer", "panko", "paniermehl", "panade", "sojasauce", "sojasoße", "bier",
        "pita", "tortilla", "wraps", "croissant", "kuchen", "keks", "griess", "grieß",
    )),
    "krebstiere": ("Krebstiere", (
        "garnele", "garnelen", "scampi", "krebs", "hummer", "languste",
    )),
    "ei": ("Eier", (
        "ei", "eier", "eigelb", "eiweiss", "eiweiß", "mayonnaise", "mayo",
    )),
    "fisch": ("Fisch", (
        "fisch", "lachs", "thunfisch", "anchovis", "sardine", "kabeljau",
        "forelle", "dorsch", "fischsauce", "matjes", "hering", "seelachs",
    )),
    "erdnuss": ("Erdnüsse", (
        "erdnuss", "erdnüsse", "erdnuesse", "erdnussbutter", "erdnussöl", "erdnussoel",
    )),
    "soja": ("Soja", (
        "soja", "tofu", "edamame", "miso", "tamari", "tempeh",
    )),
    "milch": ("Milch", (
        "milch", "sahne", "butter", "kaese", "käse", "joghurt", "quark", "schmand",
        "creme fraiche", "crème fraîche", "gouda", "mozzarella", "parmesan",
        "feta", "pecorino", "buttermilch", "fraiche",
    )),
    "schalenfruechte": ("Schalenfrüchte", (
        "mandel", "mandeln", "cashew", "walnuss", "walnüsse", "walnuesse",
        "haselnuss", "haselnüsse", "haselnuesse", "pistazie", "pekannuss",
        "macadamia", "pinienkern", "nüsse", "nuesse", "nuss",
    )),
    "sellerie": ("Sellerie", ("sellerie",)),
    "senf": ("Senf", ("senf", "mustard")),
    "sesam": ("Sesam", ("sesam", "tahin", "tahini", "sesampaste")),
    "sulfite": ("Sulfite", (
        "wein", "weisswein", "weißwein", "rotwein", "essig", "sherry", "portwein",
        "getrocknete früchte", "getrocknete fruechte", "rosinen", "aperitif",
    )),
    "lupinen": ("Lupinen", ("lupine", "lupinenmehl")),
    "weichtiere": ("Weichtiere", (
        "muschel", "muscheln", "tintenfisch", "kalmar", "oktopus", "austern",
        "jakobsmuschel",
    )),
}

# Tags, die ebenfalls auf ein Allergen hinweisen (Fallback)
TAG_HINWEISE: dict[str, str] = {
    "gluten": "gluten",
    "laktose": "milch",
    "ei": "ei",
    "nuesse": "schalenfruechte",
    "soja": "soja",
    "fisch": "fisch",
    "garnelen": "krebstiere",
    "meeresfruechte": "weichtiere",
    "thunfisch": "fisch",
    "lachs": "fisch",
}


def _normalisiere(text: str) -> str:
    t = unicodedata.normalize("NFKD", (text or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]+", " ", t)


def erkenne_allergene(zutaten: list[str], tags: list[str] | None = None) -> list[str]:
    """Gibt die kanonischen Allergen-Schluessel eines Rezepts zurueck."""
    treffer: set[str] = set()
    norm_zutaten = [_normalisiere(z) for z in zutaten]
    for key, (_label, woerter) in ALLERGENE.items():
        for wort in woerter:
            wn = _normalisiere(wort)
            if not wn:
                continue
            if any(re.search(rf"\b{re.escape(wn)}", z) for z in norm_zutaten):
                treffer.add(key)
                break
    for tag in tags or []:
        hinweis = TAG_HINWEISE.get(_normalisiere(tag).replace(" ", "_"))
        if hinweis:
            treffer.add(hinweis)
    return sorted(treffer)


# Alte Schluessel aus Bestandsdaten (vor F-06) auf die 14 EU-Allergene
ALIASE: dict[str, str] = {
    "laktose": "milch",
    "nuesse": "schalenfruechte",
    "nüsse": "schalenfruechte",
    "eier": "ei",
    "garnelen": "krebstiere",
    "meeresfruechte": "weichtiere",
    "meeresfrüchte": "weichtiere",
    "thunfisch": "fisch",
    "lachs": "fisch",
    "erdnuesse": "erdnuss",
    "erdnüsse": "erdnuss",
}


def kanonisch(key: str) -> str:
    """Bildet alte oder abweichende Schluessel auf die 14 EU-Allergene ab."""
    k = (key or "").strip().lower()
    return ALIASE.get(k, k)


def schluesselwoerter(key: str) -> tuple[str, ...]:
    """Zutaten-Schluesselwoerter eines Allergens (leer bei unbekanntem Schluessel)."""
    eintrag = ALLERGENE.get(kanonisch(key))
    return eintrag[1] if eintrag else ()


def ist_bekannt(key: str) -> bool:
    return kanonisch(key) in ALLERGENE


def anzeige(key: str) -> str:
    return ALLERGENE.get(kanonisch(key), (key, ()))[0]