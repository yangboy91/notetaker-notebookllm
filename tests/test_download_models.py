"""Tests for scripts.download_models.ensure_model."""

from __future__ import annotations

import urllib.error
from pathlib import Path

import pytest

from scripts.download_models import MODELS, ModelSpec, ensure_model, model_present

SPEC = ModelSpec(
    name="test-model",
    url="https://example.com/releases/test-model.tar.bz2",
    marker="test-model/tokens.txt",
)


def test_skips_when_already_present(tmp_path: Path) -> None:
    (tmp_path / "test-model").mkdir()
    (tmp_path / "test-model" / "tokens.txt").write_text("present")

    calls = []
    downloaded = ensure_model(
        tmp_path,
        SPEC,
        downloader=lambda url, dest: calls.append(url),
        extractor=lambda arc, dst: calls.append("extract"),
        log=lambda msg: None,
    )

    assert downloaded is False
    assert calls == []  # neither download nor extract ran


def test_downloads_and_extracts_when_missing(tmp_path: Path) -> None:
    order: list[str] = []

    def fake_downloader(url: str, dest: Path) -> None:
        order.append("download")
        dest.write_bytes(b"fake-archive")

    def fake_extractor(archive: Path, dest_dir: Path) -> None:
        order.append("extract")
        # simulate extraction creating the marker file
        marker = dest_dir / SPEC.marker
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("ok")

    downloaded = ensure_model(
        tmp_path, SPEC, downloader=fake_downloader, extractor=fake_extractor, log=lambda m: None
    )

    assert downloaded is True
    assert order == ["download", "extract"]
    assert model_present(tmp_path, SPEC)
    # the downloaded archive is cleaned up after extraction
    assert not (tmp_path / "test-model.tar.bz2").exists()


def test_network_failure_raises_actionable_systemexit(tmp_path: Path) -> None:
    def failing_downloader(url: str, dest: Path) -> None:
        raise urllib.error.URLError("name resolution failed")

    with pytest.raises(SystemExit) as exc:
        ensure_model(tmp_path, SPEC, downloader=failing_downloader, log=lambda m: None)

    assert "test-model" in str(exc.value)
    assert "network" in str(exc.value).lower()


def test_real_specs_point_at_sherpa_onnx_releases() -> None:
    assert len(MODELS) == 2
    for spec in MODELS:
        assert spec.url.startswith("https://github.com/k2-fsa/sherpa-onnx/releases/download/")
        assert spec.url.endswith(".tar.bz2")
        assert spec.marker  # non-empty
