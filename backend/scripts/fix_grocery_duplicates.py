"""Bestehende Einkaufslisten von Einheiten-Dubletten befreien (Einmal-Skript).

Hintergrund: Bis 01.12.2026 gruppierte die Aggregation nur bei exakt gleicher
Einheit. Dadurch standen Posten doppelt in Listen, die vor dem Fix erzeugt
wurden ("Karotten 800 g" + "Karotten 2 Stück", "Rinderbrühe 1,68 l" + "350 ml").

Das Skript fasst pro Liste alle Zeilen derselben Zutatengruppe zusammen:
kg->g, l->ml, EL->TL werden umgerechnet und summiert; nicht umrechenbare
Kombinationen landen als "g + 2 Stück" in einer Zeile. Häkchen bleiben
erhalten, wenn eine der Zeilen schon abgehakt war.

Aufruf (im Backend-Container, Trockenlauf ist Standard):

    docker exec sprossa-backend-1 python /app/scripts/fix_grocery_duplicates.py
    docker exec sprossa-backend-1 python /app/scripts/fix_grocery_duplicates.py --apply
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from collections import defaultdict

# Im Container liegt der Code unter /app (wie scripts/regen.py).
sys.path.insert(0, "/app")

from sqlalchemy import delete, select
from sqlalchemy.orm import selectinload

from app.core.database import async_session_factory, engine
from app.models.database import GroceryItem, GroceryList, Ingredient
from app.services.grocery_engine import (
    _format_part,
    _group_key,
    _is_plain_water,
    _unit_info,
    round_to_purchasable,
    _UNIT_PRIORITY,
)


async def main(apply: bool) -> None:
    geaendert = 0
    entfernt = 0

    async with async_session_factory() as db:
        listen = (await db.execute(select(GroceryList))).scalars().all()
        for liste in listen:
            items = (
                await db.execute(
                    select(GroceryItem)
                    .where(GroceryItem.grocery_list_id == liste.id)
                    .options(selectinload(GroceryItem.ingredient))
                )
            ).scalars().all()

            gruppen: dict[str, list[GroceryItem]] = defaultdict(list)
            for item in items:
                name = item.ingredient.name if item.ingredient else ""
                # Wasser gehört nicht auf die Einkaufsliste (Altbestand).
                if _is_plain_water(name):
                    print(f"[{liste.id}] Wasser-Zeile entfernen: {item.quantity_total} {item.unit}")
                    entfernt += 1
                    if apply:
                        await db.execute(delete(GroceryItem).where(GroceryItem.id == item.id))
                    continue
                gruppen[_group_key(name, item.category_override or "")].append(item)

            for gkey, zeilen in gruppen.items():
                if len(zeilen) < 2:
                    continue
                # Innerhalb einer Einheiten-Familie zusammenrechnen
                pro_familie: dict[str, tuple[float, str]] = {}
                for z in zeilen:
                    familie, faktor, kanonisch = _unit_info(z.unit)
                    menge, _ = pro_familie.get(familie, (0.0, kanonisch))
                    pro_familie[familie] = (menge + float(z.quantity_total or 0) * faktor, kanonisch)

                sortiert = sorted(
                    pro_familie.items(),
                    key=lambda kv: (_UNIT_PRIORITY.get(kv[0], 5), -kv[1][0]),
                )
                (_, (haupt_menge, haupt_unit)), *rest = sortiert
                # Löffel: ab 3 TL in EL (wie in der Engine)
                if haupt_unit == "TL" and haupt_menge >= 3:
                    el = haupt_menge / 3
                    if abs(el - round(el * 2) / 2) < 1e-9:
                        haupt_menge, haupt_unit = round(el, 2), "EL"
                extras = [_format_part(m, u) for _, (m, u) in rest]
                neue_unit = " + ".join([haupt_unit] + [e for e in extras if e][:2])[:60]
                neue_menge = round_to_purchasable(haupt_menge, haupt_unit)

                haupt = zeilen[0]
                andere = zeilen[1:]
                print(
                    f"[{liste.id}] {haupt.ingredient.name if haupt.ingredient else gkey}: "
                    f"{' | '.join(f'{z.quantity_total} {z.unit}' for z in zeilen)}"
                    f"  ->  {neue_menge} {neue_unit}"
                )
                geaendert += 1
                entfernt += len(andere)
                if apply:
                    haupt.quantity_total = neue_menge
                    haupt.unit = neue_unit
                    if any(z.is_checked for z in zeilen):
                        haupt.is_checked = True
                    await db.execute(
                        delete(GroceryItem).where(
                            GroceryItem.id.in_([z.id for z in andere])
                        )
                    )

        if apply:
            await db.commit()

    print(
        f"\n{'Angewendet' if apply else 'Trockenlauf'}: {geaendert} Zeilen zusammengefasst, "
        f"{entfernt} Dubletten {'gelöscht' if apply else 'würden gelöscht'}."
    )
    if not apply:
        print("Zum Schreiben: --apply")
    await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Änderungen wirklich speichern")
    args = parser.parse_args()
    asyncio.run(main(args.apply))
    sys.exit(0)
