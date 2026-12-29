"""Plan-Generator: Kernlogik für automatische Wochen-/Monatspläne

Domain-Regeln (TDD-Anker):
1. Ein MonthlyPlan hat 4-5 WeeklyPlans je nach Monat
2. Mindestens 5 Hauptmahlzeiten pro Woche (Slots mit meal_type=dinner)
3. CookOnce-EatTwice: max 2 Rezepte pro Woche, die doppelt belegt werden
4. Keine Wiederholung desselben Rezepts innerhalb 7 Tagen
5. Berücksichtigt Member-Allergien (kein Rezept mit Allergen)
6. Berücksichtigt Haushalts-Präferenzen (vegetarisch, etc.)

Sprint D – Erweiterungen:
- Task 16: Ess-Typ-Filter (dietary_profile vom Household)
- Task 17: Allergen-Prüfung (Member-Allergien gegen Zutaten)
- Task 19: Abwechslungs-Rad (letzte 4 Wochen ausschließen)
- Task 20: Balanceregel (max 2x Nudeln/Reis/Kartoffeln/Suppe pro Woche)
- Task 21: Portions-Faktor (Altersgewichte)
"""
import random
import re
from datetime import date, timedelta
from typing import Optional
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.allergens import TAG_HINWEISE, kanonisch as allergen_kanonisch
from app.models.database import (
    GroceryItem, GroceryList, Ingredient, MealSlot, MonthlyPlan, Recipe,
    RecipeIngredient, WeeklyPlan,
)
from app.repositories.plan import MonthlyPlanRepository, WeeklyPlanRepository, MealSlotRepository
from app.repositories.recipe import RecipeRepository
from app.services.nutrition import mindest_kcal


# ─── Allergen-Mapping-Tabelle (Task 17) ────────────────────────────────────

ALLERGEN_MAP: dict[str, list[str]] = {
    "gluten": ["Weizenmehl", "Mehl", "Nudeln", "Brot", "Haferflocken", "Dinkel", "Grieß"],
    "laktose": ["Milch", "Sahne", "Joghurt", "Butter", "Käse", "Frischkäse", "Quark", "Kefir"],
    "nuesse": [
        "Mandeln", "Walnüsse", "Haselnüsse", "Cashewkerne", "Erdnüsse", "Pistazien",
        "Pinienkerne", "Pecannüsse", "Paranüsse", "Macadamia", "Marzipan",
        "Nuss", "Erdnuss", "Haselnuss", "Walnuss", "Muskatnuss", "Kokosnuss",
    ],
    "ei": ["Ei", "Eier", "Eigelb", "Eiweiß", "Eiern"],
    "soja": ["Soja", "Sojasauce", "Tofu", "Sojamilch", "Sojajoghurt", "Edamame"],
    "fisch": ["Fisch", "Lachs", "Thunfisch", "Forelle", "Sardine", "Makrele"],
    "schalenfrüchte": ["Garnelen", "Krabben", "Muscheln", "Hummer"],
}

# Kategorie-Mapping für Balanceregel (Task 20) – via recipe.title
RECIPE_CATEGORY_RULES: dict[str, list[str]] = {
    "Nudeln": ["Spaghetti", "Nudel", "Pasta", "Tagliatelle", "Fettuccine", "Rigatoni"],
    "Reis": ["Reis", "Risotto", "Paella"],
    "Kartoffeln": ["Kartoffel", "Bratkartoffel", "Pommes", "Stampf", "Gratin"],
    "Suppe": ["Suppe", "Eintopf", "Cremesuppe", "Klare Suppe"],
}

MAX_PER_CATEGORY: dict[str, int] = {
    "Nudeln": 2,
    "Reis": 2,
    "Kartoffeln": 2,
    "Suppe": 2,
}

# ─── S-03: Zielverteilung der Ernaehrungsformen ───────────────────────────
# Befund: Haushalt mit Fleisch+Fisch+Vegetarisch+Vegan erhielt 25 Fleisch,
# 1 Fisch und 10 vegetarische Gerichte - und in einem anderen Monat gar kein
# Fleisch. Die Auswahl der Diaetformen war bisher nur ein Filter (alles
# erlaubt = keine Steuerung). Jetzt gibt es Zielanteile pro Monat.
DIET_TARGET_WEIGHTS: dict[str, float] = {
    "fleisch": 0.4,
    "fisch": 0.2,
    "vegetarisch": 0.4,
}


# BUG-4: Zuschlag fuer Kochtage (Montag/Mittwoch). Ein Eintopf oder Auflauf,
# der zwei Tage abdeckt, darf laenger dauern als ein Werktagsgericht.
KOCHTAG_PUFFER = 30


def _diet_klasse(recipe) -> str:
    """Ordnet ein Rezept einer Diaetklasse zu (vegan zaehlt als vegetarisch)."""
    tags = set(getattr(recipe, "tags", None) or [])
    if "fleisch" in tags:
        return "fleisch"
    if "fisch" in tags:
        return "fisch"
    return "vegetarisch"


def _diet_targets(profile: Optional[dict]) -> dict[str, float]:
    """Zielanteile aus den gewaehlten Diaetformen.

    Eine einzige gewaehlte Form braucht keine Steuerung. Ab zwei Formen werden
    die Gewichte aus DIET_TARGET_WEIGHTS auf die erlaubten Formen normalisiert.
    """
    erlaubt = {str(t).lower() for t in (profile or {}).get("diet_types") or []}
    if not erlaubt:
        return {}
    klassen = {k for k in DIET_TARGET_WEIGHTS if k in erlaubt}
    if len(klassen) < 2:
        return {}
    summe = sum(DIET_TARGET_WEIGHTS[k] for k in klassen)
    return {k: DIET_TARGET_WEIGHTS[k] / summe for k in klassen}


def _naechste_diaet_klasse(
    vorhandene: set[str], zaehler: dict[str, int], ziele: dict[str, float]
) -> Optional[str]:
    """Klasse mit dem groessten Rueckstand gegenueber ihrem Zielanteil."""
    gesamt = sum(zaehler.values()) + 1
    defizite = {
        k: ziele.get(k, 0.0) * gesamt - zaehler.get(k, 0)
        for k in vorhandene
        if ziele.get(k, 0.0) > 0
    }
    if not defizite:
        return None
    return max(defizite, key=lambda k: defizite[k])

# ─── Platzhalter-/Demo-Rezepte (Datenbereinigung) ─────────────────────────
# Rezepte aus dem Demo-/Test-Setup („Testrezept 1–6“, „Rezept A/B/C“,
# „Einziges Rezept“) liegen im globalen Katalog und würden in Pläne echter
# Nutzer einfließen. Sie werden bei der Generierung ausgeschlossen.
PLACEHOLDER_TITLE_PATTERNS: tuple[str, ...] = (
    "testrezept",
    "rezept a",
    "rezept b",
    "rezept c",
    "einziges rezept",
)


def _is_placeholder_title(title: str | None) -> bool:
    """True, wenn der Rezepttitel ein Demo-/Test-Platzhalter ist.

    Prüfung case-insensitive:
      - Titel beginnt mit „Testrezept“
      - Titel ist genau „Rezept A/B/C“ (auch mit Klammerzusatz, z. B.
        „Rezept A (Test)“)
      - Titel enthält „Einziges Rezept“
    """
    normalized = (title or "").lower().strip()
    if not normalized:
        return False
    if normalized.startswith("testrezept"):
        return True
    if "einziges rezept" in normalized:
        return True
    # Exakte Platzhalter-Titel „Rezept A/B/C“ (optional mit Zusatz in Klammern)
    for letter in ("a", "b", "c"):
        prefix = f"rezept {letter}"
        if normalized == prefix or normalized.startswith((prefix + " (", prefix + "(")):
            return True
    return False


def _is_main_dish(recipe: object) -> bool:
    """True, wenn das Rezept als vollstaendiges Hauptgericht taugt (recipe_role='main').

    Beilagen (side: Dip, Salat, Rotkohl, Desserts) duerfen nicht als
    Abendessen im Plan landen. Hartes Kriterium, keine weiche Gewichtung –
    analog zur Platzhalter-Blacklist. Fehlt das Attribut (Alt-Objekte,
    Test-Doubles), gilt 'main' als Default.
    """
    role = getattr(recipe, "recipe_role", None) or "main"
    return str(role).strip().lower() == "main"


# ─── SPR-038: Vielfalt im Monatsplan ─────────────────────────────────────
# Befund Januar 2027 nach Neuplanung: Burrito Bowl 3x in Varianten + Taco Bowl
# + Taco Lasagne, Focaccia 2x als Abendessen (einmal mit dem Titel-Suffix
# "(Hauptgericht-Version)"), Linsen an vier Tagen in Folge, Gnocchi /
# Fischstaebchen / Bolognese je 2x.
#
# Die Regeln hier sind **Vielfalt** (weiche Klasse): sie duerfen den Plan
# niemals leer laufen lassen. Reicht der Pool nicht, wird eine Regel
# gelockert (siehe _filter_diversity) - der Sicherheitspool bleibt unberuehrt.

# Max. Abstand, in dem dieselbe Rezept-Familie erneut vorkommen darf.
FAMILY_COOLDOWN_DAYS = 14

# Hoechstzahl aufeinanderfolgender Tage mit derselben Hauptzutat.
MAX_INGREDIENT_STREAK = 2

# F4/BUG-2: Wie oft ein einzelner Favorit hoechstens pro Monat eingeplant
# wird. Ohne Deckel lief ein Favorit in 37 von 45 untersuchten Wochen durch,
# weil der Bonus die Vielfalt-Regeln ueberstimmt hat.
FAVORIT_MAX_PRO_MONAT = 2

# Varianten-Suffixe in Rezepttiteln. Sie markieren dieselbe Basis ("Focaccia
# ..." und "Focaccia ... (Hauptgericht-Version)") und duerfen die
# Familien-Erkennung nicht aushebeln. Datenpflege-Hinweis: die Suffixe
# gehoeren aus den Rezeptdaten entfernt (kein DB-Schreibzugriff hier).
_VARIANT_SUFFIX_RE = re.compile(
    r"\s*[\(\[]\s*(?:hauptgericht|beilage|abendessen|fruehstueck|frühstück)"
    r"(?:[\s\-–]*(?:version|variante))?\s*[\)\]]\s*$",
    re.IGNORECASE,
)


def _strip_variant_suffix(title: str | None) -> str:
    """Entfernt Varianten-Suffixe wie "(Hauptgericht-Version)" vom Titel.

    Reine Text-Normalisierung fuer Vergleiche/Anzeige - schreibt nichts in die
    DB. "Focaccia mit Rosmarin (Hauptgericht-Version)" und "Focaccia mit
    Rosmarin" ergeben damit dieselbe Basis.
    """
    basis = (title or "").strip()
    if not basis:
        return ""
    bereinigt = _VARIANT_SUFFIX_RE.sub("", basis).strip()
    return bereinigt or basis


def _title_basis(title: str | None) -> str:
    """Normalisierte Wortfolge eines Titels (ohne Varianten-Suffix)."""
    basis = _strip_variant_suffix(title).lower().replace("–", " ")
    return " ".join(re.findall(r"[a-zäöüß0-9]+", basis))


# Familien = gleiche Basis, die in Varianten auftaucht. Bewusst als explizite,
# pruefbare Tabelle statt als Wortaehnlichkeits-Heuristik: eine zu breite
# Familien-Definition wuerde den Pool aushungern und staendig gelockert.
RECIPE_FAMILY_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    # "Taco Lasagne" zaehlt zur Tex-Mex-Familie (Reihenfolge = Prioritaet).
    ("texmex", ("burrito", "taco")),
    ("bolognese", ("bolognese",)),
    ("focaccia", ("focaccia",)),
    ("lasagne", ("lasagne", "cannelloni")),
    ("gnocchi", ("gnocchi",)),
    ("fischstaebchen", ("fischstäbchen", "fischstaebchen")),
    ("curry", ("curry",)),
    ("eintopf", ("eintopf",)),
    ("suppe", ("suppe",)),
    ("pizza", ("pizza",)),
)


def _recipe_family(recipe: object) -> str:
    """Familien-Schluessel eines Rezepts (z. B. "texmex", "bolognese")."""
    basis = _title_basis(getattr(recipe, "title", "") or "")
    for family, keywords in RECIPE_FAMILY_RULES:
        if any(kw in basis for kw in keywords):
            return family
    return f"basis:{basis}"


# Hauptzutaten aus dem Ticket (Linsen, Hackfleisch, Fisch). Reihenfolge =
# Prioritaet, damit "Linsen-Bolognese" als Linsen- und nicht als Hack-Gericht
# zaehlt und "Forellen-Frikadellen" als Fisch.
MAIN_INGREDIENT_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("linsen", ("linse",)),
    ("fisch", (
        "fisch", "lachs", "forelle", "kabeljau", "thunfisch", "sardine",
        "sardellen", "makrele", "garnele", "garnelen", "meeresfruechte",
    )),
    ("hackfleisch", (
        "hack", "frikadell", "bolognese", "bolo", "koefte", "köfte", "klopse",
    )),
)

# Tags, die ein Rezept als Brot/Beilage/Snack kennzeichnen.
DINNER_BREAD_TAGS: set[str] = {"brot", "beilage", "snack", "dessert", "dip"}

# Titel, bei denen das Gericht selbst ein Brot ist (Focaccia gibt es im
# Katalog als "main" - ohne diesen Titel-Check landete sie als Abendessen).
BREAD_TITLE_PREFIXES: tuple[str, ...] = (
    "focaccia", "brötchen", "broetchen", "baguette", "ciabatta",
    "laugenbrezel", "laugenstange",
)


def _is_dinner_bread(recipe: object) -> bool:
    """True, wenn das Rezept Brot/Beilage/Snack ist und nicht als Abendessen taugt.

    Dreifache Absicherung, weil die Datenlage uneinheitlich ist:
    recipe_role != 'main', passende Tags oder ein Brot-Titel. "Linsen-Dal mit
    Naan-Brot" bleibt erlaubt - dort ist das Brot Beilage, nicht das Gericht.
    """
    if str(getattr(recipe, "recipe_role", None) or "main").strip().lower() != "main":
        return True
    tags = {str(t).strip().lower() for t in (getattr(recipe, "tags", None) or [])}
    if tags & DINNER_BREAD_TAGS:
        return True
    basis = _title_basis(getattr(recipe, "title", "") or "")
    return basis.startswith(BREAD_TITLE_PREFIXES)


def _recipe_ingredient_names(recipe: object) -> list[str]:
    """Zutaten-Namen eines Rezepts, sofern geladen (sonst leere Liste).

    Test-Doubles ohne `ingredients` und nicht eager geladene ORM-Objekte
    (MissingGreenlet im Sync-Kontext) fallen still auf den Titel zurueck.
    """
    try:
        eintraege = getattr(recipe, "ingredients", None) or []
    except Exception:  # pragma: no cover - defensiv gegen Lazy-Load-Fehler
        return []
    namen: list[str] = []
    for eintrag in eintraege:
        if isinstance(eintrag, str):
            namen.append(eintrag.strip().lower())
            continue
        name = getattr(getattr(eintrag, "ingredient", None), "name", None)
        if not isinstance(name, str):
            name = getattr(eintrag, "name", None)
        if isinstance(name, str) and name.strip():
            namen.append(name.strip().lower())
    return namen


def _recipe_main_ingredient(recipe: object) -> Optional[str]:
    """Hauptzutat-Klasse (linsen/hackfleisch/fisch) oder None."""
    haystack = _title_basis(getattr(recipe, "title", "") or "") + " " + " ".join(
        _recipe_ingredient_names(recipe)
    )
    for klasse, keywords in MAIN_INGREDIENT_RULES:
        if any(kw in haystack for kw in keywords):
            return klasse
    return None


def _diversity_state(state: Optional[dict] = None) -> dict:
    """Zustand der Vielfalt-Regeln ueber den Monat (mutierbar, wird geteilt)."""
    if state is None:
        state = {}
    state.setdefault("family_last", {})
    state.setdefault("ingredient_last", {})
    state.setdefault("relaxations", 0)
    return state


def _diversity_relaxation_ok(
    recipe: object, datum: date, state: dict,
    check_family: bool = True, check_ingredient: bool = True,
) -> bool:
    """Prueft die Vielfalt-Regeln fuer einen Slot an `datum`."""
    if check_family:
        family = _recipe_family(recipe)
        letzte = state["family_last"].get(family)
        if letzte is not None and (datum - letzte).days < FAMILY_COOLDOWN_DAYS:
            return False
    if check_ingredient:
        zutat = _recipe_main_ingredient(recipe)
        letzte = state["ingredient_last"].get(zutat) if zutat else None
        if letzte is not None:
            letztes_datum, streak = letzte
            # Nur eine direkte Fortsetzung baut den Streak aus. Ein Reste-Tag
            # (gleiche Zutat am Folgetag) zaehlt mit, weil er denselben Topf
            # bedeutet - genau der Linsen-Fall aus dem Ticket.
            if (datum - letztes_datum).days == 1 and streak >= MAX_INGREDIENT_STREAK:
                return False
            if (datum - letztes_datum).days == 0 and streak > MAX_INGREDIENT_STREAK:
                return False
    return True


