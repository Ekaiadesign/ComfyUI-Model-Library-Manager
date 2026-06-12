from pathlib import Path

from app.config import AppConfig
from app.sync_manager import compare_comfyui_and_libraries


def test_compare_models_folders_marks_locations(tmp_path: Path):
    comfy_models = tmp_path / "ComfyUI" / "models"
    library_models = tmp_path / "library" / "models"
    (comfy_models / "checkpoints").mkdir(parents=True)
    (library_models / "checkpoints").mkdir(parents=True)
    (library_models / "loras").mkdir(parents=True)

    (comfy_models / "checkpoints" / "both.safetensors").write_bytes(b"same")
    (library_models / "checkpoints" / "both.safetensors").write_bytes(b"same")
    (comfy_models / "checkpoints" / "ssd_only.safetensors").write_bytes(b"ssd")
    (library_models / "loras" / "library_only.safetensors").write_bytes(b"lib")

    config = AppConfig(comfyui_path=str(comfy_models), model_library_paths=[str(library_models)])
    rows = compare_comfyui_and_libraries(config)
    statuses = {row.filename: row.status for row in rows}

    assert statuses["both.safetensors"] == "IN_BOTH"
    assert statuses["ssd_only.safetensors"] == "ONLY_COMFYUI"
    assert statuses["library_only.safetensors"] == "ONLY_LIBRARY"


def test_full_hash_marks_same_size_mismatch_as_conflict(tmp_path: Path):
    comfy_models = tmp_path / "ComfyUI" / "models"
    library_models = tmp_path / "library" / "models"
    (comfy_models / "checkpoints").mkdir(parents=True)
    (library_models / "checkpoints").mkdir(parents=True)

    (comfy_models / "checkpoints" / "both.safetensors").write_bytes(b"aaaa")
    (library_models / "checkpoints" / "both.safetensors").write_bytes(b"bbbb")

    config = AppConfig(comfyui_path=str(comfy_models), model_library_paths=[str(library_models)])
    rows = compare_comfyui_and_libraries(config, verify_hash=True)

    assert rows[0].status == "CONFLICT"
    assert rows[0].action == "Review size/hash mismatch"
