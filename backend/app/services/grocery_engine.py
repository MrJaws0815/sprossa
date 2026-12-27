"""Grocery-Engine: Aus Wochen-/Monatsplänen Einkaufslisten generieren.

Domain-Regeln (TDD-Anker):
1. Alle Zutaten über alle Slots eines Zeitraums werden summiert
2. CookOnce-EatTwice-Rezepte werden NUR einfach in die Summe eingerechnet
3. Zutaten werden nach Kategorie gruppiert (Gemüse, Fleisch, etc.)
4. Selbe Zutat (gleiche Einheit) wird aufsummiert
5. Optionale Zutaten werden gesondert markiert
6. Substitutionen werden angewandt falls konfiguriert
"""
import csv
import io
import re
from collections import defaultdict
from datetime import date, timedelta
from functools import lru_cache
from typing import Any, Iterable, Optional, Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.database import (
    GroceryItem as GroceryItemModel,
    GroceryList as GroceryListModel,
    MealSlot,
    Recipe,
    RecipeIngredient,
    WeeklyPlan,
)
from app.repositories.grocery import GroceryItemRepository, GroceryListRepository
from app.repositories.ingredient import IngredientRepository
from app.repositories.recipe import RecipeRepository
from app.services.pack_sizes import kaufmenge


# ─── Supermarkt-Gang-Reihenfolge (konfigurierbar) ─────────────────────────
# Reihenfolge, in der ein Supermarkt üblicherweise durchlaufen wird. Jeder
# Eintrag ist (Gang-Label, Kategorie-Slugs). Ein Supermarkt-spezifisches
# Profil kann diese Liste später ersetzen oder erweitern; alle Funktionen
# unten akzeptieren optional eine eigene `gang_order`.
#
# Werbeaussage "nach Supermarkt-Gängen gruppiert" hängt an dieser Konstante.
SUPERMARKET_GANG_ORDER: list[tuple[str, tuple[str, ...]]] = [
    # Slug-Listen enthalten sowohl die kanonischen Labels (nach Task 53) als
    # auch historische DE/EN-Varianten, damit alte Daten weiter sortieren.
    ("Gemüse", ("gemüse", "gemuese", "vegetables", "gemüse & kräuter", "kräuter", "algen")),
    ("Obst", ("obst", "fruit", "fruits", "beeren")),
    ("Fleisch/Fisch", (
        "fleisch", "meat", "geflügel", "wurst", "fleisch & fisch",
        "fisch", "fish", "meeresfrüchte", "fisch & meeresfrüchte", "seafood",
    )),
    ("Milchprodukte/Eier", (
        "milchprodukte", "milchprodukte & eier", "dairy", "dairy & eggs",
        "eier", "eggs", "käse",
    )),
    ("Backwaren", ("backwaren", "bread", "bakery", "backzutaten", "baking", "grains")),
    ("Tiefkühl", ("tiefkühl", "tiefkuehl", "frozen", "tk & fertigprodukte")),
    ("Getränke", ("getränke", "getraenke", "beverages", "drinks")),
    ("Vorrat/Konserven", (
        "vorrat", "vorrat & konserven", "konserven", "canned", "condiments",
        "pantry", "getreide", "reis & getreide", "nudeln", "hülsenfrüchte",
        "nüsse", "soßen & öle", "soßen & oele", "sauces", "oils",
    )),
    ("Gewürze", ("gewürze", "gewuerze", "spices", "gewürze & brühen", "brühen")),
    ("Sonstiges", ("other", "sonstiges", "misc", "küchenbedarf", "kuechenbedarf", "hilfsmittel", "tofu")),
]

GANG_ORDER: list[str] = [label for label, _ in SUPERMARKET_GANG_ORDER]

# ─── Supermarkt-spezifische Gang-Reihenfolgen (Task 82) ───────────────────
# Jede Kette hat ihre eigene, realistische Laufreihenfolge. Die Gang-Labels
# bleiben identisch, nur die Reihenfolge variiert. "anderer" fällt auf Rewe
# zurück (siehe get_gang_order).
_GANG_SLUGS: dict[str, tuple[str, ...]] = {
    label: slugs for label, slugs in SUPERMARKET_GANG_ORDER
}

SUPERMARKET_GANG_ORDERS: dict[str, list[tuple[str, tuple[str, ...]]]] = {
    "rewe": list(SUPERMARKET_GANG_ORDER),
    "aldi": [
        ("Backwaren", _GANG_SLUGS["Backwaren"]),
        ("Gemüse", _GANG_SLUGS["Gemüse"]),
        ("Obst", _GANG_SLUGS["Obst"]),
        ("Milchprodukte/Eier", _GANG_SLUGS["Milchprodukte/Eier"]),
        ("Fleisch/Fisch", _GANG_SLUGS["Fleisch/Fisch"]),
        ("Tiefkühl", _GANG_SLUGS["Tiefkühl"]),
        ("Vorrat/Konserven", _GANG_SLUGS["Vorrat/Konserven"]),
        ("Getränke", _GANG_SLUGS["Getränke"]),
        ("Gewürze", _GANG_SLUGS["Gewürze"]),
        ("Sonstiges", _GANG_SLUGS["Sonstiges"]),
    ],
    "edeka": [
        ("Obst", _GANG_SLUGS["Obst"]),
        ("Gemüse", _GANG_SLUGS["Gemüse"]),
        ("Fleisch/Fisch", _GANG_SLUGS["Fleisch/Fisch"]),
        ("Milchprodukte/Eier", _GANG_SLUGS["Milchprodukte/Eier"]),
        ("Backwaren", _GANG_SLUGS["Backwaren"]),
        ("Tiefkühl", _GANG_SLUGS["Tiefkühl"]),
        ("Getränke", _GANG_SLUGS["Getränke"]),
        ("Vorrat/Konserven", _GANG_SLUGS["Vorrat/Konserven"]),
        ("Gewürze", _GANG_SLUGS["Gewürze"]),
        ("Sonstiges", _GANG_SLUGS["Sonstiges"]),
    ],
    "lidl": [
        ("Backwaren", _GANG_SLUGS["Backwaren"]),
        ("Obst", _GANG_SLUGS["Obst"]),
        ("Gemüse", _GANG_SLUGS["Gemüse"]),
        ("Fleisch/Fisch", _GANG_SLUGS["Fleisch/Fisch"]),
        ("Milchprodukte/Eier", _GANG_SLUGS["Milchprodukte/Eier"]),
        ("Tiefkühl", _GANG_SLUGS["Tiefkühl"]),
        ("Vorrat/Konserven", _GANG_SLUGS["Vorrat/Konserven"]),
        ("Getränke", _GANG_SLUGS["Getränke"]),
        ("Gewürze", _GANG_SLUGS["Gewürze"]),
        ("Sonstiges", _GANG_SLUGS["Sonstiges"]),
    ],
}
# "anderer" ist ein Alias für Rewe (Fallback).
SUPERMARKET_GANG_ORDERS["anderer"] = SUPERMARKET_GANG_ORDERS["rewe"]


def get_gang_order(
    supermarket: Optional[str],
) -> list[tuple[str, tuple[str, ...]]]:
    """Liefert die Gang-Reihenfolge zur Supermarkt-Kette (Fallback: Rewe).

    Case-insensitive; unbekannte/leere Werte fallen auf Rewe zurück.
    """
    key = str(supermarket or "").strip().lower()
    return SUPERMARKET_GANG_ORDERS.get(key, SUPERMARKET_GANG_ORDERS["rewe"])


# ─── Zutaten-Gruppierungsregeln (Task 81, SPR-012) ────────────────────────
# Rezepte behalten ihre spezifische Zutat; nur die EINKAUFSLISTE fasst
# Varianten, Synonyme und Schreibweisen zu EINEM Posten zusammen.
#
# SPR-012: Ein Eintrag ist (Regex, Anzeigename, erlaubte Kategorien, Variante).
#  - Der Anzeigename ist kanonisch und in korrekter deutscher Schreibweise
#    (keine ae/oe/ue-Ersatzschreibungen wie "Kaese").
#  - Regeln mit Kategorie-Liste greifen nur in passenden Abteilungen, damit
#    z. B. "Paprika" (Gemüse) nicht das Gewürz "Paprikapulver" einsaugt.
#  - "Variante" ist ein optionales Label für den Klammerzusatz; sonst wird es
#    aus dem Originalnamen abgeleitet ("Kartoffeln (festkochend)").
INGREDIENT_GROUP_RULES: list[tuple[str, str, Optional[tuple[str, ...]], Optional[str]]] = [
    # (Regex, Gruppenname, optionale erlaubte Kategorien, Varianten-Label)
    (r"^s[uü](?:ß|ss)?kartoffeln$", "Süßkartoffeln", ("gemüse", "gemuese", "vegetables"), None),
    (r"^(?:junge\s+)?kartoffeln$", "Kartoffeln", ("gemüse", "gemuese", "vegetables"), None),
    (r"(?:cherry)?tomaten$", "Tomaten", ("gemüse", "gemuese", "vegetables"), None),
    # SPR-012: Knoblauch ist Gemüse – vorher je nach Rezept "Sonstiges".
    (r"^knoblauch(?:zehe|zehen)?$", "Knoblauch", None, None),
    (r"^zwiebeln?$", "Zwiebeln", ("gemüse", "gemuese", "vegetables"), None),
    # S-06: Synonyme zusammenfuehren (S-06 nennt Porree = Lauch)
    (r"^(?:lauch|porree)$", "Lauch", None, None),
    # Brühen: "Brühe"/"Gemüsebrühe" sind ein Artikel, Hühner-/Rinderbrühe
    # bleiben getrennt (verschiedene Produkte, SPR-012 nur Kategorie-Fix).
    (r"^(?:brühe|bruehe|gemüsebrühe|gemuesebruehe)$", "Gemüsebrühe", None, None),
    (r"^(?:h[üu]hnerbr[üu]he|huehnerbruehe)$", "Hühnerbrühe", None, None),
    (r"^(?:rinderbr[üu]he|rinderbruehe)$", "Rinderbrühe", None, None),
    # S-06: Sauerrahm = Sour Cream
    (r"^(?:sauerrahm|sour\s*cream|schmand)$", "Sauerrahm", None, None),
    (r"^(?:äpfel|aepfel|apfel)$", "Äpfel", ("obst", "fruit", "fruits"), None),
    (r"^(?:karotten|m[oö]hren|moehren|mohrr(?:ü|ue)ben)$", "Karotten", ("gemüse", "gemuese", "vegetables"), None),
    (r"^paprika$", "Paprika", ("gemüse", "gemuese", "vegetables"), None),
    (r"^(?:käse|kaese)$", "Käse", ("milchprodukte", "milchprodukte & eier", "dairy", "dairy & eggs", "käse"), None),
    (r"^mehl$", "Mehl", ("backwaren", "bread", "bakery", "backzutaten", "baking", "grains"), None),
    (r"^reis$", "Reis", ("vorrat", "vorrat & konserven", "konserven", "pantry", "getreide", "reis & getreide"), None),
    (r"^nudeln?$", "Nudeln", ("vorrat", "vorrat & konserven", "konserven", "pantry", "nudeln"), None),
    (r"^butter$", "Butter", ("milchprodukte", "milchprodukte & eier", "dairy", "dairy & eggs"), None),
    (r"^milch$", "Milch", ("milchprodukte", "milchprodukte & eier", "dairy", "dairy & eggs"), None),
    (r"^sahne$", "Sahne", ("milchprodukte", "milchprodukte & eier", "dairy", "dairy & eggs"), None),
    (r"^joghurt$", "Joghurt", ("milchprodukte", "milchprodukte & eier", "dairy", "dairy & eggs"), None),
    (r"^quark$", "Quark", ("milchprodukte", "milchprodukte & eier", "dairy", "dairy & eggs"), None),
    # SPR-012: "Ei (1 Stück)" + "Eier (3 Stück)" waren zwei Zeilen.
    (r"^(?:ei|eier|h[üu]hnerei(?:er)?|huehnerei(?:er)?)$", "Eier", None, None),
    # SPR-012: "Paprika edelsüß" + "Paprikapulver (edelsüß)" waren zwei Zeilen.
    # Nur Pulver-/Edelsüß-Formen – die Gemüsepaprika bleibt eigener Artikel.
    (r"^(?:paprikapulver|paprika\s+edels[uü](?:ß|ss)|edels[uü](?:ß|ss)e?s?\s+paprikapulver|"
     r"paprikapulver\s+edels[uü](?:ß|ss)|paprikapulver\s+edels[uü](?:ß|ss)e?s?)$",
     "Paprikapulver (edelsüß)", None, None),
    (r"^(?:paprikapulver\s+rosenscharf|paprika\s+rosenscharf)$", "Paprikapulver (rosenscharf)", None, None),
    # SPR-012: "Schwarzer Pfeffer" ↔ "Pfeffer" ↔ "Pfeffer (grob)"
    (r"^(?:(?:schwarz|wei(?:ß|ss)|grob|fein|gemahlen|gestoßen|gestossen)e?[rs]?\s+)?"
     r"pfeffer(?:k[oö]rner)?"
     r"(?:\s+(?:schwarz|wei(?:ß|ss)|grob|fein|gemahlen|gestoßen|gestossen))?$", "Pfeffer", None, None),
    # SPR-012: "Kreuzkümmelsamen" ↔ "Kreuzkümmel"
    (r"^kreuzk[uü]mmel(?:samen)?$", "Kreuzkümmel", None, None),
    (r"^k[uü]mmel(?:samen)?$", "Kümmel", None, None),
    # SPR-012: Öl/Olivenöl/Rapsöl/Pflanzenöl waren vier Zeilen.
    (r"^(?:öl|oel)$", "Öl", None, None),
    (r"^(?:pflanzenöl|pflanzenoel|rapsöl|rapsol|olivenöl|olivenoel|sonnenblumenöl|sonnenblumenoel|"
     r"keimöl|keimol|erdnussöl|erdnussoel|distelöl|disteloel)$", "Öl", None, None),
    # SPR-012: Zitronensaft stand unter "Obst".
    (r"^zitronensaft$", "Zitronensaft", None, None),
]