def _filter_diversity(
    recipes: list, datum: date, state: dict,
) -> tuple[list, int]:
    """Filtert einen Kandidaten-Pool nach den Vielfalt-Regeln.

    Gibt (Pool, Relaxationsstufe) zurueck. Stufen: 0 = beide Regeln,
    1 = Familien-Regel gelockert, 2 = Zutaten-Regel gelockert, 3 = beide
    gelockert. Nie leer: die letzte Stufe gibt den unveraenderten Pool zurueck
    - eine Vielfalt-Regel darf keinen Slot kosten.
    """
    if not recipes:
        return list(recipes), 0
    stufen = ((True, True), (False, True), (True, False), (False, False))
    for index, (check_family, check_ingredient) in enumerate(stufen):
        pool = [
            r for r in recipes
            if _diversity_relaxation_ok(
                r, datum, state,
                check_family=check_family, check_ingredient=check_ingredient,
            )
        ]
        if pool:
            return pool, index
    return list(recipes), len(stufen)


def _record_diversity(
    recipe: object, datum: date, state: dict, family: bool = True,
) -> None:
    """Schreibt ein eingeplantes Gericht in den Vielfalt-Zustand."""
    if family:
        state["family_last"][_recipe_family(recipe)] = datum
    zutat = _recipe_main_ingredient(recipe)
    if not zutat:
        return
    letzte = state["ingredient_last"].get(zutat)
    if letzte is not None and (datum - letzte[0]).days == 1:
        state["ingredient_last"][zutat] = (datum, letzte[1] + 1)
    else:
        state["ingredient_last"][zutat] = (datum, 1)


# ─── Markertyp für Plan-Konfiguration ────────────────────────────────────

def _median(werte: list[float]) -> float:
    """Median ohne Statistik-Bibliothek — deterministisch, gerade Anzahl: Mittel."""
    if not werte:
        return 0.0
    s = sorted(werte)
    m = len(s) // 2
    return s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2



def naehrwert_verengung(
    recipes: list,
    nutrition_map: dict,
    prefs: Optional[dict],
    schwelle: float = 0.8,
    mindest: int = 16,
) -> list:
    """NUT-020: Die Vorliebe verengt die Auswahl, sie sortiert sie nicht nur.

    Reines Sortieren war wirkungslos: Der Generator greift aus dem Tagespool
    ohnehin das erste passende Gericht, und Kuechen-Rotation, Diaetausgleich
    und Vielfalt schoben die Reihenfolge danach wieder durcheinander. Gemessen
    lagen „leicht" und „kraeftig" am Ende 10 kcal auseinander.

    Deshalb echte Grenzen, aber mit weiter Notausfahrt: reisst die Grenze die
    Auswahl unter `mindest`, wird sie auf das weite Perzentil zurueckgenommen,
    und wenn auch das nicht reicht, bleibt der Pool unveraendert. Eine
    Vorliebe darf nie den Plan kosten.
    """
    stufen = {
        feld: str((prefs or {}).get(feld) or "mittel").lower()
        for feld in ("calorie_level", "protein_level")
    }
    if not any(wert in ("wenig", "viel") for wert in stufen.values()):
        return recipes
    if not nutrition_map:
        return recipes

    bewertet = {
        r.id: nutrition_map[r.id]
        for r in recipes
        if r.id in nutrition_map
        and nutrition_map[r.id].get("coverage") is not None
        and float(nutrition_map[r.id]["coverage"]) >= schwelle
    }
    if len(bewertet) < mindest:
        return recipes

    def perzentil(feld: str, anteil: float) -> Optional[float]:
        werte = sorted(
            float(bewertet[rid][feld])
            for rid in bewertet
            if bewertet[rid].get(feld) is not None
        )
        if not werte:
            return None
        stelle = min(len(werte) - 1, max(0, int(round(anteil * (len(werte) - 1)))))
        return werte[stelle]

    def verenge(kandidaten: list, feld: str, richtung: str, anteil: float, weit: float) -> list:
        for grenze_anteil in (anteil, weit):
            grenze = perzentil(feld, grenze_anteil)
            if grenze is None:
                return kandidaten
            neu = []
            for r in kandidaten:
                daten = bewertet.get(r.id)
                if not daten or daten.get(feld) is None:
                    continue
                wert = float(daten[feld])
                if (wert <= grenze) if richtung == "wenig" else (wert >= grenze):
                    neu.append(r)
            if len(neu) >= mindest:
                return neu
        return kandidaten

    ergebnis = recipes
    # Kalorien: „leicht" nimmt die unteren 60 %, „kraeftig" die oberen 60 %.
    # Die weite Notausfahrt (90 % / 10 %) greift nur, wenn es sonst zu eng wird.
    if stufen["calorie_level"] == "wenig":
        ergebnis = verenge(ergebnis, "kcal_per_serving", "wenig", 0.6, 0.9)
    elif stufen["calorie_level"] == "viel":
        ergebnis = verenge(ergebnis, "kcal_per_serving", "viel", 0.4, 0.1)
    # Protein: „viel" die oberen 40 %, „wenig" die unteren 40 %. Der Abstand
    # zwischen den Perzentilen liegt im Katalog bei ueber 12 g je Portion.
    if stufen["protein_level"] == "viel":
        ergebnis = verenge(ergebnis, "protein_per_serving", "viel", 0.6, 0.4)
    elif stufen["protein_level"] == "wenig":
        ergebnis = verenge(ergebnis, "protein_per_serving", "wenig", 0.4, 0.75)

    # NUT-006: Die Vorliebe darf das Zeitbudget nicht aushungern. „viel
    # Protein" und „kraeftig" schneiden bevorzugt aufwendige Gerichte weg —
    # uebrig blieben so wenige schnelle Rezepte, dass Werktage auf langsame
    # ausweichen mussten (5-6 Ueberschreitungen je Plan). Deshalb schnelle
    # Rezepte ausserhalb der Grenze nachholen, bis der Vorrat reicht.
    schnell = [r for r in recipes if _recipe_minutes(r) <= 30 and r not in ergebnis]
    if len([r for r in ergebnis if _recipe_minutes(r) <= 30]) < 12:
        schnell.sort(key=_recipe_minutes)
        ergebnis = list(ergebnis) + schnell[: 12]

    return ergebnis


def vorliebe_rang_map(
    available: list,
    nutrition_map: dict,
    prefs: Optional[dict],
    schwelle: float = 0.8,
) -> dict:
    """F3/NUT-005: Rang 0..1 je Rezept — 1 passt am besten zur Vorliebe.

    Gewichtung, keine Auswahl: der Generator plant weiter aus dem ganzen
    Katalog, bevorzugt aber passende Gerichte. Rezepte unter der
    Abdeckungsschwelle und solche ohne Werte bekommen 0.5 — neutral, weder
    bevorzugt noch benachteiligt (NUT-003).
    """
    rang: dict = {}
    if not nutrition_map:
        return rang

    def _anteil(feld: str, richtung: str) -> dict:
        """Perzentil-Rang je Rezept für ein Feld."""
        werte = sorted(
            float(nutrition_map[r.id][feld])
            for r in available
            if nutrition_map.get(r.id)
            and nutrition_map[r.id].get(feld) is not None
            and float(nutrition_map[r.id].get("coverage") or 0) >= schwelle
        )
        if not werte:
            return {}
        n = len(werte)
        ergebnis = {}
        for r in available:
            daten = nutrition_map.get(r.id)
            if not daten or daten.get(feld) is None:
                continue
            if float(daten.get("coverage") or 0) < schwelle:
                continue
            wert = float(daten[feld])
            platz = sum(1 for x in werte if x < wert) / max(n - 1, 1)
            ergebnis[r.id] = platz if richtung == "viel" else 1.0 - platz
        return ergebnis

    for r in available:
        rang[r.id] = 0.5

    teile: list[dict] = []
    for feld, schluessel in (
        ("protein_per_serving", "protein_level"),
        ("kcal_per_serving", "calorie_level"),
    ):
        stufe = str((prefs or {}).get(schluessel) or "mittel").lower()
        if stufe not in ("wenig", "viel"):
            continue
        teil = _anteil(feld, stufe)
        if teil:
            teile.append(teil)

    if not teile:
        return {}
    for r in available:
        werte = [t[r.id] for t in teile if r.id in t]
        rang[r.id] = sum(werte) / len(werte) if werte else 0.5
    return rang


class GeneratorConfig:
    """Konfiguration für einen Generierungs-Durchlauf."""
    def __init__(
        self,
        household_id: UUID,
        month: int,
        year: int,
        member_ids: list[UUID],
        recipe_ids: list[UUID],
        cook_once_eat_twice_count: int = 2,
        cook_once_enabled: bool = True,          # Task 83: CookOnce steuerbar
        cook_once_count: Optional[int] = None,   # Task 83: N Rezepte/Woche erzwingen
        meals_per_week: int = 5,       # Anzahl Hauptgerichte (dinner)
        include_breakfast: bool = False,
        focus_tags: Optional[list[str]] = None,
        # Sprint D – Erweiterungen
        dietary_profile: Optional[dict] = None,      # Task 16
        members: Optional[list[dict]] = None,         # Task 17 + 21 (allergies, age)
        total_portions: float = 0.0,                  # Task 21
        # L-05: Bewertungen. "mag ich nicht" wird gemieden, "mag ich" bevorzugt.
        avoid_recipe_ids: Optional[list] = None,
        preferred_recipe_ids: Optional[list] = None,
        # F4: Favoriten (Lesezeichen). Eigene Gewichtung, damit ein Favorit
        # nicht mit "mag ich" gleichgesetzt wird.
        favorite_recipe_ids: Optional[list] = None,
        # 0 = reproduzierbar (Standard). >0 = neu gemischter Plan (Frontend
        # schickt beim manuellen "Neu generieren" reshuffle=true).
        variant_seed: int = 0,
    ):
        self.household_id = household_id
        self.month = month
        self.year = year
        self.member_ids = member_ids
        self.recipe_ids = recipe_ids
        self.cook_once_eat_twice_count = cook_once_eat_twice_count
        # Task 83: cook_once_count ist die neue, explizite Anzahl. Aus
        # Kompatibilitätsgründen fällt sie auf den alten Parameter zurück.
        self.cook_once_enabled = cook_once_enabled
        self.cook_once_count = (
            cook_once_count if cook_once_count is not None else cook_once_eat_twice_count
        )
        self.meals_per_week = meals_per_week
        self.include_breakfast = include_breakfast
        self.focus_tags = focus_tags or []
        self.dietary_profile = dietary_profile or {}
        self.members = members or []
        self.total_portions = total_portions
        self.avoid_recipe_ids = set(avoid_recipe_ids or [])
        self.preferred_recipe_ids = set(preferred_recipe_ids or [])
        self.favorite_recipe_ids = set(favorite_recipe_ids or [])
        self.variant_seed = int(variant_seed or 0)


def _favoriten_deckel(week_start, erster, letzter) -> int:
    """F4/BUG-3: 40 % der Tage dieser Woche, die im Monat liegen (abgerundet).

    Vorher stand im Aufrufer `round(meals_per_week * 0.4)` - also fest 2. In
    einer Teilwoche mit drei Tagen waren das 67 % statt 40 % (Testbefund:
    2 von 3 Gerichten in 13 von 14 Läufen). Bei ein bis zwei Tagen ergibt
    `int(0.4 * tage)` 0: dann gibt es keinen Favoriten-Bonus, statt den
    Deckel zu überschreiten.
    """
    tage = sum(
        1 for d in range(7) if erster <= week_start + timedelta(days=d) <= letzter
    )
    return int(tage * 0.4)


def weeks_in_month(month: int, year: int) -> int:
    """Anzahl der ISO-Wochen (Montag-basiert), die den Monat berühren.

    F-03: Vorher wurde einfach durch 7 geteilt. Der Plan begann damit am
    1. des Monats - ein Dienstag wurde als "Montag" ausgegeben, und Tage am
    Monatsende fielen ganz heraus. Jetzt beginnt jede Woche an einem Montag;
    Tage aus dem Vor- oder Folgemonat gehoeren zur jeweiligen Woche und
    werden im UI als solche markiert.
    """
    import calendar
    first = date(year, month, 1)
    last = date(year, month, calendar.monthrange(year, month)[1])
    start = first - timedelta(days=first.weekday())
    count = 0
    cursor = start
    while cursor <= last:
        count += 1
        cursor += timedelta(weeks=1)
    return count


# ─── Task 85 – Einkaufs-Segmentierung nach Einkaufstagen ───────────────────

_WEEKDAY_LABEL: dict[int, str] = {
    1: "Mo", 2: "Di", 3: "Mi", 4: "Do", 5: "Fr", 6: "Sa", 7: "So",
}


def _segment_slots_by_shopping_days(
    slots: list,
    shopping_days: Optional[list],
) -> list[tuple[Optional[str], list]]:
    """Teilt die Slots einer Woche anhand der Einkaufstage in Segmente.

    Jeder Einkaufstag beginnt ein neues Segment; das Segment deckt Slots bis
    zum Vortag des nächsten Einkaufstags. Beispiel [1, 4] → Mo–Mi und Do–So.

    Ohne (gültige) shopping_days wird genau ein Segment zurückgegeben, damit
    das bisherige Verhalten (eine Liste pro Woche) unverändert bleibt.
    """
    all_slots = list(slots)
    if not shopping_days:
        return [(None, all_slots)]

    days: list[int] = []
    for raw in shopping_days:
        try:
            day = int(raw)
        except (TypeError, ValueError):
            continue
        if 1 <= day <= 7 and day not in days:
            days.append(day)
    days.sort()
    if not days:
        return [(None, all_slots)]

    # B-11: Ein Einkauf pro Woche ergibt EINE Liste - nicht zwei.
    # Die Liste gilt ab dem Einkaufstag bis zum Vortag des naechsten Einkaufs
    # (also rollierend). Innerhalb einer Kalenderwoche ist das schlicht die
    # ganze Woche; die frueheren Segmente Mo-Fr/Sa-So waren ein Artefakt.
    if len(days) == 1:
        label = f"Einkauf {_WEEKDAY_LABEL[days[0]]}"
        return [(label, all_slots)]

    segments: list[tuple[Optional[str], list]] = []
    start = 1
    for boundary in days:
        end = boundary - 1
        if end >= start:
            label = f"Einkauf {_WEEKDAY_LABEL[start]} bis {_WEEKDAY_LABEL[end]}"
            segments.append((label, [s for s in all_slots if start <= s.day_of_week <= end]))
        start = boundary
    if start <= 7:
        label = f"Einkauf {_WEEKDAY_LABEL[start]} bis {_WEEKDAY_LABEL[7]}"
        segments.append((label, [s for s in all_slots if start <= s.day_of_week <= 7]))

    return segments or [(None, all_slots)]


# ─── Task 16 – Ess-Typ-Filter ──────────────────────────────────────────────

def _categorize_recipe_by_title(title: str) -> Optional[str]:
    """Bestimmt die Kategorie eines Rezepts anhand des Titels (Task 20)."""
    title_lower = title.lower()
    for category, keywords in RECIPE_CATEGORY_RULES.items():
        for kw in keywords:
            if kw.lower() in title_lower:
                return category
    return None


def _collect_diet_profiles(dietary_profile: dict) -> list[str]:
    """Sammelt alle Ernährungsweisen aus einem (evtl. verschachtelten) Profil.

    Unterstützt:
      - "diet_types": ["vegetarisch", ...]  (Frontend-Format)
      - "type": "vegetarisch"               (altes Format)
      - "preferences": "vegan" | ["vegan"]  (weiteres Format)
    Unbekannte Keys werden ignoriert, nie gecrasht.
    """
    profile = dietary_profile or {}
    if not isinstance(profile, dict):
        return []

    raw: list = []
    diet_types = profile.get("diet_types")
    if isinstance(diet_types, str):
        raw.append(diet_types)
    elif isinstance(diet_types, (list, tuple)):
        raw.extend(diet_types)

    single = profile.get("type")
    if isinstance(single, str):
        raw.append(single)

    prefs = profile.get("preferences")
    if isinstance(prefs, str):
        raw.append(prefs)
    elif isinstance(prefs, (list, tuple)):
        raw.extend(prefs)

    return [str(p).lower().strip() for p in raw if p]


TIME_BUDGET_MINUTES: dict[str, int] = {
    "under_15": 15,
    "15_30": 30,
    "30_45": 45,
    "over_45": 90,
}


def _recipe_minutes(recipe: object) -> int:
    """Gesamtzeit eines Rezepts in Minuten (prep + cook)."""
    prep = getattr(recipe, "prep_time_minutes", None) or 0
    cook = getattr(recipe, "cook_time_minutes", None) or 0
    return int(prep) + int(cook)


CUISINE_TAGS: set[str] = {
    "deutsch", "italienisch", "asiatisch", "orientalisch", "mexikanisch",
}


def _preferred_cuisines(dietary_profile: dict) -> list[str]:
    """B-04: Gewaehlte Kuechen in stabiler Reihenfolge."""
    raw = (dietary_profile or {}).get("preferred_cuisines") or []
    if isinstance(raw, str):
        raw = [raw]
    out: list[str] = []
    for c in raw:
        if isinstance(c, str):
            norm = c.strip().lower()
            if norm in CUISINE_TAGS and norm not in out:
                out.append(norm)
    return out


