"""Meeting session orchestrator (thin cut).

Ties capture (U2) → streaming ASR (U3) → transcript store, and on stop runs the
one-shot summary (U5) and persistence (U6). The ASR model and audio devices are
initialized synchronously in :meth:`start` so setup errors surface to the caller
(the menu-bar app) rather than dying silently in the worker thread.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Callable

from .audio import AudioCapture
from .config import Config
from .transcript import Segment, Transcript

SegmentCallback = Callable[[Segment], None]


def _default_on_segment(seg: Segment) -> None:
    print(f"[{seg.track}] {seg.text}", flush=True)


class Session:
    def __init__(
        self,
        config: Config,
        *,
        on_segment: SegmentCallback | None = None,
        summarize_fn: Callable[[str, Config], str] | None = None,
    ) -> None:
        self.config = config
        self.transcript = Transcript()
        self._on_segment = on_segment or _default_on_segment
        self._summarize_fn = summarize_fn
        self._capture = AudioCapture(config.blackhole_device_match)
        self._asr: Any = None
        self._thread: threading.Thread | None = None
        self._running = False

    def start(self) -> None:
        """Begin capture + transcription. Raises on missing model/device."""
        from .asr import StreamingASR

        self._asr = StreamingASR(self.config)  # ASRModelError if model absent
        self._capture.start()  # AudioDeviceError if BlackHole missing
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        for track, samples in self._capture.frames():
            if not self._running:
                break
            for seg in self._asr.accept(track, samples):
                self.transcript.add(seg)
                self._on_segment(seg)

    def stop(self) -> Path | None:
        """Stop capture, summarize, and save. Returns the notes path (or None)."""
        self._running = False
        self._capture.stop()
        if self._thread is not None:
            self._thread.join(timeout=5)
        return self._finalize()

    def _finalize(self) -> Path | None:
        from .persistence import save_notes
        from .summarizer import SummaryError, summarize

        summarize_fn = self._summarize_fn or summarize
        text = self.transcript.render()
        if not text:
            return None
        try:
            summary: str | None = summarize_fn(text, self.config)
        except SummaryError:
            summary = None
        return save_notes(self.config.save_dir, text, summary)
