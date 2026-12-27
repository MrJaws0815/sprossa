#!/usr/bin/env python3
"""F3 Schritt 1: Nährwerte für den Zutatenkatalog holen.

Quelle: **Schweizer Nährwertdatenbank (BLV)** — amtlich, deutschsprachig,
unauthentifiziert, ohne Schlüssel. Getestet am 27.12.2026:
`/BLV-api/foods?search=…` findet Rohware („Zucchetti, roh", „Kartoffel,
geschält, roh", „Olivenöl", „Parmesan"), `/BLV-api/food/{id}` liefert je
100 g: ENERCC (kcal), PROT, CHO, FAT, FIBT, SUGAR, NA — plus spezifisches
Gewicht (Öl 0,92), das die Umrechnung ml → g möglich macht.

Warum nicht Open Food Facts: die freie Suche liefert dort **verpackte
Produkte** — „Kartoffeln" trifft „Pringles Original". Für Rohzutaten
unbrauchbar; zusätzlich 503er. Deshalb BLV als erste Quelle, USDA als
Rückfall (später, englische Namen nötig).

Aufruf:
    python3 scripts/hole_naehrwerte.py --limit 40        # Stichprobe
    python3 scripts/hole_naehrwerte.py                   # ganzer Katalog
    python3 scripts/hole_naehrwerte.py --nur-neue        # nur fehlende

Ergebnis: `data/naehrwerte.json` — je Zutat ein Datensatz mit Werten,
Quelle, Trefferqualität und `confidence` (verified | estimated | none).
Nichts wird in die DB geschrieben; der Import ist ein eigener Schritt.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from typing import Any

BASIS = "https://api.webapp.prod.blv.foodcase-services.com/BLV_WebApp_WS/webresources/BLV-api"
KOPF = {"Accept": "application/json", "User-Agent": "SprossaNutrition/1.0"}
AUSGABE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "naehrwerte.json")

# Codes der Nährwertdatenbank → unsere Spalten. Energie gibt es doppelt
# (kJ und kcal); wir nehmen kcal, weil die Anzeige sie nutzt.
CODES = {
    "ENERCC": "kcal_100g",
    # BLS/Schweizer Datenbank fuehren Protein als PROT625 (Faktor 6,25);
    # ohne diesen Code blieb die Spalte bei allen Zutaten leer.
    "PROT625": "protein_100g",
    "PROT": "protein_100g",
    "CHO": "carbs_100g",
    "FAT": "fat_100g",
    "FIBT": "fiber_100g",
    "SUGAR": "sugar_100g",
    "NA": "sodium_mg_100g",
}

# Wörter, die auf ein fertiges Gericht oder eine Zubereitung deuten. Wer
# „Zwiebeln" sucht, will keine „Zwiebelsuppe, zubereitet".
STOEREND = re.compile(
    r"(zubereitet|gebacken|gekocht|gedünstet|geduenstet|gebraten|frittiert|"
    r"paniert|gratiniert|konserve|tiefgek|tk\b|teig|gericht|suppe|sauce|sosse|"
    r"salat|pfanne|risotto|auflauf|pizza|sandwich|burger|müsli|muesli|riegel|"
    r"chips|snack|cocktail|getränk|getraenk|smoothie|fertig|instant|pulver|"
    r"konzentrat|aromatisiert|gezuckert|panade|füllung|fuellung)",
    re.IGNORECASE,
)
GUT = re.compile(r"\b(roh|frisch|nature)\b", re.IGNORECASE)

# Namen, unter denen die Datenbank dasselbe Lebensmittel führt. Die Suche der
# BLV-Datenbank ist wörtlich: „Karotten" findet nichts, „Karotte" schon.
SYNONYME: dict[str, list[str]] = {
    "karotte": ["karotte", "möhre", "zucchetti"],
    "möhre": ["möhre", "karotte"],
    "tomatenmark": ["tomatenpüree", "tomatenmark", "tomatenkonzentrat"],
    "passierte tomaten": ["tomatenpüree", "passierte tomaten"],
    "hackfleisch": ["rindfleisch, gehackt", "hackfleisch"],
    "rinderhackfleisch": ["rindfleisch, gehackt", "hackfleisch"],
    "gemüsebrühe": ["gemüsebouillon", "gemüsebrühe", "bouillon"],
    "reisessig": ["reisessig", "essig"],
    "hähnchenbrustfilet": ["huhn, brust", "hähnchenbrust", "hühnerbrust"],
    "hähnchenbrust": ["huhn, brust", "hähnchenbrust"],
    "koriander": ["koriander", "korianderkraut"],
    "kreuzkümmel": ["kreuzkümmel", "cumin"],
    "zucker": ["zucker", "haushaltszucker", "zuckerraffinade"],
    "mehl": ["weizenmehl", "mehl"],
    "reis": ["reis", "reiskorn"],
    "butter": ["butter", "butterschmalz"],
    "milch": ["milch", "vollmilch", "kuhmilch"],
    "öl": ["öl", "pflanzenöl", "olivenöl"],
    "pflanzenöl": ["pflanzenöl", "rapsöl", "sonnenblumenöl"],
    "salz": ["salz", "speisesalz", "meersalz"],
    "pfeffer": ["pfeffer", "schwarzer pfeffer"],
    "eier": ["ei", "hühnerei"],
    "ei": ["ei", "hühnerei"],
    "wasser": ["wasser", "trinkwasser"],
    # Helvetismen der Schweizer Datenbank
    "zucchini": ["zucchetti", "zucchini"],
    "zucchetti": ["zucchetti", "zucchini"],
    "sahne": ["rahm", "sahne"],
    "schlagsahne": ["rahm", "sahne"],
    "brokkoli": ["broccoli", "brokkoli"],
    "aubergine": ["aubergine", "melanzani"],
    "basmatireis": ["reis basmati", "basmatireis", "reis"],
    "jasminreis": ["reis", "jasminreis"],
    "kokosmilch": ["kokosmilch", "kokosnussmilch"],
    "muskatnuss": ["muskatnuss", "muskat"],
    "paprikapulver": ["paprika (gewürz)", "paprikapulver", "paprika edelsüss"],
    "rote paprika": ["paprika, rot", "peperoni"],
    "paprika": ["paprika, rot", "paprika"],
    "frühlingszwiebeln": ["frühlingszwiebel", "jungzwiebel", "lauchzwiebel"],
    "frühlingszwiebel": ["frühlingszwiebel", "jungzwiebel", "lauchzwiebel"],
    "koriander": ["koriander", "korianderkraut", "coriandre"],
    "stückige tomaten": ["tomatenpüree", "tomate"],
    "passierte tomaten": ["tomatenpüree", "tomate"],
    "tomaten": ["tomate, roh", "tomate"],
    "sahne": ["rahm", "sahne", "doppelrahm"],
    "schlagsahne": ["rahm", "sahne", "doppelrahm"],
    "muskatnuss": ["muskatnuss", "muskat"],
    "kokosmilch": ["kokosnussmilch", "kokosmilch"],
    "gemüsebrühe": ["gemüsebouillon", "bouillon", "gemüsebrühe"],
    "hühnerbrühe": ["hühnerbouillon", "bouillon"],
    "rinderhackfleisch": ["rindfleisch, gehackt", "rindshackfleisch", "hackfleisch"],
    "hähnchenbrustfilet": ["huhn, brust", "hähnchenbrust", "pouletbrust"],
    "limette": ["limette", "limone"],
    "zucker": ["zucker", "raffinade", "haushaltszucker"],
    "salz": ["salz", "speisesalz", "meersalz"],
    "pfeffer": ["pfeffer", "pfeffer, schwarz"],
    "kreuzkümmel": ["kreuzkümmel", "cumin", "kümmel"],
}


def _kategorie_passt(zutat_kategorie: str, treffer: dict) -> float:
    """Grobe Kategorie-Prüfung gegen grobe Fehlgriffe.

    „Rote Paprika" (Gemüse) landete auf „Paprika (Gewürz)" — 250 kcal statt 30.
    """
    zutat = (zutat_kategorie or "").lower()
    kandidat = str(treffer.get("categoryNames") or "").lower()
    if not zutat or not kandidat:
        return 0.0
    gewuerz = "gewürz" in kandidat or "gewuerz" in kandidat
    if gewuerz and zutat not in ("gewürze", "gewuerze"):
        return -0.5
    if zutat in ("gewürze", "gewuerze") and not gewuerz:
        return -0.3
    if "gemüse" in zutat and "gemüse" not in kandidat and "frisch" not in kandidat:
        return -0.15
    if zutat in ("fleisch", "fisch") and kandidat and "fleisch" not in kandidat and "fisch" not in kandidat:
        return -0.15
    return 0.0


def _grundformen(wort: str) -> set[str]:
    """„Zwiebeln" → zwiebel, „Eier" → ei, „Tomaten" → tomate."""
    klein = wort.lower().strip()
    formen = {klein}
    for endung in ("n", "en", "e", "s", "ern"):
        if klein.endswith(endung) and len(klein) - len(endung) >= 3:
            formen.add(klein[: -len(endung)])
    # Umlaut-Plurale („Möhren" ist bereits abgedeckt, „Hähnchen" nicht)
    for endung, ersatz in (("er", ""), ("en", "")):
        if klein.endswith(endung):
            formen.add(klein[: -len(endung)])
    return formen


