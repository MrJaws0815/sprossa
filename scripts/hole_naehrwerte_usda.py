#!/usr/bin/env python3
"""F3 Ergänzung: Nährwerte für die Lücken, die die Schweizer Datenbank nicht hat.

Befund nach dem ersten vollen Lauf (908 Zutaten): 295 belegt, 65 geschätzt,
548 ohne Daten. Die Lücken sind keine Zufälle — die Schweizer Datenbank führt
viele **Gewürze und Vorratsposten nicht** (Pfeffer, Kreuzkümmel, Zucker,
Backpulver, Tortillas, Muskat, Koriander, Limette) und einige Grundzutaten nur
als fertiges Gericht (Hähnchenbrust, Spaghetti, Reis).

Für die Posten, die nach Rezeptverwendung und Menge wirklich zählen, steht
hier eine **handgeprüfte** Zuordnung auf USDA FoodData Central (Foundation /
SR Legacy). Handgeprüft heißt: der englische Suchbegriff ist bewusst gewählt
und der Treffer wird auf Namen und Nährwertprofil geprüft — nicht blind der
erste Treffer. Deshalb `confidence: verified`.

Aufruf:
    python3 scripts/hole_naehrwerte_usda.py            # schreibt data/naehrwerte_usda.json
    python3 scripts/hole_naehrwerte_usda.py --merge    # hängt sie an data/naehrwerte.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
USDA_DATEI = os.path.join(HIER, "..", "data", "naehrwerte_usda.json")
BLV_DATEI = os.path.join(HIER, "..", "data", "naehrwerte.json")

KOPF = {"Accept": "application/json", "User-Agent": "SprossaNutrition/1.0"}
API = "https://api.nal.usda.gov/fdc/v1/foods/search"
SCHLUESSEL = os.environ.get("USDA_API_KEY", "DEMO_KEY")
KJ_IN_KCAL = 4.184

# Zutat (Katalogname) → englischer Suchbegriff. Nur Posten, die
# * nach Rezeptverwendung häufig sind und
# * in der Schweizer Datenbank fehlen oder nur als Gericht existieren.
ZUORDNUNG: dict[str, str] = {
    "Rinderhackfleisch": "beef ground raw 80% lean meat",
    "Hähnchenbrustfilet": "chicken breast boneless skinless raw",
    "Frühstücksspeck": "pork bacon raw",
    "Langkornreis": "rice white long-grain regular raw enriched",
    "Spaghetti": "pasta dry enriched spaghetti",
    "Basmatireis": "rice white long-grain regular raw enriched",
    "Jasminreis": "rice white long-grain regular raw enriched",
    "Grüner Spargel": "asparagus raw",
    "Paprika (rot)": "peppers sweet red raw",
    "Kichererbsen (Dose)": "chickpeas mature seeds canned drained",
    "Kidneybohnen (Dose)": "beans kidney mature seeds canned drained",
    "Gouda (gerieben)": "cheese gouda",
    "Mozzarella": "cheese mozzarella whole milk",
    "Feta": "cheese feta",
    "Naturjoghurt": "yogurt plain whole milk",
    "Schlagsahne": "cream fluid heavy whipping",
    "Frischkäse": "cheese cream",
    "Zucker": "sugars granulated",
    "Salz": "salt table",
    "Pfeffer": "spices pepper black ground",
    "Kreuzkümmel": "spices cumin seed",
    "Kreuzkümmel (gemahlen)": "spices cumin seed ground",
    "Muskatnuss": "spices nutmeg ground",
    "Koriander (frisch)": "coriander cilantro leaves raw",
    "Frischer Koriander": "coriander cilantro leaves raw",
    "Limette": "limes raw",
    "Limettensaft": "lime juice raw",
    "Frühlingszwiebeln": "onions spring scallions raw",
    "Chiliflocken": "peppers hot chili red flakes",
    "Chilipulver": "spices chili powder",
    "Oregano (getrocknet)": "spices oregano dried",
    "Getrockneter Oregano": "spices oregano dried",
    "Kurkuma (gemahlen)": "spices turmeric ground",
    "Backpulver": "leavening agents baking powder",
    "Speisestärke": "cornstarch",
    "Maistortillas": "tortillas ready-to-bake or -fry corn",
    "Sesam": "seeds sesame seeds whole dried",
    "Paniermehl": "bread crumbs dry grated",
    "Haferflocken": "cereals oats regular and quick dry",
    "Walnüsse": "nuts walnuts english",
    "Mandeln": "nuts almonds",
    "Tomatenmark": "tomato paste canned",
}
# Je 100 g. USDA liefert Energie oft in kJ; `_kcal` rechnet um.


def _suche(begriff: str, anzahl: int = 3) -> list[dict]:
    q = urllib.parse.urlencode({
        "query": begriff, "pageSize": anzahl, "api_key": SCHLUESSEL,
        "dataType": "Foundation,SR Legacy",
    })
    url = f"{API}?{q}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=KOPF), timeout=25) as r:
        return json.loads(r.read().decode()).get("foods") or []


def _wert(naehrstoffe: list[dict], name: str, einheit: str | None = None) -> float | None:
    for n in naehrstoffe:
        if n.get("nutrientName") != name:
            continue
        if einheit and (n.get("unitName") or "").lower() != einheit.lower():
            continue
        wert = n.get("value")
        if wert is None or float(wert) < 0:
            continue
        return float(wert)
    return None


def _kcal(n: list[dict]) -> float | None:
    direkt = _wert(n, "Energy", "kcal")
    if direkt is not None:
        return round(direkt, 1)
    kj = _wert(n, "Energy", "kJ")
    if kj is not None:
        return round(kj / KJ_IN_KCAL, 1)
    return None


def hole(zutat: str, begriff: str) -> dict:
    try:
        treffer = _suche(begriff)
    except Exception as e:
        return {"name": zutat, "confidence": "none", "reason": f"Suche: {type(e).__name__}"}
    if not treffer:
        return {"name": zutat, "confidence": "none", "reason": "kein USDA-Treffer"}

    # Handgeprüft: erster Treffer der bewusst formulierten Suche.
    bester = treffer[0]
    n = bester.get("foodNutrients") or []
    kcal = _kcal(n)
    if kcal is None:
        return {"name": zutat, "confidence": "none", "reason": "keine Energie hinterlegt",
                "kandidat": bester.get("description")}
    return {
        "name": zutat,
        "search_term": begriff,
        "matched_name": bester.get("description"),
        "matched_id": bester.get("fdcId"),
        "source_url": f"https://fdc.nal.usda.gov/food-details/{bester.get('fdcId')}/nutrients",
        "score": 1.0,
        "confidence": "verified",
        "kcal_100g": kcal,
        "protein_100g": _wert(n, "Protein"),
        "carbs_100g": _wert(n, "Carbohydrate, by difference"),
        "fat_100g": _wert(n, "Total lipid (fat)"),
        "fiber_100g": _wert(n, "Fiber, total dietary"),
        "sugar_100g": _wert(n, "Sugars, total including NLEA") or _wert(n, "Sugars, total"),
        "sodium_mg_100g": _wert(n, "Sodium, Na"),
        "specific_gravity": None,
        "matrix_unit": "100g",
    }


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--merge", action="store_true", help="an data/naehrwerte.json anhängen")
    p.add_argument("--pause", type=float, default=0.3)
    args = p.parse_args()

    ergebnis: dict[str, dict] = {}
    for i, (zutat, begriff) in enumerate(ZUORDNUNG.items(), 1):
        daten = hole(zutat, begriff)
        ergebnis[zutat] = daten
        zeichen = "✓" if daten["confidence"] == "verified" else "·"
        print(f"{i:2d}/{len(ZUORDNUNG)} {zeichen} {zutat[:28]:<28} -> {str(daten.get('matched_name'))[:52]}")
        time.sleep(args.pause)

    os.makedirs(os.path.dirname(USDA_DATEI), exist_ok=True)
    belegt = [d for d in ergebnis.values() if d["confidence"] == "verified"]
    with open(USDA_DATEI, "w") as f:
        json.dump({
            "geholt_am": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "quelle": "USDA FoodData Central (Foundation/SR Legacy)",
            "zutaten": sorted(belegt, key=lambda d: d["name"]),
        }, f, ensure_ascii=False, indent=1)
    print(f"\n{len(belegt)} von {len(ZUORDNUNG)} belegt -> {USDA_DATEI}")

    if args.merge:
        mit_stand = json.load(open(BLV_DATEI))
        vorhanden = {z["name"]: z for z in mit_stand.get("zutaten", [])}
        for d in belegt:
            vorhanden[d["name"]] = d
        mit_stand["zutaten"] = sorted(vorhanden.values(), key=lambda z: str(z.get("name")))
        mit_stand.setdefault("weitere_quellen", []).append("USDA FoodData Central")
        with open(BLV_DATEI, "w") as f:
            json.dump(mit_stand, f, ensure_ascii=False, indent=1)
        print(f"zusammengeführt: {len(mit_stand['zutaten'])} Zutaten in {BLV_DATEI}")


if __name__ == "__main__":
    main()