_GROUP_RULES_COMPILED = [
    (re.compile(pattern, re.IGNORECASE), group, categories, variant)
    for pattern, group, categories, variant in INGREDIENT_GROUP_RULES
]

# SPR-012: Schreibweisen mit ae/oe/ue werden auf Umlaute abgebildet. Bewusst
# nur bekannte Wörter – ein pauschales ae→ä würde "Zuckerschoten" o. ä. zerlegen.
_UMLAUT_TOKENS: dict[str, str] = {
    "kaese": "käse", "oel": "öl", "aepfel": "äpfel", "moehren": "möhren",
    "bruehe": "brühe", "gemuese": "gemüse", "gewuerze": "gewürze",
    "haehnchen": "hähnchen", "huehner": "hühner", "huehnerei": "hühnerei",
    "wuerfel": "würfel", "kuemmel": "kümmel", "edelsuess": "edelsüß",
    "suess": "süß", "susses": "süßes", "weiss": "weiß", "weis": "weiß",
    "heiss": "heiß", "gross": "groß", "groesse": "größe", "muesli": "müsli",
    "toepfe": "töpfe", "spaetzle": "spätzle", "kloesse": "klöße",
    "sauerrahm": "sauerrahm", "paeckchen": "päckchen", "ruecken": "rücken",
    "waehe": "wähe", "bueffel": "büffel", "moertele": "mörtele",
}

# SPR-012: Öl-Varianten erscheinen als Klammerzusatz statt als eigene Zeile.
_OIL_VARIANTS: dict[str, str] = {
    "olivenöl": "Olivenöl", "olivenoel": "Olivenöl",
    "rapsöl": "Rapsöl", "rapsol": "Rapsöl",
    "pflanzenöl": "Pflanzenöl", "pflanzenoel": "Pflanzenöl",
    "sonnenblumenöl": "Sonnenblumenöl", "sonnenblumenoel": "Sonnenblumenöl",
    "keimöl": "Keimöl", "keimol": "Keimöl",
    "erdnussöl": "Erdnussöl", "erdnussoel": "Erdnussöl",
    "distelöl": "Distelöl", "disteloel": "Distelöl",
}


def _fix_umlauts(text: str) -> str:
    """Ersetzt bekannte ae/oe/ue-Schreibweisen durch Umlaute (SPR-012)."""
    value = str(text or "")

    def _ersetze(match: re.Match) -> str:
        wort = match.group(0)
        ersatz = _UMLAUT_TOKENS.get(wort.lower())
        if not ersatz:
            return wort
        return ersatz if wort.islower() else ersatz[:1].upper() + ersatz[1:]

    return re.sub(r"[A-Za-zÄÖÜäöüß]+", _ersetze, value)


_PAREN_RE = re.compile(r"\s*\([^)]*\)")

# S-06: Zubereitungs- und Zustandsangaben gehoeren nicht in den Artikelnamen.
# Sie standen bisher als Klammer-/Kommazusatz im Namen und erzeugten Dubletten
# in der Einkaufsliste ("Knoblauch" + "Knoblauchzehe, gehackt",
# "Gemüsebrühe" + "Gemüsebrühe (Pulver)", "Gouda" + "Gouda (gerieben)").
_PREP_WORDS: tuple[str, ...] = (
    "gehackt", "gehackte", "gehackter", "gehacktes",
    "gerieben", "geriebene", "geriebener", "geriebenes",
    "gemahlen", "gemahlene", "gemahlener",
    "geschnitten", "geschnittene", "gewürfelt", "gewuerfelt",
    "frisch", "frische", "frischer", "frisches",
    "getrocknet", "getrocknete", "getrockneter",
    "geröstet", "geroestet", "gekocht", "vorgekocht", "abgetropft",
    "tiefgekühlt", "tiefgekuehlt", "gefroren", "reif", "reife",
    "optional", "natur", "pulver", "fest", "fein", "grob", "halb",
    "in scheiben", "in stücken", "in stuecken", "am stück",
    "vakuumiert", "vakuumverpackt", "geschält", "geschaelt", "entkernt",
    "in ringen", "in streifen", "fein gehackt", "grob gehackt",
)
_PREP_RE = re.compile(
    r"(?:^|[\s,]+)(?:" + "|".join(re.escape(w) for w in _PREP_WORDS) + r")(?=$|[\s,]+)",
    re.IGNORECASE,
)


def _strip_preparation(name: str) -> str:
    """Entfernt Klammerzusatz und Zubereitungsangabe, behaelt Schreibweise."""
    value = _PAREN_RE.sub(" ", str(name or ""))
    value = _PREP_RE.sub(" ", value)
    value = value.replace(",", " ")
    return " ".join(value.split()).strip(" -")


def _normalize_ingredient_name(name: str) -> str:
    """Entfernt Klammerzusätze, normalisiert Whitespace/Umlaute und lowercase."""
    return _fix_umlauts(_strip_preparation(name)).lower()


# SPR-012: Kategorie-Korrekturen. Die Rezeptdaten führen einzelne Zutaten in
# der falschen Abteilung (Knoblauch mal "Sonstiges", Zitronensaft unter
# "Obst", Rinderbrühe unter "Gewürze", Kabeljau unter "Fleisch").
_FISCH_RE = re.compile(
    r"(?:fisch|kabeljau|lachs|seelachs|forelle|garnelen|krabben|scampi|muschel|"
    r"thunfisch|sardine|hering|makrele|wolfsbarsch|dorade|zander|hecht|scholle|"
    r"pangasius|tilapia|heilbutt|seezunge)",
    re.IGNORECASE,
)
_NICHT_FISCH_RE = re.compile(r"(?:fischsauce|fischso(?:ß|ss)e|fischbr[üu]he|fischgew[üu]rz)", re.IGNORECASE)


def canonical_category(name: str, category: Optional[str] = None) -> Optional[str]:
    """Liefert die korrigierte Abteilung einer Zutat (SPR-012)."""
    normalized = _normalize_ingredient_name(name)
    if not normalized:
        return category
    if _FISCH_RE.search(normalized) and not _NICHT_FISCH_RE.search(normalized):
        return "Fisch"
    if normalized.startswith("knoblauch"):
        return "Gemüse"
    if normalized.startswith("zitronensaft"):
        return "Vorrat & Konserven"
    if normalized.endswith(("brühe", "bruehe", "fond")):
        return "Vorrat & Konserven"
    return category


def canonical_ingredient(
    name: str, category: Optional[str] = None
) -> tuple[str, Optional[str]]:
    """Bildet (kanonischer Anzeigename, korrigierte Kategorie) einer Zutat.

    SPR-012: EIN Artikel pro Zutat. "Ei", "Eier", "Kaese (geriebener käse)",
    "Paprika edelsüß", "Paprikapulver (edelsüß)" und "Schwarzer Pfeffer"
    landen jeweils auf demselben kanonischen Namen. Die Schreibweise ist
    korrektes Deutsch (Umlaute statt ae/oe/ue).
    """
    normalized = _normalize_ingredient_name(name)
    cat = str(category or "").strip() or None
    if not normalized:
        return "", cat
    niedrig = cat.lower() if cat else ""
    for regex, group, allowed, _variant in _GROUP_RULES_COMPILED:
        if allowed is not None and niedrig and niedrig not in allowed:
            continue
        if regex.match(normalized):
            return group, canonical_category(group, cat)
    display = _fix_umlauts(_strip_preparation(name))
    return display, canonical_category(display, cat)


def _group_key(name: str, category: Optional[str] = None) -> str:
    """Liefert den Gruppenschlüssel (kanonischer Name) für eine Zutat.

    Varianten (z. B. "Kartoffeln (festkochend)") werden auf ihren Grundnamen
    ("Kartoffeln") abgebildet. Kategorien schützen vor Fehlgruppierungen
    (z. B. Kartoffelklöße aus der Vorrat-Abteilung bleiben eigenständig).
    """
    canon, _cat = canonical_ingredient(name, category)
    return canon


_REDUNDANT_VARIANTS: frozenset[str] = frozenset({
    # Synonyme des Gruppennamens - als Varianten-Hinweis ueberfluessig
    # ("Karotten (möhren)", "Knoblauch (zehen)", "Zwiebeln (zwiebel)").
    "möhren", "moehren", "mohrrüben", "mohrrueben",
    "zehe", "zehen", "zwiebel", "zwiebeln", "porree",
    # SPR-012: Singular/Plural derselben Zutat ist keine Variante.
    "ei", "eier", "hühnerei", "hühnereier", "huehnerei", "huehnereier",
    "kartoffel", "tomate", "apfel", "äpfel",
    # Reifegrad/Zustand ohne Einkaufsrelevanz ("Bananen (reife)")
    "reif", "reife", "reifer", "reifes", "klein", "kleine", "gross", "große",
})