def _aufraeumen(name: str) -> str:
    """Katalogname für die Suche vorbereiten: Zusätze weg, Kleinschreibung."""
    text = re.sub(r"\([^)]*\)", " ", name or "").strip()
    text = re.sub(r"\b(oder|bzw)\b.*$", "", text, flags=re.IGNORECASE).strip(" ,-")
    return re.sub(r"\s+", " ", text)


def _suchen(term: str, limit: int = 12) -> list[dict]:
    q = urllib.parse.urlencode({"search": term, "lang": "de", "limit": limit})
    url = f"{BASIS}/foods?{q}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=KOPF), timeout=25) as r:
        daten = json.loads(r.read().decode())
    return daten if isinstance(daten, list) else daten.get("foods") or []


def _gemeinsames_ende(a: str, b: str) -> int:
    """Länge des gemeinsamen Wortendes: Kochsalz/Speisesalz → 4 („salz")."""
    laenge = 0
    for x, y in zip(reversed(a), reversed(b)):
        if x != y:
            break
        laenge += 1
    return laenge


def _bewerten(gesucht: str, treffer: dict, zutat_kategorie: str = "", vollname: str = "") -> float:
    """Trefferqualität 0..1 — Grundlage für `confidence`.

    Entscheidend ist das **erste Wort** des Treffers: „Pfeffer" darf nicht auf
    „Pfefferminze" zeigen, „Butter" nicht auf „Buttermilch". Wortanfang allein
    reicht also nicht, es muss ein Wortende folgen (Komma, Leerzeichen, Ende).
    """
    name = str(treffer.get("foodName") or "")
    klein = name.lower()
    ziel = gesucht.lower()
    ziel_wort = re.split(r"[^a-zäöüß]+", ziel)[0]
    treffer_wort = re.split(r"[^a-zäöüß]+", klein)[0]

    punkte = 0.0
    grundformen = _grundformen(ziel_wort)
    treffer_woerter = [w for w in re.split(r"[^a-zäöüß]+", klein) if w]

    if klein == ziel:
        punkte += 0.9
    elif treffer_wort in grundformen or treffer_wort == ziel_wort:
        # Erstes Wort passt („Kartoffel, geschält, roh", „Zwiebel, roh")
        punkte += 0.55
        if name.lower().startswith(ziel):
            punkte += 0.2
    elif ziel_wort in _grundformen(treffer_wort):
        punkte += 0.45
    elif any(
        len(form) >= 4
        and any(
            len(wort) >= 5 and (form in wort or wort in form) and len(wort) <= len(form) + 8
            for wort in treffer_woerter
        )
        for form in grundformen
    ):
        # Zusammengesetztes Wort: „Rahm" steckt in „Doppelrahm", „Kokosmilch"
        # in „Kokosnussmilch". Nur wenn die Wortlängen vergleichbar sind —
        # sonst trifft „Gemüsebrühe" auf „Gemüse (Durchschnitt), roh" und
        # „Frischer Koriander" auf „Frischkäsezubereitung".
        punkte += 0.28
    elif any(
        len(syn) >= 4 and any(syn in wort or wort in syn for wort in treffer_woerter if len(wort) >= 4)
        for syn in SYNONYME.get(ziel_wort, []) + SYNONYME.get(ziel, [])
    ):
        punkte += 0.25
    elif len(ziel_wort) >= 4 and any(
        # Deutsche Zusammensetzungen tragen das Grundwort hinten: Koch|salz,
        # Meeres|salz, Kokosnuss|milch. Ein gemeinsames Wortende ist deshalb ein
        # echtes Signal — ein gemeinsamer Anfang nicht (Pfeffer/Pfefferminze).
        _gemeinsames_ende(ziel_wort, w) >= 4
        for w in treffer_woerter
        if len(w) >= 4
    ):
        punkte += 0.3
    else:
        punkte -= 0.6

    # Wurde mit einem Teil des Namens gesucht („gemüse" aus „Gemüsebrühe"),
    # muss der Treffer zum *vollen* Namen passen — sonst gewinnt
    # „Gemüse (Durchschnitt), roh" gegen „Gemüsebouillon".
    if vollname:
        voll_wort = re.split(r"[^a-zäöüß]+", vollname.lower())[0]
        if not any(
            w == voll_wort or _gemeinsames_ende(voll_wort, w) >= 4 or voll_wort.startswith(w)
            for w in treffer_woerter
            if len(w) >= 4
        ):
            punkte -= 0.35

    # Kategoriename zählt mit: „Doppelrahm, pasteurisiert" steht in der
    # Kategorie „Rahm" — genau das, was „Sahne" braucht.
    kategorie_treffer = str(treffer.get("categoryNames") or "").lower()
    for syn in SYNONYME.get(ziel_wort, []) + SYNONYME.get(ziel, []):
        if len(syn) >= 4 and kategorie_treffer and syn in kategorie_treffer:
            punkte += 0.2
            break
    if GUT.search(name):
        punkte += 0.25
    # „Tomate, getrocknet" hat 250 kcal, „Tomate, roh" 18. Getrocknetes nur,
    # wenn die Zutat selbst getrocknet ist.
    if re.search(r"getrocknet|gedörrt|gedoerrt|konserve|tiefgek", name, re.I) and not re.search(
        r"getrocknet|gedörrt|gedoerrt|konserve|tk\b|tiefgek", gesucht, re.I
    ):
        punkte -= 0.45
    if STOEREND.search(name):
        punkte -= 0.55
    # Je mehr Zusätze im Treffer, desto ungenauer die Zuordnung.
    punkte -= 0.02 * name.count(",")
    if not treffer.get("generic", True):
        punkte -= 0.1
    punkte += _kategorie_passt(zutat_kategorie, treffer)
    return max(0.0, round(min(1.0, punkte), 2))


