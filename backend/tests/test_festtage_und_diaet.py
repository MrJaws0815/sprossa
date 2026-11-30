"""S-02: Festtagsbesetzung + Diaetklasse zusammengesetzter Tierarten.

Zwei Befunde aus dem Beta-Review am Dezemberplan eines vegetarischen Haushalts:

1. An Weihnachten stand **dreimal dasselbe** Gericht (24./25./26.12.), und der
   Reste-Tag der Woche war ueberschrieben (nur 1 statt 2 Reste-Tage).
   Ursache: `_festtags_slots_setzen` hatte einen Fallback "irgendein
   Festtagsrezept != aktuelles" - bei nur einem vorhandenen Festtagsrezept
   setzte er es mehrfach, auch auf Reste-Slots.

2. Ein vegetarisches Haushalt bekam "Sauerbraten mit Rosinenkartoffeln"
   (Zutat: Rinderbraten). Der Klassifikator erkannte das Wort nicht: "rind"
   ist kuerzer als der Wortstamm-Vergleich zulaesst ("rinderbraten").
"""
from datetime import date
from types import SimpleNamespace
import uuid

from app.core.diet import klassifiziere
from app.services.plan_generator import _festtags_slots_setzen


class FakeRecipe:
    def __init__(self, title: str, festtag: bool = False):
        self.id = uuid.uuid4()
        self.title = title
        self.tags = ["festtag"] if festtag else []
        self.servings = 4.0
        self.cook_once_eat_twice = False


def _woche(start: date, festtag_anzahl: int, reste_tag: int | None = 4):
    wo = SimpleNamespace(start_date=start)
    slots = []
    for tag in range(1, 8):
        slots.append(SimpleNamespace(
            day_of_week=tag,
            recipe_id=uuid.uuid4(),
            is_repeat=(tag == reste_tag),
            servings_multiplier=1.85,
        ))
    fest = [FakeRecipe(f"Festtag {i + 1}", festtag=True) for i in range(festtag_anzahl)]
    normale = [FakeRecipe("Alltag", festtag=False)]
    return wo, slots, fest + normale


def test_restetag_bleibt_restetag():
    """Weihnachtswoche: der Reste-Tag darf nicht vom Festtag gefressen werden."""
    start = date(2026, 12, 21)
    wo, slots, alle = _woche(start, festtag_anzahl=3)
    vorher = slots[3].recipe_id
    _festtags_slots_setzen(wo, slots, alle)
    reste = [s for s in slots if s.is_repeat]
    assert len(reste) == 1
    assert reste[0].recipe_id == vorher, "Reste-Tag wurde ueberschrieben"


def test_ein_festtagsrezept_wird_nicht_dreimal_gesetzt():
    start = date(2026, 12, 21)
    wo, slots, alle = _woche(start, festtag_anzahl=1)
    _festtags_slots_setzen(wo, slots, alle)
    fest_ids = [r.id for r in alle if "festtag" in r.tags]
    treffer = [s for s in slots if s.recipe_id in fest_ids]
    assert len(treffer) == 1, (
        f"Bei einem Festtagsrezept darf es hoechstens einmal gesetzt werden, "
        f"war {len(treffer)}x"
    )


def test_drei_festtagsrezepte_ergeben_drei_verschiedene_gerichte():
    """Ohne Reste-Tag in der Woche bekommen 24./25./26.12. drei Gerichte."""
    start = date(2026, 12, 21)
    wo, slots, alle = _woche(start, festtag_anzahl=3, reste_tag=None)
    _festtags_slots_setzen(wo, slots, alle)
    fest_ids = {r.id for r in alle if "festtag" in r.tags}
    gesetzt = [s.recipe_id for s in slots if s.recipe_id in fest_ids]
    assert len(gesetzt) == 3, f"24./25./26.12. erwartet, waren {len(gesetzt)}"
    assert len(set(gesetzt)) == 3, "Jeder Festtag braucht ein anderes Gericht"


def test_restetag_wird_uebersprungen_und_rest_tage_bleiben_verschieden():
    """Mit Reste-Tag am 24.12. bleiben 25./26.12. - beide verschieden."""
    start = date(2026, 12, 21)
    wo, slots, alle = _woche(start, festtag_anzahl=3, reste_tag=4)
    _festtags_slots_setzen(wo, slots, alle)
    fest_ids = {r.id for r in alle if "festtag" in r.tags}
    gesetzt = [s.recipe_id for s in slots if s.recipe_id in fest_ids]
    assert len(gesetzt) == 2, f"25./26.12. erwartet, waren {len(gesetzt)}"
    assert len(set(gesetzt)) == 2


def test_ausserhalb_der_festtagszeit_passiert_nichts():
    start = date(2026, 12, 7)
    wo, slots, alle = _woche(start, festtag_anzahl=3)
    vorher = [s.recipe_id for s in slots]
    _festtags_slots_setzen(wo, slots, alle)
    assert [s.recipe_id for s in slots] == vorher


# ── Diaetklasse: zusammengesetzte Tierarten ────────────────────────────────

def test_rinderbraten_ist_fleisch():
    ergebnis = klassifiziere(["Rinderbraten", "Zwiebeln"], "Sauerbraten mit Rosinenkartoffeln")
    assert ergebnis["ist_fleisch"] is True
    assert ergebnis["ist_vegetarisch"] is False
    assert "fleisch" in ergebnis["tags"] and "vegetarisch" not in ergebnis["tags"]


def test_weitere_zusammengesetzte_tierarten():
    for zutat in ("Rinderroulade", "Schweinefilet", "Rehrücken", "Putenbrust", "Lammkeule"):
        ergebnis = klassifiziere([zutat])
        assert ergebnis["ist_fleisch"] is True, f"{zutat} nicht als Fleisch erkannt"


def test_keine_falschmeldung_bei_pflanzlichem():
    """'Wildreis' und 'Bratapfel' duerfen nicht als Fleisch gelten.

    Bekannte, bewusst akzeptierte Grenze: 'Rindfleischtomate' wuerde als
    Fleisch gelten (Praefix 'rind'). Das Wort kommt im Katalog nicht vor; eine
    Ausnahmeliste dafuer waere mehr Risiko als Nutzen.
    """
    for zutat in ("Wildreis", "Bratapfel"):
        ergebnis = klassifiziere([zutat])
        assert ergebnis["ist_fleisch"] is False, f"{zutat} faelschlich als Fleisch erkannt"


def test_veggie_burger_ist_kein_fleisch():
    """'burger' war ein zu allgemeiner Begriff im Fleisch-Katalog."""
    for zutaten, titel in (
        (["Bohnen", "Avocado", "Brötchen"], "Mexikanischer Bohnen-Burger mit Avocado"),
        (["Erbsenprotein", "Brötchen"], "Beyond Burger (veggie BBQ)"),
    ):
        ergebnis = klassifiziere(zutaten, titel)
        assert ergebnis["ist_fleisch"] is False, f"{titel} faelschlich als Fleisch erkannt"


def test_lachsfilet_ist_fisch_und_kein_fleisch():
    """'filet' war zu allgemein - es traf auch Lachsfilet."""
    ergebnis = klassifiziere(["Lachsfilet ohne Haut", "Ofengemüse"], "Gebratenes Lachsfilet")
    assert ergebnis["ist_fisch"] is True
    assert ergebnis["ist_fleisch"] is False, "Lachsfilet darf nicht als Fleisch gelten"
