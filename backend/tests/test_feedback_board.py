#!/usr/bin/env python3
"""Tests fuer das Feedback-Board (Kanban + Up-/Downvotes) gegen die laufende API.

Deckt ab:
  * Eintrag anlegen (Start in "waitlist"), Honeypot,
  * Stimme geben, umschalten, zuruecknehmen (nie doppelt),
  * Statuswechsel nur mit Admin-Basic-Auth,
  * released setzt released_at,
  * Loeschen mit Auth.

Lauft gegen die Testinstanz:
    MM_API_BASE=http://localhost:8100/api/v1 \
    MM_DASHBOARD_USER=sprossa MM_DASHBOARD_PASSWORD=... \
    ../venv/bin/python -m pytest tests/test_feedback_board.py -v
"""
from __future__ import annotations

import os
import uuid

import httpx
import pytest

API_BASE = os.environ.get("MM_API_BASE", "http://localhost:8100/api/v1")
BOARD_USER = os.environ.get("MM_DASHBOARD_USER", "sprossa")
BOARD_PASSWORD = os.environ.get("MM_DASHBOARD_PASSWORD", "")
ADMIN = (BOARD_USER, BOARD_PASSWORD)
# Admin-Aktionen brauchen das Dashboard-Passwort. Fehlt es (z. B. wenn nur ein
# Teil der Suite laeuft), darf der Test nicht als Fehler erscheinen - die
# Nicht-Admin-Faelle laufen weiter.
braucht_admin = pytest.mark.skipif(
    not BOARD_PASSWORD, reason="MM_DASHBOARD_PASSWORD nicht gesetzt"
)


@pytest.fixture()
def client():
    with httpx.Client(base_url=API_BASE, timeout=30.0) as c:
        yield c


def _neu(c: httpx.Client, titel: str, **extra) -> str:
    r = c.post("/feedback/items", json={"title": titel, "type": "feature", **extra})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _aufraeumen(c: httpx.Client, item_id: str) -> None:
    c.delete(f"/feedback/items/{item_id}", auth=ADMIN)


@braucht_admin
def test_eintrag_anlegen_und_listen(client):
    titel = f"Testwunsch {uuid.uuid4().hex[:6]}"
    item_id = _neu(client, titel, description="Bitte Kuchenplaner", author_name="Tester")
    try:
        r = client.get("/feedback/items?sort=neu")
        assert r.status_code == 200, r.text
        eintrag = next(i for i in r.json() if i["id"] == item_id)
        assert eintrag["status"] == "waitlist"
        assert eintrag["type"] == "feature"
        assert eintrag["votes_up"] == 0 and eintrag["votes_down"] == 0
        assert eintrag["my_vote"] == 0
    finally:
        _aufraeumen(client, item_id)


def test_honeypot_speichert_nichts(client):
    titel = f"Botwunsch {uuid.uuid4().hex[:6]}"
    r = client.post("/feedback/items", json={"title": titel, "website": "http://spam.example"})
    assert r.status_code == 201
    assert r.json()["id"] is None
    ids = [i["title"] for i in client.get("/feedback/items").json()]
    assert titel not in ids


@braucht_admin
def test_stimme_geben_umschalten_zuruecknehmen(client):
    item_id = _neu(client, f"Stimmtest {uuid.uuid4().hex[:6]}")
    try:
        r = client.post(f"/feedback/items/{item_id}/vote", json={"direction": 1})
        assert r.status_code == 200, r.text
        assert (r.json()["votes_up"], r.json()["votes_down"], r.json()["my_vote"]) == (1, 0, 1)

        # Gleiche Richtung nochmal -> Stimme zurueckgenommen
        r = client.post(f"/feedback/items/{item_id}/vote", json={"direction": 1})
        assert (r.json()["votes_up"], r.json()["votes_down"], r.json()["my_vote"]) == (0, 0, 0)

        # Gegenstimme
        r = client.post(f"/feedback/items/{item_id}/vote", json={"direction": -1})
        assert (r.json()["votes_up"], r.json()["votes_down"], r.json()["my_vote"]) == (0, 1, -1)

        # Wechsel auf dafuer -> keine zwei Stimmen
        r = client.post(f"/feedback/items/{item_id}/vote", json={"direction": 1})
        assert (r.json()["votes_up"], r.json()["votes_down"]) == (1, 0)

        # In der Liste erscheint meine Stimme
        eintrag = next(i for i in client.get("/feedback/items").json() if i["id"] == item_id)
        assert eintrag["my_vote"] == 1
        assert eintrag["score"] == 1
    finally:
        _aufraeumen(client, item_id)


@braucht_admin
def test_ungueltige_stimme(client):
    item_id = _neu(client, f"Ungueltig {uuid.uuid4().hex[:6]}")
    try:
        r = client.post(f"/feedback/items/{item_id}/vote", json={"direction": 5})
        assert r.status_code == 422
    finally:
        _aufraeumen(client, item_id)


@braucht_admin
def test_statuswechsel_nur_mit_auth(client):
    item_id = _neu(client, f"Statustest {uuid.uuid4().hex[:6]}")
    try:
        ohne = client.patch(f"/feedback/items/{item_id}", json={"status": "development"})
        assert ohne.status_code == 401, ohne.text

        mit = client.patch(
            f"/feedback/items/{item_id}", json={"status": "development"}, auth=ADMIN
        )
        assert mit.status_code == 200, mit.text
        assert mit.json()["status"] == "development"

        released = client.patch(
            f"/feedback/items/{item_id}", json={"status": "released"}, auth=ADMIN
        )
        assert released.status_code == 200
        assert released.json()["released_at"] is not None

        # Unbekannter Status wird abgelehnt
        kaputt = client.patch(f"/feedback/items/{item_id}", json={"status": "quatsch"}, auth=ADMIN)
        assert kaputt.status_code == 422
    finally:
        _aufraeumen(client, item_id)


@braucht_admin
def test_sortierung_nach_score(client):
    ids = [
        _neu(client, f"Sort A {uuid.uuid4().hex[:6]}"),
        _neu(client, f"Sort B {uuid.uuid4().hex[:6]}"),
    ]
    try:
        # B bekommt zwei Hochstimmen (zwei verschiedene IP-Hashes sind hier
        # nicht moeglich - deshalb nur pruefen, dass der Score sortiert).
        client.post(f"/feedback/items/{ids[1]}/vote", json={"direction": 1})
        liste = client.get("/feedback/items?sort=votes").json()
        punkte = [i["score"] for i in liste]
        assert punkte == sorted(punkte, reverse=True)
    finally:
        for i in ids:
            _aufraeumen(client, i)