"""AP-20: Produktvorschläge für einen Artikel der Einkaufsliste.

Datenquelle: Open Food Facts (ODbL). Bewertung: eigene Kriterien aus
`app/services/openfoodfacts.py` – keine Testergebnisse Dritter, keine
Gesundheitsaussagen. Antwort enthält immer die Quellenangabe.
"""
from fastapi import APIRouter, Depends, Query

from app.core.dependencies import get_current_user_id
from app.services.openfoodfacts import suche_produkte

router = APIRouter(tags=["products"])


@router.get("/product-suggestions")
async def product_suggestions(
    q: str = Query(..., min_length=2, max_length=80, description="Zutat, z. B. „Butter“"),
    limit: int = Query(4, ge=1, le=8),
    user_id: str = Depends(get_current_user_id),
):
    """Bewertete Produktvorschläge zu einem Suchbegriff."""
    produkte = await suche_produkte(q, limit=limit)
    return {
        "query": q,
        "produkte": produkte,
        "quelle": {
            "name": "Open Food Facts",
            "lizenz": "Open Database License (ODbL)",
            "url": "https://world.openfoodfacts.org",
            "hinweis": "Community-Datenbank; Angaben können unvollständig oder veraltet sein.",
        },
    }
