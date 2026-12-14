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
from typing import Iterable, Optional, Sequence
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


# ─── Zutaten-Gruppierungsregeln (Task 81) ────────────────────────────────
# Rezepte behalten ihre spezifische Zutat; nur die EINKAUFSLISTE gruppiert
# Varianten (z. B. Kartoffeln (festkochend) + Kartoffeln (mehligkochend)).
# Regeln werden auf den normalisierten Namen (ohne Klammerzusätze, lowercase)
# angewendet. Reihenfolge ist wichtig: spezifische Regeln VOR generischen.
INGREDIENT_GROUP_RULES: list[tuple[str, str, Optional[tuple[str, ...]]]] = [
    # (Regex, Gruppenname, optionale erlaubte Kategorien)
    (r"^s[uü](?:ß|ss)?kartoffeln?$", "Süsskartoffeln", ("gemüse", "gemuese", "vegetables")),
    (r"^(?:junge\s+)?kartoffeln?$", "Kartoffeln", ("gemüse", "gemuese", "vegetables")),
    (r"(?:cherry)?tomaten?$", "Tomaten", ("gemüse", "gemuese", "vegetables")),
    (r"^knoblauch(?:zehe|zehen)?(?:\s*\(.*\))?$", "Knoblauch", None),
    (r"^zwiebeln?$", "Zwiebeln", ("gemüse", "gemuese", "vegetables")),
    # S-06: Synonyme zusammenfuehren (S-06 nennt Porree = Lauch)
    (r"^(?:lauch|porree)$", "Lauch", None),
    (r"^(?:brühe|bruehe|gemüsebrühe|gemuesebruehe|h[üu]hnerbr[üu]he|gem[üu]sebr[üu]he)$", "Gemüsebrühe", None),
    # S-06: Sauerrahm = Sour Cream
    (r"^(?:sauerrahm|sour\s*cream|schmand)$", "Sauerrahm", None),
    (r"^(?:äpfel|aepfel|apfel)$", "Aepfel", ("obst", "fruit", "fruits")),
    (r"^(?:karotten|m[oö]hren|mohrr(?:ü|ue)ben)$", "Karotten", ("gemüse", "gemuese", "vegetables")),
    (r"paprika$", "Paprika", ("gemüse", "gemuese", "vegetables")),
    (r"^(?:käse|kaese)$", "Kaese", ("milchprodukte", "milchprodukte & eier", "dairy", "dairy & eggs", "käse")),
    (r"^mehl$", "Mehl", ("backwaren", "bread", "bakery", "backzutaten", "baking", "grains")),
    (r"^reis$", "Reis", ("vorrat", "vorrat & konserven", "konserven", "pantry", "getreide", "reis & getreide")),
    (r"^nudeln?$", "Nudeln", ("vorrat", "vorrat & konserven", "konserven", "pantry", "nudeln")),
    (r"^butter$", "Butter", ("milchprodukte", "milchprodukte & eier", "dairy", "dairy & eggs")),
    (r"^milch$", "Milch", ("milchprodukte", "milchprodukte & eier", "dairy", "dairy & eggs")),
    (r"^sahne$", "Sahne", ("milchprodukte", "milchprodukte & eier", "dairy", "dairy & eggs")),
    (r"^joghurt$", "Joghurt", ("milchprodukte", "milchprodukte & eier", "dairy", "dairy & eggs")),
    (r"^quark$", "Quark", ("milchprodukte", "milchprodukte & eier", "dairy", "dairy & eggs")),
    (r"^eier?$", "Eier", ("milchprodukte", "milchprodukte & eier", "dairy", "dairy & eggs", "eier", "eggs")),
]

_GROUP_RULES_COMPILED = [
    (re.compile(pattern, re.IGNORECASE), group, categories)
    for pattern, group, categories in INGREDIENT_GROUP_RULES
]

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
    """Entfernt Klammerzusätze, normalisiert Whitespace und lowercase."""
    return _strip_preparation(name).lower()


def _group_key(name: str, category: Optional[str] = None) -> str:
    """Liefert den Gruppenschlüssel für eine Zutat.

    Varianten (z. B. "Kartoffeln (festkochend)") werden auf ihren Grundnamen
    ("Kartoffeln") abgebildet. Kategorien schützen vor Fehlgruppierungen
    (z. B. Kartoffelklöße aus der Vorrat-Abteilung bleiben eigenständig).
    """
    normalized = _normalize_ingredient_name(name)
    if not normalized:
        return ""
    cat = str(category or "").strip().lower()
    for regex, group, allowed in _GROUP_RULES_COMPILED:
        if allowed is not None and cat and cat not in allowed:
            continue
        if regex.match(normalized):
            return group
    # Kein Treffer: bereinigter Name (ohne Klammer-/Zubereitungszusatz).
    # Der Zusatz erscheint als Varianten-Hinweis am Listeneintrag.
    return _strip_preparation(name) or " ".join(str(name or "").split()).strip()


