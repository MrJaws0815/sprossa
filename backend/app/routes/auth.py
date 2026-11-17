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

router = APIRouter(prefix="/auth", tags=["auth"])


# ─── DTOs ─────────────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, description="Mindestens 10 Zeichen, keine verbreiteten Passwörter")
    display_name: str = Field(min_length=1, max_length=100)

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
        display_name=body.display_name,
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
    return UserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        is_active=user.is_active,
        created_at=user.created_at,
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
        await repo.update_orm(user.id, reset_token=token, reset_token_expires=expires)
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
    user = await repo.get_by_reset_token(body.token)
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
