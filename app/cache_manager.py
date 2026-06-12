from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

from .config import AppConfig
from .model_index import ModelIndex
from .utils import MODEL_EXTENSIONS, TARGET_DIRS, infer_model_type_from_path, is_model_file, safe_relative_to, sha256_file


@dataclass
class CacheModel:
    filename: str
    model_type: str
    comfyui_path: Path
    relative_path: str
    size_bytes: int
    modified_time: float
    exists_in_library: bool = False
    library_match_path: Path | None = None
    size_matches: bool = False
    hash_matches: bool | None = None
    backup_status: str = "UNKNOWN"
    safe_to_delete: bool = False
    recommended_action: str = "Compare with library"

    def to_dict(self) -> dict:
        data = asdict(self)
        data["comfyui_path"] = str(self.comfyui_path)
        data["library_match_path"] = str(self.library_match_path) if self.library_match_path else None
        return data


def scan_comfyui_cache(config: AppConfig) -> list[CacheModel]:
    root = config.comfyui_models_dir
    results: list[CacheModel] = []
    if not root.exists():
        return results
    for path in root.rglob("*"):
        if not path.is_file() or not is_model_file(path):
            continue
        model_type = infer_model_type_from_path(path) or "unknown"
        stat = path.stat()
        results.append(
            CacheModel(
                filename=path.name,
                model_type=model_type,
                comfyui_path=path,
                relative_path=path.relative_to(root).as_posix(),
                size_bytes=stat.st_size,
                modified_time=stat.st_mtime,
            )
        )
    return results


def compare_cache_with_library(models: list[CacheModel], index: ModelIndex, verify_hash: bool = False) -> list[CacheModel]:
    for model in models:
        candidates = index.search_case_insensitive(model.filename)
        same_size = [candidate for candidate in candidates if candidate.size_bytes == model.size_bytes]
        if same_size:
            library_path = Path(same_size[0].full_path)
            model.exists_in_library = True
            model.size_matches = True
            model.library_match_path = library_path
            if verify_hash:
                model.hash_matches = sha256_file(model.comfyui_path) == index.calculate_sha256_on_demand(library_path)
                if not model.hash_matches:
                    model.backup_status = "CONFLICT"
                    model.safe_to_delete = False
                    model.recommended_action = "Review hash mismatch"
                    continue
            model.backup_status = "READY_BACKED_UP"
            model.safe_to_delete = True
            model.recommended_action = "SAFE_TO_DELETE"
        elif candidates:
            model.exists_in_library = True
            model.backup_status = "CONFLICT"
            model.recommended_action = "Review conflict"
        else:
            model.backup_status = "NEEDS_BACKUP"
            model.recommended_action = "Backup to library"
    return models


def cache_summary(models: list[CacheModel]) -> dict:
    total_size = sum(m.size_bytes for m in models)
    safe = [m for m in models if m.safe_to_delete]
    return {
        "total_models": len(models),
        "total_size_bytes": total_size,
        "backed_up": sum(1 for m in models if m.backup_status == "READY_BACKED_UP"),
        "needs_backup": sum(1 for m in models if m.backup_status == "NEEDS_BACKUP"),
        "conflicts": sum(1 for m in models if m.backup_status == "CONFLICT"),
        "safe_to_delete": len(safe),
        "recoverable_size_bytes": sum(m.size_bytes for m in safe),
    }


def is_valid_comfyui_model_path(path: Path, config: AppConfig) -> bool:
    models_root = config.comfyui_models_dir
    return (
        path.exists()
        and path.is_file()
        and safe_relative_to(path, models_root)
        and path.suffix.lower() in MODEL_EXTENSIONS
        and not path.name.lower().endswith(".partial")
    )
