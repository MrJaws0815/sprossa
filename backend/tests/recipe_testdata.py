"""Gemeinsame Testdaten fuer SPR-049 (Detail-Allergene) und SPR-046 (Filter).

Drei Rezepte in der leeren pytest-Datenbank:
 - Käsespätzle: Tags schnell+vegetarisch, Allergene gluten+milch, 30 Min
 - Hähnchen-Curry: Tag schnell, Allergen milch, 40 Min, "Käse"/"Kokosmilch"
   nur in den Zutaten
 - Apfelmus: keine Allergene, 15 Min, Zutat "Äpfel"
"""
from __future__ import annotations

import uuid

import pytest

from app.models.database import (
    Household, Ingredient, Recipe, RecipeIngredient, User,
)

USER_ID = uuid.uuid4()
HH_ID = uuid.uuid4()

REZEPTE: dict[str, dict] = {
    "Käsespätzle mit Röstzwiebeln": dict(
        tags=["schnell", "vegetarisch"], allergens=["gluten", "milch"],
        prep=10, cook=20, zutaten=["Spätzle", "Käse", "Röstzwiebeln"],
    ),
    "Hähnchen-Curry": dict(
        tags=["schnell"], allergens=["milch"],
        prep=10, cook=30, zutaten=["Hähnchenbrust", "Kokosmilch", "Käse"],
    ),
    "Apfelmus selbst gemacht": dict(
        tags=[], allergens=[], prep=5, cook=10, zutaten=["Äpfel"],
    ),
}

ZUTATEN = {
    "Spätzle": "beilage", "Käse": "milchprodukt", "Röstzwiebeln": "gemuese",
    "Hähnchenbrust": "fleisch", "Kokosmilch": "milchprodukt", "Äpfel": "obst",
}


@pytest.fixture
async def daten():
    """Legt User/Haushalt + 3 Rezepte an und raeumt danach auf."""
    from sqlalchemy import delete

    from app.core.database import async_session_factory

    rezepte = {}
    async with async_session_factory() as db:
        db.add(User(id=USER_ID, email=f"spr-{USER_ID.hex[:8]}@example.de",
                    password_hash="x", display_name="SPR-Test"))
        db.add(Household(id=HH_ID, name="SPR-Test", user_id=USER_ID, dietary_profile={}))
        zutaten = {}
        for name, cat in ZUTATEN.items():
            i = Ingredient(id=uuid.uuid4(), name=name, category=cat)
            db.add(i)
            zutaten[name] = i
        await db.flush()

        for titel, daten_satz in REZEPTE.items():
            r = Recipe(
                id=uuid.uuid4(), household_id=HH_ID, title=titel,
                description=titel, servings=4,
                prep_time_minutes=daten_satz["prep"],
                cook_time_minutes=daten_satz["cook"],
                difficulty="easy", instructions="1. Kochen.",
                cook_once_eat_twice=False,
                tags=daten_satz["tags"], allergens=daten_satz["allergens"],
            )
            db.add(r)
            for z in daten_satz["zutaten"]:
                db.add(RecipeIngredient(
                    id=uuid.uuid4(), recipe_id=r.id, ingredient_id=zutaten[z].id,
                    quantity=1, unit="Stück",
                ))
            rezepte[titel] = r
        await db.commit()

    try:
        yield rezepte
    finally:
        ids = [r.id for r in rezepte.values()]
        async with async_session_factory() as db:
            await db.execute(delete(RecipeIngredient).where(
                RecipeIngredient.recipe_id.in_(ids)))
            await db.execute(delete(Recipe).where(Recipe.id.in_(ids)))
            await db.execute(delete(Ingredient).where(
                Ingredient.name.in_(list(ZUTATEN.keys()))))
            await db.execute(delete(Household).where(Household.id == HH_ID))
            await db.execute(delete(User).where(User.id == USER_ID))
            await db.commit()
