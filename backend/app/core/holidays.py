"""L-04: Feiertage und Festtagsgerichte.

An Feiertagen soll kein Alltagsgericht im Plan stehen. Die Liste deckt die
bundesweiten Feiertage ab; Laender-Sonderfaelle (Fronleichnam, Reformationstag
in einigen Laendern) sind bewusst nicht enthalten, weil sie sonst in falschen
Bundeslaendern freie Tage erzeugen wuerden.
"""

from __future__ import annotations

from datetime import date, timedelta


def _ostersonntag(jahr: int) -> date:
    """Gauss-Algorithmus (gregorianisch)."""
    a = jahr % 19
    b = jahr // 100
    c = jahr % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    monat = (h + l - 7 * m + 114) // 31
    tag = ((h + l - 7 * m + 114) % 31) + 1
    return date(jahr, monat, tag)


def feiertage(jahr: int) -> dict[date, str]:
    """Bundesweite Feiertage eines Jahres."""
    ostern = _ostersonntag(jahr)
    return {
        date(jahr, 1, 1): "Neujahr",
        ostern - timedelta(days=2): "Karfreitag",
        ostern + timedelta(days=1): "Ostermontag",
        date(jahr, 5, 1): "Tag der Arbeit",
        ostern + timedelta(days=39): "Christi Himmelfahrt",
        ostern + timedelta(days=50): "Pfingstmontag",
        date(jahr, 10, 3): "Tag der Deutschen Einheit",
        date(jahr, 12, 25): "1. Weihnachtstag",
        date(jahr, 12, 26): "2. Weihnachtstag",
    }


def feiertage_im_monat(jahr: int, monat: int) -> dict[date, str]:
    return {
        d: name for d, name in feiertage(jahr).items() if d.month == monat
    }


def ist_festtagszeit(d: date) -> bool:
    """Weihnachtszeit: 24. bis 26. Dezember plus Silvester/Neujahr.

    Heiligabend ist kein gesetzlicher Feiertag, wird aber wie einer behandelt -
    an dem Tag kocht niemand ein Alltagsgericht.
    """
    return (d.month == 12 and d.day in (24, 25, 26, 31)) or (d.month == 1 and d.day == 1)