"""Über-Taggung bereinigen: 'milch' aus Pflanzenmilch-Rezepten, 'ei' aus Eisbergsalat-Rezepten.

Vorgehen: Erkennung mit den korrigierten Regeln neu rechnen und ein gespeichertes
Allergen NUR dann entfernen, wenn es (a) zu den zwei bekannten Fehlklassen gehört
(milch, ei) und (b) die Neuerkennung es nicht mehr liefert. Es wird nie etwas
hinzugefügt — das macht fix_allergens.py.

  python3 backend/scripts/cleanup_allergen_false_positives.py            # Dry-Run
  python3 backend/scripts/cleanup_allergen_false_positives.py --apply
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from app.core.allergens import erkenne_allergene  # noqa: E402

DB = ("docker", "exec", "sprossa-test-db", "psql", "-U", "sprossa", "-d", "sprossa_test",
      "-t", "-A", "-v", "ON_ERROR_STOP=1", "-c")
BETROFFEN = ("milch", "ei")
APPLY = "--apply" in sys.argv


def q(sql: str):
    out = subprocess.run(DB + (sql,), capture_output=True, text=True, check=True)
    return json.loads(out.stdout.strip()) if out.stdout.strip() else []


def run(sql: str):
    r = subprocess.run(DB + (sql,), capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"SQL-Fehler: {r.stderr[:300]}")


rows = q("""
SELECT json_agg(row_to_json(t)) FROM (
  SELECT r.id, r.title, COALESCE(r.allergens,'{}') AS allergens, COALESCE(r.tags,'{}') AS tags,
         COALESCE((SELECT array_agg(i.name) FROM recipe_ingredients ri
                   JOIN ingredients i ON i.id=ri.ingredient_id WHERE ri.recipe_id=r.id),'{}') AS zutaten
  FROM recipes r) t;""")
print(f"Rezepte: {len(rows)}")

aenderungen = []
for r in rows:
    neu = set(erkenne_allergene(r["zutaten"], r["tags"]))
    weg = [a for a in BETROFFEN if a in set(r["allergens"]) and a not in neu]
    if weg:
        rest = [a for a in r["allergens"] if a not in weg]
        aenderungen.append((r["id"], r["title"], weg, rest))

print(f"\n{len(aenderungen)} Rezepte mit Fehl-Tag:")
for _id, titel, weg, rest in aenderungen:
    print(f"  - {titel[:50]:50} entfernt: {','.join(weg):8} bleibt: {','.join(rest) or '—'}")

if not APPLY:
    print("\nDry-Run — nichts geschrieben. Mit --apply ausführen.")
    raise SystemExit(0)

print("\n=== APPLY ===")
for rid, titel, weg, rest in aenderungen:
    arr = "{" + ",".join(rest) + "}" if rest else "{}"
    run(f"UPDATE recipes SET allergens = '{arr}'::varchar[] WHERE id='{rid}';")
print(f"{len(aenderungen)} Rezepte aktualisiert.")
