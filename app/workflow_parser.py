from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from PIL import Image

from .model_rules import load_rules
from .utils import MODEL_EXTENSIONS, normalized_model_name

MODEL_STRING_RE = re.compile(
    r"([^\"'\s]+(?:\.safetensors|\.ckpt|\.pt|\.pth|\.bin|\.gguf|\.onnx))",
    re.IGNORECASE,
)


@dataclass
class RequiredModel:
    name: str
    model_type: str = "unknown"
    source_node_type: str | None = None
    source_field: str | None = None
    confidence: str = "generic"
    found_in_ssd: bool = False
    found_in_library: bool = False
    ssd_path: Path | None = None
    library_path: Path | None = None
    destination_path: Path | None = None
    download_url: str | None = None
    download_sha256: str | None = None
    online_source: str | None = None
    online_confidence: str | None = None
    online_repo: str | None = None
    online_model_type: str | None = None
    suggested_folder: str | None = None
    download_size_bytes: int | None = None
    size_bytes: int | None = None
    status: str = "missing_in_ssd"

    def to_dict(self) -> dict:
        data = asdict(self)
        for key in ("ssd_path", "library_path", "destination_path"):
            data[key] = str(data[key]) if data[key] else None
        return data


def load_workflow_from_file(path: Path) -> Any:
    suffix = path.suffix.lower()
    if suffix == ".json":
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    if suffix in {".png", ".webp"}:
        return load_workflow_from_image(path)
    raise ValueError(f"Unsupported workflow file: {path}")


def load_workflow_from_text(text: str) -> Any:
    return json.loads(text)


def load_workflow_from_image(path: Path) -> Any:
    with Image.open(path) as image:
        info = dict(image.info or {})
    for key in ("workflow", "prompt", "comfy", "ComfyUI", "parameters"):
        value = info.get(key)
        if not value:
            continue
        parsed = _try_parse_metadata_json(value)
        if parsed is not None:
            return parsed
    raise ValueError("No embedded workflow metadata was found in this image.")


def parse_required_models(workflow: Any, rules: dict[str, list[dict]] | None = None) -> list[RequiredModel]:
    rules = rules if rules is not None else load_rules()
    found: dict[tuple[str, str], RequiredModel] = {}

    for node_id, node_type, inputs, raw_node in _iter_nodes(workflow):
        for rule in rules.get(node_type, []):
            field = rule.get("input")
            if field and isinstance(inputs, dict) and isinstance(inputs.get(field), str):
                name = normalized_model_name(inputs[field])
                if _looks_like_model(name):
                    _add_model(
                        found,
                        RequiredModel(
                            name=name,
                            model_type=rule.get("type", "unknown"),
                            source_node_type=node_type,
                            source_field=field,
                            confidence="rule",
                        ),
                    )
        _scan_generic(raw_node, found, node_type=node_type, field_prefix=str(node_id))

    if not found:
        _scan_generic(workflow, found, node_type=None, field_prefix="workflow")

    return list(found.values())


def _iter_nodes(workflow: Any):
    if isinstance(workflow, dict) and "prompt" in workflow and isinstance(workflow["prompt"], dict):
        workflow = workflow["prompt"]
    if isinstance(workflow, dict) and "nodes" in workflow and isinstance(workflow["nodes"], list):
        for node in workflow["nodes"]:
            if isinstance(node, dict):
                yield node.get("id", ""), node.get("type") or node.get("class_type") or "", node.get("inputs", {}), node
        return
    if isinstance(workflow, dict):
        for node_id, node in workflow.items():
            if isinstance(node, dict) and ("class_type" in node or "inputs" in node):
                yield node_id, node.get("class_type") or node.get("type") or "", node.get("inputs", {}), node


def _scan_generic(value: Any, found: dict[tuple[str, str], RequiredModel], node_type: str | None, field_prefix: str) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            _scan_generic(child, found, node_type, f"{field_prefix}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _scan_generic(child, found, node_type, f"{field_prefix}.{index}")
    elif isinstance(value, str):
        for match in MODEL_STRING_RE.findall(value):
            name = normalized_model_name(match)
            if _looks_like_model(name):
                _add_model(
                    found,
                    RequiredModel(
                        name=name,
                        model_type="unknown",
                        source_node_type=node_type,
                        source_field=field_prefix,
                        confidence="generic",
                        status="unknown_type",
                    ),
                )


def _add_model(found: dict[tuple[str, str], RequiredModel], model: RequiredModel) -> None:
    same_name_keys = [key for key in found if key[0] == model.name.lower()]
    if model.model_type == "unknown" and same_name_keys:
        return
    if model.model_type != "unknown":
        for key in same_name_keys:
            if key[1] == "unknown":
                found.pop(key)
    key = (model.name.lower(), model.model_type.lower())
    existing = found.get(key)
    if existing is None or (existing.confidence != "rule" and model.confidence == "rule"):
        found[key] = model


def _looks_like_model(value: str) -> bool:
    return Path(value).suffix.lower() in MODEL_EXTENSIONS


def _try_parse_metadata_json(value: str) -> Any | None:
    candidates = [value]
    first_brace = value.find("{")
    last_brace = value.rfind("}")
    if first_brace >= 0 and last_brace > first_brace:
        candidates.append(value[first_brace : last_brace + 1])
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue
    return None
