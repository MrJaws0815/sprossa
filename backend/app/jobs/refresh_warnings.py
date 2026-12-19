"""Job: amtliche Rückrufe (BVL) importieren.

Aufruf im Container:  python -m app.jobs.refresh_warnings
Cron-Vorschlag:       täglich 05:10 im Backend-Container (oder auf dem Host per
                      `docker exec sprossa-backend-1 python -m app.jobs.refresh_warnings`)
"""
import asyncio
import sys

from app.core.database import async_session_factory
from app.services.warnings import lade_und_speichere


async def main() -> int:
    async with async_session_factory() as db:
        ergebnis = await lade_und_speichere(db)
    print(f"[warnings] RSS gelesen: {ergebnis['gesamt']} Meldungen, neu gespeichert: {ergebnis['neu']}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
