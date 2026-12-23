"""F4/BUG-7 & BUG-9 – Mengen am Kochtag/Reste-Paar nach einem Tausch.

Nutzerbefund 23.12.:
* Ein Tausch am Kochtag setzte die Menge auf den einfachen Haushaltsfaktor,
  obwohl der Restetag bestehen blieb (Basmatireis 600 -> 300 g).
* Ein Tausch am Restetag liess den Kochtag umgekehrt auf der doppelten Menge
  stehen, obwohl niemand die Reste isst.
"""
from __future__ import annotations

import uuid
from types import SimpleNamespace

from app.services.swap_service import _normalisiere_paar

KOCHTAG = uuid.uuid5(uuid.NAMESPACE_URL, "gericht-kochtag")
NEU = uuid.uuid5(uuid.NAMESPACE_URL, "gericht-neu")

EINFACH = 0.925
DOPPELT = 1.85


def _slot(tag: int, rezept_id, repeat: bool, mult: float) -> SimpleNamespace:
    return SimpleNamespace(
        day_of_week=tag,
        recipe_id=rezept_id,
        is_repeat=repeat,
        servings_multiplier=mult,
    )


def test_kochtag_mit_restetag_kocht_doppelt() -> None:
    """BUG-7: Tausch am Kochtag darf den Restetag nicht aushungern."""
    slots = [
        _slot(1, KOCHTAG, False, EINFACH),   # nach dem Tausch: einfache Menge
        _slot(2, KOCHTAG, True, EINFACH),    # Restetag zeigt dasselbe Gericht
    ]
    _normalisiere_paar(slots, 1, war_restetag=False)
    assert slots[0].servings_multiplier == DOPPELT
    assert slots[1].servings_multiplier == DOPPELT
    assert slots[1].is_repeat is True


def test_restetag_getauscht_kochtag_kocht_wieder_einfach() -> None:
    """BUG-9: Tausch am Restetag - der Kochtag darf nicht doppelt bleiben."""
    slots = [
        _slot(3, KOCHTAG, False, DOPPELT),  # Kochtag stand auf doppelt
        _slot(4, NEU, False, EINFACH),      # getauschter Restetag: eigenes Gericht
    ]
    _normalisiere_paar(slots, 4, war_restetag=True)
    assert slots[0].servings_multiplier == EINFACH, "Kochtag muss auf einfach zurueck"
    assert slots[1].servings_multiplier == EINFACH, "getauschter Tag behaelt seinen Faktor"


def test_kochtag_ohne_restetag_bleibt_einfach() -> None:
    slots = [_slot(5, KOCHTAG, False, EINFACH)]
    _normalisiere_paar(slots, 5, war_restetag=False)
    assert slots[0].servings_multiplier == EINFACH


def test_verwaister_restetag_wird_eigenes_gericht() -> None:
    """Folgetag ist noch als Reste markiert, zeigt aber ein anderes Gericht."""
    slots = [
        _slot(2, KOCHTAG, False, EINFACH),
        _slot(3, NEU, True, EINFACH),
    ]
    _normalisiere_paar(slots, 2, war_restetag=False)
    assert slots[1].is_repeat is False
    assert slots[0].servings_multiplier == EINFACH


def test_unbeteiligte_tage_bleiben_unberuehrt() -> None:
    """Nur das Paar am getauschten Tag wird angefasst."""
    slots = [
        _slot(1, NEU, False, 1.234),
        _slot(2, KOCHTAG, False, EINFACH),
        _slot(6, NEU, False, 2.5),
    ]
    _normalisiere_paar(slots, 2, war_restetag=False)
    assert slots[0].servings_multiplier == 1.234
    assert slots[2].servings_multiplier == 2.5
    # Kein Restetag am Folgetag -> Kochtag bleibt einfach.
    assert slots[1].servings_multiplier == EINFACH
