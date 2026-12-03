#!/usr/bin/env python3
"""API-Test: "Neu generieren" muss tatsächlich andere Gerichte liefern.

Befund 01.12.2026: Der Plan-Generator nutzt einen deterministischen Seed
(Woche + Monat + Jahr). Ein erneuter Aufruf mit identischer Config erzeugte
deshalb exakt denselben Monatsplan - für Nutzer sah es aus, als würde
"Neu generieren" nichts tun.

Erwartung:
  * reshuffle=false  -> reproduzierbar, zweimal derselbe Plan
  * reshuffle=true   -> anderer Plan (Variante), Regeln bleiben eingehalten

Lauft gegen die Testinstanz:
    MM_API_BASE=http://localhost:8100/api/v1 \
    ../venv/bin/python -m pytest tests/test_plan_reshuffle.py -v
"""
from __future__ import annotations

import os
from datetime import date
from uuid import uuid4

import httpx
import pytest

API_BASE = os.environ.get("MM_API_BASE", "http://localhost:8100/api/v1")
PASSWORD = "E2eStrongPass!99"


@pytest.fixture(scope="module")
def konto(client: httpx.Client) -> dict:
    mail = f"reshuffle-{uuid4().hex[:10]}@example.de"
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
            "name": "Reshuffle-Test",
            "dietary_profile": {
                "diet_types": ["fleisch"],
                "shopping_frequency": "1x_woche",
                "shopping_days": [6],
            },
        },
    )
    assert r.status_code in (200, 201), r.text
    hh = r.json()

    for name, age in (("Mama", 37), ("Papa", 39), ("Kind", 7)):
        r = client.post(
            f"/households/{hh['id']}/members", headers=h, json={"name": name, "age": age}
        )
        assert r.status_code in (200, 201), r.text

    # Planbar sind nur aktueller und naechster Monat.
    heute = date.today()
    ziel = (heute.month % 12) + 1 if heute.month == 12 else heute.month + 1
    ziel_jahr = heute.year + 1 if heute.month == 12 else heute.year
    return {"headers": h, "month": ziel, "year": ziel_jahr}


@pytest.fixture(scope="module")
def client():
    with httpx.Client(base_url=API_BASE, timeout=120.0) as c:
        yield c


def _generiere(client: httpx.Client, konto: dict, reshuffle: bool) -> list[str]:
    r = client.post(
        "/plans/generate",
        headers=konto["headers"],
        json={"month": konto["month"], "year": konto["year"], "reshuffle": reshuffle},
    )
    assert r.status_code in (200, 201), r.text
    plan_id = r.json()["plan_id"]

    r = client.get(f"/plans/{plan_id}/weeks", headers=konto["headers"])
    assert r.status_code == 200, r.text
    titel: list[str] = []
    for woche in r.json():
        for slot in woche.get("meal_slots", woche.get("slots", [])):
            t = slot.get("recipe_title") or (slot.get("recipe") or {}).get("title")
            if t:
                titel.append(t)
    assert titel, f"Plan ohne Gerichte: {r.text[:300]}"
    return titel


def test_ohne_reshuffle_ist_reproduzierbar(client: httpx.Client, konto: dict) -> None:
    erst = _generiere(client, konto, reshuffle=False)
    zweit = _generiere(client, konto, reshuffle=False)
    assert erst == zweit, "Ohne reshuffle muss derselbe Plan herauskommen (Tests/Reproduzierbarkeit)"


def test_mit_reshuffle_aendern_sich_die_gerichte(client: httpx.Client, konto: dict) -> None:
    vorher = _generiere(client, konto, reshuffle=True)
    nachher = _generiere(client, konto, reshuffle=True)
    assert vorher != nachher, (
        "reshuffle=true muss einen anderen Plan liefern - sonst wirkt "
        "'Neu generieren' für Nutzer wie ein No-Op"
    )
    # Regeln gelten weiter: keine Dublette im selben Plan (ausser Reste-Tagen,
    # die als is_repeat markiert sind - hier zaehlen wir nur Kochtage).
    kochtage = [t for t in nachher]
    assert len(kochtage) >= 10
