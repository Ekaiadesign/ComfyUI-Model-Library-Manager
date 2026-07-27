from __future__ import annotations

import json
import os
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .copy_manager import CopyCancelled


DEFAULT_UPDATE_REPO = "Ekaiadesign/ComfyUI-Model-Library-Manager"
USER_AGENT = "ComfyUIModelLibraryManager/1.0"


@dataclass
class UpdateInfo:
    current_version: str
    latest_version: str
    release_name: str
    release_url: str
    download_url: str
    asset_name: str
    asset_size: int | None
    is_newer: bool
    is_source_archive: bool = False


def check_latest_release(current_version: str, repo: str = DEFAULT_UPDATE_REPO) -> UpdateInfo:
    data = _get_json(f"https://api.github.com/repos/{repo}/releases/latest")
    latest_version = str(data.get("tag_name") or data.get("name") or "").strip()
    if not latest_version:
        raise ValueError("The latest GitHub release does not include a version tag.")

    asset = select_update_asset(data)
    if asset:
        download_url = str(asset.get("browser_download_url") or "")
        asset_name = str(asset.get("name") or "update.zip")
        size_value = asset.get("size")
        asset_size = int(size_value) if isinstance(size_value, int) and size_value > 0 else None
        is_source_archive = False
    else:
        download_url = str(data.get("zipball_url") or "")
        asset_name = f"{latest_version.lstrip('vV')}-source.zip"
        asset_size = None
        is_source_archive = True

    return UpdateInfo(
        current_version=current_version,
        latest_version=latest_version,
        release_name=str(data.get("name") or latest_version),
        release_url=str(data.get("html_url") or f"https://github.com/{repo}/releases/latest"),
        download_url=download_url,
        asset_name=asset_name,
        asset_size=asset_size,
        is_newer=is_newer_version(latest_version, current_version),
        is_source_archive=is_source_archive,
    )


def select_update_asset(release_data: dict) -> dict | None:
    assets = [asset for asset in release_data.get("assets", []) if isinstance(asset, dict)]
    zip_assets = [
        asset
        for asset in assets
        if str(asset.get("name") or "").lower().endswith(".zip") and asset.get("browser_download_url")
    ]
    if not zip_assets:
        return None
    preferred_terms = ("portable", "windows", "win", "comfyui", "library", "manager")
    scored = sorted(
        zip_assets,
        key=lambda asset: sum(term in str(asset.get("name") or "").lower() for term in preferred_terms),
        reverse=True,
    )
    return scored[0]


def is_newer_version(candidate: str, current: str) -> bool:
    candidate_parts = _version_parts(candidate)
    current_parts = _version_parts(current)
    width = max(len(candidate_parts), len(current_parts), 3)
    candidate_parts.extend([0] * (width - len(candidate_parts)))
    current_parts.extend([0] * (width - len(current_parts)))
    return candidate_parts > current_parts


def download_update(info: UpdateInfo, destination: Path, progress=None, should_cancel=None) -> Path:
    if not info.download_url:
        raise ValueError("No downloadable update asset is available for this release.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + ".partial")
    if partial.exists():
        partial.unlink()

    request = urllib.request.Request(info.download_url, headers={"User-Agent": USER_AGENT})
    done = 0
    try:
        with urllib.request.urlopen(request, timeout=30) as response, partial.open("wb") as handle:
            total_header = response.headers.get("Content-Length")
            total = int(total_header) if total_header and total_header.isdigit() else (info.asset_size or 0)
            for chunk in iter(lambda: response.read(1024 * 1024 * 4), b""):
                if should_cancel and should_cancel():
                    raise CopyCancelled("Update download cancelled by user.")
                handle.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
                if should_cancel and should_cancel():
                    raise CopyCancelled("Update download cancelled by user.")
        os.replace(partial, destination)
        return destination
    except Exception:
        if partial.exists():
            partial.unlink()
        raise


def write_update_launcher(update_zip: Path, app_dir: Path, pid_to_wait: int) -> Path:
    updates_dir = app_dir / "updates"
    updates_dir.mkdir(parents=True, exist_ok=True)
    script_path = updates_dir / "apply_update.ps1"
    launcher_path = updates_dir / "apply_update.bat"
    staging_dir = updates_dir / "staging"

    script_path.write_text(
        _powershell_update_script(update_zip, app_dir, staging_dir, pid_to_wait),
        encoding="utf-8",
    )
    launcher_path.write_text(
        f"""@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "{script_path}"
if errorlevel 1 (
  echo.
  echo Update failed. Check the app logs or try installing the release manually.
  pause
)
""",
        encoding="utf-8",
    )
    return launcher_path


def safe_update_filename(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).name)
    return cleaned or "update.zip"