def _recipe_cuisines(recipe: object) -> set[str]:
    return {
        t.strip().lower() for t in (getattr(recipe, "tags", None) or [])
    } & CUISINE_TAGS


def _weekday_time_limit(dietary_profile: dict) -> int | None:
    """Max. Minuten fuer Werktagsgerichte aus dem Profil (None = kein Limit)."""
    budget = (dietary_profile or {}).get("time_budget")
    if isinstance(budget, str) and budget in TIME_BUDGET_MINUTES:
        return TIME_BUDGET_MINUTES[budget]
    return None


def _filter_by_diet(recipes: list[Recipe], dietary_profile: dict) -> list[Recipe]:
    """Task 16: Filtere Rezepte basierend auf der Ernährungsweise des Haushalts.

    dietary_profile kann "diet_types" (Liste), "type" (String) oder
    "preferences" enthalten. Strengstes Profil gewinnt:
    vegan > vegetarisch/veggie > vollkost.
    Tags in recipes: fleisch, fisch, vegetarisch, vegan, veggie
    """
    profiles = set(_collect_diet_profiles(dietary_profile))

    # Die Auswahl im Onboarding ist eine ERLAUBNIS-Liste, keine Schnittmenge:
    # {fleisch, fisch, vegetarisch} heisst "wir essen alles", nicht "nur das,
    # was alle drei erfuellen" (das waere vegetarisch und wuerde Fleisch und
    # Fisch faelschlich ausschliessen).
    # Nur eine ausdruecklich eingeschraenkte Wahl schraenkt ein:
    #   vegan allein            -> vegan
    #   vegetarisch/veggie ohne fleisch+fisch -> vegetarisch
    #   alles andere (inkl. fleisch/fisch dabei) -> vollkost
    # "type" ist eine ausdrueckliche Einschraenkung (aelteres Format), keine
    # Erlaubnis-Liste. Sie hat Vorrang: type=vegan heisst vegan, auch wenn
    # "vegetarisch" in diet_types steht.
    explicit = (dietary_profile or {}).get("type")
    if isinstance(explicit, str) and explicit.strip().lower() in {
        "vegan", "vegetarisch", "veggie"
    }:
        norm = explicit.strip().lower()
        profile = "vegan" if norm == "vegan" else "vegetarisch"
    elif profiles & {"fleisch", "fisch", "omnivor", "mischkost"}:
        profile = "vollkost"
    elif profiles & {"vegetarisch", "veggie"}:
        profile = "vegetarisch"
    elif "vegan" in profiles:
        profile = "vegan"
    else:
        profile = "vollkost"

    if profile == "vollkost":
        return recipes

    filtered: list[Recipe] = []
    for r in recipes:
        tags = [t.lower().strip() for t in (r.tags or [])]
        if profile == "vegan":
            # Vegan: kein Fleisch, kein Fisch, keine Milch, keine Eier
            if "fleisch" in tags or "fisch" in tags or "milch" in tags or "eier" in tags:
                continue
        elif profile == "vegetarisch":
            # Vegetarisch: kein Fleisch, kein Fisch
            if "fleisch" in tags or "fisch" in tags:
                continue
        filtered.append(r)
    return filtered


# ─── Saison-Filter ─────────────────────────────────────────────────────────

SEASON_BY_MONTH: dict[int, str] = {
    3: "frühling", 4: "frühling", 5: "frühling",
    6: "sommer", 7: "sommer", 8: "sommer",
    9: "herbst", 10: "herbst", 11: "herbst",
    12: "winter", 1: "winter", 2: "winter",
}

SEASON_TAGS: set[str] = {
    "frühling", "fruehling", "sommer", "herbst", "winter", "saisonal",
}


def _season_for_month(month: int) -> str:
    return SEASON_BY_MONTH[month]


def _filter_by_season(recipes: list[Recipe], month: int) -> list[Recipe]:
    """Filtert Rezepte nach Saison-Tags passend zum Zielmonat.

    - Rezept ohne Saison-Tag: immer erlaubt.
    - Rezept nur mit Tag "saisonal": immer erlaubt.
    - Rezept mit Saison-Tag(en): nur erlaubt, wenn der Zielmonat dabei ist.
    """
    target = _season_for_month(month)
    allowed: list[Recipe] = []
    for r in recipes:
        tags = {t.lower().strip() for t in (r.tags or [])}
        season_tags = tags & SEASON_TAGS
        if not season_tags:
            allowed.append(r)
            continue
        explicit = season_tags - {"saisonal"}
        if not explicit:
            # Nur "saisonal" -> ganzjährig erlaubt
            allowed.append(r)
            continue
        if target in explicit:
            allowed.append(r)
    return allowed


# ─── Task 17 – Allergen-Prüfung ────────────────────────────────────────────

def _build_ingredient_index(
    recipes: list[Recipe],
) -> tuple[dict[UUID, str], dict[UUID, list[UUID]], dict[UUID, str]]:
    """Baut Indizes über recipe → ingredients und ingredient → name.

    Returns:
        (ingredient_id -> name, recipe_id -> [ingredient_ids], ingredient_id -> category)
    """
    ing_id_to_name: dict[UUID, str] = {}
    ing_id_to_cat: dict[UUID, str] = {}
    recipe_ing_ids: dict[UUID, list[UUID]] = {}

    for r in recipes:
        r_ing_ids: list[UUID] = []
        for ri in (r.ingredients or []):
            ing_id = ri.ingredient_id
            r_ing_ids.append(ing_id)
            if ing_id not in ing_id_to_name and ri.ingredient:
                ing_id_to_name[ing_id] = ri.ingredient.name
                ing_id_to_cat[ing_id] = ri.ingredient.category
        recipe_ing_ids[r.id] = r_ing_ids

    return ing_id_to_name, recipe_ing_ids, ing_id_to_cat


def _norm_allergen(value: str) -> str:
    """Normalisiert Allergen-/Zutatenbegriffe für den Vergleich.

    Umlaute werden aufgelöst, damit „nüsse" (Nutzereingabe) und „nuesse"
    (Tag-Schreibweise im Katalog) zusammenfinden. Ohne diese Normalisierung
    lief der Filter ins Leere: „nüsse" war kein Schlüssel in ALLERGEN_MAP,
    also wurde gar nicht gefiltert.
    """
    table = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
    text = (value or "").lower().strip().translate(table)
    # Doppelbuchstaben zusammenziehen: „nuesse" -> „nuse", „erdnuss" -> „erdnus".
    # Sonst trifft die Schreibweise mit Umlaut („nüsse") nie den Stamm („nuss").
    return re.sub(r"(.)\1+", r"\1", text)


# Synonyme, die Nutzer tippen, aber nicht Schlüssel der Tabelle sind.
ALLERGEN_ALIASES: dict[str, str] = {
    "nuss": "nuesse",
    "nuesse": "nuesse",
    "nuts": "nuesse",
    "schalenfruechte": "nuesse",
    "milch": "laktose",
    "dairy": "laktose",
    "eier": "ei",
    "egg": "ei",
}


def _ingredient_matches(ing_norm: str, keywords: set[str]) -> bool:
    """True, wenn eine Zutat zu einem Allergen-Keyword passt.

    Kurze Keywords („ei") nur als ganzes Wort, längere auch als Teilstring
    („mandeln" trifft „mandeln (gemahlen)").
    """
    if not ing_norm:
        return False
    if ing_norm in keywords:
        return True
    tokens = set(re.split(r"[^a-z0-9]+", ing_norm))
    for kw in keywords:
        if not kw:
            continue
        if len(kw) <= 3:
            if kw in tokens:
                return True
        elif kw in ing_norm:
            return True
    # Zusammengesetzte Zutaten: „Erdnussöl" beginnt mit dem Stamm „erdnus",
    # „Haselnussmus" mit „haselnus" — Präfix-Treffer, kein „genus"-Fehlalarm.
    for tok in tokens:
        for kw in keywords:
            if len(kw) >= 4 and tok.startswith(kw):
                return True
    return False


def _allergen_index() -> tuple[dict[str, list[str]], dict[str, str]]:
    """Normalisierte Fassung von ALLERGEN_MAP und ALLERGEN_ALIASES.

    Beide Tabellen sind in Klarschrift gepflegt; der Vergleich läuft über die
    normalisierten Schlüssel („Nüsse" -> „nues").
    """
    index = {_norm_allergen(k): v for k, v in ALLERGEN_MAP.items()}
    aliases = {_norm_allergen(k): _norm_allergen(v) for k, v in ALLERGEN_ALIASES.items()}
    return index, aliases


def _resolve_allergen(allergy: str) -> str:
    index, aliases = _allergen_index()
    key = _norm_allergen(allergy)
    return aliases.get(key, key)


def _build_allergen_set(member_allergies: list[str]) -> set[str]:
    """Baut ein Set von Allergen-Keywords (normalisiert), die Zutaten triggern.

    F-06: Nutzt die 14 EU-Hauptallergene aus app/core/allergens.py. Vorher lief
    hier die alte 7er-Tabelle - Schluessel wie 'erdnuss', 'sellerie', 'senf',
    'sesam', 'sulfite', 'lupinen', 'weichtiere' und 'krebstiere' fielen still
    durch und filterten gar nichts.
    """
    if not member_allergies:
        return set()

    from app.core.allergens import ist_bekannt as _ist_bekannt
    from app.core.allergens import schluesselwoerter as _woerter

    allergen_set: set[str] = set()
    for allergy in member_allergies:
        worte = _woerter(allergy)
        if not worte:
            # Altbestand und Unbekanntes zusaetzlich ueber die alte Tabelle
            # aufloesen, damit bestehende Profile nicht ungefiltert bleiben.
            if _ist_bekannt(allergy):
                continue
            index, _ = _allergen_index()
            worte = tuple(index.get(_resolve_allergen(allergy), []))
            if not worte:
                import logging
                logging.getLogger(__name__).warning(
                    "Unbekanntes Allergen ohne Filterwirkung: %r", allergy
                )
        for name in worte:
            allergen_set.add(_norm_allergen(name))
    return allergen_set


def _build_allergen_tags(member_allergies: list[str]) -> set[str]:
    """Baut das Set der Rezept-Tags, die als Allergen gelten (z. B. „nuesse")."""
    if not member_allergies:
        return set()
    index, _ = _allergen_index()
    tags: set[str] = set()
    for allergy in member_allergies:
        key = _resolve_allergen(allergy)
        if key in index:
            tags.add(key)
    return tags


def _plain_norm(value: str) -> str:
    """Kleinschreibung + Umlaute aufgeloest, ohne Buchstaben-Kollaps.

    ``_norm_allergen`` zieht Doppelbuchstaben zusammen (fuer den
    Zutatenvergleich noetig); fuer Schluessel-Lookups („nuesse") waere das
    fatal, deshalb diese separate Normalisierung.
    """
    table = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
    return (value or "").strip().lower().translate(table).replace(" ", "_")


# Schreibweisen, die weder in ALLERGENE noch in ALIASE stehen.
ALLERGEN_NAMEN_ALIASE: dict[str, str] = {
    "nuss": "schalenfruechte",
    "nuts": "schalenfruechte",
    "dairy": "milch",
    "eier": "ei",
    "egg": "ei",
}


def _build_allergen_keys(member_allergies: list[str]) -> set[str]:
    """SPR-002a: Kanonische Allergen-Schluessel der Profil-Allergien.

    Alles laeuft ueber ``app.core.allergens.kanonisch`` - damit treffen alte
    Profil-Eingaben („laktose", „nuesse") und das strukturierte Rezeptfeld
    („milch", „schalenfruechte") denselben Schluessel.
    """
    keys: set[str] = set()
    for allergy in member_allergies or []:
        norm = _plain_norm(str(allergy))
        if not norm:
            continue
        key = allergen_kanonisch(ALLERGEN_NAMEN_ALIASE.get(norm, norm))
        if key:
            keys.add(key)
    return keys


def _recipe_allergen_keys(recipe: object) -> set[str] | None:
    """Allergen-Schluessel eines Rezepts, primaehr aus ``r.allergens``.

    Rueckgabe ``None`` heisst „kein Befund": das Rezept hat weder ein
    gefuelltes ``allergens``-Feld noch einen Allergen-Tag. Nur dann darf die
    Tag-Ebene als Hinweis gelten; ein leeres Array ist *keine* Freigabe,
    sondern unbekannt (Zutaten-Heuristik entscheidet weiter).
    """
    raw = getattr(recipe, "allergens", None)
    if raw:
        keys = {allergen_kanonisch(_plain_norm(str(a))) for a in raw if a}
        keys.discard("")
        if keys:
            return keys

    # Fallback nur fuer Rezepte ohne strukturierten Befund.
    tags = getattr(recipe, "tags", None) or []
    hints: set[str] = set()
    for tag in tags:
        hinweis = TAG_HINWEISE.get(_plain_norm(str(tag)))
        if hinweis:
            hints.add(allergen_kanonisch(hinweis))
    return hints or None


def _build_allergen_categories(member_allergies: list[str]) -> set[str]:
    """Baut ein Set von ingredient.category-Werten (normalisiert), die Allergene triggern."""
    category_map: dict[str, set[str]] = {
        "laktose": {"milchprodukte & eier", "dairy"},
        "fisch": {"fisch", "fish"},
    }
    cats: set[str] = set()
    for allergy in member_allergies:
        key = _resolve_allergen(allergy)
        if key in category_map:
            cats.update(category_map[key])
    return cats


def _filter_by_allergens(
    recipes: list[Recipe],
    member_allergies: list[str],
    ing_id_to_name: dict[UUID, str],
    ing_id_to_cat: dict[UUID, str],
    recipe_ing_ids: dict[UUID, list[UUID]],
) -> list[Recipe]:
    """Task 17 / SPR-002a: Entferne Rezepte, die ein Allergen enthalten.

    Reihenfolge der Pruefung:
    1. ``r.allergens`` - strukturierter Befund, kanonisch verglichen.
    2. Allergen-Tags (``TAG_HINWEISE``) - nur Fallback fuer Rezepte OHNE
       Befund, sonst wuerde ein leeres Array als Freigabe wirken.
    3. Zutaten-Heuristik - dritte Stufe, laeuft fuer jedes Rezept. Sie ist
       der einzige Schutz fuer Rezepte mit leerem ``allergens``-Array, deren
       Zutaten trotzdem ein Allergen enthalten.
    """
    if not member_allergies:
        return recipes

    allergen_names = _build_allergen_set(member_allergies)
    allergen_keys = _build_allergen_keys(member_allergies)
    allergen_cats = _build_allergen_categories(member_allergies)

    filtered: list[Recipe] = []
    for r in recipes:
        # 1./2. Strukturierter Befund, bei fehlendem Befund Tag-Hinweise.
        recipe_keys = _recipe_allergen_keys(r)
        if recipe_keys and recipe_keys & allergen_keys:
            continue

        # 3. Zutaten-Ebene: faengt Rezepte, die (noch) nicht befundet sind.
        has_allergen = False
        for ing_id in recipe_ing_ids.get(r.id, []):
            ing_name = _norm_allergen(ing_id_to_name.get(ing_id, ""))
            ing_cat = _norm_allergen(ing_id_to_cat.get(ing_id, ""))
            if _ingredient_matches(ing_name, allergen_names):
                has_allergen = True
                break
            if ing_cat in allergen_cats:
                has_allergen = True
                break
        if not has_allergen:
            filtered.append(r)
    return filtered


def _parse_dislikes(dietary_profile: dict) -> set[str]:
    """Liest Abneigungen aus dem Profil und normalisiert sie.

    Frontend liefert `disliked_ingredients` als kommaseparierten String
    (z.B. "Pilze, Rosenkohl"). Listen und Strings werden beide akzeptiert.
    Rückgabe: Set aus kleingeschriebenen, getrimmten Begriffen.
    """
    profile = dietary_profile or {}
    if not isinstance(profile, dict):
        return set()
    raw = profile.get("disliked_ingredients")
    if raw is None:
        raw = profile.get("dislikes")
    if isinstance(raw, str):
        parts = raw.replace("\n", ",").split(",")
    elif isinstance(raw, (list, tuple)):
        parts = list(raw)
    else:
        return set()
    return {str(p).strip().lower() for p in parts if str(p).strip()}


def _filter_by_dislikes(
    recipes: list[Recipe],
    disliked: set[str],
    ing_id_to_name: dict[UUID, str],
    recipe_ing_ids: dict[UUID, list[UUID]],
    min_pool: int = 20,
) -> list[Recipe]:
    """Abneigungen = WEICHE Regel: bevorzugt meiden, aber nicht blockieren.

    - Rezepte ohne Abneigung bleiben immer im Pool.
    - Rezepte mit Abneigung werden nur dann ausgeschlossen, wenn danach
      noch genug Auswahl übrig bleibt (>= min_pool). Sonst bleiben sie
      als Fallback drin — der Plan darf nicht an Geschmack scheitern.
    """
    if not disliked:
        return recipes

    # Keywords defensiv normalisieren: Aufrufer soll _parse_dislikes nutzen,
    # aber ein roher String/Set (z.B. {"PILZE"}) darf den Filter nicht aushebeln.
    disliked = {str(k).strip().lower() for k in disliked if str(k).strip()}
    if not disliked:
        return recipes

    clean: list[Recipe] = []
    disliked_hits: list[Recipe] = []
    for r in recipes:
        hit = False
        for ing_id in recipe_ing_ids.get(r.id, []):
            ing_name = (ing_id_to_name.get(ing_id, "") or "").strip().lower()
            if not ing_name:
                continue
            if _ingredient_matches(ing_name, disliked):
                hit = True
                break
        if hit:
            disliked_hits.append(r)
        else:
            clean.append(r)

    if len(clean) >= min_pool:
        return clean
    # Zu kleiner Pool → Abneigungen als Präferenz behandeln, nicht als Sperre.
    return recipes


