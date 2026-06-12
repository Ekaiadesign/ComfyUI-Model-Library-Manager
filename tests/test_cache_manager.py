from pathlib import Path

from app.cache_manager import compare_cache_with_library, scan_comfyui_cache
from app.config import AppConfig
from app.model_index import ModelIndex


def test_scan_and_compare_comfyui_cache(tmp_path: Path):
    comfy = tmp_path / "ComfyUI"
    library = tmp_path / "library"
    cache_model = comfy / "models" / "loras" / "style.safetensors"
    library_model = library / "loras" / "style.safetensors"
    cache_model.parent.mkdir(parents=True)
    library_model.parent.mkdir(parents=True)
    cache_model.write_bytes(b"same-size")
    library_model.write_bytes(b"same-size")

    config = AppConfig(comfyui_path=str(comfy), model_library_paths=[str(library)])
    index = ModelIndex(tmp_path / "index.sqlite")
    index.rebuild_index([library])

    models = scan_comfyui_cache(config)
    compared = compare_cache_with_library(models, index)

    assert len(compared) == 1
    assert compared[0].backup_status == "READY_BACKED_UP"
    assert compared[0].safe_to_delete is True


def test_full_hash_blocks_same_size_cache_mismatch(tmp_path: Path):
    comfy = tmp_path / "ComfyUI"
    library = tmp_path / "library"
    cache_model = comfy / "models" / "loras" / "style.safetensors"
    library_model = library / "loras" / "style.safetensors"
    cache_model.parent.mkdir(parents=True)
    library_model.parent.mkdir(parents=True)
    cache_model.write_bytes(b"aaaa")
    library_model.write_bytes(b"bbbb")

    config = AppConfig(comfyui_path=str(comfy), model_library_paths=[str(library)])
    index = ModelIndex(tmp_path / "index.sqlite")
    index.rebuild_index([library])

    models = scan_comfyui_cache(config)
    compared = compare_cache_with_library(models, index, verify_hash=True)

    assert compared[0].backup_status == "CONFLICT"
    assert compared[0].safe_to_delete is False
    assert compared[0].hash_matches is False
