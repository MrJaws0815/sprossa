"""F4 – Favoriten ueber den Monat verteilt (Regression).

Der Nutzerbefund war: Favoriten landeten nur in den ersten Wochen, KW 2-4
blieben leer, weil der Monatsfilter (`month_used_ids`) und die Kuechen-Rotation
sie aus dem Kandidatenpool warfen. Die erste Korrektur liess dann dieselben
zwei Favoriten in jeder Woche auftauchen - auch falsch.

Soll (beides gleichzeitig):
1. Jede Woche mit genug Kochtagen enthaelt mindestens einen Favoriten.
2. Der Deckel von 40 % der Kochtage pro Woche gilt weiter.
3. Ueber den Monat erscheinen mehrere verschiedene Favoriten (Rotation),
   nicht in jeder Woche dasselbe Paar.
"""
from __future__ import annotations

import calendar
from datetime import date, timedelta
from types import SimpleNamespace
from uuid import uuid4

from app.services.plan_generator import (
    _diversity_state,
    generate_balanced_weekly_slots,
    weeks_in_month,
)

FAVORITEN_ANZAHL = 6


def _rezept(title: str, zutat: str) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(),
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


def _monat(rezepte: list, jahr: int, monat: int, favoriten: set) -> list[dict]:
    erster = date(jahr, monat, 1)
    letzter = date(jahr, monat, calendar.monthrange(jahr, monat)[1])
    first_day = erster - timedelta(days=erster.weekday())
    recipe_map = {r.id: r for r in rezepte}
    vielfalt = _diversity_state()
    monat_verwendet: set = set()
    previous_week_ids: set = set()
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
            favorite_cap=2,  # 5 Mahlzeiten/Woche -> 40 %
            diversity_state=vielfalt,
        )
        slots = [s for s in slots if erster <= s["date"] <= letzter]
        wochen.append(slots)
        monat_verwendet.update(s["recipe_id"] for s in slots)
        previous_week_ids = {s["recipe_id"] for s in slots}
    return wochen


def test_favoriten_in_jeder_woche_und_gedeckelt() -> None:
    rezepte = _katalog()
    favoriten = {r.id for r in rezepte[:FAVORITEN_ANZAHL]}
    wochen = _monat(rezepte, 2027, 1, favoriten)
    assert len(wochen) >= 4, "Testmonat braucht mehrere Wochen"

    for nr, slots in enumerate(wochen, start=1):
        kochtage = [s for s in slots if not s.get("is_repeat")]
        treffer = [s for s in kochtage if s["recipe_id"] in favoriten]
        assert len(treffer) <= 2, f"KW {nr}: {len(treffer)} Favoriten, Deckel ist 2"
        if len(kochtage) >= 4:
            assert treffer, f"KW {nr}: kein Favorit trotz freiem Budget"


def test_favoriten_rotieren_statt_sich_zu_wiederholen() -> None:
    rezepte = _katalog()
    favoriten = {r.id for r in rezepte[:FAVORITEN_ANZAHL]}
    wochen = _monat(rezepte, 2027, 1, favoriten)

    verwendet = {
        s["recipe_id"]
        for slots in wochen
        for s in slots
        if not s.get("is_repeat") and s["recipe_id"] in favoriten
    }
    # Bei 6 Favoriten und 2 Plaetzen je Woche muessen mindestens 3
    # verschiedene Favoriten im Monat vorkommen - sonst steht in jeder
    # Woche dasselbe Paar (der Fehler der ersten Korrektur).
    assert len(verwendet) >= 3, f"nur {len(verwendet)} verschiedene Favoriten im Monat"
