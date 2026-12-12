"""Test d'acceptation global de la bibliothèque (schéma, dates, descriptions et paliers)."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from vocabulary_acquisition_path_planner.library_tiers import (
    VALID_TIERS,
    get_active_tier,
    load_books_metadata,
)

METADATA_FILE = PROJECT_ROOT / "data" / "books_metadata.json"
REQUIRED_KEYS = {
    "id",
    "file_path",
    "title",
    "author",
    "word_count",
    "gutenberg_release_date",
    "first_publish_year",
}


def run_acceptance_checks(check_descriptions: bool = False) -> None:
    assert METADATA_FILE.exists(), f"Fichier introuvable : {METADATA_FILE}"
    db = json.loads(METADATA_FILE.read_text(encoding="utf-8"))
    assert len(db) >= 1000, f"La base doit contenir au moins 1000 livres (actuel : {len(db)})"

    active_tier = get_active_tier()
    assert active_tier in VALID_TIERS, f"Palier actif invalide : {active_tier}"
    tiered_db = load_books_metadata(tier=active_tier)
    assert len(tiered_db) == min(active_tier, len(db)), "Erreur de filtrage sur le palier actif"

    schema_errors = []
    missing_files = []
    date_errors = []
    desc_errors = []

    for bid, info in db.items():
        missing_keys = REQUIRED_KEYS - set(info.keys())
        if missing_keys:
            schema_errors.append((bid, missing_keys))

        fp = Path(info.get("file_path", ""))
        if not fp.is_absolute():
            fp = PROJECT_ROOT / fp
        if not fp.exists() or fp.stat().st_size < 1000:
            missing_files.append(bid)

        pub = info.get("first_publish_year")
        if not isinstance(pub, int) or not (-800 <= pub <= 2026):
            date_errors.append((bid, "Année hors bornes", pub))
        else:
            gm = re.search(r"\b(199\d|20[0-2]\d)\b", str(info.get("gutenberg_release_date", "")))
            if gm and pub > int(gm.group(1)):
                date_errors.append((bid, "Post-Gutenberg", pub))

        if check_descriptions or "description" in info:
            desc = info.get("description", "")
            if not isinstance(desc, str) or len(desc.strip()) < 40:
                desc_errors.append((bid, "Description vide ou trop courte"))
            elif len(desc.splitlines()) > 8:
                desc_errors.append((bid, f"Trop de lignes ({len(desc.splitlines())} > 8)"))

    print("==================================================")
    print(f"RAPPORT DE VALIDATION ({len(db)} LIVRES | PALIER ACTIF : {active_tier})")
    print("==================================================")
    print(f"1. Erreurs de schéma          : {len(schema_errors)}")
    print(f"2. Fichiers manquants / < 1Ko : {len(missing_files)}")
    print(f"3. Anomalies chronologiques   : {len(date_errors)}")
    print(f"4. Erreurs de description     : {len(desc_errors)}")

    assert not schema_errors, f"Erreurs de schéma : {schema_errors[:5]}"
    assert not missing_files, f"Fichiers manquants : {missing_files[:5]}"
    assert not date_errors, f"Anomalies de dates : {date_errors[:5]}"
    assert not desc_errors, f"Erreurs de descriptions : {desc_errors[:5]}"
    print("SUCCÈS : 100% des contrôles sont au vert.")


if __name__ == "__main__":
    check_desc = "--with-descriptions" in sys.argv
    run_acceptance_checks(check_descriptions=check_desc)