def _werte(food_id: int) -> dict[str, Any]:
    url = f"{BASIS}/food/{food_id}?lang=de"
    with urllib.request.urlopen(urllib.request.Request(url, headers=KOPF), timeout=25) as r:
        daten = json.loads(r.read().decode())
    werte: dict[str, Any] = {}
    for v in daten.get("values") or []:
        code = (v.get("component") or {}).get("code")
        ziel = CODES.get(str(code))
        if not ziel or werte.get(ziel) is not None:
            continue
        wert = v.get("value")
        if wert is None:
            continue
        werte[ziel] = float(wert)
    if not werte:
        return {}
    werte["specific_gravity"] = daten.get("specificgravity")
    werte["matrix_unit"] = daten.get("matrixunitcode")
    werte["source_id"] = daten.get("id")
    werte["source_name"] = daten.get("name")
    werte["source_url"] = f"{BASIS}/food/{daten.get('id')}?lang=de"
    return werte


def _suchbegriffe(term: str) -> list[str]:
    """Suchbegriffe in sinnvoller Reihenfolge.

    Der eigene Name zuerst, dann Grundformen („Zwiebeln" → „zwiebel"), dann
    Synonyme — auch für das *letzte* Wort („Passierte Tomaten" → „tomate") und
    für zusammengesetzte Namen („Knoblauchzehen" → „knoblauch").
    """
    klein = term.lower()
    woerter = [w for w in re.split(r"[^a-zäöüß]+", klein) if len(w) > 2]
    begriffe = [term]
    kandidaten: list[str] = []
    for wort in woerter:
        for form in _grundformen(wort):
            kandidaten.append(form)
            kandidaten.extend(SYNONYME.get(form, []))
    kandidaten.extend(SYNONYME.get(klein, []))

    # Zusammengesetzte Namen zerlegen: „knoblauchzehen" → „knoblauch",
    # „rinderhackfleisch" → „rindfleisch", „hähnchenbrustfilet" → „hähnchenbrust"
    for wort in woerter:
        for teil in ("hackfleisch", "filet", "brust", "zehe", "zehen", "mark",
                     "sauce", "soße", "brühe", "bouillon", "essig", "kraut", "öl"):
            if teil in wort and wort != teil:
                kandidaten.append(wort.replace(teil, "").strip("-"))
                if teil == "zehe" or teil == "zehen":
                    kandidaten.append("knoblauch")

    for k in kandidaten:
        if k and len(k) > 2 and k not in begriffe:
            begriffe.append(k)
    return begriffe[:8]


