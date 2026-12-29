"""BUG-4: Einen bestehenden Monatsplan neu generieren (ohne Login).

Warum es dieses Werkzeug gibt: Der Produktivplan von Sebastian stand mit
„Bunter Würstchen-Eintopf" an jedem Montag. Den Fix prueft man am schnellsten,
indem man genau diesen Plan neu erzeugt — ohne sich als echter Nutzer
anzumelden.

Ablauf wie im API-Pfad (`POST /plans/generate`), aber ohne HTTP:
Profil, Mitglieder, Portionen, Rezept-Pool, Bewertungen/Favoriten laden,
Plan sichern (Undo-Fenster), neu generieren, Montage ausgeben.

Aufruf im Backend-Container:
    PYTHONPATH=/app python /tmp/neu_generieren.py <household_id> <monat> <jahr>
"""

from __future__ import annotations

import asyncio
import secrets
import sys

import sqlalchemy as sa

from app.core.database import async_session_factory
from app.models.database import Recipe, RecipeFavorite, RecipeRating
from app.repositories.member import MemberRepository
from app.repositories.plan import MonthlyPlanRepository
from app.repositories.recipe import RecipeRepository
from app.routes.family import _snapshot_plan
from app.services.plan_generator import (
    GeneratorConfig,
    calculate_total_portions,
    generate_and_persist_monthly_plan,
)
from sqlalchemy import func, or_, select


async def main(household_id: str, monat: int, jahr: int) -> None:
    from app.models.database import Household, RecipeIngredient

    async with async_session_factory() as db:
        household = (
            await db.execute(select(Household).where(Household.id == household_id))
        ).scalar_one()

        members = await MemberRepository(db).get_by_household(household.id)
        member_dicts = [
            {
                "age": m.age,
                "allergies": m.allergies or [],
                "dislikes": m.dislikes or [],
                "dietary_goals": m.dietary_goals or {},
            }
            for m in members
            if m.is_active
        ]
        total_portions = calculate_total_portions(member_dicts)

        all_recipes = await RecipeRepository(db).get_all()
        leer = (
            await db.execute(
                select(Recipe.id).where(
                    or_(Recipe.instructions.is_(None), func.trim(Recipe.instructions) == "")
                )
            )
        ).scalars().all()
        ohne_zutaten = (
            await db.execute(
                select(Recipe.id).where(
                    ~select(RecipeIngredient.recipe_id)
                    .where(RecipeIngredient.recipe_id == Recipe.id)
                    .exists()
                )
            )
        ).scalars().all()
        unbrauchbar = set(leer) | set(ohne_zutaten)
        recipe_ids = [r.id for r in all_recipes if r.id not in unbrauchbar] or [
            r.id for r in all_recipes
        ]

        ratings = (
            await db.execute(
                select(RecipeRating.recipe_id, RecipeRating.rating).where(
                    RecipeRating.household_id == household.id
                )
            )
        ).all()
        avoid = [rid for rid, wert in ratings if wert < 0]
        prefer = [rid for rid, wert in ratings if wert > 0]
        favoriten = list(
            (
                await db.execute(
                    select(RecipeFavorite.recipe_id).where(
                        RecipeFavorite.household_id == household.id
                    )
                )
            ).scalars()
        )

        plan_repo = MonthlyPlanRepository(db)
        alt = (
            await db.execute(
                select(__import__("app.models.database", fromlist=["MonthlyPlan"]).MonthlyPlan)
                .where(
                    __import__("app.models.database", fromlist=["MonthlyPlan"]).MonthlyPlan.household_id
                    == household.id,
                    __import__("app.models.database", fromlist=["MonthlyPlan"]).MonthlyPlan.month
                    == monat,
                    __import__("app.models.database", fromlist=["MonthlyPlan"]).MonthlyPlan.year
                    == jahr,
                )
            )
        ).scalars().first()
        if alt is not None:
            await _snapshot_plan(db, alt, "regenerate")

        config = GeneratorConfig(
            household_id=household.id,
            month=monat,
            year=jahr,
            member_ids=[m.id for m in members],
            recipe_ids=recipe_ids,
            cook_once_eat_twice_count=2,
            meals_per_week=5,
            focus_tags=[],
            dietary_profile=household.dietary_profile or {},
            members=member_dicts,
            total_portions=total_portions,
            avoid_recipe_ids=avoid,
            preferred_recipe_ids=prefer,
            favorite_recipe_ids=favoriten,
            variant_seed=secrets.randbelow(1_000_000) + 1,
        )
        monthly = await generate_and_persist_monthly_plan(config, db)
        await db.commit()
        print(f"Plan {monat}/{jahr} neu erzeugt: {monthly.id}")

        from app.models.database import MealSlot, WeeklyPlan

        zeilen = (
            await db.execute(
                select(MealSlot.date, Recipe.title, MealSlot.is_repeat)
                .join(WeeklyPlan, WeeklyPlan.id == MealSlot.weekly_plan_id)
                .join(Recipe, Recipe.id == MealSlot.recipe_id)
                .where(WeeklyPlan.monthly_plan_id == monthly.id)
                .order_by(MealSlot.date)
            )
        ).all()
        for datum, titel, rest in zeilen:
            if datum.weekday() == 0 or rest:
                print(f"  {datum} {'RESTE' if rest else '     '} {titel}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3])))
