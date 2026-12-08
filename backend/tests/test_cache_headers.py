#!/usr/bin/env python3
"""Test: API-Antworten duerfen nicht zwischengespeichert werden.

Hintergrund (Befund 08.12.2026): Nach dem Anlegen eines zweiten Kontos im
selben Browser zeigte die App die Einstellungen des *ersten* Kontos. Ursache
war nicht die Datenbank (dort lagen beide Haushalte korrekt getrennt),
sondern fehlende Cache-Header: ohne ``Cache-Control`` durfte der Browser
GET-Antworten wie ``/auth/me`` oder ``/households`` wiederverwenden - und
lieferte dann die Daten des vorherigen Nutzers aus.

Der Test prueft, dass jede Antwort unter /api/ explizit ``no-store`` setzt
und mit ``Vary: Cookie`` markiert ist.

    MM_API_BASE=http://localhost:8100/api/v1 pytest tests/test_cache_headers.py
"""
from __future__ import annotations

import os

import httpx

API_BASE = os.environ.get("MM_API_BASE", "http://localhost:8100/api/v1")


def _pruefe(kopf: dict[str, str], pfad: str) -> None:
    cache = kopf.get("cache-control", "")
    assert "no-store" in cache, f"{pfad}: Cache-Control fehlt/no-store fehlt ({cache!r})"
    assert "cookie" in kopf.get("vary", "").lower(), f"{pfad}: Vary: Cookie fehlt"


def test_auth_me_ist_nicht_cachebar():
    r = httpx.get(f"{API_BASE}/auth/me", timeout=15)
    _pruefe(dict(r.headers), "/auth/me")


def test_households_ist_nicht_cachebar():
    r = httpx.get(f"{API_BASE}/households", timeout=15)
    _pruefe(dict(r.headers), "/households")


def test_plans_ist_nicht_cachebar():
    r = httpx.get(f"{API_BASE}/plans", timeout=15)
    _pruefe(dict(r.headers), "/plans")


def test_fehlerantworten_sind_auch_nicht_cachebar():
    # Auch 401/404 duerfen nicht haengen bleiben - sonst zeigt ein Browser nach
    # dem Login weiterhin den "nicht angemeldet"-Zustand.
    r = httpx.get(f"{API_BASE}/households", timeout=15)
    _pruefe(dict(r.headers), "/households (Status %s)" % r.status_code)
