#!/usr/bin/env python3
"""Beta-Gate-Test (S-08): frischer Account durch den kompletten Flow.

Wiederholbarer Ersatz fuer den manuellen Klicken-Test: legt ein neues Konto
an, fuellt das Profil wie im Onboarding, generiert den Monatsplan und prueft
die Gates G1-G4 sowie die S-06-Datenqualitaet der Einkaufsliste.

Lauft gegen die laufende API:
    MM_API_BASE=http://localhost:8100/api/v1 \
    ../venv/bin/python -m pytest tests/test_e2e_beta_gates.py -v
"""

import os
import re
from datetime import date
from uuid import uuid4

import httpx

API_BASE = os.environ.get("MM_API_BASE", "http://localhost:8100/api/v1")
PASSWORT = "BetaGatePass!99"


def _monat() -> tuple[int, int]:
    """Aktueller Monat als (Monat, Jahr).

    Die API erlaubt nur den aktuellen oder naechsten Monat - ein hartkodierter
    Monat laesst die Tests mit dem Kalender verrotten (Befund 01.12.2026).
    """
    heute = date.today()
    return heute.month, heute.year


def _client() -> httpx.Client:
    return httpx.Client(base_url=API_BASE, timeout=90.0)


def _konto_mit_profil(
    c: httpx.Client, monat: int, jahr: int, shopping_days: list[int]
) -> tuple[dict, str, dict]:
    """Registrierung -> Haushalt -> Mitglied -> Profil (wie Onboarding)."""
    email = f"betagate-{uuid4().hex[:8]}@sprossa-test.de"
    r = c.post(
        "/auth/register",
        json={"email": email, "password": PASSWORT, "accepted_terms": True},
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}

    r = c.post("/households", json={"name": "Beta-Gate-Haushalt"}, headers=h)
    assert r.status_code == 201, r.text
    hh = r.json()

    r = c.post(
        f"/households/{hh['id']}/members",
        json={"name": "Testperson", "age": 34},
        headers=h,
    )
    assert r.status_code == 201, r.text

    profil = {
        "diet_types": ["fleisch", "fisch", "vegetarisch"],
        "allergies": [],
        "preferred_cuisines": ["deutsch", "italienisch"],
        "time_budget": "15_30",
        "preferred_supermarket": "edeka",
        "monthly_budget_range": "400_600",
        "shopping_frequency": "2x_woche",
        "shopping_days": shopping_days,
    }
    r = c.put(
        f"/households/{hh['id']}",
        json={"dietary_profile": profil, "health_data_consent": True},
        headers=h,
    )
    assert r.status_code == 200, r.text
    return h, hh["id"], {"email": email, "month": monat, "year": jahr}


def test_g1_registrierung_bis_plan():
    """G1: Registrierung -> Onboarding -> Plan ohne Zwischenstopp."""
    with _client() as c:
        h, hh_id, _ = _konto_mit_profil(c, monat=_monat()[0], jahr=_monat()[1], shopping_days=[6])

        r = c.post("/plans/generate", json={"month": _monat()[0], "year": _monat()[1]}, headers=h)
        assert r.status_code == 201, r.text
        plan = r.json()
        assert plan["plan_id"]
        assert plan["meal_slots_total"] > 0

        # Dashboard "Heute" braucht einen Slot fuer ein mindestens vorhandenes Datum
        r = c.get("/plans", headers=h)
        assert r.status_code == 200
        assert any(p["id"] == plan["plan_id"] for p in r.json()), "Plan fehlt in Liste"


def test_g2_monatsgrenze_und_eindeutige_tage():
    """G1/S-08: Der Plan enthaelt nur Tage seines Monats, jeden genau einmal."""
    with _client() as c:
        h, hh_id, _ = _konto_mit_profil(c, monat=_monat()[0], jahr=_monat()[1], shopping_days=[6])
        r = c.post("/plans/generate", json={"month": _monat()[0], "year": _monat()[1]}, headers=h)
        assert r.status_code == 201, r.text
        plan_id = r.json()["plan_id"]

        r = c.get(f"/plans/{plan_id}/weeks", headers=h)
        assert r.status_code == 200, r.text
        tage = [s["date"] for w in r.json() for s in w["meal_slots"]]

        monat, jahr = _monat()
        assert tage, "Plan ohne Slots"
        daten = [date.fromisoformat(t) for t in tage]
        monat, jahr = _monat()
        fremd = [d for d in daten if d.month != monat or d.year != jahr]
        assert not fremd, f"Slots ausserhalb des Monats: {sorted(fremd)[:5]}"
        assert len(set(daten)) == len(daten), "Doppelte Tage im Plan"


def test_s06_einkaufsliste_ohne_artefakte():
    """S-06: Einkaufsliste ohne Reste-Artefakte, Wasser und Klammer-Zusaetze."""
    with _client() as c:
        h, hh_id, _ = _konto_mit_profil(c, monat=_monat()[0], jahr=_monat()[1], shopping_days=[6])
        r = c.post("/plans/generate", json={"month": _monat()[0], "year": _monat()[1]}, headers=h)
        assert r.status_code == 201, r.text
        plan_id = r.json()["plan_id"]

        r = c.post("/grocery-lists/generate", json={"monthly_plan_id": plan_id}, headers=h)
        assert r.status_code in (200, 201), r.text

        r = c.get("/grocery-lists", headers=h)
        assert r.status_code == 200, r.text
        listen = r.json()
        assert listen, "Keine Einkaufsliste erzeugt"

        # Keine doppelten Listen derselben KW (S-06c)
        schluessel = [
            (l.get("iso_year"), l.get("cw") or l.get("week_number"), l.get("segment_label"))
            for l in listen
        ]
        assert len(schluessel) == len(set(schluessel)), f"Listen-Dubletten: {schluessel}"

        namen = [i["ingredient_name"] for l in listen for i in l["items"]]
        assert namen, "Leere Einkaufsliste"
        # Nur echte Artefakte pruefen: frueher stand hier ein Substring-Test auf
        # "wasser", der legitime Produkte wie "Thunfisch in Wasser" (Dose) als
        # Fehler meldete (Befund 08.12.2026). Wasser selbst gehoert nicht in
        # die Liste, "Reste"-Eintraege auch nicht.
        verboten = [
            n for n in namen
            if n.strip().lower() in {"wasser", "reste"}
            or n.strip().lower().startswith("reste")
        ]
        assert not verboten, f"Artefakte in der Liste: {verboten[:5]}"
        klammern = [n for n in namen if re.search(r"\((gehackt|gewurfelt|gewürfelt|gekocht)", n)]
        assert not klammern, f"Zubereitungsangaben im Artikelnamen: {klammern[:5]}"


def test_s08_einkaufstag_pflicht_bei_rhythmus():
    """S-08: 2x_woche ohne Einkaufstag wird mit 422 abgelehnt (Onboarding-Falle)."""
    with _client() as c:
        h, hh_id, _ = _konto_mit_profil(c, monat=_monat()[0], jahr=_monat()[1], shopping_days=[6])
        r = c.put(
            f"/households/{hh_id}",
            json={
                "dietary_profile": {
                    "diet_types": ["fleisch"],
                    "allergies": [],
                    "preferred_cuisines": ["deutsch"],
                    "time_budget": "15_30",
                    "shopping_frequency": "2x_woche",
                    "shopping_days": [],
                }
            },
            headers=h,
        )
        assert r.status_code == 422, f"erwartet 422, bekommen {r.status_code}: {r.text}"
        detail = str(r.json())
        assert "Einkaufstag" in detail, detail