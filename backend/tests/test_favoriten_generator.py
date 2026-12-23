"""F4: Favoriten im Generator (Gewichtung + Deckel).

Kernzusage: Favoriten wirken wie "mag ich", aber hoechstens 40 % der Woche -
sonst besteht der Plan nur noch aus Favoriten. Reine Unit-Tests ohne DB:

    cd backend && ../venv/bin/python -m pytest tests/test_favoriten_generator.py -v
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.plan_generator import week_preferred_ids  # noqa: E402


def _config(favoriten, prefer=(), meals_per_week=5):
    return SimpleNamespace(
        preferred_recipe_ids=set(prefer),
        favorite_recipe_ids=set(favoriten),
        meals_per_week=meals_per_week,
    )


def test_favoriten_sind_gedeckelt() -> None:
    """5 Mahlzeiten/Woche -> hoechstens 2 Favoriten (40 %)."""
    favoriten = [uuid4() for _ in range(6)]
    ids = week_preferred_ids(_config(favoriten), {}, max_pro_monat=2)
    assert len(ids) == 2, ids
    assert set(ids) <= set(favoriten)


def test_rotation_nach_nutzung() -> None:
    """Am seltensten genutzte Favoriten kommen zuerst dran."""
    a, b, c = uuid4(), uuid4(), uuid4()
    ids = week_preferred_ids(_config([a, b, c]), {a: 1, b: 0, c: 0}, max_pro_monat=2)
    assert a not in ids, "bereits genutzter Favorit soll zurueckstehen"
    assert {b, c} == ids


def test_mag_ich_und_favorit_kombinierbar() -> None:
    """Rating +1 und Favorit duerfen gemeinsam in der Woche bevorzugt sein."""
    mag_ich, favorit = uuid4(), uuid4()
    ids = week_preferred_ids(_config([favorit], prefer=[mag_ich]), {}, max_pro_monat=2)
    assert ids == {mag_ich, favorit}


def test_deckel_ist_mindestens_eins() -> None:
    """Bei sehr wenigen Mahlzeiten bleibt wenigstens ein Favorit moeglich."""
    favorit = uuid4()
    ids = week_preferred_ids(_config([favorit], meals_per_week=2), {}, max_pro_monat=2)
    assert ids == {favorit}


def test_ohne_favoriten_unveraendert() -> None:
    """Ohne Favoriten verhaelt sich der Generator wie vorher."""
    mag_ich = uuid4()
    ids = week_preferred_ids(_config([], prefer=[mag_ich]), {mag_ich: 0}, max_pro_monat=2)
    assert ids == {mag_ich}
