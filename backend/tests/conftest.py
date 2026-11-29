"""Pytest-Konfiguration und gemeinsame Fixtures.

T-03: Die Tests liefen gegen dieselbe Datenbank wie der Handbetrieb
(sprossa_test mit 477 echten Rezepten und echten Plaenen). Ein Test sah damit
Daten eines anderen, und welcher Test scheiterte, war zufaellig - in fuenf
Laeufen 6/6, 2/6, 1/6, 1/6 und 3/6 gruen. Ein Test, dessen Ergebnis von der
Reihenfolge abhaengt, prueft nichts.

Jetzt: eigene, leere Datenbank `sprossa_pytest`, pro Sitzung angelegt und
wieder verworfen.
"""
import os
from urllib.parse import urlsplit, urlunsplit

# Muss VOR dem Import der App-Module gesetzt sein, damit die DB-Engine
# mit NullPool (frische Connection pro Event-Loop) erzeugt wird.
os.environ.setdefault("MM_TESTING", "true")


def _test_urls() -> tuple[str, str]:
    """Leitet die Test-Datenbank-URLs aus der konfigurierten ab."""
    basis = os.environ.get("MM_DATABASE_URL", "")
    if not basis:
        from dotenv import dotenv_values

        env = dotenv_values(os.path.join(os.path.dirname(__file__), "..", ".env"))
        basis = env.get("MM_DATABASE_URL", "")
    teile = urlsplit(basis)
    async_url = urlunsplit((teile.scheme, teile.netloc, "/sprossa_pytest", teile.query, ""))
    sync_url = urlunsplit(("postgresql", teile.netloc, "/sprossa_pytest", "", ""))
    return async_url, sync_url


_TEST_DB_ASYNC, _TEST_DB_SYNC = _test_urls()
os.environ["MM_DATABASE_URL"] = _TEST_DB_ASYNC
os.environ["MM_DATABASE_URL_SYNC"] = _TEST_DB_SYNC

import uuid  # noqa: E402

import pytest  # noqa: E402

from app.services.plan_generator import GeneratorConfig  # noqa: E402


def _admin_url() -> str:
    teile = urlsplit(_TEST_DB_SYNC)
    return urlunsplit((teile.scheme, teile.netloc, "/postgres", "", ""))


@pytest.fixture(scope="session", autouse=True)
def _testdatenbank():
    """Legt die leere Test-Datenbank an und verwirft sie am Ende."""
    from sqlalchemy import create_engine, text

    from app.models.database import Base

    admin = create_engine(_admin_url(), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text("DROP DATABASE IF EXISTS sprossa_pytest"))
        c.execute(text("CREATE DATABASE sprossa_pytest"))
    admin.dispose()

    engine = create_engine(_TEST_DB_SYNC)
    Base.metadata.create_all(engine)
    yield
    engine.dispose()

    admin = create_engine(_admin_url(), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text("DROP DATABASE IF EXISTS sprossa_pytest"))
    admin.dispose()


@pytest.fixture
def sample_household_id() -> uuid.UUID:
    return uuid.UUID("00000000-0000-0000-0000-000000000001")


@pytest.fixture
def sample_member_ids() -> list[uuid.UUID]:
    return [
        uuid.UUID("00000000-0000-0000-0000-000000000010"),  # Erwachsener
        uuid.UUID("00000000-0000-0000-0000-000000000011"),  # Kind
    ]


@pytest.fixture
def sample_recipe_ids() -> list[uuid.UUID]:
    """6 Rezepte für einen Monatsplan (reicht für 4 Wochen mit CookOnce)."""
    return [
        uuid.UUID("00000000-0000-0000-0000-000000000100"),
        uuid.UUID("00000000-0000-0000-0000-000000000101"),
        uuid.UUID("00000000-0000-0000-0000-000000000102"),
        uuid.UUID("00000000-0000-0000-0000-000000000103"),
        uuid.UUID("00000000-0000-0000-0000-000000000104"),
        uuid.UUID("00000000-0000-0000-0000-000000000105"),
    ]


@pytest.fixture
def basic_config(sample_household_id, sample_member_ids, sample_recipe_ids) -> GeneratorConfig:
    return GeneratorConfig(
        household_id=sample_household_id,
        month=3,
        year=2025,
        member_ids=sample_member_ids,
        recipe_ids=sample_recipe_ids,
        cook_once_eat_twice_count=2,
        meals_per_week=5,
        include_breakfast=False,
        focus_tags=["schnell", "familie"],
    )