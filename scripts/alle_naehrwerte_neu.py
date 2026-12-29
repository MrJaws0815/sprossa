"""Alle Rezept-Nährwerte neu rechnen und im Cache ablegen.

Läuft im Backend-Container (dort steht der DB-Zugang) und schreibt direkt,
ohne psql-Umweg. Nach einer Datenkorrektur an den Zutaten ist das der
einzige Schritt, der noch fehlt.

Aufruf:
    docker exec -w /app sprossa-backend-1 sh -lc \
        'PYTHONPATH=/app python /tmp/alle_naehrwerte_neu.py'
"""

from __future__ import annotations

import asyncio

import sqlalchemy as sa

from app.core.database import async_session_factory
from app.models.database import Recipe
from app.services.nutrition import rezept_naehrwerte_berechnen


async def main() -> None:
    async with async_session_factory() as db:
        rezepte = (await db.execute(sa.select(Recipe))).scalars().all()
        schwellen = 0
        for rezept in rezepte:
            ergebnis = await rezept_naehrwerte_berechnen(db, rezept)
            if ergebnis["coverage"] >= 0.8:
                schwellen += 1
        print(f"{len(rezepte)} Rezepte gerechnet, {schwellen} mit belastbaren Werten.")


if __name__ == "__main__":
    asyncio.run(main())
