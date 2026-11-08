#!/usr/bin/env python3
"""Repariert Mengenangaben: Nullen und uneinheitliche Einheiten.

Fund 1: 14 Zutaten-Zuordnungen haben quantity <= 0 ("0 Stueck Fruehlings-
zwiebeln") - damit ist das Rezept nicht kochbar.
Fund 2: Raeuchertofu steht einmal als "1 Stueck", sonst als 200-300 g.

Mengen kommen vom Modell aus dem Rezeptkontext, nicht aus einer Pauschale.

    python3 scripts/fix_quantities.py [--dry-run]
"""
import argparse
import json
import re
import subprocess
import urllib.request
from pathlib import Path

DB = "sprossa-test-db"
KEY = [l.split("=", 1)[1].strip().strip('"').strip("'")
       for l in Path("/home/mrjaws/.hermes/profiles/sprossa-pm/.env").read_text().splitlines()
       if l.startswith("OPENROUTER_API_KEY=")][0]

# Einheit "Stueck" -> Gramm fuer Zutaten, die als Block verkauft werden
BLOCK_GRAMM = {
    "räuchertofu": 200, "tofu": 200, "naturtofu": 200, "seidentofu": 400,
    "feta": 200, "feta-käse": 200, "schafskäse (feta)": 200,
    "halloumi": 250, "mozzarella": 125, "büffelmozzarella": 250,
    "parmesan": 100, "parmesan (am stück)": 100, "ricotta": 250,
    "blätterteig": 275,
}

PROMPT = """Setze fuer jede Zutat eine plausible Menge. Die bisherige Angabe ist 0.

Gericht: {titel}
Zutaten des Rezepts: {alle}
Zubereitung: {text}

Betroffene Zutaten (Menge fehlt): {betroffen}

Nutze haushaltsuebliche Mengen fuer 4 Portionen, passend zu den anderen
Zutaten. Einheit passend waehlen: g, ml, Stueck, EL, TL, Prise, Bund, Zehe.

Antworte NUR als JSON:
[{{"name":"...","quantity":2,"unit":"Stück"}}]
"""


def psql(sql: str) -> str:
    res = subprocess.run(
        ["docker", "exec", "-i", DB, "psql", "-U", "sprossa", "-d", "sprossa_test",
         "-v", "ON_ERROR_STOP=1", "-t", "-A", "-F", "\t"],
        input=sql, capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit(res.stderr[:500])
    return res.stdout.strip()


def esc(s: str) -> str:
    return (s or "").replace("'", "''")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    sql = ["BEGIN;"]
    korrigiert = 0

    # --- Fund 1: quantity <= 0 -------------------------------------------
    rows = json.loads(psql("""
        SELECT COALESCE(json_agg(row_to_json(t)), '[]'::json) FROM (
          SELECT ri.id AS rid, r.id AS recipe_id, r.title, r.instructions,
                 i.name, ri.unit,
                 (SELECT string_agg(i2.name, ', ') FROM recipe_ingredients ri2
                  JOIN ingredients i2 ON i2.id = ri2.ingredient_id WHERE ri2.recipe_id = r.id) AS alle
          FROM recipe_ingredients ri
          JOIN ingredients i ON i.id = ri.ingredient_id
          JOIN recipes r ON r.id = ri.recipe_id
          WHERE ri.quantity <= 0
        ) t;
    """))
    print(f"{len(rows)} Einträge mit Menge 0")

    # Gruppieren nach Rezept -> ein Call pro Rezept
    nach_rezept: dict[str, list[dict]] = {}
    for r in rows:
        nach_rezept.setdefault(r["recipe_id"], []).append(r)

    for recipe_id, faelle in nach_rezept.items():
        erste = faelle[0]
        block = PROMPT.format(
            titel=erste["title"], alle=erste["alle"], text=(erste["instructions"] or "")[:800],
            betroffen=", ".join(sorted({f["name"] for f in faelle})))
        body = {"model": "google/gemini-2.5-flash",
                "messages": [{"role": "user", "content": [{"type": "text", "text": block}]}],
                "max_tokens": 500, "temperature": 0.1}
        req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions",
                                     data=json.dumps(body).encode(),
                                     headers={"Authorization": f"Bearer {KEY}",
                                              "Content-Type": "application/json"})
        try:
            txt = json.load(urllib.request.urlopen(req, timeout=180))["choices"][0]["message"]["content"]
        except Exception as e:  # noqa: BLE001
            print(f"  [warn] {erste['title'][:30]}: {type(e).__name__}")
            continue
        m = re.search(r"\[.*\]", txt, re.S)
        if not m:
            continue
        try:
            antwort = json.loads(m.group(0))
        except json.JSONDecodeError:
            continue

        for fall in faelle:
            treffer = next((a for a in antwort
                            if (a.get("name") or "").lower().strip() == fall["name"].lower().strip()), None)
            if not treffer:
                continue
            menge, unit = treffer.get("quantity"), treffer.get("unit") or fall["unit"]
            if not menge or float(menge) <= 0:
                continue
            sql.append(f"UPDATE recipe_ingredients SET quantity = {float(menge)}, "
                       f"unit = '{esc(unit)}' WHERE id = '{fall['rid']}';")
            korrigiert += 1
            print(f"  {fall['title'][:38]:40s} {fall['name']}: 0 -> {menge} {unit}")

    # --- Fund 2: Blockzutaten in Stueck -> Gramm -------------------------
    for name, gramm in BLOCK_GRAMM.items():
        treffer = psql(f"""
            SELECT count(*) FROM recipe_ingredients ri JOIN ingredients i ON i.id=ri.ingredient_id
            WHERE lower(i.name) = '{esc(name)}' AND lower(ri.unit) IN ('stück','stueck');
        """)
        if treffer and int(treffer) > 0:
            sql.append(f"""
                UPDATE recipe_ingredients ri SET quantity = ri.quantity * {gramm}, unit = 'g'
                FROM ingredients i WHERE i.id = ri.ingredient_id
                  AND lower(i.name) = '{esc(name)}' AND lower(ri.unit) IN ('stück','stueck');
            """)
            korrigiert += int(treffer)
            print(f"  {name}: {treffer} Einträge -> Gramm")

    sql.append("COMMIT;")
    print(f"\n{korrigiert} Einträge korrigiert")
    if args.dry_run:
        print("dry-run, nichts geschrieben")
        return 0
    psql("\n".join(sql))
    print("geschrieben.")
    print("Menge 0 verbleibend:", psql("SELECT count(*) FROM recipe_ingredients WHERE quantity <= 0;"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
