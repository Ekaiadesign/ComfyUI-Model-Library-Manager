from __future__ import annotations

import os
import urllib.request
from pathlib import Path

from .utils import sha256_file


class DownloadCancelled(Exception):
    pass


def safe_download_model(
    url: str,
    destination: Path,
    expected_sha256: str | None = None,
    expected_size: int | None = None,
    overwrite: bool = False,
    progress=None,
    should_cancel=None,
) -> Path:
    if expected_size is not None and expected_size <= 0:
        expected_size = None
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and not overwrite:
        if expected_size is None or destination.stat().st_size == expected_size:
            return destination
        raise FileExistsError(f"Destination exists with a different size: {destination}")

    partial = destination.with_name(destination.name + ".partial")
    if partial.exists():
        partial.unlink()

    try:
        request = urllib.request.Request(url, headers={"User-Agent": "ComfyUIModelLibraryManager/1.0"})
        with urllib.request.urlopen(request, timeout=30) as response, partial.open("wb") as handle:
            total_header = response.headers.get("Content-Length")
            total = int(total_header) if total_header and total_header.isdigit() else expected_size or 0
            if total <= 0:
                total = 0
            done = 0
            while True:
                if should_cancel and should_cancel():
                    raise DownloadCancelled("Download cancelled")
                chunk = response.read(1024 * 1024 * 4)
                if not chunk:
                    break
                handle.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)

        if expected_size is not None and partial.stat().st_size != expected_size:
            raise IOError("Downloaded file size does not match expected size")
        if expected_sha256 and sha256_file(partial).lower() != expected_sha256.lower():
            raise IOError("Downloaded file SHA256 does not match expected hash")
        os.replace(partial, destination)
        return destination
    except Exception:
        if partial.exists():
            partial.unlink()
        raise
