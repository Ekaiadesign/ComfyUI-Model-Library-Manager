from __future__ import annotations

import json
from pathlib import Path

from .cache_manager import CacheModel, cache_summary
from .workflow_parser import RequiredModel


def workflow_summary(models: list[RequiredModel]) -> dict:
    return {
        "total": len(models),
        "ready": sum(1 for m in models if m.status == "ready"),
        "to_copy": sum(1 for m in models if m.status == "to_copy"),
        "missing": sum(1 for m in models if m.status == "missing_in_library"),
        "ambiguous": sum(1 for m in models if m.status == "ambiguous"),
        "unknown": sum(1 for m in models if m.status == "unknown_type"),
        "downloadable": sum(1 for m in models if m.status == "downloadable"),
        "wrong_folder": sum(1 for m in models if m.status == "wrong_folder"),
    }


def export_workflow_report(workflow_name: str, models: list[RequiredModel], output: Path) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "workflow": workflow_name,
        "required_models": [m.to_dict() for m in models],
        "summary": workflow_summary(models),
    }
    with output.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    return output


def export_cache_report(models: list[CacheModel], output: Path) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "comfyui_cache_summary": cache_summary(models),
        "models": [m.to_dict() for m in models],
    }
    with output.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    return output
