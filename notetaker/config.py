"""Configuration loading and validation.

Reads ``config.toml`` (see ``config.example.toml``) and produces a validated
:class:`Config`. The DeepSeek API key may come from the file or, taking
precedence, the ``DEEPSEEK_API_KEY`` environment variable.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

DEFAULT_CONFIG_PATH = Path("config.toml")

# Placeholder values that must not be accepted as a real key.
_PLACEHOLDER_KEYS = {"", "REPLACE_ME", "sk-...", "your-key-here"}


class ConfigError(Exception):
    """Raised when configuration is missing or invalid."""


@dataclass
class Config:
    # LLM (DeepSeek) — the "brain". Only text is ever sent here.
    deepseek_api_key: str
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"
    deepseek_final_model: str = "deepseek-chat"

    # ASR (local sherpa-onnx) — the "ears". Audio stays on the machine.
    model_dir: Path = Path("models")
    asr_model_dir: Path = Path("models/sherpa-onnx-streaming-paraformer-bilingual-zh-en")
    punct_model_dir: Path = Path(
        "models/sherpa-onnx-punct-ct-transformer-zh-en-vocab272727-2024-04-12"
    )
    asr_use_int8: bool = True  # int8 models: ~4x smaller, much lower memory
    punctuation: bool = True  # punctuate finalized segments via ct-transformer
    corrections_file: Path = Path("corrections.toml")  # user term/name fixes

    # Summarizer cadence (KTD5 — debounced running summary).
    summary_interval_seconds: int = 40
    summary_min_segments: int = 6

    # Capture / language.
    language: str = "auto"
    blackhole_device_match: str = "BlackHole"

    # Output / live panel.
    save_dir: Path = Path.home() / "meeting-notes"
    panel_host: str = "127.0.0.1"
    panel_port: int = 8765
    ask_port: int = 8766  # the Ask panel (cross-meeting Q&A)

    # open-notebook knowledge layer (push notes for cross-meeting Q&A).
    opennotebook_enabled: bool = False
    opennotebook_url: str = "http://127.0.0.1:5055"
    opennotebook_password: str = ""
    opennotebook_notebook: str = "Meetings"


def _expand(value: str) -> Path:
    return Path(value).expanduser()


def load_config(
    path: Path | str = DEFAULT_CONFIG_PATH,
    env: Mapping[str, str] | None = None,
) -> Config:
    """Load and validate configuration.

    Args:
        path: path to a TOML config file. Missing file is tolerated — values
            fall back to defaults, but the API key must then come from ``env``.
        env: environment mapping (defaults to ``os.environ``). Injectable for tests.

    Raises:
        ConfigError: if no usable DeepSeek API key is available.
    """
    env = os.environ if env is None else env
    path = Path(path)

    raw: dict = {}
    if path.exists():
        with path.open("rb") as fh:
            raw = tomllib.load(fh)

    deepseek = raw.get("deepseek", {})
    asr = raw.get("asr", {})
    summarizer = raw.get("summarizer", {})
    capture = raw.get("capture", {})
    output = raw.get("output", {})
    opennotebook = raw.get("opennotebook", {})

    # Env var wins over the file value.
    api_key = (env.get("DEEPSEEK_API_KEY") or deepseek.get("api_key") or "").strip()
    if api_key in _PLACEHOLDER_KEYS:
        raise ConfigError(
            "Missing DeepSeek API key. Set [deepseek].api_key in config.toml "
            "or the DEEPSEEK_API_KEY environment variable."
        )

    default_model = deepseek.get("model", "deepseek-chat")
    return Config(
        deepseek_api_key=api_key,
        deepseek_base_url=deepseek.get("base_url", "https://api.deepseek.com"),
        deepseek_model=default_model,
        deepseek_final_model=deepseek.get("final_model", default_model),
        model_dir=_expand(asr.get("model_dir", "models")),
        asr_model_dir=_expand(
            asr.get(
                "asr_model_dir",
                "models/sherpa-onnx-streaming-paraformer-bilingual-zh-en",
            )
        ),
        punct_model_dir=_expand(
            asr.get(
                "punct_model_dir",
                "models/sherpa-onnx-punct-ct-transformer-zh-en-vocab272727-2024-04-12",
            )
        ),
        asr_use_int8=bool(asr.get("use_int8", True)),
        punctuation=bool(asr.get("punctuation", True)),
        corrections_file=_expand(asr.get("corrections_file", "corrections.toml")),
        summary_interval_seconds=int(summarizer.get("interval_seconds", 40)),
        summary_min_segments=int(summarizer.get("min_segments", 6)),
        language=capture.get("language", "auto"),
        blackhole_device_match=capture.get("blackhole_device_match", "BlackHole"),
        save_dir=_expand(output.get("save_dir", "~/meeting-notes")),
        panel_host=output.get("panel_host", "127.0.0.1"),
        panel_port=int(output.get("panel_port", 8765)),
        ask_port=int(output.get("ask_port", 8766)),
        opennotebook_enabled=bool(opennotebook.get("enabled", False)),
        opennotebook_url=opennotebook.get("url", "http://127.0.0.1:5055"),
        opennotebook_password=(
            env.get("OPEN_NOTEBOOK_PASSWORD") or opennotebook.get("password", "")
        ),
        opennotebook_notebook=opennotebook.get("notebook", "Meetings"),
    )
