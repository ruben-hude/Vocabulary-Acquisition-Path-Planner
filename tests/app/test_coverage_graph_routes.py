import json
from pathlib import Path
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.models import Preferences
from app.routes import pathhandler
from vocabulary_acquisition_path_planner.models.media import Media
from vocabulary_acquisition_path_planner.search.coverage_graph import (
    CoverageGraph,
    DEFAULT_MIN_COVERAGE,
)


def _client_with_book_data(tmp_path, monkeypatch):
    books_path = tmp_path / "data" / "raw" / "gutenberg_books"
    books_path.mkdir(parents=True)
    for book_id in ("11", "98"):
        (books_path / f"book_{book_id}.txt").write_text(
            "placeholder",
            encoding="utf-8",
        )

    history_path = tmp_path / "data" / "processed" / "reading_history.json"
    history_path.parent.mkdir(parents=True)
    history_path.write_text(
        json.dumps({
            "books": {
                "book_11.txt": {"is_read": True},
                "book_98.txt": {"is_read": False},
            }
        }),
        encoding="utf-8",
    )

    known_families = {f"family-{index}" for index in range(80)}
    target_families = known_families | {
        f"target-only-{index}" for index in range(20)
    }
    media_by_name = {
        "book_11.txt": Media({
            family: 10 for family in known_families
        }),
        "book_98.txt": Media({
            **{family: 1 for family in known_families},
            **{family: 1 for family in target_families - known_families},
        }),
    }

    monkeypatch.setattr(pathhandler, "BOOKS_PATH", books_path)
    monkeypatch.setattr(pathhandler, "READING_HISTORY_PATH", history_path)
    monkeypatch.setattr(
        pathhandler,
        "load_books_metadata",
        lambda: {
            "11": {"word_count": 5000},
            "98": {"word_count": 1200},
        },
    )
    monkeypatch.setattr(
        pathhandler,
        "data_service",
        SimpleNamespace(
            get_preferences=lambda: Preferences(
                genres=[],
                favorite_books=[],
            ),
        ),
    )

    def fake_from_text_file(cls, file_path):
        assert cls is Media
        return media_by_name[Path(file_path).name]

    monkeypatch.setattr(
        pathhandler.Media,
        "from_text_file",
        classmethod(fake_from_text_file),
    )
    app = FastAPI()
    app.include_router(pathhandler.router)
    return TestClient(app)


