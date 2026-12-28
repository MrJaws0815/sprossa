"""F3: Beweist am echten Generator, dass die Nährwert-Vorliebe wirkt.

Legt einen eigenen Probe-Haushalt an, generiert zweimal einen Monatsplan
(ohne Vorliebe / mit "viel Protein") und vergleicht das Protein je Portion
der eingeplanten Abendessen. Raeumt hinter sich auf.

Ausfuehren im Backend-Container:
    docker cp scripts/probe_naehrwert_vorliebe.py sprossa-test-backend:/tmp/
    docker exec -w /app sprossa-test-backend python /tmp/probe_naehrwert_vorliebe.py
"""

import asyncio
import uuid
from datetime import date

import sqlalchemy as sa

from app.core.database import async_session_factory
from app.models.database import (
    Household,
    Ingredient,
    MealSlot,
    Member,
    Recipe,
    RecipeIngredient,
    RecipeNutrition,
    User,
    WeeklyPlan,
)
from app.services.plan_generator import GeneratorConfig, generate_and_persist_monthly_plan


async def _protein_der_woche(db, household_id: uuid.UUID) -> list[float]:
    rows = (
        await db.execute(
            sa.select(RecipeNutrition.protein_per_serving, RecipeNutrition.kcal_per_serving)
            .join(MealSlot, MealSlot.recipe_id == RecipeNutrition.recipe_id)
            .join(WeeklyPlan, MealSlot.weekly_plan_id == WeeklyPlan.id)
            .where(WeeklyPlan.household_id == household_id)
        )
    ).all()
    return [(p, k) for p, k in rows if p is not None]


async def main() -> None:
    suffix = uuid.uuid4().hex[:8]
    async with async_session_factory() as db:
        user = User(
            email=f"f3-probe-{suffix}@example.invalid",
            password_hash="x",
            display_name="F3 Probe",
        )
        db.add(user)
        await db.flush()
        hh = Household(name=f"F3-Vorliebe-{suffix}", user_id=user.id, dietary_profile={})
        db.add(hh)
        await db.flush()
        db.add(Member(household_id=hh.id, name="Erwachsener", age=35, is_active=True))
        await db.commit()

        recipes = (await db.execute(sa.select(Recipe.id))).scalars().all()

        async def lauf(prefs: dict | None) -> list[tuple[float, float]]:
            dp = {"nutrition_prefs": prefs} if prefs else {}
            config = GeneratorConfig(
                household_id=hh.id,
                month=date.today().month,
                year=date.today().year,
                member_ids=[m for m in []],
                recipe_ids=list(recipes),
                meals_per_week=5,
                dietary_profile=dp,
                members=[{"age": 35}],
                total_portions=1.0,
            )
            await generate_and_persist_monthly_plan(config, db)
            return await _protein_der_woche(db, hh.id)

        ohne = await lauf(None)
        mit = await lauf({"protein_level": "viel", "calorie_level": "mittel"})
        leicht = await lauf({"protein_level": "mittel", "calorie_level": "wenig"})
        kraeftig = await lauf({"protein_level": "mittel", "calorie_level": "viel"})

        def mittel(werte):
            p = [x[0] for x in werte]
            return sum(p) / len(p) if p else 0.0

        def kcal(werte):
            k = [x[1] for x in werte if x[1] is not None]
            return sum(k) / len(k) if k else 0.0

        print(f"ohne Vorliebe : {len(ohne):3d} Slots, Ø {mittel(ohne):5.1f} g Protein, Ø {kcal(ohne):5.0f} kcal")
        print(f"Protein viel  : {len(mit):3d} Slots, Ø {mittel(mit):5.1f} g Protein, Ø {kcal(mit):5.0f} kcal")
        print(f"Kalorien wenig: {len(leicht):3d} Slots, Ø {mittel(leicht):5.1f} g Protein, Ø {kcal(leicht):5.0f} kcal")
        print(f"Kalorien viel : {len(kraeftig):3d} Slots, Ø {mittel(kraeftig):5.1f} g Protein, Ø {kcal(kraeftig):5.0f} kcal")

        # aufraeumen — Reihenfolge folgt den Fremdschluesseln
        from app.models.database import GroceryItem, GroceryList, MonthlyPlan

        await db.execute(
            sa.delete(MealSlot).where(
                MealSlot.weekly_plan_id.in_(
                    sa.select(WeeklyPlan.id).where(WeeklyPlan.household_id == hh.id)
                )
            )
        )
        await db.execute(sa.delete(WeeklyPlan).where(WeeklyPlan.household_id == hh.id))
        await db.execute(
            sa.delete(GroceryItem).where(
                GroceryItem.grocery_list_id.in_(
                    sa.select(GroceryList.id).where(GroceryList.household_id == hh.id)
                )
            )
        )
        await db.execute(sa.delete(GroceryList).where(GroceryList.household_id == hh.id))
        await db.execute(sa.delete(MonthlyPlan).where(MonthlyPlan.household_id == hh.id))
        await db.execute(sa.delete(Member).where(Member.household_id == hh.id))
        await db.execute(sa.delete(Household).where(Household.id == hh.id))
        await db.execute(sa.delete(User).where(User.id == user.id))
        await db.commit()
        print("Probe-Haushalt entfernt.")


asyncio.run(main())
