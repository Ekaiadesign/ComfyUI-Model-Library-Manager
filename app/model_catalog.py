from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .utils import BASE_DIR


@dataclass
class CatalogEntry:
    filename: str
    url: str
    model_type: str | None = None
    sha256: str | None = None
    size_bytes: int | None = None
    notes: str = ""


def catalog_path() -> Path:
    return BASE_DIR / "data" / "model_catalog.json"


def load_catalog(path: Path | None = None) -> dict[str, CatalogEntry]:
    path = path or catalog_path()
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as handle:
        raw = json.load(handle)
    entries: dict[str, CatalogEntry] = {}
    if isinstance(raw, dict):
        iterable = raw.get("models", [])
    else:
        iterable = raw
    for item in iterable:
        if not isinstance(item, dict) or not item.get("filename") or not item.get("url"):
            continue
        entry = CatalogEntry(
            filename=item["filename"],
            url=item["url"],
            model_type=item.get("model_type"),
            sha256=item.get("sha256"),
            size_bytes=item.get("size_bytes"),
            notes=item.get("notes", ""),
        )
        entries[entry.filename.lower()] = entry
    return entries


def find_catalog_entry(filename_or_path: str, catalog: dict[str, CatalogEntry] | None = None) -> CatalogEntry | None:
    catalog = catalog if catalog is not None else load_catalog()
    name = Path(filename_or_path.replace("\\", "/")).name.lower()
    return catalog.get(name) or catalog.get(filename_or_path.lower())
