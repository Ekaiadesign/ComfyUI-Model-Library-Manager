from __future__ import annotations

from pathlib import Path

from .cache_manager import CacheModel, is_valid_comfyui_model_path
from .config import AppConfig
from .utils import safe_relative_to


def validate_delete_candidate(model: CacheModel, config: AppConfig) -> tuple[bool, str]:
    path = Path(model.comfyui_path)
    if not is_valid_comfyui_model_path(path, config):
        return False, "The path is not a valid ComfyUI model file."
    for root in config.library_roots:
        if root.exists() and safe_relative_to(path, root):
            return False, "Refusing to delete a file inside a model library."
    if not model.safe_to_delete and not config.allow_force_delete_without_backup:
        return False, "No verified library backup exists."
    return True, "OK"


def delete_cache_model(model: CacheModel, config: AppConfig) -> None:
    ok, message = validate_delete_candidate(model, config)
    if not ok:
        raise PermissionError(message)
    path = Path(model.comfyui_path)
    if config.use_recycle_bin:
        try:
            from send2trash import send2trash

            send2trash(str(path))
            return
        except ImportError:
            pass
    path.unlink()
