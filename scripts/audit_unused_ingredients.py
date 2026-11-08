#!/usr/bin/env python3
"""Findet Zutaten, die in der Liste stehen, aber in der Zubereitung nie
verwendet werden.

Deterministische Vorpruefung (Wortstamm im Text) ist zu ungenau: "Zwiebeln"
gegen "Zwiebel", "Pflanzenoel" gegen "Oel". Deshalb entscheidet das Modell
ueber die Kandidaten.

Ergebnis: tmp/zutaten_unbenutzt.json
  {recipe_id: {"unbenutzt":[{"ri_id","name"}], "hinweis":"..."}}

    python3 scripts/audit_unused_ingredients.py
"""
import json
import re
import subprocess
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = Path("/home/mrjaws/monatsmenue/tmp")
OUT = BASE / "zutaten_unbenutzt.json"
DB = "sprossa-test-db"
KEY = [l.split("=", 1)[1].strip().strip('"').strip("'")
       for l in Path("/home/mrjaws/.hermes/profiles/sprossa-pm/.env").read_text().splitlines()
       if l.startswith("OPENROUTER_API_KEY=")][0]

PROMPT = """Pruefe, welche Zutaten in der Zubereitung NICHT verwendet werden.

Gericht: {titel}
Zutatenliste: {zutaten}
Zubereitung: {text}

Regeln:
- Eine Zutat gilt als verwendet, wenn sie verarbeitet ODER zum Abschmecken
  genannt wird ("mit Salz und Pfeffer abschmecken" zaehlt).
- Auch indirekt zaehlt: "Teig ausrollen" verbraucht das Mehl, "in Salzwasser
  kochen" das Wasser.
- Nur Zutaten melden, die wirklich nirgends vorkommen und auch nicht
  implizit verbraucht werden.

Antworte NUR als JSON:
{{"unbenutzt":[{{"name":"..."}}],"hinweis":"max 10 Woerter"}}
Keine unbenutzten Zutaten -> {{"unbenutzt":[],"hinweis":""}}
"""


def psql(sql: str) -> str:
    res = subprocess.run(
        ["docker", "exec", "-i", DB, "psql", "-U", "sprossa", "-d", "sprossa_test",
         "-v", "ON_ERROR_STOP=1", "-t", "-A"],
        input=sql, capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit(res.stderr[:400])
    return res.stdout.strip()


def pruefe(rec: dict) -> tuple[str, dict | None]:
    zutaten = ", ".join(z["name"] for z in rec["zutaten"])
    body = {"model": "google/gemini-2.5-flash",
            "messages": [{"role": "user", "content": [{"type": "text", "text": PROMPT.format(
                titel=rec["title"], zutaten=zutaten, text=(rec["text"] or "")[:1200])}]}],
            "max_tokens": 500, "temperature": 0.1}
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions",
                                 data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    try:
        txt = json.load(urllib.request.urlopen(req, timeout=180))["choices"][0]["message"]["content"]
    except Exception:  # noqa: BLE001
        return rec["id"], None
    m = re.search(r"\{.*\}", txt, re.S)
    if not m:
        return rec["id"], None
    try:
        d = json.loads(m.group(0))
    except json.JSONDecodeError:
        return rec["id"], None
    if not d.get("unbenutzt"):
        return rec["id"], None
    # Namen auf ri_ids zurueckfuehren
    treffer = []
    for u in d["unbenutzt"]:
        name = (u.get("name") or "").strip().lower()
        for z in rec["zutaten"]:
            if z["name"].lower() == name:
                treffer.append({"ri_id": z["ri_id"], "name": z["name"]})
    return rec["id"], ({"unbenutzt": treffer, "hinweis": d.get("hinweis", "")} if treffer else None)


def main() -> int:
    rows = json.loads(psql("""
        SELECT COALESCE(json_agg(row_to_json(t)), '[]'::json) FROM (
          SELECT r.id, r.title, COALESCE(r.instructions,'') AS text,
                 (SELECT json_agg(json_build_object('ri_id', ri.id, 'name', i.name) ORDER BY i.name)
                  FROM recipe_ingredients ri JOIN ingredients i ON i.id = ri.ingredient_id
                  WHERE ri.recipe_id = r.id) AS zutaten
          FROM recipes r
        ) t;
    """))
    rows = [r for r in rows if r["zutaten"]]
    print(f"{len(rows)} Rezepte", flush=True)

    batches = [rows[i:i + 5] for i in range(0, len(rows), 5)]
    ergebnis: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for rid, res in pool.map(lambda b: pruefe(b), [r for b in batches for r in b]):
            if res:
                ergebnis[rid] = res
            if len(ergebnis) and len(ergebnis) % 20 == 0:
                OUT.write_text(json.dumps(ergebnis, ensure_ascii=False, indent=2), encoding="utf-8")

    OUT.write_text(json.dumps(ergebnis, ensure_ascii=False, indent=2), encoding="utf-8")
    anzahl = sum(len(v["unbenutzt"]) for v in ergebnis.values())
    print(f"{len(ergebnis)} Rezepte, {anzahl} unbenutzte Zutaten")
    for rid, v in list(ergebnis.items())[:8]:
        titel = next((r["title"] for r in rows if r["id"] == rid), rid)
        print(f"  {titel[:40]:42s} {[u['name'] for u in v['unbenutzt']]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
