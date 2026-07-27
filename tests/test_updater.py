from pathlib import Path

from app.updater import is_newer_version, safe_update_filename, select_update_asset, write_update_launcher


def test_version_comparison_accepts_v_prefix():
    assert is_newer_version("v0.10.0", "0.9.3")
    assert is_newer_version("1.0", "0.99.9")
    assert not is_newer_version("v0.9.3", "0.9.3")
    assert not is_newer_version("0.9.2", "0.9.3")


def test_select_update_asset_prefers_portable_zip():
    release = {
        "assets": [
            {"name": "source.zip", "browser_download_url": "https://example.test/source.zip"},
            {
                "name": "ComfyUIModelLibraryManager-portable-windows.zip",
                "browser_download_url": "https://example.test/portable.zip",
            },
        ]
    }

    assert select_update_asset(release)["name"] == "ComfyUIModelLibraryManager-portable-windows.zip"


def test_safe_update_filename_removes_path_parts():
    assert safe_update_filename("../ComfyUI Model Library Manager.zip") == "ComfyUI_Model_Library_Manager.zip"


def test_write_update_launcher_creates_scripts(tmp_path: Path):
    update_zip = tmp_path / "update.zip"
    update_zip.write_bytes(b"zip")

    launcher = write_update_launcher(update_zip, tmp_path, 123)

    assert launcher.exists()
    assert (tmp_path / "updates" / "apply_update.ps1").exists()
    assert "Find-UpdateRoot" in (tmp_path / "updates" / "apply_update.ps1").read_text(encoding="utf-8")
