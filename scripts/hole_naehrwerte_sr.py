#!/usr/bin/env python3
"""F3 Ergänzung: Lücken aus dem USDA-Bulk-Datensatz (ohne API-Schlüssel).

Der USDA-API-Zugang ist derzeit nicht erreichbar (Signup-Formular liefert eine
Fehlermeldung, der freie DEMO_KEY ist rate-limitiert). Die *Datensätze* sind
aber offen und ohne Schlüssel herunterladbar:

    https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_sr_legacy_food_json_2018-04.zip
    (13 MB, 7.793 Lebensmittel, Stand 04/2018)

Damit läuft die Zuordnung lokal und reproduzierbar — kein Schlüssel, keine
Quote, keine Ausfälle.

Wichtig: **Energie steht dort in kJ.** Wir rechnen mit 4,184 um (Reis 1530 kJ
= 366 kcal). Wer die Rohwerte liest, ohne umzurechnen, bekommt vierfache
Kalorien.

Zuordnung: je Zutat ein Mustersatz plus Ausschlusswörter, damit „chicken
breast" nicht auf „cooked" oder „with salt" landet. Ausgeschlossen wird, was
nicht zur Küchenform passt (gekocht, gebraten, gesalzen, gezuckert, TK).

    python3 scripts/hole_naehrwerte_sr.py --datei /tmp/sr/FoodData_Central_sr_legacy_food_json_2018-04.json --merge
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import time

HIER = os.path.dirname(os.path.abspath(__file__))
SR_DATEI = os.path.join(HIER, "..", "data", "naehrwerte_sr.json")
BLV_DATEI = os.path.join(HIER, "..", "data", "naehrwerte.json")
KJ_IN_KCAL = 4.184

# Katalogname → (Muster im USDA-Namen, Ausschlusswörter)
KARTE: dict[str, tuple[str, str]] = {
    # Achtung: der Datensatz schreibt hier „broiler" (Einzahl) — „broilers"
    # trifft nur die gekochten Varianten.
    "Hähnchenbrustfilet": ("chicken, broiler or fryers, breast, skinless, boneless, meat only, raw",
                           "cooked|stewed|fried|roasted|breading|kfc|popeyes"),
    "Hähnchenbrust": ("chicken, broiler or fryers, breast, skinless, boneless, meat only, raw",
                       "cooked|stewed|fried|roasted|breading|kfc|popeyes"),
    "Frühstücksspeck": ("pork, cured, bacon, unprepared", "cooked|broiled|pan-fried|canadian"),
    "Spaghetti": ("pasta, dry, enriched", "cooked|spinach|whole grain|gluten"),
    "Langkornreis": ("rice, white, long-grain, regular, raw, enriched", "cooked|canned"),
    "Basmatireis": ("rice, white, long-grain, regular, raw, enriched", "cooked|canned"),
    "Jasminreis": ("rice, white, long-grain, regular, raw, enriched", "cooked|canned"),
    "Pfeffer": ("spices, pepper, black", "red or cayenne|white"),
    "Muskatnuss": ("spices, nutmeg, ground", "butter"),
    "Kreuzkümmel": ("spices, cumin seed", ""),
    "Kreuzkümmel (gemahlen)": ("spices, cumin seed", ""),
    "Backpulver": ("leavening agents, baking powder, double-acting, sodium aluminum sulfate", "low-sodium|straight"),
    "Speisestärke": ("cornstarch", "pretzels|pudding"),
    "Maistortillas": ("tortillas, ready-to-bake or -fry, corn, without added salt", "flour|flavored"),
    "Limette": ("limes, raw", ""),
    "Limettensaft": ("lime juice, raw", "canned|bottled|sweetened"),
    "Koriander (frisch)": ("coriander (cilantro) leaves, raw", ""),
    "Frischer Koriander": ("coriander (cilantro) leaves, raw", ""),
    "Oregano (getrocknet)": ("spices, oregano, dried", ""),
    "Getrockneter Oregano": ("spices, oregano, dried", ""),
    "Chilipulver": ("spices, chili powder", ""),
    "Chiliflocken": ("peppers, hot chili, red, raw", "canned|green|cooked"),
    "Kurkuma (gemahlen)": ("spices, turmeric, ground", ""),
    "Mozzarella": ("cheese, mozzarella, whole milk", "low sodium|nonfat|low moisture"),
    "Feta": ("cheese, feta", ""),
    "Naturjoghurt": ("yogurt, plain, whole milk", "greek|fruit|lowfat"),
    "Schlagsahne": ("cream, fluid, heavy whipping", "half and half|light"),
    "Frischkäse": ("cheese, cream", "low fat|fat free|frosting"),
    "Kidneybohnen (Dose)": ("beans, kidney, all types, mature seeds, canned", "sprouted|with salt"),
    "Mandeln": ("nuts, almonds", "roasted|blanched|honey|smoke|salted|oil"),
    "Sesam": ("seeds, sesame seeds, whole, dried", ""),
    "Leinsamen": ("seeds, flaxseed", "oil"),
    "Sonnenblumenkerne": ("seeds, sunflower seed kernels, dried", ""),
    "Haferflocken": ("cereals, oats", "cooked|ready-to-eat|baby"),
    "Paniermehl": ("bread, crumbs, dry, grated, plain", ""),
    "Tomatenmark": ("tomato products, canned, paste, without salt added", "sauce"),
    "Butter": ("butter, without salt", "whipped|clarified|oil"),
    "Zucker": ("sugars, granulated", "brown|coconut|powdered"),
    "Honig": ("honey", "syrup"),
    "Senf (mittelscharf)": ("mustard, prepared, yellow", ""),
}

CODES = {
    "Energie": "kcal_100g", "Protein": "protein_100g",
    "Carbohydrate, by difference": "carbs_100g",
    "Total lipid (fat)": "fat_100g",
    "Fiber, total dietary": "fiber_100g",
    "Sugars, total including NLEA": "sugar_100g",
    "Sugars, total": "sugar_100g",
    "Sodium, Na": "sodium_mg_100g",
}


def _finde(foods: list[dict], muster: str, ausschluss: str) -> dict | None:
    muster = muster.lower()
    verboten = re.compile(ausschluss, re.IGNORECASE) if ausschluss else None
    kandidaten = [
        f for f in foods
        if muster in (f.get("description") or "").lower()
        and not (verboten and verboten.search(f.get("description") or ""))
    ]
    if not kandidaten:
        return None
    # Kürzester Name = nächstliegende Zubereitungsform („…, raw" vor „…, raw,
    # with salt added")
    kandidaten.sort(key=lambda f: len(f.get("description") or ""))
    return kandidaten[0]


def _werte(food: dict) -> dict:
    werte: dict[str, float | None] = {}
    for eintrag in food.get("foodNutrients", []):
        name = (eintrag.get("nutrient") or {}).get("name")
        einheit = ((eintrag.get("nutrient") or {}).get("unitName") or "").lower()
        wert = eintrag.get("amount")
        if name is None or wert is None:
            continue
        # Energie steht doppelt im Datensatz (kJ und kcal). Wir nehmen die
        # kcal-Zeile; die kJ-Zeile ist bei falscher Wahl Faktor 4,18 zu hoch.
        if name == "Energy":
            if einheit == "kcal" and werte.get("kcal_100g") is None:
                werte["kcal_100g"] = round(float(wert), 1)
            elif einheit == "kj" and werte.get("kcal_100g") is None:
                werte["kcal_100g_kj"] = round(float(wert) / KJ_IN_KCAL, 1)
            continue
        ziel = CODES.get(str(name))
        if ziel and werte.get(ziel) is None and float(wert) >= 0:
            werte[ziel] = float(wert)
    if werte.get("kcal_100g") is None and werte.get("kcal_100g_kj") is not None:
        werte["kcal_100g"] = werte["kcal_100g_kj"]
    werte.pop("kcal_100g_kj", None)
    return werte


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--datei", default="", help="Pfad zur SR-Legacy-JSON (sonst /tmp/sr/*.json)")
    p.add_argument("--merge", action="store_true")
    args = p.parse_args()

    datei = args.datei or (glob.glob("/tmp/sr/*.json") or [""])[0]
    if not datei or not os.path.exists(datei):
        raise SystemExit("SR-Legacy-JSON nicht gefunden. Zip von fdc.nal.usda.gov laden und entpacken.")
    roh = json.load(open(datei))
    foods = roh.get("SRLegacyFoods") or roh.get("FoundationFoods") or []

    ergebnis: dict[str, dict] = {}
    for zutat, (muster, ausschluss) in KARTE.items():
        treffer = _finde(foods, muster, ausschluss)
        if not treffer:
            ergebnis[zutat] = {"name": zutat, "confidence": "none", "reason": "kein Treffer"}
            print(f"· {zutat[:26]:<26} kein Treffer für „{muster[:34]}\"")
            continue
        werte = _werte(treffer)
        if werte.get("kcal_100g") is None:
            ergebnis[zutat] = {"name": zutat, "confidence": "none", "reason": "keine Energie"}
            print(f"· {zutat[:26]:<26} keine Energie in „{treffer['description'][:40]}\"")
            continue
        ergebnis[zutat] = {
            "name": zutat,
            "matched_name": treffer.get("description"),
            "matched_id": treffer.get("fdcId"),
            "source_url": f"https://fdc.nal.usda.gov/food-details/{treffer.get('fdcId')}/nutrients",
            "score": 1.0,
            "confidence": "verified",
            **{k: werte.get(k) for k in
               ("kcal_100g", "protein_100g", "carbs_100g", "fat_100g",
                "fiber_100g", "sugar_100g", "sodium_mg_100g")},
            "specific_gravity": None,
            "matrix_unit": "100g",
        }
        print(f"✓ {zutat[:26]:<26} {werte['kcal_100g']:>6} kcal  {treffer['description'][:46]}")

    belegt = {k: v for k, v in ergebnis.items() if v["confidence"] == "verified"}
    os.makedirs(os.path.dirname(SR_DATEI), exist_ok=True)
    with open(SR_DATEI, "w") as f:
        json.dump({
            "geholt_am": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "quelle": "USDA FoodData Central, SR Legacy (Bulk-Datensatz 04/2018)",
            "zutaten": sorted(belegt.values(), key=lambda d: str(d.get("name"))),
        }, f, ensure_ascii=False, indent=1)
    print(f"\n{len(belegt)} von {len(KARTE)} belegt -> {SR_DATEI}")

    if args.merge:
        mit_stand = json.load(open(BLV_DATEI))
        vorhanden = {z["name"]: z for z in mit_stand.get("zutaten", [])}
        for d in belegt.values():
            vorhanden[d["name"]] = d
        mit_stand["zutaten"] = sorted(vorhanden.values(), key=lambda z: str(z.get("name")))
        quellen = set(mit_stand.get("weitere_quellen") or [])
        quellen.add("USDA FoodData Central, SR Legacy")
        mit_stand["weitere_quellen"] = sorted(quellen)
        with open(BLV_DATEI, "w") as f:
            json.dump(mit_stand, f, ensure_ascii=False, indent=1)
        print(f"zusammengeführt: {len(mit_stand['zutaten'])} Zutaten in {BLV_DATEI}")


if __name__ == "__main__":
    main()
