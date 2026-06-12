from pathlib import Path

from app.config import AppConfig
from app.model_finder import destination_for_model, resolve_required_models
from app.model_index import ModelIndex
from app.workflow_parser import RequiredModel


def test_resolve_model_to_library_candidate(tmp_path: Path):
    library = tmp_path / "library"
    comfy = tmp_path / "ComfyUI"
    (library / "checkpoints").mkdir(parents=True)
    (comfy / "models" / "checkpoints").mkdir(parents=True)
    source = library / "checkpoints" / "dream.safetensors"
    source.write_bytes(b"model")

    index = ModelIndex(tmp_path / "index.sqlite")
    index.rebuild_index([library])
    config = AppConfig(comfyui_path=str(comfy), model_library_paths=[str(library)])
    model = RequiredModel(name="dream.safetensors", model_type="checkpoint")

    resolved = resolve_required_models([model], config, index)[0]

    assert resolved.status == "to_copy"
    assert resolved.library_path == source
    assert resolved.destination_path == comfy / "models" / "checkpoints" / "dream.safetensors"


def test_resolve_ready_when_already_in_ssd(tmp_path: Path):
    library = tmp_path / "library"
    comfy = tmp_path / "ComfyUI"
    (library / "checkpoints").mkdir(parents=True)
    dest = comfy / "models" / "checkpoints" / "dream.safetensors"
    dest.parent.mkdir(parents=True)
    dest.write_bytes(b"model")

    index = ModelIndex(tmp_path / "index.sqlite")
    config = AppConfig(comfyui_path=str(comfy), model_library_paths=[str(library)])
    model = RequiredModel(name="dream.safetensors", model_type="checkpoint")

    resolved = resolve_required_models([model], config, index)[0]

    assert resolved.status == "ready"
    assert resolved.found_in_ssd is True


def test_unknown_workflow_model_inherits_type_from_existing_comfyui_folder(tmp_path: Path):
    comfy = tmp_path / "ComfyUI"
    dest = comfy / "models" / "vae" / "ae.safetensors"
    dest.parent.mkdir(parents=True)
    dest.write_bytes(b"model")

    index = ModelIndex(tmp_path / "index.sqlite")
    config = AppConfig(comfyui_path=str(comfy / "models"), model_library_paths=[])
    model = RequiredModel(name="ae.safetensors", model_type="unknown")

    resolved = resolve_required_models([model], config, index)[0]

    assert resolved.model_type == "vae"
    assert resolved.status == "ready"
    assert resolved.destination_path == dest


def test_destination_for_model_blocks_parent_traversal(tmp_path: Path):
    comfy = tmp_path / "ComfyUI"
    model = RequiredModel(name="../outside.safetensors", model_type="checkpoint")

    destination = destination_for_model(comfy, model, preserve_subfolders=True)

    assert destination == comfy / "models" / "checkpoints" / "outside.safetensors"


def test_destination_for_model_keeps_safe_subfolders(tmp_path: Path):
    comfy = tmp_path / "ComfyUI"
    model = RequiredModel(name="vendor/model.safetensors", model_type="lora")

    destination = destination_for_model(comfy, model, preserve_subfolders=True)

    assert destination == comfy / "models" / "loras" / "vendor" / "model.safetensors"
