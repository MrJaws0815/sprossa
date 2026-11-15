#!/usr/bin/env python3
"""B7/U2: Englische Rezepttitel eindeutschen.

Befund aus dem UX-Review: Die B4-Query griff zu kurz, weil sie Titel mit
deutschem Zusatz in Klammern uebersah. Betroffen sind drei Rezepte.

Grenzfaelle werden bewusst NICHT angefasst (eingedeutschte Lehnwoerter bzw.
Eigennamen): "Baba Ghanoush – Auberginen-Dip", "Fattoush – Libanesischer
Brotsalat", "Fruehlings-Fattoush mit Radieschen und Minze", "Cobb Salad",
"Poke Bowl".

Aufruf:
    python scripts/fix_english_titles_u2.py --dry-run   # nur zeigen
    python scripts/fix_english_titles_u2.py             # anwenden

Nutzt MM_DATABASE_URL_SYNC aus der Umgebung (Testinstanz) und ist idempotent:
bereits umbenannte Titel werden uebersprungen.
"""
from __future__ import annotations

import argparse
import os
import sys

try:
    import psycopg2
except ImportError:  # pragma: no cover
    print("psycopg2 fehlt – im Backend-venv ausfuehren.", file=sys.stderr)
    raise SystemExit(2)


# Alte -> neue Titel (exakte Uebereinstimmung, kein LIKE)
RENAMES: dict[str, str] = {
    "Mashed Potatoes (cremig)": "Cremiger Kartoffelstampf",
    "Banana Pancakes (Fluffy)": "Fluffige Bananen-Pfannkuchen",
    "Clam Chowder (New England Style)": "Muschelsuppe nach Neuengland-Art",
}


def db_url() -> str:
    url = os.getenv("MM_DATABASE_URL_SYNC") or os.getenv("DATABASE_URL")
    if not url:
        # Fallback fuer die lokale Testinstanz
        url = "postgresql://sprossa:sprossa@127.0.0.1:5433/sprossa_test"
    return url


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    conn = psycopg2.connect(db_url())
    conn.autocommit = False
    changed = skipped = 0

    try:
        with conn.cursor() as cur:
            for old, new in RENAMES.items():
                cur.execute("SELECT id, title FROM recipes WHERE title = %s", (old,))
                rows = cur.fetchall()
                if not rows:
                    cur.execute("SELECT 1 FROM recipes WHERE title = %s", (new,))
                    if cur.fetchone():
                        print(f"[skip] schon umbenannt: {new}")
                        skipped += 1
                    else:
                        print(f"[warn] nicht gefunden: {old}")
                    continue

                # Kollision mit einem bereits existierenden Zielnamen?
                cur.execute("SELECT 1 FROM recipes WHERE title = %s", (new,))
                if cur.fetchone():
                    print(f"[warn] Zielname existiert bereits, uebersprungen: {new}")
                    skipped += 1
                    continue

                for rid, _ in rows:
                    print(f"[{'dry' if args.dry_run else 'fix'}] {old!r} -> {new!r} ({rid})")
                    if not args.dry_run:
                        cur.execute("UPDATE recipes SET title = %s WHERE id = %s", (new, rid))
                    changed += 1

        if args.dry_run:
            conn.rollback()
            print(f"\nDry-Run: {changed} Titel wuerden geaendert, {skipped} uebersprungen.")
        else:
            conn.commit()
            print(f"\nFertig: {changed} Titel geaendert, {skipped} uebersprungen.")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
