#!/usr/bin/env python3
"""F3 Schritt 4: Naehrwerte je Rezept rechnen und cachen.

Liest Rezepte und Zutaten aus der Datenbank (psql im Container), rechnet mit
`app.services.nutrition` und schreibt `recipe_nutrition`. Aufruf:

    python3 scripts/rechne_rezept_naehrwerte.py > /tmp/rez.sql
    docker exec -i sprossa-test-db psql -U sprossa -d sprossa_test \
        -v ON_ERROR_STOP=1 -f - < /tmp/rez.sql

Die Rechnung selbst steckt im Dienst, damit API und Skript dieselbe Logik
nutzen. Hier steht nur das Lesen und Schreiben.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from collections import defaultdict

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.environ.get("APP_PFAD", os.path.join(HIER, "..", "backend")))

from app.services.nutrition import rezept_naehrwerte  # noqa: E402

CONTAINER = os.environ.get("DB_CONTAINER", "sprossa-test-db")
DATENBANK = os.environ.get("DB_NAME", "sprossa_test")


def _psql(sql: str) -> str:
    return subprocess.run(
        ["docker", "exec", CONTAINER, "psql", "-U", "sprossa", "-d", DATENBANK, "-tAF", "\t", "-c", sql],
        capture_output=True, text=True, check=True,
    ).stdout


def main() -> None:
    # 1) Zutaten je Rezept
    roh = _psql(
        "select ri.recipe_id, ri.ingredient_id, i.name, ri.quantity, coalesce(ri.unit, '') "
        "from recipe_ingredients ri join ingredients i on i.id = ri.ingredient_id "
        "where ri.quantity is not null"
    )
    rezepte: dict[str, list[dict]] = defaultdict(list)
    for zeile in roh.strip().split("\n"):
        if not zeile:
            continue
        teile = zeile.split("\t")
        if len(teile) < 5:
            continue
        rezepte[teile[0]].append({
            "ingredient_id": teile[1],
            "name": teile[2],
            "quantity": float(teile[3]) if teile[3] else 0.0,
            "unit": teile[4],
        })

    # 2) Naehrwerte je Zutat
    roh = _psql(
        "select ingredient_id, kcal_100g, protein_100g, carbs_100g, fat_100g, "
        "coalesce(grams_per_unit::text, '{}'), coalesce(specific_gravity, 0) "
        "from ingredient_nutrition"
    )
    werte: dict[str, dict] = {}
    for zeile in roh.strip().split("\n"):
        if not zeile:
            continue
        teile = zeile.split("\t")
        if len(teile) < 7:
            continue
        werte[teile[0]] = {
            "kcal_100g": float(teile[1]) if teile[1] else None,
            "protein_100g": float(teile[2]) if teile[2] else None,
            "carbs_100g": float(teile[3]) if teile[3] else None,
            "fat_100g": float(teile[4]) if teile[4] else None,
            "grams_per_unit": json.loads(teile[5] or "{}"),
            "specific_gravity": float(teile[6]) if teile[6] and float(teile[6]) > 0 else None,
        }

    # 3) Portionen je Rezept
    roh = _psql("select id, coalesce(servings, 4) from recipes")
    portionen: dict[str, int] = {}
    for zeile in roh.strip().split("\n"):
        if not zeile:
            continue
        teile = zeile.split("\t")
        portionen[teile[0]] = int(float(teile[1])) if teile[1] else 4

    print(f"-- {len(rezepte)} Rezepte mit Zutaten, {len(werte)} Zutaten mit Werten")
    print("begin;")
    abdeckungen: list[float] = []
    for recipe_id, zutaten in rezepte.items():
        ergebnis = rezept_naehrwerte(zutaten, werte, portionen.get(recipe_id, 4))
        abdeckungen.append(ergebnis["coverage"])
        print(
            "insert into recipe_nutrition "
            "(id, recipe_id, kcal_per_serving, protein_per_serving, carbs_per_serving, "
            " fat_per_serving, coverage, is_estimate, computed_at) "
            "values (gen_random_uuid(), '{rid}', {kcal}, {prot}, {carb}, {fett}, {cov}, {est}, now()) "
            "on conflict (recipe_id) do update set "
            " kcal_per_serving = excluded.kcal_per_serving, protein_per_serving = excluded.protein_per_serving, "
            " carbs_per_serving = excluded.carbs_per_serving, fat_per_serving = excluded.fat_per_serving, "
            " coverage = excluded.coverage, is_estimate = excluded.is_estimate, computed_at = now();".format(
                rid=recipe_id,
                kcal=ergebnis["kcal_per_serving"],
                prot=ergebnis["protein_per_serving"],
                carb=ergebnis["carbs_per_serving"],
                fett=ergebnis["fat_per_serving"],
                cov=ergebnis["coverage"],
                est="true" if ergebnis["is_estimate"] else "false",
            )
        )
    print("commit;")

    if abdeckungen:
        abdeckungen.sort()
        mitte = abdeckungen[len(abdeckungen) // 2]
        gut = sum(1 for a in abdeckungen if a >= 0.7)
        print(f"-- Abdeckung: Median {mitte:.0%}, {gut}/{len(abdeckungen)} Rezepte über 70 %")


if __name__ == "__main__":
    main()