# SPR-012: Bei diesen Synonym-Gruppen ist jede Schreibweise dieselbe Zutat –
# kein Varianten-Zusatz ("Pfeffer (schwarzer)" ist kein anderer Artikel).
_SILENT_VARIANT_GROUPS: frozenset[str] = frozenset({
    "Pfeffer", "Kreuzkümmel", "Kümmel", "Eier", "Käse",
    "Paprikapulver (edelsüß)", "Paprikapulver (rosenscharf)",
    "Zitronensaft", "Gemüsebrühe", "Hühnerbrühe", "Rinderbrühe", "Sauerrahm",
})

# Zahlen-/Mengenangaben im Klammerzusatz sind keine Variante
# ("Naturjoghurt (3,5%)" ≠ andere Joghurt-Sorte).
_NUMERIC_PAREN_RE = re.compile(
    r"^\s*\d+(?:[,.]\d+)?\s*(?:%|g|kg|ml|l|stück|stk|dose|dosen|el|tl|zehe|zehen)?\s*$",
    re.IGNORECASE,
)


def _variant_suffix(name: str, group: str) -> str:
    """Liefert den Varianten-Zusatz einer Zutat relativ zum Gruppennamen.

    Beispiele:
      "Kartoffeln (festkochend)", "Kartoffeln" -> "festkochend"
      "Kartoffeln", "Kartoffeln"              -> ""
      "Junge Kartoffeln", "Kartoffeln"        -> "junge"
      "Olivenöl", "Öl"                        -> "Olivenöl"  (SPR-012)
    """
    raw = str(name or "").strip()
    lowered = raw.lower()
    key = _normalize_ingredient_name(name)
    group_lower = group.lower()
    # SPR-012: Öle/Schreibweisen tragen ein explizites Varianten-Label.
    if group == "Öl" and key in _OIL_VARIANTS:
        return _OIL_VARIANTS[key]
    if lowered in _REDUNDANT_VARIANTS or key in _REDUNDANT_VARIANTS:
        return ""
    # Klammerinhalt extrahieren
    match = re.search(r"\(([^)]*)\)", raw)
    if match:
        inhalt = _fix_umlauts(match.group(1).strip().lower())
        if _NUMERIC_PAREN_RE.match(inhalt):
            return ""
        # SPR-012: Zubereitungshinweise sind keine Variante
        # ("Frühlingszwiebeln (zum garnieren, optional)").
        if _PREP_RE.search(inhalt):
            return ""
        return "" if inhalt in _REDUNDANT_VARIANTS else inhalt
    # Kein Klammerzusatz: Differenz zum Gruppennamen
    if lowered == group_lower or key == group_lower:
        return ""
    if key.endswith(group_lower):
        prefix = key[: -len(group_lower)].strip(" -,")
        return "" if prefix in _REDUNDANT_VARIANTS else prefix
    if key.startswith(group_lower):
        suffix = key[len(group_lower):].strip(" -,")
        if suffix.split(",")[0].strip() in _REDUNDANT_VARIANTS:
            return ""
        return suffix
    return key


def _gang_table(
    gang_order: Optional[Sequence[tuple[str, Sequence[str]]]] = None,
) -> tuple[dict[str, str], dict[str, int], str]:
    """Baut (Slug→Gang, Gang→Index, Fallback-Gang) für eine Reihenfolge."""
    order = gang_order or SUPERMARKET_GANG_ORDER
    by_slug: dict[str, str] = {}
    index: dict[str, int] = {}
    for i, (label, slugs) in enumerate(order):
        index[label] = i
        for slug in slugs:
            by_slug[slug.lower()] = label
    fallback = order[-1][0]
    return by_slug, index, fallback


def gang_for_category(
    category: Optional[str],
    gang_order: Optional[Sequence[tuple[str, Sequence[str]]]] = None,
) -> str:
    """Mappt eine Zutaten-Kategorie auf das Gang-Label.

    Unbekannte/leere Kategorien landen im letzten Gang ("Sonstiges").
    """
    by_slug, _, fallback = _gang_table(gang_order)
    if not category:
        return fallback
    return by_slug.get(str(category).strip().lower(), fallback)


def gang_sort_index(
    category: Optional[str],
    gang_order: Optional[Sequence[tuple[str, Sequence[str]]]] = None,
) -> int:
    """Sortierschlüssel (Gang-Index) für eine Kategorie; unbekannt → Ende."""
    by_slug, index, fallback = _gang_table(gang_order)
    label = by_slug.get(str(category).strip().lower(), fallback) if category else fallback
    return index.get(label, len(index) - 1)


def _item_category(item, category_key: str = "category") -> Optional[str]:
    """Liest die Kategorie aus dict oder ORM-Objekt.

    Fallback für GroceryItem: category_override, dann ingredient.category.
    """
    if isinstance(item, dict):
        return item.get(category_key)
    value = getattr(item, category_key, None)
    if not value:
        value = getattr(item, "category_override", None)
    if not value:
        ingredient = getattr(item, "ingredient", None)
        value = getattr(ingredient, "category", None) if ingredient is not None else None
    return value


def _item_name(item, name_key: str = "name") -> str:
    if isinstance(item, dict):
        return str(item.get(name_key) or "")
    return str(getattr(item, name_key, "") or "")


def _resolve_gang_order(
    gang_order: Optional[Sequence[tuple[str, Sequence[str]]]] = None,
    supermarket: Optional[str] = None,
) -> Sequence[tuple[str, Sequence[str]]]:
    """Priorität: explizite gang_order > Supermarkt-Profil > Rewe-Default."""
    if gang_order:
        return gang_order
    return get_gang_order(supermarket)


def sort_by_gang(
    items: Iterable,
    category_key: str = "category",
    name_key: str = "name",
    gang_order: Optional[Sequence[tuple[str, Sequence[str]]]] = None,
    supermarket: Optional[str] = None,
):
    """Sortiert Items stabil nach Gang-Reihenfolge, innerhalb eines Gangs nach Name."""
    order = _resolve_gang_order(gang_order, supermarket)
    return sorted(
        items,
        key=lambda it: (
            gang_sort_index(_item_category(it, category_key), order),
            _item_name(it, name_key).lower(),
        ),
    )


def group_by_gang(
    items: Iterable,
    category_key: str = "category",
    gang_order: Optional[Sequence[tuple[str, Sequence[str]]]] = None,
    supermarket: Optional[str] = None,
) -> list[dict]:
    """Gruppiert Items nach Gang – leere Gänge werden ausgelassen.

    Rückgabe: [{"gang": "Gemüse", "items": [...]}, ...] in Supermarkt-Reihenfolge.
    """
    order = _resolve_gang_order(gang_order, supermarket)
    buckets: dict[str, list] = {label: [] for label, _ in order}
    for item in items:
        buckets[gang_for_category(_item_category(item, category_key), order)].append(item)
    return [{"gang": label, "items": buckets[label]} for label, _ in order if buckets[label]]


def _format_quantity(value: float) -> str:
    """3.0 → '3', 2.5 → '2,5', 3.333 → '3,3' (deutsche Dezimalschreibweise).

    SPR-036: Nie mehr als EINE Nachkommastelle – "251,25 g" und
    "3,35 Stück" waren nach einem Tausch in der Liste.
    """
    number = round(float(value), 1)
    if abs(number - round(number)) < 1e-9:
        return str(int(round(number)))
    return f"{number:.1f}".replace(".", ",")


def build_export_rows(
    items: Iterable,
    gang_order: Optional[Sequence[tuple[str, Sequence[str]]]] = None,
    supermarket: Optional[str] = None,
) -> list[dict]:
    """Normalisiert ORM-Items/dicts zu flachen Export-Zeilen in Gang-Reihenfolge."""
    order = _resolve_gang_order(gang_order, supermarket)
    rows: list[dict] = []
    for item in items:
        if isinstance(item, dict):
            name = item.get("name") or item.get("ingredient_name") or "Zutat"
            category = item.get("category")
            quantity = item.get("total_quantity", item.get("quantity_total", 0))
            unit = item.get("unit", "")
            notes = item.get("notes")
        else:
            ingredient = getattr(item, "ingredient", None)
            raw_name = getattr(ingredient, "name", None) or str(getattr(item, "ingredient_id", "Zutat"))
            category = getattr(item, "category_override", None)
            if not category and ingredient is not None:
                category = getattr(ingredient, "category", None)
            quantity = getattr(item, "quantity_total", 0)
            unit = getattr(item, "unit", "")
            raw_notes = getattr(item, "notes", None)
            # Task 81: Varianten-Marker aus notes in den Anzeigenamen überführen.
            # Nur bei tatsächlich gruppierten Posten (Marker vorhanden) wird der
            # Name umgeschrieben; rohe Items behalten ihren Originalnamen.
            if raw_notes and "varianten:" in str(raw_notes).lower():
                name = grocery_item_display_name(raw_name, raw_notes, category)
            else:
                name = str(raw_name)
            notes = _clean_item_notes(raw_notes)
        rows.append({
            "quantity": _format_quantity(quantity),
            "unit": str(unit or ""),
            "name": str(name),
            "category": category or "other",
            "gang": gang_for_category(category, order),
            "notes": notes,
            # AP-11: kaufbare Packung auch im Export zeigen.
            "purchase_hint": (
                (kaufmenge(quantity, unit, str(name), category) or {}).get("hint")
            ),
        })
    return sorted(
        rows,
        key=lambda r: (gang_sort_index(r["category"], order), r["name"].lower()),
    )


def build_export_csv(
    rows: Sequence[dict],
    supermarket: Optional[str] = None,
    gang_order: Optional[Sequence[tuple[str, Sequence[str]]]] = None,
) -> str:
    """CSV mit Semikolon-Trennung und CRLF (deutsche Excel-Kompatibilität).

    Der UTF-8-BOM wird vom Route-Layer vorangestellt, damit Excel die Datei
    als UTF-8 erkennt; hier bleibt der Text BOM-frei (leichter testbar).
    Die Zeilen werden nach der Supermarkt-spezifischen Gang-Reihenfolge sortiert.
    """
    order = _resolve_gang_order(gang_order, supermarket)
    ordered_rows = sorted(
        rows,
        key=lambda r: (gang_sort_index(r.get("category"), order), str(r.get("name", "")).lower()),
    )
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
    writer.writerow(["Menge", "Einheit", "Zutat", "Gang", "Kaufmenge"])
    for row in ordered_rows:
        writer.writerow([
            row["quantity"], row["unit"], row["name"], row["gang"], row.get("purchase_hint") or "",
        ])
    return buffer.getvalue()


def build_export_txt(
    rows: Sequence[dict],
    week_number: Optional[int] = None,
    supermarket: Optional[str] = None,
) -> str:
    """Druckbare Textliste mit Gang-Überschriften."""
    title = "Einkaufsliste"
    if week_number is not None:
        title += f" – Kalenderwoche {week_number}"
    else:
        title += " – Monatsliste"
    lines = [title]
    if supermarket:
        lines.append(f"Supermarkt: {supermarket}")
    lines.append("")
    for group in group_by_gang(rows, supermarket=supermarket):
        lines.append(f"== {group['gang']} ==")
        for row in group["items"]:
            quantity = f"{row['quantity']} {row['unit']}".strip()
            line = f"[ ] {quantity} {row['name']}".replace("  ", " ").strip()
            if row.get("purchase_hint"):
                line += f"  (kaufen: {row['purchase_hint']})"
            if row.get("notes"):
                line += f"  – Hinweis: {row['notes']}"
            lines.append(line)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


