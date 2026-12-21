"""Auth-API-Routen: Registrierung, Login, aktueller User, Passwort-Reset (Postgres-persistent)."""
import hashlib
import logging
import time
from collections import defaultdict
from datetime import datetime, timedelta, UTC
from typing import Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.core.database import get_db
from app.core.dependencies import get_current_user_id
from app.core.config import settings
from app.repositories.user import UserRepository
from app.schemas.api import UserOut

logger = logging.getLogger("sprossa.auth")
from app.services.email import send_password_reset_email
from app.core.password_policy import pruefe_passwort as validate_password
from fastapi.responses import StreamingResponse
from sqlalchemy import select
import json

router = APIRouter(prefix="/auth", tags=["auth"])


# ─── DTOs ─────────────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, description="Mindestens 10 Zeichen, keine verbreiteten Passwörter")
    # F-09: Optional - die Registrierung fragt nur E-Mail und Passwort.
    display_name: Optional[str] = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _passwort_regeln(self):
        from app.core.password_policy import pruefe_passwort
        pruefe_passwort(self.password, str(self.email))
        return self
    # Pflicht: Zustimmung zu AGB und Datenschutzerklaerung. Ohne diese
    # Checkbox waeren die AGB bei der Registrierung nicht einbezogen.
    accepted_terms: bool = False


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str


# ─── POST /auth/register ──────────────────────────────────────────────────

@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest, response: Response, db: AsyncSession = Depends(get_db)):
    if not settings.registration_open:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Die Registrierung ist vorübergehend geschlossen. "
                   "Trag dich in die Warteliste ein – wir melden uns, sobald es losgeht.",
        )
    repo = UserRepository(db)
    existing = await repo.get_by_email(body.email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )
    if not body.accepted_terms:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Bitte AGB und Datenschutzerklärung akzeptieren.",
        )
    user = await repo.create_user(
        email=body.email,
        password_hash=hash_password(body.password),
        # Fallback: E-Mail-Prefix, damit kein leerer Name entsteht
        display_name=(body.display_name or body.email.split("@")[0]).strip()[:100],
        terms_accepted_at=datetime.now(UTC),
    )
    token = create_access_token(subject=str(user.id))
    response.set_cookie(
        key="sprossa_token",
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=86400,      # 24h
        path="/",
    )
    return TokenResponse(access_token=token)


# ─── POST /auth/login ─────────────────────────────────────────────────────

# Brute-Force-Schutz: 10 Fehlversuche pro 15 Minuten und IP-Hash. Ohne
# Limitierung liessen sich Passwoerter beliebig oft durchprobieren.
# MM_LOGIN_LIMIT macht die Grenze konfigurierbar (0 = deaktiviert) — noetig,
# damit automatisierte Testlaeufe nicht am Limit scheitern.
import os

_LOGIN_VERSUCHE: dict[str, list[float]] = defaultdict(list)
_LOGIN_LIMIT = int(os.environ.get("MM_LOGIN_LIMIT", "10"))
_LOGIN_FENSTER = 15 * 60


def _reset_token_hash(token: str) -> str:
    """AP-17: Reset-Token nur als Hash speichern (Klartext lebt in der Mail)."""
    return hashlib.sha256(f"sprossa-reset:{str(token).strip()}".encode()).hexdigest()


def _login_ip_hash(request: Request) -> str:
    ip = (request.headers.get("x-forwarded-for", "").split(",")[0].strip()
          or (request.client.host if request.client else ""))
    return hashlib.sha256(f"sprossa-login:{ip}".encode()).hexdigest()[:32]


def _pruefe_login_limit(request: Request) -> str:
    key = _login_ip_hash(request)
    if _LOGIN_LIMIT <= 0:
        return key
    jetzt = time.time()
    _LOGIN_VERSUCHE[key] = [t for t in _LOGIN_VERSUCHE[key] if jetzt - t < _LOGIN_FENSTER]
    if len(_LOGIN_VERSUCHE[key]) >= _LOGIN_LIMIT:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Zu viele Login-Versuche. Bitte in 15 Minuten erneut versuchen.")
    _LOGIN_VERSUCHE[key].append(jetzt)
    return key


