from __future__ import annotations

from datetime import datetime
from pathlib import Path

from .cache_manager import CacheModel
from .copy_manager import safe_copy_model
from .utils import FOLDER_TYPE_HINTS, TARGET_DIRS


def backup_cache_model(
    model: CacheModel,
    library_root: Path,
    verify_hash: bool = False,
    overwrite: bool = False,
    progress=None,
    should_cancel=None,
) -> Path:
    type_folder = _library_folder_for_type(model.model_type)
    destination = library_root / type_folder / model.filename
    if destination.exists() and destination.stat().st_size != model.size_bytes and not overwrite:
        stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
        destination = destination.with_name(f"{destination.stem}__backup_from_comfyui_{stamp}{destination.suffix}")
    return safe_copy_model(
        model.comfyui_path,
        destination,
        verify_hash=verify_hash,
        overwrite=overwrite,
        progress=progress,
        should_cancel=should_cancel,
    )


def _library_folder_for_type(model_type: str) -> str:
    rel = TARGET_DIRS.get(model_type, TARGET_DIRS["unknown"])
    parts = Path(rel).parts
    if len(parts) > 1:
        return parts[-1]
    for folder, kind in FOLDER_TYPE_HINTS.items():
        if kind == model_type:
            return folder
    return "_unknown_from_workflows"
