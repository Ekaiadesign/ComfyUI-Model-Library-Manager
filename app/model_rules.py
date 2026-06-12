from __future__ import annotations

import json
from pathlib import Path

from .utils import BASE_DIR


def default_rules_path() -> Path:
    return BASE_DIR / "data" / "default_rules.json"


def load_rules(path: Path | None = None) -> dict[str, list[dict]]:
    path = path or default_rules_path()
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)
