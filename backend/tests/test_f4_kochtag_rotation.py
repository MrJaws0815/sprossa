"""F4 – Kochtag-Rotation darf nicht an der UUID-Reihenfolge haengen.

Nutzerbefund 23.12.: Von 23 Favoriten kamen nur 4 in den Plan, „Kraut-Kartoffel-
Pfanne" und „Tomaten-Zucchini-Pasta" nie — auch nicht, als sie die einzigen
Favoriten waren. Ursache war nicht der Monatsfilter, sondern die Kochtag-Auswahl:
`_select_cook_once_for_week` loeste Gleichstand nach `str(id)` auf und kuerzte
danach auf die 2k kleinsten UUIDs. Damit kamen pro Woche immer dieselben vier
Rezepte in die Verlosung, alle anderen nie.
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta

from app.services.plan_generator import _select_cook_once_for_week


def _pool(n: int) -> list:
    # Bewusst in einer Reihenfolge, die NICHT der Sortierung nach str(id)
    # entspricht: die ersten Eintraege haben die groessten UUIDs.
    ids = [uuid.UUID(int=1000 + i) for i in range(n)]
    return list(reversed(ids))


def test_kochtage_rotieren_ueber_den_ganzen_vorrat() -> None:
    pool = _pool(31)
    verwendet: set = set()
    einsaetze: dict = {}
    start = date(2027, 1, 4)
    gewaehlt: list = []
    for woche in range(1, 6):
        ids = _select_cook_once_for_week(
            pool,
            woche,
            start + timedelta(weeks=woche - 1),
            2,
            schon_verwendet=verwendet,
            einsaetze=einsaetze,
        )
        gewaehlt.extend(ids)
        for rid in ids:
            verwendet.add(rid)
            einsaetze[rid] = einsaetze.get(rid, 0) + 1

    # 5 Wochen x 2 Plaetze = 10 Ziehungen. Vor dem Fix waren es genau 4
    # verschiedene Rezepte (die vier kleinsten UUIDs), jetzt muss der Vorrat
    # genutzt werden.
    assert len(set(gewaehlt)) == 10, f"nur {len(set(gewaehlt))} verschiedene Kochtage"


def test_seltenste_bleiben_bevorzugt() -> None:
    """Die Korrektur darf die Regel „am seltensten zuerst" nicht aushebeln."""
    pool = _pool(12)
    einsaetze = {pool[0]: 3, pool[1]: 3}
    ids = _select_cook_once_for_week(
        pool, 1, date(2027, 1, 4), 2, schon_verwendet=set(), einsaetze=einsaetze
    )
    assert pool[0] not in ids and pool[1] not in ids, "bereits dreimal genutzte bevorzugt"
