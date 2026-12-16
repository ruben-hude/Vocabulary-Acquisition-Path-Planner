import json
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routes import profilehandler
from app.services import real_data
from vocabulary_acquisition_path_planner.search.coverage_graph import (
    DEFAULT_MIN_COVERAGE,
)


def test_minimum_coverage_preference_is_persisted_and_legacy_data_defaults(
    tmp_path,
    monkeypatch,
):
    preferences_path = tmp_path / "user_preferences.json"
    preferences_path.write_text(
        json.dumps({"genres": ["Classics"], "favorite_books": []}),
        encoding="utf-8",
    )
    monkeypatch.setattr(real_data, "PREFS_PATH", preferences_path)

    preferences = real_data.get_preferences()
    assert preferences.min_coverage == DEFAULT_MIN_COVERAGE

    preferences.min_coverage = 0.82
    real_data.save_preferences(preferences)

    assert real_data.get_preferences() == preferences


def test_preferences_api_saves_minimum_coverage(monkeypatch):
    saved_preferences = {}
    data_service = SimpleNamespace(
        get_preferences=lambda: saved_preferences["preferences"],
        save_preferences=lambda preferences: saved_preferences.update(
            preferences=preferences
        ) or preferences,
    )
    monkeypatch.setattr(profilehandler, "data_service", data_service)
    app = FastAPI()
    app.include_router(profilehandler.router)

    with TestClient(app) as client:
        response = client.put(
            "/api/preferences",
            json={
                "genres": ["Classics"],
                "favorite_books": [],
                "min_coverage": 0.82,
            },
        )
        saved_response = client.get("/api/preferences")

    assert response.status_code == 200
    assert response.json()["min_coverage"] == 0.82
    assert saved_response.status_code == 200
    assert saved_response.json()["min_coverage"] == 0.82
