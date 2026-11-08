#!/usr/bin/env python3
"""Ergaenzt die Zubereitung dort, wo eine Zutat nie verarbeitet wird.

Beispiel: Bei einem Kartoffelpuee stehen Kartoffeln, Milch, Butter und
Muskatnuss in der Liste, die Zubereitung endet aber vor dem Puerieren.
Dann fehlt ein Schritt - die Zutat zu loeschen waere falsch.

Regeln: nur den fehlenden Schritt ergaenzen, nichts Bestehendes umschreiben,
keine Zutaten erfinden, Mengen unveraendert lassen.

    python3 scripts/fix_unused_ingredients.py [--dry-run]
"""
import argparse
import json
import re
import subprocess
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = Path("/home/mrjaws/monatsmenue/tmp")
QUELLE = BASE / "zutaten_unbenutzt_echt.json"
DB = "sprossa-test-db"
KEY = [l.split("=", 1)[1].strip().strip('"').strip("'")
       for l in Path("/home/mrjaws/.hermes/profiles/sprossa-pm/.env").read_text().splitlines()
       if l.startswith("OPENROUTER_API_KEY=")][0]

PROMPT = """Die Zubereitung eines Rezepts nennt folgende Zutaten aus der Liste nie:
{fehlend}

Gericht: {titel}
Zutaten: {zutaten}
Bisherige Zubereitung:
{text}

Aufgabe: Diese Zutaten kommen in der Zubereitung nicht vor. Ein Schritt fehlt
oder ist unvollstaendig, moeglicherweise steht er auch an der falschen Stelle
(z.B. "im Ei wenden" nach dem Frittieren).

Schreibe die Zubereitung neu - mit dem fehlenden Schritt an der fachlich
richtigen Stelle und in der richtigen Reihenfolge. Aendere sonst nichts,
erfinde keine Zutaten, behalte Mengen und Zeiten bei.

Gib die VOLLSTAENDIGE Zubereitung zurueck, nummeriert, ohne Einleitung.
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


def bearbeite(rec: dict) -> tuple[str, str | None]:
    fehlend = ", ".join(u["name"] for u in rec["unbenutzt"])
    body = {"model": "google/gemini-2.5-flash",
            "messages": [{"role": "user", "content": [{"type": "text", "text": PROMPT.format(
                fehlend=fehlend, titel=rec["title"], zutaten=rec["zutaten_text"],
                text=rec["text"])}]}],
            "max_tokens": 4000, "temperature": 0.2}
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions",
                                 data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    try:
        txt = json.load(urllib.request.urlopen(req, timeout=240))["choices"][0]["message"]["content"]
    except Exception:  # noqa: BLE001
        return rec["id"], None
    txt = (txt or "").strip()
    # Vollstaendigen Text verlangen: mindestens so lang wie das Original und
    # mit einem echten Satzende - sonst ist die Antwort abgeschnitten.
    if len(txt) < max(200, int(len(rec["text"]) * 0.9)):
        return rec["id"], None
    if not txt.endswith((".", "!", ")")):
        return rec["id"], None
    if not re.search(r"(?m)^\s*\d+\.", txt):
        return rec["id"], None
    return rec["id"], txt


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    echt = json.loads(QUELLE.read_text())
    rows = json.loads(psql("""
        SELECT COALESCE(json_agg(row_to_json(t)), '[]'::json) FROM (
          SELECT r.id, r.title, COALESCE(r.instructions,'') AS text,
                 COALESCE((SELECT string_agg(i.name, ', ' ORDER BY i.name)
                           FROM recipe_ingredients ri JOIN ingredients i ON i.id = ri.ingredient_id
                           WHERE ri.recipe_id = r.id), '') AS zutaten_text
          FROM recipes r
        ) t;
    """))
    by_id = {r["id"]: r for r in rows}
    aufgaben = [{**by_id[rid], "unbenutzt": v["unbenutzt"]}
                for rid, v in echt.items() if rid in by_id]
    print(f"{len(aufgaben)} Rezepte", flush=True)

    ergebnis: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for rid, txt in pool.map(bearbeite, aufgaben):
            if txt:
                ergebnis[rid] = txt
                print(f"  {len(ergebnis)}/{len(aufgaben)}", flush=True)

    print(f"{len(ergebnis)} Zubereitungen ergaenzt")
    if args.dry_run:
        for rid, txt in list(ergebnis.items())[:2]:
            titel = by_id[rid]["title"]
            print(f"\n### {titel}\n{txt[:500]}")
        print("dry-run, nichts geschrieben")
        return 0

    sql = ["BEGIN;"]
    for rid, txt in ergebnis.items():
        sql.append(f"UPDATE recipes SET instructions = '{esc(txt)}' WHERE id = '{rid}';")
    sql.append("COMMIT;")
    psql("\n".join(sql))
    print("in die Datenbank geschrieben.")
    Path(BASE / "instructions_ergaenzt.json").write_text(
        json.dumps(ergebnis, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
