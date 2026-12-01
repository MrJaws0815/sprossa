"""Löscht Login-Ereignisse nach Ablauf der Aufbewahrungsfrist.

Für die KPI-Auswertung (Logins, aktive Nutzer) werden pro Login Datum und
Nutzer-ID gespeichert. Mehr als ein Jahr braucht das niemand - danach wird
gelöscht (Datenminimierung, Art. 5 DSGVO).

Aufruf (täglich per Cron auf dem Server, wie purge_pageviews):

    docker exec sprossa-backend-1 python -m app.jobs.purge_login_events

Frist über MM_LOGIN_EVENT_RETENTION_DAYS, Default 365 Tage.
"""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete

from app.core.database import async_session_factory, engine
from app.models.database import LoginEvent

logger = logging.getLogger(__name__)

RETENTION_DAYS = int(os.environ.get("MM_LOGIN_EVENT_RETENTION_DAYS", "365"))


async def purge(days: int | None = None) -> int:
    """Löscht Login-Events, die älter als `days` Tage sind. Gibt die Anzahl zurück."""
    retention = days if days is not None else RETENTION_DAYS
    cutoff = datetime.now(UTC) - timedelta(days=retention)

    async with async_session_factory() as session:
        result = await session.execute(
            delete(LoginEvent).where(LoginEvent.created_at < cutoff)
        )
        await session.commit()
        deleted = result.rowcount or 0

    logger.info("Login-Event-Aufräumung: %s Zeilen älter als %s Tage gelöscht", deleted, retention)
    return deleted


async def main() -> None:
    geloescht = await purge()
    print(f"{geloescht} Login-Events gelöscht")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
