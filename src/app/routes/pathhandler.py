import json
import random
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import RedirectResponse

from vocabulary_acquisition_path_planner.models.learner_vocabulary import (
    LearnerVocabulary,
)
from vocabulary_acquisition_path_planner.models.media import Media
from vocabulary_acquisition_path_planner.search.graph import Graph
from vocabulary_acquisition_path_planner.search.document_graph import (
    DocumentGraph,
)
from vocabulary_acquisition_path_planner.search.path_finder import PathFinder
from app.services.precomputed_document_graph import load_document_graph
from app.services.precomputed_coverage_graph import load_coverage_graph

PROJECT_ROOT = Path(__file__).resolve().parents[3]
BOOKS_PATH = PROJECT_ROOT / "data" / "raw" / "gutenberg_books" # Path to the folder containing the books
BOOKS_METADATA_PATH = PROJECT_ROOT / "data" / "books_metadata.json"
SIMILARITIES_PATH = PROJECT_ROOT / "data" / "raw" / "similarity_books.json"
READING_HISTORY_PATH = PROJECT_ROOT / "data" / "processed" / "reading_history.json"

router = APIRouter(prefix="/api", tags=["path"])
EXPLORATION_BOOK_LIMIT = 20


@router.get("/")
def get_index():
    return RedirectResponse(url="/render.html")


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