def hole(name: str, kategorie: str = "") -> dict:
    term = _aufraeumen(name)
    if not term:
        return {"name": name, "confidence": "none", "reason": "leerer Name"}

    bewertet: list[tuple[float, dict, str]] = []
    for begriff in _suchbegriffe(term):
        try:
            treffer = _suchen(begriff)
        except Exception as e:  # Netz, Rate-Limit
            if not bewertet:
                return {"name": name, "confidence": "none",
                        "reason": f"Suche: {type(e).__name__}"}
            break
        for t in treffer:
            bewertet.append((_bewerten(begriff, t, kategorie, term), t, begriff))
        # Ein klarer Treffer auf den eigenen Namen beendet die Suche.
        if bewertet and max(b[0] for b in bewertet) >= 0.7 and begriff == _suchbegriffe(term)[0]:
            break

    if not bewertet:
        return {"name": name, "confidence": "none", "reason": "kein Treffer"}
    bewertet.sort(key=lambda p: -p[0])
    beste_note, bester, bester_begriff = bewertet[0]
    if beste_note < 0.35:
        return {
            "name": name,
            "confidence": "none",
            "reason": "kein brauchbarer Treffer",
            "kandidat": bester.get("foodName"),
            "score": beste_note,
        }
    try:
        werte = _werte(int(bester["id"]))
    except Exception as e:
        return {"name": name, "confidence": "none", "reason": f"Details: {type(e).__name__}"}
    if not werte:
        return {"name": name, "confidence": "none", "reason": "keine Nährwerte hinterlegt"}

    return {
        "name": name,
        "search_term": bester_begriff,
        "matched_name": werte.get("source_name"),
        "matched_id": werte.get("source_id"),
        "source_url": werte.get("source_url"),
        "score": beste_note,
        "confidence": "verified" if beste_note >= 0.7 else "estimated",
        **{k: werte.get(k) for k in
           ("kcal_100g", "protein_100g", "carbs_100g", "fat_100g",
            "fiber_100g", "sugar_100g", "sodium_mg_100g",
            "specific_gravity", "matrix_unit")},
    }


