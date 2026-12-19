"""AP-09: Qualitätshinweise je Kategorie/Zutat (redaktionell, mit Quelle).

Bewusst KEINE Übernahme von Testergebnissen (Stiftung Warentest/Öko-Test sind
lizenzpflichtig): Die Hinweise sind eigene, vorsichtige Formulierungen
(„kann enthalten", „gilt als") und verweisen auf die zuständige Behörde bzw.
Verbraucherberatung. Keine Gesundheits- oder Heilaussagen (Health-Claims-VO).
"""
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user_id
from app.models.database import QualityHint

router = APIRouter(tags=["quality"])


@router.get("/quality-hints")
async def list_quality_hints(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Alle aktiven Qualitätshinweise (Zutat- und Gang-Ebene)."""
    rows = (
        await db.execute(
            select(QualityHint).where(QualityHint.active.is_(True)).order_by(QualityHint.match_type)
        )
    ).scalars().all()
    return [
        {
            "id": str(h.id),
            "match_type": h.match_type,
            "match_value": h.match_value,
            "title": h.title,
            "body": h.body,
            "source_name": h.source_name,
            "source_url": h.source_url,
        }
        for h in rows
    ]
