"""SPR-044: Unbekannte Felder im Swap-Body werden mit 422 abgelehnt.

Vorher fehlte extra="forbid": ein vertipptes Feld (z.B. camelCase `recipeId`)
wurde still verworfen und der Server tauschte zufaellig.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import uuid

import pytest
from pydantic import ValidationError


def test_spr044_unbekanntes_feld_wird_abgelehnt():
    from app.routes.swap import SwapRequest

    with pytest.raises(ValidationError):
        SwapRequest(recipeId=str(uuid.uuid4()))
    with pytest.raises(ValidationError):
        SwapRequest(recipe_ids=[str(uuid.uuid4())])
    ok = SwapRequest(recipe_id=str(uuid.uuid4()))
    assert ok.recipe_id is not None


def test_spr044_route_antwortet_422():
    from fastapi.testclient import TestClient

    from app.core.database import get_db
    from app.core.dependencies import get_current_user_id
    from app.main import app

    async def _fake_db():
        yield None

    app.dependency_overrides[get_db] = _fake_db
    app.dependency_overrides[get_current_user_id] = lambda: str(uuid.uuid4())
    try:
        client = TestClient(app)
        resp = client.post(
            f"/api/v1/plans/{uuid.uuid4()}/slots/{uuid.uuid4()}/swap",
            json={"recipeId": str(uuid.uuid4())},
        )
        assert resp.status_code == 422, resp.text
        assert "extra_forbidden" in resp.text or "Extra inputs" in resp.text
    finally:
        app.dependency_overrides.clear()