@lru_cache(maxsize=1)
def load_similarities() -> dict[str, dict[str, float]]:
    """Load the precomputed book similarity matrix once per server process."""
    try:
        return json.loads(SIMILARITIES_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise HTTPException(
            status_code=503,
            detail=(
                "Precomputed similarities are unavailable. "
                "Run scripts/booksimilaritytoJSON.py first."
            ),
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

@router.get("/api/similarities")
def get_similarities():
    """Return the precomputed pairwise similarities for available books."""
    similarities = load_similarities()
    book_ids = sorted(
        int(book_path.stem.removeprefix("book_"))
        for book_path in BOOKS_PATH.glob("book_*.txt")
    )

    links = []
    for index, id1 in enumerate(book_ids):
        for id2 in book_ids[index + 1 :]:
            try:
                similar_percent = similarities[str(id1)][str(id2)]
            except KeyError as error:
                raise HTTPException(
                    status_code=503,
                    detail=(
                        "Precomputed similarities are missing for "
                        f"books {id1} and {id2}."
                    ),
                ) from error
            links.append({
                "source": id1,
                "target": id2,
                "similar_percent": similar_percent,
                "similar_percent": similar_percent,
            })

    return {"links": links}


@router.get("/document-graph")
def get_document_graph():
    """Return the precomputed symmetric top-k document graph."""
    graph = load_document_graph()
    return {
        "neighbor_limit": graph.neighbor_limit,
        "links": [
            {
                "source": source_id,
                "target": target_id,
                "similarity": similarity,
            }
            for source_id, target_id, similarity in graph.edges()
        ],
    }


@router.get("/coverage-graph")
def get_coverage_graph():
    """Return each book's five strongest outgoing coverage transitions."""
    graph = load_coverage_graph()
    neighbor_limit = 5
    links = [
        {
            "source": source_id,
            "target": target_id,
            "coverage": coverage,
        }
        for source_id in sorted(graph.scores)
        for target_id, coverage in sorted(
            graph.scores[source_id].items(),
            key=lambda edge: (-edge[1], edge[0]),
        )[:neighbor_limit]
    ]
    return {"neighbor_limit": neighbor_limit, "links": links}


@router.get("/document-path/{target_id}")
def get_document_path(target_id: str):
    """Return a shortest document path from the learner's known vocabulary."""
    target_path = BOOKS_PATH / f"book_{target_id}.txt"
    if not target_path.is_file():
        raise HTTPException(status_code=404, detail="Target book not found")

    reading_history = {}
    if READING_HISTORY_PATH.is_file():
        reading_history = json.loads(
            READING_HISTORY_PATH.read_text(encoding="utf-8")
        ).get("books", {})

    read_book_ids = {
        book_path.stem.removeprefix("book_")
        for book_path in BOOKS_PATH.glob("book_*.txt")
        if reading_history.get(book_path.name, {}).get("is_read") is True
    }
    if target_id in read_book_ids:
        return []

    graph: DocumentGraph = load_document_graph()
    if target_id not in graph.documents:
        raise HTTPException(
            status_code=503,
            detail="The target book is missing from the precomputed document graph.",
        )

    vocabulary = LearnerVocabulary()
    book_paths = {
        book_path.stem.removeprefix("book_"): book_path
        for book_path in BOOKS_PATH.glob("book_*.txt")
    }
    for book_id in sorted(read_book_ids):
        vocabulary.account_for_media(Media.from_text_file(book_paths[book_id]))

    start_document_ids = graph.profile_neighbors(
        vocabulary.known_words,
        excluded_document_ids=read_book_ids,
    )
    path = graph.shortest_path(
        start_document_ids,
        target_id,
        excluded_document_ids=read_book_ids,
    )
    if path is None:
        return []

    return _serialize_document_path(path, book_paths)


@router.get("/document-path/{source_id}/{target_id}")
def get_document_path_between_documents(source_id: str, target_id: str):
    """Return a shortest document path from a source book to a target book."""
    book_paths = {
        book_path.stem.removeprefix("book_"): book_path
        for book_path in BOOKS_PATH.glob("book_*.txt")
    }
    if source_id not in book_paths or target_id not in book_paths:
        raise HTTPException(
            status_code=404,
            detail="Source or target book not found",
        )

    graph: DocumentGraph = load_document_graph()
    if source_id not in graph.documents or target_id not in graph.documents:
        raise HTTPException(
            status_code=503,
            detail="The source or target book is missing from the precomputed document graph.",
        )

    path = graph.shortest_path([source_id], target_id)
    if path is None:
        return []
    return _serialize_document_path(path[1:], book_paths)


def _serialize_document_path(
    document_ids: tuple[str, ...],
    book_paths: dict[str, Path],
) -> list[dict[str, int | str]]:
    result = []
    for book_id in document_ids:
        media = Media.from_text_file(book_paths[book_id])
        result.append({
            "id": book_id,
            "name": f"book_{book_id}",
            "cost": sum(media.word_group_occurrences.values()),
        })
    return result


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


@router.get("/similarity/{id1}/{id2}")
def get_similarity(
    id1: int,
    id2: int,
):
    """
    Return the vocabulary similarity between two books by their IDs.
    If either book does not exist, return an error message.
    """
    book1_path = BOOKS_PATH / f"book_{id1}.txt"
    book2_path = BOOKS_PATH / f"book_{id2}.txt"
    
    if not book1_path.exists() or not book2_path.exists():
        raise HTTPException(status_code=404, detail="One or both books not found")

    try:
        similar_percent = load_similarities()[str(id1)][str(id2)]
    except KeyError as error:
        raise HTTPException(
            status_code=404,
            detail="Similarity not found for one or both book IDs",
        ) from error

    return {
        "source": str(book1_path.relative_to(PROJECT_ROOT)),
        "target": str(book2_path.relative_to(PROJECT_ROOT)),
        "similar_percent": similar_percent,
    }

@router.get("/coverage-path/{source_id}/{target_id}")
def get_coverage_paths(
    source_id: str,
    target_id: str,
    k: int = Query(default=5, ge=1, le=10),
    min_coverage: float = Query(default=0.9, ge=0.0, le=1.0),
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
    min_coverage: float = Query(default=0.9, ge=0.0, le=1.0),
):
    """Return directional coverage paths from the learner profile to a target."""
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


@router.get("/path/{target_id}")
def get_path(
    target_id: str,
    comprehension_threshold: float = Query(
        default=0.75,
        ge=0.0,
        le=1.0,
    ),
    k: int = Query(default=10, ge=1),
):
    """
    Return the ordered list of books to read to reach the target book.
    """
    target_path = BOOKS_PATH / f"book_{target_id}.txt"
    if not target_path.is_file():
        raise HTTPException(status_code=404, detail="Target book not found")

    initial_vocabulary = LearnerVocabulary()
    reading_history = {}
    if READING_HISTORY_PATH.is_file():
        reading_history = json.loads(
            READING_HISTORY_PATH.read_text(encoding="utf-8")
        ).get("books", {})

    if reading_history.get(f"book_{target_id}.txt", {}).get("is_read") is True:
        return []

    media_by_id = {}
    read_media_ids = set()
    for book_path in BOOKS_PATH.glob("book_*.txt"):
        book_id = book_path.stem.removeprefix("book_")
        media_by_id[book_id] = Media.from_text_file(book_path)

        history = reading_history.get(book_path.name, {})
        if history.get("is_read") is True:
            initial_vocabulary.account_for_media(media_by_id[book_id])
            read_media_ids.add(book_id)

    target_media = media_by_id[target_id]
    graph_media_by_id = {
        book_id: media
        for book_id, media in media_by_id.items()
        if book_id not in read_media_ids
    }
    similarities = load_similarities()
    precomputed_transition_scores = {}
    for source_id, source_media in graph_media_by_id.items():
        try:
            similarity_row = similarities[source_id]
            precomputed_transition_scores[id(source_media)] = {
                id(target_media): similarity_row[target_id]
                for target_id, target_media in graph_media_by_id.items()
                if target_media is not source_media
            }
        except KeyError as error:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Precomputed similarities are missing for "
                    f"book {source_id}."
                ),
            ) from error

    graph = Graph(
        tuple(graph_media_by_id.values()),
        initial_vocabulary=initial_vocabulary,
        comprehension_threshold=comprehension_threshold,
        precomputed_transition_scores=precomputed_transition_scores,
    )

    try:
        result = PathFinder(graph).find_path(target_media, k=k)
    except LookupError:
        return []
    except TimeoutError as exc:
        raise HTTPException(
            status_code=504,
            detail="Path search exceeded its time limit",
        ) from exc

    id_by_media = {
        id(media): book_id
        for book_id, media in media_by_id.items()
    }
    return [
        {
            "id": id_by_media[id(media)],
            "name": f"book_{id_by_media[id(media)]}",
            "cost": sum(media.word_group_occurrences.values()),
        }
        for media in result.media
    ]
