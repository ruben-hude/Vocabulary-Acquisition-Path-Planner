import json
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.services import precomputed_document_graph
from vocabulary_acquisition_path_planner.models.media import Media


def test_build_document_graph_file_saves_sets_edges_and_source_manifest(
    tmp_path,
    monkeypatch,
):
    books_path = tmp_path / "books"
    books_path.mkdir()
    (books_path / "book_11.txt").write_text("first", encoding="utf-8")
    (books_path / "book_98.txt").write_text("second", encoding="utf-8")
    word_group_path = tmp_path / "word_groups.xlsx"
    word_group_path.write_text("registry", encoding="utf-8")
    output_path = tmp_path / "processed" / "document_graph.json"
    media_by_name = {
        "book_11.txt": Media({"play": 1, "read": 1}),
        "book_98.txt": Media({"play": 1, "read": 1}),
    }

    def fake_from_text_file(cls, path):
        assert cls is Media
        return media_by_name[Path(path).name]

    monkeypatch.setattr(
        precomputed_document_graph.Media,
        "from_text_file",
        classmethod(fake_from_text_file),
    )
    graph = precomputed_document_graph.build_document_graph_file(
        books_path,
        output_path,
        word_group_path,
    )
    artifact = json.loads(output_path.read_text(encoding="utf-8"))

    assert graph.edges() == (("11", "98", 1.0),)
    assert artifact["documents"] == {
        "11": ["play", "read"],
        "98": ["play", "read"],
    }
    assert artifact["source_manifest"] == (
        precomputed_document_graph.source_manifest(
            books_path,
            word_group_path,
        )
    )
    assert artifact["neighbor_limit"] == 5
    assert "format_version" in artifact


def test_load_document_graph_rejects_stale_source_manifest(
    tmp_path,
    monkeypatch,
):
    graph_path = tmp_path / "document_graph.json"
    graph_path.write_text(
        json.dumps({
            "format_version": precomputed_document_graph.GRAPH_FORMAT_VERSION,
            "neighbor_limit": 5,
            "documents": {"11": ["play"]},
            "adjacency": {"11": {}},
            "source_manifest": {"books": {}, "word_group_registry": {}},
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(precomputed_document_graph, "GRAPH_PATH", graph_path)
    monkeypatch.setattr(
        precomputed_document_graph,
        "source_manifest",
        lambda: {"books": {"book_11.txt": {}}, "word_group_registry": {}},
    )
    precomputed_document_graph.load_document_graph.cache_clear()

    try:
        with pytest.raises(HTTPException, match="stale"):
            precomputed_document_graph.load_document_graph()
    finally:
        precomputed_document_graph.load_document_graph.cache_clear()
