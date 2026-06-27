"""In-memory transcript store (thin cut).

Holds finalized :class:`Segment` objects in arrival order and renders them as a
two-track plain-text transcript. Thread-safe because segments arrive from the
ASR worker thread while the main thread may render on stop.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass


@dataclass(frozen=True)
class Segment:
    track: str  # "you" | "others"
    text: str
    start_ts: float
    end_ts: float


class Transcript:
    def __init__(self) -> None:
        self._segments: list[Segment] = []
        self._lock = threading.Lock()

    def add(self, segment: Segment) -> None:
        with self._lock:
            self._segments.append(segment)

    def segments(self) -> list[Segment]:
        with self._lock:
            return list(self._segments)

    def render(self) -> str:
        """Combined transcript, one line per non-empty segment, track-prefixed."""
        lines = [
            f"[{s.track}] {s.text.strip()}"
            for s in self.segments()
            if s.text.strip()
        ]
        return "\n".join(lines)

    def __len__(self) -> int:
        with self._lock:
            return len(self._segments)
