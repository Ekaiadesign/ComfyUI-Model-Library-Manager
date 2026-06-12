from pathlib import Path

from app.model_inspector import inspect_model


def test_filename_signal_can_override_wrong_folder_for_text_encoder(tmp_path: Path):
    path = tmp_path / "diffusion_models" / "t5xxl_fp16.safetensors"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"not a real safetensors file")

    result = inspect_model(path, folder_type="diffusion_model")

    assert result.model_type == "text_encoder"
    assert result.suggested_folder == "text_encoders"
    assert result.source == "filename"


def test_ae_safetensors_is_detected_as_vae_even_in_wrong_folder(tmp_path: Path):
    path = tmp_path / "checkpoints" / "ae.safetensors"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"not a real safetensors file")

    result = inspect_model(path, folder_type="checkpoint")

    assert result.model_type == "vae"
    assert result.suggested_folder == "vae"
    assert result.source == "filename"
