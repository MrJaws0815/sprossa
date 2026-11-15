#!/usr/bin/env python3
"""B7/U1: Drei falsch getaggte Rezepte von 'side' auf 'main' heben.

Befund aus dem Katalog-Audit: Diese Gerichte sind vollwertige Hauptgerichte,
wurden aber als Beilage gefuehrt. Der Generator filtert hart auf
recipe_role='main' – solange sie 'side' sind, fehlen sie im Plan.

Idempotent: bereits auf 'main' gesetzte Rezepte werden uebersprungen.
Aufruf:
    python scripts/fix_side_role_u1.py --dry-run
    python scripts/fix_side_role_u1.py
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


# Exakte Titel (Tippfehler im Katalog: "Allerei" statt "Allerlei")
TO_MAIN: tuple[str, ...] = (
    "Filetto di Maiale al Latte – Schweinefilet in Milchsauce",
    "Kartoffelgratin mit Knoblauch und Thymian",
    "Leipziger Allerei – buntes Gemüsegericht",
)


def db_url() -> str:
    return (
        os.getenv("MM_DATABASE_URL_SYNC")
        or os.getenv("DATABASE_URL")
        or "postgresql://sprossa:sprossa@127.0.0.1:5433/sprossa_test"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    conn = psycopg2.connect(db_url())
    conn.autocommit = False
    changed = skipped = missing = 0

    try:
        with conn.cursor() as cur:
            for title in TO_MAIN:
                cur.execute("SELECT id, recipe_role FROM recipes WHERE title = %s", (title,))
                rows = cur.fetchall()
                if not rows:
                    print(f"[warn] nicht gefunden: {title}")
                    missing += 1
                    continue
                for rid, role in rows:
                    if role == "main":
                        print(f"[skip] schon main: {title}")
                        skipped += 1
                        continue
                    print(f"[{'dry' if args.dry_run else 'fix'}] {role} -> main: {title} ({rid})")
                    if not args.dry_run:
                        cur.execute(
                            "UPDATE recipes SET recipe_role = 'main' WHERE id = %s", (rid,)
                        )
                    changed += 1

        if args.dry_run:
            conn.rollback()
            print(f"\nDry-Run: {changed} Rezepte wuerden auf main gesetzt, {skipped} uebersprungen, {missing} fehlen.")
        else:
            conn.commit()
            print(f"\nFertig: {changed} Rezepte auf main, {skipped} uebersprungen, {missing} fehlen.")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
