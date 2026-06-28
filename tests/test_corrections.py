"""Tests for notetaker.corrections."""

from __future__ import annotations

from pathlib import Path

from notetaker.config import Config
from notetaker.corrections import Corrector, load_corrector


def test_applies_simple_mapping() -> None:
    c = Corrector({"深度求索": "DeepSeek"})
    assert c.apply("我们用深度求索做摘要") == "我们用DeepSeek做摘要"


def test_longest_source_wins() -> None:
    # both could match the substring; the longer, more specific source applies
    c = Corrector({"求索": "WRONG", "深度求索": "DeepSeek"})
    assert c.apply("深度求索很好") == "DeepSeek很好"


def test_empty_corrector_is_falsy_and_noop() -> None:
    c = Corrector({})
    assert not c
    assert c.apply("unchanged") == "unchanged"


def test_load_from_file(tmp_path: Path) -> None:
    f = tmp_path / "corrections.toml"
    f.write_text(
        '[[correction]]\nwrong = "拍拉former"\nright = "Paraformer"\n'
        '[[correction]]\nwrong = "deep seek"\nright = "DeepSeek"\n'
    )
    cfg = Config(deepseek_api_key="sk-test", corrections_file=f)
    c = load_corrector(cfg)
    assert c.apply("用拍拉former转写, deep seek总结") == "用Paraformer转写, DeepSeek总结"


def test_missing_file_yields_empty_corrector(tmp_path: Path) -> None:
    cfg = Config(deepseek_api_key="sk-test", corrections_file=tmp_path / "nope.toml")
    assert not load_corrector(cfg)


def test_malformed_entries_skipped(tmp_path: Path) -> None:
    f = tmp_path / "corrections.toml"
    # entry without 'wrong' is ignored, valid one still loads
    f.write_text('[[correction]]\nright = "orphan"\n[[correction]]\nwrong = "a"\nright = "b"\n')
    cfg = Config(deepseek_api_key="sk-test", corrections_file=f)
    c = load_corrector(cfg)
    assert c.apply("a") == "b"
