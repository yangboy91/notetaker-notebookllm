"""Meeting session orchestrator.

Ties capture (U2-orig) → streaming ASR (U3-orig) → transcript store, optionally
feeds a live panel (U2) with finalized segments and a debounced running summary,
and on stop runs the one-shot summary and persistence.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Callable

from .audio import AudioCapture
from .config import Config
from .server import PanelServer
from .transcript import Segment, Transcript

SegmentCallback = Callable[[Segment], None]


def _default_on_segment(seg: Segment) -> None:
    print(f"[{seg.track}] {seg.text}", flush=True)


class SummaryDebouncer:
    """Decides when to refresh the running summary: every N segments OR interval."""

    def __init__(
        self, interval_s: float, min_segments: int, *, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.interval_s = interval_s
        self.min_segments = min_segments
        self._clock = clock
        self._new = 0
        self._last = clock()

    def note_segment(self) -> None:
        self._new += 1

    def ready(self) -> bool:
        if self._new <= 0:
            return False
        return self._new >= self.min_segments or (self._clock() - self._last) >= self.interval_s

    def reset(self) -> None:
        self._new = 0
        self._last = self._clock()


class Session:
    def __init__(
        self,
        config: Config,
        *,
        on_segment: SegmentCallback | None = None,
        summarize_fn: Callable[[str, Config], str] | None = None,
        panel: PanelServer | None = None,
        sync_fn: Callable[[Config, Path], None] | None = None,
    ) -> None:
        self.config = config
        self.transcript = Transcript()
        self._on_segment = on_segment or _default_on_segment
        self._summarize_fn = summarize_fn
        self._panel = panel
        self._sync_fn = sync_fn
        self._capture = AudioCapture(config.blackhole_device_match)
        self._debouncer = SummaryDebouncer(
            config.summary_interval_seconds, config.summary_min_segments
        )
        self._asr: Any = None
        self._thread: threading.Thread | None = None
        self._summary_thread: threading.Thread | None = None
        self._running = False

    def start(self) -> None:
        from .asr import StreamingASR

        self._asr = StreamingASR(self.config)  # ASRModelError if model absent
        if self._panel is not None:
            self._panel.start()
        self._capture.start()  # AudioDeviceError if BlackHole missing
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        if self._panel is not None:
            self._summary_thread = threading.Thread(target=self._summary_loop, daemon=True)
            self._summary_thread.start()

    def _run(self) -> None:
        for track, samples in self._capture.frames():
            if not self._running:
                break
            for seg in self._asr.accept(track, samples):
                self.transcript.add(seg)
                self._on_segment(seg)
                if self._panel is not None:
                    self._panel.push_segment(seg)
                    self._debouncer.note_segment()

    def _summary_loop(self) -> None:
        """Background: refresh the panel's running summary on the debounce cadence."""
        while self._running:
            time.sleep(2)
            if not self._debouncer.ready():
                continue
            self._debouncer.reset()
            text = self.transcript.render()
            if not text:
                continue
            try:
                summary = self._do_summary(text)
            except Exception:
                continue  # keep the last good summary; never break the stream
            if self._panel is not None:
                self._panel.push_summary(summary)

    def _do_summary(self, text: str) -> str:
        from .summarizer import summarize

        return (self._summarize_fn or summarize)(text, self.config)

    def stop(self) -> Path | None:
        self._running = False
        self._capture.stop()
        if self._thread is not None:
            self._thread.join(timeout=5)
        if self._summary_thread is not None:
            self._summary_thread.join(timeout=3)
        if self._panel is not None:
            self._panel.stop()
        return self._finalize()

    def _finalize(self) -> Path | None:
        from .persistence import save_notes
        from .summarizer import SummaryError

        text = self.transcript.render()
        if not text:
            return None
        try:
            summary: str | None = self._do_summary(text)
        except SummaryError:
            summary = None
        except Exception:
            summary = None
        path = save_notes(self.config.save_dir, text, summary)
        self._push_to_notebook(path)
        return path

    def _push_to_notebook(self, path: Path) -> None:
        """Best-effort push to open-notebook; never blocks saving the local note."""
        if not self.config.opennotebook_enabled:
            return
        try:
            if self._sync_fn is not None:
                self._sync_fn(self.config, path)
            else:
                from .notebook_sync import push_note_file

                push_note_file(self.config, path)
        except Exception as exc:  # noqa: BLE001 — push must never break the meeting
            print(f"open-notebook push failed (note saved locally): {exc}", flush=True)
