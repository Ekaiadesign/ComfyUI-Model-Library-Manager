from app.online_search import _match_confidence, _model_tokens, _search_terms


def test_flux_filename_matches_reordered_huggingface_repo():
    assert (
        _match_confidence(
            "flux-hed-controlnet-v3.safetensors",
            "flux-hed-controlnet-v3.safetensors",
            "XLabs-AI/flux-controlnet-hed-v3",
        )
        == "high"
    )


def test_repo_name_alone_does_not_match_generic_model_file():
    assert (
        _match_confidence(
            "flux-hed-controlnet-v3.safetensors",
            "diffusion_pytorch_model.safetensors",
            "XLabs-AI/flux-controlnet-hed-diffusers",
        )
        is None
    )


def test_github_camel_case_terms_are_split_for_repo_search():
    assert _model_tokens("RealESRGAN_x4plus.pth") == ["real", "esrgan", "x4plus"]
    assert "real esrgan" in _search_terms("RealESRGAN_x4plus.pth")
