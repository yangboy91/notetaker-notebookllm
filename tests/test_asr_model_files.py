"""Tests for ASR model-file resolution (int8 vs fp32) — no model load needed."""

from __future__ import annotations

from pathlib import Path

import pytest

from notetaker.asr import ASRModelError, resolve_model_files


def _make_model_dir(tmp_path: Path, *names: str) -> Path:
    for name in names:
        (tmp_path / name).write_text("x")
    return tmp_path


def test_int8_preferred_when_available(tmp_path: Path) -> None:
    d = _make_model_dir(
        tmp_path, "tokens.txt", "encoder.onnx", "encoder.int8.onnx",
        "decoder.onnx", "decoder.int8.onnx",
    )
    tokens, encoder, decoder = resolve_model_files(d, use_int8=True)
    assert encoder.name == "encoder.int8.onnx"
    assert decoder.name == "decoder.int8.onnx"
    assert tokens.name == "tokens.txt"


def test_fp32_selected_even_when_int8_present(tmp_path: Path) -> None:
    d = _make_model_dir(
        tmp_path, "tokens.txt", "encoder.onnx", "encoder.int8.onnx",
        "decoder.onnx", "decoder.int8.onnx",
    )
    _tokens, encoder, decoder = resolve_model_files(d, use_int8=False)
    assert encoder.name == "encoder.onnx"
    assert decoder.name == "decoder.onnx"


def test_int8_falls_back_to_fp32_when_quantized_missing(tmp_path: Path) -> None:
    d = _make_model_dir(tmp_path, "tokens.txt", "encoder.onnx", "decoder.onnx")
    _tokens, encoder, decoder = resolve_model_files(d, use_int8=True)
    assert encoder.name == "encoder.onnx"
    assert decoder.name == "decoder.onnx"


def test_missing_files_raise(tmp_path: Path) -> None:
    d = _make_model_dir(tmp_path, "tokens.txt")  # no encoder/decoder
    with pytest.raises(ASRModelError):
        resolve_model_files(d, use_int8=True)
