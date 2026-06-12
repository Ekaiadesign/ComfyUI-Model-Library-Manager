from __future__ import annotations

import json
import re
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .utils import TARGET_MODEL_SUBDIRS


@dataclass
class ModelInspection:
    model_type: str
    confidence: str
    source: str
    suggested_folder: str
    notes: str = ""


FILENAME_PATTERNS: list[tuple[str, str, str]] = [
    ("lora", r"\b(lora|loras|lycoris|locon)\b", "medium"),
    ("vae", r"\b(vae|autoencoder)\b|^ae(\.|_|-)", "medium"),
    ("controlnet", r"\b(controlnet|control|canny|depth|openpose|lineart|scribble|tile)\b", "medium"),
    ("upscale_model", r"\b(upscale|upscaler|esrgan|realesrgan|remacri|ultrasharp)\b", "medium"),
    ("text_encoder", r"\b(t5xxl|t5-xl|clip_l|clip-g|text.encoder|encoder)\b", "medium"),
    ("clip_vision", r"\b(clip.vision|clip_vision|vision.encoder)\b", "medium"),
    ("ipadapter", r"\b(ipadapter|ip-adapter)\b", "medium"),
    ("animatediff", r"\b(animatediff|motion.module|motion_module)\b", "medium"),
    ("embedding", r"\b(embedding|textual.inversion|ti)\b", "low"),
    ("diffusion_model", r"\b(unet|diffusion.model|flux|hidream|sd3|mmdit)\b", "medium"),
    ("checkpoint", r"\b(checkpoint|sdxl|sd15|sd1.5|pony|juggernaut|realvis|dreamshaper|model)\b", "low"),
]

STRONG_FILENAME_PATTERNS: list[tuple[str, str, str]] = [
    ("vae", r"^ae(\.|_|-)|\bvae\b|\bautoencoder\b", "high"),
    ("text_encoder", r"\b(t5xxl|t5-xl|umt5|clip_l|clip-g)\b", "high"),
    ("clip_vision", r"\b(clip.vision|clip_vision)\b", "high"),
    ("ipadapter", r"\b(ipadapter|ip-adapter)\b", "high"),
    ("animatediff", r"\b(animatediff|motion.module|motion_module)\b", "high"),
]

METADATA_KEY_HINTS: list[tuple[str, str]] = [
    ("ss_network_module", "lora"),
    ("ss_network_dim", "lora"),
    ("ss_base_model_version", "lora"),
    ("modelspec.architecture", "checkpoint"),
    ("modelspec.predict_key", "checkpoint"),
]

TENSOR_HINTS: list[tuple[str, str, str]] = [
    ("lora", r"\blora_", "high"),
    ("vae", r"\b(first_stage_model|encoder\.down|decoder\.up|quant_conv)\b", "medium"),
    ("controlnet", r"\bcontrol_model\b|\binput_hint_block\b|\bzero_convs\b", "high"),
    ("text_encoder", r"\b(text_model|text\.encoder|token_embedding|transformer\.text_model)\b", "medium"),
    ("clip_vision", r"\b(vision_model|visual_projection|vision\.embeddings)\b", "medium"),
    ("diffusion_model", r"\b(diffusion_model|model\.diffusion_model|double_blocks|joint_blocks|img_in)\b", "medium"),
]


def inspect_model(path: Path, folder_type: str | None = None) -> ModelInspection:
    strong_filename_result = _inspect_strong_filename(path.name)
    if strong_filename_result:
        return strong_filename_result

    if path.suffix.lower() == ".safetensors":
        metadata_result = _inspect_safetensors(path)
        if metadata_result:
            if folder_type and folder_type != "unknown" and metadata_result.model_type == folder_type:
                metadata_result.notes = f"{metadata_result.notes}; matches current folder"
            return metadata_result

    filename_result = _inspect_filename(path.name)
    if filename_result:
        if folder_type and folder_type != "unknown" and filename_result.model_type == folder_type:
            return _result(folder_type, "high", "folder", f"Folder matches filename signal: {folder_type}")
        if folder_type and folder_type != "unknown" and filename_result.confidence == "low":
            return _result(folder_type, "high", "folder", f"Kept folder type over weak filename signal: {folder_type}")
        return filename_result

    if folder_type and folder_type != "unknown":
        return _result(folder_type, "high", "folder", f"Already in {folder_type} folder")

    if path.suffix.lower() == ".ckpt":
        return _result("checkpoint", "medium", "extension", "CKPT files are usually checkpoints")
    if path.suffix.lower() == ".gguf":
        return _result("text_encoder", "low", "extension", "GGUF often belongs to text encoders in ComfyUI workflows")

    return _result("unknown", "unknown", "none", "No local type signal found")


def expected_folder_for_type(model_type: str) -> str:
    return TARGET_MODEL_SUBDIRS.get(model_type, TARGET_MODEL_SUBDIRS["unknown"])


def _inspect_filename(filename: str) -> ModelInspection | None:
    normalized = filename.lower().replace("_", ".").replace("-", ".")
    for model_type, pattern, confidence in FILENAME_PATTERNS:
        if re.search(pattern, normalized, re.IGNORECASE):
            return _result(model_type, confidence, "filename", f"Matched filename pattern: {pattern}")
    return None


def _inspect_strong_filename(filename: str) -> ModelInspection | None:
    normalized = filename.lower().replace("_", ".").replace("-", ".")
    for model_type, pattern, confidence in STRONG_FILENAME_PATTERNS:
        if re.search(pattern, normalized, re.IGNORECASE):
            return _result(model_type, confidence, "filename", f"Matched strong filename pattern: {pattern}")
    return None


def _inspect_safetensors(path: Path) -> ModelInspection | None:
    try:
        header = _read_safetensors_header(path)
    except Exception:
        return None

    metadata = header.get("__metadata__", {})
    if isinstance(metadata, dict):
        lowered_keys = {str(key).lower(): value for key, value in metadata.items()}
        for key, model_type in METADATA_KEY_HINTS:
            if key in lowered_keys:
                return _result(model_type, "high", "safetensors metadata", f"Metadata key: {key}")
        joined_metadata = " ".join(f"{key} {value}" for key, value in lowered_keys.items()).lower()
        if "lora" in joined_metadata:
            return _result("lora", "high", "safetensors metadata", "Metadata mentions LoRA")
        if "vae" in joined_metadata or "autoencoder" in joined_metadata:
            return _result("vae", "medium", "safetensors metadata", "Metadata mentions VAE/autoencoder")

    tensor_names = [key for key in header.keys() if key != "__metadata__"]
    joined = "\n".join(tensor_names[:250]).lower()
    for model_type, pattern, confidence in TENSOR_HINTS:
        if re.search(pattern, joined, re.IGNORECASE):
            return _result(model_type, confidence, "safetensors tensors", f"Matched tensor pattern: {pattern}")
    return None


def _read_safetensors_header(path: Path) -> dict[str, Any]:
    with path.open("rb") as handle:
        length_bytes = handle.read(8)
        if len(length_bytes) != 8:
            raise ValueError("Invalid safetensors header")
        header_length = struct.unpack("<Q", length_bytes)[0]
        if header_length <= 0 or header_length > 64 * 1024 * 1024:
            raise ValueError("Unexpected safetensors header size")
        header_bytes = handle.read(header_length)
    return json.loads(header_bytes.decode("utf-8"))


def _result(model_type: str, confidence: str, source: str, notes: str) -> ModelInspection:
    return ModelInspection(
        model_type=model_type,
        confidence=confidence,
        source=source,
        suggested_folder=expected_folder_for_type(model_type),
        notes=notes,
    )