# ─── Legacy: In-Memory Dummy-Cache für bestehende Tests ──────────────────

_RECIPE_CACHE: dict[UUID, list[dict]] = {}

def register_dummy_recipe(recipe_id: UUID, ingredients: list[dict]):
    """Registriert ein Rezept mit Zutaten für Tests/Prototypen."""
    _RECIPE_CACHE[recipe_id] = ingredients

def _get_recipe_ingredients(recipe_id: UUID) -> list[dict]:
    """Holt Zutaten für ein Rezept (Dummy-Cache)."""
    return _RECIPE_CACHE.get(recipe_id, [])


_LEFTOVER_RE = re.compile(r"(?:^|[-\s])reste?n?(?:$|[-\s])", re.IGNORECASE)

_WATER_RE = re.compile(
    r"^(?:(?:kaltes|warmes|lauwarmes|heisses|hei(?:ss|ß)es|kochendes|eis|"
    r"gefiltertes|mineral)\s+)?(?:(?:koch|nudel|reis|eier|spuel|spül|"
    r"einweich|tauch|salz|zucker)?wasser)$",
    re.IGNORECASE,
)


def _is_leftover_ingredient(name: str) -> bool:
    """S-06: Zutaten wie "Chili-Reste" sind Vortagsreste, keine Einkaufsposten.

    Sie stammen aus der Rezept-Konstruktion (Kochtag kocht doppelt) und
    standen als "Chili-Reste 1,85 Portion" in der Einkaufsliste.
    """
    return bool(_LEFTOVER_RE.search(str(name or "")))


# SPR-012: "Gekochter Reis (vom Vortag)" ist ein Rest, kein Einkaufsposten.
_PREPARED_LEFTOVER_RE = re.compile(
    r"^(?:gekochte?[rs]?|vorgekochte?[rs]?|gebratene?[rs]?|gedünstete?[rs]?|"
    r"gero?estete?[rs]?|gegrillte?[rs]?)\s+",
    re.IGNORECASE,
)


def _is_prepared_leftover(name: str) -> bool:
    """True für bereits zubereitete Reste ("Gekochter Reis (vom Vortag)").

    Solche Posten gehören nicht auf die Einkaufsliste – man kauft Reis,
    nicht gekochten Reis (SPR-012).
    """
    if _is_leftover_ingredient(name):
        return True
    cleaned = _strip_preparation(str(name or "")).strip()
    return bool(cleaned) and bool(_PREPARED_LEFTOVER_RE.match(cleaned))


def _is_plain_water(name: str) -> bool:
    """Leitungswasser gehoert nie auf die Einkaufsliste.

    Nur generisches Wasser wird erkannt - Orangenbluetenwasser oder
    Gurkenwasser sind echte Zutaten und bleiben.
    """
    cleaned = " ".join(str(name or "").split()).strip().lower()
    return bool(cleaned) and bool(_WATER_RE.match(cleaned))


# ─── Einheiten: Familien und Kanonisierung ───────────────────────────────
# Befund 01.12.2026: Derselbe Einkaufsposten tauchte doppelt auf, sobald die
# Rezepte verschiedene Einheiten nutzten ("Karotten 800 g" + "Karotten
# 2 Stück", "Rinderbrühe 1,68 l" + "350 ml"). Die Aggregation gruppierte nur
# bei exakt gleicher Einheit. Jetzt wird erst innerhalb einer Einheiten-Familie
# umgerechnet (kg->g, l->ml, EL->TL) und der Rest zu einer Zeile verschmolzen.
_UNIT_TABLE: dict[str, tuple[str, float, str]] = {
    # Masse
    "g": ("mass", 1.0, "g"), "gr": ("mass", 1.0, "g"), "gramm": ("mass", 1.0, "g"),
    "kg": ("mass", 1000.0, "g"), "kilo": ("mass", 1000.0, "g"), "kilogramm": ("mass", 1000.0, "g"),
    # Volumen (ml und l sind ineinander umrechenbar)
    "ml": ("volume", 1.0, "ml"), "milliliter": ("volume", 1.0, "ml"),
    "l": ("volume", 1000.0, "ml"), "liter": ("volume", 1000.0, "ml"),
    # Löffel: 1 EL = 3 TL (Küchenstandard)
    "tl": ("spoon", 1.0, "TL"), "teelöffel": ("spoon", 1.0, "TL"), "teeloeffel": ("spoon", 1.0, "TL"),
    "el": ("spoon", 3.0, "TL"), "esslöffel": ("spoon", 3.0, "TL"), "essloeffel": ("spoon", 3.0, "TL"),
    # Zählbares: nur identische Einheit wird summiert (Grundform ist Singular,
    # die Pluralform setzt _plural_unit beim Formatieren – SPR-012).
    "stück": ("count", 1.0, "Stück"), "stk": ("count", 1.0, "Stück"), "st": ("count", 1.0, "Stück"),
    "zehe": ("count", 1.0, "Zehe"), "zehen": ("count", 1.0, "Zehe"),
    "bund": ("count", 1.0, "Bund"), "dose": ("count", 1.0, "Dose"), "dosen": ("count", 1.0, "Dose"),
    "packung": ("count", 1.0, "Packung"), "packungen": ("count", 1.0, "Packung"),
    "päckchen": ("count", 1.0, "Päckchen"), "paeckchen": ("count", 1.0, "Päckchen"),
    "scheibe": ("count", 1.0, "Scheibe"), "scheiben": ("count", 1.0, "Scheibe"),
    "stange": ("count", 1.0, "Stange"), "stangen": ("count", 1.0, "Stange"),
    "prise": ("pinch", 1.0, "Prise"), "prisen": ("pinch", 1.0, "Prise"),
    "schale": ("count", 1.0, "Schale"), "schalen": ("count", 1.0, "Schale"),
}

# SPR-012: Pluralformen für die Anzeige ("5 Dosen", "10 Zehen" – nicht
# "5 Dose", "10 Zehe"). Schlüssel ist die kanonische Grundform.
_UNIT_PLURAL: dict[str, str] = {
    "Dose": "Dosen", "Zehe": "Zehen", "Packung": "Packungen",
    "Scheibe": "Scheiben", "Stange": "Stangen", "Prise": "Prisen",
    "Schale": "Schalen", "Bund": "Bund", "Stück": "Stück",
    "Päckchen": "Päckchen", "TL": "TL", "EL": "EL", "g": "g", "ml": "ml",
}

# Reihenfolge, in der eine Einheit die Hauptmenge stellt (g vor Stück usw.)
_UNIT_PRIORITY: dict[str, int] = {
    "mass": 0, "volume": 1, "spoon": 2, "count": 3, "pinch": 4, "other": 5,
}

# SPR-012: Durchschnittsgewicht pro Stück für die Umrechnung Stück → Gramm.
# Nur für Zutaten, bei denen "3 Stück" und "250 g" dasselbe meinen; sonst
# bleibt die kombinierte Zeile (dann aber sauber gerundet).
_GRAMS_PER_PIECE: dict[str, float] = {
    "karotten": 70.0, "möhren": 70.0, "zwiebeln": 75.0, "kartoffeln": 120.0,
    "tomaten": 100.0, "äpfel": 150.0, "eier": 55.0, "paprika": 150.0,
    "zucchini": 200.0, "gurken": 300.0, "lauch": 200.0, "knoblauch": 5.0,
    "schalotten": 30.0, "frühlingszwiebeln": 15.0, "ingwer": 15.0, "chili": 10.0,
    "rote bete": 150.0, "sellerie": 80.0, "kohlrabi": 300.0, "brokkoli": 400.0,
    "blumenkohl": 600.0, "aubergine": 250.0, "kürbis": 1000.0, "pastinake": 100.0,
    "radieschen": 10.0, "limette": 60.0, "zitrone": 100.0, "banane": 120.0,
    "birne": 160.0, "avocado": 200.0, "süßkartoffeln": 200.0,
}


def _unit_info(unit: str | None) -> tuple[str, float, str]:
    """(Familie, Faktor, kanonische Einheit) für eine Rezept-Einheit.

    Unbekannte Einheiten bleiben unverändert und bilden eine eigene Familie -
    so wird nichts falsch umgerechnet ("etwas", "cm", "nach Geschmack").
    """
    raw = str(unit or "").strip()
    key = raw.lower().replace(".", "")
    if key in _UNIT_TABLE:
        return _UNIT_TABLE[key]
    return (f"other:{key}", 1.0, raw)


def _plural_unit(unit: str, quantity: float) -> str:
    """Liefert die Anzeige-Einheit passend zur Menge (SPR-012).

    "1 Dose" / "5 Dosen", "1 Zehe" / "10 Zehen". Unbekannte Einheiten und
    Sammelbegriffe ("Stück", "g", "ml", "EL") bleiben unverändert.
    """
    label = str(unit or "")
    if abs(float(quantity or 0)) <= 1.0001:
        return label
    return _UNIT_PLURAL.get(label, label)


def _grams_per_piece(name: str) -> Optional[float]:
    """Durchschnittsgewicht einer Zutat pro Stück (SPR-012 Stück→Gramm)."""
    key = _normalize_ingredient_name(name)
    return _GRAMS_PER_PIECE.get(key) or _GRAMS_PER_PIECE.get(_group_key(name).lower())


# Zutaten, bei denen Löffelangaben im Laden nichts taugen: Flüssigkeiten.
# 1 EL = 15 ml, 1 TL = 5 ml (Küchenstandard, wie in _UNIT_TABLE).
_FLOESSIG_RE = re.compile(
    r"(?:öl|oel|essig|saft|sauce|soße|soy|sirup|honig|milch|sahne|brühe|wein|"
    r"bier|wasser|likör|rum|kokosmilch|tomatensaft|zitronensaft|limettensaft|"
    r"fischsauce|worcestersauce|sherry|marsala|amaretto)",
    re.IGNORECASE,
)


def _ist_flüssig(name: str) -> bool:
    return bool(_FLOESSIG_RE.search(str(name or "")))


def _löffel_als_ml(quantity_tl: float, name: str) -> Optional[float]:
    """Löffelmenge einer Flüssigkeit in Milliliter (auf 10 ml gerundet).

    „13,9 EL Öl" kauft niemand – „200 ml Öl" schon. Unter 3 TL (1 EL) bleibt
    die Angabe in Löffeln, weil 15 ml im Rezept keine Hilfe sind.
    """
    if quantity_tl < 3 or not _ist_flüssig(name):
        return None
    ml = quantity_tl * 5.0
    if ml < 100:
        return float(round(ml / 10) * 10)
    return float(round(ml / 50) * 50)


def _spoons_to_el(quantity_tl: float) -> tuple[float, str]:
    """TL-Mengen ab 2 EL als EL ausdrücken ("10 TL" → "3,3 EL", SPR-036)."""
    if quantity_tl >= 6:
        return round(quantity_tl / 3, 1), "EL"
    return round(quantity_tl, 1), "TL"


def _format_part(quantity: float, unit: str) -> str:
    """Formatiert einen Mengenteil für kombinierte Einheiten ("g + 2 Stück")."""
    qty, label = (quantity, unit)
    if unit == "TL":
        qty, label = _spoons_to_el(quantity)
    return f"{_format_quantity(qty)} {_plural_unit(label, qty)}".strip()


