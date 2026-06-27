"""Tests for notetaker.punctuation.

The build_punctuator gating is tested without the model. The real punctuation
pass runs only when the model is present locally (skipped in CI).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from notetaker.config import Config
from notetaker.punctuation import build_punctuator

_MODEL = Path(
    "models/sherpa-onnx-punct-ct-transformer-zh-en-vocab272727-2024-04-12/model.onnx"
)


def test_build_returns_none_when_disabled(tmp_path: Path) -> None:
    config = Config(deepseek_api_key="sk-test", punctuation=False)
    assert build_punctuator(config) is None


def test_build_returns_none_when_model_missing(tmp_path: Path) -> None:
    config = Config(
        deepseek_api_key="sk-test",
        punctuation=True,
        punct_model_dir=tmp_path / "nonexistent",
    )
    assert build_punctuator(config) is None


@pytest.mark.skipif(not _MODEL.exists(), reason="punctuation model not downloaded")
def test_real_punctuation_adds_terminal_punctuation() -> None:
    config = Config(deepseek_api_key="sk-test", punctuation=True)
    punct = build_punctuator(config)
    assert punct is not None
    out = punct.add("我们下周一开会讨论roadmap")
    assert out.strip() != "我们下周一开会讨论roadmap"  # something was added
    assert punct.add("   ") == "   "  # blank passes through
