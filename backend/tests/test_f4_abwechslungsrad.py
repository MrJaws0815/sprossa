"""F4 – Favoriten sind vom Abwechslungs-Rad (Vormonats-Sperre) ausgenommen.

Nutzerbefund 23.12.: „Kraut-Kartoffel-Pfanne" und „Tomaten-Zucchini-Pasta"
kamen in keinem Lauf vor, obwohl beide zum Profil passen — sie standen im
Dezember-Plan. Ursache war Task 19: `_get_recent_recipe_ids` sammelt die
Rezepte der letzten vier Monatsplaene und `_filter_recent_recipes` wirft sie
aus dem Pool. Fuer Favoriten ist das falsch — sie sind eine ausdrueckliche
Wahl; die Vielfalt sichern der Wochen- und der Monatsdeckel.
"""
from __future__ import annotations

import uuid
from types import SimpleNamespace

from app.services.plan_generator import (
    _favoriten_trotz_abwechslungsrad,
    _filter_recent_recipes,
)


def _rezept(name: str) -> SimpleNamespace:
    return SimpleNamespace(id=uuid.uuid5(uuid.NAMESPACE_URL, f"rad:{name}"), title=name)


def test_favorit_aus_dem_vormonat_bleibt_im_pool() -> None:
    favorit = _rezept("Kraut-Kartoffel-Pfanne")
    # Mehr als 20 Rezepte: sonst greift der Wiederholungs-Fallback von
    # _filter_recent_recipes und der Test wuerde die Sperre gar nicht pruefen.
    andere = [_rezept(f"Gericht {i}") for i in range(30)]
    safety_pool = [favorit] + andere
    recent = {favorit.id, andere[0].id, andere[1].id}

    gefiltert = _filter_recent_recipes(safety_pool, recent)
    assert favorit.id not in {r.id for r in gefiltert}, "Vorbedingung: Rad greift"

    ergebnis = _favoriten_trotz_abwechslungsrad(gefiltert, safety_pool, {favorit.id})
    ids = {r.id for r in ergebnis}
    assert favorit.id in ids, "Favorit muss zurueck in den Pool"
    # Nicht-Favoriten bleiben gesperrt.
    assert andere[0].id not in ids and andere[1].id not in ids


def test_favorit_ausserhalb_des_profils_bleibt_draussen() -> None:
    """Zurueckgeholt wird nur, was der Sicherheits-Pool (Profil/Allergene) zulaesst."""
    favorit = _rezept("Nusskuchen")
    safety_pool = [_rezept("Salat")]  # Favorit ist hier nicht enthalten
    ergebnis = _favoriten_trotz_abwechslungsrad(safety_pool, safety_pool, {favorit.id})
    assert {r.id for r in ergebnis} == {safety_pool[0].id}


def test_ohne_favoriten_unveraendert() -> None:
    rezepte = [_rezept(f"Gericht {i}") for i in range(3)]
    assert _favoriten_trotz_abwechslungsrad(rezepte, rezepte, set()) == rezepte
