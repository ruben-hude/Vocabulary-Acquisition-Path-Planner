"""Build and load the top-k document graph artifact."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from vocabulary_acquisition_path_planner.models.media import Media
from vocabulary_acquisition_path_planner.models.word_group import excel_path
from vocabulary_acquisition_path_planner.search.document_graph import (
    DEFAULT_DOCUMENT_NEIGHBOR_LIMIT,
    DocumentGraph,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
BOOKS_PATH = PROJECT_ROOT / "data" / "raw" / "gutenberg_books"
GRAPH_PATH = PROJECT_ROOT / "data" / "processed" / "document_graph.json"
GRAPH_FORMAT_VERSION = 2


def source_manifest(
    books_path: Path = BOOKS_PATH,
    word_group_path: Path = excel_path,
) -> dict[str, Any]:
    """Describe the book files and word-family source used to build the graph."""
    books = {}
    for book_path in sorted(books_path.glob("book_*.txt")):
        stat = book_path.stat()
        books[book_path.name] = {
            "size": stat.st_size,
            "mtime_ns": stat.st_mtime_ns,
        }

    word_group_stat = word_group_path.stat()
    return {
        "books": books,
        "word_group_registry": {
            "size": word_group_stat.st_size,
            "mtime_ns": word_group_stat.st_mtime_ns,
        },
    }


def build_document_graph_file(
    books_path: Path = BOOKS_PATH,
    output_path: Path = GRAPH_PATH,
    word_group_path: Path = excel_path,
    neighbor_limit: int = DEFAULT_DOCUMENT_NEIGHBOR_LIMIT,
) -> DocumentGraph:
    """Analyze the corpus and save its sets and symmetric top-k adjacency."""
    book_paths = sorted(books_path.glob("book_*.txt"))
    if not book_paths:
        raise FileNotFoundError(f"No book_*.txt files found in {books_path}")

    documents = {
        book_path.stem.removeprefix("book_"): set(
            Media.from_text_file(book_path).word_group_occurrences
        )
        for book_path in book_paths
    }
    graph = DocumentGraph(documents, neighbor_limit)
    artifact = graph.to_dict()
    artifact["format_version"] = GRAPH_FORMAT_VERSION
    artifact["source_manifest"] = source_manifest(
        books_path,
        word_group_path,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(artifact, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return graph


@lru_cache(maxsize=1)
def load_document_graph() -> DocumentGraph:
    """Load a current precomputed graph, failing clearly if it needs rebuilding."""
    try:
        artifact = json.loads(GRAPH_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise HTTPException(
            status_code=503,
            detail=(
                "The precomputed document graph is unavailable. "
                "Run scripts\\build_document_graph.py first."
            ),
        ) from error
    except json.JSONDecodeError as error:
        raise HTTPException(
            status_code=503,
            detail="The precomputed document graph is invalid; rebuild it.",
        ) from error

    if (
        not isinstance(artifact, dict)
        or artifact.get("format_version") != GRAPH_FORMAT_VERSION
    ):
        raise HTTPException(
            status_code=503,
            detail="The precomputed document graph format is unsupported.",
        )

    try:
        current_manifest = source_manifest()
    except FileNotFoundError as error:
        raise HTTPException(
            status_code=503,
            detail="The document corpus or word-family registry is unavailable.",
        ) from error
    if artifact.get("source_manifest") != current_manifest:
        raise HTTPException(
            status_code=503,
            detail=(
                "The precomputed document graph is stale. "
                "Run scripts\\build_document_graph.py again."
            ),
        )

    try:
        graph = DocumentGraph.from_dict(artifact)
    except (TypeError, ValueError) as error:
        raise HTTPException(
            status_code=503,
            detail="The precomputed document graph is invalid; rebuild it.",
        ) from error
    if graph.neighbor_limit != DEFAULT_DOCUMENT_NEIGHBOR_LIMIT:
        raise HTTPException(
            status_code=503,
            detail=(
                "The document graph uses an unsupported neighbor limit. "
                "Rebuild it with the configured limit."
            ),
        )
    return graph
