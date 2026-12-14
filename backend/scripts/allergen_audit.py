"""SPR-002b: Allergen-Audit der Rezepte ohne Befund (DRY-RUN, keine Schreibvorgaenge).

Beantwortet die Frage, die den Landingpage-Claim blockiert: Sind die Rezepte mit
leerem `allergens`-Array wirklich frei von Allergenen - oder nur unbeurteilt?

Liest die Test-DB (Container sprossa-test-db), wendet die Erkennung aus
`app/core/allergens.py` auf die Zutaten an und gibt aus:
  * wie viele der leeren Rezepte einen Befund haetten,
  * welche Allergene das waeren,
  * eine Liste der betroffenen Rezepte mit Zutaten, die den Ausschlag geben.

Aufruf (vom Host, nutzt docker exec fuer SQL und das Host-Python fuer die Logik):

    cd /home/mrjaws/monatsmenue
    python3 backend/scripts/allergen_audit.py            # Tabelle
    python3 backend/scripts/allergen_audit.py --json     # JSON nach stdout
    python3 backend/scripts/allergen_audit.py --report out.json

Nichts wird geschrieben: es gibt bewusst keinen --apply-Pfad. Ein Datenfix
laeuft spaeter ueber eine Migration/UPDATE nach Freigabe.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core.allergens import ALLERGENE, erkenne_allergene  # noqa: E402

DB_CONTAINER = "sprossa-test-db"
DB_USER = "sprossa"
DB_NAME = "sprossa_test"


def psql_json(sql: str):
    """SQL als JSON-Array zurueckgeben (json_agg: umbruchfest, siehe Skill)."""
    out = subprocess.run(
        ["docker", "exec", DB_CONTAINER, "psql", "-U", DB_USER, "-d", DB_NAME,
         "-t", "-A", "-c", sql],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return json.loads(out) if out else []


QUERY = """
SELECT json_agg(row_to_json(t)) FROM (
  SELECT r.id,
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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true", help="JSON nach stdout statt Tabelle")
    ap.add_argument("--report", metavar="PFAD", help="JSON zusaetzlich in Datei schreiben")
    ap.add_argument("--alle", action="store_true",
                    help="auch Rezepte MIT Befund pruefen (Konsistenzcheck)")
    args = ap.parse_args()

    rows = psql_json(QUERY)
    if not rows:
        print("Keine Rezepte gefunden - laeuft der DB-Container?", file=sys.stderr)
        return 1

    leer = [r for r in rows if not r["allergens"]]
    geprueft = rows if args.alle else leer

    befunde = []
    fuer_alle_leer = []
    fehlend = []
    for r in geprueft:
        erkannt = erkenne_allergene(r["zutaten"], r["tags"])
        gespeichert = sorted(r["allergens"])
        eintrag = {
            "id": str(r["id"]),
            "titel": r["title"],
            "gespeichert": gespeichert,
            "erkannt": erkannt,
            "zutaten": r["zutaten"],
        }
        if not r["allergens"]:
            fuer_alle_leer.append(eintrag)
            if erkannt:
                befunde.append(eintrag)
        elif erkannt and erkannt != gespeichert:
            # Nur die gefaehrliche Richtung zaehlt: erkannt, aber nicht gespeichert
            fehlt = [k for k in erkannt if k not in gespeichert]
            if fehlt:
                eintrag["fehlt"] = fehlt
                befunde.append(eintrag)
                fehlend.append(eintrag)

    summary = {
        "rezepte_gesamt": len(rows),
        "ohne_befund": len(leer),
        "geprueft": len(geprueft),
        "mit_allergen_treffer": len(befunde),
        "davon_fehlt_allergen": len(fehlend),
        "quote": round(len(befunde) / len(geprueft) * 100, 1) if geprueft else 0.0,
    }

    if args.json:
        print(json.dumps({"summary": summary, "befunde": befunde}, ensure_ascii=False, indent=1))
    else:
        print(f"Rezepte gesamt:        {summary['rezepte_gesamt']}")
        print(f"ohne Befund (leer):    {summary['ohne_befund']}")
        print(f"geprueft:              {summary['geprueft']}")
        print(f"mit Allergen-Treffer:  {summary['mit_allergen_treffer']}  ({summary['quote']} %)")
        if args.alle:
            print(f"davon fehlt ein Allergen in den Daten: {summary['davon_fehlt_allergen']}")
        print()
        if befunde:
            print("Betroffene Rezepte (Zutat -> Allergen):")
            for b in befunde:
                schluessel = {}
                for z in b["zutaten"]:
                    treffer = erkenne_allergene([z])
                    for k in treffer:
                        schluessel.setdefault(k, []).append(z)
                detail = "; ".join(f"{k}: {', '.join(sorted(set(v))[:4])}"
                                   for k, v in sorted(schluessel.items()))
                marke = f" [FEHLT: {', '.join(b['fehlt'])}]" if b.get("fehlt") else ""
                print(f"  - {b['titel'][:42]:42} → {', '.join(b['erkannt']):28} | {detail}{marke}")
            print()
            if args.alle:
                print("=> [FEHLT] = Allergen steckt laut Zutaten im Rezept, steht aber nicht "
                      "in `allergens`. Das ist die gefaehrliche Richtung (Allergiker-Fall).")
            else:
                print("=> Diese Rezepte sind NICHT bewiesen frei. Sie duerfen im Allergen-"
                      "Ausschluss nicht als 'sicher' gelten, bis sie geprueft sind.")
        else:
            print("=> Alle geprueften Rezepte enthalten laut Zutatenliste kein Allergen.")

    if args.report:
        Path(args.report).write_text(
            json.dumps({"summary": summary, "befunde": befunde}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        print(f"\nReport: {args.report}")

    print(f"\nVokabular: {len(ALLERGENE)} EU-Allergene definiert "
          f"({', '.join(sorted(ALLERGENE))})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