# ─── Task 19 – Abwechslungs-Rad ────────────────────────────────────────────

async def _get_recent_recipe_ids(
    household_id: UUID,
    month: int,
    year: int,
    db: AsyncSession,
) -> set[UUID]:
    """Hole Rezept-IDs der letzten 4 Wochen (vorherige Monatspläne).

    Prüft bis zu 4 bestehende MonthlyPlans auf recipe_ids in deren MealSlots.
    """
    from sqlalchemy import select as sa_select

    stmt = (
        sa_select(MonthlyPlan)
        .where(MonthlyPlan.household_id == household_id)
        .options(selectinload(MonthlyPlan.weekly_plans).selectinload(WeeklyPlan.meal_slots))
        .order_by(MonthlyPlan.year.desc(), MonthlyPlan.month.desc())
        .limit(4)
    )
    result = await db.execute(stmt)
    existing_plans = list(result.scalars().all())

    recent: set[UUID] = set()
    for plan in existing_plans:
        # Überspringe den gleichen Monat (wird gerade generiert)
        if plan.year == year and plan.month == month:
            continue
        for wp in (plan.weekly_plans or []):
            for slot in (wp.meal_slots or []):
                recent.add(slot.recipe_id)

    return recent


def _favoriten_trotz_abwechslungsrad(
    filtered: list[Recipe],
    safety_pool: list[Recipe],
    favorite_ids: set[UUID],
) -> list[Recipe]:
    """F4: Favoriten sind eine ausdrueckliche Wahl und bleiben im Pool.

    Das Abwechslungs-Rad (`_filter_recent_recipes`) nimmt alle Rezepte heraus,
    die in den letzten vier Monatsplaenen standen. Fuer Favoriten ist das
    falsch: ein Gericht, das im Vormonat auf dem Plan stand, fehlte dadurch
    einen ganzen Monat (Nutzerbefund 23.12.: zwei Favoriten aus dem
    Dezember-Plan kamen im Januar nie vor). Die Vielfalt sichern hier schon der
    Wochen- und Monatsdeckel (max. 2 pro Woche, max. 2 pro Monat).

    Zurueckgeholt wird nur aus `safety_pool` - also nach Ernaehrungsprofil,
    Allergenen und Saison. Ein Favorit, der nicht zum Profil passt, bleibt
    draussen.
    """
    if not favorite_ids:
        return filtered
    vorhanden = {r.id for r in filtered}
    zurueck = [
        r
        for r in safety_pool
        if r.id in favorite_ids and r.id not in vorhanden
    ]
    if not zurueck:
        return filtered
    return filtered + zurueck


def _filter_recent_recipes(
    recipes: list[Recipe],
    recent_ids: set[UUID],
) -> list[Recipe]:
    """Task 19: Entferne Rezepte, die in den letzten 4 Wochen verwendet wurden.

    Nur wenn < 20 Rezepte übrig: erlaube Wiederholung.
    """
    filtered = [r for r in recipes if r.id not in recent_ids]
    if len(filtered) >= 20:
        return filtered
    # Nicht genug Rezepte → Wiederholung erlauben
    return recipes


# ─── Task 21 – Portions-Faktor ────────────────────────────────────────────

def calculate_total_portions(members: list[dict]) -> float:
    """Task 21: Berechne Gesamt-Portionsfaktor.

    Bevorzugt einen gespeicherten Faktor aus Member.dietary_goals["portion_factor"];
    fällt sonst auf die Altersschätzung zurück:
    Alter < 4 → 0.3, 4-7 → 0.5, 8-12 → 0.7, 13+ → 1.0
    """
    total = 0.0
    for m in members:
        goals = m.get("dietary_goals") or {}
        stored = goals.get("portion_factor") if isinstance(goals, dict) else None
        if isinstance(stored, (int, float)) and not isinstance(stored, bool) and stored >= 0:
            total += float(stored)
            continue
        age = m.get("age")
        if age is None:
            total += 1.0  # Default-Erwachsener
        elif age < 4:
            total += 0.3
        elif 4 <= age <= 7:
            total += 0.5
        elif 8 <= age <= 12:
            total += 0.7
        else:
            total += 1.0
    return total


# ─── Task 20 – Balanceregel + Rezept-Auswahl ──────────────────────────────

def _pick_balanced_recipe(
    available: list[Recipe],
    used_ids: set[UUID],
    category_counter: dict[str, int],
    ignore_category_limit: bool = False,
) -> Optional[Recipe]:
    """Wählt ein Rezept unter Beachtung der Balanceregel (Task 20).

    Max 2x Nudeln, max 2x Reis, max 2x Kartoffeln, max 2x Suppe pro Woche.

    ignore_category_limit: Fuer eine gewaehlte Kueche, die sonst gar nicht
    vorkaeme. Italienisch ist fast immer Pasta - das Nudel-Limit blockte die
    Kueche komplett, bevor die Rotation ueberhaupt greifen konnte (B-04).
    """
    for r in available:
        if r.id in used_ids:
            continue
        if ignore_category_limit:
            return r
        cat = _categorize_recipe_by_title(r.title)
        if cat and category_counter.get(cat, 0) >= MAX_PER_CATEGORY.get(cat, 2):
            continue  # Kategorie-Limit erreicht
        return r
    # Fallback: erstes verfügbares (auch wenn Limit überschritten)
    for r in available:
        if r.id not in used_ids:
            return r
    return None


# ─── Wochenplan-Generierung (mit Balance) ─────────────────────────────────

def generate_weekly_plan_skeleton(
    week_number: int,
    start_date: date,
    recipe_ids: list[UUID],
    cook_once_recipe_ids: Optional[list[UUID]] = None,
) -> dict:
    """Erzeugt ein Wochenplan-Gerüst (Slots ohne DB-Persistenz).

    Rückgabe: { "week_number": int, "start_date": date, "meal_slots": [...] }
    """
    cook_once = cook_once_recipe_ids or []
    used_recipes = set()
    slots = []

    cook_once_days: list[tuple[int, UUID]] = []

    for day in range(1, 8):  # 1=Monday .. 7=Sunday
        dinner_id = _pick_recipe(recipe_ids, used_recipes)
        used_recipes.add(dinner_id)

        slot = {
            "day_of_week": day,
            "date": start_date + timedelta(days=day - 1),
            "meal_type": "dinner",
            "recipe_id": dinner_id,
            "servings_multiplier": 1.0,
            "is_repeat": False,
        }
        slots.append(slot)
        if dinner_id in cook_once:
            cook_once_days.append((day, dinner_id))

    # CookOnce-EatTwice: am Folgetag werden die Reste gegessen - der regulaere
    # Slot dort entfaellt. Reste sind am naechsten Tag noch gut; zwei Tage
    # spaeter ist die Mahlzeit fuer eine Familie nicht mehr attraktiv. Frueher
    # wurde der Repeat-Slot zusaetzlich angehaengt, wodurch ein Tag zwei
    # Abendessen hatte.
    by_day = {s["day_of_week"]: s for s in slots}
    cook_once_day_numbers = {d for d, _ in cook_once_days}
    belegt = set(cook_once_day_numbers)
    for day, dinner_id in cook_once_days:
        repeat_day = day + 1
        # Ist der Folgetag selbst ein Kochtag (oder schon ein Reste-Tag), auf
        # den naechsten freien Tag ausweichen - zwei Kochtage hintereinander
        # sind ohnehin unsinnig.
        while repeat_day <= 7 and repeat_day in belegt:
            repeat_day += 1
        if repeat_day <= 7:
            by_day[repeat_day] = {
                "day_of_week": repeat_day,
                "date": start_date + timedelta(days=repeat_day - 1),
                "meal_type": "dinner",
                "recipe_id": dinner_id,
                "servings_multiplier": 1.0,
                "is_repeat": True,
            }
            belegt.add(repeat_day)
    slots = [by_day[d] for d in sorted(by_day)]

    return {
        "week_number": week_number,
        "start_date": start_date,
        "meal_slots": slots,
    }


def _pick_recipe(available: list[UUID], used: set[UUID]) -> UUID:
    """Wählt ein Rezept aus (einfachster Algorithmus: erstes unbenutztes)."""
    for rid in available:
        if rid not in used:
            return rid
    return available[0]


def _week_seed(week_number: int, start_date: date, variant: int = 0) -> int:
    """Seed pro Woche (Monat + Jahr fließen ein, `variant` mischt neu).

    `variant=0` ist der reproduzierbare Standard: gleicher Monat + gleiche
    Config ergibt denselben Plan (Tests, idempotenter Upsert). Beim manuellen
    "Neu generieren" schickt das Frontend `reshuffle=true`, das Backend wuerfelt
    eine Variante aus - dann kommt ein anderer, aber wieder in sich stabiler
    Plan heraus.
    """
    return week_number * 100003 + start_date.month * 101 + start_date.year + variant * 7919


def _shuffle_for_week(
    available: list[Recipe],
    week_number: int,
    start_date: date,
    previous_week_ids: Optional[set[UUID]] = None,
    month_used_ids: Optional[set[UUID]] = None,
    variant: int = 0,
) -> list[Recipe]:
    """Deterministisch gemischte Rezeptliste; bereits verwendete nach hinten.

    Gleicher Monat + gleiche Config ergibt immer dieselbe Reihenfolge
    (reproduzierbarer Upsert), verschiedene Wochen unterscheiden sich.

    S-02: `month_used_ids` sind Rezepte, die im laufenden Monatsplan schon
    vorkamen. Sie stehen ganz hinten - so wiederholt sich ein Gericht nicht
    (Befund: Sauerbraten 5x, Linsen-Bolognese 4x im Dezember).
    """
    if not available:
        return []
    rng = random.Random(_week_seed(week_number, start_date, variant))
    # Stabile Basis-Reihenfolge: DB-Query-Reihenfolge ist nicht garantiert.
    # Nur so ist "gleicher Monat + Config => gleicher Plan" reproduzierbar.
    ordered = sorted(available, key=lambda r: str(r.id))
    shuffled = rng.sample(ordered, len(ordered))
    monat = month_used_ids or set()
    vorwoche = previous_week_ids or set()
    if monat or vorwoche:
        # Sanfte Strafe, stabil sortiert: im Monat schon benutzt zuletzt,
        # davor die Vorwoche, zuerst alles Unbenutzte.
        shuffled.sort(key=lambda r: (r.id in monat, r.id in vorwoche))
    return shuffled


def _portion_multiplier(recipe: Recipe, total_portions: float) -> float:
    """Multiplier = total_portions / recipe.servings, Fallback 1.0."""
    servings = getattr(recipe, "servings", None)
    if total_portions and total_portions > 0 and servings and servings > 0:
        return total_portions / servings
    return 1.0


def _select_cook_once_for_week(
    cook_once_ids: list[UUID],
    week_number: int,
    start_date: date,
    count: int,
    schon_verwendet: Optional[set[UUID]] = None,
    einsaetze: Optional[dict] = None,
    variant: int = 0,
    bevorzugt: Optional[set[UUID]] = None,
    zuletzt: Optional[set[UUID]] = None,
) -> list[UUID]:
    """Task 83 / S-02: Wählt N Cook-once-Rezepte deterministisch pro Woche.

    Seed-basiert und pro Woche rotierend, damit nicht immer dieselben Rezepte
    erscheinen.

    S-02b: `schon_verwendet` enthaelt die Cook-Once-Rezepte der Vorwochen im
    selben Monatsplan. Sie werden gemieden, damit sich ein Gericht nicht
    Woche fuer Woche wiederholt (Befund: Wuerstchen-Eintopf in allen fuenf
    Dezember-Wochen).

    S-02c: Reicht der unverbrauchte Vorrat nicht (typisch fuer vegetarische
    Haushalte mit kleinerem Cook-Once-Pool), wird nicht blind der ganze Pool
    freigegeben - sonst kamen einzelne Gerichte doppelt. Stattdessen zuerst
    die am seltensten eingeplanten Rezepte (`einsaetze`).
    """
    if not cook_once_ids or count <= 0:
        return []
    verwendet = schon_verwendet or set()
    unbenutzt = [r for r in cook_once_ids if r not in verwendet]
    if len(unbenutzt) >= count:
        pool = unbenutzt
    else:
        # Vorrat fast aufgebraucht: ALLE unbenutzten zuerst, danach nur so
        # viele Wiederholungen wie noetig - und dabei die am seltensten
        # eingeplanten. Vorher fiel hier der komplette Pool zurueck, dadurch
        # standen in jeder Woche dieselben zwei Gerichte im Plan (Befund
        # 01.12.2026: Wuerstchen-Eintopf an jedem Mi+Do im Dezember).
        # Gleichstand nach Wochen-Seed aufloesen, nicht nach UUID: sonst
        # standen zwei gleich oft genutzte Gerichte Woche fuer Woche in
        # derselben Reihenfolge (Befund BUG-4).
        streuung = random.Random(_week_seed(week_number, start_date, variant) + 313)
        rang = {
            rid: i for i, rid in enumerate(
                streuung.sample(cook_once_ids, len(cook_once_ids))
            )
        }
        wiederholung = sorted(
            [r for r in cook_once_ids if r in verwendet],
            key=lambda r: ((einsaetze or {}).get(r, 0), rang[r]),
        )
        # BUG-4: nicht auf genau count kuerzen — sonst bleibt nach dem
        # Vorwochen-Filter nichts uebrig und dasselbe Gericht kam zweimal.
        pool = unbenutzt + wiederholung
    # BUG-4: Das Gericht der Vorwoche meiden, solange Alternativen bleiben.
    # Bei zwei Kandidaten und fuenf Wochen ist eine Wiederholung unvermeidlich
    # — zwei Wochen hintereinander muss sie aber nicht sein.
    ohne_letzte = [r for r in pool if r not in (zuletzt or set())]
    if len(ohne_letzte) >= min(count, len(pool)) and ohne_letzte:
        pool = ohne_letzte

    rng = random.Random(_week_seed(week_number, start_date, variant) + 9173)
    k = min(count, len(pool))
    if einsaetze and len(pool) > k:
        # Aus den am seltensten eingeplanten Kandidaten ziehen - so kommt kein
        # Gericht doppelt, solange es Alternativen gibt.
        # F4-Fix (23.12.): Der Gleichstand wurde nach `str(id)` aufgeloest und
        # dann auf die k*2 kleinsten gekuerzt. Damit kamen nur die Rezepte mit
        # den kleinsten UUIDs je in die Auswahl - bei 31 vegetarischen
        # Kochtag-Rezepten und 10 Plaetzen im Monat wurden zwei Favoriten nie
        # eingeplant, egal wie oft man neu generierte. Jetzt entscheidet der
        # Wochen-Seed ueber den Gleichstand, "am seltensten" bleibt erhalten.
        mischen = random.Random(_week_seed(week_number, start_date, variant) + 4711)
        gemischt = mischen.sample(pool, len(pool))
        # BUG-4: Erst die Rezepte im Werktagsbudget, dann die am seltensten
        # eingeplanten. Ohne diese Stufe dominierte der einzige schnelle
        # Eintopf jeden Montag, obwohl der Vorrat 30 Gerichte hergibt.
        bevorzugt = bevorzugt or set()
        pool = sorted(
            gemischt,
            key=lambda r: (r not in bevorzugt, einsaetze.get(r, 0)),
        )
        # BUG-4: Reicht die seltenste Stufe fuer die Auswahl, nur aus ihr
        # ziehen. Sonst wurde zwischen gleich seltenen und haeufigeren
        # gewuerfelt, und ein Gericht kam zweimal hintereinander.
        seltenste = einsaetze.get(pool[0], 0)
        stufe = [r for r in pool if einsaetze.get(r, 0) == seltenste]
        if len(stufe) >= k:
            pool = stufe
        else:
            pool = pool[: max(k * 2, k)]
    return rng.sample(pool, k)


def _diversity_cook_once_ok(recipe: object, datum: date, state: dict) -> bool:
    """Vielfalt-Pruefung fuer Kochtage: sie belegen zwei Tage (Kochtag + Reste).

    Ohne die zweite Pruefung entsteht aus "gestern Fisch + heute Fisch-Kochtag"
    eine Dreier-Kette, weil der Reste-Tag am Folgetag dieselbe Hauptzutat hat.
    """
    if not _diversity_relaxation_ok(recipe, datum, state):
        return False
    simuliert = {
        "family_last": dict(state.get("family_last") or {}),
        "ingredient_last": dict(state.get("ingredient_last") or {}),
    }
    _record_diversity(recipe, datum, simuliert)
    # Am Reste-Tag ist dieselbe Familie per Design erlaubt (dasselbe Gericht);
    # dort zaehlt nur die Hauptzutat.
    return _diversity_relaxation_ok(
        recipe, datum + timedelta(days=1), simuliert, check_family=False
    )