def katalog() -> list[tuple[str, str]]:
    """(Name, Kategorie) aus dem Katalog, häufigste zuerst."""
    sql = (
        "select i.name, coalesce(i.category, chr(45)), count(*) as n "
        "from recipe_ingredients ri join ingredients i on i.id = ri.ingredient_id "
        "where i.household_id is null group by i.name, i.category order by n desc"
    )
    try:
        roh = subprocess.run(
            ["docker", "exec", "sprossa-test-db", "psql", "-U", "sprossa",
             "-d", "sprossa_test", "-tAc", sql],
            capture_output=True, text=True, check=True,
        ).stdout
    except subprocess.CalledProcessError as e:
        sys.exit(f"Datenbank nicht lesbar: {e.stderr[:200]}")
    zeilen: list[tuple[str, str]] = []
    for z in roh.strip().split("\n"):
        if not z:
            continue
        teile = z.split("|")
        zeilen.append((teile[0], teile[1] if len(teile) > 1 else ""))
    if not zeilen:
        sys.exit("Kein Katalog gefunden.")
    return zeilen


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--limit", type=int, default=0, help="nur die N häufigsten Zutaten")
    p.add_argument("--nur-neue", action="store_true", help="bereits geholte überspringen")
    p.add_argument("--pause", type=float, default=0.15, help="Pause je Zutat (Rate-Limit)")
    args = p.parse_args()

    vorhanden: dict[str, dict] = {}
    if os.path.exists(AUSGABE):
        with open(AUSGABE) as f:
            inhalt = json.load(f)
        liste = inhalt.get("zutaten") if isinstance(inhalt, dict) else inhalt
        vorhanden = {d["name"]: d for d in (liste or []) if isinstance(d, dict) and d.get("name")}

    namen = katalog()
    if args.nur_neue:
        namen = [n for n in namen if vorhanden.get(n[0], {}).get("confidence") in (None, "none")]
    if args.limit:
        namen = namen[: args.limit]

    print(f"{len(namen)} Zutaten werden abgefragt …")
    ergebnis = dict(vorhanden)
    for i, (name, kategorie) in enumerate(namen, 1):
        daten = hole(name, kategorie)
        ergebnis[name] = daten
        zeichen = {"verified": "✓", "estimated": "~", "none": "·"}[daten["confidence"]]
        print(f"{i:3d}/{len(namen)} {zeichen} {name[:34]:<34} -> {str(daten.get('matched_name'))[:40]}")
        time.sleep(args.pause)
        if i % 25 == 0:
            _schreiben(ergebnis)

    _schreiben(ergebnis)
    werte = list(ergebnis.values())
    sicher = sum(1 for d in werte if d.get("confidence") == "verified")
    geschaetzt = sum(1 for d in werte if d.get("confidence") == "estimated")
    ohne = sum(1 for d in werte if d.get("confidence") == "none")
    print(f"\n{len(werte)} Zutaten: {sicher} belegt, {geschaetzt} geschätzt, {ohne} ohne Daten")
    print(f"Datei: {AUSGABE}")


def _schreiben(daten: dict[str, dict]) -> None:
    os.makedirs(os.path.dirname(AUSGABE), exist_ok=True)
    mit_stand = {"geholt_am": time.strftime("%Y-%m-%dT%H:%M:%S"),
                 "quelle": "Schweizer Nährwertdatenbank (BLV), FoodCASE",
                 "zutaten": sorted(daten.values(), key=lambda d: str(d.get("name")))}
    with open(AUSGABE, "w") as f:
        json.dump(mit_stand, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
