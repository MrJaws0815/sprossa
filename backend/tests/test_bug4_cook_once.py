"""BUG-4: Ein Gericht darf nicht jeden Montag im Plan stehen.

Produktivbefund 29.12.2026: „Bunter Würstchen-Eintopf" an jedem Montag des
Januars. Ursache war kein Zufall, sondern der Kochtag-Vorrat: Er wurde auf
Rezepte verengt, die das Werktagsbudget (15–30 Min.) einhalten. Im
Produktivkatalog blieben davon zwei übrig, von denen eines ein Dip ist — also
genau ein Kandidat, jede Woche derselbe.

Der Vorrat ist jetzt eine Reihenfolge (schnelle Rezepte zuerst), kein Filter.
"""

from datetime import date
from uuid import uuid4

from app.services.plan_generator import _select_cook_once_for_week


def test_kleiner_vorrat_rotieret_trotzdem() -> None:
    """Zwei Kandidaten, fünf Wochen: kein Gericht zweimal."""
    ids = [uuid4(), uuid4()]
    verwendet: set = set()
    einsaetze: dict = {}
    gewaehlt = []
    letzte: set = set()
    for woche in range(1, 6):
        start = date(2027, 1, 1)
        treffer = _select_cook_once_for_week(
            ids, woche, start, 1, schon_verwendet=verwendet,
            einsaetze=einsaetze, zuletzt=letzte,
        )
        gewaehlt.extend(treffer)
        verwendet.update(treffer)
        letzte = set(treffer)
        for tid in treffer:
            einsaetze[tid] = einsaetze.get(tid, 0) + 1
    assert len(set(gewaehlt)) == 2, "beide Kandidaten muessen drankommen"
    for i in range(1, len(gewaehlt)):
        assert gewaehlt[i] != gewaehlt[i - 1], "keine zwei Wochen hintereinander"


def test_budget_rezept_dominiert_nicht() -> None:
    """Sechs Kandidaten, nur einer im Budget: er darf nicht jede Woche kommen."""
    ids = [uuid4() for _ in range(6)]
    bevorzugt = {ids[0]}
    verwendet: set = set()
    gewaehlt = []
    for woche in range(1, 6):
        treffer = _select_cook_once_for_week(
            ids, woche, date(2027, 1, 1), 1,
            schon_verwendet=verwendet, einsaetze={i: 0 for i in ids},
            bevorzugt=bevorzugt,
        )
        gewaehlt.extend(treffer)
        verwendet.update(treffer)
    assert len(set(gewaehlt)) == 5, f"fünf verschiedene Wochen erwartet, war {gewaehlt}"
    assert gewaehlt[0] in bevorzugt, "das schnelle Rezept kommt zuerst"


def test_leerer_vorrat_bleibt_leer() -> None:
    assert _select_cook_once_for_week([], 1, date(2027, 1, 1), 2) == []
