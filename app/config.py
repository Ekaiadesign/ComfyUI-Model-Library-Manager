from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from .utils import BASE_DIR, PROFILES_DIR, ensure_app_dirs
from .utils import as_models_dir

log = logging.getLogger(__name__)


DEFAULT_CONFIG = {
    "comfyui_path": "",
    "model_library_paths": [],
    "cache_limit_gb": 400,
    "copy_mode": "missing_only",
    "hash_mode": "size_mtime_first",
    "preserve_subfolders": True,
    "confirm_before_delete": True,
    "portable_mode": True,
    "use_recycle_bin": True,
    "allow_force_delete_without_backup": False,
    "default_report_path": "reports",
    "active_profile": "default",
}


@dataclass
class AppConfig:
    comfyui_path: str = ""
    model_library_paths: list[str] = field(default_factory=list)
    cache_limit_gb: int = 400
    copy_mode: str = "missing_only"
    hash_mode: str = "size_mtime_first"
    preserve_subfolders: bool = True
    confirm_before_delete: bool = True
    portable_mode: bool = True
    use_recycle_bin: bool = True
    allow_force_delete_without_backup: bool = False
    default_report_path: str = "reports"
    active_profile: str = "default"

    @classmethod
    def from_dict(cls, data: dict) -> "AppConfig":
        merged = DEFAULT_CONFIG | (data or {})
        return cls(**{key: merged[key] for key in DEFAULT_CONFIG})

    def to_dict(self) -> dict:
        return {
            "comfyui_path": self.comfyui_path,
            "model_library_paths": self.model_library_paths,
            "cache_limit_gb": self.cache_limit_gb,
            "copy_mode": self.copy_mode,
            "hash_mode": self.hash_mode,
            "preserve_subfolders": self.preserve_subfolders,
            "confirm_before_delete": self.confirm_before_delete,
            "portable_mode": self.portable_mode,
            "use_recycle_bin": self.use_recycle_bin,
            "allow_force_delete_without_backup": self.allow_force_delete_without_backup,
            "default_report_path": self.default_report_path,
            "active_profile": self.active_profile,
        }

    @property
    def comfyui_root(self) -> Path:
        return Path(self.comfyui_path) if self.comfyui_path else Path()

    @property
    def comfyui_models_dir(self) -> Path:
        return as_models_dir(self.comfyui_root) if self.comfyui_path else Path()

    @property
    def library_roots(self) -> list[Path]:
        for value in self.model_library_paths:
            if value:
                return [Path(value)]
        return []


def config_path() -> Path:
    return BASE_DIR / "config.json"


def load_config() -> AppConfig:
    ensure_app_dirs()
    path = config_path()
    if not path.exists():
        cfg = AppConfig.from_dict(DEFAULT_CONFIG)
        save_config(cfg)
        log.info("Created default config at %s", path)
        return cfg
    with path.open("r", encoding="utf-8") as handle:
        cfg = AppConfig.from_dict(json.load(handle))
    log.info("Loaded config from %s", path)
    return cfg


def save_config(config: AppConfig) -> None:
    ensure_app_dirs()
    with config_path().open("w", encoding="utf-8") as handle:
        json.dump(config.to_dict(), handle, indent=2)
    log.info("Saved config")


def profile_path(name: str) -> Path:
    safe = "".join(ch for ch in name if ch.isalnum() or ch in ("_", "-", " ")).strip() or "default"
    return PROFILES_DIR / f"{safe}.json"


def save_profile(name: str, config: AppConfig) -> Path:
    path = profile_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "name": name,
        "comfyui_path": config.comfyui_path,
        "model_library_paths": config.model_library_paths,
        "cache_limit_gb": config.cache_limit_gb,
    }
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    return path
