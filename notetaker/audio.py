"""Dual-track audio capture (thin cut).

Opens two input streams — the default microphone ("you") and the BlackHole
loopback device ("others") — and pushes 16 kHz mono frames, tagged by track,
onto a single queue for the ASR worker to drain.

``sounddevice`` is imported lazily inside :meth:`AudioCapture.start` so that the
pure device-resolution logic (and the rest of the package) can be imported and
tested without PortAudio installed.
"""

from __future__ import annotations

import queue
from typing import Any

SAMPLE_RATE = 16000
BLOCK_FRAMES = 1600  # 100 ms blocks


class AudioDeviceError(RuntimeError):
    """Raised when the expected capture device cannot be found."""


def resolve_loopback_device(devices: list[dict[str, Any]], match: str) -> int:
    """Return the index of the first input device whose name contains ``match``.

    ``devices`` is the list returned by ``sounddevice.query_devices()`` (each a
    mapping with at least ``name`` and ``max_input_channels``). Pure function so
    it can be tested without audio hardware.
    """
    needle = match.lower()
    for idx, dev in enumerate(devices):
        name = str(dev.get("name", ""))
        if needle in name.lower() and int(dev.get("max_input_channels", 0)) > 0:
            return idx
    raise AudioDeviceError(
        f"No input device matching '{match}' was found. Install BlackHole and "
        "create a Multi-Output Device (Speakers + BlackHole), then select it as "
        "system output. See the README 'Audio setup' section."
    )


class AudioCapture:
    """Captures mic + loopback as two tagged 16 kHz mono frame streams."""

    def __init__(self, blackhole_match: str = "BlackHole") -> None:
        self._blackhole_match = blackhole_match
        self._queue: "queue.Queue[tuple[str, Any]]" = queue.Queue()
        self._streams: list[Any] = []

    def _enqueue(self, track: str, indata: Any) -> None:
        """Push a mono copy of one block, tagged by track. Testable seam."""
        self._queue.put((track, indata[:, 0].copy()))

    def start(self) -> None:
        import sounddevice as sd

        devices = list(sd.query_devices())
        loopback_idx = resolve_loopback_device(devices, self._blackhole_match)
        mic_idx = sd.default.device[0]  # default input device

        self._streams = [
            self._open_stream(sd, mic_idx, "you"),
            self._open_stream(sd, loopback_idx, "others"),
        ]
        for stream in self._streams:
            stream.start()

    def _open_stream(self, sd: Any, device: int, track: str) -> Any:
        def callback(indata, frames, time_info, status) -> None:  # noqa: ANN001
            self._enqueue(track, indata)

        return sd.InputStream(
            device=device,
            channels=1,
            samplerate=SAMPLE_RATE,
            blocksize=BLOCK_FRAMES,
            dtype="float32",
            callback=callback,
        )

    def frames(self):
        """Yield ``(track, samples)`` blocks until :meth:`stop` is called."""
        while True:
            item = self._queue.get()
            if item is None:  # sentinel from stop()
                return
            yield item

    def stop(self) -> None:
        for stream in self._streams:
            stream.stop()
            stream.close()
        self._streams = []
        self._queue.put(None)  # unblock frames()
