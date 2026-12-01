"""Importiert neue Rezepte aus JSON-Dateien in den Katalog.

Aufruf (im Backend-Container, MM_DATABASE_URL zeigt auf die Ziel-DB):

    python /app/scripts/import_recipes.py --dry-run /tmp/recipes_*.json
    python /app/scripts/import_recipes.py --apply   /tmp/recipes_*.json

Prueft vor dem Schreiben: Pflichtfelder, Zeiten, Tag-/Allergen-Vokabular,
Kategorien, Einheiten, Dubletten (Titel bereits vorhanden).
Ohne --apply wird nichts geschrieben, nur der Pruefbericht ausgegeben.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import uuid
from datetime import datetime, timezone

sys.path.insert(0, "/app")

from sqlalchemy import func, select  # noqa: E402

from app.core.database import async_session_factory  # noqa: E402
from app.models.database import Ingredient, Recipe, RecipeIngredient  # noqa: E402

import asyncio  # noqa: E402

# Haushalt, dem neue Katalogrezepte gehoeren. Ueber MM_KATALOG_HOUSEHOLD
# setzbar; sonst wird der Haushalt mit den meisten Rezepten genommen (das ist
# der Katalog - in Produktion "Sprossa Katalog", in der Testinstanz
# "Familie Sprossa").
KATALOG_HAUSHALT = (
    uuid.UUID(os.environ["MM_KATALOG_HOUSEHOLD"])
    if os.environ.get("MM_KATALOG_HOUSEHOLD")
    else None
)

TAGS = {
    "cook_once", "familie", "kinderfreundlich", "schnell", "saisonal",
    "winter", "herbst", "fruehling", "sommer",
    "deutsch", "italienisch", "asiatisch", "mexikanisch", "orientalisch",
    "amerikanisch", "vegetarisch", "vegan", "fleisch", "fisch",
    "meal_prep", "beilage", "salat", "suppe", "eintopf",
}
ALLERGENE = {
    "gluten", "milch", "ei", "soja", "sesam", "sulfite", "fisch", "senf",
    "schalenfruechte", "erdnuss", "krebstiere", "sellerie", "weichtiere",
}
KATEGORIEN = {
    "Vorrat & Konserven", "Gemüse", "Gewürze", "Milchprodukte & Eier",
    "Fleisch", "Fisch", "Sonstiges", "Backwaren", "Obst", "Tiefkühl",
    "Getränke",
}
EINHEITEN = {
    "g", "kg", "ml", "l", "Stück", "Zehe", "EL", "TL", "Prise", "Bund",
    "Dose", "Packung", "Scheibe", "Becher",
}


_STOPP = {"mit", "und", "der", "die", "das", "im", "in", "aus", "auf", "von",
          "fuer", "für", "mit", "vom", "zu", "an", "am"}


def _tokens(titel: str) -> set[str]:
    return {
        w.strip(",-–()").lower()
        for w in titel.split()
        if len(w) > 2 and w.strip(",-–()").lower() not in _STOPP
    }


def naehe_zu_bestand(titel: str, bestand: list[str]) -> str | None:
    """Meldet einen sehr aehnlichen vorhandenen Titel (>=3 gemeinsame Woerter)."""
    meine = _tokens(titel)
    for vorhanden in bestand:
        if len(meine & _tokens(vorhanden)) >= 3:
            return vorhanden
    return None


def pruefe(r: dict, vorhandene_titel: set[str]) -> list[str]:
    fehler: list[str] = []
    titel = (r.get("title") or "").strip()
    if not titel:
        fehler.append("title fehlt")
    elif len(titel) > 60:
        fehler.append(f"title zu lang ({len(titel)})")
    elif titel.lower() in vorhandene_titel:
        fehler.append("Titel existiert bereits")
    if not r.get("description"):
        fehler.append("description fehlt")
    if int(r.get("servings") or 0) != 4:
        fehler.append("servings muss 4 sein")
    prep = int(r.get("prep_time_minutes") or 0)
    cook = int(r.get("cook_time_minutes") or 0)
    if prep <= 0 or cook < 0 or prep + cook <= 0:
        fehler.append("Zeiten fehlen")
    if prep + cook > 90:
        fehler.append(f"Gesamtzeit unrealistisch ({prep + cook} Min)")
    if r.get("difficulty") not in ("easy", "medium"):
        fehler.append("difficulty muss easy|medium sein")
    if len(r.get("instructions") or "") < 80:
        fehler.append("instructions zu kurz")
    unbekannt = set(r.get("tags") or []) - TAGS
    if unbekannt:
        fehler.append(f"unbekannte Tags: {sorted(unbekannt)}")
    unbekannt_a = set(r.get("allergens") or []) - ALLERGENE
    if unbekannt_a:
        fehler.append(f"unbekannte Allergene: {sorted(unbekannt_a)}")
    zutaten = r.get("ingredients") or []
    if len(zutaten) < 4:
        fehler.append("zu wenige Zutaten (<4)")
    for z in zutaten:
        if not z.get("name"):
            fehler.append("Zutat ohne Namen")
        try:
            if float(z.get("quantity") or 0) <= 0:
                fehler.append(f"Zutat {z.get('name')}: Menge <= 0")
        except (TypeError, ValueError):
            fehler.append(f"Zutat {z.get('name')}: Menge keine Zahl")
        if z.get("unit") not in EINHEITEN:
            fehler.append(f"Zutat {z.get('name')}: Einheit {z.get('unit')!r}")
        if z.get("category") not in KATEGORIEN:
            fehler.append(f"Zutat {z.get('name')}: Kategorie {z.get('category')!r}")
    if r.get("cook_once_eat_twice") and prep + cook > 60:
        fehler.append("Kochtag-Rezept ueber 60 Minuten")
    return fehler


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dateien", nargs="+", help="JSON-Dateien (Glob erlaubt)")
    ap.add_argument("--apply", action="store_true", help="wirklich schreiben")
    args = ap.parse_args()

    pfade: list[str] = []
    for muster in args.dateien:
        pfade.extend(sorted(glob.glob(muster)))

    rezepte: list[dict] = []
    for p in pfade:
        with open(p, encoding="utf-8") as fh:
            daten = json.load(fh)
        print(f"  {p}: {len(daten)} Rezepte")
        rezepte.extend(daten)

    async with async_session_factory() as db:
        global KATALOG_HAUSHALT
        if KATALOG_HAUSHALT is None:
            zeile = (
                await db.execute(
                    select(Recipe.household_id, func.count())
                    .group_by(Recipe.household_id)
                    .order_by(func.count().desc())
                    .limit(1)
                )
            ).first()
            if zeile is None:
                print("Kein Haushalt mit Rezepten gefunden - Abbruch")
                return
            KATALOG_HAUSHALT = zeile[0]
            print(f"Ziel-Haushalt (Katalog): {KATALOG_HAUSHALT}")

        vorhandene = {
            (t or "").strip().lower()
            for t in (await db.execute(select(Recipe.title))).scalars().all()
        }
        bestand = [t for t in (await db.execute(select(Recipe.title))).scalars().all() if t]
        gesehen: set[str] = set()
        gueltig: list[dict] = []
        for r in rezepte:
            fehler = pruefe(r, vorhandene | gesehen)
            if fehler:
                print(f"  ✗ {r.get('title')!r}: {'; '.join(fehler)}")
                continue
            aehnlich = naehe_zu_bestand(r["title"], bestand)
            if aehnlich:
                print(f"  ~ {r['title']!r} aehnelt '{aehnlich}' - bitte pruefen")
            gesehen.add(r["title"].strip().lower())
            gueltig.append(r)

        print(f"\n{len(gueltig)} von {len(rezepte)} Rezepten gueltig")
        if not args.apply:
            for r in gueltig:
                print(f"  ✓ {r['title']} ({r['prep_time_minutes']}+{r['cook_time_minutes']} Min, "
                      f"{r.get('recipe_role', 'main')}, Kochtag={bool(r.get('cook_once_eat_twice'))})")
            print("\nTrockenlauf - nichts geschrieben (--apply zum Schreiben)")
            return

        # Zutaten-Index (Name in Kleinschreibung -> Ingredient)
        zutaten = {
            i.name.strip().lower(): i
            for i in (await db.execute(select(Ingredient))).scalars().all()
        }
        neu_zutaten = 0
        for r in gueltig:
            rid = uuid.uuid4()
            db.add(Recipe(
                id=rid,
                household_id=KATALOG_HAUSHALT,
                title=r["title"].strip(),
                description=r.get("description"),
                servings=4,
                prep_time_minutes=r["prep_time_minutes"],
                cook_time_minutes=r["cook_time_minutes"],
                difficulty=r.get("difficulty", "easy"),
                instructions=r.get("instructions"),
                source="Sprossa Katalog-Erweiterung 12/2026",
                is_public=True,
                kid_friendly_tip=r.get("kid_friendly_tip"),
                cook_once_eat_twice=bool(r.get("cook_once_eat_twice")),
                tags=r.get("tags") or [],
                recipe_role=r.get("recipe_role", "main"),
                allergens=r.get("allergens") or [],
                created_at=datetime.now(timezone.utc),
            ))
            for z in r["ingredients"]:
                schluessel = z["name"].strip().lower()
                ing = zutaten.get(schluessel)
                if ing is None:
                    ing = Ingredient(
                        id=uuid.uuid4(),
                        name=z["name"].strip(),
                        category=z["category"],
                        unit_default=z["unit"],
                    )
                    db.add(ing)
                    zutaten[schluessel] = ing
                    neu_zutaten += 1
                db.add(RecipeIngredient(
                    id=uuid.uuid4(),
                    recipe_id=rid,
                    ingredient_id=ing.id,
                    quantity=float(z["quantity"]),
                    unit=z["unit"],
                    is_optional=False,
                    pre_processed=False,
                ))
        await db.commit()
        print(f"\n{len(gueltig)} Rezepte geschrieben, {neu_zutaten} neue Zutaten angelegt.")


asyncio.run(main())
