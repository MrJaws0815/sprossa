#!/usr/bin/env python3
"""Importiert eine Rezept-JSON-Datei (gleiches Schema wie recipes_sammlung.json).

Unterschied zu seed_new_recipes.py: der Dateipfad ist ein Argument und das
Feld `allergens` wird mitgeschrieben (S-04: Allergene aus dem Rezeptdatensatz
statt leer).

Aufruf:
    MM_DATABASE_URL=... python seed_recipes_file.py seed_data/recipes_winter_co_2026.json
"""
import asyncio
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select

from app.core.database import async_session_factory
from app.models.database import Household, Ingredient, Recipe, RecipeIngredient
from app.repositories.base import BaseRepository


async def import_file(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    print(f"Datei: {path} ({len(data)} Rezepte)")

    async with async_session_factory() as session:
        recipe_repo = BaseRepository(session, Recipe)
        ing_repo = BaseRepository(session, Ingredient)

        existing_titles = {
            r.lower().strip() for r in (await session.execute(select(Recipe.title))).scalars()
        }
        hh = (await session.execute(select(Household).limit(1))).scalar_one_or_none()
        if hh is None:
            print("Kein Haushalt vorhanden – Abbruch.")
            return
        existing_ingredients = {
            i.name.lower(): i for i in (await session.execute(select(Ingredient))).scalars()
        }

        neu = uebersprungen = neue_zutaten = 0
        for rd in data:
            titel = rd["title"].strip()
            if titel.lower() in existing_titles:
                uebersprungen += 1
                continue

            recipe = Recipe(
                household_id=hh.id,
                title=titel,
                description=rd.get("description", ""),
                servings=rd.get("servings", 4),
                prep_time_minutes=rd.get("prep_time_minutes"),
                cook_time_minutes=rd.get("cook_time_minutes"),
                difficulty=rd.get("difficulty", "easy"),
                instructions=rd.get("instructions", ""),
                source=rd.get("source", "Sprossa Content"),
                kid_friendly_tip=rd.get("kid_friendly_tip"),
                cook_once_eat_twice=rd.get("cook_once_eat_twice", False),
                tags=rd.get("tags", []),
                allergens=rd.get("allergens", []),
                recipe_role=rd.get("recipe_role", "main"),
                is_public=rd.get("is_public", True),
            )
            session.add(recipe)
            await session.flush()

            for ing_data in rd.get("ingredients", []):
                name = ing_data["name"].strip()
                key = name.lower()
                if key not in existing_ingredients:
                    ing = Ingredient(
                        name=name,
                        category=ing_data.get("category", "other"),
                        unit_default=ing_data.get("unit", "g"),
                    )
                    session.add(ing)
                    await session.flush()
                    existing_ingredients[key] = ing
                    neue_zutaten += 1
                session.add(
                    RecipeIngredient(
                        recipe_id=recipe.id,
                        ingredient_id=existing_ingredients[key].id,
                        quantity=ing_data.get("quantity", 1),
                        unit=ing_data.get("unit", "g"),
                    )
                )

            existing_titles.add(titel.lower())
            neu += 1

        await session.commit()
        gesamt = (await session.execute(select(Recipe))).scalars().all()
        print(f"Neu importiert: {neu} · uebersprungen: {uebersprungen} · "
              f"neue Zutaten: {neue_zutaten} · Rezepte in DB: {len(gesamt)}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Aufruf: python seed_recipes_file.py <datei.json> [--dry-run]")
        raise SystemExit(2)
    asyncio.run(import_file(Path(sys.argv[1]).resolve()))
