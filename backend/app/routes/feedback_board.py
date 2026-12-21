"""Feedback-Board: öffentliche Wunschliste mit Up-/Downvotes und Kanban-Status.

Warum eigener Router neben `feedback.py`: Das Kontaktformular verschickt eine
Nachricht per Mail. Das Board ist etwas anderes - Einträge bleiben sichtbar,
werden von anderen bewertet und wandern durch die Statusspalten
(waitlist -> backlog -> design -> development -> test -> ready -> released).

Schutz gegen Missbrauch (bewusst ohne Nutzerkonto, damit die Hürde klein ist):
  * Honeypot-Feld "website" wie im Kontaktformular,
  * Rate-Limit für neue Einträge (3 pro Stunde und IP-Hash),
  * eine Stimme pro Eintrag und IP-Hash - umschaltbar, nie doppelt (UNIQUE),
  * IP wird nur als Hash gespeichert (DSGVO), Klartext-IP nirgends.

Statuswechsel sind ausschließlich über die Admin-Endpunkte möglich
(HTTP-Basic wie das interne Dashboard).
"""
from __future__ import annotations

import hashlib
import logging
import os
import time
from collections import defaultdict
from datetime import UTC, datetime
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.routing import APIRoute
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete as sa_delete
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
logger = logging.getLogger("sprossa.feedback")

from app.models.database import (
    AdminAudit, FEEDBACK_STATUSES, FEEDBACK_TYPES, FeedbackItem, FeedbackVote,
)
from app.routes.track import require_dashboard_auth

class _NoIndexRoute(APIRoute):
    """SPR-047: Board-Antworten tragen serverseitig X-Robots-Tag: noindex.

    Ein Meta-Tag im Frontend genügt nicht – Suchmaschinen crawlen auch die
    JSON-Endpunkte; der Header gilt für jede Antwort dieses Routers.
    """

    def get_route_handler(self):
        original = super().get_route_handler()

        async def handler(request):
            response = await original(request)
            response.headers["X-Robots-Tag"] = "noindex, nofollow"
            return response

        return handler


router = APIRouter(tags=["feedback-board"], route_class=_NoIndexRoute)

_MAX_STIMMEN_PRO_STUNDE = 120
# SPR-047: Login-Sperre für die Admin-Endpunkte des Boards
# (HTTP-Basic wie das interne Dashboard): 5 Fehlversuche pro IP-Hash,
# danach 15 Minuten gesperrt - auch bei erneut richtigem Passwort.
_ADMIN_LIMIT = int(os.environ.get("MM_BOARD_LOGIN_LIMIT", "5"))
_ADMIN_FENSTER = 15 * 60
_ADMIN_SPERRE = 15 * 60
_ADMIN_VERSUCHE: dict[str, list[float]] = defaultdict(list)
_ADMIN_GESPERRT_BIS: dict[str, float] = {}
_TREFFER: dict[str, list[float]] = defaultdict(list)
_STIMMEN: dict[str, list[float]] = defaultdict(list)


class ItemIn(BaseModel):
    title: str = Field(min_length=4, max_length=160)
    description: Optional[str] = Field(default=None, max_length=4000)
    type: str = Field(default="idee", max_length=20)
    author_name: Optional[str] = Field(default=None, max_length=120)
    author_email: Optional[EmailStr] = None
    website: Optional[str] = None  # Honeypot


class VoteIn(BaseModel):
    direction: int = Field(description="1 = dafür, -1 = dagegen")


class ItemPatch(BaseModel):
    status: Optional[str] = None
    type: Optional[str] = None
    title: Optional[str] = Field(default=None, min_length=4, max_length=160)
    description: Optional[str] = Field(default=None, max_length=4000)


def _client_hash(request: Request) -> str:
    """IP-Hash ohne Klartext-IP - Basis für Rate-Limit und Stimmzuordnung."""
    ip = (
        request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        or (request.client.host if request.client else "")
    )
    return hashlib.sha256(f"sprossa-board:{ip}".encode()).hexdigest()[:32]


