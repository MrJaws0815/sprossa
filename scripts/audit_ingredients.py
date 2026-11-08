#!/usr/bin/env python3
"""Prueft, ob die Zutatenliste zu Titel und Zubereitung passt.

Fund: "Vegane Kartoffelsuppe mit Lauch und Raeuchertofu" nennt im Titel Tofu,
in der Zutatenliste fehlt er. Solche Luecken machen das Rezept unkochbar.

Ein Call pro 5 Rezepte. Ergebnis in tmp/zutaten_audit.json:
  {recipe_id: {"fehlend": [{"name","quantity","unit"}], "grund": "..."}}

    python3 scripts/audit_ingredients.py
"""
import json
import re
import subprocess
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = Path("/home/mrjaws/monatsmenue/tmp")
OUT = BASE / "zutaten_audit.json"
DB = "sprossa-test-db"
KEY = [l.split("=", 1)[1].strip().strip('"').strip("'")
       for l in Path("/home/mrjaws/.hermes/profiles/sprossa-pm/.env").read_text().splitlines()
       if l.startswith("OPENROUTER_API_KEY=")][0]

PROMPT = """Pruefe je Rezept, ob die Zutatenliste vollstaendig ist.

Massstab:
- Jede Zutat, die im TITEL genannt wird, MUSS in der Liste stehen
  (z.B. "mit Raeuchertofu", "mit Feta", "mit Mandeln").
- Jede Zutat, die in der ZUBEREITUNG verarbeitet wird, MUSS in der Liste stehen.
- Salz, Pfeffer, Oel sind vorhanden - nicht erneut nennen.
- Erfinde nichts. Nur echte Luecken melden.

Antworte AUSSCHLIESSLICH als JSON-Array:
[{"id":"<id>","fehlend":[{"name":"...","quantity":200,"unit":"g"}],"grund":"max 10 Woerter"}]
Nur Rezepte mit Luecken auffuehren. Keine Luecke -> nicht auffuehren.
"""


def psql(sql: str) -> str:
    res = subprocess.run(
        ["docker", "exec", "-i", DB, "psql", "-U", "sprossa", "-d", "sprossa_test",
         "-v", "ON_ERROR_STOP=1", "-t", "-A"],
        input=sql, capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit(res.stderr[:400])
    return res.stdout.strip()


def pruefe(batch: list[dict]) -> list[dict]:
    block = "\n\n".join(
        f"ID: {r['id']}\nTitel: {r['title']}\n"
        f"Zutaten: {r['zutaten']}\nZubereitung: {r['instructions'][:700]}"
        for r in batch
    )
    body = {"model": "google/gemini-2.5-flash",
            "messages": [{"role": "user", "content": [{"type": "text", "text": PROMPT + "\n\n" + block}]}],
            "max_tokens": 2000, "temperature": 0.1}
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions",
                                 data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    try:
        txt = json.load(urllib.request.urlopen(req, timeout=240))["choices"][0]["message"]["content"]
    except Exception as e:  # noqa: BLE001
        print(f"  [warn] {type(e).__name__}", flush=True)
        return []
    m = re.search(r"\[.*\]", txt, re.S)
    if not m:
        return []
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return []


def main() -> int:
    rows = json.loads(psql("""
        SELECT COALESCE(json_agg(row_to_json(t)), '[]'::json) FROM (
            SELECT r.id, r.title, r.instructions,
                   COALESCE((SELECT string_agg(i.name || ' ' || trim(to_char(ri.quantity,'FM999999999.99')) || ' ' || COALESCE(ri.unit,''), ', ' ORDER BY i.name)
                             FROM recipe_ingredients ri JOIN ingredients i ON i.id = ri.ingredient_id
                             WHERE ri.recipe_id = r.id), '') AS zutaten
            FROM recipes r ORDER BY r.title
        ) t;
    """))
    print(f"{len(rows)} Rezepte", flush=True)

    batches = [rows[i:i + 5] for i in range(0, len(rows), 5)]
    ergebnis: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for treffer in pool.map(pruefe, batches):
            for t in treffer:
                rid = t.get("id")
                if not rid or not t.get("fehlend"):
                    continue
                ergebnis[rid] = {"fehlend": t["fehlend"], "grund": t.get("grund", "")}
            if len(ergebnis) % 10 == 0:
                OUT.write_text(json.dumps(ergebnis, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"  {len(ergebnis)} Rezepte mit Luecken", flush=True)

    OUT.write_text(json.dumps(ergebnis, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n{len(ergebnis)} von {len(rows)} Rezepten haben Luecken")
    for rid, v in list(ergebnis.items())[:8]:
        titel = next((r["title"] for r in rows if r["id"] == rid), rid)
        print(f"  {titel[:42]:44s} {[f['name'] for f in v['fehlend']]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
