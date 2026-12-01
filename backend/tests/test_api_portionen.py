#!/usr/bin/env python3
"""API-Test: Portions-Faktor eines Mitglieds speichern (Befund 01.12.2026).

Der Regler "Portions-Faktoren" im Profil hatte keinen Endpunkt - der Wert
verschwand nach "Speichern". Dieser Test deckt den Weg ab:
  Registrieren -> Haushalt -> Mitglied -> PATCH portion_factor -> erneut lesen.

Lauft gegen die Testinstanz:
    MM_API_BASE=http://localhost:8100/api/v1 \
    ../venv/bin/python -m pytest tests/test_api_portionen.py -v
"""
from __future__ import annotations

import os
from uuid import uuid4

import httpx
import pytest

API_BASE = os.environ.get("MM_API_BASE", "http://localhost:8100/api/v1")
PASSWORD = "E2eStrongPass!99"


@pytest.fixture(scope="module")
def client():
    with httpx.Client(base_url=API_BASE, timeout=30.0) as c:
        yield c


def _konto(client: httpx.Client) -> tuple[dict, str]:
    mail = f"portion-{uuid4().hex[:10]}@example.de"
    r = client.post(
        "/auth/register",
        json={"email": mail, "password": PASSWORD, "accepted_terms": True},
    )
    assert r.status_code in (200, 201), r.text
    token = r.json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}

    r = client.post(
        "/households",
        headers=h,
        json={
            "name": "Portionstest",
            "dietary_profile": {
                "diet_types": ["fleisch"],
                "shopping_frequency": "1x_woche",
                "shopping_days": [6],
            },
        },
    )
    assert r.status_code in (200, 201), r.text
    hh = r.json()

    r = client.post(
        f"/households/{hh['id']}/members",
        headers=h,
        json={"name": "Kind", "age": 9},
    )
    assert r.status_code in (200, 201), r.text
    return h, r.json()["id"]


def test_portion_factor_wird_gespeichert(client: httpx.Client) -> None:
    headers, member_id = _konto(client)
    hh_id = client.get("/households", headers=headers).json()[0]["id"]

    r = client.patch(
        f"/households/{hh_id}/members/{member_id}",
        headers=headers,
        json={"dietary_goals": {"portion_factor": 1.25}},
    )
    assert r.status_code == 200, r.text
    assert r.json()["dietary_goals"]["portion_factor"] == pytest.approx(1.25)

    # Erneut lesen: der Wert muss bleiben (vorher sprang er zurueck).
    r = client.get(f"/households/{hh_id}/members", headers=headers)
    assert r.status_code == 200, r.text
    mitglied = next(m for m in r.json() if m["id"] == member_id)
    assert mitglied["dietary_goals"]["portion_factor"] == pytest.approx(1.25)


def test_portion_factor_ueberschreibt_andere_ziele_nicht(client: httpx.Client) -> None:
    headers, member_id = _konto(client)
    hh_id = client.get("/households", headers=headers).json()[0]["id"]

    client.patch(
        f"/households/{hh_id}/members/{member_id}",
        headers=headers,
        json={"dietary_goals": {"portion_factor": 0.8, "ziel": "abnehmen"}},
    )
    r = client.patch(
        f"/households/{hh_id}/members/{member_id}",
        headers=headers,
        json={"dietary_goals": {"portion_factor": 1.4}},
    )
    assert r.status_code == 200, r.text
    ziele = r.json()["dietary_goals"]
    assert ziele["portion_factor"] == pytest.approx(1.4)
    assert ziele["ziel"] == "abnehmen"  # nicht mitgeloescht


def test_fremder_haushalt_darf_nicht_aendern(client: httpx.Client) -> None:
    headers_a, member_a = _konto(client)
    headers_b, _ = _konto(client)
    hh_b = client.get("/households", headers=headers_b).json()[0]["id"]

    r = client.patch(
        f"/households/{hh_b}/members/{member_a}",
        headers=headers_b,
        json={"dietary_goals": {"portion_factor": 2.0}},
    )
    assert r.status_code in (403, 404), r.text
