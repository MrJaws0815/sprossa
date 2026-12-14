"""SPR-049: GET /recipes/{id} liefert Allergene + Klartext-Labels.

Vorher: die Detailroute baute RecipeOut ohne `allergens`/`allergen_labels`,
Pydantic-Defaults griffen -> immer []/null, obwohl die Liste die Felder
laengst lieferte. Das UI leitete die "enthaelt"-Zeile deshalb aus Tags +
Allergen-Vokabular ab.
"""
from __future__ import annotations

import pytest

from app.schemas.api import RecipeDetailOut
from tests.recipe_testdata import USER_ID, daten  # noqa: F401 (Fixture)


@pytest.mark.asyncio
async def test_detail_liefert_allergene_und_labels(daten):
    """Rezept mit Befund -> beide Felder gefuellt, Labels in Klartext."""
    from app.core.database import async_session_factory
    from app.routes.recipes import get_recipe

    async with async_session_factory() as db:
        out = await get_recipe(
            daten["Käsespätzle mit Röstzwiebeln"].id, 1.0, str(USER_ID), db
        )

    assert isinstance(out, RecipeDetailOut)
    assert out.allergens == ["gluten", "milch"]
    assert out.allergen_labels == ["Gluten", "Milch"]
    assert out.ingredients


@pytest.mark.asyncio
async def test_detail_ohne_befund_ist_leer_kein_raten(daten):
    """Rezept ohne Allergene -> leere Listen (nicht None, kein Fallback)."""
    from app.core.database import async_session_factory
    from app.routes.recipes import get_recipe

    async with async_session_factory() as db:
        out = await get_recipe(daten["Apfelmus selbst gemacht"].id, 1.0, str(USER_ID), db)

    assert out.allergens == []
    assert out.allergen_labels == []


@pytest.mark.asyncio
async def test_liste_ohne_parameter_unveraendert(daten):
    """Abwaertskompatibel: ohne Filter kommt die Gesamtmenge."""
    from app.core.database import async_session_factory
    from app.routes.recipes import list_recipes

    async with async_session_factory() as db:
        treffer = await list_recipes(user_id=str(USER_ID), db=db)

    assert {r.title for r in treffer} >= set(daten)
