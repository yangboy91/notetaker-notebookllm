"""Tests for notetaker.config.load_config."""

from __future__ import annotations

from pathlib import Path

import pytest

from notetaker.config import ConfigError, load_config

VALID_TOML = """
[deepseek]
api_key = "sk-real-key-123"
model = "deepseek-chat"

[summarizer]
interval_seconds = 25
min_segments = 4

[output]
save_dir = "~/notes-out"
panel_port = 9000
"""


def _write(tmp_path: Path, body: str) -> Path:
    cfg = tmp_path / "config.toml"
    cfg.write_text(body)
    return cfg


def test_loads_valid_config(tmp_path: Path) -> None:
    cfg = load_config(_write(tmp_path, VALID_TOML), env={})
    assert cfg.deepseek_api_key == "sk-real-key-123"
    assert cfg.summary_interval_seconds == 25
    assert cfg.summary_min_segments == 4
    assert cfg.panel_port == 9000
    # final_model falls back to model when unset
    assert cfg.deepseek_final_model == "deepseek-chat"


def test_asr_int8_and_punctuation_default_on(tmp_path: Path) -> None:
    cfg = load_config(_write(tmp_path, VALID_TOML), env={})
    assert cfg.asr_use_int8 is True
    assert cfg.punctuation is True


def test_asr_int8_and_punctuation_can_be_disabled(tmp_path: Path) -> None:
    body = (
        '[deepseek]\napi_key = "sk-real"\n'
        "[asr]\nuse_int8 = false\npunctuation = false\n"
    )
    cfg = load_config(_write(tmp_path, body), env={})
    assert cfg.asr_use_int8 is False
    assert cfg.punctuation is False


def test_env_var_overrides_file_key(tmp_path: Path) -> None:
    cfg = load_config(
        _write(tmp_path, VALID_TOML),
        env={"DEEPSEEK_API_KEY": "sk-from-env"},
    )
    assert cfg.deepseek_api_key == "sk-from-env"


def test_missing_key_raises_with_actionable_message(tmp_path: Path) -> None:
    body = '[summarizer]\ninterval_seconds = 30\n'  # no [deepseek] at all
    with pytest.raises(ConfigError) as exc:
        load_config(_write(tmp_path, body), env={})
    assert "DEEPSEEK_API_KEY" in str(exc.value)


def test_placeholder_key_is_rejected(tmp_path: Path) -> None:
    body = '[deepseek]\napi_key = "REPLACE_ME"\n'
    with pytest.raises(ConfigError):
        load_config(_write(tmp_path, body), env={})


def test_missing_file_falls_back_to_env(tmp_path: Path) -> None:
    cfg = load_config(tmp_path / "does-not-exist.toml", env={"DEEPSEEK_API_KEY": "sk-env"})
    assert cfg.deepseek_api_key == "sk-env"
    # defaults applied
    assert cfg.panel_host == "127.0.0.1"
    assert cfg.summary_interval_seconds == 40


def test_tilde_in_save_dir_is_expanded(tmp_path: Path) -> None:
    cfg = load_config(_write(tmp_path, VALID_TOML), env={})
    assert "~" not in str(cfg.save_dir)
    assert cfg.save_dir.is_absolute()
