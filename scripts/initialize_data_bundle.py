"""Download, validate, and install the versioned book-data bundle."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
import tarfile
import tempfile
import urllib.request

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_MANIFEST = DATA_DIR / "bootstrap" / "manifest.json"
DEFAULT_ARCHIVE = DATA_DIR / "bootstrap" / "book-library-v1.tar.gz"
BOOK_PATH_PATTERN = re.compile(r"data/raw/gutenberg_books/book_\d+\.txt")
MAX_DOWNLOAD_BYTES = 2 * 1024 * 1024 * 1024

sys.path.insert(0, str(PROJECT_ROOT / "src"))

from app.services.precomputed_coverage_graph import source_manifest


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _download_archive(url: str, archive_path: Path, expected_sha256: str) -> None:
    if not url.startswith("https://"):
        raise ValueError("The data-bundle URL must use HTTPS.")

    archive_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = archive_path.with_name(archive_path.name + ".part")
    digest = hashlib.sha256()
    downloaded = 0
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Vocabulary-Acquisition-Path-Planner"},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            with temporary_path.open("wb") as output:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    downloaded += len(chunk)
                    if downloaded > MAX_DOWNLOAD_BYTES:
                        raise ValueError("The data bundle exceeds the 2 GiB limit.")
                    digest.update(chunk)
                    output.write(chunk)
        if digest.hexdigest() != expected_sha256:
            raise ValueError("Downloaded data-bundle SHA-256 does not match manifest.")
        os.replace(temporary_path, archive_path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def _validate_archive(archive_path: Path, staging_dir: Path, expected_count: int):
    allowed_files = {
        "data/books_metadata.json",
        "data/raw/similarity_books.json",
        "data/BNC_COCA_lists.xlsx",
        "data/processed/coverage_graph.json",
        "data/library_config.json",
    }
    with tarfile.open(archive_path, "r:gz") as archive:
        members = archive.getmembers()
        names = set()
        for member in members:
            path = PurePosixPath(member.name)
            if (
                path.is_absolute()
                or ".." in path.parts
                or not member.isfile()
                or member.name in names
            ):
                raise ValueError(f"Unsafe or duplicate archive entry: {member.name}")
            names.add(member.name)
            if member.name not in allowed_files and not BOOK_PATH_PATTERN.fullmatch(
                member.name
            ):
                raise ValueError(f"Unexpected data-bundle entry: {member.name}")

        required_files = {
            "data/books_metadata.json",
            "data/raw/similarity_books.json",
            "data/BNC_COCA_lists.xlsx",
            "data/processed/coverage_graph.json",
        }
        missing = required_files - names
        if missing:
            raise ValueError(
                "Data bundle is missing required files: "
                + ", ".join(sorted(missing))
            )

        book_names = {
            name for name in names if BOOK_PATH_PATTERN.fullmatch(name)
        }
        if not book_names or len(book_names) != expected_count:
            raise ValueError(
                f"Expected {expected_count} books in the bundle, found "
                f"{len(book_names)}."
            )
        archive.extractall(staging_dir, members=members, filter="data")

    bundle_data_dir = staging_dir / "data"
    book_ids = {
        str(int(Path(name).stem.removeprefix("book_")))
        for name in book_names
    }
    metadata = json.loads(
        (bundle_data_dir / "books_metadata.json").read_text(encoding="utf-8")
    )
    if set(metadata) != book_ids:
        raise ValueError("Book IDs and metadata IDs in the bundle do not match.")

    similarities = json.loads(
        (bundle_data_dir / "raw" / "similarity_books.json").read_text(
            encoding="utf-8"
        )
    )
    if set(similarities) != book_ids:
        raise ValueError("Book IDs and similarity rows in the bundle do not match.")
    for book_id, row in similarities.items():
        if not isinstance(row, dict) or set(row) != book_ids - {book_id}:
            raise ValueError(f"Similarity row for book {book_id} is incomplete.")

    graph_path = bundle_data_dir / "processed" / "coverage_graph.json"
    graph_artifact = json.loads(graph_path.read_text(encoding="utf-8"))
    if (
        not isinstance(graph_artifact, dict)
        or graph_artifact.get("format_version") != 1
        or graph_artifact.get("scores") != similarities
    ):
        raise ValueError("Coverage graph scores do not match the similarity matrix.")
    graph_artifact["source_manifest"] = source_manifest(
        books_path=bundle_data_dir / "raw" / "gutenberg_books",
        word_group_path=bundle_data_dir / "BNC_COCA_lists.xlsx",
        similarities_path=bundle_data_dir / "raw" / "similarity_books.json",
    )
    graph_path.write_text(
        json.dumps(graph_artifact, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )

    return bundle_data_dir, len(book_ids)


def _install_bundle(bundle_data_dir: Path, replace_corpus: bool) -> int:
    destinations = [
        (bundle_data_dir / "raw" / "gutenberg_books",
         DATA_DIR / "raw" / "gutenberg_books"),
        (bundle_data_dir / "books_metadata.json", DATA_DIR / "books_metadata.json"),
        (
            bundle_data_dir / "raw" / "similarity_books.json",
            DATA_DIR / "raw" / "similarity_books.json",
        ),
        (
            bundle_data_dir / "BNC_COCA_lists.xlsx",
            DATA_DIR / "BNC_COCA_lists.xlsx",
        ),
        (
            bundle_data_dir / "processed" / "coverage_graph.json",
            DATA_DIR / "processed" / "coverage_graph.json",
        ),
    ]
    config_source = bundle_data_dir / "library_config.json"
    if config_source.is_file():
        destinations.append(
            (config_source, DATA_DIR / "library_config.json")
        )

    target_paths = [destination for _, destination in destinations]
    existing_targets = [path for path in target_paths if path.exists()]
    if existing_targets and not replace_corpus:
        raise ValueError(
            "Data files already exist. Rerun with --replace-corpus to replace "
            "the book corpus and rebuild its graph. Profile and reading-history "
            "files are never replaced."
        )

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    backup_dir = Path(
        tempfile.mkdtemp(prefix=".data-bundle-backup-", dir=DATA_DIR)
    )
    backups: list[tuple[Path, Path]] = []
    installed: list[Path] = []
    try:
        for index, destination in enumerate(target_paths):
            if destination.exists():
                backup = backup_dir / str(index)
                backup.parent.mkdir(parents=True, exist_ok=True)
                os.replace(destination, backup)
                backups.append((backup, destination))

        for source, destination in destinations:
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.replace(source, destination)
            installed.append(destination)

        installed_graph_path = DATA_DIR / "processed" / "coverage_graph.json"
        graph_artifact = json.loads(
            installed_graph_path.read_text(encoding="utf-8")
        )
        current_manifest = source_manifest(
            books_path=DATA_DIR / "raw" / "gutenberg_books",
            word_group_path=DATA_DIR / "BNC_COCA_lists.xlsx",
            similarities_path=DATA_DIR / "raw" / "similarity_books.json",
        )
        if graph_artifact.get("source_manifest") != current_manifest:
            raise ValueError(
                "Installed graph fingerprint does not match the extracted data."
            )
        installed.append(installed_graph_path)
    except Exception:
        for path in reversed(installed):
            if path.is_dir():
                shutil.rmtree(path)
            elif path.exists():
                path.unlink()
        for backup, destination in reversed(backups):
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.replace(backup, destination)
        raise
    else:
        shutil.rmtree(backup_dir)
        return len(
            list((DATA_DIR / "raw" / "gutenberg_books").glob("book_*.txt"))
        )
    finally:
        if backup_dir.exists() and not any(backup_dir.iterdir()):
            backup_dir.rmdir()


def initialize_data_bundle(
    manifest_path: Path = DEFAULT_MANIFEST,
    archive_path: Path | None = None,
    replace_corpus: bool = False,
) -> int:
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    if manifest.get("format_version") != 1:
        raise ValueError("Unsupported data-bundle manifest format.")

    if archive_path is None:
        archive_path = Path(manifest_path).parent / manifest["archive_name"]
    else:
        archive_path = Path(archive_path)
    expected_sha256 = manifest.get("sha256", "")
    if not re.fullmatch(r"[a-f0-9]{64}", expected_sha256):
        raise ValueError("The manifest must contain a valid SHA-256 checksum.")

    if archive_path.exists():
        if _sha256(archive_path) != expected_sha256:
            raise ValueError(f"Data-bundle checksum mismatch: {archive_path}")
    else:
        _download_archive(
            manifest["archive_url"],
            archive_path,
            expected_sha256,
        )

    with tempfile.TemporaryDirectory(
        prefix=".data-bundle-staging-",
        dir=DATA_DIR,
    ) as temporary_directory:
        bundle_data_dir, book_count = _validate_archive(
            archive_path,
            Path(temporary_directory),
            int(manifest["book_count"]),
        )
        installed_count = _install_bundle(bundle_data_dir, replace_corpus)

    if installed_count != book_count:
        raise ValueError(
            f"Installed graph has {installed_count} books; expected {book_count}."
        )
    return installed_count


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Download and install the configured book-data bundle."
    )
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--archive", type=Path)
    parser.add_argument(
        "--replace-corpus",
        action="store_true",
        help="Replace the existing book corpus and rebuild its graph.",
    )
    args = parser.parse_args()

    count = initialize_data_bundle(
        manifest_path=args.manifest,
        archive_path=args.archive,
        replace_corpus=args.replace_corpus,
    )
    print(f"Installed the {count}-book corpus and rebuilt its coverage graph.")


if __name__ == "__main__":
    main()
