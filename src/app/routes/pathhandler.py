import heapq
import json
import random
from functools import lru_cache
from math import sqrt
from pathlib import Path
from typing import Annotated, Mapping

from fastapi import APIRouter, HTTPException, Query

from vocabulary_acquisition_path_planner.models.learner_vocabulary import (
    LearnerVocabulary,
)
from vocabulary_acquisition_path_planner.models.media import Media
from app.services.data_provider import data_service
from app.services.precomputed_coverage_graph import load_coverage_graph
from vocabulary_acquisition_path_planner.search.coverage_graph import (
    CoverageGraph,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
BOOKS_PATH = PROJECT_ROOT / "data" / "raw" / "gutenberg_books" # Path to the folder containing the books
BOOKS_METADATA_PATH = PROJECT_ROOT / "data" / "books_metadata.json"
READING_HISTORY_PATH = PROJECT_ROOT / "data" / "processed" / "reading_history.json"

router = APIRouter(prefix="/api", tags=["path"])
EXPLORATION_BOOK_LIMIT = 20
LAYOUT_NEIGHBOR_LIMIT = 5


@router.get("/books")
def get_books():
    """
    Return downloaded books with their metadata titles and local paths.
    """
    metadata = load_books_metadata()
    books = []
    for file in sorted(BOOKS_PATH.glob("book_*.txt")):
        book_id = file.stem.removeprefix("book_")
        book_metadata = metadata.get(book_id)
        if book_metadata is None:
            continue
        if (
            not isinstance(book_metadata.get("title"), str)
            or not isinstance(book_metadata.get("author"), str)
        ):
            raise HTTPException(
                status_code=503,
                detail=f"Book metadata is unavailable for book {book_id}.",
            )
        books.append({
            "id": book_id,
            "name": file.stem,
            "title": book_metadata["title"],
            "author": book_metadata["author"],
            "path": file.relative_to(PROJECT_ROOT).as_posix(),
        })
    return {"books": books}


@router.get("/exploration-books")
def get_exploration_books():
    """Return a random sample of metadata-backed books for exploration."""
    metadata = load_books_metadata()
    book_ids = list(metadata)
    random.shuffle(book_ids)
    books = []
    for book_id in book_ids:
        file = BOOKS_PATH / f"book_{book_id}.txt"
        if not file.is_file():
            continue
        book_metadata = metadata[book_id]
        if (
            not isinstance(book_metadata.get("title"), str)
            or not isinstance(book_metadata.get("author"), str)
        ):
            raise HTTPException(
                status_code=503,
                detail=f"Book metadata is unavailable for book {book_id}.",
            )

        books.append({
            "id": book_id,
            "name": file.stem,
            "title": book_metadata["title"],
            "author": book_metadata["author"],
            "path": file.relative_to(PROJECT_ROOT).as_posix(),
        })
        if len(books) == EXPLORATION_BOOK_LIMIT:
            break

    return {"books": books}


@lru_cache(maxsize=1)
def load_books_metadata() -> dict[str, dict[str, object]]:
    """Load book metadata once per server process."""
    try:
        return json.loads(BOOKS_METADATA_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise HTTPException(
            status_code=503,
            detail="Book metadata is unavailable.",
        ) from error


@router.get("/book/{id}")
def get_book(id: int):
    """
    Return a specific book's metadata and content.
    """
    book_path = BOOKS_PATH / f"book_{id}.txt"
    if not book_path.exists():
        raise HTTPException(status_code=404, detail="Book not found")

    book_metadata = load_books_metadata().get(str(id))
    if (
        book_metadata is None
        or not isinstance(book_metadata.get("title"), str)
        or not isinstance(book_metadata.get("author"), str)
    ):
        raise HTTPException(
            status_code=503,
            detail=f"Book metadata is unavailable for book {id}.",
        )

    date = (
        book_metadata.get("first_publish_year")
        or book_metadata.get("release_date")
        or book_metadata.get("gutenberg_release_date")
    )
    content = book_path.read_text(encoding="utf-8")
    return {
        "id": id,
        "name": book_metadata["title"],
        "date": date,
        "author": book_metadata["author"],
        "description": book_metadata.get("description") or None,
        "cover_url": book_cover_url(book_metadata),
        "content": content,
    }


def book_cover_url(book_metadata: dict) -> str | None:
    """Return the cover URL stored in the metadata, or the Gutenberg one."""
    if book_metadata.get("cover_url"):
        return book_metadata["cover_url"]
    gutenberg_id = book_metadata.get("gutenberg_id")
    if gutenberg_id:
        return (
            f"https://www.gutenberg.org/cache/epub/{gutenberg_id}/"
            f"pg{gutenberg_id}.cover.medium.jpg"
        )
    return None

@router.get("/book-info/{id}")
def get_book_info(id: int):
    """
    Return a book's metadata for the description window (no text content).
    """
    book_metadata = load_books_metadata().get(str(id))
    if (
        book_metadata is None
        or not isinstance(book_metadata.get("title"), str)
        or not isinstance(book_metadata.get("author"), str)
    ):
        raise HTTPException(status_code=404, detail="Book not found")

    date = (
        book_metadata.get("first_publish_year")
        or book_metadata.get("release_date")
        or book_metadata.get("gutenberg_release_date")
    )
    if date in ("Unknown", "Inconnue"):
        date = None
    return {
        "id": id,
        "title": book_metadata["title"],
        "author": book_metadata["author"],
        "date": date,
        "word_count": book_metadata.get("word_count"),
        "gutenberg_id": book_metadata.get("gutenberg_id"),
        "description": book_metadata.get("description") or None,
        "cover_url": book_cover_url(book_metadata),
    }

@router.get("/coverage-graph")
def get_coverage_graph():
    """Return displayed transitions and invisible similarity layout links."""
    graph = load_coverage_graph()
    min_coverage = data_service.get_preferences().min_coverage
    return _coverage_graph_response(graph, min_coverage)


@lru_cache(maxsize=8)
def _coverage_graph_response(
    graph: CoverageGraph,
    min_coverage: float,
) -> dict[str, object]:
    neighbor_limit = 5
    incoming_by_target = {target_id: [] for target_id in graph.scores}
    links = []
    for source_id in sorted(graph.scores):
        eligible_neighbors = [
            (target_id, coverage)
            for target_id, coverage in graph.scores[source_id].items()
            if coverage >= min_coverage
        ]
        for target_id, coverage in eligible_neighbors:
            incoming_by_target[target_id].append((source_id, coverage))
        links.extend(
            {
                "source": source_id,
                "target": target_id,
                "coverage": coverage,
            }
            for target_id, coverage in heapq.nsmallest(
                neighbor_limit,
                eligible_neighbors,
                key=lambda edge: (-edge[1], edge[0]),
            )
        )

    incoming_links = [
        {
            "source": source_id,
            "target": target_id,
            "coverage": coverage,
        }
        for target_id in sorted(incoming_by_target)
        for source_id, coverage in heapq.nsmallest(
            neighbor_limit,
            incoming_by_target[target_id],
            key=lambda edge: (-edge[1], edge[0]),
        )
    ]
    return {
        "neighbor_limit": neighbor_limit,
        "min_coverage": min_coverage,
        "links": links,
        "incoming_links": incoming_links,
        "layout_links": _similarity_layout_links(
            graph.scores,
            LAYOUT_NEIGHBOR_LIMIT,
        ),
    }


def _similarity_layout_links(
    scores: Mapping[str, Mapping[str, float]],
    neighbor_limit: int,
) -> list[dict[str, str | float]]:
    """Return undirected top neighbors weighted by reciprocal coverage."""
    book_ids = sorted(scores)
    best_neighbors = {}
    for source_id in book_ids:
        neighbors = []
        for target_id in book_ids:
            if target_id == source_id:
                continue
            similarity = sqrt(
                scores[source_id].get(target_id, 0.0)
                * scores[target_id].get(source_id, 0.0)
            )
            if similarity > 0:
                neighbors.append((target_id, similarity))
        best_neighbors[source_id] = heapq.nsmallest(
            neighbor_limit,
            neighbors,
            key=lambda edge: (-edge[1], edge[0]),
        )

    selected_pairs = {}
    for source_id, neighbors in best_neighbors.items():
        for target_id, similarity in neighbors:
            pair = tuple(sorted((source_id, target_id)))
            selected_pairs[pair] = similarity

    return [
        {
            "source": source_id,
            "target": target_id,
            "similarity": similarity,
        }
        for (source_id, target_id), similarity in sorted(selected_pairs.items())
    ]


@lru_cache(maxsize=512)
def _load_cached_media(path: str, modified_ns: int, size: int) -> Media:
    return Media.from_text_file(Path(path))


def _load_media(path: Path) -> Media:
    stat = path.stat()
    return _load_cached_media(str(path), stat.st_mtime_ns, stat.st_size)


@router.get("/similarities/you")
def get_user_similarities(
    read_book_ids: list[int] = Query(default=[]),
    candidate_book_ids: Annotated[list[int] | None, Query()] = None,
):
    """Calculate book similarities from the learner's combined read-book vocabulary."""
    if not read_book_ids:
        return {"links": []}

    unique_read_book_ids = set(read_book_ids)
    if candidate_book_ids is None:
        book_paths = {
            int(book_path.stem.removeprefix("book_")): book_path
            for book_path in BOOKS_PATH.glob("book_*.txt")
        }
        unique_candidate_ids = set(book_paths)
    else:
        unique_candidate_ids = set(candidate_book_ids)
        requested_ids = unique_read_book_ids | unique_candidate_ids
        book_paths = {
            book_id: BOOKS_PATH / f"book_{book_id}.txt"
            for book_id in requested_ids
        }
    required_ids = unique_read_book_ids | unique_candidate_ids
    missing_ids = sorted(
        book_id
        for book_id in required_ids
        if book_id not in book_paths or not book_paths[book_id].is_file()
    )
    if missing_ids:
        raise HTTPException(
            status_code=404,
            detail=f"Books not found: {missing_ids}",
        )

    media_by_id = {
        book_id: _load_media(book_paths[book_id])
        for book_id in required_ids
    }
    vocabulary = LearnerVocabulary()
    for book_id in unique_read_book_ids:
        vocabulary.account_for_media(media_by_id[book_id])

    return {
        "links": [
            {
                "source": "you",
                "target": book_id,
                "similar_percent": vocabulary.know_percentage(
                    media_by_id[book_id]
                ),
            }
            for book_id in sorted(unique_candidate_ids)
        ]
    }


@router.get("/coverage-path/{source_id}/{target_id}")
def get_coverage_paths(
    source_id: str,
    target_id: str,
    k: int = Query(default=5, ge=1, le=10),
    min_coverage: float | None = Query(
        default=None,
        ge=0.0,
        le=1.0,
    ),
):
    """Return up to k shortest paths meeting the requested coverage floor."""
    book_paths = {
        book_path.stem.removeprefix("book_"): book_path
        for book_path in BOOKS_PATH.glob("book_*.txt")
    }
    if source_id not in book_paths or target_id not in book_paths:
        raise HTTPException(
            status_code=404,
            detail="Source or target book not found",
        )

    word_counts = _coverage_path_word_counts(book_paths)
    min_coverage = (
        data_service.get_preferences().min_coverage
        if min_coverage is None
        else min_coverage
    )
    graph = load_coverage_graph()
    try:
        paths = graph.shortest_paths(
            source_id,
            target_id,
            k=k,
            min_coverage=min_coverage,
            word_counts=word_counts,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=503,
            detail="Precomputed book similarities are missing an endpoint.",
        ) from error

    return {
        "source_id": source_id,
        "target_id": target_id,
        "min_coverage": min_coverage,
        "paths": [
            {
                "book_ids": path.book_ids,
                "coverages": path.coverages,
                "minimum_coverage": path.minimum_coverage,
                "word_count": path.word_count,
                "transition_count": len(path.book_ids) - 1,
            }
            for path in paths
        ],
    }

def _read_book_ids(book_paths: dict[str, Path]) -> set[str]:
    if not READING_HISTORY_PATH.is_file():
        return set()

    reading_history = json.loads(
        READING_HISTORY_PATH.read_text(encoding="utf-8")
    ).get("books", {})
    return {
        book_id
        for book_id, book_path in book_paths.items()
        if isinstance(reading_history.get(book_path.name), dict)
        and reading_history[book_path.name].get("is_read") is True
    }


def _coverage_path_word_counts(
    book_paths: dict[str, Path],
) -> dict[str, int]:
    """Return validated word counts for each book in the coverage graph."""
    metadata = load_books_metadata()
    word_counts = {}
    for book_id in book_paths:
        book_metadata = metadata.get(book_id)
        word_count = (
            book_metadata.get("word_count")
            if isinstance(book_metadata, dict)
            else None
        )
        if (
            not isinstance(word_count, int)
            or isinstance(word_count, bool)
            or word_count < 0
        ):
            raise HTTPException(
                status_code=503,
                detail=f"Word count is unavailable for book {book_id}.",
            )
        word_counts[book_id] = word_count
    return word_counts


@lru_cache(maxsize=1)
def _load_coverage_book_media(books_path: str) -> dict[str, Media]:
    """Load corpus media once per book directory for profile scoring."""
    directory = Path(books_path)
    return {
        path.stem.removeprefix("book_"): Media.from_text_file(path)
        for path in sorted(directory.glob("book_*.txt"))
    }


@lru_cache(maxsize=32)
def _profile_start_scores(
    read_book_ids: tuple[str, ...],
    books_path: str,
) -> dict[str, float]:
    """Cache profile-to-book coverage scores for each reading-history state."""
    media_by_id = _load_coverage_book_media(books_path)
    vocabulary = LearnerVocabulary()
    for book_id in read_book_ids:
        vocabulary.account_for_media(media_by_id[book_id])

    scores = {}
    for book_id, media in sorted(media_by_id.items()):
        if book_id in read_book_ids:
            continue
        coverage = vocabulary.know_percentage(media)
        if coverage > 0:
            scores[book_id] = coverage
    return scores


@router.get("/coverage-path/{target_id}")
def get_profile_coverage_paths(
    target_id: str,
    k: int = Query(default=5, ge=1, le=10),
    min_coverage: float | None = Query(
        default=None,
        ge=0.0,
        le=1.0,
    ),
):
    """Return directional coverage paths from the learner profile to a target."""
    min_coverage = (
        data_service.get_preferences().min_coverage
        if min_coverage is None
        else min_coverage
    )
    book_paths = {
        book_path.stem.removeprefix("book_"): book_path
        for book_path in BOOKS_PATH.glob("book_*.txt")
    }
    if target_id not in book_paths:
        raise HTTPException(status_code=404, detail="Target book not found")

    graph = load_coverage_graph()
    if target_id not in graph.scores:
        raise HTTPException(
            status_code=503,
            detail="The target book is missing from the precomputed coverage graph.",
        )

    read_book_ids = _read_book_ids(book_paths)
    if target_id in read_book_ids:
        return {
            "target_id": target_id,
            "min_coverage": min_coverage,
            "paths": [],
        }

    profile_scores = _profile_start_scores(
        tuple(sorted(read_book_ids)),
        str(BOOKS_PATH.resolve()),
    )
    word_counts = _coverage_path_word_counts(book_paths)
    try:
        paths = graph.shortest_paths_from_profile(
            profile_scores,
            target_id,
            k=k,
            min_coverage=min_coverage,
            excluded_book_ids=tuple(sorted(read_book_ids)),
            word_counts=word_counts,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=503,
            detail="Precomputed book similarities are missing an endpoint.",
        ) from error

    return {
        "target_id": target_id,
        "min_coverage": min_coverage,
        "paths": [
            {
                "book_ids": path.book_ids,
                "profile_coverage": profile_scores[path.book_ids[0]],
                "coverages": path.coverages,
                "word_count": path.word_count,
                "transition_count": len(path.book_ids),
                "minimum_coverage": min(
                    (profile_scores[path.book_ids[0]], *path.coverages),
                ),
            }
            for path in paths
        ],
    }
