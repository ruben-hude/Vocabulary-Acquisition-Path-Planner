import json

import pytest
from fastapi import HTTPException

from app.services import precomputed_coverage_graph
from app.services.precomputed_coverage_graph import build_coverage_graph_file


def test_builder_filters_scores_to_current_books_and_saves_manifest(tmp_path):
    books_path = tmp_path / "books"
    books_path.mkdir()
    for book_id in ("1", "2"):
        (books_path / f"book_{book_id}.txt").write_text(
            "book",
            encoding="utf-8",
        )

    similarities_path = tmp_path / "similarities.json"
    similarities_path.write_text(
        json.dumps({
            "1": {"2": 0.75, "3": 0.25},
            "2": {"1": 0.5, "3": 0.2},
            "3": {"1": 0.9, "2": 0.8},
        }),
        encoding="utf-8",
    )
    word_group_path = tmp_path / "word_groups.xlsx"
    word_group_path.write_text("registry", encoding="utf-8")
    output_path = tmp_path / "processed" / "coverage_graph.json"

    graph = build_coverage_graph_file(
        books_path,
        similarities_path,
        output_path,
        word_group_path,
    )
    artifact = json.loads(output_path.read_text(encoding="utf-8"))

    assert set(graph.scores) == {"1", "2"}
    assert graph.scores == {"1": {"2": 0.75}, "2": {"1": 0.5}}
    assert set(artifact["scores"]) == {"1", "2"}
    assert set(artifact["scores"]["1"]) == {"2"}
    assert set(artifact["source_manifest"]["books"]) == {
        "book_1.txt",
        "book_2.txt",
    }


def test_loader_rejects_graph_after_its_sources_change(tmp_path, monkeypatch):
    books_path = tmp_path / "books"
    books_path.mkdir()
    for book_id in ("1", "2"):
        (books_path / f"book_{book_id}.txt").write_text(
            "book",
            encoding="utf-8",
        )

    similarities_path = tmp_path / "similarities.json"
    similarities_path.write_text(
        json.dumps({"1": {"2": 0.75}, "2": {"1": 0.5}}),
        encoding="utf-8",
    )
    word_group_path = tmp_path / "word_groups.xlsx"
    word_group_path.write_text("registry", encoding="utf-8")
    output_path = tmp_path / "processed" / "coverage_graph.json"
    build_coverage_graph_file(
        books_path,
        similarities_path,
        output_path,
        word_group_path,
    )

    monkeypatch.setattr(precomputed_coverage_graph, "BOOKS_PATH", books_path)
    monkeypatch.setattr(
        precomputed_coverage_graph,
        "SIMILARITIES_PATH",
        similarities_path,
    )
    monkeypatch.setattr(precomputed_coverage_graph, "GRAPH_PATH", output_path)
    monkeypatch.setattr(precomputed_coverage_graph, "excel_path", word_group_path)
    precomputed_coverage_graph.load_coverage_graph.cache_clear()
    try:
        assert len(precomputed_coverage_graph.load_coverage_graph().scores) == 2

        (books_path / "book_1.txt").write_text("changed", encoding="utf-8")
        precomputed_coverage_graph.load_coverage_graph.cache_clear()
        with pytest.raises(HTTPException, match="stale"):
            precomputed_coverage_graph.load_coverage_graph()
    finally:
        precomputed_coverage_graph.load_coverage_graph.cache_clear()