_REDUNDANT_VARIANTS: frozenset[str] = frozenset({
    # Synonyme des Gruppennamens - als Varianten-Hinweis ueberfluessig
    # ("Karotten (möhren)", "Knoblauch (zehen)", "Zwiebeln (zwiebel)").
    "möhren", "moehren", "mohrrüben", "mohrrueben",
    "zehe", "zehen", "zwiebel", "zwiebeln", "porree",
    # Reifegrad/Zustand ohne Einkaufsrelevanz ("Bananen (reife)")
    "reif", "reife", "reifer", "reifes", "klein", "kleine", "gross", "große",
})


def _variant_suffix(name: str, group: str) -> str:
    """Liefert den Varianten-Zusatz einer Zutat relativ zum Gruppennamen.

    Beispiele:
      "Kartoffeln (festkochend)", "Kartoffeln" -> "festkochend"
      "Kartoffeln", "Kartoffeln"              -> ""
      "Junge Kartoffeln", "Kartoffeln"        -> "junge"
    """
    raw = str(name or "").strip()
    lowered = raw.lower()
    group_lower = group.lower()
    if lowered in _REDUNDANT_VARIANTS:
        return ""
    # Klammerinhalt extrahieren
    match = re.search(r"\(([^)]*)\)", raw)
    if match:
        inhalt = match.group(1).strip().lower()
        return "" if inhalt in _REDUNDANT_VARIANTS else inhalt
    # Kein Klammerzusatz: Differenz zum Gruppennamen
    if lowered == group_lower:
        return ""
    if lowered.endswith(group_lower):
        prefix = raw[: -len(group)].strip(" -,")
        return prefix.lower()
    if lowered.startswith(group_lower):
        suffix = raw[len(group):].strip(" -,")
        if suffix.split(",")[0].strip().lower() in _REDUNDANT_VARIANTS:
            return ""
        return suffix.lower()
    return lowered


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
    """3.0 → '3', 2.5 → '2,5' (deutsche Dezimalschreibweise)."""
    number = round(float(value), 2)
    if number == int(number):
        return str(int(number))
    return f"{number:.2f}".rstrip("0").rstrip(".").replace(".", ",")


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
    writer.writerow(["Menge", "Einheit", "Zutat", "Gang"])
    for row in ordered_rows:
        writer.writerow([row["quantity"], row["unit"], row["name"], row["gang"]])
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
    # Zählbares: nur identische Einheit wird summiert
    "stück": ("count", 1.0, "Stück"), "stk": ("count", 1.0, "Stück"), "st": ("count", 1.0, "Stück"),
    "zehe": ("count", 1.0, "Zehe"), "zehen": ("count", 1.0, "Zehen"),
    "bund": ("count", 1.0, "Bund"), "dose": ("count", 1.0, "Dose"), "dosen": ("count", 1.0, "Dosen"),
    "packung": ("count", 1.0, "Packung"), "packungen": ("count", 1.0, "Packungen"),
    "päckchen": ("count", 1.0, "Päckchen"), "paeckchen": ("count", 1.0, "Päckchen"),
    "scheibe": ("count", 1.0, "Scheibe"), "scheiben": ("count", 1.0, "Scheiben"),
    "stange": ("count", 1.0, "Stange"), "stangen": ("count", 1.0, "Stangen"),
    "prise": ("pinch", 1.0, "Prise"), "prisen": ("pinch", 1.0, "Prisen"),
}

