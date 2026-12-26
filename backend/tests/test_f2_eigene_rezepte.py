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
                "instructions": "Anrichten.",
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
                    # REZ-020: ohne Schritte wird kein Rezept mehr angelegt
                    "instructions": "Kochen.",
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
                "instructions": "Kochen.",
                "ingredients": [{"ingredient_id": zutaten[0]["id"], "quantity": 1, "unit": "g"}],
            },
        )
        assert r.status_code == 409, r.text

        for rid in erstellt:
            c.delete(f"{API_BASE}/recipes/{rid}", headers=_kopf(token))


# ─── Retest 26.12. (REZ-020, 021, 024, 026) ───────────────────────────────


def test_rezept_ohne_zutaten_oder_schritte_wird_abgelehnt() -> None:
    """REZ-020: Ein leeres Rezept war speicherbar und damit planbar."""
    with httpx.Client(timeout=20) as c:
        token = _setup_haushalt(c)
        zutaten = _zutaten(c, token)
        kopf = _kopf(token)

        ohne_zutaten = c.post(
            f"{API_BASE}/recipes", headers=kopf,
            json={"title": "Leerer Entwurf", "servings": 4, "instructions": "Kochen."},
        )
        assert ohne_zutaten.status_code == 422, ohne_zutaten.text

        ohne_schritte = c.post(
            f"{API_BASE}/recipes", headers=kopf,
            json={
                "title": "Ohne Schritte", "servings": 4,
                "ingredients": [{"ingredient_id": zutaten[0]["id"], "quantity": 200, "unit": "g"}],
            },
        )
        assert ohne_schritte.status_code == 422, ohne_schritte.text

        # „Schnell" darf ohne Zeitangabe nicht abgeleitet werden.
        r = c.post(
            f"{API_BASE}/recipes", headers=kopf,
            json={
                "title": "Ohne Zeit", "servings": 4, "instructions": "Mischen.",
                "ingredients": [{"ingredient_id": zutaten[0]["id"], "quantity": 200, "unit": "g"}],
            },
        )
        assert r.status_code == 201, r.text
        assert "schnell" not in (r.json().get("tags") or []), r.json().get("tags")
        c.delete(f"{API_BASE}/recipes/{r.json()['id']}", headers=kopf)


def test_eigene_zutat_ist_ungeprueft_und_verhindert_vegan() -> None:
    """REZ-021: eigene Zutaten galten als allergenfrei und vegan."""
    with httpx.Client(timeout=20) as c:
        token = _setup_haushalt(c)
        kopf = _kopf(token)
        zutaten = _zutaten(c, token)

        eigen = c.post(
            f"{API_BASE}/ingredients", headers=kopf,
            json={"name": f"Testgewürz {uuid4().hex[:6]}", "category": "Gewürze"},
        )
        assert eigen.status_code == 201, eigen.text
        assert eigen.json()["allergens_checked"] is False

        r = c.post(
            f"{API_BASE}/recipes", headers=kopf,
            json={
                "title": "Allergen-Test", "servings": 4, "instructions": "Mischen.",
                "tags": ["vegan"],
                "ingredients": [
                    {"ingredient_id": zutaten[0]["id"], "quantity": 200, "unit": "g"},
                    {"ingredient_id": eigen.json()["id"], "quantity": 1, "unit": "TL"},
                ],
            },
        )
        assert r.status_code == 201, r.text
        rezept = r.json()
        assert rezept["allergens_complete"] is False
        assert not ({"vegan", "vegetarisch"} & set(rezept["tags"] or [])), rezept["tags"]

        c.delete(f"{API_BASE}/recipes/{rezept['id']}", headers=kopf)
        assert c.delete(f"{API_BASE}/ingredients/{eigen.json()['id']}", headers=kopf).status_code == 204


