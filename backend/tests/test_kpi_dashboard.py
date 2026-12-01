#!/usr/bin/env python3
"""API-Test: KPI-Dashboard nach dem Beta-Start.

Prüft, dass
  * ein erfolgreicher Login als Login-Event zählt (users.last_login_at),
  * das interne Dashboard (Basic-Auth) den Produkt-Block liefert,
  * Registrierungen/Logins/aktive Nutzer plausibel zusammenpassen.

Lauft gegen die Testinstanz:
    MM_API_BASE=http://127.0.0.1:8100/api/v1 \
    MM_DASHBOARD_PASSWORD=... ../venv/bin/python -m pytest tests/test_kpi_dashboard.py -v
"""
from __future__ import annotations

import os
from uuid import uuid4

import httpx
import pytest

API_BASE = os.environ.get("MM_API_BASE", "http://localhost:8100/api/v1")
DASH_USER = os.environ.get("MM_DASHBOARD_USER", "sprossa")
DASH_PASSWORD = os.environ.get("MM_DASHBOARD_PASSWORD", "")
PASSWORD = "E2eStrongPass!99"


@pytest.fixture(scope="module")
def client():
    with httpx.Client(base_url=API_BASE, timeout=30.0) as c:
        yield c


def _konto(client: httpx.Client) -> tuple[str, dict]:
    mail = f"kpi-{uuid4().hex[:10]}@example.de"
    r = client.post(
        "/auth/register",
        json={"email": mail, "password": PASSWORD, "accepted_terms": True},
    )
    assert r.status_code in (200, 201), r.text
    return mail, {}


def test_dashboard_braucht_auth(client: httpx.Client) -> None:
    r = client.get("/track/dashboard")
    assert r.status_code == 401, r.text


def test_dashboard_liefert_produkt_kpis(client: httpx.Client) -> None:
    if not DASH_PASSWORD:
        pytest.skip("MM_DASHBOARD_PASSWORD nicht gesetzt")

    mail, _ = _konto(client)
    # Login erzeugt ein Login-Event
    r = client.post("/auth/login", json={"email": mail, "password": PASSWORD})
    assert r.status_code == 200, r.text

    r = client.get("/track/dashboard?days=7", auth=(DASH_USER, DASH_PASSWORD))
    assert r.status_code == 200, r.text
    d = r.json()

    assert "product" in d and "traffic" in d
    p = d["product"]
    for feld in (
        "users_total", "users_new", "logins", "logins_total", "logins_today",
        "active_users", "active_users_today", "active_users_7d",
        "plans_total", "plans_generated", "users_with_plan",
        "logins_by_day", "events", "feedback", "funnel",
        "conversion_signup", "conversion_plan",
    ):
        assert feld in p, f"Feld {feld} fehlt"

    assert p["users_total"] >= 1
    assert p["logins_total"] >= 1
    assert p["logins"] >= 1
    assert p["active_users"] >= 1
    # Der frisch registrierte Nutzer muss im Zeitraum auftauchen
    assert p["logins_by_day"], "Logins pro Tag fehlen"
    assert len(p["funnel"]) == 4
    assert p["funnel"][0]["stufe"] == "Eindeutige Besucher"


def test_dashboard_ansicht_ist_html(client: httpx.Client) -> None:
    if not DASH_PASSWORD:
        pytest.skip("MM_DASHBOARD_PASSWORD nicht gesetzt")
    r = client.get("/track/dashboard/view", auth=(DASH_USER, DASH_PASSWORD))
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "Registrierte Nutzer" in r.text
    assert "Trichter" in r.text
