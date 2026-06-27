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

import numpy as np

TARGET_RATE = 16000  # rate the ASR model expects
BLOCK_SECONDS = 0.1  # ~100 ms blocks


def resample_to_target(mono: "np.ndarray", src_rate: int) -> "np.ndarray":
    """Linear-resample a mono float32 block from ``src_rate`` to 16 kHz.

    Always returns a fresh array (safe against PortAudio reusing the input
    buffer). Linear interpolation is intentionally simple for the thin loop;
    higher-quality anti-aliased resampling is an optimization-phase concern.
    """
    mono = np.asarray(mono, dtype=np.float32)
    if src_rate == TARGET_RATE:
        return mono.copy()
    n_out = max(1, round(len(mono) * TARGET_RATE / src_rate))
    x_old = np.arange(len(mono), dtype=np.float64)
    x_new = np.linspace(0, len(mono) - 1, n_out)
    return np.interp(x_new, x_old, mono).astype(np.float32)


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

    def _enqueue(self, track: str, indata: Any, src_rate: int) -> None:
        """Downmix to mono, resample to 16 kHz, and queue tagged. Testable seam."""
        mono = indata[:, 0]
        self._queue.put((track, resample_to_target(mono, src_rate)))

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
        # Open at the device's native rate — BlackHole and the mic only run at the
        # single rate set in Audio MIDI Setup (e.g. 48 kHz); requesting 16 kHz here
        # would fail. We resample to 16 kHz in the callback instead.
        native_rate = int(sd.query_devices(device)["default_samplerate"])
        block = int(BLOCK_SECONDS * native_rate)

        def callback(indata, frames, time_info, status) -> None:  # noqa: ANN001
            self._enqueue(track, indata, native_rate)

        return sd.InputStream(
            device=device,
            channels=1,
            samplerate=native_rate,
            blocksize=block,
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
