from __future__ import annotations

import os
from pathlib import Path

from .utils import sha256_file


def safe_copy_model(
    source: Path,
    destination: Path,
    verify_hash: bool = False,
    overwrite: bool = False,
    progress=None,
) -> Path:
    if not source.exists() or not source.is_file():
        raise FileNotFoundError(source)
    destination.parent.mkdir(parents=True, exist_ok=True)

    if destination.exists():
        if destination.stat().st_size == source.stat().st_size:
            return destination
        if not overwrite:
            raise FileExistsError(f"Destination exists with a different size: {destination}")

    partial = destination.with_name(destination.name + ".partial")
    if partial.exists():
        partial.unlink()

    total = source.stat().st_size
    done = 0
    try:
        with source.open("rb") as src, partial.open("wb") as dst:
            for chunk in iter(lambda: src.read(1024 * 1024 * 8), b""):
                dst.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
        if partial.stat().st_size != total:
            raise IOError("Copied file size does not match source")
        if verify_hash and sha256_file(source) != sha256_file(partial):
            raise IOError("SHA256 verification failed")
        os.replace(partial, destination)
        return destination
    except Exception:
        if partial.exists():
            partial.unlink()
        raise
