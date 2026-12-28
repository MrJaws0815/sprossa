"""SPR-049/SPR-046: Rezept-Katalog-Routen (Liste + Detail).

Diese Datei uebernimmt die beiden GET-Routen aus `family.py`, damit die
Rezept-Suche/Detailantwort unabhaengig vom Family-Router gepflegt werden kann
(dort bleibt alles andere). Der Router wird in `main.py` VOR dem Family-Router
registriert, damit die Pfade /recipes und /recipes/{id} hier aufloesen.

Aenderungen gegenueber der alten Liste:
 - SPR-046: serverseitige Suche `q` ueber Titel UND Zutaten, Mehrfach-`tags`,
   `without_allergens` (Ausschluss ueber das kanonische `allergens`-Feld) und
   `max_time`; alles UND-verknuepft. Ohne Parameter identische Antwort.
 - SPR-049: das Detail liefert `allergens`/`allergen_labels` explizit
   (RecipeDetailOut) statt der leeren Defaults.
"""
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user_id
from app.core.ownership import get_user_households
from app.models.database import RecipeFavorite
from app.repositories.recipe import RecipeRepository
from app.schemas.api import RecipeDetailOut, RecipeNutritionOut, RecipeOut

# NUT-003: Ab dieser Abdeckung gelten Naehrwerte als belastbar. Darunter sagt
# die Oberflaeche „noch nicht verfuegbar" statt einer Scheingenauigkeit, und
# die Planung behandelt das Rezept neutral.
NAEHRWERT_SCHWELLE = 0.8
from app.services.enrich import allergene_anzeigen, tags_anzeigen

router = APIRouter(tags=["recipes"])


def _recipe_out(recipe, is_favorite: bool = False) -> RecipeOut:
    """Listen-Darstellung eines Rezepts (ohne Zutaten)."""
    return RecipeOut(
        id=recipe.id,
        title=recipe.title,
        description=recipe.description,
        image_url=recipe.image_url,
        servings=recipe.servings,
        prep_time_minutes=recipe.prep_time_minutes,
        cook_time_minutes=recipe.cook_time_minutes,
        difficulty=recipe.difficulty,
        instructions=recipe.instructions,
        kid_friendly_tip=recipe.kid_friendly_tip,
        cook_once_eat_twice=recipe.cook_once_eat_twice,
        tags=list(recipe.tags or []),
        tag_labels=tags_anzeigen(list(recipe.tags or [])),
        allergens=list(recipe.allergens or []),
        allergen_labels=allergene_anzeigen(list(recipe.allergens or [])),
        created_at=recipe.created_at,
        is_favorite=is_favorite,
        is_own=bool(getattr(recipe, "is_user_created", False)),
        source="household" if getattr(recipe, "is_user_created", False) else "catalog",
        role=getattr(recipe, "recipe_role", "main") or "main",
        image_source=getattr(recipe, "image_source", None),
        # REZ-018: strukturierte Zubereitung
        steps=list(getattr(recipe, "steps", None) or []),
    )


