"""SPR-040: Lebenszyklus eines Monatsplans – beim Lesen berechnet.

Befund: `GET /api/v1/plans` gab für jeden Plan `status: "draft"` zurück, auch
für Monate, die längst vorbei waren (November 2026) oder gerade laufen
(Dezember 2026). Die Spalte `monthly_plans.status` wird nur beim Anlegen durch
den Plan-Generator auf "draft" gesetzt und danach nie fortgeschrieben – ein
gespeicherter Wert kann also nicht stimmen.

Deshalb wird der Zustand aus Monat/Jahr und dem heutigen Datum abgeleitet:
- `archived` – der Monat liegt vollständig in der Vergangenheit
- `active`   – der Monat ist der aktuelle
- `draft`    – der Monat liegt in der Zukunft ("geplant")

Das ist eine reine Funktion ohne DB-Zugriff: keine Migration, kein Job, keine
Drift zwischen gespeichertem und angezeigtem Zustand. Der gespeicherte Wert
bleibt als Generator-Zustand erhalten, wird aber nicht mehr ausgeliefert.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional
from zoneinfo import ZoneInfo

# Der Monatswechsel muss für die Nutzer gelten, nicht für den Server (UTC).
# Am 1. um 00:30 Berliner Zeit ist in UTC noch der Vormonat.
LOCAL_TZ = ZoneInfo("Europe/Berlin")

PLAN_STATUS_DRAFT = "draft"
PLAN_STATUS_ACTIVE = "active"
PLAN_STATUS_ARCHIVED = "archived"


def today_local() -> date:
    """Heutiges Datum in der Zeitzone der Nutzer."""
    return datetime.now(LOCAL_TZ).date()


def plan_lifecycle_status(
    month: int,
    year: int,
    today: Optional[date] = None,
) -> str:
    """Liefert `archived` | `active` | `draft` für den Plan-Monat.

    >>> plan_lifecycle_status(11, 2026, date(2026, 12, 14))
    'archived'
    >>> plan_lifecycle_status(12, 2026, date(2026, 12, 14))
    'active'
    >>> plan_lifecycle_status(1, 2027, date(2026, 12, 14))
    'draft'
    """
    if not 1 <= month <= 12:
        raise ValueError(f"ungültiger Monat: {month}")
    if year < 1970 or year > 9999:
        raise ValueError(f"ungültiges Jahr: {year}")

    heute = today or today_local()
    if (year, month) < (heute.year, heute.month):
        return PLAN_STATUS_ARCHIVED
    if (year, month) == (heute.year, heute.month):
        return PLAN_STATUS_ACTIVE
    return PLAN_STATUS_DRAFT
