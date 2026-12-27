#!/usr/bin/env python3
"""F3 Ergänzung: Lücken mit *namentlich benannten* Einträgen füllen.

Die freie Suche nach „Zucker" trifft „Apfelmus, gezuckert", nach „Sesam" trifft
es „Knäckebrot mit Sesam". Die Datenbank hat die Zutaten aber — nur unter
anderem Namen („Zucker, weiss", „Sesamsamen, geschält", „Baumnuss" statt
Walnuss, „Peperoni" statt Paprika). Hier steht die Zuordnung ausgeschrieben
und **handgeprüft**: gesucht wird der exakte Name, nicht der erste Treffer.

    python3 scripts/hole_naehrwerte_karte.py            # schreibt data/naehrwerte_karte.json
    python3 scripts/hole_naehrwerte_karte.py --merge     # an data/naehrwerte.json anhängen
"""
from __future__ import annotations

import argparse
import json
import os
import time
import urllib.parse
import urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
KARTE_DATEI = os.path.join(HIER, "..", "data", "naehrwerte_karte.json")
BLV_DATEI = os.path.join(HIER, "..", "data", "naehrwerte.json")

BASIS = "https://api.webapp.prod.blv.foodcase-services.com/BLV_WebApp_WS/webresources/BLV-api"
KOPF = {"Accept": "application/json", "User-Agent": "SprossaNutrition/1.0"}

CODES = {
    "ENERCC": "kcal_100g", "PROT625": "protein_100g", "PROT": "protein_100g",
    "CHO": "carbs_100g", "FAT": "fat_100g", "FIBT": "fiber_100g",
    "SUGAR": "sugar_100g", "NA": "sodium_mg_100g",
}

# Katalogname → exakter Name in der Schweizer Nährwertdatenbank.
KARTE: dict[str, str] = {
    "Salz": "Kochsalz mit Jod und Fluor",
    "Zucker": "Zucker, weiss",
    "Rinderhackfleisch": "Rind, Gehacktes, mager, roh",
    "Grüner Spargel": "Spargel, grün, roh",
    "Paprika (rot)": "Peperoni, rot, roh",
    "Paprika": "Peperoni, rot, roh",
    "Rote Paprika": "Peperoni, rot, roh",
    "Kichererbsen (Dose)": "Kichererbse, gekocht (ohne Zugabe von Fett und Salz)",
    "Kichererbsen": "Kichererbse, getrocknet",
    "Gouda (gerieben)": "Hart- und Halbhartkäse, vollfett (Durchschnitt)",
    "Sesam": "Sesamsamen, geschält",
    "Walnüsse": "Baumnuss",
    "Haferflocken": "Haferflocken",
    "Paniermehl": "Paniermehl",
    "Tomatenmark": "Tomatenpüree",
    "Passierte Tomaten": "Tomatenpüree",
    "Stückige Tomaten (Dose)": "Tomatenpüree",
}


def _suchen(name: str, limit: int = 8) -> list[dict]:
    q = urllib.parse.urlencode({"search": name, "lang": "de", "limit": limit})
    with urllib.request.urlopen(urllib.request.Request(f"{BASIS}/foods?{q}", headers=KOPF), timeout=25) as r:
        d = json.loads(r.read().decode())
    return d if isinstance(d, list) else d.get("foods") or []


def _werte(food_id: int) -> dict:
    with urllib.request.urlopen(urllib.request.Request(f"{BASIS}/food/{food_id}?lang=de", headers=KOPF), timeout=25) as r:
        d = json.loads(r.read().decode())
    werte: dict = {}
    for v in d.get("values") or []:
        ziel = CODES.get(str((v.get("component") or {}).get("code")))
        if ziel and werte.get(ziel) is None and v.get("value") is not None:
            werte[ziel] = float(v["value"])
    werte.update({
        "specific_gravity": d.get("specificgravity"),
        "matrix_unit": d.get("matrixunitcode"),
        "source_id": d.get("id"),
        "source_name": d.get("name"),
        "source_url": f"{BASIS}/food/{d.get('id')}?lang=de",
    })
    return werte


def hole(zutat: str, exakter_name: str) -> dict:
    try:
        treffer = _suchen(exakter_name)
    except Exception as e:
        return {"name": zutat, "confidence": "none", "reason": f"Suche: {type(e).__name__}"}

    # Der Name muss exakt passen (Groß-/Kleinschreibung egal); sonst lieber
    # nichts schreiben als eine Nachbarzutat.
    passend = [t for t in treffer if str(t.get("foodName")).strip().lower() == exakter_name.strip().lower()]
    if not passend:
        namen = [t.get("foodName") for t in treffer[:3]]
        return {"name": zutat, "confidence": "none", "reason": "exakter Name nicht gefunden",
                "kandidaten": namen}
    treffer_objekt = passend[0]
    try:
        werte = _werte(int(treffer_objekt["id"]))
    except Exception as e:
        return {"name": zutat, "confidence": "none", "reason": f"Details: {type(e).__name__}"}
    if werte.get("kcal_100g") is None:
        return {"name": zutat, "confidence": "none", "reason": "keine Energie hinterlegt"}
    return {
        "name": zutat,
        "matched_name": werte.get("source_name"),
        "matched_id": werte.get("source_id"),
        "source_url": werte.get("source_url"),
        "score": 1.0,
        "confidence": "verified",
        **{k: werte.get(k) for k in
           ("kcal_100g", "protein_100g", "carbs_100g", "fat_100g",
            "fiber_100g", "sugar_100g", "sodium_mg_100g",
            "specific_gravity", "matrix_unit")},
    }


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--merge", action="store_true")
    p.add_argument("--pause", type=float, default=0.2)
    args = p.parse_args()

    ergebnis: dict[str, dict] = {}
    for i, (zutat, name) in enumerate(KARTE.items(), 1):
        daten = hole(zutat, name)
        ergebnis[zutat] = daten
        zeichen = "✓" if daten["confidence"] == "verified" else "·"
        print(f"{i:2d}/{len(KARTE)} {zeichen} {zutat[:26]:<26} -> {str(daten.get('matched_name') or daten.get('reason'))[:40]}")
        time.sleep(args.pause)

    belegt = {k: v for k, v in ergebnis.items() if v["confidence"] == "verified"}
    os.makedirs(os.path.dirname(KARTE_DATEI), exist_ok=True)
    with open(KARTE_DATEI, "w") as f:
        json.dump({
            "geholt_am": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "quelle": "Schweizer Nährwertdatenbank (BLV) — handgeprüfte Zuordnung",
            "zutaten": sorted(belegt.values(), key=lambda d: str(d.get("name"))),
        }, f, ensure_ascii=False, indent=1)
    print(f"\n{len(belegt)} von {len(KARTE)} belegt -> {KARTE_DATEI}")

    if args.merge:
        mit_stand = json.load(open(BLV_DATEI))
        vorhanden = {z["name"]: z for z in mit_stand.get("zutaten", [])}
        for d in belegt.values():
            vorhanden[d["name"]] = d
        mit_stand["zutaten"] = sorted(vorhanden.values(), key=lambda z: str(z.get("name")))
        with open(BLV_DATEI, "w") as f:
            json.dump(mit_stand, f, ensure_ascii=False, indent=1)
        print(f"zusammengeführt: {len(mit_stand['zutaten'])} Zutaten in {BLV_DATEI}")


if __name__ == "__main__":
    main()