def round_to_purchasable(quantity: float, unit: str) -> float:
    """B-06: Mengen auf kaufbare/kochbare Werte runden.

    SPR-036: Ergebnis hat nie mehr als EINE Nachkommastelle.
    - Stück/Dose/Zehe/Bund/Packung/Scheibe: immer aufrunden (halbe Stücke
      kann man nicht kaufen)
    - g/ml: auf 10/25/50/100 je nach Größe
    - TL/EL/Prise: auf 1 Nachkommastelle
    """
    import math

    try:
        q = float(quantity)
    except (TypeError, ValueError):
        return quantity
    if q <= 0:
        return q

    u = (unit or "").strip().lower()
    if "+" in u:
        # Zusammengefasste Einheiten: die Teilmengen sind bereits gerundet.
        return round(q, 1)
    if u in {
        "stück", "stueck", "stk", "st", "stk.", "dose", "dosen", "zehe", "zehen",
        "packung", "packungen", "päckchen", "paeckchen", "scheibe", "scheiben",
        "stange", "stangen", "schale", "schalen", "bund", "portion", "portionen",
        "zweig", "zweige", "kopf", "köpfe",
    }:
        # S-06/SPR-003: ganze Stücke – unter 1 immer 1 (0,2 Stück kauft man
        # nicht), darüber kaufmännisch gerundet.
        if q < 1:
            return 1.0
        return float(max(1, round(q)))
    if u in {"tl", "el"}:
        # „5,6 TL Zitronensaft" ist im Laden keine Angabe. Unter einem halben
        # Löffel bleibt 0,5, danach ganze Löffel.
        if q < 0.75:
            return 0.5
        return float(round(q))
    if u in {"prise", "prisen", "prüse"}:
        # Eine Prise ist zählbar – "1,2 Prisen" ist keine sinnvolle Angabe.
        return float(max(1, round(q)))
    if u in {"g", "ml"}:
        if q < 25:
            return float(max(10, round(q / 10) * 10))
        if q < 100:
            return float(round(q / 25) * 25)
        if q < 500:
            return float(round(q / 50) * 50)
        return float(round(q / 100) * 100)
    return round(q, 1)



# ─── SPR-036: EIN Aggregationspfad für alle Wege ─────────────────────────
# Initiale Listenerstellung, Neuplanung ("Monat aktualisieren") und Tausch
# liefen vorher durch zwei Codepfade: die eine Stelle rundete kaufmännisch,
# die andere rechnete Rohsummen weiter ("251,25 g + 3,35 Stück"). Beide Wege
# sammeln jetzt über GroceryAggregator.add(); Rundung, Einheiten-Umrechnung,
# Pluralformen und Benennung passieren ausschließlich in finish().

class GroceryAggregator:
    """Sammelt Rezept-Zutaten und liefert kaufbare Einkaufslisten-Zeilen.

    Aggregationsschlüssel ist (kanonischer Name, Einheiten-Familie).
    """

    def __init__(self) -> None:
        self._acc: dict[tuple[str, str], dict[str, Any]] = {}
        self._variants: dict[str, set[str]] = defaultdict(set)
        self._ids: dict[str, list] = defaultdict(list)

    def add(
        self,
        ingredient_id,
        name: str,
        category: Optional[str],
        quantity: float,
        unit: Optional[str],
        note: Optional[str] = None,
    ) -> None:
        name = str(name or "")
        if not name or _is_plain_water(name) or _is_prepared_leftover(name):
            return
        canon, cat = canonical_ingredient(name, category)
        family, factor, canunit = _unit_info(str(unit or ""))
        key = (canon, family)
        acc: Optional[dict[str, Any]] = self._acc.get(key)
        if acc is None:
            acc = {
                "group": canon,
                "name": canon,
                "category": cat,
                "family": family,
                "quantity": 0.0,
                "unit": canunit,
                "notes": [],
            }
            self._acc[key] = acc
        try:
            acc["quantity"] += float(quantity) * factor
        except (TypeError, ValueError):
            pass
        acc["unit"] = canunit or acc["unit"]
        if note and str(note) not in acc["notes"]:
            acc["notes"].append(str(note))
        if ingredient_id is not None and ingredient_id not in self._ids[canon]:
            self._ids[canon].append(ingredient_id)
        variant = _variant_suffix(name, canon)
        # Kanonische Namen mit Klammer tragen ihre Variante bereits
        # ("Paprikapulver (edelsüß)") – kein doppelter Zusatz.
        if variant and canon not in _SILENT_VARIANT_GROUPS and " (" not in canon:
            self._variants[canon].add(variant)

    def finish(self, supermarket: Optional[str] = None, round_purchases: bool = True) -> list[dict]:
        """Fasst je Zutat alle Einheiten-Varianten zu EINER Zeile zusammen.

        Reihenfolge: Supermarkt-Gang, dann Name. Mit `round_purchases=False`
        bleiben die Summen exakt (Legacy-API `build_grocery_list`), die
        Formatierungsregeln sind aber identisch.
        """
        order = get_gang_order(supermarket)
        rows: list[dict] = []
        for group, accs in self._by_group().items():
            rows.append(self._finalize_group(group, accs, round_purchases))
        return sorted(
            rows,
            key=lambda r: (gang_sort_index(r["category"], order), r["name"].lower()),
        )

    def _by_group(self) -> dict[str, list[dict]]:
        grouped: dict[str, list[dict]] = defaultdict(list)
        for acc in self._acc.values():
            grouped[acc["group"]].append(acc)
        return grouped

    def _finalize_group(self, group: str, accs: list[dict[str, Any]], round_purchases: bool = True) -> dict:
        variants = sorted(v for v in self._variants.get(group, set()) if v)
        accs.sort(key=lambda a: (_UNIT_PRIORITY.get(a["family"], 5), -a["quantity"]))

        # SPR-012: Gemischte Einheiten in EINE Einheit umrechnen.
        #  - Stück → Gramm, wenn das Stückgewicht der Zutat bekannt ist
        #    ("Karotten 250 g + 3 Stück" → "450 g")
        #  - EL/TL → ml (1 EL = 15 ml, 1 TL = 5 ml), wenn zusätzlich eine
        #    Volume-Angabe existiert ("Öl 100 ml + 2 EL" → "130 ml")
        # Nur so bleibt eine Zeile je Zutat – ohne falsche Umrechnung bei
        # Zutaten ohne hinterlegtes Stückgewicht.
        mass = next((a for a in accs if a["family"] == "mass"), None)
        volume = next((a for a in accs if a["family"] == "volume"), None)
        counts = [a for a in accs if a["family"] == "count"]
        spoons = [a for a in accs if a["family"] == "spoon"]
        gpp = _grams_per_piece(group)

        verbraucht: set[int] = set()
        primary: Optional[dict[str, Any]] = None
        if mass is not None and counts and gpp:
            for c in counts:
                mass["quantity"] += c["quantity"] * gpp
                verbraucht.add(id(c))
            primary = mass
        if volume is not None and spoons:
            for s in spoons:
                # Spoon-Mengen sind intern immer in TL (1 EL = 3 TL = 15 ml).
                volume["quantity"] += s["quantity"] * 5.0
                verbraucht.add(id(s))
            if primary is None:
                primary = volume
        elif spoons:
            # EL und TL derselben Zutat gehoerten bisher zu zwei Zeilen
            # („Kürbiskerne 5,6 EL" + „Kürbiskerne 5,6 TL"). Zusammenfassen,
            # solange keine Masse/Volumen-Zeile die Führung übernimmt.
            for s in spoons[1:]:
                spoons[0]["quantity"] += s["quantity"]
                verbraucht.add(id(s))
            if primary is None:
                primary = spoons[0]
        if primary is None:
            primary = accs[0]
        verbraucht.add(id(primary))

        rest = [a for a in accs if id(a) not in verbraucht]

        # SPR-036: Rundung EINMAL, zentral – nie mehr als eine Nachkommastelle.
        if round_purchases:
            quantity = round_to_purchasable(primary["quantity"], primary["unit"])
        else:
            quantity = round(float(primary["quantity"]), 1)
        unit_label = _plural_unit(primary["unit"], quantity)
        if primary["unit"] == "TL":
            ml = _löffel_als_ml(quantity, group)
            if ml is not None:
                quantity, unit_label = ml, "ml"
                primary = {**primary, "unit": "ml"}
            else:
                quantity, el_unit = _spoons_to_el(quantity)
                unit_label = el_unit

        extras: list[str] = []
        for extra in rest[:2]:
            part_qty = (
                round_to_purchasable(extra["quantity"], extra["unit"])
                if round_purchases
                else round(float(extra["quantity"]), 1)
            )
            if part_qty <= 0:
                continue
            extras.append(_format_part(part_qty, extra["unit"]))
        if extras:
            unit_label = " + ".join([unit_label] + extras)[:60]

        name = group
        if variants:
            name = f"{group} ({', '.join(variants)})"

        notes: list[str] = []
        for acc in accs:
            for n in acc["notes"]:
                if n not in notes:
                    notes.append(n)

        # AP-11: kaufbare Packung („2 × 250 g" bei 300 g Butter).
        kauf = None
        if round_purchases and " + " not in unit_label:
            kauf = kaufmenge(quantity, primary["unit"], group, primary["category"])

        return {
            "group": group,
            "ingredient_id": next(iter(self._ids.get(group, [])), None),
            "ingredient_ids": list(self._ids.get(group, [])),
            "name": name,
            "base_name": group,
            "category": primary["category"] or "other",
            "quantity": quantity,
            "unit": unit_label,
            "notes": notes,
            "variants": variants,
            "purchase_hint": kauf["hint"] if kauf else None,
            "purchase_packs": kauf["packs"] if kauf else None,
            "purchase_amount": kauf["total"] if kauf else None,
            "purchase_unit": kauf["pack_unit"] if kauf else None,
        }


def build_grocery_list(
    weekly_plan: dict,
    ingredients_lookup: dict[UUID, dict],
    apply_substitutions: Optional[dict[str, str]] = None,
    supermarket: Optional[str] = None,
) -> dict:
    """Erzeugt eine Einkaufsliste aus einem Wochenplan (Legacy, In-Memory).

    weekly_plan: {
        "meal_slots": [ { "recipe_id": UUID, "meal_type": str, "servings_multiplier": float, "is_repeat": bool }, ... ]
    }
    ingredients_lookup: { ingredient_id: { "name": str, "category": str } }

    Rückgabe: {
        "items": [ { "ingredient_id": UUID, "name": str, "category": str, "total_quantity": float, "unit": str }, ... ],
        "grouped": { "vegetables": [...], "meat": [...], ... }
    }

    Nutzt denselben Aggregator wie der Persist-Pfad (SPR-036). Mengen bleiben
    hier exakt (Rundung erst beim Persistieren), damit Summen nachvollziehbar
    bleiben – die Formatierungsregeln sind aber identisch.
    """
    aggregator = GroceryAggregator()
    for slot in weekly_plan.get("meal_slots", []):
        if slot.get("is_repeat", False):
            continue  # CookOnce-EatTwice: nur einmal einkaufen
        recipe_id = slot["recipe_id"]
        servings_mult = slot.get("servings_multiplier", 1.0)
        for ri in _get_recipe_ingredients(recipe_id):
            iid = ri["ingredient_id"]
            info = ingredients_lookup.get(iid, {"name": "?", "category": "other"})
            aggregator.add(
                iid,
                info["name"],
                info["category"],
                float(ri["quantity"]) * float(servings_mult),
                ri["unit"],
                ri.get("substitution_note"),
            )

    order = get_gang_order(supermarket)
    rows = aggregator.finish(supermarket, round_purchases=False)
    items = [
        {
            "ingredient_id": str(row["ingredient_id"]),
            "name": row["name"],
            "category": row["category"],
            # Rundung erst beim Persistieren (B-06) – aber nie mehr als eine
            # Nachkommastelle (SPR-036).
            "total_quantity": round(row["quantity"], 1),
            "unit": row["unit"],
            "notes": row["notes"],
        }
        for row in rows
    ]

    # Gruppieren – Schlüssel in Gang-Reihenfolge (dict bewahrt Insertion-Order)
    grouped: dict[str, list] = defaultdict(list)
    for item in items:
        grouped[item["category"]].append(item)
    ordered_grouped = {
        slug: grouped[slug]
        for label, slugs in order
        for slug in slugs
        if slug in grouped
    }
    # Unbekannte Kategorien ans Ende (kein Verlust, nur Reihenfolge)
    for slug, entries in grouped.items():
        ordered_grouped.setdefault(slug, entries)

    return {
        "items": items,
        "grouped": ordered_grouped,
        "gangs": group_by_gang(items, gang_order=order),
    }


