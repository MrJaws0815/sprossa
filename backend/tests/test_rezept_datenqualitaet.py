"""S-04: Datenqualitaet des Rezeptkatalogs.

Dieser Test ist die Absicherung gegen den Fehler, der den Beta-Start blockierte:
Fleischgerichte trugen das Tag "vegetarisch". Wer aus gesundheitlichen oder
ethischen Gruenden vegetarisch waehlt, bekam Fleisch auf den Teller.

Der Test prueft jede Zutat jedes Rezepts gegen den Klassifikator in
app/core/diet.py. Schlaegt er fehl, wurde ein Diaet-Tag von Hand gesetzt,
ohne die Zutaten zu pruefen.
"""
from __future__ import annotations

import pytest

from app.core.diet import DIAET_TAGS, klassifiziere


async def _lade_rezepte():
    from sqlalchemy import text

    from app.core.database import async_session_factory

    async with async_session_factory() as db:
        rows = (
            await db.execute(
                text(
                    "SELECT r.title, r.tags, "
                    "coalesce(array_agg(DISTINCT i.name) FILTER (WHERE i.name IS NOT NULL), '{}') "
                    "FROM recipes r LEFT JOIN recipe_ingredients ri ON ri.recipe_id = r.id "
                    "LEFT JOIN ingredients i ON i.id = ri.ingredient_id "
                    "GROUP BY r.title, r.tags ORDER BY r.title"
                )
            )
        ).all()
    return rows


@pytest.mark.asyncio
async def test_keine_fleischgerichte_als_vegetarisch():
    """Kein Rezept darf 'vegetarisch' tragen, wenn eine Zutat Fleisch oder Fisch ist."""
    rows = await _lade_rezepte()
    if not rows:
        pytest.skip("Kein Rezeptkatalog geladen")

    verstoesse = []
    for titel, tags, zutaten in rows:
        if not zutaten:
            continue
        ergebnis = klassifiziere(list(zutaten), titel)
        gesetzt = {t for t in (tags or []) if t in DIAET_TAGS}
        abgeleitet = set(ergebnis["tags"])

        # Ein gesetztes 'vegetarisch' bei Fleisch/Fisch ist der kritische Fall
        if "vegetarisch" in gesetzt and not ergebnis["ist_vegetarisch"]:
            verstoesse.append((titel, ergebnis["ausloeser"]))

    assert not verstoesse, (
        f"{len(verstoesse)} Rezepte sind als vegetarisch getaggt, enthalten aber "
        f"Fleisch oder Fisch:\n"
        + "\n".join(f"  - {t}: {a}" for t, a in verstoesse[:15])
    )


@pytest.mark.asyncio
async def test_vegan_ohne_tierische_zutaten():
    """'vegan' darf keine tierischen Zutaten enthalten."""
    rows = await _lade_rezepte()
    if not rows:
        pytest.skip("Kein Rezeptkatalog geladen")

    verstoesse = []
    for titel, tags, zutaten in rows:
        if not zutaten or "vegan" not in (tags or []):
            continue
        ergebnis = klassifiziere(list(zutaten), titel)
        if not ergebnis["ist_vegan"]:
            verstoesse.append((titel, ergebnis["ausloeser"]["tierisch"]))

    assert not verstoesse, (
        f"{len(verstoesse)} Rezepte sind als vegan getaggt, enthalten aber "
        f"tierische Zutaten:\n"
        + "\n".join(f"  - {t}: {z}" for t, z in verstoesse[:15])
    )


def test_klassifikator_kennt_die_klassiker():
    """Die Faelle aus dem Review muessen sicher erkannt werden."""
    faelle = [
        ("Spaghetti Carbonara", ["Spaghetti", "Guanciale (oder Pancetta)", "Eier"], "fleisch"),
        ("Bunter Würstchen-Eintopf", ["Wiener Würstchen", "Karotten", "Kartoffeln"], "fleisch"),
        ("Bratkartoffeln mit Leberkäse", ["Leberkäse (am Stück)", "Kartoffeln", "Eier"], "fleisch"),
        ("Bratwurst mit Kartoffelsalat", ["Bratwürste (fein)", "Kartoffeln"], "fleisch"),
        ("Lachsfilet mit Gemüse", ["Lachsfilet", "Brokkoli"], "fisch"),
        ("Caprese-Salat", ["Tomaten", "Büffelmozzarella", "Basilikum"], "vegetarisch"),
    ]
    for titel, zutaten, erwartet in faelle:
        ergebnis = klassifiziere(zutaten, titel)
        assert erwartet in ergebnis["tags"], (
            f"{titel}: erwartet '{erwartet}', bekommen {ergebnis['tags']} "
            f"(Ausloeser: {ergebnis['ausloeser']})"
        )
