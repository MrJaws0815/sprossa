#!/usr/bin/env python3
"""Ergaenzt die im Audit gefundenen fehlenden Zutaten.

Filtert vorher:
  - Zutaten, die schon im Rezept stehen (das Modell meldet manchmal den
    umgekehrten Fall: Zutat in der Liste, aber im Text ungenannt)
  - Nicht-Lebensmittel (Backpapier, Alufolie, Zahnstocher, Garn)

    python3 scripts/apply_ingredient_audit.py [--dry-run]
"""
import argparse
import json
import subprocess
import uuid
from pathlib import Path

AUDIT = Path("/home/mrjaws/monatsmenue/tmp/zutaten_audit.json")
DB = "sprossa-test-db"

KEIN_LEBENSMITTEL = {
    "backpapier", "alufolie", "frischhaltefolie", "zahnstocher", "küchengarn",
    "garn", "holzspieße", "spieße", "klarsichtfolie", "gefrierbeutel",
    "muffinform", "auflaufform", "pfanne", "topf",
}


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

    audit = json.loads(AUDIT.read_text())
    # Nur IDs behalten, die es wirklich gibt - das Modell erfindet gelegentlich
    # IDs, die im Prompt gar nicht standen (Fremdschluessel-Fehler beim Insert).
    echte_ids = set(psql("SELECT id FROM recipes;").splitlines())
    erfunden = [k for k in audit if k not in echte_ids]
    for k in erfunden:
        del audit[k]
    if erfunden:
        print(f"{len(erfunden)} erfundene Rezept-IDs verworfen")
    bekannt: dict[str, str] = {}
    for line in psql("SELECT id, lower(name) FROM ingredients;").splitlines():
        if "\t" in line:
            iid, name = line.split("\t", 1)
            bekannt[name] = iid

    # Bereits vorhandene Zutaten je Rezept
    vorhanden: dict[str, set[str]] = {}
    for line in psql("""
        SELECT ri.recipe_id, lower(i.name) FROM recipe_ingredients ri
        JOIN ingredients i ON i.id = ri.ingredient_id;
    """).splitlines():
        if "\t" in line:
            rid, name = line.split("\t", 1)
            vorhanden.setdefault(rid, set()).add(name)

    sql = ["BEGIN;"]
    ergaenzt = uebersprungen = neue_zutaten = 0
    details = []

    for rid, eintrag in audit.items():
        for z in eintrag.get("fehlend") or []:
            name = (z.get("name") or "").strip()
            if not name:
                continue
            key = name.lower()
            if key in KEIN_LEBENSMITTEL:
                uebersprungen += 1
                continue
            if key in vorhanden.get(rid, set()):
                uebersprungen += 1
                continue

            if key not in bekannt:
                zid = str(uuid.uuid4())
                unit = (z.get("unit") or "Stück")
                sql.append(
                    f"INSERT INTO ingredients (id, name, category, unit_default) VALUES "
                    f"('{zid}', '{esc(name)}', 'Sonstiges', '{esc(unit)}');"
                )
                bekannt[key] = zid
                neue_zutaten += 1

            menge = z.get("quantity")
            unit = z.get("unit") or "Stück"
            if menge is None:
                menge, unit = 1, "Stück"
            sql.append(
                f"INSERT INTO recipe_ingredients (id, recipe_id, ingredient_id, quantity, unit, "
                f"is_optional, pre_processed) VALUES ('{uuid.uuid4()}', '{rid}', "
                f"'{bekannt[key]}', {float(menge)}, '{esc(unit)}', false, false);"
            )
            vorhanden.setdefault(rid, set()).add(key)
            ergaenzt += 1
            details.append((rid, name))

    sql.append("COMMIT;")
    print(f"{ergaenzt} Zutaten ergaenzt, {uebersprungen} uebersprungen "
          f"(schon vorhanden oder kein Lebensmittel), {neue_zutaten} neue Zutaten")
    for rid, name in details[:10]:
        print(f"  + {name}")

    if args.dry_run:
        print("dry-run, nichts geschrieben")
        return 0

    psql("\n".join(sql))
    print("geschrieben.")
    print("Zutaten-Zuordnungen gesamt:", psql("SELECT count(*) FROM recipe_ingredients;"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