# ─── Vorratsartikel (U5) ─────────────────────────────────────────────────
#
# Grundgewuerze und Basis-Vorrat erscheinen in jedem zweiten Rezept mit
# TL/EL-Angaben und verstopfen die Einkaufsliste ("Zucker 0,9 TL").
# Sie wandern in eine eigene, standardmaessig eingeklappte Sektion
# "Hast du wahrscheinlich da" – ohne Mengenangabe.
#
# Klassifikation bewusst HIER in der Engine (nicht per Regex im Frontend),
# damit API und UI dieselbe Wahrheit nutzen.

PANTRY_STAPLES: frozenset[str] = frozenset({
    # Gewuerze
    "salz", "meersalz", "jodsalz", "steinsalz", "pfeffer", "pfeffer schwarz", "pfeffer weiss", "pfeffer wei\u00df",
    "paprikapulver", "paprika edelsuess", "paprika edels\u00fc\u00df", "paprika rosenscharf",
    "kreuzkuemmel", "kreuzk\u00fcmmel", "kuemmel", "k\u00fcmmel", "muskat", "muskatnuss",
    "zimt", "currypulver", "curry", "oregano", "thymian", "rosmarin",
    "majoran", "lorbeer", "lorbeerblatt", "lorbeerblaetter", "lorbeerbl\u00e4tter",
    "chilipulver", "chiliflocken", "kurkuma", "ingwerpulver", "nelken",
    "knoblauchpulver", "zwiebelpulver",
    # Hinweis: frische Kraeuter (Petersilie, Basilikum, Dill, Schnittlauch,
    # Minze, Koriander) sind bewusst NICHT hier – die kauft man frisch.
    # Backen / Suesses
    "zucker", "brauner zucker", "puderzucker", "vanillezucker", "vanillezucker packet",
    "honig", "ahornsirup", "backpulver", "natron", "hefe", "trockenhefe",
    "speisestaerke", "speisest\u00e4rke", "st\u00e4rke", "kakaopulver",
    # Fette / Oele / Saeuren
    "oel", "\u00f6l", "olivenoel", "oliven\u00f6l", "pflanzenoel", "pflanzen\u00f6l", "rapsol", "raps\u00f6l",
    "sonnenblumenoel", "sonnenblumen\u00f6l", "butter", "margarine",
    "essig", "weinessig", "balsamico", "balsamicoessig", "apfelessig",
    "sojasauce", "sojaso\u00dfe", "worcestersauce", "fischsauce",
    # Wuerzmittel
    "senf", "senfkoerner", "senfk\u00f6rner", "mayonnaise", "ketchup",
    "bruehe", "br\u00fche", "gemuesebruehe", "gem\u00fcsebr\u00fche", "huehnerbruehe", "h\u00fchnerbr\u00fche",
    "soßenbinder", "sossenbinder", "dunkler balsamico",
})

# Hinweis (Review B7): Mehl, Haferflocken, Nuss- und Samenware sind bewusst
# NICHT Vorrat. In einem 4-Personen-Monatsplan sind 500 g Mehl oder 200 g
# Mandeln echte Einkaufsposten – eingeklappt und ohne Menge fehlen sie
# nachher in der Kueche.

# Einheiten, die typisch fuer Vorrat sind. Sie ersetzen die Klassifikation
# NICHT (kein Fallback), sondern werden nur fuer die Trocken-Marker unten
# ausgewertet – sonst wuerden "Sahne 2 EL" oder "Joghurt 3 EL" zu Vorrat.
_PANTRY_UNITS: frozenset[str] = frozenset({"tl", "el", "teeloeffel", "teel\u00f6ffel", "essloeffel", "essl\u00f6ffel", "prise", "prisen", "spritzer"})


def _normalize_for_pantry(name: str | None) -> str:
    """Normalisiert Zutatennamen für die Vorrats-Erkennung.

    Klammerzusaetze und Zubereitungshinweise fliegen raus: "Salz (grob)",
    "Pflanzenöl (zum Frittieren)" und "Pfeffer (schwarz, gemahlen)" sind
    derselbe Grundvorrat wie "Salz", "Pflanzenöl" und "Pfeffer". Vorher
    landeten genau diese Varianten in der normalen Einkaufsliste, waehrend
    die Basisversion im Vorrat verschwand (Befund 01.12.2026).

    SPR-012: Der Abgleich läuft über den KANONISCHEN Namen, damit
    "Schwarzer Pfeffer" ↔ "Pfeffer" und "Kreuzkümmelsamen" ↔ "Kreuzkümmel"
    dieselbe Zutat sind (vorher stand dieselbe Zutat gleichzeitig auf der
    Liste und in "Hast du da").
    """
    canon = canonical_ingredient(str(name or ""))[0]
    # Varianten-Klammer ("Paprikapulver (edelsüß)") für den Vorratsabgleich
    # abwerfen – der Grundvorrat ist das Pulver.
    return canon.split(" (")[0].strip().lower()


def is_pantry_staple(name: str | None, unit: str | None = None) -> bool:
    """True, wenn die Zutat ein Grundvorrat ist (Salz, Pfeffer, Oel …).

    Reine Positivliste (`PANTRY_STAPLES`). Einheit und Namenszusatz werden
    nur zur Praezisierung genutzt, nie als Fallback – sonst wuerden
    "Sahne 2 EL" oder "Joghurt 3 EL" zu Vorrat (Review B7).

    Ausnahme: ein Trocken-Marker (pulver/getrocknet/gemahlen/gerebelt/
    flocken) macht auch dann Vorrat, wenn der Basisname ein frisches Kraut
    ist – "Korianderpulver" ja, "Koriander" nein.
    """
    raw = " ".join(str(name or "").strip().lower().split())
    normalized = _normalize_for_pantry(name)
    if not normalized:
        return False
    if normalized in PANTRY_STAPLES:
        return True

    u = " ".join(str(unit or "").strip().lower().split())
    if u not in _PANTRY_UNITS:
        return False

    # Trocken-Marker am ROHEN Namen pruefen - "Koriander (getrocknet)" wird
    # durch die Normalisierung zu "koriander" und waere sonst wieder frisch.
    dry_markers = ("pulver", "getrocknet", "gemahlen", "gerebelt", "flocken")
    if any(m in raw for m in dry_markers):
        return True
    return False


def grocery_item_display_name(
    ingredient_name: str,
    notes: Optional[str] = None,
    category: Optional[str] = None,
) -> str:
    """Bildet den Anzeigenamen für einen Einkaufsposten inkl. Varianten-Hinweis.

    In `notes` abgelegte Varianten (Format "Varianten: a, b") werden an den
    Gruppennamen angehängt: "Kartoffeln (festkochend, mehligkochend)".
    """
    base = _group_key(ingredient_name, category) or str(ingredient_name or "").strip()
    match = re.search(r"(?:^|;\s*)Varianten:\s*([^;]+)", str(notes or ""), re.IGNORECASE)
    if match:
        # S-06: Reine Zubereitungsangaben ("gekocht", "gehackt") sind kein
        # Varianten-Hinweis - sie gehoeren nicht in den Einkaufsnamen.
        teile = [v.strip() for v in match.group(1).split(",") if v.strip()]
        relevant = [v for v in teile if _strip_preparation(v)]
        variants = ", ".join(relevant)
        # Kein doppelter Klammerzusatz: wenn der Basisname bereits einen
        # Klammer-Hinweis enthält (z. B. "Hefe (frisch)"), nicht erneut anhängen.
        if variants and "(" not in base:
            return f"{base} ({variants})"
    return base


def _clean_item_notes(notes: Optional[str]) -> Optional[str]:
    """Entfernt den internen Varianten-Marker aus den Anzeige-Hinweisen."""
    if not notes:
        return None
    parts = [p.strip() for p in str(notes).split("; ") if p.strip()]
    remaining = [p for p in parts if not p.lower().startswith("varianten:")]
    return "; ".join(remaining) if remaining else None


class GroceryItemBuilder:
    """Baut einen Einkaufslisten-Posten aus einer Zutaten-Gruppe + Einheit.

    Aggregiert werden Varianten derselben Gruppe (z. B. Kartoffeln fest- und
    mehligkochend) – aber nur bei identischer Einheit. Die Rezept-Zutaten
    selbst bleiben unverändert.
    """
    def __init__(self, ingredient_id: UUID, group_key: str, name: str, category: str):
        self.ingredient_id = ingredient_id
        self.group_key = group_key
        self.name = name
        self.category = category
        self.total_quantity = 0.0
        self.unit = ""
        self.notes: list[str] = []
        self.variants: set[str] = set()

    def add(self, quantity: float, unit: str, note: Optional[str] = None):
        """Addiert eine Menge; der Builder ist bereits nach Einheit getrennt."""
        self.unit = unit or self.unit
        self.total_quantity += quantity
        if note:
            self.notes.append(note)

    def display_name(self, group_variants: Optional[set[str]] = None) -> str:
        variants = sorted(v for v in (group_variants or self.variants) if v)
        if variants:
            return f"{self.name} ({', '.join(variants)})"
        return self.name


# ─── ISO-Kalenderwoche (eine Quelle der Wahrheit, Task 74/75) ─────────────

def iso_year_week(start_date: Optional[date]) -> tuple[Optional[int], Optional[int]]:
    """Liefert (ISO-Jahr, ISO-Kalenderwoche) eines Datums.

    `week_number` bedeutet an zwei Stellen Unterschiedliches: auf dem
    WeeklyPlan ist es der interne Monatszähler (1..5), auf der GroceryList
    die ISO-Kalenderwoche. Deshalb wird die KW überall aus demselben Feld
    abgeleitet – dem Startdatum der Woche – und zusammen mit dem ISO-Jahr
    zurückgegeben, damit KW und Jahr nie auseinanderlaufen (Task 74/75).
    """
    if start_date is None:
        return None, None
    iso = start_date.isocalendar()
    return iso[0], iso[1]


