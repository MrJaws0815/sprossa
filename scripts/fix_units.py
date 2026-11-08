#!/usr/bin/env python3
"""Rechnet 'Stueck'-Angaben in Gramm um, wo Gramm die sinnvollere Einheit ist.

"2 Stueck Kartoffeln" sagt nichts - eine Kartoffel wiegt 80 g oder 250 g.
Bei Eiern, Limetten oder Lorbeerblaettern ist Stueck dagegen richtig.

Umrechnung ueber haushaltsuebliche Durchschnittsgewichte. Nur Gemuese und
Knollensorten werden angefasst; alles andere bleibt.

    python3 scripts/fix_units.py [--dry-run]
"""
import argparse
import subprocess
import uuid

DB = "sprossa-test-db"

# Zutat (klein) -> Gramm pro Stueck (Haushaltsdurchschnitt)
GRAMM_PRO_STUECK = {
    "kartoffeln": 150, "kartoffel": 150, "frühkartoffeln": 100,
    "karotten": 100, "möhren": 100, "möhre": 100, "karotte": 100,
    "tomaten": 120, "tomate": 120, "rispentomaten": 120,
    "zucchini": 250, "auberginen": 300, "aubergine": 300,
    "brokkoli": 400, "blumenkohl": 800, "lauch (porree)": 250, "lauch": 250,
    "gurke": 300, "salatgurke": 300, "paprika (rot)": 150, "paprika (grün)": 150,
    "paprika (gelb)": 150, "rote paprika": 150, "paprika": 150,
    "frühlingszwiebeln": 15, "süßkartoffel": 250, "süßkartoffeln": 250,
    "kürbis": 1000, "fenchel": 250, "sellerie": 150, "rote bete": 150,
    "kohlrabi": 300, "champignons": 15, "spinat": 100, "maiskolben": 200,
    "rote zwiebeln": 80, "zwiebeln": 80, "zwiebel": 80,
}


def psql(sql: str) -> str:
    res = subprocess.run(
        ["docker", "exec", "-i", DB, "psql", "-U", "sprossa", "-d", "sprossa_test",
         "-v", "ON_ERROR_STOP=1", "-t", "-A", "-F", "\t"],
        input=sql, capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit("SQL-Fehler:\n" + res.stderr[:600])
    return res.stdout.strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    rows = psql("""
        SELECT ri.id, i.name, ri.quantity, r.title
        FROM recipe_ingredients ri
        JOIN ingredients i ON i.id = ri.ingredient_id
        JOIN recipes r ON r.id = ri.recipe_id
        WHERE lower(ri.unit) IN ('stück', 'stueck', 'stk', 'stk.');
    """).splitlines()

    sql, geaendert, details = ["BEGIN;"], 0, []
    for line in rows:
        parts = line.split("\t")
        if len(parts) < 4:
            continue
        ri_id, name, qty, titel = parts[0], parts[1], float(parts[2]), parts[3]
        gramm = GRAMM_PRO_STUECK.get(name.lower().strip())
        if not gramm:
            continue
        neu = round(qty * gramm)
        sql.append(f"UPDATE recipe_ingredients SET quantity = {neu}, unit = 'g' WHERE id = '{ri_id}';")
        geaendert += 1
        details.append((titel[:38], f"{qty:g} Stück {name} -> {neu} g"))

    sql.append("COMMIT;")
    print(f"{geaendert} Einträge umgerechnet (von {len(rows)} Stück-Angaben)")
    for t, d in details[:8]:
        print(f"  {t:40s} {d}")

    if args.dry_run:
        print("dry-run, nichts geschrieben")
        return 0

    psql("\n".join(sql))
    print("geschrieben.")
    print(psql("SELECT unit, count(*) FROM recipe_ingredients GROUP BY 1 ORDER BY 2 DESC LIMIT 6;"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
