#!/usr/bin/env python3
"""F2 – Eigene Rezepte: anlegen, Zutaten, Foto, Grenzen, Löschen.

Prüft die Route gegen die laufende API (Standard: Testinstanz :8100). Der Test
legt einen frischen Haushalt an, damit er wiederholbar ist, und räumt am Ende
sein Rezept wieder weg.

Belegt die vier Fehler, die F2 ausgelöst haben:
* Rezept landete im Haushalt „Nutzer-ID" statt im echten Haushalt,
* Zutaten aus dem Request wurden nie gespeichert,
* es gab keinen Upload-Weg für ein Foto,
* Katalogrezepte sind nicht löschbar, eigene schon (solange sie nicht im Plan stehen).
"""
from __future__ import annotations

import io
import os
from uuid import uuid4

import httpx
import pytest
from PIL import Image

API_BASE = os.environ.get("MM_API_BASE", "http://localhost:8100/api/v1")
PASSWORD = "F2StrongPass!99"


def _api_erreichbar() -> bool:
    try:
        return httpx.get(API_BASE.replace("/api/v1", "/health"), timeout=3).status_code == 200
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _api_erreichbar(), reason="API nicht erreichbar")


def _kopf(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _setup_haushalt(c: httpx.Client) -> str:
    mail = f"f2-{uuid4().hex[:10]}@sprossa-testmail.de"
    r = c.post(
        f"{API_BASE}/auth/register",
        json={"email": mail, "password": PASSWORD, "accepted_terms": True},
    )
    assert r.status_code in (200, 201), r.text
    token = r.json()["access_token"]

    r = c.post(f"{API_BASE}/households", json={"name": "F2 Haushalt"}, headers=_kopf(token))
    assert r.status_code in (200, 201), r.text
    hid = r.json().get("id") or r.json().get("household_id")

    r = c.post(
        f"{API_BASE}/households/{hid}/members",
        json={"name": "Erwachsener", "role": "adult", "age_group": "adult"},
        headers=_kopf(token),
    )
    assert r.status_code in (200, 201), r.text
    return token


def _zutaten(c: httpx.Client, token: str) -> list[dict]:
    r = c.get(f"{API_BASE}/ingredients", headers=_kopf(token))
    assert r.status_code == 200, r.text
    daten = r.json()
    assert len(daten) >= 2, "Katalog braucht mindestens zwei Zutaten"
    return daten[:2]


def _testbild() -> bytes:
    im = Image.new("RGB", (1600, 1000), (58, 125, 68))
    puffer = io.BytesIO()
    im.save(puffer, "PNG")
    return puffer.getvalue()


def test_rezept_anlegen_mit_zutaten_im_richtigen_haushalt() -> None:
    with httpx.Client(timeout=20) as c:
        token = _setup_haushalt(c)
        zutaten = _zutaten(c, token)
        haushalte = c.get(f"{API_BASE}/households", headers=_kopf(token)).json()
        hid = haushalte[0]["id"] if isinstance(haushalte, list) else haushalte["items"][0]["id"]

        r = c.post(
            f"{API_BASE}/recipes",
            headers=_kopf(token),
            json={
                "title": "Testeintopf aus dem Test",
                "description": "Nur für den Test.",
                "servings": 4,
                "prep_time_minutes": 10,
                "cook_time_minutes": 20,
                "difficulty": "easy",
                "instructions": "Alles in einen Topf.\n20 Minuten köcheln.",
                "kid_friendly_tip": "Kinder rühren um.",
                "ingredients": [
                    {"ingredient_id": zutaten[0]["id"], "quantity": 200, "unit": "g"},
                    {"ingredient_id": zutaten[1]["id"], "quantity": 2, "unit": "Stück"},
                ],
            },
        )
        assert r.status_code == 201, r.text
        rezept = r.json()
        rid = rezept["id"]

        detail = c.get(f"{API_BASE}/recipes/{rid}", headers=_kopf(token)).json()
        assert detail["title"] == "Testeintopf aus dem Test"
        assert len(detail.get("ingredients") or []) == 2, "Zutaten wurden nicht angelegt"
        # Haushalt korrekt aufgelöst (nicht die Nutzer-ID)
        assert str(detail.get("household_id", hid)) in (hid, str(hid)) or detail.get("household_id") is None

        # Aufräumen
        assert c.delete(f"{API_BASE}/recipes/{rid}", headers=_kopf(token)).status_code == 204


def test_foto_hochladen_und_ausliefern() -> None:
    with httpx.Client(timeout=30) as c:
        token = _setup_haushalt(c)
        zutaten = _zutaten(c, token)
        r = c.post(
            f"{API_BASE}/recipes",
            headers=_kopf(token),
            json={
                "title": "Testgericht mit Foto",
                "servings": 2,
                "ingredients": [{"ingredient_id": zutaten[0]["id"], "quantity": 1, "unit": "Stück"}],
            },
        )
        assert r.status_code == 201, r.text
        rid = r.json()["id"]

        r = c.post(
            f"{API_BASE}/recipes/{rid}/image",
            headers=_kopf(token),
            files={"file": ("foto.png", _testbild(), "image/png")},
        )
        assert r.status_code == 200, r.text
        daten = r.json()
        assert daten["image_url"] == f"/media/recipes/{rid}.webp"
        assert daten["image_source"] == "household"

        # Auslieferung über den API-Pfad (Caddy proxyt in Produktion hierher)
        bild = c.get(f"{API_BASE.replace('/api/v1', '')}{daten['image_url']}")
        assert bild.status_code == 200, bild.text
        assert bild.headers["content-type"].startswith("image/webp")
        with Image.open(io.BytesIO(bild.content)) as im:
            assert im.size == (1200, 800), f"Falsche Bildgröße: {im.size}"

        assert c.delete(f"{API_BASE}/recipes/{rid}", headers=_kopf(token)).status_code == 204


def test_katalogrezept_bekommt_kein_eigenes_foto_und_ist_nicht_loeschbar() -> None:
    with httpx.Client(timeout=20) as c:
        token = _setup_haushalt(c)
        katalog = c.get(f"{API_BASE}/recipes", headers=_kopf(token)).json()
        if not katalog:
            pytest.skip("Kein Katalogrezept vorhanden")
        rid = katalog[0]["id"]

        r = c.post(
            f"{API_BASE}/recipes/{rid}/image",
            headers=_kopf(token),
            files={"file": ("foto.png", _testbild(), "image/png")},
        )
        # Fremdes/Katalogrezept ist in einem anderen Haushalt: 404 statt 403,
        # damit die Existenz nicht nach außen leakt.
        assert r.status_code == 404, r.text

        assert c.delete(f"{API_BASE}/recipes/{rid}", headers=_kopf(token)).status_code == 404


def test_unbekannte_zutat_wird_abgelehnt() -> None:
    with httpx.Client(timeout=20) as c:
        token = _setup_haushalt(c)
        r = c.post(
            f"{API_BASE}/recipes",
            headers=_kopf(token),
            json={
                "title": "Testgericht kaputt",
                "servings": 2,
                "ingredients": [{"ingredient_id": str(uuid4()), "quantity": 1, "unit": "g"}],
            },
        )
        assert r.status_code == 422, r.text


def test_limit_eigene_rezepte() -> None:
    """51. eigenes Rezept wird mit 409 abgelehnt (Grenze 50)."""
    with httpx.Client(timeout=60) as c:
        token = _setup_haushalt(c)
        zutaten = _zutaten(c, token)
        erstellt = []
        for i in range(50):
            r = c.post(
                f"{API_BASE}/recipes",
                headers=_kopf(token),
                json={
                    "title": f"Limit-Test {i}",
                    "servings": 2,
                    "ingredients": [{"ingredient_id": zutaten[0]["id"], "quantity": 1, "unit": "g"}],
                },
            )
            assert r.status_code == 201, f"Rezept {i}: {r.status_code} {r.text}"
            erstellt.append(r.json()["id"])

        r = c.post(
            f"{API_BASE}/recipes",
            headers=_kopf(token),
            json={
                "title": "Limit-Test 51",
                "servings": 2,
                "ingredients": [{"ingredient_id": zutaten[0]["id"], "quantity": 1, "unit": "g"}],
            },
        )
        assert r.status_code == 409, r.text

        for rid in erstellt:
            c.delete(f"{API_BASE}/recipes/{rid}", headers=_kopf(token))