@router.get("/recipes", response_model=list[RecipeOut])
async def list_recipes(
    planned_only: bool = False,
    search: Optional[str] = None,
    difficulty: Optional[str] = None,
    max_time: Optional[int] = None,
    tag: Optional[str] = None,
    q: Optional[str] = Query(None, description="Token-Suche ueber Titel und Zutaten"),
    tags: list[str] = Query(default=[], description="Mehrfach, alle muessen passen"),
    without_allergens: list[str] = Query(
        default=[], description="Rezepte mit diesen Allergenen ausschliessen"
    ),
    favorites_only: bool = False,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Listet Rezepte, optional gefiltert.

    Alle Filter sind UND-verknuepft. Ohne Parameter kommt die bisherige
    Gesamtmenge (abwaertskompatibel).
    """
    repo = RecipeRepository(db)
    households = await get_user_households(db, user_id)
    household_ids = [h.id for h in households]
    # F4: Favoriten des Haushalts in einem Rutsch laden (kein N+1).
    favoriten: set = set()
    if household_ids:
        favoriten = {
            rid
            for (rid,) in (
                await db.execute(
                    select(RecipeFavorite.recipe_id).where(
                        RecipeFavorite.household_id.in_(household_ids)
                    )
                )
            ).all()
        }
    recipes = await repo.list_filtered(
        household_ids=household_ids,
        planned_only=planned_only,
        search=search,
        difficulty=difficulty,
        max_time=max_time,
        tag=tag,
        q=q,
        tags=tags,
        without_allergens=without_allergens,
    )
    if favorites_only:
        recipes = [r for r in recipes if r.id in favoriten]
    return [_recipe_out(r, is_favorite=r.id in favoriten) for r in recipes]


@router.get("/recipes/{rid}", response_model=RecipeDetailOut)
async def get_recipe(
    rid: UUID,
    multiplier: float = Query(1.0, ge=0.1, le=20),
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Einzelrezept inklusive Zutaten und Allergenen (SPR-049)."""
    repo = RecipeRepository(db)
    recipe = await repo.get_with_ingredients(rid)
    if not recipe:
        raise HTTPException(status_code=404)
    households = await get_user_households(db, user_id)
    ist_favorit = False
    if households:
        ist_favorit = (
            await db.execute(
                select(RecipeFavorite.id).where(
                    RecipeFavorite.recipe_id == rid,
                    RecipeFavorite.household_id.in_([h.id for h in households]),
                )
            )
        ).scalar_one_or_none() is not None
    scaled_servings = round(recipe.servings * multiplier, 1)
    allergens = list(recipe.allergens or [])

    # F3: Naehrwerte je Portion. Aus dem Cache; fehlt er (Altbestand, gerade
    # angelegtes Rezept), wird einmal gerechnet und abgelegt.
    from app.services.nutrition import rezept_naehrwerte_berechnen, rezept_naehrwerte_laden

    naehrwerte = await rezept_naehrwerte_laden(db, recipe.id)
    if naehrwerte is None:
        naehrwerte = await rezept_naehrwerte_berechnen(db, recipe)

    # NUT-003: Unter 80 % Abdeckung keine Zahlen. Ein Rezept mit 10 % der
    # Zutaten belegt zeigte sonst gross „21,8 kcal" — eine Zahl, die niemand
    # als Schaetzung erkennt, und die Planung waehlte danach aus.
    if naehrwerte and float(naehrwerte.get("coverage") or 0) < NAEHRWERT_SCHWELLE:
        naehrwerte = {
            **naehrwerte,
            "kcal_per_serving": None,
            "protein_per_serving": None,
            "carbs_per_serving": None,
            "fat_per_serving": None,
            "is_estimate": True,
        }
    return RecipeDetailOut(
        id=recipe.id,
        title=recipe.title,
        description=recipe.description,
        image_url=recipe.image_url,
        servings=scaled_servings,
        prep_time_minutes=recipe.prep_time_minutes,
        cook_time_minutes=recipe.cook_time_minutes,
        difficulty=recipe.difficulty,
        instructions=recipe.instructions,
        kid_friendly_tip=recipe.kid_friendly_tip,
        cook_once_eat_twice=recipe.cook_once_eat_twice,
        tags=list(recipe.tags or []),
        tag_labels=tags_anzeigen(list(recipe.tags or [])),
        allergens=allergens,
        allergen_labels=allergene_anzeigen(allergens),
        ingredients=[
            {
                "id": ri.id,
                "ingredient_id": ri.ingredient_id,
                "ingredient_name": ri.ingredient.name if ri.ingredient else None,
                "name": ri.ingredient.name if ri.ingredient else None,
                "category": ri.ingredient.category if ri.ingredient else None,
                "quantity": round(ri.quantity * multiplier, 2) if ri.quantity else ri.quantity,
                "unit": ri.unit,
                "is_optional": ri.is_optional,
                "substitution_note": ri.substitution_note,
            }
            for ri in (recipe.ingredients or [])
        ],
        created_at=recipe.created_at,
        is_favorite=ist_favorit,
        is_own=bool(getattr(recipe, "is_user_created", False)),
        source="household" if getattr(recipe, "is_user_created", False) else "catalog",
        role=getattr(recipe, "recipe_role", "main") or "main",
        image_source=getattr(recipe, "image_source", None),
        # REZ-018: strukturierte Zubereitung
        steps=list(getattr(recipe, "steps", None) or []),
        # F3: Naehrwerte je Portion (oben geladen bzw. gerechnet)
        nutrition=RecipeNutritionOut(**naehrwerte) if naehrwerte else None,
    )