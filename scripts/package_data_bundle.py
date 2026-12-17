"""Package the local book corpus and its derived similarity data."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import tarfile
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_ARCHIVE = DATA_DIR / "bootstrap" / "book-library-v1.tar.gz"
DEFAULT_MANIFEST = DATA_DIR / "bootstrap" / "manifest.json"
DEFAULT_ARCHIVE_URL = (
    "https://github.com/ruben-hude/Vocabulary-Acquisition-Path-Planner/"
    "releases/latest/download/book-library-v1.tar.gz"
)
GRAPH_FORMAT_VERSION = 1


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_local_data(data_dir: Path):
    books_dir = data_dir / "raw" / "gutenberg_books"
    book_paths = sorted(books_dir.glob("book_*.txt"))
    if not book_paths:
        raise ValueError(f"No book_*.txt files found in {books_dir}")

    book_ids = set()
    for book_path in book_paths:
        match = re.fullmatch(r"book_(\d+)", book_path.stem)
        if match is None:
            raise ValueError(f"Invalid Gutenberg book filename: {book_path.name}")
        book_ids.add(str(int(match.group(1))))
    if len(book_ids) != len(book_paths):
        raise ValueError("Duplicate book IDs found in the local text files.")

    metadata_path = data_dir / "books_metadata.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    normalized_metadata = {}
    for key, value in metadata.items():
        if str(key).isdigit():
            book_id = str(int(key))
            if book_id in normalized_metadata:
                raise ValueError(f"Duplicate metadata for book {book_id}.")
            normalized_metadata[book_id] = value

    missing_metadata = book_ids - normalized_metadata.keys()
    if missing_metadata:
        raise ValueError(
            "Books without metadata: " + ", ".join(sorted(missing_metadata, key=int))
        )
    local_metadata = {
        book_id: normalized_metadata[book_id]
        for book_id in sorted(book_ids, key=int)
    }

    similarity_path = data_dir / "raw" / "similarity_books.json"
    similarities = json.loads(similarity_path.read_text(encoding="utf-8"))
    missing_rows = book_ids - similarities.keys()
    if missing_rows:
        raise ValueError(
            "Books without similarity rows: "
            + ", ".join(sorted(missing_rows, key=int))
        )

    local_similarities = {}
    for source_id in sorted(book_ids, key=int):
        row = similarities[source_id]
        if not isinstance(row, dict):
            raise ValueError(f"Invalid similarity row for book {source_id}.")
        expected_targets = book_ids - {source_id}
        missing_targets = expected_targets - row.keys()
        if missing_targets:
            raise ValueError(
                f"Incomplete similarity row for book {source_id}; "
                f"missing {len(missing_targets)} targets."
            )
        local_similarities[source_id] = {
            target_id: row[target_id]
            for target_id in sorted(expected_targets, key=int)
        }

    registry_path = data_dir / "BNC_COCA_lists.xlsx"
    if not registry_path.is_file():
        raise FileNotFoundError(f"Word-group registry not found: {registry_path}")

    graph_path = data_dir / "processed" / "coverage_graph.json"
    graph_artifact = json.loads(graph_path.read_text(encoding="utf-8"))
    if (
        not isinstance(graph_artifact, dict)
        or graph_artifact.get("format_version") != GRAPH_FORMAT_VERSION
        or graph_artifact.get("scores") != local_similarities
    ):
        raise ValueError(
            "The coverage graph does not match the local corpus and similarity "
            "matrix. Rebuild it with scripts/build_coverage_graph.py first."
        )

    return (
        book_paths,
        local_metadata,
        local_similarities,
        registry_path,
        graph_path,
    )


def create_data_bundle(
    data_dir: Path = DATA_DIR,
    archive_path: Path = DEFAULT_ARCHIVE,
    manifest_path: Path = DEFAULT_MANIFEST,
    archive_url: str = DEFAULT_ARCHIVE_URL,
) -> dict:
    """Create a validated archive containing all locally available books."""
    data_dir = Path(data_dir)
    archive_path = Path(archive_path)
    manifest_path = Path(manifest_path)
    (
        book_paths,
        metadata,
        similarities,
        registry_path,
        graph_path,
    ) = _load_local_data(data_dir)

    archive_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary_directory:
        temporary_directory = Path(temporary_directory)
        metadata_path = temporary_directory / "books_metadata.json"
        similarity_path = temporary_directory / "similarity_books.json"
        metadata_path.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        similarity_path.write_text(
            json.dumps(similarities, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )

        with tarfile.open(archive_path, "w:gz", compresslevel=6) as archive:
            for book_path in book_paths:
                archive.add(
                    book_path,
                    arcname=f"data/raw/gutenberg_books/{book_path.name}",
                    recursive=False,
                )
            archive.add(metadata_path, arcname="data/books_metadata.json")
            archive.add(similarity_path, arcname="data/raw/similarity_books.json")
            archive.add(
                registry_path,
                arcname="data/BNC_COCA_lists.xlsx",
                recursive=False,
            )
            archive.add(
                graph_path,
                arcname="data/processed/coverage_graph.json",
                recursive=False,
            )
            library_config = data_dir / "library_config.json"
            if library_config.is_file():
                archive.add(library_config, arcname="data/library_config.json")

    manifest = {
        "format_version": 1,
        "archive_name": archive_path.name,
        "archive_url": archive_url,
        "sha256": _sha256(archive_path),
        "book_count": len(book_paths),
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Package the local books and their precomputed similarities."
    )
    parser.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    args = parser.parse_args()

    manifest = create_data_bundle(
        archive_path=args.archive,
        manifest_path=args.manifest,
    )
    print(
        f"Packaged {manifest['book_count']} books in {args.archive} "
        f"(SHA-256: {manifest['sha256']})."
    )


if __name__ == "__main__":
    main()
