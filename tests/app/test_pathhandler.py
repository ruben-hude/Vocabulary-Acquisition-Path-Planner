import json

import pytest

from app.routes import pathhandler
from vocabulary_acquisition_path_planner.models.media import Media


@pytest.fixture
def book_files(tmp_path, monkeypatch):
    for book_id in (1, 2, 3):
        (tmp_path / f"book_{book_id}.txt").touch()
    monkeypatch.setattr(pathhandler, "BOOKS_PATH", tmp_path)
    return tmp_path


def test_books_include_metadata_titles(book_files, monkeypatch):
    metadata_path = book_files.parent / "books_metadata.json"
    metadata_path.write_text(
        json.dumps({
            "1": {"title": "First Book", "author": "Author One"},
            "2": {"title": "Second Book", "author": "Author Two"},
            "3": {"title": "Third Book", "author": "Author Three"},
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(pathhandler, "BOOKS_METADATA_PATH", metadata_path)
    monkeypatch.setattr(pathhandler, "PROJECT_ROOT", book_files)
    pathhandler.load_books_metadata.cache_clear()

    try:
        result = pathhandler.get_books()
    finally:
        pathhandler.load_books_metadata.cache_clear()

    assert [book["title"] for book in result["books"]] == [
        "First Book",
        "Second Book",
        "Third Book",
    ]
    assert [book["id"] for book in result["books"]] == ["1", "2", "3"]
    assert [book["author"] for book in result["books"]] == [
        "Author One",
        "Author Two",
        "Author Three",
    ]


def test_books_skip_downloaded_files_outside_metadata_catalog(book_files, monkeypatch):
    metadata_path = book_files.parent / "books_metadata.json"
    metadata_path.write_text(
        json.dumps({
            "1": {"title": "First Book", "author": "Author One"},
            "2": {"title": "Second Book", "author": "Author Two"},
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(pathhandler, "BOOKS_METADATA_PATH", metadata_path)
    monkeypatch.setattr(pathhandler, "PROJECT_ROOT", book_files)
    pathhandler.load_books_metadata.cache_clear()

    try:
        result = pathhandler.get_books()
    finally:
        pathhandler.load_books_metadata.cache_clear()

    assert [book["id"] for book in result["books"]] == ["1", "2"]


def test_exploration_books_returns_at_most_twenty_random_books(
    book_files, monkeypatch
):
    for book_id in range(4, 26):
        (book_files / f"book_{book_id}.txt").touch()
    metadata_path = book_files.parent / "books_metadata.json"
    metadata_path.write_text(
        json.dumps({
            str(book_id): {"title": f"Book {book_id}", "author": "Author"}
            for book_id in range(1, 26)
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(pathhandler, "BOOKS_METADATA_PATH", metadata_path)
    monkeypatch.setattr(pathhandler, "PROJECT_ROOT", book_files)
    pathhandler.load_books_metadata.cache_clear()

    try:
        result = pathhandler.get_exploration_books()
    finally:
        pathhandler.load_books_metadata.cache_clear()

    assert len(result["books"]) == 20
    assert len({book["id"] for book in result["books"]}) == 20


def test_get_book_includes_metadata_and_content(book_files, monkeypatch):
    (book_files / "book_1.txt").write_text("Book text", encoding="utf-8")
    metadata_path = book_files.parent / "books_metadata.json"
    metadata_path.write_text(
        json.dumps({
            "1": {
                "title": "First Book",
                "author": "A. Writer",
                "first_publish_year": 1890,
            },
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(pathhandler, "BOOKS_METADATA_PATH", metadata_path)
    pathhandler.load_books_metadata.cache_clear()

    try:
        result = pathhandler.get_book(1)
    finally:
        pathhandler.load_books_metadata.cache_clear()

    assert result == {
        "id": 1,
        "name": "First Book",
        "date": 1890,
        "author": "A. Writer",
        "description": None,
        "cover_url": None,
        "content": "Book text",
    }


def test_get_book_info_returns_description_and_cover(book_files, monkeypatch):
    metadata_path = book_files.parent / "books_metadata.json"
    metadata_path.write_text(
        json.dumps({
            "1": {
                "title": "First Book",
                "author": "A. Writer",
                "first_publish_year": 1890,
                "word_count": 1200,
                "gutenberg_id": 84,
                "description": "A short summary.",
            },
            "2": {"title": "Second Book", "author": "B. Writer"},
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(pathhandler, "BOOKS_METADATA_PATH", metadata_path)
    pathhandler.load_books_metadata.cache_clear()

    try:
        result = pathhandler.get_book_info(1)
        without_details = pathhandler.get_book_info(2)
        with pytest.raises(pathhandler.HTTPException) as missing:
            pathhandler.get_book_info(3)
    finally:
        pathhandler.load_books_metadata.cache_clear()

    assert result == {
        "id": 1,
        "title": "First Book",
        "author": "A. Writer",
        "date": 1890,
        "word_count": 1200,
        "gutenberg_id": 84,
        "description": "A short summary.",
        "cover_url": "https://www.gutenberg.org/cache/epub/84/pg84.cover.medium.jpg",
    }
    assert without_details["description"] is None
    assert without_details["cover_url"] is None
    assert missing.value.status_code == 404


def test_similarities_uses_the_precomputed_matrix(book_files, monkeypatch):
    matrix_path = book_files.parent / "similarity_books.json"
    matrix_path.write_text(
        json.dumps({
            "1": {"2": 0.25, "3": 0.5},
            "2": {"1": 0.75, "3": 0.6},
            "3": {"1": 0.4, "2": 0.3},
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(pathhandler, "SIMILARITIES_PATH", matrix_path)
    pathhandler.load_similarities.cache_clear()

    try:
        result = pathhandler.get_similarities()
    finally:
        pathhandler.load_similarities.cache_clear()

    assert result["links"] == [
        {"source": 1, "target": 2, "similar_percent": 0.25},
        {"source": 1, "target": 3, "similar_percent": 0.5},
        {"source": 2, "target": 3, "similar_percent": 0.6},
    ]


def test_user_similarity_combines_vocabulary_from_all_read_books(
    book_files, monkeypatch
):
    media_by_id = {
        1: Media({"shared": 6}),
        2: Media({"shared": 5}),
        3: Media({"shared": 2, "unseen": 2}),
    }
    monkeypatch.setattr(
        pathhandler.Media,
        "from_text_file",
        lambda book_path: media_by_id[
            int(book_path.stem.removeprefix("book_"))
        ],
    )

    result = pathhandler.get_user_similarities([1, 2])
    similarities_by_target = {
        link["target"]: link["similar_percent"]
        for link in result["links"]
    }

    assert similarities_by_target[3] == 0.5


def test_user_similarity_deduplicates_read_book_ids(book_files, monkeypatch):
    media_by_id = {
        1: Media({"shared": 6}),
        2: Media({"shared": 5}),
        3: Media({"shared": 2, "unseen": 2}),
    }
    monkeypatch.setattr(
        pathhandler.Media,
        "from_text_file",
        lambda book_path: media_by_id[
            int(book_path.stem.removeprefix("book_"))
        ],
    )

    result = pathhandler.get_user_similarities([1, 1, 2])
    similarities_by_target = {
        link["target"]: link["similar_percent"]
        for link in result["links"]
    }

    assert similarities_by_target[3] == 0.5


def test_user_similarity_only_loads_requested_candidate_books(
    book_files, monkeypatch
):
    for book_id in (4, 5):
        (book_files / f"book_{book_id}.txt").touch()
    media_by_id = {
        1: Media({"shared": 6}),
        2: Media({"shared": 5}),
        3: Media({"shared": 2, "unseen": 2}),
    }
    loaded_ids = []

    def load_media(book_path):
        book_id = int(book_path.stem.removeprefix("book_"))
        loaded_ids.append(book_id)
        return media_by_id[book_id]

    monkeypatch.setattr(pathhandler.Media, "from_text_file", load_media)

    result = pathhandler.get_user_similarities(
        [1, 2],
        candidate_book_ids=[3],
    )

    assert loaded_ids == [1, 2, 3]
    assert [link["target"] for link in result["links"]] == [3]
    assert result["links"][0]["similar_percent"] == 0.5
