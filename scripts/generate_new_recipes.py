#!/usr/bin/env python3
"""Generiert neue Rezepte fuer den Katalog (JSON, noch nicht in der DB).

Qualitaetsvorgaben, die aus dem Review stammen:
  - vollstaendige Zutaten mit Menge, Einheit und Kategorie
  - Salz, Pfeffer, Oel und Fluessigkeit immer mitnennen
  - Zubereitung: 4-8 nummerierte Schritte, Zeiten und Temperaturen
  - nur vollwertige Hauptgerichte, keine Beilagen/Dips/Desserts
  - deutsche Titel, deutsche Zutatenbezeichnungen

    python3 scripts/generate_new_recipes.py
"""
import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = Path("/home/mrjaws/monatsmenue/tmp")
OUT = BASE / "neue_rezepte.json"
TITEL = BASE / "alle_titel.txt"
KEY = [l.split("=", 1)[1].strip().strip('"').strip("'")
       for l in Path("/home/mrjaws/.hermes/profiles/sprossa-pm/.env").read_text().splitlines()
       if l.startswith("OPENROUTER_API_KEY=")][0]

KATEGORIEN = ["Gemüse", "Obst", "Fleisch", "Milchprodukte & Eier", "Backwaren",
              "Vorrat & Konserven", "Gewürze", "Tiefkühl", "Getränke", "Sonstiges"]

AUFTRAEGE = [
    ("deutsch", 40), ("italienisch", 30), ("asiatisch", 28),
    ("orientalisch", 18), ("mexikanisch", 14), ("international", 20),
]

PROMPT = """Du stellst Rezepte fuer eine deutsche Familien-Ernaehrungs-App zusammen.
Es geht um ABENDESSEN, die eine Familie satt machen.

KUECHE: {kueche}
ANZAHL: {anzahl}

HARTE REGELN:
- Nur vollstaendige Hauptgerichte. Keine Beilagen, Dips, Salate als Einzelgericht,
  keine Desserts, kein Brot, keine Suppe als Vorspeise.
- Zutaten IMMER mit Menge (Zahl) und Einheit (g, ml, Stück, EL, TL, Prise, Bund, Zehe, Dose).
- Salz, Pfeffer, Oel/Fett und noetige Fluessigkeit MUESSEN in der Zutatenliste stehen.
- Zubereitung: 4-8 nummerierte Schritte, mit Zeiten und Temperaturen.
- Kategorie je Zutat aus: {kategorien}
- Schwierigkeit: easy | medium | hard
- Tags aus: deutsch, italienisch, asiatisch, orientalisch, mexikanisch, amerikanisch,
  fleisch, fisch, vegetarisch, vegan, ei, laktose, gluten, schnell, saisonal,
  kinderfreundlich, nudeln, auflauf, suppe, ofengericht
  (laktose und gluten NUR, wenn das Gericht sie enthaelt)

Antworte AUSSCHLIESSLICH als JSON-Array:
[{{"title":"...","description":"1 Satz","servings":4,"prep_time_minutes":15,
  "cook_time_minutes":30,"difficulty":"easy","tags":["deutsch","fleisch"],
  "instructions":"1. ... 2. ... 3. ...",
  "ingredients":[{{"name":"Kartoffeln","quantity":800,"unit":"g","category":"Gemüse"}}]}}]

Kein Text davor oder danach.
"""


def generiere(args) -> list[dict]:
    kueche, anzahl, vermeiden = args
    body = {
        "model": "google/gemini-2.5-flash",
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": PROMPT.format(
                kueche=kueche, anzahl=anzahl, kategorien=", ".join(KATEGORIEN))
             + f"\n\nDiese Gerichte gibt es BEREITS - nicht wiederholen:\n{vermeiden}"},
        ]}],
        "max_tokens": 8000,
        "temperature": 0.9,
    }
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions",
                                 data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    data = json.load(urllib.request.urlopen(req, timeout=300))
    choice = data["choices"][0]
    txt = choice["message"]["content"]
    finish = choice.get("finish_reason")
    m = re.search(r"\[.*\]", txt, re.S)
    if not m:
        print(f"  [warn] kein JSON (finish={finish})", flush=True)
        return []
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError as e:
        print(f"  [warn] JSON kaputt (finish={finish}): {e}", flush=True)
        return []


def main() -> int:
    vorhanden = [t.strip() for t in TITEL.read_text().splitlines() if t.strip()]
    print(f"{len(vorhanden)} bestehende Titel", flush=True)

    auftraege = []
    for kueche, gesamt in AUFTRAEGE:
        for _ in range(max(1, gesamt // 5)):
            auftraege.append((kueche, 5, "\n".join(f"- {t}" for t in vorhanden[-120:])))

    ergebnis = json.loads(OUT.read_text()) if OUT.exists() else []
    bekannt = {r["title"].lower() for r in ergebnis}
    print(f"{len(auftraege)} Auftraege, bereits {len(ergebnis)} Rezepte", flush=True)

    with ThreadPoolExecutor(max_workers=3) as pool:
        for neu in pool.map(generiere, auftraege):
            for r in neu:
                t = (r.get("title") or "").strip()
                if not t or t.lower() in bekannt:
                    continue
                bekannt.add(t.lower())
                ergebnis.append(r)
            print(f"  {len(ergebnis)} Rezepte", flush=True)
            OUT.write_text(json.dumps(ergebnis, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\nfertig: {len(ergebnis)} neue Rezepte in {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
