"""Génère une description de type '4e de couverture' (max 7-8 lignes) pour chaque livre
de data/books_metadata.json en combinant Open Library, Wikipédia et extraction locale."""

from __future__ import annotations

import argparse
import json
import re
import sys
import textwrap
import time
import urllib.parse
import ssl
import urllib.request
ssl._create_default_https_context = ssl._create_unverified_context

from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from vocabulary_acquisition_path_planner.library_tiers import get_active_tier, load_books_metadata

METADATA_FILE = PROJECT_ROOT / "data" / "books_metadata.json"


def format_back_cover(raw_desc: str, max_lines: int = 7, line_width: int = 92) -> str:
    """Nettoie et formate un résumé en 4e de couverture de 7-8 lignes maximum."""
    text = re.sub(r"<[^>]+>", " ", raw_desc)
    text = re.sub(r"\[[^\]]+\]", "", text)
    text = re.sub(r"http\S+", "", text)
    text = " ".join(text.split()).strip()
    if not text:
        return ""

    # Coupe proprement sur une fin de phrase autour de 550-620 caractères
    max_chars = max_lines * line_width
    if len(text) > max_chars:
        cut = text[:max_chars]
        last_dot = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
        if last_dot > max_chars // 2:
            text = cut[: last_dot + 1]
        else:
            text = cut.rsplit(" ", 1)[0].rstrip(",;:") + "..."

    lines = textwrap.wrap(text, width=line_width)
    if len(lines) > 8:
        lines = lines[:7]
        lines[-1] = lines[-1].rstrip(".,;:") + "..."
    return "\n".join(lines)


