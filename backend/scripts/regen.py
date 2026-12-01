"""Erzeugt den Monatsplan eines Haushalts direkt in der Datenbank neu.

Gedacht fuer den Produktionscontainer, wenn der Nutzer "neu generieren" sagt,
wir aber das Ergebnis vorab pruefen wollen:

    docker exec -e MM_REGENERATE_MONTH=12 -e MM_REGENERATE_YEAR=2026 \
        sprossa-backend-1 python /app/scripts/regen.py "Testfamilie"

Schreibt nur den Plan des genannten Haushalts (Loeschen + Neuanlegen der
Wochen/Slots, wie der normale Generierungs-Endpunkt).
"""
import asyncio
import os
import sys

sys.path.insert(0, "/app")

from sqlalchemy import select  # noqa: E402

from app.core.database import async_session_factory  # noqa: E402
from app.models.database import Household, Member, Recipe, RecipeRating  # noqa: E402
from app.services.plan_generator import (  # noqa: E402
    GeneratorConfig,
    calculate_total_portions,
    generate_and_persist_monthly_plan,
)


async def main() -> None:
    name = sys.argv[1] if len(sys.argv) > 1 else ""
    month = int(os.environ.get("MM_REGENERATE_MONTH", "12"))
    year = int(os.environ.get("MM_REGENERATE_YEAR", "2026"))

    async with async_session_factory() as db:
        hh = (
            await db.execute(select(Household).where(Household.name == name))
        ).scalars().first()
        if hh is None:
            print(f"Haushalt '{name}' nicht gefunden")
            return
        members = (
            await db.execute(
                select(Member).where(
                    Member.household_id == hh.id, Member.is_active.is_(True)
                )
            )
        ).scalars().all()
        recipes = (await db.execute(select(Recipe))).scalars().all()
        ratings = (
            await db.execute(
                select(RecipeRating.recipe_id, RecipeRating.rating).where(
                    RecipeRating.household_id == hh.id
                )
            )
        ).all()

        member_dicts = [
            {
                "age": m.age,
                "allergies": m.allergies or [],
                "dislikes": m.dislikes or [],
                "dietary_goals": m.dietary_goals or {},
            }
            for m in members
        ]
        cfg = GeneratorConfig(
            household_id=hh.id,
            month=month,
            year=year,
            member_ids=[m.id for m in members],
            recipe_ids=[r.id for r in recipes],
            cook_once_eat_twice_count=2,
            meals_per_week=5,
            dietary_profile=hh.dietary_profile or {},
            members=member_dicts,
            total_portions=calculate_total_portions(member_dicts),
            avoid_recipe_ids=[rid for rid, w in ratings if w < 0],
            preferred_recipe_ids=[rid for rid, w in ratings if w > 0],
        )
        print(
            f"{hh.name}: {len(members)} Mitglieder, {len(recipes)} Rezepte, "
            f"Portionen {cfg.total_portions}"
        )
        plan = await generate_and_persist_monthly_plan(cfg, db)
        await db.commit()
        print(f"Plan {month}/{year} neu erzeugt: {plan.id}")


asyncio.run(main())
