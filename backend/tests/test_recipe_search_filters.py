"""SPR-046: Serverseitige Katalogfilter (q, tags, without_allergens, max_time).

Vorher filterte der Katalog komplett im Browser und konnte Zutaten nicht
durchsuchen, weil die Listenantwort keine Zutaten enthaelt.
"""
from __future__ import annotations

import pytest

from tests.recipe_testdata import USER_ID, daten  # noqa: F401 (Fixture)


async def _liste(**kwargs):
    from app.core.database import async_session_factory
    from app.routes.recipes import list_recipes

    async with async_session_factory() as db:
        return await list_recipes(user_id=str(USER_ID), db=db, **kwargs)


@pytest.mark.asyncio
async def test_q_token_suche_ueber_titel_und_zutaten(daten):
    """'käse spätzle' trotz Umlaut/Reihenfolge; reine Zutatentreffer zaehlen."""
    titel = {r.title for r in await _liste(q="käse spätzle")}
    assert "Käsespätzle mit Röstzwiebeln" in titel

    titel = {r.title for r in await _liste(q="haehnchen")}
    assert "Hähnchen-Curry" in titel

    # 'Kokosmilch' steht nur in den Zutaten, nicht im Titel
    titel = {r.title for r in await _liste(q="kokosmilch")}
    assert titel == {"Hähnchen-Curry"}

    # Umlaut-Normalisierung auch bei Zutaten ('Äpfel' -> 'aepfel')
    titel = {r.title for r in await _liste(q="aepfel")}
    assert titel == {"Apfelmus selbst gemacht"}


@pytest.mark.asyncio
async def test_without_allergens_schliesst_aus(daten):
    titel = {r.title for r in await _liste(without_allergens=["gluten"])}
    assert "Käsespätzle mit Röstzwiebeln" not in titel
    assert "Apfelmus selbst gemacht" in titel

    titel = {r.title for r in await _liste(without_allergens=["milch"])}
    assert "Käsespätzle mit Röstzwiebeln" not in titel
    assert "Hähnchen-Curry" not in titel
    assert "Apfelmus selbst gemacht" in titel

    # Alt-Schreibweise wird kanonisiert
    titel = {r.title for r in await _liste(without_allergens=["laktose"])}
    assert "Hähnchen-Curry" not in titel


@pytest.mark.asyncio
async def test_tags_mehrfach_und_max_time(daten):
    """Mehrere Tags = ALLE muessen passen; max_time = Gesamtzeit."""
    titel = {r.title for r in await _liste(tags=["schnell", "vegetarisch"])}
    assert titel == {"Käsespätzle mit Röstzwiebeln"}

    titel = {r.title for r in await _liste(max_time=30)}
    assert titel == {"Käsespätzle mit Röstzwiebeln", "Apfelmus selbst gemacht"}


@pytest.mark.asyncio
async def test_filter_kombiniert_und_verknuepft(daten):
    # 'käse' trifft Käsespätzle (Titel) und Hähnchen-Curry (Zutat);
    # ohne gluten bleibt nur das Curry.
    titel = {r.title for r in await _liste(q="käse", without_allergens=["gluten"])}
    assert titel == {"Hähnchen-Curry"}
