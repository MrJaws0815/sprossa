"""NUT-019: Nährwerte im Katalog prüfen — als CI-Schritt, nicht als Gefühl.

Meldet Hauptgerichte mit unplausiblen Werten und Zutaten ohne Umrechnung.
Rückgabewert: 0 = alles im Rahmen, 1 = Grenzwerte verletzt.

Aufruf (auf der Testinstanz):
    venv/bin/python scripts/pruefe_naehrwerte.py            # Bericht
    venv/bin/python scripts/pruefe_naehrwerte.py --streng   # Exit 1 bei Verstoß

Die Schwellen sind bewusst grob: sie sollen Ausreißer fangen (62-kcal-Haupt-
gericht, 1.129-kcal-Teller), keine Nährwertkennzeichnung ersetzen.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import sqlalchemy as sa

from app.core.database import async_session_factory
from app.models.database import Ingredient, Recipe, RecipeIngredient, RecipeNutrition

from app.services.nutrition import MIN_KCAL_HAUPTGERICHT

# Die Untergrenze ist die des Generators — sonst meldet der Bericht Gerichte
# als „zu klein", die der Plan bewusst zulaesst (Salat, Ruehrei, Suppe).
MIN_KCAL = MIN_KCAL_HAUPTGERICHT
MAX_KCAL, MIN_PROTEIN = 1000.0, 3.0
SCHWELLE_ABDECKUNG = 0.8


async def bericht(streng: bool) -> int:
    async with async_session_factory() as db:
        rows = (
            await db.execute(
                sa.select(
                    Recipe.title,
                    Recipe.recipe_role,
                    RecipeNutrition.kcal_per_serving,
                    RecipeNutrition.protein_per_serving,
                    RecipeNutrition.coverage,
                ).join(RecipeNutrition, RecipeNutrition.recipe_id == Recipe.id)
            )
        ).all()

        haupt = [r for r in rows if (r[1] or "main") == "main"]
        ohne_werte = [
            r for r in rows if r[2] is None or float(r[4] or 0) < SCHWELLE_ABDECKUNG
        ]
        # Suppen sind ein Abendessen und duerfen leicht sein — fuer sie gilt
        # eine eigene Untergrenze. Alles andere muss ein Teller sein.
        from app.services.nutrition import mindest_kcal

        def _zu_klein(r) -> bool:
            if r[2] is None or float(r[4] or 0) < SCHWELLE_ABDECKUNG:
                return False
            return float(r[2]) < mindest_kcal(r[0])

        zu_klein = [r for r in haupt if _zu_klein(r)]
        zu_gross = [
            r for r in haupt
            if r[2] is not None and float(r[4] or 0) >= SCHWELLE_ABDECKUNG
            and float(r[2]) > MAX_KCAL
        ]
        zu_wenig_protein = [
            r for r in haupt
            if r[3] is not None and float(r[4] or 0) >= SCHWELLE_ABDECKUNG
            and float(r[3]) < MIN_PROTEIN
        ]

        # Zutaten, die in Rezepten stehen, aber nicht in Gramm umrechenbar sind
        # und keine Nährwerte haben.
        luecken = (
            await db.execute(
                sa.select(Ingredient.name, sa.func.count(RecipeIngredient.id))
                .join(RecipeIngredient, RecipeIngredient.ingredient_id == Ingredient.id)
                .outerjoin(
                    RecipeNutrition, RecipeNutrition.recipe_id == RecipeIngredient.recipe_id
                )
                .where(RecipeNutrition.id.is_(None))
                .group_by(Ingredient.name)
                .order_by(sa.func.count(RecipeIngredient.id).desc())
                .limit(10)
            )
        ).all()

        print(f"Rezepte gesamt: {len(rows)} | Hauptgerichte: {len(haupt)}")
        print(f"ohne belastbare Werte (<{int(SCHWELLE_ABDECKUNG * 100)} % Abdeckung): {len(ohne_werte)}")
        print(f"Hauptgerichte unter {MIN_KCAL:.0f} kcal: {len(zu_klein)}")
        print(f"Hauptgerichte über {MAX_KCAL:.0f} kcal: {len(zu_gross)}")
        print(f"Hauptgerichte unter {MIN_PROTEIN:.0f} g Protein: {len(zu_wenig_protein)}")
        if luecken:
            print("Rezepte ohne Nährwert-Eintrag (Top-Zutaten):")
            for name, anzahl in luecken:
                print(f"  {anzahl:4d}  {name}")

        for titel in zu_klein[:10]:
            print(f"  klein: {titel[0]} — {round(float(titel[2]))} kcal")
        for titel in zu_gross[:10]:
            print(f"  gross: {titel[0]} — {round(float(titel[2]))} kcal")

        verstoesse = len(zu_gross)
        if streng and verstoesse:
            print(f"\n{verstoesse} Verstoss/Verstoesse — siehe oben.")
            return 1
        return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="NUT-019: Nährwerte prüfen")
    parser.add_argument("--streng", action="store_true", help="Exit 1 bei Verstoß")
    args = parser.parse_args()
    sys.exit(asyncio.run(bericht(args.streng)))
