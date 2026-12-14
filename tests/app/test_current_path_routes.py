from fastapi.testclient import TestClient

from app.services import real_data
from app.main import app
from app.routes import profilehandler


def test_selected_directional_path_is_saved_and_loaded(tmp_path, monkeypatch):
    monkeypatch.setattr(
        real_data, "CURRENT_PATH_PATH", tmp_path / "current_path.json"
    )
    monkeypatch.setattr(profilehandler, "data_service", real_data)
    path = {
        "target_id": "22",
        "book_ids": ["11", "22"],
        "profile_coverage": 0.95,
        "coverages": [0.92],
        "minimum_coverage": 0.92,
    }

    with TestClient(app) as client:
        initial = client.get("/api/current-path")
        saved = client.put("/api/current-path", json=path)
        loaded = client.get("/api/current-path")

    assert initial.status_code == 200
    assert initial.json() is None
    assert saved.status_code == 200
    assert saved.json() == path
    assert loaded.status_code == 200
    assert loaded.json() == path


def test_selected_directional_path_rejects_mismatched_target():
    path = {
        "target_id": "99",
        "book_ids": ["11", "22"],
        "profile_coverage": 0.95,
        "coverages": [0.92],
        "minimum_coverage": 0.92,
    }

    with TestClient(app) as client:
        response = client.put("/api/current-path", json=path)

    assert response.status_code == 422