def fetch_openlibrary_description(title: str, author: str) -> str | None:
    """Récupère la description éditoriale sur Open Library."""
    clean_title = re.split(r"[:;(]|,\s*(?:Vol|Volume|Part|Book)", title, flags=re.I)[0].strip()
    first_author = author.split(";")[0].split(",")[0].strip()
    if len(clean_title) < 3:
        return None

    query = f"title={urllib.parse.quote(clean_title[:80])}"
    if first_author and first_author.lower() not in {"inconnu", "various", "anonymous", "unknown"}:
        query += f"&author={urllib.parse.quote(first_author[:50])}"

    search_url = f"https://openlibrary.org/search.json?{query}&limit=3&fields=key"
    try:
        req = urllib.request.Request(search_url, headers={"User-Agent": "PathFinder/2.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            docs = json.loads(resp.read().decode("utf-8")).get("docs", [])
        for doc in docs:
            work_key = doc.get("key")
            if not work_key:
                continue
            w_url = f"https://openlibrary.org{work_key}.json"
            w_req = urllib.request.Request(w_url, headers={"User-Agent": "PathFinder/2.0"})
            with urllib.request.urlopen(w_req, timeout=8) as w_resp:
                w_data = json.loads(w_resp.read().decode("utf-8"))
            desc = w_data.get("description")
            if isinstance(desc, dict):
                desc = desc.get("value", "")
            if isinstance(desc, str) and len(desc.strip()) >= 80:
                return desc.strip()
    except Exception:
        return None
    return None


def fetch_wikipedia_summary(title: str) -> str | None:
    """Récupère l'introduction encyclopédique de l'œuvre sur Wikipédia EN."""
    clean_title = re.split(r"[:;(]|,\s*(?:Vol|Volume|Part|Book)", title, flags=re.I)[0].strip()
    if len(clean_title) < 4:
        return None
    slug = urllib.parse.quote(clean_title.replace(" ", "_"))
    url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "PathFinder/2.0"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if data.get("type") == "standard":
            extract = data.get("extract", "").strip()
            if len(extract) >= 100 and "may refer to:" not in extract:
                return extract
    except Exception:
        return None
    return None


def build_extractive_back_cover(info: dict) -> str:
    """Construit une 4e de couverture narrative à partir des métadonnées et du début du texte."""
    title = info.get("title", "This work")
    author = info.get("author", "an unknown author")
    year = info.get("first_publish_year")
    subjects = info.get("subjects") or []

    intro = f"Published in {year}, '{title}' by {author}" if year else f"'{title}' by {author}"
    if subjects:
        clean_subj = [s.split("--")[0].strip().lower() for s in subjects[:3]]
        intro += f" explores themes of {', '.join(dict.fromkeys(clean_subj))}."
    else:
        intro += " is a classic work preserved in the Project Gutenberg collection."

    excerpt = ""
    fp = Path(info.get("file_path", ""))
    if not fp.is_absolute():
        fp = PROJECT_ROOT / fp
    if fp.exists():
        raw = fp.read_text(encoding="utf-8", errors="ignore")[:18000]
        # Saute l'en-tête éditorial / sommaire en cherchant les premiers paragraphes narratifs denses
        paragraphs = [p.strip() for p in re.split(r"\r?\n\r?\n", raw) if len(p.strip()) > 180]
        narrative = [
            " ".join(p.split())
            for p in paragraphs
            if not re.search(r"chapter\s+[ivx0-9]+\s*$|contents|produced by|transcriber|illustration", p, re.I)
            and p.count(".") >= 2
        ]
        if narrative:
            excerpt = " " + " ".join(narrative[:2])

    return intro + excerpt


FAST_MODE = False


def generate_description_for_book(book_id: str, info: dict) -> tuple[str, str]:
    """Génère la description finale formatée (max 7-8 lignes) pour un livre."""
    title = info.get("title", "")
    author = info.get("author", "")

    raw_desc = None
    if not FAST_MODE:
        raw_desc = fetch_openlibrary_description(title, author)
        if not raw_desc:
            raw_desc = fetch_wikipedia_summary(title)
    if not raw_desc:
        raw_desc = build_extractive_back_cover(info)

    formatted = format_back_cover(raw_desc)
    if not formatted:
        formatted = format_back_cover(build_extractive_back_cover(info))
    return book_id, formatted


def main():
    parser = argparse.ArgumentParser(description="Ajoute une description de 7-8 lignes max à chaque livre.")
    parser.add_argument(
        "--tier",
        type=int,
        default=None,
        help="Limite le traitement au palier spécifié (défaut: palier actif).",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Traite l'intégralité de data/books_metadata.json.",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=16,
        help="Nombre de workers parallèles (défaut: 16).",
    )
    parser.add_argument(
        "--fast",
        action="store_true",
        help="Génère instantanément les 4e de couverture restantes depuis les textes locaux.",
    )
    args = parser.parse_args()
    global FAST_MODE
    FAST_MODE = args.fast

    full_db: dict[str, dict] = json.loads(METADATA_FILE.read_text(encoding="utf-8"))
    if args.all:
        target_ids = list(full_db.keys())
    else:
        tier = args.tier if args.tier is not None else get_active_tier()
        target_ids = list(load_books_metadata(tier=tier).keys())

    todo = [bid for bid in target_ids if not str(full_db[bid].get("description", "")).strip()]
    print(f"Descriptions à générer : {len(todo)}/{len(target_ids)} livres ciblés...", flush=True)

    if not todo:
        print("Toutes les descriptions ciblées sont déjà renseignées.")
        return

    chunk_size = 50
    done = 0
    for i in range(0, len(todo), chunk_size):
        chunk = todo[i : i + chunk_size]
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(generate_description_for_book, bid, full_db[bid]): bid for bid in chunk}
            for fut in as_completed(futures):
                bid, desc = fut.result()
                full_db[bid]["description"] = desc
                done += 1

        METADATA_FILE.write_text(
            json.dumps(full_db, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"Progression descriptions : {done}/{len(todo)}...", flush=True)
        time.sleep(0.2)

    print(f"Terminé ! {done} descriptions ajoutées dans {METADATA_FILE}.")


if __name__ == "__main__":
    main()
