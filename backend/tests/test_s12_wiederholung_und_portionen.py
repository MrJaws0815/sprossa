#!/usr/bin/env python3
"""Regressionstests zu den Befunden vom 01.12.2026.

1. Kochtag-Wiederholung: Ein kleiner Cook-Once-Vorrat darf nicht dazu führen,
   dass in jeder Woche dieselben Gerichte an denselben Tagen stehen
   (Befund: "Bunter Wuerstchen-Eintopf" jeden Mi+Do im Dezember).
2. Portions-Faktor: Der Regler im Profil muss serverseitig gespeichert werden
   und in die Portionsberechnung eingehen (Befund: sprang nach "Speichern"
   zurueck).

Beide Teile laufen ohne laufende API:
    ../venv/bin/python -m pytest tests/test_s12_wiederholung_und_portionen.py -v
"""
from __future__ import annotations

from datetime import date
from uuid import UUID

import pytest

from app.services.plan_generator import (
    _select_cook_once_for_week,
    calculate_total_portions,
)


# ── 1) Kochtage rotieren auch bei kleinem Vorrat ───────────────────────────

def _wochen() -> list[tuple[int, date]]:
    return [
        (49, date(2026, 11, 30)),
        (50, date(2026, 12, 7)),
        (51, date(2026, 12, 14)),
        (52, date(2026, 12, 21)),
        (53, date(2026, 12, 28)),
    ]


@pytest.mark.parametrize("vorrat", [6, 4, 3, 2])
def test_kochtage_wiederholen_sich_nicht_jede_woche(vorrat: int) -> None:
    ids = [UUID(int=1000 + i) for i in range(vorrat)]
    verwendet: set[UUID] = set()
    einsaetze: dict[UUID, int] = {}
    pro_rezept: dict[UUID, int] = {}

    for week_number, start in _wochen():
        gewaehlt = _select_cook_once_for_week(
            ids, week_number, start, 2,
            schon_verwendet=verwendet, einsaetze=einsaetze,
        )
        # Innerhalb einer Woche nie dasselbe Gericht zweimal.
        assert len(set(gewaehlt)) == len(gewaehlt)
        for rid in gewaehlt:
            verwendet.add(rid)
            einsaetze[rid] = einsaetze.get(rid, 0) + 1
            pro_rezept[rid] = pro_rezept.get(rid, 0) + 1
        # Nie mehr Paare als der Vorrat hergibt.
        assert 1 <= len(gewaehlt) <= min(2, vorrat)

    # Mit mindestens drei Gerichten im Vorrat darf keines in allen Wochen
    # auftauchen (Vorher: zwei Gerichte in 5 von 5 Wochen).
    if vorrat >= 3:
        maximum = max(pro_rezept.values())
        assert maximum <= len(_wochen()) - 1, pro_rezept


def test_grosser_vorrat_wird_voll_ausgeschoepft() -> None:
    ids = [UUID(int=2000 + i) for i in range(20)]
    verwendet: set[UUID] = set()
    einsaetze: dict[UUID, int] = {}
    alle: list[UUID] = []
    for week_number, start in _wochen():
        gewaehlt = _select_cook_once_for_week(
            ids, week_number, start, 2,
            schon_verwendet=verwendet, einsaetze=einsaetze,
        )
        assert len(gewaehlt) == 2
        alle.extend(gewaehlt)
        for rid in gewaehlt:
            verwendet.add(rid)
            einsaetze[rid] = einsaetze.get(rid, 0) + 1
    # 10 Paare aus 20 Rezepten: jedes genau einmal.
    assert len(set(alle)) == len(alle) == 10


# ── 2) Portions-Faktor zaehlt in der Portionsberechnung ────────────────────

def test_gespeicherter_portion_factor_geht_in_die_summe_ein() -> None:
    members = [
        {"age": 40, "dietary_goals": {"portion_factor": 1.5}},
        {"age": 10, "dietary_goals": {}},
        {"age": 12, "dietary_goals": {"portion_factor": 0.4}},
    ]
    # 1.5 + (8-12 Jahre => 0.7) + 0.4
    assert calculate_total_portions(members) == pytest.approx(2.6)


def test_ohne_eintrag_gilt_die_altersschaetzung() -> None:
    assert calculate_total_portions([{"age": 3}]) == pytest.approx(0.3)
    assert calculate_total_portions([{"age": 8}]) == pytest.approx(0.7)
    assert calculate_total_portions([{"age": None}]) == pytest.approx(1.0)


def test_kleiner_vorrat_erzwingt_keine_zwei_paare_pro_woche() -> None:
    """S-13: Bei vier Kochtag-Rezepten und fünf Wochen ist ein Paar pro Woche
    richtig - zwei Paare wuerden dasselbe Gericht zweimal pro Woche zeigen."""
    ids = [UUID(int=3000 + i) for i in range(4)]
    verwendet: set[UUID] = set()
    einsaetze: dict[UUID, int] = {}
    pro_rezept: dict[UUID, int] = {}
    for week_number, start in _wochen():
        gewaehlt = _select_cook_once_for_week(
            ids, week_number, start, 1,
            schon_verwendet=verwendet, einsaetze=einsaetze,
        )
        assert len(gewaehlt) == 1
        if len(verwendet) < len(ids):
            assert gewaehlt[0] not in verwendet, "unbenutzte zuerst"
        for rid in gewaehlt:
            verwendet.add(rid)
            einsaetze[rid] = einsaetze.get(rid, 0) + 1
            pro_rezept[rid] = pro_rezept.get(rid, 0) + 1
    # 5 Wochen, 4 Gerichte: hoechstens zwei Einsaetze je Gericht.
    assert max(pro_rezept.values()) <= 2, pro_rezept


def test_einziges_kochtag_rezept_wiederholt_sich_nicht_pro_woche_doppelt() -> None:
    """Nur ein Kochtag-Rezept im Vorrat: es darf hoechstens einmal pro Woche
    erscheinen (nicht als zwei Paare an zwei Tagen)."""
    ids = [UUID(int=4000)]
    verwendet: set[UUID] = set()
    for week_number, start in _wochen():
        gewaehlt = _select_cook_once_for_week(
            ids, week_number, start, 1, schon_verwendet=verwendet,
        )
        assert gewaehlt == ids
