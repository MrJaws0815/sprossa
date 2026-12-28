"""Household + Member API-Routen (Postgres-persistent)."""
import logging
from datetime import datetime, UTC
from uuid import UUID
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user_id
from app.core.ownership import require_household, get_user_households
from app.repositories.household import HouseholdRepository
from app.repositories.member import MemberRepository
from app.schemas.api import (
    HouseholdCreate,
    HouseholdOut,
    HouseholdUpdate,
    MemberCreate,
    MemberOut,
    MemberUpdate,
)

# Kein router-level dependency: sync-Dep vor async DB-Writes verursacht MissingGreenlet.
# Jede Route deklariert get_current_user_id selbst.
router = APIRouter(tags=["households"])


def _clean_dislikes(dietary_profile: dict) -> dict:
    """SPR-001: E-Mail-/URL-Muster aus "Abneigungen" entfernen.

    Chrome-Autofill hat die eigene Adresse in das Feld `dislikes` geschrieben
    und so in der DB abgelegt. Eine E-Mail ist nie eine Abneigung.
    """
    cleaned = dict(dietary_profile or {})
    raw = cleaned.get("disliked_ingredients")
    if not raw:
        return cleaned
    kept = [
        token.strip()
        for token in str(raw).split(",")
        if token.strip()
        and "@" not in token
        and "://" not in token
        and not token.strip().lower().startswith("www.")
    ]
    cleaned["disliked_ingredients"] = ", ".join(kept)
    return cleaned
logger = logging.getLogger(__name__)