def _diversify_cook_once_days(
    forced_days: dict[int, UUID],
    co_pool: list[UUID],
    recipe_map: dict[UUID, Recipe],
    start_date: date,
    state: dict,
) -> dict[int, UUID]:
    """SPR-038: Ersetzt Kochtag-Rezepte, die eine Vielfalt-Regel brechen.

    Kochtage werden nicht ueber _pick_balanced_recipe gewaehlt, sondern
    erzwungen - ohne diese Pruefung standen Mo und Mi derselbe Familien-Kopf
    im Plan (Suppe + Reste + Suppe). Ersetzt wird nur, wenn ein anderes
    Kochtag-Rezept ohne Konflikt existiert; sonst bleibt der Slot, wie er ist.
    Eine Vielfalt-Regel darf keinen Kochtag kosten.
    """
    if not recipe_map:
        return dict(forced_days)
    lokal = {
        "family_last": dict(state.get("family_last") or {}),
        "ingredient_last": dict(state.get("ingredient_last") or {}),
    }
    ergebnis: dict[int, UUID] = {}
    belegt = set(forced_days.values())
    for day in sorted(forced_days):
        datum = start_date + timedelta(days=day - 1)
        rid = forced_days[day]
        rezept = recipe_map.get(rid)
        if rezept is not None and not _diversity_cook_once_ok(rezept, datum, lokal):
            ausweich = next(
                (
                    alt for alt in co_pool
                    if alt not in belegt
                    and alt in recipe_map
                    and _diversity_cook_once_ok(recipe_map[alt], datum, lokal)
                ),
                None,
            )
            if ausweich is not None:
                belegt.discard(rid)
                rid, rezept = ausweich, recipe_map[ausweich]
                belegt.add(rid)
        ergebnis[day] = rid
        if rezept is not None:
            _record_diversity(rezept, datum, lokal)
            # Der Reste-Tag am Folgetag traegt dieselbe Hauptzutat.
            _record_diversity(
                rezept, datum + timedelta(days=1), lokal, family=False
            )
    return ergebnis


def week_preferred_ids(
    config, pref_zaehler: dict, max_pro_monat: int
) -> set:
    """F4: Bevorzugte Rezepte fuer EINE Woche.

    "mag ich" (Rating +1) wirkt unbegrenzt innerhalb des Monatsdeckels;
    Favoriten kommen hinzu, aber hoechstens zu 40 % der Woche - sonst besteht
    der Plan nur noch aus Favoriten. Am seltensten genutzte zuerst, damit
    ueber den Monat alle Favoriten drankommen.
    """
    basis = {
        rid
        for rid in config.preferred_recipe_ids
        if pref_zaehler.get(rid, 0) < max_pro_monat
    }
    deckel = max(1, int(round(config.meals_per_week * 0.4)))
    favoriten = sorted(
        config.favorite_recipe_ids,
        key=lambda rid: (pref_zaehler.get(rid, 0), str(rid)),
    )[:deckel]
    return basis | set(favoriten)


