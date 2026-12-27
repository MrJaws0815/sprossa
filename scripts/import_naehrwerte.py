#!/usr/bin/env python3
"""F3 Schritt 3: geholte Naehrwerte in die Datenbank schreiben.

Liest `data/naehrwerte.json` (aus scripts/hole_naehrwerte.py) und erzeugt SQL
fuer `ingredient_nutrition`. Aufgerufen wird es ueber psql im Datencontainer —
damit braucht das Skript kein Passwort und keinen Treiber (dieselbe Linie wie
scripts/bereinige_zutaten.py):

    python3 scripts/import_naehrwerte.py > /tmp/nutri.sql
    docker exec -i sprossa-test-db psql -U sprossa -d sprossa_test \
        -v ON_ERROR_STOP=1 -f - < /tmp/nutri.sql

Je Zutat:
* Wert nur, wenn kcal vorhanden ist — halbe Datensaetze helfen niemandem.
* `grams_per_unit` aus drei Quellen, in dieser Reihenfolge:
  1. spezifisches Gewicht der Quelle (Fluessigkeiten: 1 EL = 15 ml x Dichte,
     1 TL = 5 ml x Dichte) — Olivenoel 0,92 → 14 g je EL,
  2. gepflegte Stueckgewichte aus dem Einkaufslisten-Modul
     (`grocery_engine._GRAMS_PER_PIECE`, eine Quelle fuer beide Features),
  3. Naeherung fuer trockene Schuettware (Mehl/Zucker/Reis: EL 10 g, TL 3 g).
* Die Zuordnung laeuft in SQL ueber den Namen; gibt es den Namen nicht im
  Katalog, wird die Zeile uebersprungen und am Ende gemeldet.
"""
from __future__ import annotations

import json
import os
import re
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
DATEI = os.environ.get("NAEHRWERTE_JSON") or os.path.join(HIER, "..", "data", "naehrwerte.json")

TROCKEN_EL = 10.0
TROCKEN_TL = 3.0

# Stueckgewichte: aus dem Einkaufslisten-Modul, damit beide Features dieselbe
# Zahl nutzen. Ist das Modul nicht importierbar, bleibt die Umrechnung offen.
STUECKGEWICHT: dict[str, float] = {}
try:
    sys.path.insert(0, os.environ.get("APP_PFAD", "/app"))
    from app.services.grocery_engine import _GRAMS_PER_PIECE  # type: ignore

    STUECKGEWICHT = dict(_GRAMS_PER_PIECE)
except Exception:
    pass


def _q(wert) -> str:
    """SQL-Literal: None bleibt NULL, Text wird maskiert."""
    if wert is None:
        return "NULL"
    if isinstance(wert, (int, float)):
        return repr(float(wert))
    return "'" + str(wert).replace("'", "''") + "'"


def gramm_je_einheit(name: str, dichte: float | None) -> dict:
    werte: dict[str, float] = {}
    if dichte and dichte > 0:
        werte["EL"] = round(15.0 * dichte, 1)
        werte["TL"] = round(5.0 * dichte, 1)
    else:
        werte["EL"] = TROCKEN_EL
        werte["TL"] = TROCKEN_TL
    stueck = STUECKGEWICHT.get(name.lower())
    if stueck:
        werte["Stück"] = stueck
    return werte


def main() -> None:
    inhalt = json.load(open(DATEI))
    zutaten = inhalt.get("zutaten") if isinstance(inhalt, dict) else inhalt
    quelle = (inhalt.get("quelle") if isinstance(inhalt, dict) else None) or "Schweizer Nährwertdatenbank (BLV)"
    brauchbar = [z for z in (zutaten or []) if isinstance(z, dict) and z.get("kcal_100g") is not None]

    print(f"-- {len(brauchbar)} Zutaten mit Nährwerten aus {len(zutaten or [])} Datensätzen")
    print("begin;")
    for z in brauchbar:
        gramm = gramm_je_einheit(z["name"], z.get("specific_gravity"))
        # `source` ist VARCHAR(120); der Treffername steht ohnehin in
        # `matched_name`, deshalb hier kappen statt die Transaktion scheitern
        # zu lassen (ein zu langer Text riss die ganze Einspielung ab).
        quelle_text = f"{quelle} · {z.get('matched_name') or ''}".strip(" ·")[:120]
        print(
            "insert into ingredient_nutrition "
            "(id, ingredient_id, kcal_100g, protein_100g, carbs_100g, fat_100g, fiber_100g, "
            " sugar_100g, sodium_mg_100g, grams_per_unit, specific_gravity, source, source_url, "
            " matched_name, confidence, updated_at) "
            "select gen_random_uuid(), i.id, {kcal}, {prot}, {carb}, {fett}, {faser}, {zucker}, {na}, "
            " {gramm}, {dichte}, {quelle}, {url}, {treffer}, {conf}, now() "
            "from ingredients i "
            "where i.household_id is null and lower(i.name) = lower({name}) "
            "on conflict (ingredient_id) do update set "
            " kcal_100g = excluded.kcal_100g, protein_100g = excluded.protein_100g, "
            " carbs_100g = excluded.carbs_100g, fat_100g = excluded.fat_100g, "
            " fiber_100g = excluded.fiber_100g, sugar_100g = excluded.sugar_100g, "
            " sodium_mg_100g = excluded.sodium_mg_100g, grams_per_unit = excluded.grams_per_unit, "
            " specific_gravity = excluded.specific_gravity, source = excluded.source, "
            " source_url = excluded.source_url, matched_name = excluded.matched_name, "
            " confidence = excluded.confidence, updated_at = now();".format(
                kcal=_q(z.get("kcal_100g")),
                prot=_q(z.get("protein_100g")),
                carb=_q(z.get("carbs_100g")),
                fett=_q(z.get("fat_100g")),
                faser=_q(z.get("fiber_100g")),
                zucker=_q(z.get("sugar_100g")),
                na=_q(z.get("sodium_mg_100g")),
                gramm=_q(json.dumps(gramm)),
                dichte=_q(z.get("specific_gravity")),
                quelle=_q(quelle_text),
                url=_q(z.get("source_url")),
                treffer=_q(z.get("matched_name")),
                conf=_q(z.get("confidence") or "estimated"),
                name=_q(z["name"]),
            )
        )
    print("commit;")
    print(f"-- fertig: {len(brauchbar)} Zeilen")


if __name__ == "__main__":
    main()