def _version_parts(value: str) -> list[int]:
    text = value.strip().lstrip("vV")
    match = re.search(r"\d+(?:\.\d+)*", text)
    if not match:
        return [0]
    return [int(part) for part in match.group(0).split(".")]


def _get_json(url: str) -> dict:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def _powershell_update_script(update_zip: Path, app_dir: Path, staging_dir: Path, pid_to_wait: int) -> str:
    return f"""$ErrorActionPreference = 'Stop'
$pidToWait = {pid_to_wait}
$appDir = {_ps_string(app_dir)}
$zipPath = {_ps_string(update_zip)}
$stagingDir = {_ps_string(staging_dir)}

function Find-UpdateRoot($root) {{
    $directMarkers = @('main.py', 'ComfyUIModelLibraryManager.exe', 'Run ComfyUI Model Library Manager.bat')
    foreach ($marker in $directMarkers) {{
        if (Test-Path -LiteralPath (Join-Path $root $marker)) {{
            return $root
        }}
    }}
    $appFolder = Join-Path $root 'app'
    if (Test-Path -LiteralPath $appFolder) {{
        return $root
    }}
    foreach ($dir in Get-ChildItem -LiteralPath $root -Directory -Recurse) {{
        foreach ($marker in $directMarkers) {{
            if (Test-Path -LiteralPath (Join-Path $dir.FullName $marker)) {{
                return $dir.FullName
            }}
        }}
        if (Test-Path -LiteralPath (Join-Path $dir.FullName 'app')) {{
            return $dir.FullName
        }}
    }}
    throw 'Could not find an application root inside the update archive.'
}}

Start-Sleep -Milliseconds 800
while (Get-Process -Id $pidToWait -ErrorAction SilentlyContinue) {{
    Start-Sleep -Milliseconds 500
}}

if (Test-Path -LiteralPath $stagingDir) {{
    Remove-Item -LiteralPath $stagingDir -Recurse -Force
}}
New-Item -ItemType Directory -Force -Path $stagingDir | Out-Null
Expand-Archive -LiteralPath $zipPath -DestinationPath $stagingDir -Force
$sourceRoot = Find-UpdateRoot $stagingDir
$preserve = @('config.json', 'logs', 'reports', 'profiles', 'updates', '.git')

Get-ChildItem -LiteralPath $sourceRoot -Force | Where-Object {{ $preserve -notcontains $_.Name }} | ForEach-Object {{
    $destination = Join-Path $appDir $_.Name
    Copy-Item -LiteralPath $_.FullName -Destination $destination -Recurse -Force
}}

Remove-Item -LiteralPath $stagingDir -Recurse -Force

$exe = Join-Path $appDir 'ComfyUIModelLibraryManager.exe'
$bat = Join-Path $appDir 'Run ComfyUI Model Library Manager.bat'
$main = Join-Path $appDir 'main.py'
if (Test-Path -LiteralPath $exe) {{
    Start-Process -FilePath $exe -WorkingDirectory $appDir
}} elseif (Test-Path -LiteralPath $bat) {{
    Start-Process -FilePath $bat -WorkingDirectory $appDir
}} elseif (Test-Path -LiteralPath $main) {{
    Start-Process -FilePath 'python' -ArgumentList @($main) -WorkingDirectory $appDir
}}
"""


def _ps_string(path: Path) -> str:
    return "'" + str(path).replace("'", "''") + "'"
