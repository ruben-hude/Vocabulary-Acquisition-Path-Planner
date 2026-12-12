from pathlib import Path
from vocabulary_acquisition_path_planner.library_tiers import (
    VALID_TIERS,
    get_active_tier,
    load_books_metadata,
    set_active_tier,
)


def test_tiers_and_metadata_scaling(tmp_path: Path):
    sample_meta = tmp_path / "books_metadata.json"
    fake_db = {
        str(i): {
            "id": i,
            "file_path": f"data/raw/gutenberg_books/book_{i}.txt",
            "title": f"Book {i}",
            "author": "Author",
            "word_count": 10000,
            "gutenberg_release_date": "2020-01-01",
            "first_publish_year": 1900 + (i % 50),
            "download_count": 5000 - i,
            "description": "Line 1\nLine 2\nLine 3",
        }
        for i in range(1, 1501)
    }
    import json

    sample_meta.write_text(json.dumps(fake_db), encoding="utf-8")

    subset_1000 = load_books_metadata(tier=1000, metadata_path=sample_meta)
    assert len(subset_1000) == 1000
    # Vérifie que le plus populaire (id=1, download_count=4999) est bien en tête
    assert next(iter(subset_1000.keys())) == "1"

    subset_10000 = load_books_metadata(tier=10000, metadata_path=sample_meta)
    assert len(subset_10000) == 1500
    assert get_active_tier() in VALID_TIERS
