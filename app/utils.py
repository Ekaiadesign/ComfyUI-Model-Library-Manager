from __future__ import annotations

import hashlib
import logging
import sys
from pathlib import Path
from typing import Iterable


MODEL_EXTENSIONS = {".safetensors", ".ckpt", ".pt", ".pth", ".bin", ".gguf", ".onnx"}
IGNORED_EXTENSIONS = {".json", ".txt", ".yaml", ".yml", ".png", ".jpg", ".jpeg", ".webp", ".partial"}

TARGET_DIRS = {
    "checkpoint": "models/checkpoints",
    "lora": "models/loras",
    "vae": "models/vae",
    "controlnet": "models/controlnet",
    "upscale_model": "models/upscale_models",
    "text_encoder": "models/text_encoders",
    "clip": "models/clip",
    "clip_vision": "models/clip_vision",
    "diffusion_model": "models/diffusion_models",
    "unet": "models/unet",
    "embedding": "models/embeddings",
    "ipadapter": "models/ipadapter",
    "animatediff": "models/animatediff_models",
    "audio_encoder": "models/audio_encoders",
    "model_patch": "models/model_patches",
    "unknown": "models/_unknown_from_workflows",
}

TARGET_MODEL_SUBDIRS = {key: value.removeprefix("models/") for key, value in TARGET_DIRS.items()}

FOLDER_TYPE_HINTS = {
    "checkpoints": "checkpoint",
    "loras": "lora",
    "vae": "vae",
    "controlnet": "controlnet",
    "upscale_models": "upscale_model",
    "text_encoders": "text_encoder",
    "clip": "clip",
    "clip_vision": "clip_vision",
    "diffusion_models": "diffusion_model",
    "unet": "unet",
    "embeddings": "embedding",
    "ipadapter": "ipadapter",
    "animatediff_models": "animatediff",
    "audio_encoders": "audio_encoder",
    "model_patches": "model_patch",
    "_unknown_from_workflows": "unknown",
}


def get_app_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parents[1]


BASE_DIR = get_app_base_dir()
DATA_DIR = BASE_DIR / "data"
LOGS_DIR = BASE_DIR / "logs"
REPORTS_DIR = BASE_DIR / "reports"
PROFILES_DIR = BASE_DIR / "profiles"


def ensure_app_dirs() -> None:
    for path in (DATA_DIR, LOGS_DIR, REPORTS_DIR, PROFILES_DIR):
        path.mkdir(parents=True, exist_ok=True)


def setup_logging() -> None:
    ensure_app_dirs()
    logging.basicConfig(
        filename=LOGS_DIR / "app.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def is_model_file(path: Path) -> bool:
    suffix = path.suffix.lower()
    return suffix in MODEL_EXTENSIONS and not path.name.lower().endswith(".partial")


def iter_model_files(roots: Iterable[Path]) -> Iterable[Path]:
    for root in roots:
        if not root.exists() or not root.is_dir():
            continue
        for path in root.rglob("*"):
            if path.is_file() and is_model_file(path):
                yield path


def infer_model_type_from_path(path: Path) -> str | None:
    for part in reversed(path.parts):
        hint = FOLDER_TYPE_HINTS.get(part.lower())
        if hint:
            return hint
    return None


def as_models_dir(path: Path) -> Path:
    if not path:
        return path
    return path if path.name.lower() == "models" else path / "models"


def target_dir_for_type(comfyui_path: Path, model_type: str) -> Path:
    models_dir = as_models_dir(comfyui_path)
    return models_dir / TARGET_MODEL_SUBDIRS.get(model_type, TARGET_MODEL_SUBDIRS["unknown"])


def create_comfyui_model_dirs(comfyui_path: Path) -> None:
    models_dir = as_models_dir(comfyui_path)
    for rel in sorted(set(TARGET_MODEL_SUBDIRS.values())):
        (models_dir / rel).mkdir(parents=True, exist_ok=True)


def human_size(size: int | None) -> str:
    if size is None or size <= 0:
        return ""
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{value:.1f} TB"


def sha256_file(path: Path, chunk_size: int = 1024 * 1024 * 8, progress=None) -> str:
    digest = hashlib.sha256()
    total = path.stat().st_size
    done = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    return digest.hexdigest()


def safe_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def normalized_model_name(value: str) -> str:
    return value.replace("\\", "/").strip()
