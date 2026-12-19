"""AP-10: Abgleich der Einkaufsliste mit amtlichen Rückrufen.

Antwort enthält ausschließlich Hinweise mit Link auf die amtliche Meldung –
keine Bewertung, keine Aussage über die konkret gekaufte Ware.
"""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.dependencies import get_current_user_id
from app.core.ownership import get_user_households
from app.models.database import GroceryItem, GroceryList
from app.services.warnings import finde_treffer, lade_warnungen

router = APIRouter(tags=["warnings"])


@router.get("/warnings/matches")
async def warning_matches(
    list_id: UUID = Query(..., description="Einkaufsliste"),
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Rückruf-Hinweise zu den Artikeln einer Einkaufsliste."""
    households = await get_user_households(db, user_id)
    if not households:
        raise HTTPException(status_code=404, detail="Kein Haushalt gefunden.")
    hid = households[0].id

    liste = (
        await db.execute(
            select(GroceryList)
            .options(selectinload(GroceryList.items).selectinload(GroceryItem.ingredient))
            .where(GroceryList.id == list_id, GroceryList.household_id == hid)
        )
    ).scalar_one_or_none()
    if liste is None:
        raise HTTPException(status_code=404, detail="Einkaufsliste nicht gefunden.")

    zutaten = [
        (str(i.id), i.ingredient.name)
        for i in liste.items or []
        if i.ingredient is not None
    ]
    warnungen = await lade_warnungen(db)
    treffer = finde_treffer(zutaten, warnungen)

    letzte = max((w.published_at for w in warnungen if w.published_at), default=None)
    return {
        "list_id": str(list_id),
        "anzahl_warnungen": len(warnungen),
        "letzte_meldung": letzte.isoformat() if letzte else None,
        "treffer": treffer,
        "quelle": {
            "name": "lebensmittelwarnung.de (BVL, Bund und Länder)",
            "url": "https://www.lebensmittelwarnung.de",
            "hinweis": "Amtliche Meldungen. Ein Hinweis bedeutet nicht, dass das gekaufte Produkt betroffen ist – bitte Charge und MHD vergleichen.",
        },
    }
