"""SPR-047: Admin-Rolle, serverseitiges Login-Limit und noindex-Header.

Befund: `UserOut` hatte kein `role`/`is_admin`, `/auth/me` lieferte keine
Admin-Kennzeichnung. Der Login des Feedback-Boards (HTTP-Basic) hatte kein
Rate-Limit – Passwort-Bruteforce war ungebremst. Die Board-Routen trugen
keinen `X-Robots-Tag`.

    cd backend && ../venv/bin/python -m pytest tests/test_spr047_admin.py -v
"""
from __future__ import annotations

import base64
import importlib
import os
import uuid

import httpx
import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.core.database import async_session_factory
from app.models.database import User
from app.routes.auth import me


@pytest.fixture
async def db():
    async with async_session_factory() as session:
        yield session
        await session.rollback()


async def _user(db, role: str | None = None) -> User:
    suffix = uuid.uuid4().hex[:8]
    user = User(
        email=f"spr047_{suffix}@example.com",
        password_hash="x",
        display_name="SPR047",
    )
    db.add(user)
    await db.flush()
    if role is not None:
        user.role = role
        await db.flush()
    await db.commit()
    await db.refresh(user)
    return user


@pytest.mark.asyncio
async def test_me_liefert_rolle_und_is_admin(db):
    """AK: /auth/me enthält is_admin; Default ist user, nicht Admin."""
    normal = await _user(db)
    out = await me(user_id=str(normal.id), db=db)
    assert out.role == "user"
    assert out.is_admin is False

    admin = await _user(db, role="admin")
    out_admin = await me(user_id=str(admin.id), db=db)
    assert out_admin.role == "admin"
    assert out_admin.is_admin is True


def _request(ip: str = "203.0.113.9", password: str | None = None) -> Request:
    headers = []
    if password is not None:
        token = base64.b64encode(f"sprossa:{password}".encode()).decode()
        headers.append((b"authorization", f"Basic {token}".encode()))
    return Request(
        {
            "type": "http",
            "method": "PATCH",
            "path": "/api/v1/feedback/items/x",
            "headers": headers,
            "client": (ip, 50000),
        }
    )


def _board_module():
    import app.routes.feedback_board as modul

    return importlib.reload(modul)


def test_sechs_fehlversuche_fuehren_zu_429(monkeypatch):
    """AK: 6 Fehlversuche → 429 (5 Versuche/15 Min, IP-gehasht)."""
    monkeypatch.setenv("DASHBOARD_PASSWORD", "geheim")
    monkeypatch.delenv("MM_BOARD_LOGIN_LIMIT", raising=False)
    modul = _board_module()
    assert modul._ADMIN_LIMIT == 5

    for versuch in range(1, 6):
        with pytest.raises(HTTPException) as fehler:
            modul.require_board_admin(_request(password="falsch"))
        assert fehler.value.status_code == 401, versuch

    with pytest.raises(HTTPException) as gesperrt:
        modul.require_board_admin(_request(password="falsch"))
    assert gesperrt.value.status_code == 429
    assert "Retry-After" in (gesperrt.value.headers or {})

    # Auch das richtige Passwort hilft während der Sperre nicht.
    with pytest.raises(HTTPException) as immer_noch:
        modul.require_board_admin(_request(password="geheim"))
    assert immer_noch.value.status_code == 429


def test_richtiges_passwort_setzt_zaehler_zurueck(monkeypatch):
    monkeypatch.setenv("DASHBOARD_PASSWORD", "geheim")
    modul = _board_module()
    for _ in range(3):
        with pytest.raises(HTTPException):
            modul.require_board_admin(_request(password="falsch"))
    modul.require_board_admin(_request(password="geheim"))  # kein Fehler
    # Nach dem Erfolg beginnt der Zähler wieder bei null.
    for versuch in range(1, 6):
        with pytest.raises(HTTPException) as fehler:
            modul.require_board_admin(_request(password="falsch"))
        assert fehler.value.status_code == 401, versuch


def test_verschiedene_ips_haben_eigene_zaehler(monkeypatch):
    monkeypatch.setenv("DASHBOARD_PASSWORD", "geheim")
    modul = _board_module()
    for _ in range(5):
        with pytest.raises(HTTPException):
            modul.require_board_admin(_request(ip="198.51.100.1", password="falsch"))
    with pytest.raises(HTTPException) as fehler:
        modul.require_board_admin(_request(ip="198.51.100.1", password="falsch"))
    assert fehler.value.status_code == 429
    # Andere IP bleibt unbeeinflusst (401, nicht 429).
    with pytest.raises(HTTPException) as andere:
        modul.require_board_admin(_request(ip="198.51.100.2", password="falsch"))
    assert andere.value.status_code == 401


@pytest.mark.asyncio
async def test_feedback_route_traegt_noindex_header():
    """AK: Serverseitiger Header X-Robots-Tag auf den Board-Routen."""
    from app.main import app

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        antwort = await client.get("/api/v1/feedback/items")
    assert antwort.status_code == 200
    assert "noindex" in antwort.headers.get("x-robots-tag", "").lower()


@pytest.mark.asyncio
async def test_admin_route_ohne_login_401():
    """Ohne Basic-Auth bleibt das Board gesperrt (401, nicht 500)."""
    from app.main import app

    os.environ["DASHBOARD_PASSWORD"] = "geheim"
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        antwort = await client.patch(
            f"/api/v1/feedback/items/{uuid.uuid4()}",
            json={"status": "backlog"},
        )
    assert antwort.status_code in (401, 429)
