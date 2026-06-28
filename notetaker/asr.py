"""Streaming ASR wrapper around sherpa-onnx (thin cut).

One online recognizer shared across tracks, with a separate decoding stream per
track. On endpoint detection a finalized :class:`Segment` is produced. No
punctuation model and no tuning in this cut — raw streaming Paraformer output.

sherpa-onnx and numpy are imported lazily so the rest of the package imports
without the heavy/native dependency present.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterator

from .config import Config
from .transcript import Segment

SAMPLE_RATE = 16000


class ASRModelError(RuntimeError):
    """Raised when the ASR model files cannot be located."""


def _find_one(model_dir: Path, *candidates: str) -> Path:
    """Return the first existing file among candidate globs under model_dir."""
    for pattern in candidates:
        matches = sorted(model_dir.glob(pattern))
        if matches:
            return matches[0]
    raise ASRModelError(
        f"Could not find {candidates[0]} in {model_dir}. "
        "Run `python scripts/download_models.py` first."
    )


def resolve_model_files(model_dir: Path, use_int8: bool) -> tuple[Path, Path, Path]:
    """Pick (tokens, encoder, decoder) paths, preferring int8 when requested.

    int8 falls back to the fp32 file if the quantized variant is missing.
    """
    tokens = _find_one(model_dir, "tokens.txt")
    if use_int8:
        encoder = _find_one(model_dir, "encoder.int8.onnx", "encoder.onnx")
        decoder = _find_one(model_dir, "decoder.int8.onnx", "decoder.onnx")
    else:
        encoder = _find_one(model_dir, "encoder.onnx")
        decoder = _find_one(model_dir, "decoder.onnx")
    return tokens, encoder, decoder


class StreamingASR:
    """Feeds tagged audio frames and yields finalized segments per track."""

    def __init__(self, config: Config) -> None:
        import sherpa_onnx

        model_dir = Path(config.asr_model_dir)
        if not model_dir.exists():
            raise ASRModelError(
                f"ASR model directory {model_dir} does not exist. "
                "Run `python scripts/download_models.py` first."
            )
        tokens, encoder, decoder = resolve_model_files(model_dir, config.asr_use_int8)

        self._recognizer = sherpa_onnx.OnlineRecognizer.from_paraformer(
            tokens=str(tokens),
            encoder=str(encoder),
            decoder=str(decoder),
            num_threads=1,
            sample_rate=SAMPLE_RATE,
            feature_dim=80,
            enable_endpoint_detection=True,
        )
        from .corrections import load_corrector
        from .punctuation import build_punctuator

        self._punctuator = build_punctuator(config)
        self._corrector = load_corrector(config)
        self._streams: dict[str, Any] = {}
        # Per-track bookkeeping for segment timestamps.
        self._total_samples: dict[str, int] = {}
        self._segment_start: dict[str, float] = {}

    def _stream_for(self, track: str) -> Any:
        if track not in self._streams:
            self._streams[track] = self._recognizer.create_stream()
            self._total_samples[track] = 0
            self._segment_start[track] = 0.0
        return self._streams[track]

    def accept(self, track: str, samples: Any) -> Iterator[Segment]:
        """Feed one block of mono float32 samples; yield finalized segments."""
        stream = self._stream_for(track)
        stream.accept_waveform(SAMPLE_RATE, samples)
        self._total_samples[track] += len(samples)

        while self._recognizer.is_ready(stream):
            self._recognizer.decode_stream(stream)

        if self._recognizer.is_endpoint(stream):
            text = self._recognizer.get_result(stream)
            end_ts = self._total_samples[track] / SAMPLE_RATE
            start_ts = self._segment_start[track]
            self._recognizer.reset(stream)
            self._segment_start[track] = end_ts
            if text.strip():
                if self._punctuator is not None:
                    text = self._punctuator.add(text)
                if self._corrector:
                    text = self._corrector.apply(text)
                yield Segment(track=track, text=text, start_ts=start_ts, end_ts=end_ts)
