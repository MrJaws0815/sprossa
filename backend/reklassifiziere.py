"""S-04: Diaet-Tags im Katalog zutatenbasiert neu setzen.

Aufruf:
    python reklassifiziere.py            # Trockenlauf, zeigt nur Aenderungen
    python reklassifiziere.py --anwenden # schreibt in die Datenbank
"""
import asyncio
import sys

sys.path.insert(0, "/app")

from sqlalchemy import text

from app.core.database import async_session_factory
from app.core.diet import klassifiziere

ANWENDEN = "--anwenden" in sys.argv
# Diese Tags werden ersetzt (alles, was eine Diaetklasse behauptet)
ERSETZEN = {"vegetarisch", "vegan", "fleisch", "fisch", "veggie", "pescetarisch"}


async def main() -> None:
    async with async_session_factory() as db:
        rows = (
            await db.execute(
                text(
                    "SELECT r.id, r.title, r.tags, "
                    "coalesce(array_agg(DISTINCT i.name) FILTER (WHERE i.name IS NOT NULL), '{}') "
                    "FROM recipes r LEFT JOIN recipe_ingredients ri ON ri.recipe_id = r.id "
                    "LEFT JOIN ingredients i ON i.id = ri.ingredient_id "
                    "GROUP BY r.id, r.title, r.tags ORDER BY r.title"
                )
            )
        ).all()

        geaendert = 0
        ohne_zutaten = 0
        for rid, titel, tags, zutaten in rows:
            tags = [t for t in (tags or [])]
            zutaten = list(zutaten or [])
            if not zutaten:
                ohne_zutaten += 1
                continue

            ergebnis = klassifiziere(zutaten, titel)
            neu = [t for t in tags if t not in ERSETZEN] + list(ergebnis["tags"])

            alt_diaet = {t for t in tags if t in ERSETZEN}
            neu_diaet = set(ergebnis["tags"])
            if alt_diaet == neu_diaet:
                continue

            geaendert += 1
            if not ANWENDEN or geaendert <= 25:
                print(
                    f"{titel[:44]:46s} {sorted(alt_diaet)} -> {sorted(neu_diaet)}"
                    + (f"  ({ergebnis['ausloeser']})" if ergebnis["ist_fleisch"] or ergebnis["ist_fisch"] else "")
                )
            if ANWENDEN:
                await db.execute(
                    text("UPDATE recipes SET tags = :t WHERE id = :id"),
                    {"t": neu, "id": rid},
                )

        if ANWENDEN:
            await db.commit()

    print(f"\n{'GESCHRIEBEN' if ANWENDEN else 'TROCKENLAUF'}: {geaendert} Rezepte korrigiert")
    print(f"Rezepte ohne Zutaten (nicht bewertbar): {ohne_zutaten}")


asyncio.run(main())
