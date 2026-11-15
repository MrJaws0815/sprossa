#!/usr/bin/env python3
"""B7/U1: Demo-Monatsplaene neu erzeugen, damit alte side-Slots verschwinden.

Nach dem Katalog-Fix (drei Rezepte auf 'main') und dem harten Generator-
Filter enthalten alte Plaene weiterhin Beilagen als Abendessen. Dieses
Skript laeuft denselben Pfad wie die API-Route (GeneratorConfig ->
generate_and_persist_monthly_plan) und ersetzt die Plaene per Upsert.

Aufruf:
    python scripts/regenerate_demo_plan.py --household 55d4189a-... --year 2026 --month 10 --month 11 --dry-run
    python scripts/regenerate_demo_plan.py --household 55d4189a-... --year 2026 --month 10 --month 11
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from sqlalchemy import func, select  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402

from app.models.database import (  # noqa: E402
    Household, MealSlot, Member, MonthlyPlan, Recipe, WeeklyPlan,
)
from app.services.plan_generator import (  # noqa: E402
    GeneratorConfig, calculate_total_portions, generate_and_persist_monthly_plan,
)


def db_url() -> str:
    return (
        os.getenv("MM_DATABASE_URL")
        or "postgresql+asyncpg://sprossa:sprossa@127.0.0.1:5433/sprossa_test"
    )


async def side_slot_count(session, household_id, year: int, month: int) -> int:
    stmt = (
        select(func.count(MealSlot.id))
        .join(WeeklyPlan, MealSlot.weekly_plan_id == WeeklyPlan.id)
        .join(MonthlyPlan, WeeklyPlan.monthly_plan_id == MonthlyPlan.id)
        .join(Recipe, MealSlot.recipe_id == Recipe.id)
        .where(
            MonthlyPlan.household_id == household_id,
            MonthlyPlan.year == year,
            MonthlyPlan.month == month,
            Recipe.recipe_role != "main",
        )
    )
    return int((await session.execute(stmt)).scalar_one())


async def run(args) -> int:
    engine = create_async_engine(db_url(), echo=False)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async with factory() as session:
        household = (
            await session.execute(select(Household).where(Household.id == args.household))
        ).scalar_one_or_none()
        if household is None:
            print(f"[fehler] Haushalt {args.household} nicht gefunden")
            return 2

        members = (
            await session.execute(select(Member).where(Member.household_id == household.id))
        ).scalars().all()
        member_dicts = [
            {
                "member_id": m.id,
                "age": m.age,
                "weight_kg": m.weight_kg,
                "allergies": m.allergies or [],
                "dietary_goals": m.dietary_goals or {},
            }
            for m in members
            if m.is_active
        ]

        recipe_ids = [
            r.id for r in (await session.execute(select(Recipe))).scalars().all()
        ]
        if not recipe_ids:
            print("[fehler] keine Rezepte im Katalog")
            return 2

        print(f"Haushalt: {household.name} ({household.id})")
        print(f"Rezepte im Katalog: {len(recipe_ids)}, aktive Mitglieder: {len(member_dicts)}")

        for month in args.month:
            before = await side_slot_count(session, household.id, args.year, month)
            print(f"\n{args.year}-{month:02d}: {before} Nicht-main-Slots vorher")
            if args.dry_run:
                continue

            config = GeneratorConfig(
                household_id=household.id,
                month=month,
                year=args.year,
                member_ids=[m.id for m in members],
                recipe_ids=recipe_ids,
                cook_once_eat_twice_count=2,
                meals_per_week=5,
                focus_tags=None,
                dietary_profile=household.dietary_profile or {},
                members=member_dicts,
                total_portions=calculate_total_portions(member_dicts),
            )
            await generate_and_persist_monthly_plan(config, session)
            await session.commit()

            after = await side_slot_count(session, household.id, args.year, month)
            print(f"{args.year}-{month:02d}: {after} Nicht-main-Slots nachher")

    await engine.dispose()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--household", required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--month", type=int, action="append", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
