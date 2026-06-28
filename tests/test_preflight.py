"""Tests for notetaker.preflight."""

from __future__ import annotations

from pathlib import Path

from notetaker.config import Config
from notetaker.preflight import blockers, preflight


class FakeEnv:
    def __init__(self, has_input: bool = True, routed: bool | None = True) -> None:
        self._has_input = has_input
        self._routed = routed

    def has_input_device(self, match: str) -> bool:
        return self._has_input

    def output_routed_through(self, match: str) -> bool | None:
        return self._routed


def _config(tmp_path: Path, key: str = "sk-real") -> Config:
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    return Config(deepseek_api_key=key, asr_model_dir=model_dir)


def test_all_good_returns_no_issues(tmp_path: Path) -> None:
    issues = preflight(_config(tmp_path), env=FakeEnv(has_input=True, routed=True))
    assert issues == []


def test_missing_model_blocks(tmp_path: Path) -> None:
    cfg = Config(deepseek_api_key="sk-real", asr_model_dir=tmp_path / "nope")
    issues = preflight(cfg, env=FakeEnv())
    assert any(i.severity == "block" and "model" in i.message.lower() for i in issues)


def test_placeholder_key_blocks(tmp_path: Path) -> None:
    cfg = _config(tmp_path, key="REPLACE_ME")
    issues = preflight(cfg, env=FakeEnv())
    assert any(i.severity == "block" and "key" in i.message.lower() for i in issues)


def test_missing_blackhole_input_blocks(tmp_path: Path) -> None:
    issues = preflight(_config(tmp_path), env=FakeEnv(has_input=False))
    assert any(i.severity == "block" and "BlackHole" in i.message for i in issues)


def test_output_not_routed_warns_not_blocks(tmp_path: Path) -> None:
    issues = preflight(_config(tmp_path), env=FakeEnv(has_input=True, routed=False))
    assert any(i.severity == "warn" and "only yourself" in i.message for i in issues)
    assert blockers(issues) == []  # a warn must not block Start


def test_undetectable_routing_does_not_warn(tmp_path: Path) -> None:
    # routed=None means we couldn't tell — don't false-alarm.
    issues = preflight(_config(tmp_path), env=FakeEnv(has_input=True, routed=None))
    assert issues == []


def test_blockers_filters_to_block_severity(tmp_path: Path) -> None:
    cfg = Config(deepseek_api_key="REPLACE_ME", asr_model_dir=tmp_path / "nope")
    issues = preflight(cfg, env=FakeEnv(has_input=False, routed=False))
    blocks = blockers(issues)
    assert len(blocks) >= 2 and all(i.severity == "block" for i in blocks)
