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


async def _protein_der_woche(db, household_id: uuid.UUID) -> dict:
    """Kennzahlen eines Plans: Protein, kcal, Vielfalt, Zeitverstoesse."""
    rows = (
        await db.execute(
            sa.select(
                RecipeNutrition.protein_per_serving,
                RecipeNutrition.kcal_per_serving,
                RecipeNutrition.coverage,
                Recipe.title,
                Recipe.cook_time_minutes,
                MealSlot.date,
                MealSlot.is_repeat,
            )
            .join(Recipe, Recipe.id == MealSlot.recipe_id)
            .join(RecipeNutrition, RecipeNutrition.recipe_id == MealSlot.recipe_id, isouter=True)
            .join(WeeklyPlan, MealSlot.weekly_plan_id == WeeklyPlan.id)
            .where(WeeklyPlan.household_id == household_id)
        )
    ).all()
    proteine, kcal, titel, zeitverstoss = [], [], set(), 0
    for prot, k, cov, titel_wert, minuten, tag, _reste in rows:
        titel.add(titel_wert)
        if prot is None or float(cov or 0) < 0.8:
            continue
        proteine.append(float(prot))
        kcal.append(float(k))
        # Werktag (Mo-Fr) und ueber 30 Minuten: NUT-006
        if tag.weekday() < 5 and (minuten or 0) > 30:
            zeitverstoss += 1
    return {
        "protein": proteine,
        "kcal": kcal,
        "gerichte": len(titel),
        "zeit": zeitverstoss,
    }


def _mittel(werte: list) -> float:
    return sum(werte) / len(werte) if werte else 0.0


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
            dp = {"time_budget": "15_30"}
            if prefs:
                dp["nutrition_prefs"] = prefs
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

        print(f"{'Lauf':16s} {'Gerichte':>8s} {'Protein':>8s} {'kcal':>6s} {'Zeit>30':>8s}")
        for name, lauf_werte in (
            ("ohne Vorliebe", ohne),
            ("Protein viel", mit),
            ("Kalorien wenig", leicht),
            ("Kalorien viel", kraeftig),
        ):
            print(
                f"{name:16s} {lauf_werte['gerichte']:8d} "
                f"{_mittel(lauf_werte['protein']):7.1f}g "
                f"{_mittel(lauf_werte['kcal']):5.0f} "
                f"{lauf_werte['zeit']:8d}"
            )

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
