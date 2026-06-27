"""Punctuation restoration via sherpa-onnx ct-transformer (zh-en).

Streaming Paraformer emits unpunctuated text; this adds commas/periods so the
transcript reads naturally and summaries are cleaner. Optional and degrades
gracefully: if disabled or the model is absent, the rest of the pipeline runs
without it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .config import Config


class Punctuator:
    def __init__(self, model_path: Path) -> None:
        import sherpa_onnx

        self._impl: Any = sherpa_onnx.OfflinePunctuation(
            sherpa_onnx.OfflinePunctuationConfig(
                model=sherpa_onnx.OfflinePunctuationModelConfig(
                    ct_transformer=str(model_path),
                    num_threads=1,
                )
            )
        )

    def add(self, text: str) -> str:
        if not text.strip():
            return text
        return self._impl.add_punctuation(text)


def build_punctuator(config: Config) -> Punctuator | None:
    """Return a Punctuator, or None when disabled or the model is missing."""
    if not config.punctuation:
        return None
    model_path = Path(config.punct_model_dir) / "model.onnx"
    if not model_path.exists():
        print(
            f"⚠️  Punctuation model not found at {model_path} — continuing without "
            "punctuation. Run `python scripts/download_models.py`.",
            flush=True,
        )
        return None
    return Punctuator(model_path)
