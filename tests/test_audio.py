"""Tests for notetaker.audio (hardware-free seams)."""

from __future__ import annotations

import numpy as np
import pytest

from notetaker.audio import AudioCapture, AudioDeviceError, resolve_loopback_device

DEVICES = [
    {"name": "MacBook Pro Microphone", "max_input_channels": 1},
    {"name": "BlackHole 2ch", "max_input_channels": 2},
    {"name": "External Speakers", "max_input_channels": 0},
]


def test_resolves_blackhole_device_by_name() -> None:
    assert resolve_loopback_device(DEVICES, "BlackHole") == 1


def test_match_is_case_insensitive() -> None:
    assert resolve_loopback_device(DEVICES, "blackhole") == 1


def test_missing_device_raises_actionable_error() -> None:
    only_mic = [{"name": "MacBook Pro Microphone", "max_input_channels": 1}]
    with pytest.raises(AudioDeviceError) as exc:
        resolve_loopback_device(only_mic, "BlackHole")
    assert "BlackHole" in str(exc.value)
    assert "README" in str(exc.value)


def test_output_only_device_is_not_selected() -> None:
    # A device matching the name but with no input channels must be skipped.
    devices = [{"name": "BlackHole (output)", "max_input_channels": 0}]
    with pytest.raises(AudioDeviceError):
        resolve_loopback_device(devices, "BlackHole")


def test_enqueue_tags_track_and_downmixes_to_mono() -> None:
    cap = AudioCapture()
    block = np.ones((1600, 1), dtype=np.float32)
    cap._enqueue("you", block)
    cap._enqueue("others", block)

    track1, samples1 = cap._queue.get_nowait()
    track2, samples2 = cap._queue.get_nowait()
    assert track1 == "you" and track2 == "others"
    assert samples1.shape == (1600,)
    assert samples1.dtype == np.float32


def test_enqueue_copies_so_buffer_reuse_is_safe() -> None:
    # sounddevice reuses the indata buffer between callbacks; we must copy.
    cap = AudioCapture()
    block = np.ones((4, 1), dtype=np.float32)
    cap._enqueue("you", block)
    block[:] = 0.0  # simulate buffer reuse after the callback returns

    _track, samples = cap._queue.get_nowait()
    assert np.all(samples == 1.0)