def test_negative_menge_und_patch_antwort() -> None:
    """REZ-024: negative Mengen; REZ-026: PATCH antwortete ohne Zutaten."""
    with httpx.Client(timeout=20) as c:
        token = _setup_haushalt(c)
        kopf = _kopf(token)
        zutaten = _zutaten(c, token)

        negativ = c.post(
            f"{API_BASE}/recipes", headers=kopf,
            json={
                "title": "Negativ-Test", "servings": 4, "instructions": "Kochen.",
                "ingredients": [{"ingredient_id": zutaten[0]["id"], "quantity": -3, "unit": "g"}],
            },
        )
        assert negativ.status_code == 422, negativ.text

        r = c.post(
            f"{API_BASE}/recipes", headers=kopf,
            json={
                "title": "Patch-Test", "servings": 4, "instructions": "Kochen.",
                "ingredients": [{"ingredient_id": zutaten[0]["id"], "quantity": 200, "unit": "g"}],
            },
        )
        rid = r.json()["id"]
        patch_antwort = c.patch(
            f"{API_BASE}/recipes/{rid}", headers=kopf,
            json={
                "ingredients": [
                    {"ingredient_id": zutaten[0]["id"], "quantity": 300, "unit": "g",
                     "substitution_note": "als Einlage"},
                ]
            },
        )
        assert patch_antwort.status_code == 200, patch_antwort.text
        zutaten_patch = patch_antwort.json().get("ingredients") or []
        assert len(zutaten_patch) == 1, f"PATCH lieferte {zutaten_patch}"
        assert zutaten_patch[0]["quantity"] == 300
        # REZ-022: Notiz kommt mit
        assert zutaten_patch[0]["substitution_note"] == "als Einlage"
        c.delete(f"{API_BASE}/recipes/{rid}", headers=kopf)

        # REZ-010: kg + g wird zusammengefuehrt
        r = c.post(
            f"{API_BASE}/recipes", headers=kopf,
            json={
                "title": "Einheiten-Test", "servings": 4, "instructions": "Kochen.",
                "ingredients": [
                    {"ingredient_id": zutaten[0]["id"], "quantity": 1, "unit": "kg"},
                    {"ingredient_id": zutaten[0]["id"], "quantity": 200, "unit": "g"},
                ],
            },
        )
        assert r.status_code == 201, r.text
        detail = c.get(f"{API_BASE}/recipes/{r.json()['id']}", headers=kopf).json()
        mengen = [(z["quantity"], z["unit"]) for z in detail.get("ingredients") or []]
        assert mengen == [(1.2, "kg")], mengen
        c.delete(f"{API_BASE}/recipes/{r.json()['id']}", headers=kopf)


def test_beilage_landet_weder_im_plan_noch_in_tauschvorschlaegen() -> None:
    """REZ-006: Nachweis, dass „side"-Rezepte nicht eingeplant werden."""
    import datetime as _dt

    with httpx.Client(timeout=60) as c:
        token = _setup_haushalt(c)
        kopf = _kopf(token)
        zutaten = _zutaten(c, token)

        beilage = c.post(
            f"{API_BASE}/recipes", headers=kopf,
            json={
                "title": f"Testbeilage {uuid4().hex[:6]}", "servings": 4,
                "instructions": "Anrichten.", "role": "side",
                "ingredients": [{"ingredient_id": zutaten[0]["id"], "quantity": 1, "unit": "Bund"}],
            },
        )
        assert beilage.status_code == 201, beilage.text
        side_id = beilage.json()["id"]
        assert beilage.json()["role"] == "side"

        heute = _dt.date.today()
        monat = (heute + _dt.timedelta(days=32)).month
        jahr = (heute + _dt.timedelta(days=32)).year
        plan = c.post(
            f"{API_BASE}/plans/generate", headers=kopf,
            json={"month": monat, "year": jahr},
        )
        assert plan.status_code in (200, 201), plan.text
        plan_id = plan.json()["plan_id"]

        wochen = c.get(f"{API_BASE}/plans/{plan_id}/weeks", headers=kopf).json()
        slot_ids = [
            (weiter, slot)
            for weiter in wochen
            for slot in weiter.get("meal_slots", [])
        ]
        assert slot_ids, "Plan ohne Slots — Test nicht aussagekraeftig"
        assert all(slot["recipe_id"] != side_id for _, slot in slot_ids), "Beilage wurde eingeplant"

        # Tauschvorschlaege duerfen die Beilage auch nicht anbieten.
        _, erster = slot_ids[0]
        alt = c.get(
            f"{API_BASE}/plans/{plan_id}/slots/{erster['id']}/alternatives", headers=kopf
        )
        if alt.status_code == 200:
            ids = {v.get("recipe_id") for v in (alt.json() or [])}
            assert side_id not in ids, "Beilage steht in den Tauschvorschlaegen"

        assert c.delete(f"{API_BASE}/recipes/{side_id}", headers=kopf).status_code == 204