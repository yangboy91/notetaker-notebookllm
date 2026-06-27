#!/usr/bin/env python3
"""Download the on-device ASR + punctuation models from sherpa-onnx releases.

Idempotent: a model already present on disk is skipped. Network failures are
reported with an actionable message rather than a raw traceback.

Usage:
    python scripts/download_models.py
"""

from __future__ import annotations

import sys
import tarfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

_RELEASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download"

try:
    import httpx as _httpx

    _DOWNLOAD_ERRORS: tuple = (_httpx.HTTPError, urllib.error.URLError, OSError)
except ImportError:  # httpx is a declared dependency; fall back just in case
    _DOWNLOAD_ERRORS = (urllib.error.URLError, OSError)


@dataclass(frozen=True)
class ModelSpec:
    name: str
    url: str
    marker: str  # a file (relative to model_dir) that exists once extraction succeeds


MODELS: list[ModelSpec] = [
    ModelSpec(
        name="streaming-paraformer-bilingual-zh-en (ASR)",
        url=f"{_RELEASE}/asr-models/sherpa-onnx-streaming-paraformer-bilingual-zh-en.tar.bz2",
        marker="sherpa-onnx-streaming-paraformer-bilingual-zh-en/tokens.txt",
    ),
    ModelSpec(
        name="ct-transformer zh-en (punctuation)",
        url=f"{_RELEASE}/punctuation-models/"
        "sherpa-onnx-punct-ct-transformer-zh-en-vocab272727-2024-04-12.tar.bz2",
        marker="sherpa-onnx-punct-ct-transformer-zh-en-vocab272727-2024-04-12/model.onnx",
    ),
]

Downloader = Callable[[str, Path], None]
Extractor = Callable[[Path, Path], None]
Logger = Callable[[str], None]


def model_present(model_dir: Path, spec: ModelSpec) -> bool:
    return (model_dir / spec.marker).exists()


def _default_downloader(url: str, dest_file: Path) -> None:
    # httpx (bundled certifi CA store) avoids the python.org "CERTIFICATE_VERIFY_FAILED"
    # issue that urllib hits on macOS, and follows GitHub's release redirects.
    import httpx

    timeout = httpx.Timeout(30.0, read=600.0)
    with httpx.stream("GET", url, follow_redirects=True, timeout=timeout) as resp:
        resp.raise_for_status()
        with open(dest_file, "wb") as fh:
            for chunk in resp.iter_bytes(chunk_size=1 << 16):
                fh.write(chunk)


def _default_extractor(archive: Path, dest_dir: Path) -> None:
    with tarfile.open(archive, "r:bz2") as tar:
        # filter="data" guards against path traversal in archive members.
        tar.extractall(dest_dir, filter="data")


def ensure_model(
    model_dir: Path,
    spec: ModelSpec,
    downloader: Downloader = _default_downloader,
    extractor: Extractor = _default_extractor,
    log: Logger = print,
) -> bool:
    """Ensure one model is present. Returns True if it was downloaded this call."""
    if model_present(model_dir, spec):
        log(f"✓ {spec.name} already present — skipping")
        return False

    model_dir.mkdir(parents=True, exist_ok=True)
    archive = model_dir / spec.url.rsplit("/", 1)[-1]
    log(f"↓ downloading {spec.name} …")
    try:
        downloader(spec.url, archive)
    except _DOWNLOAD_ERRORS as exc:
        reason = getattr(exc, "reason", exc)
        raise SystemExit(
            f"✗ failed to download {spec.name}: {reason}. "
            "Check your network connection and try again."
        )

    log(f"  extracting {archive.name} …")
    extractor(archive, model_dir)
    archive.unlink(missing_ok=True)
    log(f"✓ {spec.name} ready")
    return True


def main(model_dir: Path = Path("models")) -> int:
    downloaded_any = False
    for spec in MODELS:
        downloaded_any |= ensure_model(model_dir, spec)
    if not downloaded_any:
        print("All models already present.")
    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
