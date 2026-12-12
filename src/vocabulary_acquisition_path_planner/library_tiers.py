"""Gestion des paliers de taille de bibliothèque (1 000 / 10 000 / 100 000 livres)."""

from __future__ import annotations

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
METADATA_FILE = PROJECT_ROOT / "data" / "books_metadata.json"
CONFIG_FILE = PROJECT_ROOT / "data" / "library_config.json"
VALID_TIERS = (1000, 10000, 100000)


def get_active_tier() -> int:
    """Retourne le palier actif configuré (1000, 10000 ou 100000)."""
    if CONFIG_FILE.exists():
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            tier = int(data.get("active_tier", 1000))
            if tier in VALID_TIERS:
                return tier
        except Exception:
            pass
    return 1000


def set_active_tier(tier: int) -> int:
    """Définit le palier actif dans data/library_config.json."""
    if tier not in VALID_TIERS:
        raise ValueError(f"Palier invalide ({tier}). Valeurs autorisées : {VALID_TIERS}")
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(
        json.dumps({"active_tier": tier}, indent=2) + "\n",
        encoding="utf-8",
    )
    return tier


def load_books_metadata(
    tier: int | None = None,
    metadata_path: Path = METADATA_FILE,
) -> dict[str, dict]:
    """Charge les métadonnées limitées au palier choisi (triées par popularité)."""
    if not metadata_path.exists():
        return {}
    db: dict[str, dict] = json.loads(metadata_path.read_text(encoding="utf-8"))
    limit = tier if tier is not None else get_active_tier()
    if limit >= len(db):
        return db

    # Priorité aux livres déjà présents (ou triés par download_count décroissant)
    ordered = sorted(
        db.items(),
        key=lambda item: (
            1 if item[1].get("download_count") is None else 0,
            -(item[1].get("download_count") or 0),
            int(item[0]) if str(item[0]).isdigit() else 10**9,
        ),
    )
    return dict(ordered[:limit])
