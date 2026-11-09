"""Kontaktformular (Feedback) - REST-Endpoint.

Ersetzt den mailto-Link: Der Nutzer tippt direkt in der App, die Nachricht
landet in der Datenbank und geht zusaetzlich per Mail an feedback@sprossa.de.

Schutz gegen Missbrauch:
  - Honeypot-Feld "website" (unsichtbar, Bots fuellen es)
  - Rate-Limit: 5 Nachrichten pro Stunde und IP-Hash
  - IP wird nur gehasht gespeichert (DSGVO)
"""
import hashlib
import time
from collections import defaultdict
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.database import FeedbackMessage
from app.services.email_service import send_mail

router = APIRouter(tags=["feedback"])

FEEDBACK_TO = "feedback@sprossa.de"
MAX_PRO_STUNDE = 5
_TREFFER: dict[str, list[float]] = defaultdict(list)


class FeedbackIn(BaseModel):
    message: str = Field(min_length=5, max_length=4000)
    name: Optional[str] = Field(default=None, max_length=120)
    email: Optional[EmailStr] = None
    category: str = Field(default="allgemein", max_length=40)
    context: Optional[str] = Field(default=None, max_length=120)
    website: Optional[str] = None  # Honeypot


class FeedbackOut(BaseModel):
    ok: bool
    id: Optional[str] = None


def _ip_hash(request: Request) -> str:
    ip = (request.headers.get("x-forwarded-for", "").split(",")[0].strip()
          or (request.client.host if request.client else ""))
    return hashlib.sha256(f"sprossa-feedback:{ip}".encode()).hexdigest()[:32]


@router.post("/feedback", response_model=FeedbackOut, status_code=201)
async def create_feedback(payload: FeedbackIn, request: Request,
                          db: AsyncSession = Depends(get_db)):
    if payload.website:
        return FeedbackOut(ok=True)

    ip_hash = _ip_hash(request)
    jetzt = time.time()
    _TREFFER[ip_hash] = [t for t in _TREFFER[ip_hash] if jetzt - t < 3600]
    if len(_TREFFER[ip_hash]) >= MAX_PRO_STUNDE:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Zu viele Nachrichten. Bitte in einer Stunde erneut versuchen.")
    _TREFFER[ip_hash].append(jetzt)

    msg = FeedbackMessage(
        name=payload.name,
        email=str(payload.email) if payload.email else None,
        category=payload.category,
        message=payload.message,
        context=payload.context,
        ip_hash=ip_hash,
    )
    db.add(msg)
    await db.commit()

    body = (f"Kategorie: {payload.category}\n"
            f"Kontext: {payload.context or '-'}\n"
            f"Name: {payload.name or '-'}\n"
            f"E-Mail: {payload.email or '-'}\n\n{payload.message}")
    await send_mail(FEEDBACK_TO, f"[Sprossa Feedback] {payload.category}", body,
                    reply_to=str(payload.email) if payload.email else None)
    return FeedbackOut(ok=True, id=str(msg.id))