# Reihenfolge, in der eine Einheit die Hauptmenge stellt (g vor Stück usw.)
_UNIT_PRIORITY: dict[str, int] = {
    "mass": 0, "volume": 1, "spoon": 2, "count": 3, "pinch": 4, "other": 5,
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


def _format_part(quantity: float, unit: str) -> str:
    """Formatiert einen Mengenteil für kombinierte Einheiten ("g + 2 Stück").

    Löffel werden ab 3 TL in EL ausgedrückt - "4,5 TL" will niemand lesen.
    """
    if unit == "TL" and quantity >= 3:
        el = quantity / 3
        if abs(el - round(el * 2) / 2) < 1e-9:
            return f"{_format_quantity(round(el, 2))} EL"
    return f"{_format_quantity(quantity)} {unit}".strip()


def _merge_unit_variants(aggregated: dict[tuple[str, str], "GroceryItemBuilder"]) -> dict[str, "GroceryItemBuilder"]:
    """Fasst je Zutaten-Gruppe alle Einheiten-Varianten zu EINER Zeile zusammen.

    Gleiche Familie ist schon vorher summiert; hier bleiben nur noch
    nicht-umrechenbare Kombinationen übrig (z. B. 800 g + 2 Stück Karotten).
    Die Hauptmenge steht vorn, der Rest wird angehängt: "800 g + 2 Stück".
    """
    nach_gruppe: dict[str, list[GroceryItemBuilder]] = defaultdict(list)
    for builder in aggregated.values():
        nach_gruppe[builder.group_key].append(builder)

    merged: dict[str, GroceryItemBuilder] = {}
    for group_key, builders in nach_gruppe.items():
        if len(builders) == 1:
            merged[group_key] = builders[0]
            continue
        builders.sort(
            key=lambda b: (
                _UNIT_PRIORITY.get(_unit_info(b.unit)[0], 5),
                -b.total_quantity,
            )
        )
        primary = builders[0]
        # Loefel: 4,5 TL liest niemand gern - ab 3 TL in EL umrechnen.
        if primary.unit == "TL" and primary.total_quantity >= 3:
            essloeffel = primary.total_quantity / 3
            if abs(essloeffel - round(essloeffel * 2) / 2) < 1e-9:  # halbe EL sind ok
                primary.total_quantity = round(essloeffel, 2)
                primary.unit = "EL"
        extras = [_format_part(b.total_quantity, b.unit) for b in builders[1:]]
        # Höchstens zwei Zusatzteile und 60 Zeichen (Spaltenbreite) - sonst
        # läuft der INSERT in ein "value too long".
        primary.unit = " + ".join([primary.unit] + [e for e in extras if e][:2])[:60]
        for b in builders[1:]:
            primary.notes.extend(b.notes)
            primary.variants.update(b.variants)
        merged[group_key] = primary
    return merged


def round_to_purchasable(quantity: float, unit: str) -> float:
    """B-06: Mengen auf kaufbare/kochbare Werte runden.

    - Stueck: ganze Zahlen, ab 0.5 auf halbe Stueck (0.8 Wuerfel -> 1)
    - g/ml: auf 10/25/50 je nach Groesse
    - TL/EL/Prise/Bund/Zehe: ganze Zahlen
    """
    try:
        q = float(quantity)
    except (TypeError, ValueError):
        return quantity
    if q <= 0:
        return q

    u = (unit or "").strip().lower()
    # Zusammengefasste Einheiten ("g + 2 Stück") nicht runden: die Zahl gehört
    # nur zur ersten Einheit.
    if "+" in u:
        return round(q, 2)
    if u in {"stück", "stueck", "stk", "st", "stk."}:
        # S-06: Ein halbes Stueck kann man nicht kaufen - immer aufrunden.
        # Vorher stand "Zwiebeln 0,5 Stück" in der Liste.
        if q < 1:
            return 1.0
        return float(round(q))
    if u in {"tl", "el", "prise", "prüse", "bund", "zehe", "zehen", "dose", "dosen",
             "päckchen", "paeckchen", "packung", "packungen"}:
        return float(max(1, round(q)))
    # S-06: Gebinde mit Stueck-Charakter immer aufrunden - "0,46 Schale Kresse"
    # oder "3,7 Scheiben Brot" kann man nicht kaufen.
    if u in {"schale", "schalen", "scheibe", "scheiben", "portion", "portionen",
             "stange", "stangen", "zweig", "zweige", "kopf", "köpfe"}:
        import math

        return float(max(1, math.ceil(q)))
    if u in {"g", "ml"}:
        if q < 25:
            return float(max(10, round(q / 10) * 10))
        if q < 100:
            return float(round(q / 25) * 25)
        if q < 500:
            return float(round(q / 50) * 50)
        return float(round(q / 100) * 100)
    return round(q, 2)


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
    """
    # Task 81: Varianten derselben Zutatengruppe werden NUR in der Einkaufsliste
    # zusammengefasst – Rezept-Zutaten (recipe_ingredients) bleiben unverändert.
    # Aggregationsschlüssel ist (group_key, unit): Mengen werden nur bei
    # identischer Einheit summiert.
    aggregated: dict[tuple[str, str], GroceryItemBuilder] = {}
    group_variants: dict[str, set[str]] = defaultdict(set)

    for slot in weekly_plan.get("meal_slots", []):
        if slot.get("is_repeat", False):
            continue  # CookOnce-EatTwice: nur einmal einkaufen

        recipe_id = slot["recipe_id"]
        servings_mult = slot.get("servings_multiplier", 1.0)

        recipe_ingredients = _get_recipe_ingredients(recipe_id)

        for ri in recipe_ingredients:
            iid = ri["ingredient_id"]
            info = ingredients_lookup.get(iid, {"name": "?", "category": "other"})
            name = info["name"]
            category = info["category"]
            if _is_plain_water(name) or _is_leftover_ingredient(name):
                continue  # Wasser/Vortagsreste kauft niemand ein (B-10, S-06)
            gkey = _group_key(name, category)
            # Einheiten-Familie statt Rohstring: kg/g und l/ml landen in
            # derselben Zeile, statt doppelt aufzutauchen.
            family, factor, canonical = _unit_info(str(ri["unit"] or ""))
            key = (gkey, family)
            if key not in aggregated:
                base_name = name if gkey == _normalize_ingredient_name(name) else gkey
                aggregated[key] = GroceryItemBuilder(iid, gkey, base_name, category)
            builder = aggregated[key]
            qty = ri["quantity"] * servings_mult * factor
            builder.add(qty, canonical, ri.get("substitution_note"))
            suffix = _variant_suffix(name, gkey)
            if suffix:
                group_variants[gkey].add(suffix)

    # Ein Zeile pro Zutat (Einheiten-Varianten zusammenfassen)
    aggregated = _merge_unit_variants(aggregated)

    # In Supermarkt-Gang-Reihenfolge sortieren (Werbeaussage "nach Gängen gruppiert")
    order = get_gang_order(supermarket)
    items = sort_by_gang(
        (
            {
                "ingredient_id": str(builder.ingredient_id),
                "name": builder.display_name(group_variants[builder.group_key]),
                "category": builder.category,
                # Rundung erst beim Persistieren (B-06): die In-Memory-Aggregation
                # bleibt exakt, damit Summen nachvollziehbar sind.
                "total_quantity": round(builder.total_quantity, 2),
                "unit": builder.unit,
                "notes": builder.notes,
            }
            for builder in aggregated.values()
        ),
        gang_order=order,
    )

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
    """
    return _normalize_ingredient_name(str(name or ""))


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

    Lädt Rezept-Zutaten aus der DB, aggregiert sie (CookOnce-Respekt),
    und schreibt GroceryList + GroceryItems in die Datenbank.

    Task 81: Varianten derselben Zutatengruppe werden NUR hier (Einkaufsliste)
    zusammengefasst; RecipeIngredients bleiben unverändert. Task 82: Sortierung
    nach supermarkt-spezifischer Gang-Reihenfolge. Task 85: segment_label wird
    (falls vorhanden) als Hinweis an die Liste gehängt.
    """
    # Lade alle Recipe-IDs aus den MealSlots
    meal_slots = weekly_plan.meal_slots
    recipe_ids = list({s.recipe_id for s in meal_slots})

    # Rezepte mit Zutaten laden
    recipe_repo = RecipeRepository(db)
    recipes_with_ingredients = {}
    for rid in recipe_ids:
        recipe = await recipe_repo.get_with_ingredients(rid)
        if recipe:
            recipes_with_ingredients[rid] = recipe

    # Ingredient-Lookup (Name, Kategorie)
    ing_repo = IngredientRepository(db)
    all_ingredients = await ing_repo.get_all()
    ingredient_lookup = {i.id: {"name": i.name, "category": i.category} for i in all_ingredients}

    # Aggregieren – Task 81: nach group_key statt ingredient_id gruppieren,
    # aber nur bei identischer Einheit (unit-aware). Rezept-Zutaten bleiben
    # unverändert; nur diese Einkaufslisten-Aggregation fasst Varianten zusammen.
    aggregated: dict[tuple[str, str], GroceryItemBuilder] = {}
    group_variants: dict[str, set[str]] = defaultdict(set)
    used_ingredient_ids: set[UUID] = set()

    # Basis-Zutaten (Name == Gruppenname) für stabile Anzeigenamen finden.
    name_to_ingredient_id: dict[str, UUID] = {}
    for iid, info in ingredient_lookup.items():
        key = str(info.get("name", "")).strip().lower()
        name_to_ingredient_id.setdefault(key, iid)

    for slot in meal_slots:
        if slot.is_repeat:
            continue  # CookOnce-EatTwice: nur einmal einkaufen

        recipe = recipes_with_ingredients.get(slot.recipe_id)
        if not recipe:
            continue

        servings_mult = slot.servings_multiplier

        for ri in recipe.ingredients:
            iid = ri.ingredient_id
            info = ingredient_lookup.get(iid, {"name": "?", "category": "other"})
            name = info["name"]
            category = info["category"]
            if _is_plain_water(name) or _is_leftover_ingredient(name):
                continue  # Wasser/Vortagsreste kauft niemand ein (B-10, S-06)
            gkey = _group_key(name, category)
            family, factor, canonical = _unit_info(str(ri.unit or ""))
            key = (gkey, family)
            if key not in aggregated:
                base_name = name if gkey == _normalize_ingredient_name(name) else gkey
                base_id = name_to_ingredient_id.get(gkey.strip().lower())
                rep_id = base_id if base_id is not None else iid
                aggregated[key] = GroceryItemBuilder(rep_id, gkey, base_name, category)
            builder = aggregated[key]
            qty = ri.quantity * servings_mult * factor
            builder.add(qty, canonical, ri.substitution_note)
            suffix = _variant_suffix(name, gkey)
            if suffix:
                group_variants[gkey].add(suffix)

    # GroceryList anlegen – segment_label wird (falls vorhanden) an die
    # generierten_at-Liste als Hinweis angehängt; das DB-Modell hat kein
    # eigenes Label-Feld. Der Aufrufer (family.py/API) leitet das Label aus
    # week_number + Segment-Index ab (Fallback).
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

    # GroceryItems anlegen – direkt in Supermarkt-Gang-Reihenfolge, damit
    # API-Antworten ohne zusätzliche Sortierung gangweise gelesen werden.
    gi_repo = GroceryItemRepository(db)
    # Einheiten-Varianten zu einer Zeile verschmelzen (z. B. "800 g + 2 Stück")
    merged_builders: list[GroceryItemBuilder] = list(_merge_unit_variants(aggregated).values())
    order = get_gang_order(supermarket)
    ordered_builders = sorted(
        merged_builders,
        key=lambda b: (
            gang_sort_index(b.category, order),
            b.display_name(group_variants[b.group_key]).lower(),
        ),
    )
    for builder in ordered_builders:
        display = builder.display_name(group_variants[builder.group_key])
        notes_parts: list[str] = []
        # Varianten nur dann als Hinweis ablegen, wenn es echte Zusätze gibt.
        variants = sorted(v for v in group_variants.get(builder.group_key, set()) if v)
        if variants and display != builder.name:
            notes_parts.append(f"Varianten: {', '.join(variants)}")
        if builder.notes:
            notes_parts.extend(str(n) for n in builder.notes if n)
        ingredient_id = builder.ingredient_id
        # Doppelte ingredient_id innerhalb derselben Liste vermeiden
        # (z. B. gleiche Gruppe in verschiedenen Einheiten).
        if ingredient_id in used_ingredient_ids:
            # Alternative Varianten-ID suchen (nicht bereits verwendet).
            alt = next(
                (iid for iid in ingredient_lookup if iid not in used_ingredient_ids
                 and _group_key(ingredient_lookup[iid]["name"], ingredient_lookup[iid]["category"]) == builder.group_key),
                None,
            )
            if alt is not None:
                ingredient_id = alt
        used_ingredient_ids.add(ingredient_id)
        await gi_repo.create(
            grocery_list_id=grocery_list.id,
            ingredient_id=ingredient_id,
            quantity_total=round_to_purchasable(builder.total_quantity, builder.unit),
            unit=builder.unit,
            category_override=builder.category,
            notes="; ".join(notes_parts) if notes_parts else None,
        )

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


def compute_shopping_date(
    meal_dates: Sequence[date],
    shopping_days: Sequence[int],
) -> Optional[date]:
    """Liefert den Einkaufstag, ab dem eine Liste gilt.

    Der jüngste Einkaufstag am oder vor der frühesten Mahlzeit. Beispiel:
    Mahlzeiten Mo 14.–So 20.12., Einkaufstag Samstag → Sa 12.12. (nicht
    Sa 19.12., der liegt nach den Gerichten). Funktioniert über Wochen-,
    Monats- und Jahresgrenzen, weil gerechnet und nicht gerundet wird.
    """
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
) -> dict:
    """Liefert Einkaufstag und abgedeckten Zeitraum einer Einkaufsliste."""
    dates = await meal_dates_for_grocery_list(db, grocery_list)
    return {
        "shopping_date": compute_shopping_date(dates, shopping_days),
        "covers_from": dates[0] if dates else None,
        "covers_until": dates[-1] if dates else None,
    }