#!/usr/bin/env python3
"""REZ-011: Zutatenkatalog bereinigen.

Im Katalog stecken Freitexte als Zutaten — „Milch oder Sahne", „Saure Sahne
(optional)", „Curry-Roux-Block (japanisches Currypulver in Blockform,
alternativ 2 EL Schmand oder Sahne)". Sie verseuchen das Autocomplete aller
Rezepte: niemand tippt „oder".

Der Lauf zieht den Zusatz aus dem Namen in das Feld `note` und fuehrt Dubletten
zusammen:

    „Saure Sahne (optional)"        -> „Saure Sahne"        note „optional"
    „Blattsalat (z.B. Kopfsalat)"   -> „Blattsalat"         note „z. B. Kopfsalat"
    „Bratwurst oder Bockwurst"      -> „Bratwurst"          note „oder Bockwurst"
    „Dill, frisch oder getrocknet"  -> „Dill"               note „frisch oder getrocknet"

Beim Zusammenfuehren bleiben die Rezept-Verknuepfungen erhalten (die Zeilen der
Dublette werden auf die behaltene Zutat umgehaengt).

Die Abfragen laufen ueber `psql` im DB-Container — das Skript braucht damit
keine Zugangsdaten.

Aufruf:
    python3 scripts/bereinige_zutaten.py --dry-run     # nur Bericht
    python3 scripts/bereinige_zutaten.py --apply       # schreiben
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys

CONTAINER = "sprossa-test-db"
DB = ("-U", "sprossa", "-d", "sprossa_test")
TRENNER = "\x1f"

ZUSATZ_MUSTER = [
    # (…) mit optional / z. B. / oder / alternativ
    re.compile(
        r"^(?P<base>[^(]+?)\s*\((?P<note>[^()]*?(?:optional|z\.?\s?B\.|oder|alternativ)[^()]*)\)\s*$",
        re.I,
    ),
    # „X oder Y" ohne Klammern
    re.compile(r"^(?P<base>[^,]+?)\s+oder\s+(?P<note>.+)$", re.I),
    # „X, frisch oder getrocknet"
    re.compile(r"^(?P<base>[^,]+?),\s*(?P<note>(?:frisch|getrocknet|gehackt).*)$", re.I),
    # „X, Y (optional)"
    re.compile(r"^(?P<base>[^,]+?),\s*(?P<note>[^,]*optional.*)$", re.I),
]


# „Braune oder grüne Linsen (getrocknet)" — hier ist „Braune" allein kein
# Name, das Nomen steckt in der Alternative.
ADJEKTIV_ODER = re.compile(
    r"^(?P<adj>Braune|Grüne|Rote|Weiße|Frische|Kleine|Große|Gekochte|Getrocknete)"
    r"\s+oder\s+(?P<rest>[a-zäöüß]+)\s+(?P<nomen>[^()]+?)(?:\s*\((?P<extra>[^()]*)\))?$",
    re.I,
)


def zerlege(name: str) -> tuple[str, str | None]:
    """Trennt Zusatz vom Namen. Gibt (Basisname, Notiz) zurueck."""
    roh = name.strip()

    m = ADJEKTIV_ODER.match(roh)
    if m:
        base = f"{m.group('adj')} {m.group('nomen')}".strip()
        note = ", ".join(
            t for t in (m.group("rest"), m.group("extra")) if t
        )
        return base, note or None

    for muster in ZUSATZ_MUSTER:
        m = muster.match(roh)
        if not m:
            continue
        base = m.group("base").strip(" ,;-")
        note = re.sub(r"\s+", " ", m.group("note")).strip(" ,;-")
        if base and len(base) >= 2:
            if note.lower().replace(" ", "") == "z.b.":
                note = "z. B."
            # „Brioche-Toastbrot (oder Challah)" -> note „Challah"
            note = re.sub(r"^(oder|alternativ|statt)\s+", "", note, flags=re.I)
            return base, note or None
    return roh, None


def sql(abfrage: str, lesen: bool = True):
    """Fuehrt SQL im DB-Container aus. Lesend: Liste von Zeilen (Tupel)."""
    cmd = ["docker", "exec", CONTAINER, "psql", *DB, "-tA", "-F", TRENNER, "-c", abfrage]
    ergebnis = subprocess.run(cmd, capture_output=True, text=True)
    if ergebnis.returncode != 0:
        raise RuntimeError(ergebnis.stderr.strip()[:300])
    if not lesen:
        return []
    # psql laesst ein abschliessendes leeres Feld weg („id|name|"), daher
    # auf die erwartete Spaltenzahl auffuellen.
    zeilen = []
    for roh in ergebnis.stdout.strip().splitlines():
        if not roh:
            continue
        teile = roh.split(TRENNER)
        zeilen.append(tuple(teile + [""] * (3 - len(teile))))
    return zeilen


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not (args.apply or args.dry_run):
        print("Bitte --dry-run oder --apply angeben.")
        return 2

    zeilen = sql(
        "SELECT id, name, coalesce(note, '') FROM ingredients "
        "WHERE household_id IS NULL ORDER BY name"
    )
    plan: list[tuple[str, str, str, str]] = []
    for id_, name, note in zeilen:
        base, neuer_note = zerlege(name)
        if base == name and not neuer_note:
            continue
        plan.append((id_, name, base, neuer_note or note))

    print(f"Katalogzutaten: {len(zeilen)}")
    print(f"Zu bereinigen:  {len(plan)}")
    for id_, alt, neu, note in plan[:20]:
        print(f"  {alt!r} -> {neu!r}" + (f"   note={note!r}" if note else ""))
    if len(plan) > 20:
        print(f"  … und {len(plan) - 20} weitere")

    vorhanden = {n.lower(): i for i, n, _ in zeilen}
    umhaengen: list[tuple[str, str]] = []
    loeschen: list[str] = []
    umbenennen: list[tuple[str, str, str]] = []

    for id_, alt, neu, note in plan:
        ziel = vorhanden.get(neu.lower())
        if ziel is not None and ziel != id_:
            umhaengen.append((id_, ziel))
            loeschen.append(id_)
        else:
            vorhanden[neu.lower()] = id_
            umbenennen.append((id_, neu, note))

    print(f"Umbenennen: {len(umbenennen)}  Dubletten zusammenfuehren: {len(umhaengen)}")
    if not args.apply:
        print("\n(dry-run: nichts geschrieben)")
        return 0

    # Ketten aufloesen (A -> B, B -> C): jede Quelle zeigt am Ende auf die
    # behaltene Zutat, nie auf eine, die selbst geloescht wird.
    kette = dict(umhaengen)
    endziel: dict[str, str] = {}
    for quelle in kette:
        ziel = kette[quelle]
        gesehen = {quelle}
        while ziel in kette and ziel not in gesehen:
            gesehen.add(ziel)
            ziel = kette[ziel]
        endziel[quelle] = ziel

    # Alles in einer Transaktion, damit ein Fehler nichts halb hinterlaesst.
    befehle = ["BEGIN;"]
    for quelle, ziel in endziel.items():
        befehle.append(
            f"UPDATE recipe_ingredients SET ingredient_id = '{ziel}' "
            f"WHERE ingredient_id = '{quelle}';"
        )
    for quelle, ziel in endziel.items():
        # Einkaufslisten- und Vorratszeilen zeigen ebenfalls auf die Zutat.
        # Umhaengen, wo der Zielartikel in derselben Liste noch fehlt; sonst die
        # Zeile entfernen (die Liste wird ohnehin neu generiert).
        befehle.append(
            f"UPDATE grocery_items SET ingredient_id = '{ziel}' "
            f"WHERE ingredient_id = '{quelle}' AND NOT EXISTS ("
            f"SELECT 1 FROM grocery_items g2 WHERE g2.grocery_list_id = grocery_items.grocery_list_id "
            f"AND g2.ingredient_id = '{ziel}');"
        )
        befehle.append(
            f"DELETE FROM grocery_items WHERE ingredient_id = '{quelle}';"
        )
    for id_ in loeschen:
        befehle.append(
            f"DELETE FROM ingredients WHERE id = '{id_}' AND household_id IS NULL;"
        )
    for id_, neu, note in umbenennen:
        name_sql = neu.replace("'", "''")
        note_sql = (note or "").replace("'", "''")
        befehle.append(
            f"UPDATE ingredients SET name = '{name_sql}', note = '{note_sql}' WHERE id = '{id_}';"
        )
    befehle.append("COMMIT;")
    sql(" ".join(befehle), lesen=False)
    print("\nGeschrieben.")

    rest = sql(
        "SELECT count(*) FROM ingredients WHERE household_id IS NULL AND "
        "(name ~* ' oder ' OR name ~* 'optional' OR name ~* 'z\\. ?B\\.')"
    )
    print(f"Verbleibende Freitext-Zutaten: {rest[0][0] if rest else '?'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())