@router.delete("/me", status_code=204)
async def delete_account(
    response: Response,
    user_id: UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Loescht das eigene Konto samt aller zugehoerigen Daten (Art. 17 DSGVO).

    Gelöscht werden Haushalt, Mitglieder, Monats-/Wochenplaene, Meal-Slots,
    Einkaufslisten und der Nutzer selbst. Der Rezeptkatalog bleibt bestehen -
    er gehoert keinem Nutzer. Backups laufen nach der regulaeren
    Aufbewahrungsfrist aus.
    """
    from sqlalchemy import delete, select
    from app.models.database import (
        GroceryItem, GroceryList, Household, MealSlot, Member,
        MonthlyPlan, User, WeeklyPlan,
    )

    haushalte = (await db.execute(
        select(Household.id).where(Household.user_id == user_id)
    )).scalars().all()

    if haushalte:
        plaene = (await db.execute(
            select(MonthlyPlan.id).where(MonthlyPlan.household_id.in_(haushalte))
        )).scalars().all()
        if plaene:
            await db.execute(delete(GroceryItem).where(
                GroceryItem.grocery_list_id.in_(
                    select(GroceryList.id).where(GroceryList.monthly_plan_id.in_(plaene))
                )))
            await db.execute(delete(GroceryList).where(GroceryList.monthly_plan_id.in_(plaene)))
            await db.execute(delete(MealSlot).where(
                MealSlot.weekly_plan_id.in_(
                    select(WeeklyPlan.id).where(WeeklyPlan.monthly_plan_id.in_(plaene))
                )))
            await db.execute(delete(WeeklyPlan).where(WeeklyPlan.monthly_plan_id.in_(plaene)))
            await db.execute(delete(MonthlyPlan).where(MonthlyPlan.id.in_(plaene)))
        await db.execute(delete(Member).where(Member.household_id.in_(haushalte)))
        await db.execute(delete(Household).where(Household.id.in_(haushalte)))

    await db.execute(delete(User).where(User.id == user_id))
    await db.commit()

    response.delete_cookie("sprossa_token")
    logger.info("Konto geloescht (Art. 17): %s Haushalte", len(haushalte))
    return None


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=10)


@router.post("/change-password")
async def change_password(
    body: ChangePasswordIn,
    user_id: UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """B-14: Passwort aendern (Art. 15-20: Nutzer muss sein Konto verwalten koennen)."""
    from app.models.database import User

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="Konto nicht gefunden")
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Das aktuelle Passwort stimmt nicht.")
    if len(body.new_password) < 10:
        raise HTTPException(status_code=422, detail="Das neue Passwort braucht mindestens 10 Zeichen.")
    validate_password(body.new_password)
    user.password_hash = hash_password(body.new_password)
    await db.commit()
    logger.info("Passwort geaendert")
    return {"status": "ok"}


@router.get("/export")
async def export_account(
    user_id: UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """B-14: Datenexport nach Art. 20 DSGVO - alles, was wir ueber das Konto haben."""
    from app.models.database import (
        GroceryItem, GroceryList, Household, MealSlot, Member,
        MonthlyPlan, User, WeeklyPlan,
    )

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="Konto nicht gefunden")

    haushalte = (await db.execute(
        select(Household).where(Household.user_id == user_id)
    )).scalars().all()
    hid_liste = [h.id for h in haushalte]

    out: dict = {
        "exportiert_am": datetime.now(UTC).isoformat(),
        "konto": {
            "email": user.email,
            "display_name": getattr(user, "display_name", None),
            "erstellt_am": user.created_at.isoformat() if getattr(user, "created_at", None) else None,
            "is_active": user.is_active,
        },
        "haushalte": [],
    }

    if hid_liste:
        mitglieder = (await db.execute(
            select(Member).where(Member.household_id.in_(hid_liste))
        )).scalars().all()
        plaene = (await db.execute(
            select(MonthlyPlan).where(MonthlyPlan.household_id.in_(hid_liste))
        )).scalars().all()
        plan_ids = [p.id for p in plaene]
        wochen = (await db.execute(
            select(WeeklyPlan).where(WeeklyPlan.monthly_plan_id.in_(plan_ids))
        )).scalars().all() if plan_ids else []
        wochen_ids = [w.id for w in wochen]
        slots = (await db.execute(
            select(MealSlot).where(MealSlot.weekly_plan_id.in_(wochen_ids))
        )).scalars().all() if wochen_ids else []
        listen = (await db.execute(
            select(GroceryList).where(GroceryList.household_id.in_(hid_liste))
        )).scalars().all()
        listen_ids = [g.id for g in listen]
        items = (await db.execute(
            select(GroceryItem).where(GroceryItem.grocery_list_id.in_(listen_ids))
        )).scalars().all() if listen_ids else []

        for h in haushalte:
            out["haushalte"].append({
                "name": h.name,
                "erstellt_am": h.created_at.isoformat() if getattr(h, "created_at", None) else None,
                "health_data_consent_at": (
                    h.health_data_consent_at.isoformat() if h.health_data_consent_at else None
                ),
                "dietary_profile": h.dietary_profile,
                "mitglieder": [
                    {"name": m.name, "age": m.age, "allergies": getattr(m, "allergies", None)}
                    for m in mitglieder if m.household_id == h.id
                ],
                "plaene": [
                    {
                        "monat": p.month, "jahr": p.year,
                        "generiert_am": p.generated_at.isoformat() if getattr(p, "generated_at", None) else None,
                        "portionen": getattr(p, "total_portions", None),
                        "wochen": [
                            {
                                "woche": w.week_number,
                                "start": w.start_date.isoformat() if w.start_date else None,
                                "gerichte": [
                                    {
                                        "tag": s.day_of_week,
                                        "mahlzeit": s.meal_type,
                                        "rezept_id": str(s.recipe_id),
                                        "reste": bool(s.is_repeat),
                                    }
                                    for s in slots if s.weekly_plan_id == w.id
                                ],
                            }
                            for w in wochen if w.monthly_plan_id == p.id
                        ],
                    }
                    for p in plaene if p.household_id == h.id
                ],
                "einkaufslisten": [
                    {
                        "woche": g.week_number,
                        "artikel": [
                            {"zutat_id": str(i.ingredient_id), "menge": i.quantity_total, "einheit": i.unit}
                            for i in items if i.grocery_list_id == g.id
                        ],
                    }
                    for g in listen if g.household_id == h.id
                ],
            })

    return StreamingResponse(
        iter([json.dumps(out, ensure_ascii=False, indent=2)]),
        media_type="application/json",
        headers={
            "Content-Disposition": 'attachment; filename="sprossa-datenexport.json"'
        },
    )


@router.post("/login")
async def login(body: LoginRequest, response: Response, request: Request,
                db: AsyncSession = Depends(get_db)):
    limite_key = _pruefe_login_limit(request)
    repo = UserRepository(db)
    user = await repo.get_by_email(body.email)
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )
    # KPI: Login mitschreiben (ohne IP/User-Agent) und am Nutzer vermerken.
    from app.models.database import LoginEvent
    try:
        jetzt = datetime.now(UTC)
        db.add(LoginEvent(user_id=user.id, created_at=jetzt))
        user.last_login_at = jetzt
        await db.commit()
    except Exception as exc:  # Login darf daran nie scheitern
        logger.warning("Login-Event nicht gespeichert: %s", exc)
        await db.rollback()

    token = create_access_token(subject=str(user.id))
    response.set_cookie(
        key="sprossa_token",
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=86400,      # 24h
        path="/",
    )
    return TokenResponse(access_token=token)


# ─── GET /auth/me ─────────────────────────────────────────────────────────

@router.get("/me", response_model=UserOut)
async def me(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    repo = UserRepository(db)
    user = await repo.get(UUID(user_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    # SPR-047: Rolle/Admin-Flag serverseitig aus der DB – nicht aus dem Token.
    role = getattr(user, "role", None) or "user"
    return UserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        is_active=user.is_active,
        created_at=user.created_at,
        role=role,
        is_admin=(role == "admin"),
    )


# ─── POST /auth/forgot-password ──────────────────────────────────────────

log = logging.getLogger("sprossa.auth")


@router.post("/forgot-password")
async def forgot_password(
    body: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_db),
):
    """Sendet einen Password-Reset-Link, falls die E-Mail existiert.
    Antwortet immer mit 200 (Sicherheit: kein User-Enumeration)."""
    repo = UserRepository(db)
    user = await repo.get_by_email(body.email)
    if user is not None:
        token = str(uuid4())
        expires = datetime.now(UTC) + timedelta(hours=1)
        # AP-17: In der DB steht nur der Hash — wer den Datensatz liest, kann den
        # Link nicht selbst bauen. Der Klartext-Token lebt ausschliesslich in der Mail.
        await repo.update_orm(
            user.id,
            reset_token=_reset_token_hash(token),
            reset_token_expires=expires,
        )
        send_password_reset_email(body.email, token)
    else:
        log.info("Forgot-password für nicht-existente E-Mail: %s", body.email)
    return {"message": "Wenn die E-Mail existiert, erhältst du einen Link zum Zurücksetzen."}


# ─── POST /auth/reset-password ───────────────────────────────────────────


@router.post("/reset-password")
async def reset_password(
    body: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db),
):
    """Setzt das Passwort zurück, wenn Token gültig und nicht abgelaufen."""
    repo = UserRepository(db)
    # AP-17: Lookup ueber den Hash, nie ueber den Klartext-Token.
    user = await repo.get_by_reset_token(_reset_token_hash(body.token))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ungültiger oder abgelaufener Token.",
        )
    if user.reset_token_expires is None or user.reset_token_expires < datetime.now(UTC):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ungültiger oder abgelaufener Token.",
        )
    await repo.update_orm(
        user.id,
        password_hash=hash_password(body.new_password),
        reset_token=None,
        reset_token_expires=None,
    )
    return {"message": "Passwort erfolgreich zurückgesetzt."}


# ─── POST /auth/logout ────────────────────────────────────────────────────


@router.post("/logout")
async def logout(
    response: Response,
    user_id: str = Depends(get_current_user_id),
):
    """Löscht das httpOnly-Cookie sprossa_token."""
    response.set_cookie(
        key="sprossa_token",
        value="",
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=0,      # Cookie sofort löschen
        path="/",
    )
    return {"message": "Logged out"}
