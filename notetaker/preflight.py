"""Start-time capture self-check (U1).

Catches the failure modes that otherwise only surface *after* a meeting — most
importantly, system output not routed through BlackHole, which silently captures
only the user's mic and none of the meeting. Returns a list of issues; the app
blocks Start on any ``block`` issue and shows ``warn`` issues but proceeds.

The audio-environment queries are behind an injectable object so the logic is
testable without real audio hardware.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .config import Config

_PLACEHOLDER_PREFIXES = ("REPLACE", "sk-...", "your-")


@dataclass(frozen=True)
class Issue:
    severity: str  # "block" | "warn"
    message: str


class AudioEnv(Protocol):
    def has_input_device(self, match: str) -> bool: ...
    def output_routed_through(self, match: str) -> bool | None: ...


class _RealAudioEnv:
    """Queries sounddevice. Imported lazily so tests don't need PortAudio."""

    def has_input_device(self, match: str) -> bool:
        import sounddevice as sd

        needle = match.lower()
        for dev in sd.query_devices():
            if needle in str(dev.get("name", "")).lower() and int(
                dev.get("max_input_channels", 0)
            ) > 0:
                return True
        return False

    def output_routed_through(self, match: str) -> bool | None:
        """True/False if determinable, None if undetectable.

        macOS does not expose multi-output member devices via PortAudio, so this
        is a best-effort name heuristic: a Multi-Output/Aggregate device as the
        default output is treated as routed; a plain device is not.
        """
        import sounddevice as sd

        try:
            out_index = sd.default.device[1]
            name = str(sd.query_devices(out_index)["name"]).lower()
        except Exception:
            return None
        if match.lower() in name:
            return True
        if "multi-output" in name or "aggregate" in name:
            return True  # can't enumerate members; assume the user added BlackHole
        return False


def preflight(config: Config, env: AudioEnv | None = None) -> list[Issue]:
    env = env or _RealAudioEnv()
    issues: list[Issue] = []

    if not Path(config.asr_model_dir).exists():
        issues.append(
            Issue("block", "ASR model is missing. Run: python scripts/download_models.py")
        )

    key = (config.deepseek_api_key or "").strip()
    if not key or key.startswith(_PLACEHOLDER_PREFIXES):
        issues.append(
            Issue("block", "DeepSeek API key is not set. Edit config.toml (api_key).")
        )

    if not env.has_input_device(config.blackhole_device_match):
        issues.append(
            Issue(
                "block",
                "BlackHole input device not found. Install BlackHole and set up the "
                "Multi-Output Device — see README 'Audio setup'.",
            )
        )
    else:
        routed = env.output_routed_through(config.blackhole_device_match)
        if routed is False:
            issues.append(
                Issue(
                    "warn",
                    "System output is not a Multi-Output Device including BlackHole — "
                    "you'll capture only yourself, not the meeting. See README 'Audio setup'.",
                )
            )

    return issues


def blockers(issues: list[Issue]) -> list[Issue]:
    return [i for i in issues if i.severity == "block"]