def _admin_ip_hash(request: Request) -> str:
    """IP-Hash für die Login-Sperre - nie die Klartext-IP (DSGVO)."""
    ip = (
        request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        or (request.client.host if request.client else "")
    )
    return hashlib.sha256(f"sprossa-board-admin:{ip}".encode()).hexdigest()[:32]


async def _audit(
    db: AsyncSession, request: Request, action: str, object_type: str,
    object_id=None, detail=None,
) -> None:
    """SPR-031: schreibt eine Zeile in den Audit-Trail – scheitert nie am Aufruf."""
    try:
        db.add(
            AdminAudit(
                actor_hash=_admin_ip_hash(request),
                action=action,
                object_type=object_type,
                object_id=object_id,
                detail=(str(detail)[:300] if detail else None),
            )
        )
        await db.commit()
    except Exception as exc:  # Protokoll darf die eigentliche Aktion nicht kippen
        logger.warning("Audit-Eintrag fehlgeschlagen: %s", exc)
        await db.rollback()


def require_board_admin(request: Request) -> None:
    """SPR-047: Basic-Auth für Board-Änderungen mit Fehlversuchs-Sperre.

    5 Fehlversuche innerhalb von 15 Minuten sperren die IP (Hash) für
    15 Minuten → HTTP 429 mit Retry-After. Erst danach greift wieder die
    normale 401-Prüfung von `require_dashboard_auth`.
    """
    if _ADMIN_LIMIT <= 0:
        require_dashboard_auth(request)
        return
    key = _admin_ip_hash(request)
    jetzt = time.time()
    gesperrt_bis = _ADMIN_GESPERRT_BIS.get(key, 0)
    if gesperrt_bis > jetzt:
        raise HTTPException(
            status_code=429,
            detail="Zu viele fehlgeschlagene Anmeldeversuche. Bitte in 15 Minuten erneut.",
            headers={"Retry-After": str(int(gesperrt_bis - jetzt) + 1),
                     "WWW-Authenticate": 'Basic realm="Sprossa Dashboard"'},
        )

    try:
        require_dashboard_auth(request)
    except HTTPException:
        versuche = [
            t for t in _ADMIN_VERSUCHE[key] if jetzt - t < _ADMIN_FENSTER
        ]
        if len(versuche) >= _ADMIN_LIMIT:
            _ADMIN_GESPERRT_BIS[key] = jetzt + _ADMIN_SPERRE
            _ADMIN_VERSUCHE.pop(key, None)
            raise HTTPException(
                status_code=429,
                detail="Zu viele fehlgeschlagene Anmeldeversuche. Bitte in 15 Minuten erneut.",
                headers={"Retry-After": str(_ADMIN_SPERRE),
                         "WWW-Authenticate": 'Basic realm="Sprossa Dashboard"'},
            ) from None
        versuche.append(jetzt)
        _ADMIN_VERSUCHE[key] = versuche
        raise
    # Erfolgreich: Fehlversuche zurücksetzen.
    _ADMIN_VERSUCHE.pop(key, None)


def _limit(speicher: dict[str, list[float]], schluessel: str, maximum: int) -> bool:
    jetzt = time.time()
    speicher[schluessel] = [t for t in speicher[schluessel] if jetzt - t < 3600]
    if len(speicher[schluessel]) >= maximum:
        return False
    speicher[schluessel].append(jetzt)
    return True


def _item_out(item: FeedbackItem, meine_stimme: int) -> dict:
    return {
        "id": str(item.id),
        "title": item.title,
        "description": item.description,
        "type": item.type,
        "status": item.status,
        "author_name": item.author_name,
        "created_at": item.created_at.isoformat() if item.created_at else None,
        "updated_at": item.updated_at.isoformat() if item.updated_at else None,
        "released_at": item.released_at.isoformat() if item.released_at else None,
        "votes_up": item.votes_up,
        "votes_down": item.votes_down,
        "score": (item.votes_up or 0) - (item.votes_down or 0),
        "my_vote": meine_stimme,
    }


