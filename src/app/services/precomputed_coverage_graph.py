"""Build and load the corpus-specific directional coverage graph."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from vocabulary_acquisition_path_planner.models.word_group import excel_path
from vocabulary_acquisition_path_planner.search.coverage_graph import (
    CoverageGraph,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
BOOKS_PATH = PROJECT_ROOT / "data" / "raw" / "gutenberg_books"
SIMILARITIES_PATH = PROJECT_ROOT / "data" / "raw" / "similarity_books.json"
GRAPH_PATH = PROJECT_ROOT / "data" / "processed" / "coverage_graph.json"
GRAPH_FORMAT_VERSION = 1


def source_manifest(
    books_path: Path = BOOKS_PATH,
    word_group_path: Path = excel_path,
    similarities_path: Path = SIMILARITIES_PATH,
) -> dict[str, Any]:
    """Describe the book files and word-family source used by the graph."""
    books = {}
    for book_path in sorted(books_path.glob("book_*.txt")):
        stat = book_path.stat()
        books[book_path.name] = {
            "size": stat.st_size,
            "mtime_ns": stat.st_mtime_ns,
        }

    word_group_stat = word_group_path.stat()
    similarities_stat = similarities_path.stat()
    return {
        "books": books,
        "word_group_registry": {
            "size": word_group_stat.st_size,
            "mtime_ns": word_group_stat.st_mtime_ns,
        },
        "similarities": {
            "size": similarities_stat.st_size,
            "mtime_ns": similarities_stat.st_mtime_ns,
        },
    }


def build_coverage_graph_file(
    books_path: Path = BOOKS_PATH,
    similarities_path: Path = SIMILARITIES_PATH,
    output_path: Path = GRAPH_PATH,
    word_group_path: Path = excel_path,
) -> CoverageGraph:
    """Filter the precomputed matrix to the current corpus and save it."""
    book_ids = {
        path.stem.removeprefix("book_")
        for path in books_path.glob("book_*.txt")
    }
    if not book_ids:
        raise FileNotFoundError(f"No book_*.txt files found in {books_path}")

    similarities = json.loads(similarities_path.read_text(encoding="utf-8"))
    missing_rows = book_ids - similarities.keys()
    if missing_rows:
        raise ValueError(
            "Precomputed similarities are missing corpus books: "
            f"{sorted(missing_rows)}. Rebuild them with "
            "scripts/booksimilaritytoJSON.py."
        )

    scores = {}
    for source_id in sorted(book_ids):
        source_row = similarities[source_id]
        missing_targets = book_ids - source_row.keys() - {source_id}
        if missing_targets:
            raise ValueError(
                f"Precomputed similarities for book {source_id} are incomplete."
            )
        scores[source_id] = {
            target_id: source_row[target_id]
            for target_id in sorted(book_ids - {source_id})
        }

    graph = CoverageGraph(scores)
    artifact = {
        "format_version": GRAPH_FORMAT_VERSION,
        "source_manifest": source_manifest(
            books_path,
            word_group_path,
            similarities_path,
        ),
        "scores": scores,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(artifact, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    return graph


@lru_cache(maxsize=1)
def load_coverage_graph() -> CoverageGraph:
    """Load a current precomputed graph, failing clearly if it needs rebuilding."""
    try:
        artifact = json.loads(GRAPH_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise HTTPException(
            status_code=503,
            detail=(
                "The precomputed coverage graph is unavailable. "
                "Run scripts/build_coverage_graph.py first."
            ),
        ) from error
    except json.JSONDecodeError as error:
        raise HTTPException(
            status_code=503,
            detail="The precomputed coverage graph is invalid; rebuild it.",
        ) from error

    if (
        not isinstance(artifact, dict)
        or artifact.get("format_version") != GRAPH_FORMAT_VERSION
    ):
        raise HTTPException(
            status_code=503,
            detail="The precomputed coverage graph format is unsupported.",
        )

    try:
        current_manifest = source_manifest(
            BOOKS_PATH,
            excel_path,
            SIMILARITIES_PATH,
        )
    except FileNotFoundError as error:
        raise HTTPException(
            status_code=503,
            detail="The document corpus or word-family registry is unavailable.",
        ) from error
    if artifact.get("source_manifest") != current_manifest:
        raise HTTPException(
            status_code=503,
            detail=(
                "The precomputed coverage graph is stale. "
                "Run scripts/build_coverage_graph.py again."
            ),
        )

    current_book_ids = {
        path.stem.removeprefix("book_")
        for path in BOOKS_PATH.glob("book_*.txt")
    }
    scores = artifact.get("scores")
    if (
        not isinstance(scores, dict)
        or set(scores) != current_book_ids
        or any(
            not isinstance(row, dict)
            or set(row) != current_book_ids - {source_id}
            for source_id, row in scores.items()
        )
    ):
        raise HTTPException(
            status_code=503,
            detail="The precomputed coverage graph is incomplete; rebuild it.",
        )

    try:
        graph = CoverageGraph(scores)
    except (TypeError, ValueError) as error:
        raise HTTPException(
            status_code=503,
            detail="The precomputed coverage graph is invalid; rebuild it.",
        ) from error
    return graph