def generate_balanced_weekly_slots(
    week_number: int,
    start_date: date,
    available_recipes: list[Recipe],
    cook_once_ids: list[UUID],
    recipe_map: dict[UUID, Recipe],
    total_portions: float = 0.0,
    previous_week_ids: Optional[set[UUID]] = None,
    cook_once_enabled: bool = True,
    cook_once_count: Optional[int] = None,
    weekday_max_minutes: Optional[int] = None,
    cuisines: Optional[list[str]] = None,
    preferred_ids: Optional[set[UUID]] = None,
    # F4: Favoriten mit Wochen-Deckel (max. 40 % der Kochtage)
    favorite_ids: Optional[set[UUID]] = None,
    favorite_cap: int = 0,
    # F4/BUG-2: Monats-Gedaechtnis fuer Favoriten. Der Aufrufer reicht dieselben
    # Dicts ueber alle Wochen durch (Einsaetze je Rezept, Woche des letzten
    # Einsatzes) - ohne das lief ein einzelner Favorit fast jede Woche durch.
    favorite_usage: Optional[dict] = None,
    favorite_last_week: Optional[dict] = None,
    # F4/BUG-3: Tage dieser Woche, die im Zielmonat liegen. Tage ausserhalb
    # werden nach der Generierung verworfen - ein Favorit dort waere
    # verschwendet (Befund: Teilwoche KW 1 im Januar ohne Favorit, weil der
    # Bonus auf einen Dezembertag fiel).
    days_in_month: Optional[set[int]] = None,
    cuisine_counter_start: Optional[dict[str, int]] = None,
    cook_once_verwendet: Optional[set[UUID]] = None,
    cook_once_einsaetze: Optional[dict] = None,
    # BUG-4: Rezepte, die das Werktagsbudget einhalten (nur Reihenfolge).
    cook_once_bevorzugt: Optional[set[UUID]] = None,
    # NUT-006: gilt das Werktagsbudget fuer Kochtage hart?
    cook_once_streng: bool = True,
    # BUG-4: Kochtag-Rezepte der Vorwoche (nicht zweimal hintereinander).
    cook_once_letzte: Optional[set[UUID]] = None,
    month_used_ids: Optional[set[UUID]] = None,
    diet_counter: Optional[dict[str, int]] = None,
    # F3/NUT-005: Rang 0..1 je Rezept (1 = passt am besten zur Vorliebe).
    # Sortiert nur innerhalb des Tagespools, verengt nichts.
    nutrition_rank: Optional[dict] = None,
    diet_targets: Optional[dict[str, float]] = None,
    variant: int = 0,
    diversity_state: Optional[dict] = None,
) -> list[dict]:
    """Task 20/83: Erzeugt 7 Dinner-MealSlots mit Balanceregel + CookOnce.

    - Max 2x Nudeln/Reis/Kartoffeln/Suppe pro Woche (via recipe.title)
    - Task 83 / S-02: GENAU N Cook-once-Rezepte werden pro Woche eingeplant
      (deterministisch, seed-basiert rotierend), jeder mit Reste-Tag am
      Folgetag (Mo/Di + Mi/Do).
    - cook_once_enabled=False: keine CookOnce-Einplanung, keine Repeat-Slots.
    - Deterministisches Shuffle pro Woche (Abwechslung zwischen Wochen)
    - servings_multiplier = total_portions / recipe.servings (Fallback 1.0)
    - SPR-038: Vielfalt-Regeln (Rezept-Familien max. 1x/14 Tage, Hauptzutat
      max. 2 Tage in Folge, kein Brot/Beilage/Snack als Abendessen). Der
      Zustand laeuft ueber `diversity_state` ueber den ganzen Monat.
    """
    used_ids: set[UUID] = set()
    category_counter: dict[str, int] = {}
    # SPR-038: Vielfalt-Zustand. Ohne geteilten Zustand (Einzelaufruf) gilt
    # er nur fuer diese Woche - die Regeln bleiben trotzdem aktiv.
    vielfalt = _diversity_state(diversity_state)
    # B-04: Wie oft jede gewaehlte Kueche schon dran war. Ueber den ganzen
    # Monat gezaehlt - startete der Zaehler jede Woche bei null, gewann immer
    # dieselbe Kueche (in der Praxis Deutsch mit 0x Italienisch).
    cuisine_counter: dict[str, int] = {
        c: (cuisine_counter_start or {}).get(c, 0) for c in (cuisines or [])
    }
    slots: list[dict] = []
    # S-03: Diaet-Zaehler ueber den Monat. Der Aufrufer reicht denselben
    # dict durch, damit sich Fleisch/Fisch/Vegetarisch ueber alle Wochen
    # ausgleichen und nicht nur innerhalb einer Woche.
    diaet_zaehler: dict[str, int] = diet_counter if diet_counter is not None else {}
    cook_once_days: list[tuple[int, UUID, float]] = []

    shuffled = _shuffle_for_week(
        available_recipes, week_number, start_date, previous_week_ids,
        month_used_ids=month_used_ids,
        variant=variant,
    )

    # SPR-038: Brot/Beilage/Snack gehoert nicht als Abendessen in den Plan.
    # Nur verengen, wenn genug Hauptgerichte bleiben - sonst gewinnt die
    # Slot-Fuellung (Vielfalt ist weich, Sicherheit bleibt hart).
    if shuffled:
        ohne_brot = [r for r in shuffled if not _is_dinner_bread(r)]
        if len(ohne_brot) >= 5:
            shuffled = ohne_brot

    # CookOnce deterministisch und erzwungen einplanen (Task 83).
    n = cook_once_count if cook_once_count is not None else 2
    available_ids = {r.id for r in available_recipes}
    cook_once_pool = [rid for rid in cook_once_ids if rid in available_ids]
    # SPR-038: Brot/Beilage/Snack taugt nicht als Abendessen - auch nicht als
    # Kochtag (Befund: Focaccia). Nur ausduennen, wenn genug uebrig bleibt.
    if recipe_map:
        ohne_brot_co = [
            rid for rid in cook_once_pool
            if rid not in recipe_map or not _is_dinner_bread(recipe_map[rid])
        ]
        if len(ohne_brot_co) >= 2:
            cook_once_pool = ohne_brot_co
    co_pool: list[UUID] = cook_once_pool
    selected_cook_once: list[UUID] = []
    if cook_once_enabled:
        # S-03: Auch die Kochtage steuern die Verteilung - sie belegen zwei
        # Slots und praegen den Monat stark. Vorher waren alle Kochtage Fisch
        # (10 von 35 Slots), weil die Auswahl nur rotierte.
        co_pool = cook_once_pool
        if diet_targets and cook_once_pool:
            co_klassen = {
                _diet_klasse(recipe_map[rid])
                for rid in cook_once_pool if rid in recipe_map
            }
            co_wunsch = _naechste_diaet_klasse(co_klassen, diaet_zaehler, diet_targets)
            if co_wunsch is not None:
                co_gefiltert = [
                    rid for rid in cook_once_pool
                    if rid in recipe_map and _diet_klasse(recipe_map[rid]) == co_wunsch
                ]
                # S-12: Nur verengen, wenn genug Auswahl bleibt. Mit zwei
                # Kandidaten wiederholten sich die Kochtage zwangslaeufig.
                if len(co_gefiltert) >= max(n, 2) * 3:
                    co_pool = co_gefiltert
        # SPR-038: Eine Rezept-Familie darf sich nicht in jedem Kochtag
        # wiederholen. Nur verengen, wenn genug Kochtag-Alternativen bleiben.
        if recipe_map:
            ohne_familie = [
                rid for rid in co_pool
                if rid in recipe_map
                and _diversity_relaxation_ok(
                    recipe_map[rid], start_date, vielfalt,
                    check_ingredient=False,
                )
            ]
            if len(ohne_familie) >= max(n, 2) * 3:
                co_pool = ohne_familie
        # S-13: n darf 1 sein (kleiner Vorrat) - vorher erzwang max(n, 2)
        # immer zwei Paare und damit Wiederholungen innerhalb einer Woche.
        selected_cook_once = _select_cook_once_for_week(
            co_pool, week_number, start_date, max(n, 1),
            schon_verwendet=cook_once_verwendet,
            einsaetze=cook_once_einsaetze,
            variant=variant,
            bevorzugt=cook_once_bevorzugt,
            zuletzt=cook_once_letzte,
        )

    # Verteilung auf Tage: 1, 3 (Repeat am Folgetag passt in die Woche).
    forced_days: dict[int, UUID] = {}
    for idx, rid in enumerate(selected_cook_once):
        day = 1 + 2 * idx
        if day > 7:
            day = next((d for d in range(1, 8) if d not in forced_days), None)
        if day is None:
            break
        forced_days[day] = rid

    # SPR-038: Kochtage belegen zusammen vier Slots und koennen die
    # Vielfalt-Regeln allein brechen (Mo Suppe + Reste + Mi Suppe). Deshalb
    # werden sie gegen die Regeln geprueft und - nur bei vorhandener
    # Alternative - durch ein anderes Kochtag-Rezept ersetzt.
    if forced_days:
        forced_days = _diversify_cook_once_days(
            forced_days, co_pool, recipe_map, start_date, vielfalt
        )

    forced_recipe_ids = set(forced_days.values())
    letzten_recipe_id = None
    # SPR-038: Tage, die am Ende vom Reste-Overlay ueberschrieben werden. Ihre
    # (verworfenen) Auswahl darf den Vielfalt-Zustand nicht verfaelschen.
    rest_tage = {d + 1 for d in forced_days if d + 1 <= 7}
    # F4: wie viele Favoriten diese Woche schon eingeplant sind
    favoriten_verwendet = 0
    # F4/BUG-2: Monatsgedaechtnis. Ohne geteilten Zustand (Einzelaufruf) gilt
    # es nur fuer diese Woche.
    favorit_einsaetze: dict = favorite_usage if favorite_usage is not None else {}
    favorit_letzte_woche: dict = (
        favorite_last_week if favorite_last_week is not None else {}
    )
    tage_im_monat: set[int] = (
        days_in_month if days_in_month is not None else set(range(1, 8))
    )

    def _favorit_erlaubt(rezept) -> bool:
        """F4/BUG-2: hoechstens 2x im Monat und nicht in Folge-Wochen."""
        if rezept.id not in favorite_ids:
            return False
        if favorit_einsaetze.get(rezept.id, 0) >= FAVORIT_MAX_PRO_MONAT:
            return False
        if favorit_letzte_woche.get(rezept.id) == week_number - 1:
            return False
        return True

    for day in range(1, 8):  # 1=Monday .. 7=Sunday
        # F4: wird gesetzt, wenn der Favoriten-Deckel dieser Woche erreicht ist.
        favoriten_gesperrt = False
        # B-02: Werktags (Mo-Fr) nur Gerichte innerhalb des Zeitbudgets.
        # Am Wochenende ist die Obergrenze + 15 Minuten erlaubt.
        pool = shuffled
        if nutrition_rank:
            # Weiche Gewichtung: passende Gerichte stehen vorn, der Rest
            # bleibt verfügbar. Abwechslung hat Vorrang — die Vielfalt-Regeln
            # unten greifen unverändert.
            pool = sorted(pool, key=lambda r: -float(nutrition_rank.get(r.id, 0.5)))
            shuffled_sortiert = pool
        else:
            shuffled_sortiert = None
        if weekday_max_minutes:
            # Werktags das Budget, am Wochenende +15 Minuten - vorher galt am
            # Wochenende gar keine Grenze, ein 120-Minuten-Gericht landete bei
            # 30-Minuten-Budget im Sonntagsslot.
            grenze = weekday_max_minutes if day <= 5 else weekday_max_minutes + 15
            in_budget = [r for r in (shuffled_sortiert or shuffled) if _recipe_minutes(r) <= grenze]
            if in_budget:
                pool = in_budget
        zeit_pool = pool  # Stand nach Zeitbudget, vor Kuechenrotation

        # B-04: Die gewaehlten Kuechen rotieren ueber die Woche. Ohne das
        # dominierte die Kueche mit den meisten Rezepten (asiatisch, deutsch)
        # und die uebrigen gewaehlten landeten fast nie im Plan: bei
        # {deutsch, italienisch, mexikanisch} kamen 12 / 2 / 3 von 35 heraus.
        limit_lockern = False
        if cuisines:
            # Statt starrer Rotation: die Kueche mit den wenigsten Einsaetzen
            # zuerst. Eine Rotation wird von erzwungenen Kochtagen durchkreuzt,
            # danach kam Italienisch in zwei von fuenf Wochen gar nicht vor.
            #
            # S-02: Eine Kueche darf den Pool nur verengen, wenn genug Auswahl
            # bleibt. Vorher genuegte EIN passendes Rezept - bei einem Haushalt
            # mit nur "italienisch" schrumpfte der Wochenpool dadurch auf 1-5
            # Rezepte und die Woche wiederholte zwangslaeufig dieselben Gerichte
            # (Befund: einzelne Gerichte 3x im Monat).
            MIN_KUECHEN_POOL = 8
            gewaehlt = None
            nach_seltenheit = sorted(cuisines, key=lambda c: cuisine_counter.get(c, 0))
            for wunsch in nach_seltenheit:
                passend = [r for r in pool if wunsch in _recipe_cuisines(r)]
                if len(passend) >= MIN_KUECHEN_POOL:
                    gewaehlt = (wunsch, passend)
                    break
            if gewaehlt is not None:
                wunsch, passend = gewaehlt
                pool = passend
                # Einmal pro Woche darf diese Kueche das Kategorie-Limit
                # brechen, solange sie noch gar nicht vorkam.
                limit_lockern = cuisine_counter.get(wunsch, 0) == 0
            elif nach_seltenheit:
                # Zu wenig Auswahl: Kueche nur bevorzugen, nicht erzwingen.
                wunsch = nach_seltenheit[0]
                pool = (
                    [r for r in pool if wunsch in _recipe_cuisines(r)]
                    + [r for r in pool if wunsch not in _recipe_cuisines(r)]
                )

        # L-05: Ein Rezept, das der Haushalt ausdruecklich mit "mag ich"
        # bewertet hat, darf die Kuechenrotation brechen. Ohne das blieb die
        # Bewertung wirkungslos: Katsu/Curry/Risotto fielen durch den
        # Kuechenfilter, obwohl der Haushalt sie ausgewaehlt hatte.
        if preferred_ids and not forced_days.get(day):
            vorne = [r for r in zeit_pool if r.id in preferred_ids and r.id not in used_ids]
            if vorne:
                pool = vorne + [r for r in pool if r.id not in {v.id for v in vorne}]

        if day in forced_days:
            rid = forced_days[day]
            pick = next((r for r in available_recipes if r.id == rid), None)
            # G3: Ein erzwungener Kochtag darf das Werktags-Budget nicht
            # sprengen, solange es budgetkonforme Cook-Once-Alternativen gibt.
            # Vorher prueften die Kochtage gegen die volle Liste, deshalb
            # standen 45-Minuten-Currys an einem Dienstag.
            # BUG-4: Ein Kochtag darf ausnahmsweise laenger dauern. Vorher
            # musste das Batch-Gericht das Werktagsbudget einhalten, wodurch
            # der Cook-Once-Vorrat auf zwei Rezepte zusammenschrumpfte.
            _kochtag_grenze = (
                weekday_max_minutes
                if cook_once_streng
                else weekday_max_minutes + KOCHTAG_PUFFER
            )
            if (
                pick is not None
                and weekday_max_minutes
                and day <= 5
                and _recipe_minutes(pick) > _kochtag_grenze
            ):
                # S-02: Nur ein anderes, noch unbenutztes Cook-Once-Rezept
                # einsetzen. Vorher nahm der Ausweich-Kandidat keinerlei
                # Ruecksicht auf bereits benutzte Rezepte - dadurch stand an
                # beiden Kochtagen dasselbe Gericht (vier Slots, ein Rezept).
                alternativen = [
                    r for r in pool
                    if r.id in cook_once_ids
                    and r.id not in used_ids
                    and r.id not in forced_recipe_ids
                    and _recipe_minutes(r) <= _kochtag_grenze
                    and _recipe_minutes(r) < _recipe_minutes(pick)
                ]
                if alternativen:
                    pick = alternativen[0]
            # SPR-038: Kochtage werden erzwungen - ohne diese Pruefung steht
            # am Mi dieselbe Familie/dieselbe Hauptzutat wie am Mo (inkl.
            # Reste-Tag am Di = drei Tage). Ersetzt nur bei Alternative.
            if pick is not None and not _diversity_cook_once_ok(
                pick, start_date + timedelta(days=day - 1), vielfalt
            ):
                ausweich = next(
                    (
                        r for r in available_recipes
                        if r.id in cook_once_ids
                        and r.id not in used_ids
                        and r.id not in forced_recipe_ids
                        and r.id != pick.id
                        and not _is_dinner_bread(r)
                        and _diversity_cook_once_ok(
                            r, start_date + timedelta(days=day - 1), vielfalt
                        )
                    ),
                    None,
                )
                if ausweich is not None:
                    pick = ausweich
            if pick is None:
                # Rezept nicht (mehr) verfuegbar → normal weiter waehlen
                pick = _pick_balanced_recipe(
                    pool, used_ids | forced_recipe_ids, category_counter
                )
        else:
            # S-02: Cook-Once-Rezepte gehoeren nur an die reservierten Kochtage.
            # Vorher konnte ein Cook-Once-Gericht auch an einem normalen Tag
            # landen und erzeugte dort ein DRITTES Paar - dadurch rutschte der
            # Reste-Tag vom Folgetag weg (Befund: Wochen mit 3 Reste-Tagen).
            ohne_cook_once = [r for r in pool if r.id not in cook_once_ids] or pool
            # S-02: Rezepte, die im Monat schon dran waren, meiden - und zwar
            # zuerst innerhalb der gewaehlten Kueche, dann im weiteren Pool.
            # Eine Wiederholung ist erst die letzte Wahl (Befund: Sauerbraten
            # 5x, Brokkoli-Gratin 3x im Monat bei einem Haushalt mit nur einer
            # gewaehlten Kueche).
            ohne_co_weit = [r for r in zeit_pool if r.id not in cook_once_ids] or zeit_pool
            monat = month_used_ids or set()
            kandidaten = (
                [r for r in ohne_cook_once if r.id not in monat]
                or [r for r in ohne_co_weit if r.id not in monat]
                or ohne_cook_once
            )
            # S-03: Ausgleich der Diaetformen. Unter den Kandidaten die Klasse
            # waehlen, die hinter ihrem Zielanteil zurueckliegt - sonst kippt
            # der Monat in eine Richtung (Befund: 25 Fleisch / 1 Fisch).
            if diet_targets and kandidaten:
                klassen = {_diet_klasse(r) for r in kandidaten}
                wunsch = _naechste_diaet_klasse(klassen, diaet_zaehler, diet_targets)
                if wunsch is not None:
                    gefiltert = [r for r in kandidaten if _diet_klasse(r) == wunsch]
                    if gefiltert:
                        kandidaten = gefiltert
            # SPR-038: Vielfalt-Regeln auf den Kandidaten-Pool anwenden.
            # _filter_diversity lockert bei Bedarf (Familie zuerst), damit die
            # Regeln nie einen Slot kosten.
            if kandidaten:
                kandidaten, _relax = _filter_diversity(
                    kandidaten, start_date + timedelta(days=day - 1), vielfalt
                )
                vielfalt["relaxations"] += _relax
            # F4: Favoriten nach vorne - NACH Diaet- und Vielfaltfiltern, sonst
            # wirft der Diaetausgleich sie wieder raus und der Bonus bleibt
            # wirkungslos (erst nach dem Filtern bleibt der Kandidat, der
            # wirklich zur Woche passt). Gedeckelt auf 40 % der Kochtage.
            if (
                favorite_ids
                and favoriten_verwendet < favorite_cap
                and kandidaten
                # Reste-Tage werden gleich vom Reste-Overlay ueberschrieben -
                # ein Favorit dort waere verschwendet (Befund: 2 Favoriten je
                # Woche eingeplant, 1 im Plan sichtbar).
                and day not in rest_tage
                and day in tage_im_monat
            ):
                vorne_fav = [
                    r for r in kandidaten
                    if _favorit_erlaubt(r) and r.id not in used_ids
                ]
                if not vorne_fav:
                    # F4-Fix: Favoriten, die im Monat schon dran waren, fallen
                    # durch den Monatsfilter aus den Kandidaten - und die
                    # Kuechen-Rotation verengt den Pool zusaetzlich. Dadurch
                    # waren KW 2-4 trotz freiem Budget komplett favoritenfrei.
                    # Hier aus dem weiteren Zeitbudget-Pool nachholen, aber in
                    # zwei Stufen: erst Favoriten, die diesen Monat noch nicht
                    # dran waren (sonst standen dieselben zwei Gerichte in
                    # jeder Woche), danach die uebrigen.
                    basis_fav = [
                        r for r in zeit_pool
                        if _favorit_erlaubt(r)
                        and r.id not in used_ids
                        and r.id not in cook_once_ids
                    ] or [
                        r for r in zeit_pool
                        if _favorit_erlaubt(r) and r.id not in used_ids
                    ]
                    frisch = [
                        r for r in basis_fav if favorit_einsaetze.get(r.id, 0) == 0
                    ]
                    wahl = frisch or basis_fav
                    if wahl:
                        # Vielfalt-Regel bleibt vorgeschaltet und lockert nur
                        # so weit wie noetig, damit kein Gericht zweimal in
                        # Folge kommt.
                        vorne_fav = _filter_diversity(
                            wahl,
                            start_date + timedelta(days=day - 1),
                            vielfalt,
                        )[0] or wahl
                if vorne_fav:
                    kandidaten = vorne_fav + [
                        r for r in kandidaten if r.id not in {v.id for v in vorne_fav}
                    ]
            elif (
                favorite_ids
                and kandidaten
                and day not in rest_tage
                and day in tage_im_monat
            ):
                # F4-Fix: Deckel erreicht. Favoriten fliegen ganz aus dem
                # Rennen - "ans Ende sortieren" reichte nicht, weil
                # _pick_balanced_recipe die Liste durchlaeuft und am Ende doch
                # einen Favoriten griff (Testbefund 23.12.: KW 4 mit 3 von 5
                # trotz Deckel 2). Bleibt ohne sie nichts uebrig, bleibt die
                # Liste unveraendert - ein Slot ist wichtiger als der Deckel.
                ohne_fav = [r for r in kandidaten if r.id not in favorite_ids]
                if ohne_fav:
                    kandidaten = ohne_fav
                    favoriten_gesperrt = True
            pick = _pick_balanced_recipe(
                kandidaten, used_ids | forced_recipe_ids, category_counter,
                ignore_category_limit=limit_lockern,
            )
            if pick is None:
                fallback = _filter_diversity(
                    pool, start_date + timedelta(days=day - 1), vielfalt
                )[0]
                if favoriten_gesperrt:
                    ohne_fav = [r for r in fallback if r.id not in favorite_ids]
                    if ohne_fav:
                        fallback = ohne_fav
                pick = _pick_balanced_recipe(
                    fallback, used_ids | forced_recipe_ids, category_counter,
                    ignore_category_limit=limit_lockern,
                )
        if pick is None:
            # Kein Kandidat im verengten Pool (typisch: alle Rezepte der
            # gewaehlten Kueche schon in dieser Woche benutzt). Erst unbenutzte
            # Rezepte aus dem Gesamtpool versuchen - vorher kam hier blind
            # shuffled[0] und damit dasselbe Gericht zweimal in die Woche.
            # F4: Bei erreichtem Favoriten-Deckel bleiben Favoriten auch hier
            # draussen (sonst kam der Deckel ueber den Notausgang wieder weg).
            pick = next(
                (
                    r for r in shuffled
                    if r.id not in used_ids
                    and r.id not in forced_recipe_ids
                    and not (favoriten_gesperrt and r.id in favorite_ids)
                ),
                None,
            )
        if pick is None:
            # Wirklich alles benutzt: Dopplung ist das kleinere Uebel, aber
            # nicht ohne Not dasselbe wie am Vortag.
            pick = next((r for r in shuffled if r.id != letzten_recipe_id), None) or (shuffled[0] if shuffled else None)
            if pick is None:
                break

        used_ids.add(pick.id)
        letzten_recipe_id = pick.id
        # SPR-038: Vielfalt-Zustand sofort fortschreiben - sonst sieht der
        # Folgetag die Familie/die Hauptzutat des Vortags nicht und die Regeln
        # greifen nur ueber Wochen, nicht innerhalb einer Woche (Befund:
        # Burrito Bowl Fr + Taco-Salat Sa). Reste-Tage werden uebersprungen
        # (ihr Gericht kommt aus dem Kochtag), der Reste-Tag selbst zaehlt als
        # Folgetag derselben Hauptzutat.
        datum = start_date + timedelta(days=day - 1)
        # BUG-5 (29.12.): Tage ausserhalb des Zielmonats werden nach der
        # Generierung verworfen - sie duerfen den Vielfalt-Zustand trotzdem
        # nicht schreiben. Am Monatswechsel wird eine Woche zweimal erzeugt;
        # der erste Durchlauf ueberschrieb den Zustand mit verworfenen
        # Auswahlen, und im zweiten galt eine Dreier-Kette als sauber
        # (Befund: Hackfleisch am 29./30.09. und 01.10.).
        im_monat = days_in_month is None or day in days_in_month
        if day not in rest_tage and im_monat:
            _record_diversity(pick, datum, vielfalt)
        ist_cook_once = bool(
            cook_once_enabled
            and day in forced_days
            and pick.id in cook_once_ids
        )
        if ist_cook_once and (days_in_month is None or (day + 1) in days_in_month):
            _record_diversity(
                pick, datum + timedelta(days=1), vielfalt, family=False
            )
        for kueche in _recipe_cuisines(pick):
            if kueche in cuisine_counter:
                cuisine_counter[kueche] += 1
        # Category-Zähler aktualisieren
        cat = _categorize_recipe_by_title(pick.title)
        if cat:
            category_counter[cat] = category_counter.get(cat, 0) + 1
        # S-03: Diaetklasse mitzaehlen - auch fuer die erzwungenen Kochtage,
        # damit die freien Tage den Rueckstand danach ausgleichen koennen.
        _klasse = _diet_klasse(pick)
        # Ein Kochtag belegt zwei Slots (Kochtag + Reste) und muss deshalb
        # auch doppelt zaehlen, sonst laeuft der Ausgleich schief.
        _gewicht = 2 if day in forced_days else 1
        diaet_zaehler[_klasse] = diaet_zaehler.get(_klasse, 0) + _gewicht

        # F4: eingeplante Favoriten zaehlen gegen den Wochen-Deckel und das
        # Monatsgedaechtnis (BUG-2: sonst stand derselbe Favorit in jeder Woche).
        if (
            favorite_ids
            and pick.id in favorite_ids
            and day not in rest_tage
            and day in tage_im_monat
        ):
            favoriten_verwendet += 1
            favorit_einsaetze[pick.id] = favorit_einsaetze.get(pick.id, 0) + 1
            favorit_letzte_woche[pick.id] = week_number

        multiplier = _portion_multiplier(pick, total_portions)

        # Cook-Once-Eat-Twice: Am Kochtag wird die DOPPELTE Menge gekocht -
        # die Haelfte ist fuer den Reste-Tag am Folgetag. Ohne das kauft die
        # Einkaufsliste nur eine Portion und die Reste existieren nie.
        # S-02: nur die reservierten Kochtage zaehlen - kein drittes Paar.
        # Ein Kochtag, der wegen des Zeitbudgets durch ein anderes
        # Cook-Once-Rezept ersetzt wurde, bleibt ein Kochtag (sonst faellt das
        # Paar weg und die Woche hat nur einen Reste-Tag).
        ist_cook_once = bool(
            cook_once_enabled
            and day in forced_days
            and pick.id in cook_once_ids
        )
        if ist_cook_once:
            multiplier = multiplier * 2

        slot = {
            "day_of_week": day,
            "date": start_date + timedelta(days=day - 1),
            "meal_type": "dinner",
            "recipe_id": pick.id,
            "servings_multiplier": multiplier,
            # S-02b: markiert den Kochtag, damit die Monatsschleife weiss,
            # welche Cook-Once-Rezepte schon dran waren
            "cook_once_tag": bool(ist_cook_once),
        "cuisine_counter": dict(cuisine_counter),
            "is_repeat": False,
        }
        slots.append(slot)
        if ist_cook_once:
            cook_once_days.append((day, pick.id, multiplier))

    # CookOnce-EatTwice: am Folgetag werden die Reste gegessen - der regulaere
    # Slot dort entfaellt. Reste sind am naechsten Tag noch gut; zwei Tage
    # spaeter ist die Mahlzeit fuer eine Familie nicht mehr attraktiv. Frueher
    # wurde der Repeat-Slot zusaetzlich angehaengt, wodurch ein Tag zwei
    # Abendessen hatte.
    by_day = {s["day_of_week"]: s for s in slots}
    cook_once_day_numbers = {d for d, _, _ in cook_once_days}
    belegt = set(cook_once_day_numbers)
    for day, rid, mult in cook_once_days:
        repeat_day = day + 1
        # Ist der Folgetag selbst ein Kochtag (oder schon ein Reste-Tag), auf
        # den naechsten freien Tag ausweichen - zwei Kochtage hintereinander
        # sind ohnehin unsinnig.
        while repeat_day <= 7 and repeat_day in belegt:
            repeat_day += 1
        if repeat_day <= 7:
            by_day[repeat_day] = {
                "day_of_week": repeat_day,
                "date": start_date + timedelta(days=repeat_day - 1),
                "meal_type": "dinner",
                "recipe_id": rid,
                "servings_multiplier": mult,
                "is_repeat": True,
            }
            # G4: Den vergebenen Reste-Tag als belegt markieren. Sonst waehlt
            # der naechste Kochtag denselben Ausweichtag und ueberschreibt den
            # vorherigen Reste-Eintrag - drei Kochtage hintereinander ergaben
            # so nur einen Reste-Tag pro Woche.
            belegt.add(repeat_day)

    # NUT-006: Werktage hart im Zeitbudget halten. Bisher verengte das Budget
    # nur den Tagespool — wenn dort kein passendes Gericht lag (Vorliebe,
    # Kuechenrotation, Vielfalt), stand trotzdem ein 45-Minuten-Gericht am
    # Montag. Hier wird nachgezogen; der Reste-Tag folgt seinem Kochtag.
    if weekday_max_minutes and recipe_map:
        belegte = {s["recipe_id"] for s in by_day.values()}
        for tag, slot in sorted(by_day.items()):
            if tag > 5 or slot.get("is_repeat"):
                continue
            rezept = recipe_map.get(slot["recipe_id"])
            if rezept is None or _recipe_minutes(rezept) <= weekday_max_minutes:
                continue
            ersatz = [
                x
                for x in available_recipes
                if _recipe_minutes(x) <= weekday_max_minutes
                and x.id not in belegte
                and not _is_dinner_bread(x)
            ]
            if slot.get("cook_once_tag"):
                ersatz = [x for x in ersatz if x.id in cook_once_ids] or ersatz
            else:
                ersatz = [x for x in ersatz if x.id not in cook_once_ids] or ersatz
            if not ersatz:
                continue
            neu = ersatz[0]
            slot["recipe_id"] = neu.id
            slot["cook_once_tag"] = bool(
                slot.get("cook_once_tag") and neu.id in cook_once_ids
            )
            belegte.add(neu.id)
            folgetag = by_day.get(tag + 1)
            if folgetag is not None and folgetag.get("is_repeat"):
                folgetag["recipe_id"] = neu.id

    # SPR-038: Reste-Tage wurden beim Kochtag bereits in den Vielfalt-Zustand
    # geschrieben (Hauptzutat des Folgetags), siehe oben in der Tagesschleife.
    return [by_day[d] for d in sorted(by_day)]