async def iso_year_by_week(
    db: AsyncSession, monthly_plan_ids: Sequence[UUID]
) -> dict[tuple[UUID, int], int]:
    """Bildet (monthly_plan_id, ISO-KW) → ISO-Jahr für Einkaufslisten.

    Eine Einkaufsliste speichert nur die ISO-KW, nicht das ISO-Jahr. Das Jahr
    ergibt sich eindeutig aus den Wochenplänen des Monatsplans (ein Monat
    enthält keine KW doppelt). Ohne Startdatum bleibt der Eintrag aus –
    Aufrufer liefern dann `iso_year=None` statt eines geratenen Jahres.
    """
    plan_ids = [pid for pid in monthly_plan_ids if pid is not None]
    if not plan_ids:
        return {}
    rows = await db.execute(
        select(WeeklyPlan.monthly_plan_id, WeeklyPlan.start_date).where(
            WeeklyPlan.monthly_plan_id.in_(plan_ids),
            WeeklyPlan.start_date.is_not(None),
        )
    )
    mapping: dict[tuple[UUID, int], int] = {}
    for plan_id, start_date in rows.all():
        iso_year, iso_week = iso_year_week(start_date)
        if iso_week is None:
            continue
        assert iso_year is not None
        mapping.setdefault((plan_id, iso_week), iso_year)
    return mapping


async def _load_plan_recipes(weekly_plan, db: AsyncSession) -> tuple[dict, dict]:
    """Lädt Rezepte (mit Zutaten) und den Ingredient-Lookup eines Plans."""
    meal_slots = list(getattr(weekly_plan, "meal_slots", []) or [])
    recipe_ids = list({s.recipe_id for s in meal_slots})
    recipe_repo = RecipeRepository(db)
    recipes: dict = {}
    for rid in recipe_ids:
        recipe = await recipe_repo.get_with_ingredients(rid)
        if recipe:
            recipes[rid] = recipe
    ing_repo = IngredientRepository(db)
    lookup = {
        i.id: {"name": i.name, "category": i.category}
        for i in await ing_repo.get_all()
    }
    return recipes, lookup


def slot_counts_for_shopping(slot) -> bool:
    """Zaehlt dieser Slot fuer die Einkaufsliste?

    Zwei Gruende, einen Slot auszulassen:
      * CookOnce-EatTwice: der Reste-Tag kauft nicht erneut ein (is_repeat).
      * F1: der Slot wurde uebersprungen - heute wird selbst gekocht.
    """
    if getattr(slot, "is_repeat", False):
        return False
    return getattr(slot, "status", "planned") != "skipped"


async def aggregate_plan_slots(weekly_plan, db: AsyncSession) -> list[dict]:
    """SPR-036: der EINE Aggregationspfad für Einkaufslisten.

    Wird von der initialen Listenerstellung, der Neuplanung und dem Tausch
    genutzt. Rundung, Einheiten-Umrechnung, Pluralformen, Kategorien und
    Dubletten-Zusammenführung passieren ausschließlich im Aggregator –
    kein zweiter Codepfad, keine abweichenden Formatierungsregeln.
    """
    recipes, lookup = await _load_plan_recipes(weekly_plan, db)
    aggregator = GroceryAggregator()
    for slot in list(getattr(weekly_plan, "meal_slots", []) or []):
        if not slot_counts_for_shopping(slot):
            continue
        recipe = recipes.get(slot.recipe_id)
        if not recipe:
            continue
        for ri in recipe.ingredients:
            info = lookup.get(ri.ingredient_id, {"name": "?", "category": "other"})
            aggregator.add(
                ri.ingredient_id,
                info["name"],
                info["category"],
                float(ri.quantity or 0) * float(slot.servings_multiplier or 1.0),
                ri.unit,
                ri.substitution_note,
            )
    return aggregator.finish()


def _row_notes(row: dict) -> Optional[str]:
    """Baut den notes-String eines Listeneintrags (Varianten + Hinweise)."""
    parts: list[str] = []
    variants = row.get("variants") or []
    if variants:
        parts.append(f"Varianten: {', '.join(variants)}")
    parts.extend(str(n) for n in (row.get("notes") or []) if n)
    return "; ".join(parts) if parts else None


async def _create_items(db: AsyncSession, grocery_list: GroceryListModel, rows: list[dict]) -> None:
    """Schreibt Aggregator-Zeilen als GroceryItems (eine Zeile je Zutat)."""
    gi_repo = GroceryItemRepository(db)
    used: set = set()
    for row in rows:
        candidates = [i for i in (row.get("ingredient_ids") or []) if i is not None]
        ingredient_id = next((i for i in candidates if i not in used), None)
        if ingredient_id is None:
            ingredient_id = candidates[0] if candidates else row.get("ingredient_id")
        if ingredient_id is None:
            continue
        used.add(ingredient_id)
        await gi_repo.create(
            grocery_list_id=grocery_list.id,
            ingredient_id=ingredient_id,
            quantity_total=row["quantity"],
            unit=row["unit"],
            category_override=row["category"],
            notes=_row_notes(row),
        )


async def generate_and_persist_grocery_list(
    weekly_plan: WeeklyPlan,
    db: AsyncSession,
    household_id: UUID,
    monthly_plan_id: Optional[UUID] = None,
    week_number: Optional[int] = None,
    supermarket: Optional[str] = None,
    segment_label: Optional[str] = None,
) -> GroceryListModel:
    """Generiert eine Einkaufsliste aus einem WeeklyPlan und persistiert sie.

    Aggregation über `aggregate_plan_slots` (SPR-036) – dieselbe Funktion,
    die auch der Tausch benutzt. Für das inkrementelle Update einer
    bestehenden Liste siehe `sync_grocery_list_for_week` (SPR-035).
    """
    rows = await aggregate_plan_slots(weekly_plan, db)

    gl_repo = GroceryListRepository(db)
    grocery_list = await gl_repo.create(
        household_id=household_id,
        monthly_plan_id=monthly_plan_id,
        week_number=week_number,
        is_master_list=(week_number is None),
    )
    if segment_label:
        # Kein DB-Feld: Label am ORM-Objekt für den Aufrufer merken (nicht persistiert).
        try:
            grocery_list.segment_label = segment_label
        except Exception:
            pass

    await _create_items(db, grocery_list, rows)
    await db.refresh(grocery_list)
    return grocery_list


# ─── SPR-035: Inkrementelles Update statt Neuaufbau ──────────────────────
# Ein Tausch löschte bisher Liste + Items der Woche und erzeugte sie neu –
# damit waren alle Häkchen weg. Jetzt werden nur die betroffenen Posten
# angepasst: Mengen ändern sich, neue Artikel kommen dazu, wegfallende
# verschwinden. Häkchen unbetroffener Artikel bleiben stehen.

async def sync_grocery_list_for_week(
    weekly_plan: WeeklyPlan,
    db: AsyncSession,
    household_id: UUID,
    monthly_plan_id: Optional[UUID] = None,
    week_number: Optional[int] = None,
    supermarket: Optional[str] = None,
    segment_label: Optional[str] = None,
) -> GroceryListModel:
    """Aktualisiert die Wochen-Einkaufsliste per Diff (SPR-035).

    - unveränderte Artikel bleiben unangetastet (Häkchen bleibt)
    - geänderte Menge: Häkchen bleibt, solange die Menge nicht steigt
    - steigt die Menge eines abgehakten Artikels: Artikel wird wieder offen
      und bekommt den Hinweis "+250 g nachkaufen"
    - neue Artikel werden ergänzt, wegfallende entfernt

    Gibt es (noch) keine Liste für die Woche oder mehrere Tages-Segmente,
    wird neu erzeugt – dann gibt es keinen Häkchen-Bestand zu erhalten.
    """
    rows = await aggregate_plan_slots(weekly_plan, db)

    gl_repo = GroceryListRepository(db)
    existing: list[GroceryListModel] = []
    if monthly_plan_id is not None and week_number is not None:
        existing = [
            gl for gl in await gl_repo.get_by_plan(monthly_plan_id, week_number=week_number)
            if gl.household_id == household_id
        ]
    if len(existing) != 1:
        # Kein Bestand oder mehrere Segmente: sauber neu aufbauen.
        if len(existing) > 1:
            from sqlalchemy import delete as sa_delete

            for gl in existing:
                await db.execute(sa_delete(GroceryItemModel).where(GroceryItemModel.grocery_list_id == gl.id))
                await db.execute(sa_delete(GroceryListModel).where(GroceryListModel.id == gl.id))
            await db.flush()
        return await generate_and_persist_grocery_list(
            weekly_plan, db,
            household_id=household_id,
            monthly_plan_id=monthly_plan_id,
            week_number=week_number,
            supermarket=supermarket,
            segment_label=segment_label,
        )

    grocery_list = existing[0]
    gi_repo = GroceryItemRepository(db)
    items = list(await gi_repo.get_by_list(grocery_list.id))

    # Bestehende Posten nach kanonischem Zutaten-Namen indexieren – so
    # treffen alte ("Pfeffer (grob)") und neue ("Pfeffer") Zeile zusammen.
    by_group: dict[str, list] = defaultdict(list)
    for item in items:
        raw_name = item.ingredient.name if item.ingredient else ""
        key = _group_key(raw_name, item.category_override)
        by_group[key].append(item)

    for row in rows:
        key = row["group"]
        matches = by_group.pop(key, [])
        if not matches:
            candidates = [i for i in (row.get("ingredient_ids") or []) if i is not None]
            if not candidates:
                continue
            item = GroceryItemModel(
                grocery_list_id=grocery_list.id,
                ingredient_id=candidates[0],
                quantity_total=row["quantity"],
                unit=row["unit"],
                category_override=row["category"],
                notes=_row_notes(row),
                is_checked=False,
            )
            db.add(item)
            continue

        item = matches[0]
        # Dubletten derselben Zutat (Altbestand) entfernen.
        for extra in matches[1:]:
            await db.delete(extra)

        same_unit = str(item.unit or "") == str(row["unit"] or "")
        old_qty = float(item.quantity_total or 0)
        new_qty = float(row["quantity"] or 0)

        if same_unit and abs(old_qty - new_qty) < 1e-6:
            continue  # unverändert: Zeile komplett in Ruhe lassen

        if same_unit and new_qty > old_qty and item.is_checked:
            # Mehr gebraucht als schon gekauft → wieder offen + Nachkauf-Hinweis.
            delta = new_qty - old_qty
            hint = f"+{_format_quantity(delta)} {_plural_unit(row['unit'], delta)} nachkaufen"
            notes = _row_notes(row)
            item.notes = f"{notes}; {hint}" if notes else hint
            item.is_checked = False
        else:
            item.notes = _row_notes(row)

        item.quantity_total = new_qty
        item.unit = row["unit"]
        item.category_override = row["category"]
        item.ingredient_id = item.ingredient_id  # unverändert (stabile ID)

    # Weggefallene Artikel löschen (Zutat kam im neuen Plan nicht mehr vor).
    for leftover in by_group.values():
        for item in leftover:
            await db.delete(item)

    await db.flush()
    await db.refresh(grocery_list)
    return grocery_list


# ─── SPR-006 / SPR-037: Einkaufstag vor den Gerichten ────────────────────
# Befund: Die Liste für Mo 14.–So 20.12. trug "Einkauf Sa 19.12." – also den
# Samstag NACH den Gerichten. Richtig ist der Einkaufstag, ab dem die Liste
# gilt: Sa 12.12. (der letzte Einkaufstag am oder vor dem ersten Gericht).
#
# Regel: Einkaufsdatum = jüngster geplanter Einkaufstag <= früheste Mahlzeit
# der Liste. Damit liegt jedes Gericht der Liste am oder nach dem Einkauf.

