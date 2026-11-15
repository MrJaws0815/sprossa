#!/usr/bin/env python3
"""B7/U3(b): Dubletten in grocery_lists bereinigen.

Befund-Korrektur zum Review: "KW 44 x4" sind nicht vier Dubletten, sondern
vier Listen aus DREI verschiedenen Monatsplaenen. Dieselbe KW in
verschiedenen Plaenen ist legitim und muss bleiben.

Echte Dublette = gleicher Schluessel
    (household_id, monthly_plan_id, week_number, is_master_list)
Dort bleibt die NEUESTE Liste (max generated_at, Tiebreak: id) stehen,
aeltere werden samt Items geloescht.

NULL-Wochen (week_number IS NULL) sind Monatslisten (is_master_list=true)
und werden NICHT angefasst.

Aufruf:
    python scripts/cleanup_grocery_duplicates.py --dry-run
    python scripts/cleanup_grocery_duplicates.py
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


def db_url() -> str:
    return (
        os.getenv("MM_DATABASE_URL_SYNC")
        or os.getenv("DATABASE_URL")
        or "postgresql://sprossa:sprossa@127.0.0.1:5433/sprossa_test"
    )


DUPLICATE_GROUPS_SQL = """
SELECT household_id, monthly_plan_id, week_number, is_master_list,
       count(*) AS n
FROM grocery_lists
WHERE week_number IS NOT NULL          -- Monatslisten (NULL) sind legitim
GROUP BY 1,2,3,4
HAVING count(*) > 1
ORDER BY week_number, n DESC
"""

GROUP_ROWS_SQL = """
SELECT id, generated_at
FROM grocery_lists
WHERE household_id = %s
  AND monthly_plan_id IS NOT DISTINCT FROM %s
  AND week_number = %s
  AND is_master_list = %s
ORDER BY generated_at DESC, id DESC
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    conn = psycopg2.connect(db_url())
    conn.autocommit = False
    deleted_lists = deleted_items = kept = 0

    try:
        with conn.cursor() as cur:
            cur.execute(DUPLICATE_GROUPS_SQL)
            groups = cur.fetchall()

            if not groups:
                print("Keine Dubletten gefunden.")
                conn.rollback()
                return 0

            for household_id, plan_id, week_number, is_master, n in groups:
                cur.execute(GROUP_ROWS_SQL, (household_id, plan_id, week_number, is_master))
                rows = cur.fetchall()
                if len(rows) < 2:
                    continue
                keep_id = rows[0][0]
                drop_ids = [r[0] for r in rows[1:]]
                kept += 1
                print(
                    f"[{'dry' if args.dry_run else 'fix'}] KW {week_number} "
                    f"(plan {str(plan_id)[:8]}, master={is_master}): "
                    f"behalte {str(keep_id)[:8]}, loesche {len(drop_ids)}"
                )
                if args.dry_run:
                    deleted_lists += len(drop_ids)
                    continue

                cur.execute(
                    "DELETE FROM grocery_items WHERE grocery_list_id = ANY(%s::uuid[])",
                    ([str(i) for i in drop_ids],),
                )
                deleted_items += cur.rowcount
                cur.execute(
                    "DELETE FROM grocery_lists WHERE id = ANY(%s::uuid[])",
                    ([str(i) for i in drop_ids],),
                )
                deleted_lists += cur.rowcount

        if args.dry_run:
            conn.rollback()
            print(f"\nDry-Run: {deleted_lists} Listen wuerden geloescht, {kept} Gruppen behalten.")
        else:
            conn.commit()
            print(
                f"\nFertig: {deleted_lists} Listen und {deleted_items} Items geloescht, "
                f"{kept} Gruppen behalten."
            )
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
