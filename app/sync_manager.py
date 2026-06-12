from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

from .config import AppConfig
from .copy_manager import safe_copy_model
from .model_inspector import inspect_model
from .utils import infer_model_type_from_path, is_model_file, sha256_file


@dataclass
class ModelLocation:
    path: Path
    root: Path
    relative_path: str
    filename: str
    model_type: str
    detected_type: str
    type_confidence: str
    type_source: str
    suggested_folder: str
    size_bytes: int
    modified_time: float


@dataclass
class SyncModel:
    relative_path: str
    filename: str
    model_type: str
    status: str
    type_confidence: str = "unknown"
    type_source: str = ""
    suggested_folder: str = ""
    folder_check: str = ""
    comfyui_path: Path | None = None
    library_path: Path | None = None
    comfyui_size: int | None = None
    library_size: int | None = None
    size_matches: bool = False
    action: str = ""

    def to_dict(self) -> dict:
        data = asdict(self)
        data["comfyui_path"] = str(self.comfyui_path) if self.comfyui_path else None
        data["library_path"] = str(self.library_path) if self.library_path else None
        return data


def scan_models_root(root: Path) -> list[ModelLocation]:
    if not root.exists() or not root.is_dir():
        return []
    results: list[ModelLocation] = []
    for path in root.rglob("*"):
        if not path.is_file() or not is_model_file(path):
            continue
        stat = path.stat()
        folder_type = infer_model_type_from_path(path) or "unknown"
        inspection = inspect_model(path, folder_type=folder_type)
        results.append(
            ModelLocation(
                path=path,
                root=root,
                relative_path=path.relative_to(root).as_posix(),
                filename=path.name,
                model_type=inspection.model_type,
                detected_type=inspection.model_type,
                type_confidence=inspection.confidence,
                type_source=inspection.source,
                suggested_folder=inspection.suggested_folder,
                size_bytes=stat.st_size,
                modified_time=stat.st_mtime,
            )
        )
    return results


def compare_comfyui_and_libraries(config: AppConfig, verify_hash: bool = False) -> list[SyncModel]:
    comfy_models = _first_by_relative_path(scan_models_root(config.comfyui_models_dir))
    library_models: dict[str, ModelLocation] = {}
    for root in config.library_roots:
        library_models.update(_first_by_relative_path(scan_models_root(root)))

    rows: list[SyncModel] = []
    for key in sorted(set(comfy_models) | set(library_models)):
        comfy = comfy_models.get(key)
        library = library_models.get(key)
        sample = comfy or library
        assert sample is not None
        if comfy and library:
            size_matches = comfy.size_bytes == library.size_bytes
            hash_matches = True
            if size_matches and verify_hash:
                hash_matches = sha256_file(comfy.path) == sha256_file(library.path)
            status = "IN_BOTH" if size_matches and hash_matches else "CONFLICT"
            action = "Safe to delete from ComfyUI" if status == "IN_BOTH" else "Review size/hash mismatch"
        elif comfy:
            size_matches = False
            status = "ONLY_COMFYUI"
            action = "Copy to library"
        else:
            size_matches = False
            status = "ONLY_LIBRARY"
            action = "Copy to ComfyUI"
        folder_check = _folder_check(sample)
        if folder_check and status == "IN_BOTH":
            action = folder_check

        rows.append(
            SyncModel(
                relative_path=sample.relative_path,
                filename=sample.filename,
                model_type=sample.model_type,
                type_confidence=sample.type_confidence,
                type_source=sample.type_source,
                suggested_folder=sample.suggested_folder,
                folder_check=folder_check,
                status=status,
                comfyui_path=comfy.path if comfy else None,
                library_path=library.path if library else None,
                comfyui_size=comfy.size_bytes if comfy else None,
                library_size=library.size_bytes if library else None,
                size_matches=size_matches,
                action=action,
            )
        )
    return rows


def _folder_check(model: ModelLocation) -> str:
    if not model.suggested_folder or model.model_type == "unknown" or model.type_source == "folder":
        return ""
    normalized = model.relative_path.replace("\\", "/").lower()
    expected = model.suggested_folder.replace("\\", "/").lower().rstrip("/")
    if normalized == Path(model.filename).name.lower():
        return f"Suggested folder: {model.suggested_folder}"
    if not normalized.startswith(expected + "/"):
        return f"Possible wrong folder: {model.suggested_folder}"
    return ""


def copy_sync_models_to_comfyui(models: list[SyncModel], config: AppConfig, verify_hash: bool = False) -> list[Path]:
    copied: list[Path] = []
    for model in models:
        if not model.library_path:
            continue
        destination = config.comfyui_models_dir / model.relative_path
        copied.append(safe_copy_model(model.library_path, destination, verify_hash=verify_hash))
    return copied


def copy_sync_models_to_library(
    models: list[SyncModel],
    library_root: Path,
    verify_hash: bool = False,
) -> list[Path]:
    copied: list[Path] = []
    for model in models:
        if not model.comfyui_path:
            continue
        destination = library_root / model.relative_path
        copied.append(safe_copy_model(model.comfyui_path, destination, verify_hash=verify_hash))
    return copied


def _first_by_relative_path(models: list[ModelLocation]) -> dict[str, ModelLocation]:
    by_key: dict[str, ModelLocation] = {}
    for model in models:
        by_key.setdefault(model.relative_path.lower(), model)
    return by_key
