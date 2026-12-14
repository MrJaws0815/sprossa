#!/usr/bin/env python3
"""SPR-040: Plan-Lebenszyklus (draft -> active -> archived).

Der Zustand wird beim Lesen aus Monat/Jahr und dem heutigen Datum berechnet;
gespeicherte Werte in `monthly_plans.status` sind nur Generator-Zustand.
Getestet wird die reine Funktion – sie ist die einzige Quelle für den
ausgelieferten `status`.
"""
from __future__ import annotations

from datetime import date

import pytest

from app.jobs.plan_lifecycle import (
    PLAN_STATUS_ACTIVE,
    PLAN_STATUS_ARCHIVED,
    PLAN_STATUS_DRAFT,
    plan_lifecycle_status,
)

HEUTE = date(2026, 12, 14)


def test_vergangener_monat_ist_archiviert():
    assert plan_lifecycle_status(11, 2026, HEUTE) == PLAN_STATUS_ARCHIVED
    assert plan_lifecycle_status(1, 2026, HEUTE) == PLAN_STATUS_ARCHIVED
    assert plan_lifecycle_status(12, 2025, HEUTE) == PLAN_STATUS_ARCHIVED


def test_aktueller_monat_ist_aktiv():
    assert plan_lifecycle_status(12, 2026, HEUTE) == PLAN_STATUS_ACTIVE


def test_zukuenftiger_monat_ist_draft():
    assert plan_lifecycle_status(1, 2027, HEUTE) == PLAN_STATUS_DRAFT
    assert plan_lifecycle_status(12, 2027, HEUTE) == PLAN_STATUS_DRAFT


def test_jahreswechsel_grenzen():
    """Dezember ist im Januar archiviert, Januar aktiv."""
    januar = date(2027, 1, 1)
    assert plan_lifecycle_status(12, 2026, januar) == PLAN_STATUS_ARCHIVED
    assert plan_lifecycle_status(1, 2027, januar) == PLAN_STATUS_ACTIVE
    assert plan_lifecycle_status(2, 2027, januar) == PLAN_STATUS_DRAFT


def test_monatsgrenzen_am_letzten_und_ersten_tag():
    """Am letzten Tag des Monats ist er noch aktiv, am ersten der Vormonat archiviert."""
    assert plan_lifecycle_status(12, 2026, date(2026, 12, 31)) == PLAN_STATUS_ACTIVE
    assert plan_lifecycle_status(11, 2026, date(2026, 12, 1)) == PLAN_STATUS_ARCHIVED


def test_ohne_datum_gilt_heute():
    """Ohne `today` wird das lokale Datum benutzt (Europe/Berlin)."""
    von_heute = plan_lifecycle_status(date.today().month, date.today().year)
    assert von_heute in (PLAN_STATUS_ACTIVE,)
    # Ein Monat zurueck ist dann immer archiviert.
    m, j = date.today().month - 1, date.today().year
    if m == 0:
        m, j = 12, j - 1
    assert plan_lifecycle_status(m, j) == PLAN_STATUS_ARCHIVED


@pytest.mark.parametrize("monat", [0, 13, -1])
def test_ungueltiger_monat(monat: int):
    with pytest.raises(ValueError):
        plan_lifecycle_status(monat, 2026, HEUTE)


@pytest.mark.parametrize("jahr", [0, 1969, 10000])
def test_ungueltiges_jahr(jahr: int):
    with pytest.raises(ValueError):
        plan_lifecycle_status(12, jahr, HEUTE)
