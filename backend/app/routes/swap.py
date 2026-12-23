"""Swap-Route – Rezept in einem Plan-Slot tauschen (Task 32)."""
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user_id
from app.services.swap_service import (
    suggest_slot_alternatives,
    swap_slot_recipe,
    undo_swap,
)
from app.models.database import Recipe, SwapHistory
from app.core.ownership import require_plan_owner
from app.repositories.plan import MonthlyPlanRepository
from sqlalchemy import select

router = APIRouter(tags=["swap"])


class SwapRequest(BaseModel):
    """Optionaler Body: ohne recipe_id wählt der Server automatisch.

    SPR-044: Unbekannte Felder sind ein Fehler, kein stilles Ignorieren.
    Vorher wurde z.B. `recipeId` (camelCase) verworfen und der Server tauschte
    zufällig – jetzt antwortet FastAPI mit 422.
    """

    model_config = ConfigDict(extra="forbid")

    recipe_id: Optional[UUID] = None


@router.get("/plans/{plan_id}/slots/{slot_id}/alternatives")
async def slot_alternatives(
    plan_id: UUID,
    slot_id: UUID,
    limit: int = 6,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """F-04: Alternativen zum Tauschen (statt sofort zufaellig zu ersetzen)."""
    return await suggest_slot_alternatives(db, user_id, plan_id, slot_id, limit)


@router.post("/plans/{plan_id}/slots/{slot_id}/swap")
async def swap_slot(
    plan_id: UUID,
    slot_id: UUID,
    body: Optional[SwapRequest] = None,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Tauscht das Rezept eines MealSlots.

    - `recipe_id` optional: ohne Angabe wird serverseitig ein passendes
      alternatives Rezept gewählt.
    - Constraints (Ernährungsweise + Allergien) werden serverseitig geprüft.
    - 409, wenn kein passendes Rezept existiert (kein stiller Fallback).
    """
    return await swap_slot_recipe(
        db=db,
        user_id=user_id,
        plan_id=plan_id,
        slot_id=slot_id,
        requested_recipe_id=body.recipe_id if body else None,
    )


@router.post("/plans/{plan_id}/slots/{slot_id}/skip")
async def skip_slot(
    plan_id: UUID,
    slot_id: UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """F1: Gericht ueberspringen ("heute kochen wir selbst").

    Der Slot bleibt im Plan (gedimmt, rueckgaengig moeglich), seine Zutaten
    fallen aber aus der Einkaufsliste der Woche.
    """
    from app.services.skip_service import set_slot_skipped

    return await set_slot_skipped(db, user_id, plan_id, slot_id, skipped=True)


@router.post("/plans/{plan_id}/slots/{slot_id}/unskip")
async def unskip_slot(
    plan_id: UUID,
    slot_id: UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """F1: Ueberspringen rueckgaengig machen - Zutaten kommen zurueck."""
    from app.services.skip_service import set_slot_skipped

    return await set_slot_skipped(db, user_id, plan_id, slot_id, skipped=False)


@router.get("/plans/{plan_id}/swaps")
async def swap_history(
    plan_id: UUID,
    limit: int = 20,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """SPR-050: persistierter Tausch-Verlauf eines Plans (neueste zuerst).

    Vorher überlebte der Verlauf nur die Browser-Sitzung – nach einem Reload
    war nicht mehr nachvollziehbar, was getauscht wurde.
    """
    plan = await MonthlyPlanRepository(db).get(plan_id)
    await require_plan_owner(db, user_id, plan)

    limit = max(1, min(int(limit or 20), 100))
    eintraege = (
        await db.execute(
            select(SwapHistory)
            .where(SwapHistory.plan_id == plan_id)
            .order_by(SwapHistory.created_at.desc())
            .limit(limit)
        )
    ).scalars().all()

    ids = {e.from_recipe_id for e in eintraege if e.from_recipe_id} | {
        e.to_recipe_id for e in eintraege
    }
    titel: dict = {}
    if ids:
        rows = (await db.execute(select(Recipe.id, Recipe.title).where(Recipe.id.in_(ids)))).all()
        titel = {rid: title for rid, title in rows}

    return {
        "plan_id": str(plan_id),
        "eintraege": [
            {
                "id": str(e.id),
                "slot_id": str(e.slot_id),
                # BUG-11: IDs mitschicken. Vorher kamen nur Titel, deshalb
                # konnte „Original wiederherstellen" nach einem Reload nicht
                # wissen, welches Rezept zurueck soll - der Server wuerfelte.
                "from_recipe_id": str(e.from_recipe_id) if e.from_recipe_id else None,
                "to_recipe_id": str(e.to_recipe_id) if e.to_recipe_id else None,
                "from_recipe": titel.get(e.from_recipe_id),
                "to_recipe": titel.get(e.to_recipe_id),
                # Ohne gesicherten Zustand (Altbestand) gibt es kein Undo.
                "undoable": bool(e.before_state),
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in eintraege
        ],
    }


@router.post("/plans/{plan_id}/swaps/{swap_id}/undo")
async def undo_swap_route(
    plan_id: UUID,
    swap_id: UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """F4/BUG-11: Einen Tausch exakt zuruecknehmen.

    Stellt Rezept, Reste-Kennzeichen und Portionsfaktor der betroffenen Slots
    aus dem gesicherten Zustand wieder her - auch Tage spaeter und nach einem
    Reload. Loescht den Verlaufseintrag, damit „Zuletzt getauscht" verschwindet.
    """
    return await undo_swap(db, user_id, plan_id, swap_id)
