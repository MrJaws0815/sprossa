"""AP-08: Öffentliche Lese-Endpunkte für teilbare, server-gerenderte Seiten.

Warum eigener Router ohne Auth:
Der Bring!-Parser und Suchmaschinen holen die Seite **serverseitig** ohne
Session-Cookie. Die Rezeptseite im App-Client lädt ihre Daten per JS – ein dort
injiziertes `schema.org`-Markup sieht der Parser nie. Diese Endpunkte liefern
deshalb ausschließlich Katalogdaten (kein Haushaltsbezug, keine Nutzerdaten,
keine Plan-/Einkaufsdaten), damit eine öffentliche Seite daraus echtes
server-gerendertes JSON-LD bauen kann.

Abgrenzung: Bewertungen, Vorrats- und Einkaufsdaten bleiben authentifiziert.
"""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.repositories.recipe import RecipeRepository

router = APIRouter(tags=["public"])


@router.get("/public/recipes/{rid}")
async def public_recipe(
    rid: UUID,
    multiplier: float = Query(1.0, ge=0.1, le=20),
    db: AsyncSession = Depends(get_db),
):
    """Katalogdaten eines Rezepts ohne Anmeldung (für Bring!-Import/SEO)."""
    repo = RecipeRepository(db)
    recipe = await repo.get_with_ingredients(rid)
    if not recipe:
        raise HTTPException(status_code=404, detail="Rezept nicht gefunden")

    ingredient_rows = []
    for ri in recipe.ingredients or []:
        name = ri.ingredient.name if ri.ingredient else None
        if not name:
            continue
        ingredient_rows.append(
            {
                "name": name,
                "quantity": round(ri.quantity * multiplier, 2) if ri.quantity else None,
                "unit": ri.unit,
                "is_optional": bool(ri.is_optional),
            }
        )

    return {
        "id": str(recipe.id),
        "title": recipe.title,
        "description": recipe.description,
        "image_url": recipe.image_url,
        "servings": round(recipe.servings * multiplier, 1),
        "base_servings": recipe.servings,
        "prep_time_minutes": recipe.prep_time_minutes,
        "cook_time_minutes": recipe.cook_time_minutes,
        "difficulty": recipe.difficulty,
        "tags": list(recipe.tags or []),
        "ingredients": ingredient_rows,
    }


@router.get("/public/grocery-lists/{slug}")
async def public_grocery_list(slug: str, db: AsyncSession = Depends(get_db)):
    """Freigegebene Einkaufsliste (nur mit gesetztem `share_slug`).

    Liefert ausschließlich Artikel (Name, Menge, Einheit) und die Wochenangabe –
    keine Haushalts-, Nutzer- oder Planbezüge. Grundlage der Bring!-Importseite.
    """
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    from app.models.database import GroceryItem, GroceryList

    liste = (
        await db.execute(
            select(GroceryList)
            .options(selectinload(GroceryList.items).selectinload(GroceryItem.ingredient))
            .where(GroceryList.share_slug == slug)
        )
    ).scalar_one_or_none()
    if liste is None:
        raise HTTPException(status_code=404, detail="Liste nicht freigegeben")

    artikel = []
    for item in liste.items or []:
        if item.ingredient is None:
            continue
        artikel.append(
            {
                "name": item.ingredient.name,
                "quantity": item.quantity_total,
                "unit": item.unit,
                "is_optional": False,
            }
        )
    artikel.sort(key=lambda a: str(a["name"] or "").lower())

    return {
        "slug": slug,
        "week_number": liste.week_number,
        "is_master_list": bool(liste.is_master_list),
        "label": (
            "Monatseinkauf"
            if liste.is_master_list
            else (f"Einkaufsliste KW {liste.week_number}" if liste.week_number else "Einkaufsliste")
        ),
        "items": artikel,
    }