def test_coverage_graph_route_returns_top_five_directional_edges(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(
        pathhandler,
        "load_coverage_graph",
        lambda: CoverageGraph({
            "11": {
                "12": 0.99,
                "13": 0.98,
                "14": 0.97,
                "15": 0.96,
                "16": 0.95,
                "17": DEFAULT_MIN_COVERAGE,
                "98": 0.84,
                "18": 0.8,
                "19": 0.75,
                "20": 0.7,
                "21": 0.65,
            },
            "12": {},
            "13": {},
            "14": {},
            "15": {},
            "16": {},
            "17": {},
            "18": {},
            "19": {},
            "20": {},
            "21": {},
            "98": {"11": 0.97},
        }),
    )

    with _client_with_book_data(tmp_path, monkeypatch) as client:
        response = client.get("/api/coverage-graph")

    assert response.status_code == 200
    payload = response.json()
    assert payload["neighbor_limit"] == 5
    assert payload["min_coverage"] == DEFAULT_MIN_COVERAGE
    assert payload["links"] == [
        {"source": "11", "target": "12", "coverage": 0.99},
        {"source": "11", "target": "13", "coverage": 0.98},
        {"source": "11", "target": "14", "coverage": 0.97},
        {"source": "11", "target": "15", "coverage": 0.96},
        {"source": "11", "target": "16", "coverage": 0.95},
        {"source": "98", "target": "11", "coverage": 0.97},
    ]
    assert payload["incoming_links"] == [
        {"source": "98", "target": "11", "coverage": 0.97},
        {"source": "11", "target": "12", "coverage": 0.99},
        {"source": "11", "target": "13", "coverage": 0.98},
        {"source": "11", "target": "14", "coverage": 0.97},
        {"source": "11", "target": "15", "coverage": 0.96},
        {"source": "11", "target": "16", "coverage": 0.95},
        {
            "source": "11",
            "target": "17",
            "coverage": DEFAULT_MIN_COVERAGE,
        },
    ]


def test_coverage_graph_route_returns_five_best_incoming_edges(
    tmp_path,
    monkeypatch,
):
    source_scores = {
        "11": 0.99,
        "12": 0.98,
        "13": 0.97,
        "14": 0.96,
        "15": 0.95,
        "16": 0.94,
        "17": 0.93,
        "18": 0.89,
    }
    scores = {
        source_id: {"98": coverage}
        for source_id, coverage in source_scores.items()
    }
    scores["98"] = {}
    monkeypatch.setattr(
        pathhandler,
        "load_coverage_graph",
        lambda: CoverageGraph(scores),
    )

    with _client_with_book_data(tmp_path, monkeypatch) as client:
        response = client.get("/api/coverage-graph")

    assert response.status_code == 200
    assert [
        link
        for link in response.json()["incoming_links"]
        if link["target"] == "98"
    ] == [
        {"source": "11", "target": "98", "coverage": 0.99},
        {"source": "12", "target": "98", "coverage": 0.98},
        {"source": "13", "target": "98", "coverage": 0.97},
        {"source": "14", "target": "98", "coverage": 0.96},
        {"source": "15", "target": "98", "coverage": 0.95},
    ]


def test_coverage_graph_route_includes_edges_at_the_threshold(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(
        pathhandler,
        "load_coverage_graph",
        lambda: CoverageGraph({
            "11": {
                "12": DEFAULT_MIN_COVERAGE,
                "98": DEFAULT_MIN_COVERAGE - 0.01,
            },
            "12": {},
            "98": {},
        }),
    )

    with _client_with_book_data(tmp_path, monkeypatch) as client:
        response = client.get("/api/coverage-graph")

    assert response.status_code == 200
    assert response.json()["links"] == [
        {
            "source": "11",
            "target": "12",
            "coverage": DEFAULT_MIN_COVERAGE,
        },
    ]


def test_coverage_graph_returns_symmetric_layout_links_without_extra_arrows(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(
        pathhandler,
        "load_coverage_graph",
        lambda: CoverageGraph({
            "11": {"98": 0.81},
            "98": {"11": 0.49},
        }),
    )

    with _client_with_book_data(tmp_path, monkeypatch) as client:
        response = client.get("/api/coverage-graph")

    assert response.status_code == 200
    assert response.json()["links"] == []
    assert response.json()["incoming_links"] == []
    assert response.json()["layout_links"] == [
        {
            "source": "11",
            "target": "98",
            "similarity": 0.63,
        },
    ]


def test_coverage_path_uses_precomputed_scores_without_reading_history(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(
        pathhandler,
        "load_coverage_graph",
        lambda: CoverageGraph({
            "11": {"98": 0.84, "12": 0.95, "13": 0.96},
            "12": {"98": 0.96},
            "13": {"98": 0.95},
            "98": {},
        }),
    )
    with _client_with_book_data(tmp_path, monkeypatch) as client:
        monkeypatch.setattr(
            pathhandler,
            "load_books_metadata",
            lambda: {
                "11": {"word_count": 5000},
                "12": {"word_count": 100},
                "13": {"word_count": 10},
                "98": {"word_count": 1000},
            },
        )
        books_path = tmp_path / "data" / "raw" / "gutenberg_books"
        (books_path / "book_12.txt").write_text("placeholder", encoding="utf-8")
        (books_path / "book_13.txt").write_text("placeholder", encoding="utf-8")
        response = client.get("/api/coverage-path/11/98?k=2")
        lower_threshold_response = client.get(
            "/api/coverage-path/11/98?k=2&min_coverage=0.8"
        )

    assert response.status_code == 200
    assert response.json() == {
        "source_id": "11",
        "target_id": "98",
        "min_coverage": DEFAULT_MIN_COVERAGE,
        "paths": [
            {
                "book_ids": ["11", "13", "98"],
                "coverages": [0.96, 0.95],
                "minimum_coverage": 0.95,
                "word_count": 1010,
                "transition_count": 2,
            },
            {
                "book_ids": ["11", "12", "98"],
                "coverages": [0.95, 0.96],
                "minimum_coverage": 0.95,
                "word_count": 1100,
                "transition_count": 2,
            },
        ],
    }
    assert lower_threshold_response.status_code == 200
    assert lower_threshold_response.json()["min_coverage"] == 0.8
    assert len(lower_threshold_response.json()["paths"]) == 2


def test_saved_preference_controls_graph_and_path_defaults(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(
        pathhandler,
        "load_coverage_graph",
        lambda: CoverageGraph({
            "11": {"98": 0.84},
            "98": {},
        }),
    )

    with _client_with_book_data(tmp_path, monkeypatch) as client:
        monkeypatch.setattr(
            pathhandler,
            "data_service",
            SimpleNamespace(
                get_preferences=lambda: Preferences(
                    genres=[],
                    favorite_books=[],
                    min_coverage=0.8,
                ),
            ),
        )
        graph_response = client.get("/api/coverage-graph")
        path_response = client.get("/api/coverage-path/11/98")

    assert graph_response.status_code == 200
    assert graph_response.json()["min_coverage"] == 0.8
    assert graph_response.json()["links"] == [
        {"source": "11", "target": "98", "coverage": 0.84},
    ]
    assert path_response.status_code == 200
    assert path_response.json()["min_coverage"] == 0.8
    assert path_response.json()["paths"][0]["coverages"] == [0.84]


def test_coverage_graph_response_cache_respects_minimum_coverage(
    tmp_path,
    monkeypatch,
):
    graph = CoverageGraph({
        "11": {"98": 0.84},
        "98": {},
    })
    current_minimum = [0.95]
    monkeypatch.setattr(
        pathhandler,
        "load_coverage_graph",
        lambda: graph,
    )
    with _client_with_book_data(tmp_path, monkeypatch) as client:
        monkeypatch.setattr(
            pathhandler,
            "data_service",
            SimpleNamespace(
                get_preferences=lambda: Preferences(
                    genres=[],
                    favorite_books=[],
                    min_coverage=current_minimum[0],
                ),
            ),
        )
        strict_response = client.get("/api/coverage-graph")
        current_minimum[0] = 0.8
        relaxed_response = client.get("/api/coverage-graph")

    assert strict_response.json()["links"] == []
    assert relaxed_response.json()["links"] == [
        {"source": "11", "target": "98", "coverage": 0.84},
    ]


def test_profile_coverage_path_starts_from_known_vocabulary_and_caches_scores(
    tmp_path,
    monkeypatch,
):
    calls = []

    def fake_from_text_file(cls, file_path):
        assert cls is Media
        calls.append(Path(file_path).name)
        return {
            "book_11.txt": Media({
                f"family-{index}": 10 for index in range(80)
            }),
            "book_98.txt": Media({
                **{f"family-{index}": 1 for index in range(80)},
                **{f"target-only-{index}": 1 for index in range(20)},
            }),
        }[Path(file_path).name]

    monkeypatch.setattr(
        pathhandler,
        "load_coverage_graph",
        lambda: CoverageGraph({
            "11": {"98": 0.95},
            "98": {"11": 0.91},
        }),
    )
    monkeypatch.setattr(
        pathhandler,
        "load_books_metadata",
        lambda: {
            "11": {"word_count": 5000},
            "98": {"word_count": 1200},
        },
    )

    with _client_with_book_data(tmp_path, monkeypatch) as client:
        monkeypatch.setattr(
            pathhandler.Media,
            "from_text_file",
            classmethod(fake_from_text_file),
        )
        response = client.get("/api/coverage-path/98?min_coverage=0.8")
        default_response = client.get("/api/coverage-path/98")
        repeated_response = client.get("/api/coverage-path/98?min_coverage=0.8")
        history_path = (
            tmp_path / "data" / "processed" / "reading_history.json"
        )
        history_path.write_text(
            json.dumps({
                "books": {
                    "book_11.txt": {"is_read": False},
                    "book_98.txt": {"is_read": True},
                }
            }),
            encoding="utf-8",
        )
        updated_profile_response = client.get(
            "/api/coverage-path/11?min_coverage=0.8"
        )

    expected = {
        "target_id": "98",
        "min_coverage": 0.8,
        "paths": [{
            "book_ids": ["98"],
            "profile_coverage": 0.8,
            "coverages": [],
            "word_count": 1200,
            "transition_count": 1,
            "minimum_coverage": 0.8,
        }],
    }
    assert response.status_code == 200
    assert response.json() == expected
    assert default_response.status_code == 200
    assert default_response.json()["min_coverage"] == DEFAULT_MIN_COVERAGE
    assert default_response.json()["paths"] == []
    assert repeated_response.json() == expected
    assert updated_profile_response.status_code == 200
    assert updated_profile_response.json()["paths"] == []
    assert sorted(calls) == ["book_11.txt", "book_98.txt"]
