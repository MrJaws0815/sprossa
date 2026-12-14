#!/usr/bin/env python3
"""SPR-001: E-Mail-Adressen aus households.dietary_profile->disliked_ingredients
entfernen (Altbestand aus Chrome-Autofill).

Aufruf:
    python scripts/clean_dislikes_emails.py --dry-run      # nur zaehlen
    python scripts/clean_dislikes_emails.py                # anwenden

Gibt immer die Zeilenzahl aus - auch im Dry-Run.
"""
from __future__ import annotations

import argparse
import os
import re
import sys

try:
    import psycopg2
except ImportError:  # pragma: no cover
    print("psycopg2 fehlt – im Backend-venv ausfuehren.", file=sys.stderr)
    raise SystemExit(2)

EMAIL_RE = re.compile(r"[^,\s]+@[^,\s]+")
URL_RE = re.compile(r"(https?://|www\.)[^\s,]+", re.IGNORECASE)


def db_url() -> str:
    return (
        os.getenv("MM_DATABASE_URL_SYNC")
        or os.getenv("DATABASE_URL")
        or "postgresql://sprossa:sprossa@127.0.0.1:5433/sprossa_test"
    )


def clean(value: str | None) -> str:
    if not value:
        return ""
    tokens = [t.strip() for t in str(value).split(",")]
    kept = [
        t for t in tokens
        if t and not EMAIL_RE.search(t) and not URL_RE.search(t)
    ]
    return ", ".join(kept)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--database-url", default=None)
    args = parser.parse_args()

    conn = psycopg2.connect(args.database_url or db_url())
    conn.autocommit = False
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, name,
                       dietary_profile->>'disliked_ingredients' AS dislikes
                FROM households
                WHERE dietary_profile->>'disliked_ingredients' ~ '[@]|://|www\\.'
            """)
            rows = cur.fetchall()
            print(f"Betroffene Haushalte: {len(rows)}")
            for hid, name, dislikes in rows:
                fixed = clean(dislikes)
                print(f"  {name}: {dislikes!r} -> {fixed!r}")
                if not args.dry_run:
                    cur.execute(
                        """UPDATE households
                           SET dietary_profile = jsonb_set(
                                 dietary_profile,
                                 '{disliked_ingredients}',
                                 to_jsonb(%s::text)
                               )
                           WHERE id = %s""",
                        (fixed, hid),
                    )
        if args.dry_run:
            conn.rollback()
            print(f"\nDRY-RUN: {len(rows)} Zeilen wuerden bereinigt (nichts geschrieben).")
        else:
            conn.commit()
            print(f"\nOK: {len(rows)} Zeilen bereinigt.")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
