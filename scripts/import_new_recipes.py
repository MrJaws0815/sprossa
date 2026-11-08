#!/usr/bin/env python3
"""Importiert die generierten Rezepte in die Datenbank.

Zutaten werden ueber den Namen gematcht (case-insensitiv); fehlende werden
angelegt. Alles laeuft in einer Transaktion mit ON_ERROR_STOP, damit ein
Fehler nicht wieder still zurueckrollt.

    python3 scripts/import_new_recipes.py [--dry-run]
"""
import argparse
import json
import subprocess
import uuid
from pathlib import Path

BASE = Path("/home/mrjaws/monatsmenue/tmp")
QUELLE = BASE / "neue_rezepte.json"
DB = "sprossa-test-db"
HAUSHALT = "55d4189a-4f8c-4a01-9fc2-d7b2d2b206f4"  # Katalog-Haushalt


def psql(sql: str) -> str:
    res = subprocess.run(
        ["docker", "exec", "-i", DB, "psql", "-U", "sprossa", "-d", "sprossa_test",
         "-v", "ON_ERROR_STOP=1", "-t", "-A", "-F", "\t"],
        input=sql, capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit("SQL-Fehler:\n" + res.stderr[:600])
    return res.stdout.strip()


def esc(s: str) -> str:
    return (s or "").replace("'", "''")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    rezepte = json.loads(QUELLE.read_text())
    vorhandene_titel = {t.lower() for t in
                        psql("SELECT title FROM recipes;").splitlines() if t}
    print(f"{len(rezepte)} generiert, {len(vorhandene_titel)} bereits im Katalog")

    known: dict[str, str] = {}
    for line in psql("SELECT id, lower(name) FROM ingredients;").splitlines():
        if "\t" in line:
            iid, name = line.split("\t", 1)
            known[name] = iid

    sql = ["BEGIN;"]
    neu_rezepte, neu_zutaten, neu_zuordnungen = 0, 0, 0
    uebersprungen = []

    for r in rezepte:
        titel = (r.get("title") or "").strip()
        if not titel or titel.lower() in vorhandene_titel:
            uebersprungen.append(titel)
            continue

        rid = str(uuid.uuid4())
        tags = r.get("tags") or []
        tags_sql = "'{" + ",".join(f'"{esc(t)}"' for t in tags) + "}'" if tags else "'{}'"
        sql.append(
            f"INSERT INTO recipes (id, household_id, title, description, servings, "
            f"prep_time_minutes, cook_time_minutes, difficulty, instructions, source, "
            f"is_public, cook_once_eat_twice, tags, recipe_role, created_at) VALUES ("
            f"'{rid}', '{HAUSHALT}', '{esc(titel)}', '{esc(r.get('description',''))}', "
            f"{int(r.get('servings') or 4)}, {int(r.get('prep_time_minutes') or 15)}, "
            f"{int(r.get('cook_time_minutes') or 30)}, '{esc(r.get('difficulty') or 'easy')}', "
            f"'{esc(r.get('instructions',''))}', 'generiert', true, false, {tags_sql}, 'main', now());"
        )
        neu_rezepte += 1

        for z in (r.get("ingredients") or []):
            name = (z.get("name") or "").strip()
            if not name:
                continue
            key = name.lower()
            if key not in known:
                zid = str(uuid.uuid4())
                sql.append(
                    f"INSERT INTO ingredients (id, name, category, unit_default) VALUES "
                    f"('{zid}', '{esc(name)}', '{esc(z.get('category') or 'Sonstiges')}', "
                    f"'{esc(z.get('unit') or 'g')}');"
                )
                known[key] = zid
                neu_zutaten += 1
            sql.append(
                f"INSERT INTO recipe_ingredients (id, recipe_id, ingredient_id, quantity, unit, "
                f"is_optional, pre_processed) VALUES ('{uuid.uuid4()}', '{rid}', "
                f"'{known[key]}', {float(z.get('quantity') or 1)}, '{esc(z.get('unit') or 'g')}', "
                f"false, false);"
            )
            neu_zuordnungen += 1

    sql.append("COMMIT;")
    print(f"{neu_rezepte} Rezepte, {neu_zutaten} neue Zutaten, {neu_zuordnungen} Zuordnungen")
    if uebersprungen:
        print("übersprungen (schon vorhanden):", len(uebersprungen), uebersprungen[:5])

    if args.dry_run:
        print("dry-run, nichts geschrieben")
        return 0

    psql("\n".join(sql))
    print("geschrieben.")
    print("Rezepte gesamt:", psql("SELECT count(*) FROM recipes;"))
    print("davon main:", psql("SELECT count(*) FROM recipes WHERE recipe_role='main';"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
