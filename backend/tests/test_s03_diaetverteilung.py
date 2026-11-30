"""S-03: Zielverteilung der Ernaehrungsformen.

Befund aus der Beta-Pruefung: Ein Haushalt mit Fleisch + Fisch + Vegetarisch +
Vegan erhielt im Dezember 19 Fleisch-, 1 Fisch- und 15 vegetarische Slots, im
November dagegen 0 Fleisch. Die Diaetwahl wirkte als reiner Filter, nicht als
Steuerung. Diese Tests sichern die Zielanteile (40 % Fleisch / 20 % Fisch /
40 % vegetarisch) und die Monatsrotation.
"""
# pyright: reportArgumentType=false
import uuid

from app.services.plan_generator import (
    _diet_klasse,
    _diet_targets,
    _naechste_diaet_klasse,
    generate_balanced_weekly_slots,
)


class FakeRecipe:
    def __init__(self, n: int, tags: list[str] | None = None, cook_once: bool = False):
        self.id = uuid.uuid4()
        self.title = f"Gericht {n}"
        self.servings = 4.0
        self.cook_once_eat_twice = cook_once
        self.recipe_role = "main"
        self.tags = tags or []


def _pool(je_klasse: int, cook_once: bool = False) -> list[FakeRecipe]:
    rezepte: list[FakeRecipe] = []
    n = 0
    for klasse, tag in (("fleisch", "fleisch"), ("fisch", "fisch"),
                        ("vegetarisch", "vegetarisch")):
        for _ in range(je_klasse):
            n += 1
            rezepte.append(FakeRecipe(n, [tag, "schnell"], cook_once=cook_once))
    return rezepte


def test_klassenzuordnung():
    assert _diet_klasse(FakeRecipe(1, ["fleisch"])) == "fleisch"
    assert _diet_klasse(FakeRecipe(2, ["fisch"])) == "fisch"
    assert _diet_klasse(FakeRecipe(3, ["vegetarisch"])) == "vegetarisch"
    # vegan zaehlt fuer die Verteilung als vegetarisch
    assert _diet_klasse(FakeRecipe(4, ["vegan"])) == "vegetarisch"
    # ohne tags / ohne Attribut: vegetarisch (FakeRecipe ohne tags)
    class OhneTags:
        id = uuid.uuid4()
        title = "Alt"

    assert _diet_klasse(OhneTags()) == "vegetarisch"


def test_ziele_nur_bei_mehreren_diaetformen():
    # eine einzige Form braucht keine Steuerung
    assert _diet_targets({"diet_types": ["vegetarisch"]}) == {}
    assert _diet_targets({}) == {}
    # alle vier Formen -> Familienteller 40/20/40
    ziele = _diet_targets({"diet_types": ["fleisch", "fisch", "vegetarisch", "vegan"]})
    assert abs(ziele["fleisch"] - 0.4) < 1e-9
    assert abs(ziele["fisch"] - 0.2) < 1e-9
    assert abs(ziele["vegetarisch"] - 0.4) < 1e-9
    # zwei Formen werden auf Summe 1 normalisiert (50/50)
    ziele2 = _diet_targets({"diet_types": ["fleisch", "vegetarisch"]})
    assert abs(ziele2["fleisch"] - 0.5) < 1e-9
    assert abs(ziele2["vegetarisch"] - 0.5) < 1e-9


def test_naechste_klasse_ist_die_mit_dem_groessten_rueckstand():
    ziele = {"fleisch": 0.4, "fisch": 0.2, "vegetarisch": 0.4}
    # noch nichts geplant -> Fleisch oder Vegetarisch (beide 0.4), nicht Fisch
    erste = _naechste_diaet_klasse({"fleisch", "fisch", "vegetarisch"}, {}, ziele)
    assert erste in {"fleisch", "vegetarisch"}
    # viel Fleisch, wenig vegetarisch -> vegetarisch
    zaehler = {"fleisch": 20, "fisch": 0, "vegetarisch": 0}
    assert _naechste_diaet_klasse(
        {"fleisch", "fisch", "vegetarisch"}, zaehler, ziele
    ) in {"vegetarisch", "fisch"}


def test_mischhaushalt_erreicht_zielverteilung_ueber_den_monat():
    """Ueber 5 Wochen muss die Verteilung nahe 40/20/40 liegen."""
    rezepte = _pool(12)
    cook_once_rezepte = _pool(3, cook_once=True)
    rezepte = rezepte + cook_once_rezepte
    recipe_map = {r.id: r for r in rezepte}
    cook_once_ids = [r.id for r in cook_once_rezepte]

    zaehler: dict[str, int] = {}
    ziele = {"fleisch": 0.4, "fisch": 0.2, "vegetarisch": 0.4}
    gesamt = 0
    for woche in range(1, 6):
        slots = generate_balanced_weekly_slots(
            week_number=woche,
            start_date=__import__("datetime").date(2026, 12, 1),
            available_recipes=rezepte,
            cook_once_ids=cook_once_ids,
            recipe_map=recipe_map,
            total_portions=4.0,
            cook_once_enabled=True,
            cook_once_count=2,
            diet_counter=zaehler,
            diet_targets=ziele,
        )
        assert len(slots) == 7
        gesamt += len(slots)

    verteilung = {k: v / gesamt for k, v in zaehler.items()}
    assert abs(verteilung.get("fisch", 0) - 0.2) <= 0.12, verteilung
    assert abs(verteilung.get("fleisch", 0) - 0.4) <= 0.15, verteilung
    assert abs(verteilung.get("vegetarisch", 0) - 0.4) <= 0.15, verteilung


def test_ohne_ziele_aendert_sich_nichts():
    """Ein vegetarischer Haushalt (eine Diaetform) bleibt ungesteuert."""
    rezepte = [r for r in _pool(10) if _diet_klasse(r) == "vegetarisch"]
    recipe_map = {r.id: r for r in rezepte}
    slots = generate_balanced_weekly_slots(
        week_number=1,
        start_date=__import__("datetime").date(2026, 12, 1),
        available_recipes=rezepte,
        cook_once_ids=[],
        recipe_map=recipe_map,
        total_portions=4.0,
        cook_once_enabled=False,
        diet_counter={},
        diet_targets=_diet_targets({"diet_types": ["vegetarisch"]}),
    )
    assert all(_diet_klasse(recipe_map[s["recipe_id"]]) == "vegetarisch" for s in slots)