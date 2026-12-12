"""Télécharge les livres Gutenberg anglophones (1 000, 10 000 ou 100 000) par popularité
via le classement officiel Project Gutenberg + l'index pg_catalog.csv.gz."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import re
import sys
import time
import ssl
import urllib.request
ssl._create_default_https_context = ssl._create_unverified_context

from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from vocabulary_acquisition_path_planner.library_tiers import (
    VALID_TIERS,
    get_active_tier,
    set_active_tier,
)

OUTPUT_DIR = PROJECT_ROOT / "data" / "raw" / "gutenberg_books"
METADATA_FILE = PROJECT_ROOT / "data" / "books_metadata.json"
CATALOG_CACHE = PROJECT_ROOT / "data" / "raw" / "pg_catalog.csv.gz"
PG_CATALOG_URL = "https://www.gutenberg.org/cache/epub/feeds/pg_catalog.csv.gz"
PG_TOP_URL = "https://www.gutenberg.org/browse/scores/top"


def clean_gutenberg_text(raw_text: str) -> str:
    start_match = re.search(
        r"\*\*\* START OF (?:THE|THIS) PROJECT GUTENBERG EBOOK .*? \*\*\*",
        raw_text,
        re.IGNORECASE,
    )
    text = raw_text[start_match.end() :] if start_match else raw_text
    end_match = re.search(
        r"\*\*\* END OF (?:THE|THIS) PROJECT GUTENBERG EBOOK .*? \*\*\*",
        text,
        re.IGNORECASE,
    )
    text = text[: end_match.start()] if end_match else text
    return text.strip()


def parse_author_life(authors_field: str) -> tuple[str, int | None, int | None]:
    if not authors_field.strip():
        return "Inconnu", None, None
    first = authors_field.split(";")[0].strip()
    years = re.findall(r"\b(1[0-9]\d{2}|20[0-2]\d)\b", first)
    birth = int(years[0]) if len(years) >= 1 else None
    death = int(years[1]) if len(years) >= 2 else None
    clean_names = [
        re.sub(r",?\s*\d{4}\??\s*-\s*(?:\d{4}\??)?", "", a).strip(" ,")
        for a in authors_field.split(";")
        if a.strip()
    ]
    return ("; ".join(clean_names) or "Inconnu"), birth, death


def extract_publish_year_safe(
    title: str,
    birth_year: int | None,
    death_year: int | None,
    raw_text: str,
    release_year: int,
) -> int:
    min_valid = (birth_year + 14) if birth_year else -800
    max_valid = min(release_year, (death_year + 40) if death_year else release_year)
    if min_valid > max_valid:
        min_valid = -800

    title_years = [
        int(y) for y in re.findall(r"\b(1[5-9]\d{2}|20[0-2]\d)\b", title)
        if min_valid <= int(y) <= max_valid
    ]
    if title_years:
        return max(title_years)

    head = raw_text[:6000]
    clean_lines = [
        l for l in head.splitlines()
        if not re.search(r"gutenberg|proofreaders|ebook|ascii|utf-8|license|transcrib", l, re.I)
    ]
    pub_matches = re.findall(
        r"(?:copyright|published|printed|entered according to act|first edition)[^\n]{0,45}?\b(1[5-9]\d{2}|20[0-2]\d)\b",
        "\n".join(clean_lines),
        flags=re.IGNORECASE,
    )
    valid_pub = [int(y) for y in pub_matches if min_valid <= int(y) <= max_valid]
    if valid_pub:
        return min(valid_pub)

    if birth_year and death_year and birth_year < death_year:
        est = min(release_year, birth_year + max(25, (death_year - birth_year) // 2))
        return est if est % 100 != 0 else est + 1
    if birth_year:
        est = min(release_year, birth_year + 35)
        return est if est % 100 != 0 else est + 1
    if death_year:
        est = min(release_year, death_year - 5)
        return est if est % 100 != 0 else est - 1

    return min(release_year, 1905)


def fetch_popular_ranks() -> dict[str, int]:
    """Récupère le classement officiel des livres les plus téléchargés sur Gutenberg."""
    ranks: dict[str, int] = {}
    try:
        req = urllib.request.Request(PG_TOP_URL, headers={"User-Agent": "PathFinder/2.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        top_ids = re.findall(r'/ebooks/(\d+)"', html)
        for rank, tid in enumerate(dict.fromkeys(top_ids)):
            ranks[tid] = rank
        print(f"Classement popularité Gutenberg récupéré ({len(ranks)} titres les plus téléchargés en tête).", flush=True)
    except Exception as e:
        print(f"Note : classement Top non disponible ({e}), tri par classiques historiques.", flush=True)
    return ranks


def load_english_catalog(existing_ids: set[str]) -> list[dict]:
    CATALOG_CACHE.parent.mkdir(parents=True, exist_ok=True)
    if not CATALOG_CACHE.exists() or (time.time() - CATALOG_CACHE.stat().st_mtime > 86400):
        print("Téléchargement de l'index officiel Project Gutenberg (~4 Mo)...", flush=True)
        req = urllib.request.Request(PG_CATALOG_URL, headers={"User-Agent": "PathFinder/2.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            CATALOG_CACHE.write_bytes(resp.read())

    popular_rank = fetch_popular_ranks()
    candidates: list[dict] = []
    with gzip.open(CATALOG_CACHE, "rt", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("Type") != "Text":
                continue
            langs = [l.strip() for l in row.get("Language", "").split(";")]
            if "en" not in langs:
                continue
            bid = row.get("Text#", "").strip()
            if not bid.isdigit() or bid in existing_ids:
                continue
            candidates.append(row)

    # 1) Les plus téléchargés sur Gutenberg en premier, 2) Les grands classiques historiques (IDs les plus bas)
    candidates.sort(key=lambda r: (popular_rank.get(r["Text#"].strip(), 10**6), int(r["Text#"])))
    return candidates


def download_book_from_pg(row: dict) -> tuple[str, dict] | None:
    bid = row["Text#"].strip()
    urls = [
        f"https://www.gutenberg.org/cache/epub/{bid}/pg{bid}.txt",
        f"https://www.gutenberg.org/files/{bid}/{bid}-0.txt",
        f"https://www.gutenberg.org/files/{bid}/{bid}.txt",
    ]
    raw_text = None
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "PathFinder/2.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw_text = resp.read().decode("utf-8", errors="replace")
            if raw_text and len(raw_text) >= 5000:
                break
        except Exception:
            continue

    if not raw_text:
        return None

    clean_text = clean_gutenberg_text(raw_text)
    if len(clean_text) < 5000:
        return None

    title = " ".join(row.get("Title", "Sans titre").split())
    author, birth_year, death_year = parse_author_life(row.get("Authors", ""))
    release_date = row.get("Issued", "").strip() or "Unknown"
    ry_m = re.search(r"\b(199\d|20[0-2]\d)\b", release_date)
    release_year = int(ry_m.group(1)) if ry_m else 2026

    pub_year = extract_publish_year_safe(
        title=title,
        birth_year=birth_year,
        death_year=death_year,
        raw_text=raw_text,
        release_year=release_year,
    )

    subjects = [s.strip() for s in row.get("Subjects", "").split(";") if s.strip()][:5]
    file_path = OUTPUT_DIR / f"book_{bid}.txt"
    file_path.write_text(clean_text, encoding="utf-8")

    return bid, {
        "id": int(bid),
        "file_path": file_path.relative_to(PROJECT_ROOT).as_posix(),
        "title": title,
        "author": author,
        "word_count": len(clean_text.split()),
        "gutenberg_release_date": release_date,
        "first_publish_year": pub_year,
        "subjects": subjects,
    }


def build_library(target_count: int = 1000, workers: int = 12):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    METADATA_FILE.parent.mkdir(parents=True, exist_ok=True)

    metadata_db: dict[str, dict] = {}
    if METADATA_FILE.exists():
        metadata_db = json.loads(METADATA_FILE.read_text(encoding="utf-8"))

    valid_metadata = {}
    for book_id, info in metadata_db.items():
        fp = Path(info.get("file_path", ""))
        if not fp.is_absolute():
            fp = PROJECT_ROOT / fp
        if fp.exists():
            info["file_path"] = fp.relative_to(PROJECT_ROOT).as_posix()
            valid_metadata[book_id] = info
    metadata_db = valid_metadata

    start_count = len(metadata_db)
    count = start_count
    print(f"Catalogue actuel : {count} livres | Objectif : {target_count} (workers={workers})", flush=True)
    if count >= target_count:
        print("Objectif déjà atteint !")
        return

    candidates = load_english_catalog(set(metadata_db.keys()))
    print(f"{len(candidates)} livres anglophones disponibles dans le catalogue officiel.", flush=True)

    idx = 0
    t0 = time.time()

    while count < target_count and idx < len(candidates):
        needed = target_count - count
        chunk = candidates[idx : idx + max(60, min(needed * 2, 120))]
        idx += len(chunk)

        added = 0
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(download_book_from_pg, row): row for row in chunk}
            for fut in as_completed(futures):
                res = fut.result()
                if res is not None and count < target_count:
                    bid, entry = res
                    if bid not in metadata_db:
                        metadata_db[bid] = entry
                        count += 1
                        added += 1

        METADATA_FILE.write_text(
            json.dumps(metadata_db, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        elapsed = time.time() - t0
        speed = (count - start_count) / max(elapsed, 0.1)
        print(f"Progression : {count}/{target_count} livres (+{added} | {speed:.1f} livres/s)", flush=True)

    print(f"\nTerminé ! {len(metadata_db)} livres indexés dans {METADATA_FILE}.", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Construit ou étend la bibliothèque Gutenberg.")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--tier", type=int, choices=VALID_TIERS, default=None)
    parser.add_argument("--workers", type=int, default=12)
    args = parser.parse_args()

    if args.tier is not None:
        set_active_tier(args.tier)
        print(f"Palier actif configuré : {args.tier} livres (data/library_config.json)", flush=True)

    target = args.limit if args.limit is not None else get_active_tier()
    build_library(target_count=target, workers=args.workers)


if __name__ == "__main__":
    main()