# ─── Aggregierte Generierung mit DB-Persistenz ──────────────────────────

def _festtags_slots_setzen(weekly, slots, all_recipes) -> None:
    """L-04: Feiertags- und Weihnachtstage mit Festtagsgerichten belegen.

    Die Slots werden in place veraendert - recipe_id, is_repeat und
    servings_multiplier. Ohne Festtagsrezept bleibt der Slot, wie er ist;
    ein fehlendes Gericht soll den Plan nicht kaputtmachen.

    S-02: Zwei Regeln aus dem Beta-Review:
    - Ein **Reste-Tag bleibt Reste-Tag**. Vorher ueberschrieb der Festtag den
      Reste-Slot; in der Weihnachtswoche blieb dadurch nur EIN Reste-Tag
      (Gate G4: mindestens zwei) und die Reste des Kochtags waren verworfen.
    - Jeder Festtag bekommt ein **anderes** Gericht. Der alte Fallback
      ("irgendein Festtagsrezept != aktuelles") setzte bei nur einem
      vorhandenen Festtagsrezept dasselbe Gericht auf 24./25./26.12.
    """
    from app.core.holidays import feiertage, ist_festtagszeit

    fest = [r for r in all_recipes if "festtag" in (r.tags or [])]
    if not fest:
        return
    feiertage_jahr = feiertage(weekly.start_date.year)
    benutzt: set = set()
    for slot in slots:
        if getattr(slot, "is_repeat", False):
            # Reste bleiben Reste - sonst faellt der Reste-Tag der Woche weg.
            continue
        datum = weekly.start_date + timedelta(days=(slot.day_of_week or 1) - 1)
        if not (datum in feiertage_jahr or ist_festtagszeit(datum)):
            continue
        kandidat = next((r for r in fest if r.id not in benutzt), None)
        if kandidat is None:
            # Kein unbenutztes Festtagsrezept mehr: Slot unveraendert lassen,
            # statt dasselbe Gericht mehrfach hintereinander zu setzen.
            continue
        slot.recipe_id = kandidat.id
        slot.is_repeat = False
        slot.servings_multiplier = 1.0
        benutzt.add(kandidat.id)


async def _generate_and_persist_master_grocery_list(
    meal_slots: list,
    db: AsyncSession,
    household_id: UUID,
    monthly_plan_id: Optional[UUID] = None,
    supermarket: Optional[str] = None,
):
    """Variante für Master-Listen: akzeptiert eine Liste von MealSlots statt eines WeeklyPlan.

    generate_and_persist_grocery_list erwartet ein Objekt mit .meal_slots;
    für die Monats-Master-Liste reicht ein leichtgewichtiger Wrapper.
    """
    from types import SimpleNamespace
    from typing import cast

    from app.services.grocery_engine import generate_and_persist_grocery_list

    dummy_plan = cast(WeeklyPlan, SimpleNamespace(meal_slots=meal_slots))
    return await generate_and_persist_grocery_list(
        dummy_plan, db,
        household_id=household_id,
        monthly_plan_id=monthly_plan_id,
        week_number=None,
        supermarket=supermarket,
    )


