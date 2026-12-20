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
    supermarket: str | None = Query(None, max_length=40, description="Kette aus dem Profil, z. B. rewe"),
    user_id: str = Depends(get_current_user_id),
):
    """Bewertete Produktvorschläge zu einem Suchbegriff.

    `supermarket` gewichtet Produkte, die laut OFF in dieser Kette verkauft
    werden (lückenhafte Daten – nur Zusatzinfo, kein Ausschluss).
    """
    produkte = await suche_produkte(q, limit=limit, supermarket=supermarket)
    # Fallback erkennbar machen: Wenn Produkte anderer Eigenmarken mitgeliefert
    # werden, weil für die Kette zu wenig übrig blieb, sagt das UI das offen.
    fremde = [p for p in produkte if p.get("markt_stufe") == 0]
    return {
        "query": q,
        "supermarket": supermarket,
        "markt_fallback": bool(fremde),
        "produkte": produkte,
        "quelle": {
            "name": "Open Food Facts",
            "lizenz": "Open Database License (ODbL)",
            "url": "https://world.openfoodfacts.org",
            "hinweis": "Community-Datenbank; Angaben können unvollständig oder veraltet sein.",
        },
    }
