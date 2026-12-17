import hashlib
import io
import json
import tarfile

import pytest

from app.services import precomputed_coverage_graph
import scripts.initialize_data_bundle as data_bundle_initializer
from app.services import precomputed_coverage_graph
from scripts.initialize_data_bundle import _validate_archive
from scripts.package_data_bundle import create_data_bundle


def _write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def test_data_bundle_includes_local_books_and_matching_metadata(
    tmp_path,
    monkeypatch,
):
    data_dir = tmp_path / "data"
    books_dir = data_dir / "raw" / "gutenberg_books"
    books_dir.mkdir(parents=True)
    (books_dir / "book_1.txt").write_text("one", encoding="utf-8")
    (books_dir / "book_2.txt").write_text("two", encoding="utf-8")
    _write_json(
        data_dir / "books_metadata.json",
        {"1": {"title": "One"}, "2": {"title": "Two"}, "3": {"title": "Not local"}},
    )
    _write_json(
        data_dir / "raw" / "similarity_books.json",
        {"1": {"2": 0.5}, "2": {"1": 0.75}, "3": {"1": 0.1}},
    )
    _write_json(
        data_dir / "processed" / "coverage_graph.json",
        {
            "format_version": 1,
            "source_manifest": {},
            "scores": {"1": {"2": 0.5}, "2": {"1": 0.75}},
        },
    )
    registry = data_dir / "BNC_COCA_lists.xlsx"
    registry.write_bytes(b"test registry")
    archive_path = tmp_path / "bundle.tar.gz"
    manifest_path = tmp_path / "manifest.json"

    manifest = create_data_bundle(
        data_dir,
        archive_path,
        manifest_path,
        "https://example.com/bundle.tar.gz",
    )

    assert manifest["book_count"] == 2
    assert manifest["sha256"] == hashlib.sha256(archive_path.read_bytes()).hexdigest()
    assert json.loads(manifest_path.read_text(encoding="utf-8")) == manifest
    with tarfile.open(archive_path, "r:gz") as archive:
        contents = {
            member.name: archive.extractfile(member).read()
            for member in archive.getmembers()
        }

    metadata = json.loads(contents["data/books_metadata.json"])
    similarities = json.loads(contents["data/raw/similarity_books.json"])
    assert set(metadata) == {"1", "2"}
    assert set(similarities) == {"1", "2"}
    assert set(similarities["1"]) == {"2"}
    assert set(similarities["2"]) == {"1"}
    assert "data/raw/gutenberg_books/book_1.txt" in contents
    assert "data/raw/gutenberg_books/book_2.txt" in contents

    staging_dir = tmp_path / "staging"
    staging_dir.mkdir()
    bundle_data_dir, count = _validate_archive(archive_path, staging_dir, 2)
    assert count == 2
    assert (bundle_data_dir / "raw" / "gutenberg_books" / "book_1.txt").read_text(
        encoding="utf-8"
    ) == "one"

    install_data_dir = tmp_path / "install-data"
    old_books_dir = install_data_dir / "raw" / "gutenberg_books"
    old_books_dir.mkdir(parents=True)
    (old_books_dir / "book_99.txt").write_text("old", encoding="utf-8")
    (install_data_dir / "processed").mkdir()
    (install_data_dir / "processed" / "profile.json").write_text(
        '{"name": "Existing"}', encoding="utf-8"
    )
    (install_data_dir / "processed" / "reading_history.json").write_text(
        '{"books": {"book_99.txt": {"is_read": true}}}',
        encoding="utf-8",
    )
    monkeypatch.setattr(data_bundle_initializer, "DATA_DIR", install_data_dir)
    assert data_bundle_initializer._install_bundle(bundle_data_dir, True) == 2
    assert {
        path.name
        for path in (install_data_dir / "raw" / "gutenberg_books").glob("*.txt")
    } == {"book_1.txt", "book_2.txt"}
    assert json.loads(
        (install_data_dir / "processed" / "profile.json").read_text(
            encoding="utf-8"
        )
    ) == {"name": "Existing"}
    assert json.loads(
        (install_data_dir / "processed" / "reading_history.json").read_text(
            encoding="utf-8"
        )
    )["books"]["book_99.txt"]["is_read"] is True
    graph_artifact = json.loads(
        (install_data_dir / "processed" / "coverage_graph.json").read_text(
            encoding="utf-8"
        )
    )
    assert set(graph_artifact["scores"]) == {"1", "2"}
    assert graph_artifact["source_manifest"] == (
        precomputed_coverage_graph.source_manifest(
            books_path=install_data_dir / "raw" / "gutenberg_books",
            word_group_path=install_data_dir / "BNC_COCA_lists.xlsx",
            similarities_path=(
                install_data_dir / "raw" / "similarity_books.json"
            ),
        )
    )
    monkeypatch.setattr(
        precomputed_coverage_graph,
        "BOOKS_PATH",
        install_data_dir / "raw" / "gutenberg_books",
    )
    monkeypatch.setattr(
        precomputed_coverage_graph,
        "GRAPH_PATH",
        install_data_dir / "processed" / "coverage_graph.json",
    )
    monkeypatch.setattr(
        precomputed_coverage_graph,
        "SIMILARITIES_PATH",
        install_data_dir / "raw" / "similarity_books.json",
    )
    monkeypatch.setattr(
        precomputed_coverage_graph,
        "excel_path",
        install_data_dir / "BNC_COCA_lists.xlsx",
    )
    precomputed_coverage_graph.load_coverage_graph.cache_clear()
    assert set(precomputed_coverage_graph.load_coverage_graph().scores) == {
        "1",
        "2",
    }
    precomputed_coverage_graph.load_coverage_graph.cache_clear()


def test_data_bundle_rejects_path_traversal(tmp_path):
    archive_path = tmp_path / "unsafe.tar.gz"
    with tarfile.open(archive_path, "w:gz") as archive:
        member = tarfile.TarInfo("../outside.txt")
        member.size = len(b"unsafe")
        archive.addfile(member, io.BytesIO(b"unsafe"))

    with pytest.raises(ValueError, match="Unsafe or duplicate"):
        _validate_archive(archive_path, tmp_path / "stage", expected_count=1)