async def generate_and_persist_monthly_plan(
    config: GeneratorConfig,
    db: AsyncSession,
) -> MonthlyPlan:
    """Generiert einen kompletten Monatsplan und persistiert ihn in der DB.

    Wendet nacheinander an:
      1. Task 16 – Ess-Typ-Filter (dietary_profile)
      2. Task 17 – Allergen-Prüfung (Member-Allergien)
      3. Task 19 – Abwechslungs-Rad (letzte 4 Wochen)
      4. Task 20 – Balanceregel (pro Woche max 2x Kategorie)
      5. Task 21 – Portions-Faktor (Altersgewichte → total_portions)
    """
    import calendar

    recipe_repo = RecipeRepository(db)
    recipe_map: dict[UUID, Recipe] = {}

    # Rezept-Katalog ist GLOBAL (nicht haushaltsgebunden): alle Rezepte,
    # ingredients + ingredient eager geladen. Kein Lazy-Load im Sync-Kontext
    # (sonst MissingGreenlet), kein stiller Fallback auf ungefilterte Rezepte.
    stmt = (
        select(Recipe)
        .options(selectinload(Recipe.ingredients).selectinload(RecipeIngredient.ingredient))
    )
    result = await db.execute(stmt)
    all_recipes = list(result.scalars().all())

    # Beilagen (Dip, Salat, Rotkohl) sind keine vollstaendigen Mahlzeiten und
    # haben im Abendplan nichts verloren. Nur 'main' kommt in die Auswahl.
    all_recipes = [r for r in all_recipes if _is_main_dish(r)]

    # Filter auf die im Config angegebenen Rezept-IDs (falls vorhanden).
    # Damit werden in Tests/Teilplänen nur die gewünschten Rezepte verwendet.
    if config.recipe_ids:
        allowed = set(config.recipe_ids)
        all_recipes = [r for r in all_recipes if r.id in allowed]

    # ── Schritt 0: Platzhalter-/Demo-Rezepte ausschließen ──
    # Muss VOR allen anderen Filtern laufen: Demo-Rezepte dürfen niemals in
    # einen Plan gelangen. Bleibt danach nichts übrig, greift weiter unten die
    # normale 400-Meldung (kein Crash, kein stiller Fallback).
    all_recipes = [r for r in all_recipes if not _is_placeholder_title(r.title)]
    recipe_map = {r.id: r for r in all_recipes}

    # ── Schritt 1: Ess-Typ-Filter (Task 16) ──
    if config.dietary_profile:
        filtered = _filter_by_diet(all_recipes, config.dietary_profile)
    else:
        filtered = all_recipes

    # L-05: Abgelehnte Rezepte meiden - aber nur, solange genug Auswahl bleibt.
    if config.avoid_recipe_ids:
        ohne_abgelehnte = [r for r in filtered if r.id not in config.avoid_recipe_ids]
        if len(ohne_abgelehnte) >= config.meals_per_week * 2:
            filtered = ohne_abgelehnte
    if config.preferred_recipe_ids:
        filtered = sorted(
            filtered,
            key=lambda r: 0 if r.id in config.preferred_recipe_ids else 1,
        )

    # ── F3/NUT-005: Nährwert-Vorliebe als weiche Gewichtung ──
    # Früher wurde der Katalog auf die passende Hälfte verengt. Das war zu
    # hart: „leicht + viel Protein" liess sechs verschiedene Gerichte im Monat
    # übrig, eines davon neunmal. Die Vorliebe sortiert jetzt nur noch
    # innerhalb der Auswahl — Abwechslung, Zeitbudget und Vielfalt behalten
    # Vorrang, weil sie weiterhin filtern.
    prefs = (config.dietary_profile or {}).get("nutrition_prefs") or {}
    vorliebe_rang: dict = {}
    from app.models.database import RecipeNutrition

    nrows = (
        await db.execute(
            select(
                RecipeNutrition.recipe_id,
                RecipeNutrition.kcal_per_serving,
                RecipeNutrition.protein_per_serving,
                RecipeNutrition.coverage,
            )
        )
    ).all()
    nutrition_map = {
        rid: {
            "kcal_per_serving": kcal,
            "protein_per_serving": prot,
            "coverage": cov,
        }
        for rid, kcal, prot, cov in nrows
    }

    # NUT-017: Ein Hauptgericht mit 62 kcal ist kein Abendessen. Bekannte
    # Werte unter der Untergrenze fliegen raus — aber nur, wenn genug Auswahl
    # bleibt; ein Plan mit Lücken wäre der schlechtere Tausch.
    # Suppen sind ein vollwertiges Abendessen (Rückmeldung Sebastian) und
    # duerfen leicht sein: fuer sie gilt eine eigene, tiefere Untergrenze.
    mit_werten = [
        r
        for r in filtered
        if nutrition_map.get(r.id)
        and nutrition_map[r.id].get("kcal_per_serving") is not None
        and nutrition_map[r.id].get("coverage") is not None
        and float(nutrition_map[r.id]["coverage"] or 0) >= 0.8
    ]
    zu_klein = [
        r
        for r in mit_werten
        if float(nutrition_map[r.id]["kcal_per_serving"] or 0)
        < mindest_kcal(getattr(r, "title", None), getattr(r, "tags", None))
    ]
    kleine_ids = {r.id for r in zu_klein}
    ohne_kleine = [r for r in filtered if r.id not in kleine_ids]
    if zu_klein and len(ohne_kleine) >= config.meals_per_week * 6:
        filtered = ohne_kleine

    # NUT-020: Energie-/Protein-Vorliebe verengt den Katalog, bevor die
    # Wochenauswahl beginnt — inklusive Kochtag-Vorrat, damit auch dort nicht
    # die falsche Haelfte steht.
    filtered = naehrwert_verengung(filtered, nutrition_map, prefs)

    if any(str(prefs.get(f) or "mittel").lower() in ("wenig", "viel")
           for f in ("protein_level", "calorie_level")):
        vorliebe_rang = vorliebe_rang_map(available=filtered, nutrition_map=nutrition_map, prefs=prefs)

    # Sicherheitsfilter (Diet/Allergen/Focus): NIE auf all_recipes zurückfallen.
    # Lieber ein klarer 400er als ein unpassender Plan.
    if not filtered:
        raise HTTPException(
            status_code=400,
            detail="Keine Rezepte für das gewählte Ernährungsprofil gefunden. Bitte passe das Profil an.",
        )

    # ── Schritt 2: Allergen-Prüfung (Task 17) ──
    member_allergies: list[str] = []
    for m in config.members:
        m_allergies = m.get("allergies") or []
        if isinstance(m_allergies, str):
            m_allergies = [m_allergies]
        elif not isinstance(m_allergies, (list, tuple)):
            m_allergies = []
        member_allergies.extend(m_allergies)
    # Haushalts-Allergien aus dem Profil ebenfalls berücksichtigen (Frontend-Format).
    profile_allergies = (config.dietary_profile or {}).get("allergies") or []
    if isinstance(profile_allergies, str):
        profile_allergies = [profile_allergies]
    elif not isinstance(profile_allergies, (list, tuple)):
        profile_allergies = []
    member_allergies.extend(profile_allergies)
    # Deduplizieren
    member_allergies = list(set(a.strip().lower() for a in member_allergies if a))

    if member_allergies:
        ing_id_to_name, recipe_ing_ids, ing_id_to_cat = _build_ingredient_index(filtered)
        filtered = _filter_by_allergens(
            filtered, member_allergies,
            ing_id_to_name, ing_id_to_cat, recipe_ing_ids,
        )
        if not filtered:
            raise HTTPException(
                status_code=400,
                detail=f"Keine Rezepte für die Allergene {member_allergies} gefunden. Bitte passe die Allergien an.",
            )

    # ── Schritt 2a2: Abneigungen (Task 35) – weiche Regel ──
    # Geschmackliche Ablehnung darf den Plan nicht blockieren: Rezepte mit
    # Abneigung fliegen nur raus, wenn danach noch genug Auswahl bleibt.
    disliked = _parse_dislikes(config.dietary_profile or {})
    # F-07: Abneigungen einzelner Mitglieder ("Kind A mag keine Pilze") zaehlen
    # mit. Sie sind weiche Praeferenzen - _filter_by_dislikes schliesst nur
    # aus, solange genug Alternativen bleiben.
    for _m in config.members or []:
        for _d in (_m.get("dislikes") or []):
            _wort = str(_d).strip().lower()
            if _wort:
                disliked.add(_wort)
    if disliked:
        ing_id_to_name_d, recipe_ing_ids_d, _ = _build_ingredient_index(filtered)
        filtered = _filter_by_dislikes(
            filtered, disliked, ing_id_to_name_d, recipe_ing_ids_d,
        )

    # ── Schritt 2b: Fokus-Tags (Task 51) ──
    if config.focus_tags:
        focus_set = {t.lower().strip() for t in config.focus_tags if t}
        filtered = [
            r for r in filtered
            if focus_set & {t.lower().strip() for t in (r.tags or [])}
        ]
        if not filtered:
            raise HTTPException(
                status_code=400,
                detail=f"Keine Rezepte für die Fokustags {config.focus_tags} gefunden. Bitte passe die Fokustags an.",
            )

    # ── Schritt 2c: Saison-Filter (Monat) ──
    # Muss NACH Fokus-Tags und VOR dem Abwechslungs-Rad laufen. Kein stiller Fallback:
    # bei 0 Treffern klarer 400er statt unpassender Rezepte.
    filtered = _filter_by_season(filtered, config.month)
    if not filtered:
        raise HTTPException(
            status_code=400,
            detail=(
                "Keine saisonal passenden Rezepte fuer den gewaehlten Monat gefunden"
            ),
        )

    # ── Schritt 3: Abwechslungs-Rad (Task 19) ──
    # Nur der Abwechslungs-Filter darf auf den safety-gefilterten Pool zurückfallen,
    # niemals auf all_recipes (sonst wieder stiller Fallback auf unpassende Rezepte).
    safety_pool = filtered
    recent_ids = await _get_recent_recipe_ids(
        config.household_id, config.month, config.year, db
    )
    if recent_ids:
        filtered = _filter_recent_recipes(filtered, recent_ids)
        if len(filtered) < 5:
            filtered = safety_pool
        # F4: Favoriten vom Abwechslungs-Rad ausnehmen (Nutzerbefund 23.12.).
        filtered = _favoriten_trotz_abwechslungsrad(
            filtered, safety_pool, set(config.favorite_recipe_ids)
        )

    # ── Schritt 4: Monatsplan anlegen ──
    num_weeks = weeks_in_month(config.month, config.year)
    # F-03: Woche 1 beginnt am Montag, nicht am Monatsersten.
    _erster = date(config.year, config.month, 1)
    first_day = _erster - timedelta(days=_erster.weekday())
    # S-08: letzter Tag des Monats fuer die Slot-Filterung
    _letzter = date(
        config.year,
        config.month,
        __import__("calendar").monthrange(config.year, config.month)[1],
    )

    # Stabile Reihenfolge auch fuer die CookOnce-Auswahl (Reproduzierbarkeit).
    filtered = sorted(filtered, key=lambda r: str(r.id))

    # Task 83: CookOnce-Einstellungen aus Profil/Config lesen. cook_once_ids
    # kommen aus dem saisonal/diet-gefilterten Pool (NICHT aus all_recipes)
    # und werden NICHT hier auf N gekürzt – die Wochenauswahl rotiert
    # deterministisch in generate_balanced_weekly_slots.
    profile = config.dietary_profile or {}
    cook_once_enabled = bool(profile.get("cook_once_enabled", config.cook_once_enabled))
    cook_once_count = profile.get("cook_once_count", config.cook_once_count)
    try:
        cook_once_count = int(cook_once_count)
    except (TypeError, ValueError):
        cook_once_count = 2
    # Cook-Once-Kochtage sollen das Werktags-Budget einhalten (G3). Der Puffer
    # von 15 Minuten war ein Notbehelf, solange zu wenige budgetkonforme
    # Rezepte existierten - inzwischen gibt es 15. Der Puffer greift nur noch,
    # wenn das Budget sonst keine Auswahl liesse.
    _limit = _weekday_time_limit(config.dietary_profile)
    cook_once_streng = True
    cook_once_streng = True
    if _limit is None:
        cook_once_ids = [r.id for r in filtered if r.cook_once_eat_twice]
        cook_once_bevorzugt: set[UUID] = set()
    else:
        im_budget = [
            r for r in filtered
            if r.cook_once_eat_twice and _recipe_minutes(r) <= _limit
        ]
        # S-02: Kochtage liegen auf Werktagen (Mo/Mi) und sollen das Budget
        # einhalten. BUG-4 (29.12.): Das Budget war ein HARTES Filter. Im
        # Produktivkatalog blieben dadurch zwei Cook-Once-Rezepte uebrig, von
        # denen eines ein Dip ist — also stand derselbe Wuerstchen-Eintopf an
        # JEDEM Montag des Januars. Jetzt ist es eine Reihenfolge: schnelle
        # Rezepte zuerst, die uebrigen bleiben als Vorrat erhalten. Ein
        # Kochtag darf ausnahmsweise laenger dauern (siehe G3 unten), sonst
        # leert sich der Vorrat wieder.
        cook_once_bevorzugt = {r.id for r in im_budget}
        # NUT-006: Solange es genug Kochtag-Rezepte im Werktagsbudget gibt,
        # gilt das Budget hart. Nur wenn der Vorrat sonst auf ein einziges
        # Gericht schrumpft (Produktivkatalog!), darf ein Kochtag laenger
        # dauern — sonst stand derselbe Eintopf an jedem Montag (BUG-4).
        cook_once_streng = len(im_budget) >= 2
        cook_once_ids = [r.id for r in im_budget]
        for r in filtered:
            if r.cook_once_eat_twice and r.id not in cook_once_bevorzugt:
                cook_once_ids.append(r.id)

    # S-13: Der Abwechslungs-Filter (letzte 4 Wochen) darf den Kochtag-Vorrat
    # nicht aushungern. Standen im Vormonat schon die meisten Cook-Once-Gerichte
    # im Plan, blieb oft nur EINES uebrig - das stand dann jede Woche an
    # denselben Tagen (Befund 01.12.2026: Wuerstchen-Eintopf 5x Mo+Di im
    # Dezember, obwohl der Vorrat 4 Gerichte hergab). Deshalb: wird der Vorrat
    # zu klein, die vom Abwechslungs-Rad entfernten Cook-Once-Rezepte wieder
    # zulassen (dieselben Sicherheitsfilter wie oben, nur ohne Recent-Sperre).
    if len(cook_once_ids) < 3 and recent_ids:
        erlaubt = {r.id for r in filtered}
        nachzuegler = [
            r for r in safety_pool
            if r.cook_once_eat_twice
            and r.id not in erlaubt
            and (_limit is None or _recipe_minutes(r) <= _limit)
        ]
        # Die Rezepte muessen auch im Wochen-Pool stehen - sonst findet die
        # Kochtag-Auswahl sie nicht (available_recipes kennt sie nicht) und es
        # bleibt bei einem einzigen Gericht (Befund 01.12.2026: pool=4, aber
        # nur 1 davon im Wochen-Pool).
        if nachzuegler:
            filtered = sorted(
                list(filtered) + nachzuegler, key=lambda r: str(r.id)
            )
        for r in nachzuegler:
            if r.id not in cook_once_ids:
                cook_once_ids.append(r.id)

    # S-13: Reicht der Vorrat nicht fuer zwei Paare pro Woche, lieber nur ein
    # Paar pro Woche einplanen als dasselbe Gericht zweimal pro Woche zeigen.
    if 0 < len(cook_once_ids) < num_weeks:
        cook_once_count = 1

    # ── Upsert: existierenden Plan für (household, month, year) wiederverwenden ──
    # Keine Duplikate: zugehörige WeeklyPlans/MealSlots/GroceryLists werden
    # gelöscht und neu erzeugt; der MonthlyPlan selbst behält seine plan_id.
    import datetime as _dt

    plan_repo = MonthlyPlanRepository(db)
    existing_plans = (
        await db.execute(
            select(MonthlyPlan)
            .where(
                MonthlyPlan.household_id == config.household_id,
                MonthlyPlan.month == config.month,
                MonthlyPlan.year == config.year,
            )
            .order_by(MonthlyPlan.generated_at.asc().nulls_first(), MonthlyPlan.id.asc())
        )
    ).scalars().all()

    created = not existing_plans
    if existing_plans:
        monthly = existing_plans[0]
        plan_ids = [p.id for p in existing_plans]
        # Abhängige Daten explizit löschen (bulk delete, kein ORM-Lazy-Load).
        await db.execute(
            delete(GroceryItem).where(
                GroceryItem.grocery_list_id.in_(
                    select(GroceryList.id).where(GroceryList.monthly_plan_id.in_(plan_ids))
                )
            )
        )
        await db.execute(
            delete(GroceryList).where(GroceryList.monthly_plan_id.in_(plan_ids))
        )
        await db.execute(
            delete(MealSlot).where(
                MealSlot.weekly_plan_id.in_(
                    select(WeeklyPlan.id).where(WeeklyPlan.monthly_plan_id.in_(plan_ids))
                )
            )
        )
        await db.execute(
            delete(WeeklyPlan).where(WeeklyPlan.monthly_plan_id.in_(plan_ids))
        )
        # Bereits vorhandene Duplikate (Altbestand) mit entfernen.
        duplicate_ids = plan_ids[1:]
        if duplicate_ids:
            await db.execute(delete(MonthlyPlan).where(MonthlyPlan.id.in_(duplicate_ids)))
        monthly.status = "draft"
        monthly.focus_tags = config.focus_tags or []
        monthly.generated_at = _dt.datetime.now(_dt.UTC)
        monthly.total_portions = config.total_portions
        await db.flush()
    else:
        monthly = await plan_repo.create(
            household_id=config.household_id,
            month=config.month,
            year=config.year,
            status="draft",
            focus_tags=config.focus_tags or [],
            generated_at=_dt.datetime.now(_dt.UTC),
            total_portions=config.total_portions,
        )

    # WeeklyPlans + MealSlots generieren
    week_repo = WeeklyPlanRepository(db)
    slot_repo = MealSlotRepository(db)

    from app.services.grocery_engine import (
        generate_and_persist_grocery_list,
        iso_year_week,
    )

    previous_week_ids: set[UUID] = set()
    profile = config.dietary_profile or {}
    shopping_frequency = profile.get("shopping_frequency")
    shopping_days = profile.get("shopping_days") or []
    supermarket = profile.get("preferred_supermarket")
    # "nach_bedarf" oder keine Angabe: EINE Master-Liste für den gesamten Monat.
    # Alle anderen Frequenzen (1x_woche, 2x_woche, mehrmals_woche): pro Woche eine Liste.
    is_master_list = shopping_frequency in (None, "", "nach_bedarf")
    all_slots_for_master: list = []
    # L-05: Bevorzugte Rezepte sollen haeufiger vorkommen, aber nicht jede
    # Woche. Ohne Deckel landete ein einziges "mag ich" fuenfmal im Monat.
    _pref_zaehler: dict = {}
    MAX_PREFERRED_PRO_MONAT = 2
    # B-04: Kuechen-Verteilung ueber den Monat, nicht pro Woche
    _kuechen_zaehler: dict = {}
    # S-03: Diaetklassen-Zaehler und Zielanteile ueber den ganzen Monat.
    _diaet_zaehler: dict[str, int] = {}
    _diaet_ziele = _diet_targets(config.dietary_profile)
    # S-02b: Cook-Once-Rezepte, die im Monat schon dran waren
    _cook_once_verwendet: set = set()
    _cook_once_letzte: set = set()
    # S-02c: Wie oft ein Cook-Once-Rezept im Monat als Kochtag diente
    _cook_once_einsaetze: dict = {}
    # S-02: Alle Rezepte, die im laufenden Monatsplan schon vorkamen -
    # verhindert Wiederholungen ueber die Wochen hinweg.
    _monat_verwendet: set = set()
    # SPR-038: Rezept-Familien + Hauptzutaten ueber den Monat nachhalten
    # (max. 1x/14 Tage bzw. max. 2 Tage in Folge).
    _vielfalt_state = _diversity_state()
    # S-08: Zaehler der tatsaechlich angelegten Wochen (Randwochen des
    # Vor-/Folgemonats werden uebersprungen).
    _woche_angelegt: int = 0
    # F4/BUG-2: Favoriten-Gedaechtnis ueber den Monat (Einsaetze je Rezept,
    # Woche des letzten Einsatzes).
    _favorit_einsaetze: dict = {}
    _favorit_letzte_woche: dict = {}

    for week_idx in range(num_weeks):
        # Pro Woche neu. Eine Liste ausserhalb der Schleife fuehrt dazu, dass
        # _festtags_slots_setzen die Slots der Vorwochen mit dem Datum der
        # aktuellen Woche bewertet - und dann Donnerstage im Dezember zu
        # Feiertagen erklaert.
        neue_slots: list = []
        week_start = first_day + timedelta(weeks=week_idx)
        # S-08/S-01: Ein Monatsplan enthaelt nur Tage seines eigenen Monats.
        # Bisher bekam ein Novemberplan die ISO-Woche ab 26.10. mit sechs
        # Oktober-Slots und die letzte Woche sechs Dezember-Slots (Befund:
        # "Plan 11/2026" lief vom 26.10. bis 06.12., 42 statt 30 Slots).
        if week_start + timedelta(days=6) < _erster or week_start > _letzter:
            continue
        # Nummerierung ohne Luecke: uebersprungene Randwochen zaehlen nicht mit.
        week_num = _woche_angelegt + 1
        _woche_angelegt += 1

        weekly = await week_repo.create(
            household_id=config.household_id,
            monthly_plan_id=monthly.id,
            week_number=week_num,
            start_date=week_start,
        )

        # Task 20/83: Balancede Slots mit Kategorie-Regeln, Abwechslungs-Shuffle
        # und erzwungener CookOnce-Einplanung.
        slot_dicts = generate_balanced_weekly_slots(
            cuisine_counter_start=_kuechen_zaehler,
            cook_once_verwendet=_cook_once_verwendet,
            cook_once_einsaetze=_cook_once_einsaetze,
            cook_once_bevorzugt=cook_once_bevorzugt,
            cook_once_streng=cook_once_streng,
            cook_once_letzte=_cook_once_letzte,
            month_used_ids=_monat_verwendet,
            diet_counter=_diaet_zaehler,
            diet_targets=_diaet_ziele,
            week_number=week_num,
            start_date=week_start,
            available_recipes=filtered,
            cook_once_ids=cook_once_ids,
            recipe_map=recipe_map,
            total_portions=config.total_portions,
            weekday_max_minutes=_weekday_time_limit(config.dietary_profile),
            cuisines=_preferred_cuisines(config.dietary_profile),
            previous_week_ids=previous_week_ids,
            cook_once_enabled=cook_once_enabled,
            cook_once_count=cook_once_count,
            preferred_ids=week_preferred_ids(
                config, _pref_zaehler, MAX_PREFERRED_PRO_MONAT
            ),
            favorite_ids=set(config.favorite_recipe_ids),
            # F4/BUG-3: Deckel nach der echten Wochenlänge, nicht fest 2.
            favorite_cap=_favoriten_deckel(week_start, _erster, _letzter),
            # F4/BUG-2: Monatsgedaechtnis ueber alle Wochen weiterreichen.
            favorite_usage=_favorit_einsaetze,
            favorite_last_week=_favorit_letzte_woche,
            # F4/BUG-3: nur Tage des Zielmonats bekommen Favoriten.
            days_in_month={
                d
                for d in range(1, 8)
                if _erster <= week_start + timedelta(days=d - 1) <= _letzter
            },
            # "Neu generieren" wuerfelt hier eine Variante - sonst kaeme wegen
            # des deterministischen Seeds exakt derselbe Monatsplan heraus.
            variant=getattr(config, "variant_seed", 0),
            diversity_state=_vielfalt_state,
            nutrition_rank=vorliebe_rang or None,
        )

        # S-08: Randwochen enthalten Tage des Vor-/Folgemonats (die Woche
        # beginnt montags). Nur Slots des Zielmonats anlegen, sonst zeigt der
        # Monatsplan fremde Tage und die Einkaufsliste kauft sie mit.
        slot_dicts = [
            sd for sd in slot_dicts if _erster <= sd["date"] <= _letzter
        ]
        # Paare aus Kochtag + Reste-Tag duerfen nicht zerreissen: fehlt der
        # Partner wegen der Monatsgrenze, wird aus dem Reste-Tag ein normaler
        # Slot (sonst haette der Plan einen "Reste"-Tag ohne Kochtag).
        tage_im_monat = {sd["day_of_week"] for sd in slot_dicts}
        bereinigt: list[dict] = []
        for sd in slot_dicts:
            tag = sd["day_of_week"]
            if sd.get("is_repeat") and (tag - 1) not in tage_im_monat:
                # Aus dem Reste-Tag wird ein normaler Slot: halbe Menge
                # (der Reste-Slot traegt den doppelten Kochtag-Wert) und als
                # verbrauchtes Cook-Once-Rezept markieren, damit es im Monat
                # nicht noch einmal als Paar auftaucht.
                sd = {
                    **sd,
                    "is_repeat": False,
                    "cook_once_tag": False,
                    "cook_once_broken": True,
                    "servings_multiplier": sd["servings_multiplier"] / 2,
                }
            elif sd.get("cook_once_tag") and (tag + 1) not in tage_im_monat:
                sd = {
                    **sd,
                    "cook_once_tag": False,
                    "cook_once_broken": True,
                    "servings_multiplier": sd["servings_multiplier"] / 2,
                }
            bereinigt.append(sd)
        slot_dicts = bereinigt

        for sd in slot_dicts:
            slot = await slot_repo.create(
                weekly_plan_id=weekly.id,
                day_of_week=sd["day_of_week"],
                date=sd.get("date"),
                meal_type=sd["meal_type"],
                recipe_id=sd["recipe_id"],
                servings_multiplier=sd["servings_multiplier"],
                is_repeat=sd["is_repeat"],
            )
            all_slots_for_master.append(slot)
            neue_slots.append(slot)

        # L-04: An Feiertagen steht kein Alltagsgericht im Plan.
        # Aus dem gefilterten Pool: Ernaehrungsform, Allergene, Saison und
        # Zeitbudget gelten auch an Feiertagen. Aus dem Gesamtkatalog kamen
        # vegetarische Haushalte zwangsweise an Fleischgerichte.
        _festtags_slots_setzen(weekly, neue_slots, filtered)

        if not is_master_list:
            # Einkaufsliste je Woche mit echter ISO-Kalenderwoche erzeugen.
            # Task 85: Bei gesetzten shopping_days wird die Woche in Segmente
            # geteilt (ein Einkaufstag startet ein neues Segment).
            await db.flush()
            weekly_with_slots = (
                await db.execute(
                    select(WeeklyPlan)
                    .where(WeeklyPlan.id == weekly.id)
                    .options(selectinload(WeeklyPlan.meal_slots))
                )
            ).scalars().first()
            if weekly_with_slots is not None:
                from types import SimpleNamespace
                from typing import cast as _cast
                segments = _segment_slots_by_shopping_days(
                    weekly_with_slots.meal_slots, shopping_days
                )
                # Eine Quelle der Wahrheit für KW + ISO-Jahr (Task 74/75) –
                # derselbe Helfer wie im Swap-Pfad.
                _iso_year, week_iso = iso_year_week(week_start)
                for segment_label, seg_slots in segments:
                    dummy_plan = _cast(WeeklyPlan, SimpleNamespace(meal_slots=seg_slots))
                    await generate_and_persist_grocery_list(
                        dummy_plan, db,
                        household_id=config.household_id,
                        monthly_plan_id=monthly.id,
                        week_number=week_iso,
                        supermarket=supermarket,
                        segment_label=segment_label,
                    )

        if slot_dicts:
            _kuechen_zaehler = slot_dicts[-1].get("cuisine_counter", _kuechen_zaehler)
            _cook_once_letzte = {
                _sd["recipe_id"]
                for _sd in slot_dicts
                if _sd.get("cook_once_tag")
            }
            for _sd in slot_dicts:
                if _sd.get("cook_once_tag") or _sd.get("cook_once_broken"):
                    _cook_once_verwendet.add(_sd["recipe_id"])
                    _cook_once_einsaetze[_sd["recipe_id"]] = (
                        _cook_once_einsaetze.get(_sd["recipe_id"], 0) + 1
                    )
            _monat_verwendet.update(sd["recipe_id"] for sd in slot_dicts)

        for sd in slot_dicts:
            if sd["recipe_id"] in config.preferred_recipe_ids:
                _pref_zaehler[sd["recipe_id"]] = _pref_zaehler.get(sd["recipe_id"], 0) + 1

        previous_week_ids = {sd["recipe_id"] for sd in slot_dicts}

    if is_master_list:
        # Master-Liste: alle Slots des Monats in einer Einkaufsliste zusammenfassen.
        await db.flush()
        await _generate_and_persist_master_grocery_list(
            all_slots_for_master, db,
            household_id=config.household_id,
            monthly_plan_id=monthly.id,
            supermarket=supermarket,
        )

    await db.refresh(monthly)
    # Flag für die API-Response (created=false / updated=true bei Upsert)
    monthly.was_created = created
    return monthly


# ─── Legacy: In-Memory-Generierung (für bestehende Tests) ────────────────

def generate_monthly_plan(config: GeneratorConfig) -> dict:
    """Generiert einen kompletten Monatsplan als Dict-Struktur (In-Memory).

    Legacy-Funktion für bestehende Tests. Nutzt keine DB.
    """
    import calendar
    num_weeks = weeks_in_month(config.month, config.year)
    # F-03: Woche 1 beginnt am Montag, nicht am Monatsersten.
    _erster = date(config.year, config.month, 1)
    first_day = _erster - timedelta(days=_erster.weekday())

    weeks = []
    for week_idx in range(num_weeks):
        week_start = first_day + timedelta(weeks=week_idx)
        week_num = week_idx + 1

        cook_once = config.recipe_ids[:config.cook_once_eat_twice_count] if config.cook_once_eat_twice_count > 0 else []

        slot_dicts = generate_weekly_plan_skeleton(
            week_number=week_num,
            start_date=week_start,
            recipe_ids=config.recipe_ids,
            cook_once_recipe_ids=cook_once,
        )["meal_slots"]

        weeks.append({
            "week_number": week_num,
            "start_date": week_start,
            "meal_slots": slot_dicts,
        })

    return {
        "month": config.month,
        "year": config.year,
        "weeks": weeks,
    }