def shopping_days_from_profile(profile: Optional[dict]) -> list[int]:
    """Liest die Einkaufstage (1 = Mo … 7 = So) aus dem Haushaltsprofil.

    Unterstützt "shopping_days": [6] sowie den Einzelwert "shopping_day": 6.
    Ohne Angabe wird nichts angenommen (leere Liste) – der Aufrufer entscheidet
    dann über den Fallback.
    """
    if not isinstance(profile, dict):
        return []
    raw = profile.get("shopping_days")
    if raw is None:
        raw = profile.get("shopping_day")
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple, set)):
        raw = [raw]
    days: list[int] = []
    for value in raw:
        try:
            day = int(value)
        except (TypeError, ValueError):
            continue
        if 1 <= day <= 7 and day not in days:
            days.append(day)
    return sorted(days)


# ─── SPR-007: Feiertagskalender (DE 2026–2028) ───────────────────────────
# Ohne Netz/API: kleine Tabelle im Code. Bewegliche Feiertage werden aus
# Ostern berechnet (Gauß-Algorithmus), damit kein Jahr nachgetragen werden muss.
# Bundesweite Feiertage gelten für alle Länder, die übrigen nur in den
# angegebenen Ländern (Kürzel nach ISO 3166-2:DE).

_BUNDESLAENDER = {
    "BW", "BY", "BE", "BB", "HB", "HH", "HE", "MV",
    "NI", "NW", "RP", "SL", "SN", "ST", "SH", "TH",
}

# (Monat, Tag) -> Länder (None = bundesweit)
_FESTE_FEIERTAGE: dict[tuple[int, int], Optional[frozenset[str]]] = {
    (1, 1): None,      # Neujahr
    (1, 6): frozenset({"BW", "BY", "ST"}),            # Heilige Drei Könige
    (3, 8): frozenset({"BE", "MV"}),                  # Frauentag
    (5, 1): None,      # Tag der Arbeit
    (5, 8): frozenset({"BE"}),                        # Tag der Befreiung
    (10, 3): None,     # Tag der Deutschen Einheit
    (10, 31): frozenset({"BB", "HB", "HH", "MV", "NI", "SN", "SH", "ST", "TH"}),
    (11, 1): frozenset({"BW", "BY", "NW", "RP", "SL"}),  # Allerheiligen
    (12, 25): None,    # 1. Weihnachtstag
    (12, 26): None,    # 2. Weihnachtstag
}

# Ostern-bewegliche Feiertage: (Tagesversatz zu Ostersonntag, Länder)
_BEWEGLICHE_FEIERTAGE: tuple[tuple[int, Optional[frozenset[str]]], ...] = (
    (-2, None),                                    # Karfreitag
    (1, None),                                     # Ostermontag
    (39, None),                                    # Christi Himmelfahrt
    (50, None),                                    # Pfingstmontag
    (60, frozenset({"BW", "BY", "HE", "NW", "RP", "SL", "SN", "TH"})),
)


def easter_sunday(year: int) -> date:
    """Ostersonntag nach dem Gauß-/Anonymous-Gregorian-Algorithmus."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


@lru_cache(maxsize=16)
def _feiertage_jahr(year: int) -> dict[date, frozenset[str]]:
    """Feiertage eines Jahres als {Datum: betroffene Länder} (leer = bundesweit)."""
    alle = frozenset(_BUNDESLAENDER)
    tabelle: dict[date, frozenset[str]] = {}
    for (monat, tag), laender in _FESTE_FEIERTAGE.items():
        tabelle[date(year, monat, tag)] = alle if laender is None else laender
    ostern = easter_sunday(year)
    for versatz, laender in _BEWEGLICHE_FEIERTAGE:
        tabelle[ostern + timedelta(days=versatz)] = alle if laender is None else laender
    # Buß- und Bettag (SN): Mittwoch vor dem 23.11.
    buss = date(year, 11, 23)
    buss -= timedelta(days=(buss.weekday() - 2) % 7 or 7)
    tabelle[buss] = frozenset({"SN"})
    return tabelle


def normalize_bundesland(value: Optional[str]) -> Optional[str]:
    """Akzeptiert 'BW', 'bw', 'Baden-Württemberg' … und liefert das Kürzel."""
    if not value:
        return None
    roh = str(value).strip()
    if roh.upper() in _BUNDESLAENDER:
        return roh.upper()
    namen = {
        "baden-württemberg": "BW", "baden-wuerttemberg": "BW", "bayern": "BY",
        "berlin": "BE", "brandenburg": "BB", "bremen": "HB", "hamburg": "HH",
        "hessen": "HE", "mecklenburg-vorpommern": "MV", "niedersachsen": "NI",
        "nordrhein-westfalen": "NW", "rheinland-pfalz": "RP", "saarland": "SL",
        "sachsen": "SN", "sachsen-anhalt": "ST", "schleswig-holstein": "SH",
        "thüringen": "TH", "thueringen": "TH",
    }
    return namen.get(roh.lower())


def bundesland_from_profile(profile: Optional[dict]) -> Optional[str]:
    """Liest das optionale Bundesland aus dem Haushaltsprofil."""
    if not isinstance(profile, dict):
        return None
    for key in ("bundesland", "federal_state", "state"):
        if profile.get(key):
            return normalize_bundesland(profile.get(key))
    return None


def is_public_holiday(d: date, bundesland: Optional[str] = None) -> bool:
    """Ist `d` ein gesetzlicher Feiertag (bundesweit oder im Bundesland)?"""
    tabelle = _feiertage_jahr(d.year)
    laender = tabelle.get(d)
    if laender is None:
        return False
    land = normalize_bundesland(bundesland)
    if land is None:
        # Ohne Bundesland nur bundesweite Feiertage - regional begrenzte
        # Tage (Reformationstag, Fronleichnam …) würden sonst fälschlich
        # als geschlossen gelten.
        return laender == _BUNDESLAENDER
    return land in laender


def holiday_name(d: date, bundesland: Optional[str] = None) -> Optional[str]:
    """Deutscher Name des Feiertags (für Response/UI), sonst None."""
    if not is_public_holiday(d, bundesland):
        return None
    ostern = easter_sunday(d.year)
    namen = {
        date(d.year, 1, 1): "Neujahr",
        date(d.year, 1, 6): "Heilige Drei Könige",
        date(d.year, 3, 8): "Internationaler Frauentag",
        date(d.year, 5, 1): "Tag der Arbeit",
        date(d.year, 5, 8): "Tag der Befreiung",
        date(d.year, 10, 3): "Tag der Deutschen Einheit",
        date(d.year, 10, 31): "Reformationstag",
        date(d.year, 11, 1): "Allerheiligen",
        date(d.year, 12, 25): "1. Weihnachtstag",
        date(d.year, 12, 26): "2. Weihnachtstag",
        ostern + timedelta(days=-2): "Karfreitag",
        ostern + timedelta(days=1): "Ostermontag",
        ostern + timedelta(days=39): "Christi Himmelfahrt",
        ostern + timedelta(days=50): "Pfingstmontag",
        ostern + timedelta(days=60): "Fronleichnam",
    }
    return namen.get(d, "Feiertag")


def shift_shopping_date(
    d: date,
    bundesland: Optional[str] = None,
) -> tuple[date, date]:
    """Verschiebt einen Einkaufstag von einem Feiertag auf den Werktag davor.

    Liefert (Einkaufstag, ursprüngliches Datum). Ist der Tag kein Feiertag,
    sind beide Werte gleich. Fällt auch der Vortag auf einen Feiertag (25.12.
    vor dem 26.12.), wird weiter zurückgegangen; 24.12. ist kein Feiertag.
    """
    if not is_public_holiday(d, bundesland):
        return d, d
    kandidat = d
    for _ in range(14):
        kandidat -= timedelta(days=1)
        if not is_public_holiday(kandidat, bundesland):
            return kandidat, d
    return d, d


def _raw_shopping_date(
    meal_dates: Sequence[date], shopping_days: Sequence[int]
) -> Optional[date]:
    days = sorted({int(d) for d in shopping_days if 1 <= int(d) <= 7})
    dates = [d for d in meal_dates if isinstance(d, date)]
    if not days or not dates:
        return None
    erste = min(dates)
    for back in range(0, 8):
        kandidat = erste - timedelta(days=back)
        if kandidat.isoweekday() in days:
            return kandidat
    return None


def compute_shopping_date(
    meal_dates: Sequence[date],
    shopping_days: Sequence[int],
    bundesland: Optional[str] = None,
) -> Optional[date]:
    """Liefert den Einkaufstag, ab dem eine Liste gilt (SPR-006 + SPR-007).

    Der jüngste Einkaufstag am oder vor der frühesten Mahlzeit. Beispiel:
    Mahlzeiten Mo 14.–So 20.12., Einkaufstag Samstag → Sa 12.12. (nicht
    Sa 19.12., der liegt nach den Gerichten). Fällt dieser Tag auf einen
    Feiertag, wird er auf den letzten Werktag davor vorgezogen (SPR-007).
    """
    raw = _raw_shopping_date(meal_dates, shopping_days)
    if raw is None:
        return None
    shifted, _ = shift_shopping_date(raw, bundesland)
    return shifted


async def meal_dates_for_grocery_list(
    db: AsyncSession, grocery_list: GroceryListModel
) -> list[date]:
    """Alle Mahlzeiten-Daten, die eine Einkaufsliste versorgt.

    Wochenliste: Slots der passenden ISO-Woche des Monatsplans.
    Monatsliste (is_master_list): alle Slots des Monatsplans.
    """
    if grocery_list.monthly_plan_id is None:
        return []
    rows = await db.execute(
        select(WeeklyPlan.start_date, MealSlot.date)
        .join(MealSlot, MealSlot.weekly_plan_id == WeeklyPlan.id)
        .where(
            WeeklyPlan.monthly_plan_id == grocery_list.monthly_plan_id,
            MealSlot.date.is_not(None),
        )
    )
    dates: list[date] = []
    for start_date, slot_date in rows.all():
        if slot_date is None:
            continue
        if grocery_list.week_number is not None and not grocery_list.is_master_list:
            if start_date is None:
                continue
            iso_year_week_value = iso_year_week(start_date)[1]
            if iso_year_week_value != grocery_list.week_number:
                continue
        dates.append(slot_date)
    return sorted(dates)


async def schedule_for_grocery_list(
    db: AsyncSession,
    grocery_list: GroceryListModel,
    shopping_days: Sequence[int],
    bundesland: Optional[str] = None,
) -> dict:
    """Liefert Einkaufstag und abgedeckten Zeitraum einer Einkaufsliste.

    SPR-007: Fällt der berechnete Einkaufstag auf einen Feiertag, wird er auf
    den letzten Werktag davor vorgezogen und die Verschiebung gekennzeichnet.
    """
    dates = await meal_dates_for_grocery_list(db, grocery_list)
    raw = _raw_shopping_date(dates, shopping_days)
    shopping_date: Optional[date] = None
    unshifted: Optional[date] = None
    reason: Optional[str] = None
    holiday: Optional[str] = None
    if raw is not None:
        verschoben, original = shift_shopping_date(raw, bundesland)
        shopping_date = verschoben
        if verschoben != original:
            unshifted = original
            reason = "feiertag"
            holiday = holiday_name(original, bundesland)
    return {
        "shopping_date": shopping_date,
        "shopping_date_unshifted": unshifted,
        "shopping_date_shifted_reason": reason,
        "shopping_date_holiday": holiday,
        "covers_from": dates[0] if dates else None,
        "covers_until": dates[-1] if dates else None,
    }