
import asyncio, json
from sqlalchemy import text
from app.core.database import async_session_factory
from app.core.allergens import erkenne_allergene
from app.core.tags import kanonisch

async def main():
    async with async_session_factory() as db:
        rows = (await db.execute(text(
            "SELECT r.id, r.tags, coalesce(array_agg(DISTINCT i.name) FILTER (WHERE i.name IS NOT NULL), '{}') "
            "FROM recipes r LEFT JOIN recipe_ingredients ri ON ri.recipe_id = r.id "
            "LEFT JOIN ingredients i ON i.id = ri.ingredient_id GROUP BY r.id, r.tags"
        ))).all()
        n = 0
        for rid, tags, zutaten in rows:
            a = erkenne_allergene(list(zutaten or []), list(tags or []))
            neu = []
            for t in (tags or []):
                k = kanonisch(t)
                if k and k not in neu:
                    neu.append(k)
            await db.execute(text("UPDATE recipes SET allergens = :a, tags = :t WHERE id = :id"),
                             {"a": a, "t": neu, "id": rid})
            n += 1
        await db.commit()
        print("Rezepte aktualisiert:", n)

asyncio.run(main())
