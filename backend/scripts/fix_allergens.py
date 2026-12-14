"""SPR-002b: Allergen-Datenkorrektur (Dry-Run = Default, --apply schreibt).

Ergaenzt `recipes.allergens` um die Allergene, die laut Zutatenliste bzw.
Rezept-Tags erkannt werden, aber im Array fehlen. Es wird ausschliesslich
ergaenzt (Vereinigung), nie entfernt - bestehende Eintraege bleiben erhalten.

Aufruf (vom Host, SQL via docker exec auf die Test-DB):

    cd /home/mrjaws/monatsmenue
    python3 backend/scripts/fix_allergens.py              # Dry-Run (Default)
    python3 backend/scripts/fix_allergens.py --json       # Dry-Run als JSON
    python3 backend/scripts/fix_allergens.py --apply      # schreiben

Backup vor --apply: der PM hat die Test-DB am 22:10 gesichert. Wer den Fix
spaeter erneut fahrt, sichert vorher:

    docker exec sprossa-test-db pg_dump -U sprossa -d sprossa_test \
        -t recipes -t recipe_ingredients -t ingredients > backup.sql

Das Skript ist idempotent: ein zweiter --apply-Lauf aendert nichts mehr.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core.allergens import anzeige, erkenne_allergene  # noqa: E402

DB_CONTAINER = "sprossa-test-db"
DB_USER = "sprossa"
DB_NAME = "sprossa_test"


def psql(sql: str, tuples_only: bool = True) -> str:
    cmd = ["docker", "exec", DB_CONTAINER, "psql", "-U", DB_USER, "-d", DB_NAME]
    if tuples_only:
        cmd += ["-t", "-A"]
    cmd += ["-c", sql]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit(f"psql-Fehler: {res.stderr.strip()}")
    return res.stdout.strip()


def lade_rezepte() -> list[dict]:
    sql = """
    SELECT json_agg(row_to_json(t)) FROM (
      SELECT r.id::text AS id,
             r.title,
             COALESCE(r.tags, '{}') AS tags,
             COALESCE(r.allergens, '{}') AS allergens,
             COALESCE((
               SELECT array_agg(i.name ORDER BY i.name)
               FROM recipe_ingredients ri
               JOIN ingredients i ON i.id = ri.ingredient_id
               WHERE ri.recipe_id = r.id
             ), '{}') AS zutaten
      FROM recipes r
    ) t;
    """
    out = psql(sql)
    return json.loads(out) if out else []


def sql_literal(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def befund(rezept: dict) -> dict | None:
    """Fehlende Allergene + ausloesende Zutaten/Tags ermitteln."""
    erkannt = erkenne_allergene(rezept["zutaten"], rezept["tags"])
    gespeichert = sorted(rezept["allergens"])
    fehlt = [k for k in erkannt if k not in gespeichert]
    if not fehlt:
        return None

    belege: dict[str, dict[str, list[str]]] = {}
    for k in fehlt:
        zutaten_treffer = []
        for z in rezept["zutaten"]:
            if k in erkenne_allergene([z]):
                zutaten_treffer.append(z)
        tag_treffer = []
        for t in rezept["tags"]:
            if k in erkenne_allergene([], [t]):
                tag_treffer.append(t)
        belege[k] = {"zutaten": zutaten_treffer, "tags": tag_treffer}

    return {
        "id": rezept["id"],
        "titel": rezept["title"],
        "war_leer": not gespeichert,
        "gespeichert": gespeichert,
        "erkannt": erkannt,
        "fehlt": fehlt,
        "belege": belege,
        "zutaten": rezept["zutaten"],
    }


def anwenden(befunde: list[dict]) -> int:
    geaendert = 0
    for b in befunde:
        adds = ", ".join(sql_literal(k) for k in b["fehlt"])
        sql = f"""
        UPDATE recipes
           SET allergens = (
                 SELECT array_agg(DISTINCT e ORDER BY e)
                   FROM unnest(COALESCE(allergens, '{{}}')::text[]
                               || ARRAY[{adds}]::text[]) AS e
               )
         WHERE id = {sql_literal(b['id'])}
           AND NOT (ARRAY[{adds}]::text[] <@ COALESCE(allergens, '{{}}')::text[]);
        """
        out = psql(sql + " SELECT 'ok';")
        if "ok" not in out:
            raise SystemExit(f"UPDATE fehlgeschlagen fuer {b['titel']}")
        geaendert += 1
    return geaendert


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="Aenderungen schreiben")
    ap.add_argument("--json", action="store_true", help="Befunde als JSON")
    ap.add_argument("--report", metavar="PFAD", help="JSON zusaetzlich in Datei")
    args = ap.parse_args()

    rezepte = lade_rezepte()
    if not rezepte:
        print("Keine Rezepte gefunden - laeuft der Container?", file=sys.stderr)
        return 1

    befunde = [b for b in (befund(r) for r in rezepte) if b]
    leer_vorher = sum(1 for r in rezepte if not r["allergens"])
    leer_nachher = sum(
        1 for r in rezepte
        if not r["allergens"] and not any(b["id"] == r["id"] for b in befunde)
    )
    zutaten_belege = sum(1 for b in befunde if any(v["zutaten"] for v in b["belege"].values()))

    summary = {
        "rezepte_gesamt": len(rezepte),
        "rezepte_mit_korrektur": len(befunde),
        "davon_aus_leerem_array": sum(1 for b in befunde if b["war_leer"]),
        "davon_fehlendes_allergen": sum(1 for b in befunde if not b["war_leer"]),
        "rezepte_mit_zutatenbeleg": zutaten_belege,
        "leer_vorher": leer_vorher,
        "leer_nachher": leer_nachher,
        "modus": "apply" if args.apply else "dry-run",
    }

    if args.apply:
        summary["geschrieben"] = anwenden(befunde)

    if args.json or args.report:
        payload = json.dumps({"summary": summary, "befunde": befunde},
                             ensure_ascii=False, indent=1)
        if args.report:
            Path(args.report).write_text(payload, encoding="utf-8")
        if args.json:
            print(payload)
        return 0

    print(f"Modus:                {summary['modus']}")
    print(f"Rezepte gesamt:       {summary['rezepte_gesamt']}")
    print(f"Korrekturen:          {summary['rezepte_mit_korrektur']} "
          f"(leer: {summary['davon_aus_leerem_array']}, "
          f"fehlend: {summary['davon_fehlendes_allergen']})")
    print(f"Leere Arrays:         {summary['leer_vorher']} -> {summary['leer_nachher']}")
    if args.apply:
        print(f"Geschrieben:          {summary['geschrieben']}")
    print()
    print("Rezept -> Zutat/Tag -> Allergen:")
    for b in befunde:
        detail = []
        for k in b["fehlt"]:
            teile = b["belege"][k]["zutaten"] or []
            tags = b["belege"][k]["tags"] or []
            quelle = ", ".join(teile)
            if tags:
                quelle += (" + " if quelle else "") + "Tag: " + ", ".join(tags)
            detail.append(f"{anzeige(k)} [{quelle}]")
        marke = "leer" if b["war_leer"] else "fehlt"
        print(f"  - {b['titel'][:44]:44} ({marke}) -> {'; '.join(detail)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