async def _meine_stimmen(db: AsyncSession, voter_hash: str) -> dict[UUID, int]:
    rows = (
        await db.execute(
            select(FeedbackVote.item_id, FeedbackVote.direction).where(
                FeedbackVote.voter_hash == voter_hash
            )
        )
    ).all()
    return {item_id: direction for item_id, direction in rows}


@router.get("/feedback/items")
async def list_items(
    request: Request,
    status: Optional[str] = None,
    sort: str = "votes",
    db: AsyncSession = Depends(get_db),
):
    """Alle Einträge (öffentlich) – inkl. meiner eigenen Stimme."""
    stmt = select(FeedbackItem)
    if status:
        if status not in FEEDBACK_STATUSES:
            raise HTTPException(status_code=422, detail="Unbekannter Status.")
        stmt = stmt.where(FeedbackItem.status == status)
    if sort == "neu":
        stmt = stmt.order_by(FeedbackItem.created_at.desc())
    else:
        # Beste Ideen oben: Score, dann Anzahl Stimmen, dann ältere zuerst.
        stmt = stmt.order_by(
            (FeedbackItem.votes_up - FeedbackItem.votes_down).desc(),
            (FeedbackItem.votes_up + FeedbackItem.votes_down).desc(),
            FeedbackItem.created_at.asc(),
        )
    items = (await db.execute(stmt)).scalars().all()
    meine = await _meine_stimmen(db, _client_hash(request))
    return [_item_out(i, meine.get(i.id, 0)) for i in items]


