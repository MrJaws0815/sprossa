"""SPR-007: Feiertage beim Einkaufstag (E2E 14.12.2026).

Befund: Einkaufsliste KW 52 trug "Einkauf Sa 26.12." – 2. Weihnachtstag, Läden
geschlossen. Ebenso 1.1.

Regel: Fällt der berechnete Einkaufstag auf einen gesetzlichen Feiertag, wird
er auf den letzten Werktag davor vorgezogen und im Response gekennzeichnet
(`shopping_date_shifted_reason = "feiertag"`).

    cd backend && ../venv/bin/python -m pytest tests/test_spr007_feiertage.py -v
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.services.grocery_engine import (
    bundesland_from_profile,
    compute_shopping_date,
    easter_sunday,
    holiday_name,
    is_public_holiday,
    shift_shopping_date,
)


def _woche(start: date) -> list[date]:
    return [start + timedelta(days=i) for i in range(7)]


SAMSTAG = [6]
FREITAG = [5]


# ─── Kalender ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize(
    "jahr,ostern",
    [
        (2026, date(2026, 4, 5)),
        (2027, date(2027, 3, 28)),
        (2028, date(2028, 4, 16)),
    ],
)
def test_ostersonntag(jahr: int, ostern: date) -> None:
    assert easter_sunday(jahr) == ostern


@pytest.mark.parametrize(
    "tag,erwartet",
    [
        (date(2026, 12, 26), True),   # 2. Weihnachtstag (Samstag)
        (date(2026, 12, 25), True),   # 1. Weihnachtstag
        (date(2026, 12, 24), False),  # Heiligabend ist kein Feiertag
        (date(2027, 1, 1), True),     # Neujahr
        (date(2026, 10, 3), True),    # Tag der Deutschen Einheit
        (date(2026, 12, 28), False),
    ],
)
def test_bundesweite_feiertage(tag: date, erwartet: bool) -> None:
    assert is_public_holiday(tag) is erwartet


def test_regionale_feiertage_nur_im_bundesland() -> None:
    # Fronleichnam 2026: 04.06.
    assert is_public_holiday(date(2026, 6, 4), "BY") is True
    assert is_public_holiday(date(2026, 6, 4), "SH") is False
    # Ohne Bundesland zählt nur bundesweit.
    assert is_public_holiday(date(2026, 6, 4)) is False
    # Reformationstag gilt in Sachsen, nicht in Bayern.
    assert is_public_holiday(date(2026, 10, 31), "SN") is True
    assert is_public_holiday(date(2026, 10, 31), "BY") is False


def test_bundesland_aus_profil() -> None:
    assert bundesland_from_profile({"bundesland": "by"}) == "BY"
    assert bundesland_from_profile({"bundesland": "Bayern"}) == "BY"
    assert bundesland_from_profile({"federal_state": "BW"}) == "BW"
    assert bundesland_from_profile({}) is None
    assert bundesland_from_profile(None) is None


# ─── Verschiebung des Einkaufstags ────────────────────────────────────────

def test_26_12_wird_zu_24_12() -> None:
    """AK: Dez 2026 – Einkauf Sa 26.12. → Do 24.12. (25.12. ist auch Feiertag)."""
    verschoben, original = shift_shopping_date(date(2026, 12, 26))
    assert verschoben == date(2026, 12, 24)
    assert original == date(2026, 12, 26)
    assert holiday_name(original) == "2. Weihnachtstag"


def test_normale_einkaufstage_bleiben() -> None:
    assert shift_shopping_date(date(2026, 12, 19)) == (
        date(2026, 12, 19),
        date(2026, 12, 19),
    )


def test_dezember_woche_wird_vorgezogen() -> None:
    """KW 53/2026 (28.12.–03.01.), Einkaufstag Samstag → 24.12. statt 26.12."""
    gerichte = _woche(date(2026, 12, 28))
    assert compute_shopping_date(gerichte, SAMSTAG) == date(2026, 12, 24)
    # Kein Gericht liegt vor dem Einkaufstag.
    assert all(g >= date(2026, 12, 24) for g in gerichte)


def test_januar_woche_mit_neujahr() -> None:
    """01.01.2027 (Neujahr, Freitag) ist Einkaufstag → Do 31.12.2026.

    Für die Woche ab 28.12. liegt der jüngste Freitag davor auf dem 25.12.
    (1. Weihnachtstag) – der wird ebenfalls auf 24.12. vorgezogen.
    """
    gerichte = _woche(date(2026, 12, 28))  # enthält 1.1.
    assert compute_shopping_date(gerichte, FREITAG) == date(2026, 12, 24)
    assert compute_shopping_date([date(2027, 1, 1)], FREITAG) == date(2026, 12, 31)


def test_januar_normaler_samstag() -> None:
    """KW 1/2027 (04.–10.01.), Einkauf Sa 02.01. – kein Feiertag, keine Verschiebung."""
    assert compute_shopping_date(_woche(date(2027, 1, 4)), SAMSTAG) == date(2027, 1, 2)


def test_einkaufstag_am_feiertag_endet_nie_nach_den_gerichten() -> None:
    """Eigenschaft: der (ggf. verschobene) Einkaufstag liegt vor dem 1. Gericht."""
    for start in (
        date(2026, 12, 21),
        date(2026, 12, 28),
        date(2027, 1, 1),
        date(2027, 12, 20),
        date(2028, 4, 10),
    ):
        gerichte = _woche(start)
        einkauf = compute_shopping_date(gerichte, SAMSTAG)
        assert einkauf is not None
        assert einkauf < min(gerichte)
        assert not is_public_holiday(einkauf)
