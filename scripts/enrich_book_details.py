"""Ajoute une description (4e de couverture) et un lien vers la couverture à chaque livre.

Pour chaque livre de data/books_metadata.json, le script :
1. retrouve son numéro Project Gutenberg (`gutenberg_id`) grâce au catalogue
   https://www.gutenberg.org/cache/epub/feeds/pg_catalog.csv (les identifiants
   du jeu de données Hugging Face ne correspondent pas toujours à Gutenberg) ;
2. lit le résumé (`description`) et la couverture (`cover_url`) dans la fiche RDF
   https://www.gutenberg.org/cache/epub/<id>/pg<id>.rdf

Le script ne traite que les livres qui n'ont pas encore de `gutenberg_id`,
on peut donc le relancer après avoir téléchargé de nouveaux livres.
Une description déjà présente (par ex. venant de scripts/enrich_descriptions.py)
est gardée ; elle n'est remplacée que si elle est vide ou de mauvaise qualité.
"""

import csv
import html
import io
import json
import re
import textwrap
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
METADATA_FILE = PROJECT_ROOT / "data" / "books_metadata.json"
CATALOG_URL = "https://www.gutenberg.org/cache/epub/feeds/pg_catalog.csv"
RDF_URL = "https://www.gutenberg.org/cache/epub/{id}/pg{id}.rdf"
SUMMARY_PATTERN = re.compile(r"<pgterms:marc520>(.*?)</pgterms:marc520>", re.DOTALL)
AUTO_SUMMARY_NOTE = "(This is an automatically generated summary.)"
COVER_PATTERN = re.compile(
    r'rdf:about="(https://www\.gutenberg\.org/cache/epub/\d+/pg\d+\.cover\.medium\.jpg)"'
)


def download(url: str, timeout: int = 60) -> str | None:
    for _ in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", errors="ignore")
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            print(f"Erreur HTTP {error.code} ({url}) — nouvel essai...", flush=True)
        except (urllib.error.URLError, TimeoutError) as error:
            print(f"Erreur réseau ({error}) — nouvel essai...", flush=True)
        time.sleep(5)
    return None


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFD", str(text or ""))
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.replace("&", " and ")).split())


def title_head(title: str) -> str:
    return normalize(re.split(r"[;:\n]|, or,|\bor,", str(title or ""))[0])


def last_name(author: str) -> str:
    words = [
        w for w in normalize(re.sub(r"\(.*?\)", "", author or "")).split()
        if w not in {"pere", "fils", "jr", "sr"}
    ]
    return words[-1] if words else ""


def significant_words(text: str) -> set[str]:
    return {w for w in normalize(text).split() if len(w) > 3}


def load_catalog() -> dict[str, dict[str, str]]:
    print("Téléchargement du catalogue Gutenberg...", flush=True)
    content = download(CATALOG_URL, timeout=300)
    if content is None:
        raise RuntimeError("Impossible de télécharger le catalogue Gutenberg.")
    return {
        row["Text#"]: row
        for row in csv.DictReader(io.StringIO(content))
        if row.get("Type") == "Text"
    }


def find_gutenberg_id(book_id: str, info: dict, catalog, by_title, by_head) -> str | None:
    title = info.get("title", "")
    author = info.get("author", "")

    direct = catalog.get(book_id)
    if direct and (
        normalize(direct["Title"]) == normalize(title)
        or title_head(direct["Title"]) == title_head(title)
    ):
        return book_id

    name = last_name(author)
    for candidates in (by_title.get(normalize(title)), by_head.get(title_head(title))):
        if not candidates:
            continue
        matching = [c for c in candidates if name and name in normalize(c["Authors"]).split()]
        if not matching and (not name or re.search(r"unknown|anonymous|various", normalize(author))):
            matching = candidates
        if matching:
            english = [c for c in matching if "en" in c["Language"].split("; ")]
            return min(english or matching, key=lambda c: int(c["Text#"]))["Text#"]

    # Les identifiants du jeu de données ont souvent un chiffre en plus à la fin.
    words = significant_words(title)
    for candidate_id in (book_id, book_id[:-1]):
        row = catalog.get(candidate_id)
        if row and words & significant_words(row["Title"]):
            return candidate_id
    return None


def is_weak_description(description: str | None) -> bool:
    """Description absente, trop courte, générique ou contenant la licence Gutenberg."""
    text = (description or "").strip()
    return (
        len(text) < 120
        or re.match(r"Published in \d+, '.*' by .* explores themes of", text) is not None
        or re.search(r"Project Gutenberg License|This eBook is for the use|www\.gutenberg\.org", text)
        is not None
    )


def format_back_cover(text: str, max_lines: int = 7, line_width: int = 92) -> str:
    """Même mise en forme que scripts/enrich_descriptions.py : 7 lignes de 92 caractères."""
    text = " ".join(text.replace(AUTO_SUMMARY_NOTE, "").split()).strip()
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


def fetch_details(gutenberg_id: str) -> tuple[str | None, str | None]:
    rdf = download(RDF_URL.format(id=gutenberg_id))
    if rdf is None:
        return None, None
    summary = SUMMARY_PATTERN.search(rdf)
    cover = COVER_PATTERN.search(rdf)
    description = format_back_cover(html.unescape(summary.group(1))) if summary else None
    return description, cover.group(1) if cover else None


def save(metadata: dict) -> None:
    METADATA_FILE.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")


def enrich_book_details():
    metadata = json.loads(METADATA_FILE.read_text(encoding="utf-8"))
    missing = [book_id for book_id, info in metadata.items() if not info.get("gutenberg_id")]
    print(f"{len(missing)} livres à compléter.", flush=True)
    if not missing:
        return

    catalog = load_catalog()
    by_title: dict[str, list] = {}
    by_head: dict[str, list] = {}
    for row in catalog.values():
        by_title.setdefault(normalize(row["Title"]), []).append(row)
        by_head.setdefault(title_head(row["Title"]), []).append(row)

    for index, book_id in enumerate(missing, start=1):
        info = metadata[book_id]
        gutenberg_id = find_gutenberg_id(book_id, info, catalog, by_title, by_head)
        if gutenberg_id is None:
            print(f"Livre {book_id} introuvable dans le catalogue : {info.get('title')}", flush=True)
            continue

        description, cover = fetch_details(gutenberg_id)
        info["gutenberg_id"] = int(gutenberg_id)
        info["cover_url"] = cover or (
            f"https://www.gutenberg.org/cache/epub/{gutenberg_id}/pg{gutenberg_id}.cover.medium.jpg"
        )
        if description and is_weak_description(info.get("description")):
            info["description"] = description

        if index % 25 == 0:
            save(metadata)
            print(f"Progression : {index}/{len(missing)}", flush=True)
        time.sleep(0.3)  # politesse envers gutenberg.org

    save(metadata)
    with_description = sum(1 for info in metadata.values() if info.get("description"))
    print(f"Terminé : {with_description}/{len(metadata)} livres ont une description.", flush=True)


if __name__ == "__main__":
    enrich_book_details()