@router.post("/feedback/items", status_code=201)
async def create_item(payload: ItemIn, request: Request, db: AsyncSession = Depends(get_db)):
    """Neuen Wunsch anlegen. Startet immer in 'waitlist'."""
    if payload.website:
        # Honeypot gefüllt: Bot. Still "danke" sagen, nichts speichern.
        return {"ok": True, "id": None}

    if payload.type not in FEEDBACK_TYPES:
        raise HTTPException(status_code=422, detail="Unbekannte Art.")
    if not _limit(_TREFFER, _client_hash(request), settings.feedback_board_max_pro_stunde):
        raise HTTPException(
            status_code=429,
            detail="Zu viele neue Einträge in der letzten Stunde. Bitte später noch einmal.",
        )

    item = FeedbackItem(
        title=payload.title.strip(),
        description=(payload.description or "").strip() or None,
        type=payload.type,
        status="waitlist",
        author_name=(payload.author_name or "").strip() or None,
        author_email=str(payload.author_email) if payload.author_email else None,
        ip_hash=_client_hash(request),
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return {"ok": True, "id": str(item.id)}


@router.post("/feedback/items/{item_id}/vote")
async def vote(item_id: UUID, payload: VoteIn, request: Request, db: AsyncSession = Depends(get_db)):
    """Stimme abgeben, wechseln oder zurücknehmen (gleiche Richtung = neutral)."""
    if payload.direction not in (1, -1):
        raise HTTPException(status_code=422, detail="direction muss 1 oder -1 sein.")

    voter = _client_hash(request)
    if not _limit(_STIMMEN, voter, _MAX_STIMMEN_PRO_STUNDE):
        raise HTTPException(status_code=429, detail="Zu viele Stimmen. Bitte später.")

    item = (await db.execute(select(FeedbackItem).where(FeedbackItem.id == item_id))).scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Eintrag nicht gefunden.")

    vorhanden = (
        await db.execute(
            select(FeedbackVote).where(
                FeedbackVote.item_id == item_id, FeedbackVote.voter_hash == voter
            )
        )
    ).scalar_one_or_none()

    if vorhanden is None:
        db.add(FeedbackVote(item_id=item_id, voter_hash=voter, direction=payload.direction))
    elif vorhanden.direction == payload.direction:
        # Nochmal dieselbe Richtung -> Stimme zurücknehmen
        await db.execute(sa_delete(FeedbackVote).where(FeedbackVote.id == vorhanden.id))
    else:
        vorhanden.direction = payload.direction

    await db.flush()
    # Zähler aus der Wahrheitstabelle neu berechnen - kein Drift.
    stimmen = (
        await db.execute(
            select(FeedbackVote.direction).where(FeedbackVote.item_id == item_id)
        )
    ).scalars().all()
    item.votes_up = sum(1 for d in stimmen if d == 1)
    item.votes_down = sum(1 for d in stimmen if d == -1)
    item.updated_at = datetime.now(UTC)
    await db.commit()

    meine = 0 if vorhanden is not None and vorhanden.direction == payload.direction else payload.direction
    return {
        "ok": True,
        "votes_up": item.votes_up,
        "votes_down": item.votes_down,
        "score": item.votes_up - item.votes_down,
        "my_vote": meine,
    }


@router.patch(
    "/feedback/items/{item_id}",
    dependencies=[Depends(require_board_admin)],
)
async def update_item(
    item_id: UUID,
    payload: ItemPatch,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Status/Art/Text ändern – nur intern (Basic-Auth wie das Dashboard)."""
    item = (await db.execute(select(FeedbackItem).where(FeedbackItem.id == item_id))).scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Eintrag nicht gefunden.")

    if payload.status is not None:
        if payload.status not in FEEDBACK_STATUSES:
            raise HTTPException(status_code=422, detail="Unbekannter Status.")
        if payload.status != item.status:
            item.status = payload.status
            item.released_at = datetime.now(UTC) if payload.status == "released" else None
    if payload.type is not None:
        if payload.type not in FEEDBACK_TYPES:
            raise HTTPException(status_code=422, detail="Unbekannte Art.")
        item.type = payload.type
    if payload.title is not None:
        item.title = payload.title.strip()
    if payload.description is not None:
        item.description = payload.description.strip() or None

    item.updated_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(item)

    # SPR-031: wer, wann, was – ohne Klartext-IP.
    felder = [
        f"{k}->{v}" for k, v in (
            ("status", payload.status), ("type", payload.type),
            ("title", payload.title), ("description", payload.description),
        ) if v is not None
    ]
    await _audit(db, request, "feedback.update", "feedback_item", item.id, ", ".join(felder))
    return _item_out(item, 0)


@router.delete(
    "/feedback/items/{item_id}",
    dependencies=[Depends(require_board_admin)],
)
async def delete_item(
    item_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    item = (await db.execute(select(FeedbackItem).where(FeedbackItem.id == item_id))).scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Eintrag nicht gefunden.")
    titel = (item.title or "")[:120]
    await db.execute(sa_delete(FeedbackItem).where(FeedbackItem.id == item_id))
    await db.commit()
    await _audit(db, request, "feedback.delete", "feedback_item", item_id, titel)
    return {"ok": True}

@router.get("/feedback/audit", dependencies=[Depends(require_board_admin)])
async def audit_trail(limit: int = 200, db: AsyncSession = Depends(get_db)):
    """SPR-031: lesbarer Audit-Trail für die Board-Verwaltung (neueste zuerst)."""
    limit = max(1, min(int(limit or 200), 500))
    rows = (
        await db.execute(
            select(AdminAudit).order_by(AdminAudit.created_at.desc()).limit(limit)
        )
    ).scalars().all()
    return {
        "eintraege": [
            {
                "id": str(r.id),
                "actor_hash": r.actor_hash[:12],
                "action": r.action,
                "object_type": r.object_type,
                "object_id": str(r.object_id) if r.object_id else None,
                "detail": r.detail,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }
