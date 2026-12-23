"""F4 – Favoriten im Monatsplan (Regression nach dem Nutzertest 23.12.).

Der Testbericht hat zwei Generator-Fehler belegt:

* BUG-2: ein einzelner Favorit lief in 37 von 45 Wochen durch (bis 5x im
  Monat), passende andere Favoriten kamen nie vor.
* BUG-3: in der Teilwoche mit drei Tagen standen 2 Favoriten (67 %), weil der
  Deckel fest auf 2 stand statt auf 40 % der Wochenlaenge.

Soll: Favoriten wirken als Bonus, aber hoechstens zweimal pro Monat, nie in
aufeinanderfolgenden Wochen und nie ueber 40 % der Tage einer Woche.
"""
from __future__ import annotations

import calendar
from datetime import date, timedelta
from types import SimpleNamespace
import uuid

from app.services.plan_generator import (
    FAVORIT_MAX_PRO_MONAT,
    _diversity_state,
    _favoriten_deckel,
    generate_balanced_weekly_slots,
    weeks_in_month,
)

FAVORITEN_ANZAHL = 6


def _rezept(title: str, zutat: str) -> SimpleNamespace:
    return SimpleNamespace(
        # Deterministische ID: der Generator sortiert nach `str(id)`, mit
        # uuid4() waere jeder Lauf eine andere Katalogfolge (flaky).
        id=uuid.uuid5(uuid.NAMESPACE_URL, f"f4:{title}"),
        title=title,
        tags=["deutsch"],
        recipe_role="main",
        cook_once_eat_twice=False,
        servings=4,
        prep_time_minutes=10,
        cook_time_minutes=25,
        ingredients=[SimpleNamespace(ingredient=SimpleNamespace(name=zutat))],
    )


def _katalog() -> list:
    gerichte = [
        ("Rindergulasch mit Paprika", "Rindfleisch"),
        ("Hähnchen-Curry mit Reis", "Hähnchen"),
        ("Lachsfilet mit Ofengemüse", "Lachs"),
        ("Kartoffelsuppe mit Würstchen", "Kartoffeln"),
        ("Gemüse-Lasagne mit Zucchini", "Zucchini"),
        ("Risotto ai Funghi", "Pilze"),
        ("Kohlrouladen mit Hackfüllung", "Kohl"),
        ("Blumenkohl-Wedges mit Dip", "Blumenkohl"),
        ("Erbseneintopf mit Würstchen", "Erbsen"),
        ("Tortilla Española", "Ei"),
        ("Kabeljau auf Wurzelgemüse", "Kabeljau"),
        ("Spinat-Ricotta-Gnocchi", "Gnocchi"),
        ("Kürbissuppe mit Ingwer", "Kürbis"),
        ("Bohneneintopf mit Speck", "Bohnen"),
        ("Forelle mit Mandelkruste", "Forelle"),
        ("Falafel mit Hummus", "Kichererbsen"),
        ("Couscous mit Gemüse und Halloumi", "Couscous"),
        ("Pizza Margherita", "Mehl"),
        ("Rindersteak mit Ofenkartoffeln", "Steak"),
        ("Thunfisch-Pasta", "Thunfisch"),
    ]
    return [_rezept(t, z) for t, z in gerichte]


def _monat(rezepte: list, jahr: int, monat: int, favoriten: set) -> list[list[dict]]:
    erster = date(jahr, monat, 1)
    letzter = date(jahr, monat, calendar.monthrange(jahr, monat)[1])
    first_day = erster - timedelta(days=erster.weekday())
    recipe_map = {r.id: r for r in rezepte}
    vielfalt = _diversity_state()
    monat_verwendet: set = set()
    previous_week_ids: set = set()
    einsaetze: dict = {}
    letzte_woche: dict = {}
    wochen: list[list[dict]] = []
    woche = 0
    for roh in range(weeks_in_month(monat, jahr)):
        week_start = first_day + timedelta(weeks=roh)
        if week_start + timedelta(days=6) < erster or week_start > letzter:
            continue
        woche += 1
        slots = generate_balanced_weekly_slots(
            week_number=woche,
            start_date=week_start,
            available_recipes=rezepte,
            cook_once_ids=[],
            recipe_map=recipe_map,
            total_portions=3.7,
            previous_week_ids=previous_week_ids,
            month_used_ids=monat_verwendet,
            cook_once_enabled=False,
            cook_once_count=0,
            cuisine_counter_start={},
            diet_counter={},
            favorite_ids=favoriten,
            favorite_cap=_favoriten_deckel(week_start, erster, letzter),
            favorite_usage=einsaetze,
            favorite_last_week=letzte_woche,
            days_in_month={
                d
                for d in range(1, 8)
                if erster <= week_start + timedelta(days=d - 1) <= letzter
            },
            diversity_state=vielfalt,
        )
        slots = [s for s in slots if erster <= s["date"] <= letzter]
        wochen.append(slots)
        monat_verwendet.update(s["recipe_id"] for s in slots)
        previous_week_ids = {s["recipe_id"] for s in slots}
    return wochen


def _kochtage(slots: list[dict]) -> list[dict]:
    return [s for s in slots if not s.get("is_repeat")]


def test_deckel_folgt_der_wochenlaenge() -> None:
    """BUG-3: 40 % der Tage, die im Monat liegen - nicht fest 2."""
    # Januar 2027 beginnt an einem Freitag: KW 1 hat Fr/Sa/So = 3 Tage.
    assert _favoriten_deckel(date(2026, 12, 28), date(2027, 1, 1), date(2027, 1, 31)) == 1
    # Volle Woche = 7 Tage -> 2 (entspricht 2 von 5 Kochtagen).
    assert _favoriten_deckel(date(2027, 1, 4), date(2027, 1, 1), date(2027, 1, 31)) == 2
    # Zwei Tage: 0 Favoriten, statt den Deckel zu ueberschreiten.
    assert _favoriten_deckel(date(2027, 1, 30), date(2027, 1, 1), date(2027, 1, 31)) == 0


def test_favoriten_in_jeder_woche_und_gedeckelt() -> None:
    rezepte = _katalog()
    favoriten = {r.id for r in rezepte[:FAVORITEN_ANZAHL]}
    wochen = _monat(rezepte, 2027, 1, favoriten)
    assert len(wochen) >= 4, "Testmonat braucht mehrere Wochen"

    erster, letzter = date(2027, 1, 1), date(2027, 1, 31)
    for nr, slots in enumerate(wochen, start=1):
        kochtage = _kochtage(slots)
        treffer = [s for s in kochtage if s["recipe_id"] in favoriten]
        # Wochenstart aus dem ersten Slot zurueckrechnen (day_of_week 1 = Mo).
        week_start = min(s["date"] for s in slots) - timedelta(
            days=min(s["day_of_week"] for s in slots) - 1
        )
        deckel = _favoriten_deckel(week_start, erster, letzter)
        assert len(treffer) <= deckel, f"KW {nr}: {len(treffer)} Favoriten, Deckel {deckel}"
        if deckel >= 1:
            assert treffer, f"KW {nr}: kein Favorit trotz freiem Budget"


def test_kein_favorit_dominiert_den_monat() -> None:
    """BUG-2: hoechstens 2x im Monat und nie in zwei Wochen hintereinander."""
    rezepte = _katalog()
    favoriten = {r.id for r in rezepte[:FAVORITEN_ANZAHL]}
    wochen = _monat(rezepte, 2027, 1, favoriten)

    einsaetze: dict = {}
    letzte_woche: dict = {}
    for nr, slots in enumerate(wochen, start=1):
        for s in _kochtage(slots):
            if s["recipe_id"] not in favoriten:
                continue
            einsaetze[s["recipe_id"]] = einsaetze.get(s["recipe_id"], 0) + 1
            assert letzte_woche.get(s["recipe_id"]) != nr - 1, (
                f"Favorit {s['recipe_id']} in KW {nr} und davor - nicht erlaubt"
            )
            letzte_woche[s["recipe_id"]] = nr

    for rid, anzahl in einsaetze.items():
        assert anzahl <= FAVORIT_MAX_PRO_MONAT, f"{anzahl}x im Monat ({rid})"

    # Streuung: mit 6 Favoriten und 2 Plaetzen je Woche muessen mehrere
    # verschiedene Favoriten vorkommen - vorher lief einer in fast jeder Woche.
    assert len(einsaetze) >= 3, f"nur {len(einsaetze)} verschiedene Favoriten im Monat"
