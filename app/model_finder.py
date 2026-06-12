from __future__ import annotations

from pathlib import Path

from .config import AppConfig
from .model_catalog import find_catalog_entry, load_catalog
from .model_index import ModelIndex, ModelRecord
from .model_inspector import inspect_model
from .utils import TARGET_MODEL_SUBDIRS, infer_model_type_from_path, safe_relative_to
from .utils import target_dir_for_type
from .workflow_parser import RequiredModel


def resolve_required_models(required: list[RequiredModel], config: AppConfig, index: ModelIndex) -> list[RequiredModel]:
    comfyui = Path(config.comfyui_path)
    catalog = load_catalog()
    for model in required:
        if model.model_type == "unknown":
            _infer_unknown_type_from_existing_files(model, config, index)
        model.destination_path = destination_for_model(comfyui, model, config.preserve_subfolders)
        model.suggested_folder = TARGET_MODEL_SUBDIRS.get(model.model_type, TARGET_MODEL_SUBDIRS["unknown"])
        if model.destination_path.exists():
            model.found_in_ssd = True
            model.ssd_path = model.destination_path
            model.size_bytes = model.destination_path.stat().st_size
            model.status = "ready"
            continue

        misplaced = find_comfyui_candidate_anywhere(config.comfyui_models_dir, model)
        if misplaced:
            model.found_in_ssd = True
            model.ssd_path = misplaced
            model.size_bytes = misplaced.stat().st_size
            model.status = "wrong_folder"
            continue

        candidates = find_library_candidates(model, index)
        compatible = _compatible_candidates(model, candidates)
        if len(compatible) == 1:
            record = compatible[0]
            if model.model_type == "unknown":
                _apply_type_from_path(model, Path(record.full_path), record.model_type_guess)
                model.destination_path = destination_for_model(comfyui, model, config.preserve_subfolders)
                model.suggested_folder = TARGET_MODEL_SUBDIRS.get(model.model_type, TARGET_MODEL_SUBDIRS["unknown"])
            model.found_in_library = True
            model.library_path = Path(record.full_path)
            model.size_bytes = record.size_bytes
            model.status = "to_copy"
        elif len(compatible) > 1:
            model.found_in_library = True
            model.status = "ambiguous"
        else:
            entry = find_catalog_entry(model.name, catalog)
            if entry:
                if entry.model_type and model.model_type == "unknown":
                    model.model_type = entry.model_type
                    model.destination_path = destination_for_model(comfyui, model, config.preserve_subfolders)
                model.download_url = entry.url
                model.download_sha256 = entry.sha256
                model.online_source = "Local catalog"
                model.online_confidence = "catalog"
                model.online_model_type = entry.model_type
                model.suggested_folder = TARGET_MODEL_SUBDIRS.get(model.model_type, TARGET_MODEL_SUBDIRS["unknown"])
                model.download_size_bytes = entry.size_bytes
                model.size_bytes = entry.size_bytes
                model.status = "downloadable"
            else:
                model.status = "unknown_type" if model.model_type == "unknown" else "missing_in_library"
    return required


def _infer_unknown_type_from_existing_files(model: RequiredModel, config: AppConfig, index: ModelIndex) -> None:
    comfy_candidate = find_comfyui_candidate_anywhere(config.comfyui_models_dir, model)
    if comfy_candidate:
        _apply_type_from_path(model, comfy_candidate)
        return

    candidates = find_library_candidates(model, index)
    if len(candidates) == 1:
        record = candidates[0]
        _apply_type_from_path(model, Path(record.full_path), record.model_type_guess)
        return

    guessed_types = {candidate.model_type_guess for candidate in candidates if candidate.model_type_guess}
    if len(guessed_types) == 1:
        model.model_type = guessed_types.pop() or "unknown"


def _apply_type_from_path(model: RequiredModel, path: Path, model_type_guess: str | None = None) -> None:
    folder_type = model_type_guess or infer_model_type_from_path(path) or "unknown"
    inspection = inspect_model(path, folder_type=folder_type)
    if inspection.model_type != "unknown":
        model.model_type = inspection.model_type
        model.online_model_type = inspection.model_type
        model.suggested_folder = inspection.suggested_folder


def destination_for_model(comfyui: Path, model: RequiredModel, preserve_subfolders: bool = True) -> Path:
    base = target_dir_for_type(comfyui, model.model_type)
    name = model.name.replace("\\", "/").strip()
    fallback = base / Path(name).name
    if not preserve_subfolders or "/" not in name:
        return fallback
    if Path(name).is_absolute() or any(part in {"", ".", ".."} for part in name.split("/")):
        return fallback
    candidate = base.joinpath(*name.split("/"))
    return candidate if safe_relative_to(candidate, base) else fallback


def find_library_candidates(model: RequiredModel, index: ModelIndex) -> list[ModelRecord]:
    candidates = index.search_relative_suffix(model.name)
    if not candidates:
        candidates = index.search_case_insensitive(model.name)
    return candidates


def find_comfyui_candidate_anywhere(models_dir: Path, model: RequiredModel) -> Path | None:
    if not models_dir.exists():
        return None
    target_name = Path(model.name.replace("\\", "/")).name.lower()
    for path in models_dir.rglob("*"):
        if path.is_file() and path.name.lower() == target_name:
            return path
    return None


def _compatible_candidates(model: RequiredModel, candidates: list[ModelRecord]) -> list[ModelRecord]:
    if model.model_type == "unknown":
        return candidates
    typed = [c for c in candidates if not c.model_type_guess or c.model_type_guess == model.model_type]
    return typed or candidates
