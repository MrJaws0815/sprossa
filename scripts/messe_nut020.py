"""NUT-020 nachmessen: wirkt die Energie-/Protein-Vorliebe auf den Plan?

Erzeugt fuer jede Kombination einen Januar-Plan desselben Haushalts und
rechnet die Kennzahlen aus, die der Testbericht nennt: kcal und Protein je
Tag (aus recipe_nutrition), verschiedene Gerichte und Werktage ueber dem
Zeitbudget.

Aufruf im Backend-Container:
    PYTHONPATH=/app python /tmp/messe_nut020.py <household_id> <monat> <jahr>
"""

from __future__ import annotations

import asyncio
import copy
import sys

import sqlalchemy as sa

from app.core.database import async_session_factory
from app.models.database import (
    Household,
    MealSlot,
    Recipe,
    RecipeFavorite,
    RecipeNutrition,
    RecipeRating,
    WeeklyPlan,
)
from app.repositories.member import MemberRepository
from app.repositories.recipe import RecipeRepository
from app.services.plan_generator import (
    GeneratorConfig,
    calculate_total_portions,
    generate_and_persist_monthly_plan,
)
from sqlalchemy import func, or_, select

from app.models.database import RecipeIngredient

KOMBINATIONEN = [
    ("wenig", "wenig"), ("wenig", "mittel"), ("wenig", "viel"),
    ("mittel", "mittel"), ("mittel", "viel"),
    ("viel", "wenig"), ("viel", "mittel"), ("viel", "viel"),
    ("egal", "egal"),
]


async def _plan_konfiguration(db, household) -> GeneratorConfig:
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
    favoriten = list(
        (
            await db.execute(
                select(RecipeFavorite.recipe_id).where(
                    RecipeFavorite.household_id == household.id
                )
            )
        ).scalars()
    )
    return GeneratorConfig(
        household_id=household.id,
        month=0,
        year=0,
        member_ids=[m.id for m in members],
        recipe_ids=recipe_ids,
        cook_once_eat_twice_count=2,
        meals_per_week=5,
        focus_tags=[],
        dietary_profile=household.dietary_profile or {},
        members=member_dicts,
        total_portions=total_portions,
        avoid_recipe_ids=[rid for rid, w in ratings if w < 0],
        preferred_recipe_ids=[rid for rid, w in ratings if w > 0],
        favorite_recipe_ids=favoriten,
        variant_seed=0,
    )


async def main(household_id: str, monat: int, jahr: int) -> None:
    async with async_session_factory() as db:
        household = (
            await db.execute(select(Household).where(Household.id == household_id))
        ).scalar_one()
        original = copy.deepcopy(household.dietary_profile or {})
        budget = 30

        for energie, protein in KOMBINATIONEN:
            profil = copy.deepcopy(original)
            if energie == "egal" and protein == "egal":
                profil.pop("nutrition_prefs", None)
            else:
                profil["nutrition_prefs"] = {
                    "calorie_level": energie,
                    "protein_level": protein,
                }
            household.dietary_profile = profil
            await db.commit()

            config = await _plan_konfiguration(db, household)
            config.month = monat
            config.year = jahr
            plan = await generate_and_persist_monthly_plan(config, db)
            await db.commit()

            zeilen = (
                await db.execute(
                    select(
                        MealSlot.date,
                        MealSlot.recipe_id,
                        MealSlot.is_repeat,
                        RecipeNutrition.kcal_per_serving,
                        RecipeNutrition.protein_per_serving,
                        RecipeNutrition.coverage,
                        Recipe.prep_time_minutes,
                        Recipe.cook_time_minutes,
                    )
                    .join(WeeklyPlan, WeeklyPlan.id == MealSlot.weekly_plan_id)
                    .join(Recipe, Recipe.id == MealSlot.recipe_id)
                    .outerjoin(RecipeNutrition, RecipeNutrition.recipe_id == MealSlot.recipe_id)
                    .where(WeeklyPlan.monthly_plan_id == plan.id)
                    .order_by(MealSlot.date)
                )
            ).all()

            kcal, prot, gerichte, zu_lang = [], [], set(), 0
            for datum, rid, wiederholung, k, p, cov, vor, koch in zeilen:
                gerichte.add(rid)
                ist_werktag = datum.weekday() <= 4
                if ist_werktag and ((vor or 0) + (koch or 0)) > budget:
                    zu_lang += 1
                if k is not None and cov is not None and float(cov) >= 0.8:
                    kcal.append(float(k))
                    if p is not None:
                        prot.append(float(p))
            print(
                f"{energie:>6} / {protein:<6} | kcal {sum(kcal)/len(kcal):6.0f} "
                f"| Protein {sum(prot)/len(prot):5.1f} g | Gerichte {len(gerichte):2d} "
                f"| Werktage > {budget} Min. {zu_lang:2d}",
                flush=True,
            )

        household.dietary_profile = original
        await db.commit()
        config = await _plan_konfiguration(db, household)
        config.month = monat
        config.year = jahr
        await generate_and_persist_monthly_plan(config, db)
        await db.commit()
        print("Profil wiederhergestellt, Standardplan neu erzeugt.")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3])))
