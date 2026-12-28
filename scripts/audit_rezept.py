"""Werkzeug: ein Rezept Zutat fuer Zutat nachrechnen.

Zeigt je Zutat die umgerechnete Masse, die Kilokalorien und den Anteil am
Rezept. Damit findet man Ausreisser (falsches Stueckgewicht, „Dose" als 250 g,
Öl als Vollmenge) in Sekunden — statt sie aus der Summe zu erraten.

Aufruf im Backend-Container:
    PYTHONPATH=/app python /tmp/audit.py "Falafel-Patties"
"""

from __future__ import annotations

import asyncio
import sys

import sqlalchemy as sa

from app.core.database import async_session_factory
from app.models.database import Ingredient, Recipe, RecipeIngredient
from app.services.nutrition import gramm_mit_quelle, rezept_naehrwerte, werte_fuer


async def main(muster: str) -> None:
    async with async_session_factory() as db:
        rezepte = (
            await db.execute(
                sa.select(Recipe).where(Recipe.title.ilike(f"%{muster}%"))
            )
        ).scalars().all()
        for rezept in rezepte[:3]:
            rows = (
                await db.execute(
                    sa.select(RecipeIngredient, Ingredient.name)
                    .join(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)
                    .where(RecipeIngredient.recipe_id == rezept.id)
                )
            ).all()
            zutaten = [
                {
                    "ingredient_id": str(ri.ingredient_id),
                    "name": name,
                    "quantity": ri.quantity,
                    "unit": ri.unit,
                }
                for ri, name in rows
            ]
            werte = await werte_fuer(db, [z["ingredient_id"] for z in zutaten])
            gesamt = rezept_naehrwerte(zutaten, werte, int(rezept.servings or 4))
            print(
                f"\n=== {rezept.title} ({rezept.servings} Portionen) "
                f"→ {gesamt['kcal_per_serving']} kcal/P, Abdeckung {gesamt['coverage']}"
            )
            summe_kcal = 0.0
            zeilen = []
            for z in zutaten:
                daten = werte.get(z["ingredient_id"]) or {}
                gramm, unsicher = gramm_mit_quelle(
                    z["quantity"], z["unit"], daten.get("grams_per_unit"),
                    daten.get("specific_gravity"), z["name"],
                )
                k100 = daten.get("kcal_100g")
                kcal = (gramm or 0) * (k100 or 0) / 100
                summe_kcal += kcal
                zeilen.append((kcal, z["name"], z["quantity"], z["unit"], gramm, k100, unsicher))
            for kcal, name, menge, einheit, gramm, k100, unsicher in sorted(zeilen, reverse=True):
                anteil = 100 * kcal / summe_kcal if summe_kcal else 0
                print(
                    f"  {name[:32]:32s} {menge:>6} {einheit or '-':6s} "
                    f"→ {gramm if gramm is None else round(gramm):>5} g "
                    f"({k100 if k100 else '-':>5} kcal/100g) = {round(kcal):>5} kcal "
                    f"{anteil:>5.1f} % {'(geschätzt)' if unsicher else ''}"
                )


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else ""))
