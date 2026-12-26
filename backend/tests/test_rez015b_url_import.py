#!/usr/bin/env python3
"""REZ-015b: Rezept per Link einlesen (schema.org/Recipe).

Drei Ebenen:
* Parser-Ebene mit festen HTML-Schnipseln (kein Netz),
* Endpunkt-Ebene: falsche Adressen und Seiten ohne Rezeptdaten werden mit einer
  verstaendlichen 422 abgelehnt,
* ein echter Abruf bei Chefkoch (uebersprungen, wenn das Netz fehlt).
"""
from __future__ import annotations

import os

import httpx
import pytest

API_BASE = os.environ.get("MM_API_BASE", "http://localhost:8100/api/v1")
PASSWORD = "F2StrongPass!99"

JSON_LD = """<html><head>
<script type="application/ld+json">{"@context":"https://schema.org","@graph":[
 {"@type":"WebSite","name":"Beispiel"},
 {"@type":"Recipe","name":"Testeintopf","description":"Einfach.",
  "recipeIngredient":["1 kg Kartoffel(n)","2 EL Olivenöl"],
  "recipeYield":["4","4 Portionen"],
  "prepTime":"PT10M","cookTime":"PT20M",
  "keywords":"Winter, Eintopf, Suppe, Unfug",
  "recipeInstructions":[{"@type":"HowToSection","itemListElement":[
     {"@type":"HowToStep","text":"Kartoffeln schälen."},
     {"@type":"HowToStep","text":"Alles 20 Minuten köcheln."}]}]}]}
</script></head><body>Rezept</body></html>"""


def _api_erreichbar() -> bool:
    try:
        return httpx.get(API_BASE.replace("/api/v1", "/health"), timeout=3).status_code == 200
    except Exception:
        return False


def test_parser_liest_json_ld_aus_graph() -> None:
    from app.services.url_import import (
        _dauer_minuten, _rezept_objekt, _schritte_flach, _tags_aus_keywords, _zutat_text,
    )

    objekt = _rezept_objekt(JSON_LD)
    assert objekt is not None, "Recipe steckt in @graph und muss dort gefunden werden"
    assert objekt["name"] == "Testeintopf"
    assert [_zutat_text(z) for z in objekt["recipeIngredient"]] == [
        "1 kg Kartoffel", "2 EL Olivenöl"
    ], "Der Plural-Zusatz (n) gehoert nicht in den Zutatennamen"

    schritte = _schritte_flach(objekt["recipeInstructions"])
    assert schritte == ["Kartoffeln schälen.", "Alles 20 Minuten köcheln."]

    assert _dauer_minuten("PT10M") == 10
    assert _dauer_minuten("PT1H20M") == 80
    assert _dauer_minuten(None) is None

    # Keywords auf das Vokabular abbilden — „Unfug" faellt raus, „Winter" wird „winter"
    tags = _tags_aus_keywords(objekt["keywords"])
    assert "winter" in tags and "eintopf" in tags
    assert "unfug" not in tags


def test_parser_ohne_rezeptdaten() -> None:
    from app.services.url_import import _rezept_objekt

    assert _rezept_objekt("<html><body>nur Text</body></html>") is None


def test_ungueltige_und_interne_adressen_werden_abgelehnt() -> None:
    from app.services.url_import import ImportFehler, _pruefe_url

    for adresse in ("ftp://example.com/x", "kein-link", "http://127.0.0.1:8000/", "http://192.168.0.5/"):
        with pytest.raises(ImportFehler):
            _pruefe_url(adresse)


@pytest.mark.skipif(not _api_erreichbar(), reason="API nicht erreichbar")
def test_endpunkt_meldet_fehlende_rezeptdaten() -> None:
    with httpx.Client(timeout=30) as c:
        mail = f"rez15b-{os.urandom(4).hex()}@sprossa-testmail.de"
        r = c.post(
            f"{API_BASE}/auth/register",
            json={"email": mail, "password": PASSWORD, "accepted_terms": True},
        )
        assert r.status_code in (200, 201), r.text
        token = r.json()["access_token"]
        kopf = {"Authorization": f"Bearer {token}"}

        r = c.post(f"{API_BASE}/recipes/import-url", headers=kopf, json={"url": "http://127.0.0.1/"})
        assert r.status_code == 422, r.text

        r = c.post(
            f"{API_BASE}/recipes/import-url", headers=kopf,
            json={"url": "https://example.com/"},
        )
        assert r.status_code == 422, r.text
        assert "Rezeptdaten" in r.json()["detail"], r.text


def test_echter_abruf_bei_chefkoch() -> None:
    """Netzabhaengig — wird uebersprungen, wenn Chefkoch nicht erreichbar ist."""
    from app.services.url_import import ImportFehler, hole_rezept

    url = "https://www.chefkoch.de/rezepte/1033821208509812/Kartoffelsuppe.html"
    try:
        vorschlag = hole_rezept(url)
    except ImportFehler as e:
        pytest.skip(f"Netz/Seite nicht verfügbar: {e}")

    assert vorschlag["title"].startswith("Omas Kartoffelsuppe")
    assert vorschlag["servings"] == 4
    assert vorschlag["prep_time_minutes"] == 10 and vorschlag["cook_time_minutes"] == 20
    assert len(vorschlag["ingredients"]) >= 4
    assert len(vorschlag["steps"]) >= 5
    # Zutaten im Format, das der Text-Import im Wizard weiterverarbeitet
    assert any(z.endswith("Kartoffel") for z in vorschlag["ingredients"]), vorschlag["ingredients"]
    assert vorschlag["source_host"] == "www.chefkoch.de"