@router.post("/households", response_model=HouseholdOut, status_code=201)
async def create_household(
    body: HouseholdCreate,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    repo = HouseholdRepository(db)
    household = await repo.create(
        name=body.name,
        user_id=UUID(user_id),
        dietary_profile=_clean_dislikes(body.dietary_profile or {}),
        # Art. 9 DSGVO: Zeitstempel nur setzen, wenn Einwilligung erteilt wurde.
        health_data_consent_at=datetime.now(UTC) if body.health_data_consent else None,
    )
    return HouseholdOut(
        id=household.id,
        name=household.name,
        dietary_profile=household.dietary_profile or {},
        health_data_consent_at=household.health_data_consent_at,
        created_at=household.created_at,
    )


@router.put("/households/{hid}", response_model=HouseholdOut)
async def update_household(
    hid: UUID,
    body: HouseholdUpdate,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Aktualisiert einen Household (Name, Dietary-Profile)."""
    repo = HouseholdRepository(db)
    household = await require_household(db, user_id, hid)  # IDOR-Schutz

    updates = {}
    if body.name is not None:
        updates["name"] = body.name
    if body.dietary_profile is not None:
        # B-13: Allergien sind Gesundheitsdaten (Art. 9 DSGVO). Ohne
        # Einwilligung duerfen sie nicht gespeichert werden - das Profil bot
        # die Auswahl bisher ohne jeden Einwilligungstext an, und das Backend
        # nahm sie an.
        neue_allergien = body.dietary_profile.get("allergies") or []
        einwilligung_vorhanden = (
            household.health_data_consent_at is not None
            or body.health_data_consent is True
        )
        if neue_allergien and not einwilligung_vorhanden:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Allergien sind Gesundheitsdaten. Bitte bestätige zuerst die "
                    "Einwilligung zur Verarbeitung (Art. 9 DSGVO)."
                ),
            )
        # SPR-001: Chrome-Autofill schrieb die eigene E-Mail in "Abneigungen".
        # E-Mail-/URL-Muster sind dort nie eine echte Abneigung und werden
        # serverseitig verworfen (das Frontend allein reicht nicht).
        _dp = dict(body.dietary_profile)
        # F3: Naehrwert-Vorlieben sind ein grobes Band, keine Gesundheitsdaten.
        # Unbekannte Werte werden still auf "mittel" gezogen statt 422 zu
        # werfen — das Feld ist eine Anzeige- und Sortierhilfe, kein Vertrag.
        # NUT-009: Nur die drei Stufen (oder leer — dann gilt "mittel").
        # Vorher zog das Backend still auf "mittel" und antwortete 200: der
        # Client erfuhr nie, dass sein Wert verworfen wurde.
        _prefs = _dp.get("nutrition_prefs")
        if _prefs is not None:
            if not isinstance(_prefs, dict):
                raise HTTPException(
                    status_code=422,
                    detail="nutrition_prefs muss ein Objekt sein.",
                )
            # "egal" ist die bewusste Abwahl (NUT-012) und wird wie „leer"
            # behandelt — kein Bonus, kein Malus, aber sichtbar gespeichert.
            _erlaubt = ("wenig", "mittel", "viel", "egal", "")
            _saeuber = {}
            for _feld, _anzeige in (
                ("calorie_level", "Energie"),
                ("protein_level", "Protein"),
                ("carb_level", "Kohlenhydrate"),
            ):
                _wert = str(_prefs.get(_feld) or "").strip().lower()
                if _wert not in _erlaubt:
                    raise HTTPException(
                        status_code=422,
                        detail=(
                            f"{_anzeige}: '{_prefs.get(_feld)}' ist keine gültige "
                            "Stufe. Erlaubt sind 'wenig', 'mittel', 'viel' oder leer."
                        ),
                    )
                _saeuber[_feld] = _wert or "mittel"
            _dp["nutrition_prefs"] = _saeuber
        _dislikes = _dp.get("disliked_ingredients")
        if _dislikes:
            _dp["disliked_ingredients"] = ", ".join(
                t.strip()
                for t in str(_dislikes).split(",")
                if t.strip()
                and "@" not in t
                and "://" not in t
                and not t.strip().lower().startswith("www.")
            )
        updates["dietary_profile"] = _dp
    # Art. 9 DSGVO: Einwilligung setzen (Zeitstempel nur beim ersten Mal) bzw. widerrufen.
    if body.health_data_consent is True and household.health_data_consent_at is None:
        updates["health_data_consent_at"] = datetime.now(UTC)
    if body.health_data_consent_revoked is True:
        # Widerruf nach Art. 7 Abs. 3 DSGVO: Die Einwilligung entfällt, damit
        # auch die Rechtsgrundlage für die Verarbeitung der Gesundheitsdaten.
        # Der Nachweis des Widerrufs bleibt, die Daten selbst müssen weg.
        dp = dict(household.dietary_profile or {})
        dp["health_data_consent_revoked_at"] = datetime.now(UTC).isoformat()
        dp.pop("allergies", None)
        updates["dietary_profile"] = dp
        # Allergien aller Mitglieder tatsächlich löschen. Vorher wurde nur
        # ein Zeitstempel gesetzt - die Allergien blieben gespeichert, obwohl
        # die Datenschutzerklärung Löschung zusagt.
        geloescht = await MemberRepository(db).clear_allergies(hid)
        if geloescht:
            logger.info("Widerruf Art. 9: Allergien von %s Mitgliedern gelöscht", geloescht)

    if updates:
        updated = await repo.update(hid, **updates)
        if updated is None:
            raise HTTPException(status_code=404, detail="Haushalt nicht gefunden")
        household = updated

    return HouseholdOut(
        id=household.id,
        name=household.name,
        dietary_profile=household.dietary_profile or {},
        health_data_consent_at=household.health_data_consent_at,
        created_at=household.created_at,
    )


@router.get("/households", response_model=list[HouseholdOut])
async def list_households(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Listet alle Households des aktuellen Users."""
    households = await get_user_households(db, user_id)
    return [
        HouseholdOut(
            id=h.id,
            name=h.name,
            dietary_profile=h.dietary_profile or {},
            health_data_consent_at=h.health_data_consent_at,
            created_at=h.created_at,
        )
        for h in households
    ]


@router.get("/households/{hid}", response_model=HouseholdOut)
async def get_household(
    hid: UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    household = await require_household(db, user_id, hid)  # IDOR-Schutz
    return HouseholdOut(
        id=household.id,
        name=household.name,
        dietary_profile=household.dietary_profile or {},
        health_data_consent_at=household.health_data_consent_at,
        created_at=household.created_at,
    )


@router.post("/households/{hid}/members", response_model=MemberOut, status_code=201)
async def create_member(
    hid: UUID,
    body: MemberCreate,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    household = await require_household(db, user_id, hid)  # IDOR-Schutz

    mrepo = MemberRepository(db)
    member = await mrepo.create(
        household_id=hid,
        name=body.name,
        age=body.age,
        weight_kg=body.weight_kg,
        allergies=body.allergies or [],
        dietary_goals=body.dietary_goals or {},
        notes=body.notes,
        is_active=body.is_active,
    )
    return MemberOut(
        id=member.id,
        household_id=member.household_id,
        name=member.name,
        age=member.age,
        weight_kg=member.weight_kg,
        allergies=member.allergies or [],
        dietary_goals=member.dietary_goals or {},
        notes=member.notes,
        is_active=member.is_active,
    )


@router.patch("/households/{hid}/members/{mid}", response_model=MemberOut)
async def update_member(
    hid: UUID,
    mid: UUID,
    body: MemberUpdate,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """Mitglied aendern - u. a. den Portions-Faktor.

    Befund 01.12.2026: Der Regler "Portions-Faktoren" im Profil hielt seinen
    Wert nur im Browser-State; beim Speichern ging er verloren, weil es keinen
    Endpunkt dafuer gab. Der Faktor liegt in `dietary_goals["portion_factor"]`
    und wird vom Generator (`calculate_total_portions`) ausgewertet.
    """
    await require_household(db, user_id, hid)  # IDOR-Schutz

    mrepo = MemberRepository(db)
    member = await mrepo.get(mid)
    if member is None or member.household_id != hid:
        raise HTTPException(status_code=404, detail="Mitglied nicht gefunden")

    if body.name is not None:
        member.name = body.name
    if body.age is not None:
        member.age = body.age
    if body.weight_kg is not None:
        member.weight_kg = body.weight_kg
    if body.dislikes is not None:
        member.dislikes = body.dislikes
    if body.is_active is not None:
        member.is_active = body.is_active
    if body.dietary_goals is not None:
        # Zusammenfuehren, damit ein einzelner Schluessel nichts anderes loescht.
        zusammen = dict(member.dietary_goals or {})
        for schluessel, wert in body.dietary_goals.items():
            if wert is None:
                zusammen.pop(schluessel, None)
            else:
                zusammen[schluessel] = wert
        member.dietary_goals = zusammen

    await db.commit()
    await db.refresh(member)
    return MemberOut(
        id=member.id,
        household_id=member.household_id,
        name=member.name,
        age=member.age,
        weight_kg=member.weight_kg,
        allergies=member.allergies or [],
        dislikes=member.dislikes or [],
        dietary_goals=member.dietary_goals or {},
        notes=member.notes,
        is_active=member.is_active,
    )


@router.get("/households/{hid}/members", response_model=list[MemberOut])
async def list_members(
    hid: UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    household = await require_household(db, user_id, hid)  # IDOR-Schutz

    mrepo = MemberRepository(db)
    members = await mrepo.get_by_household(hid)
    return [
        MemberOut(
            id=m.id,
            household_id=m.household_id,
            name=m.name,
            age=m.age,
            weight_kg=m.weight_kg,
            allergies=m.allergies or [],
            dietary_goals=m.dietary_goals or {},
            notes=m.notes,
            is_active=m.is_active,
        )
        for m in members
    ]


@router.delete("/households/{hid}/members/{mid}", status_code=204)
async def delete_member(
    hid: UUID,
    mid: UUID,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    household = await require_household(db, user_id, hid)  # IDOR-Schutz

    mrepo = MemberRepository(db)
    member = await mrepo.get(mid)
    if not member or member.household_id != hid:
        raise HTTPException(status_code=404)

    await mrepo.delete(mid)