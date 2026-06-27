"""Tests for the Session finalize glue (capture/ASR paths verified at runtime)."""

from __future__ import annotations

from pathlib import Path

from notetaker.config import Config
from notetaker.session import Session
from notetaker.summarizer import SummaryError
from notetaker.transcript import Segment


def _session(tmp_path: Path, summarize_fn) -> Session:
    config = Config(deepseek_api_key="sk-test", save_dir=tmp_path)
    return Session(config, summarize_fn=summarize_fn)


def test_finalize_writes_notes_with_summary_and_transcript(tmp_path: Path) -> None:
    sess = _session(tmp_path, summarize_fn=lambda text, cfg: "RUNNING SUMMARY")
    sess.transcript.add(Segment("you", "hello", 0.0, 1.0))
    sess.transcript.add(Segment("others", "你好", 1.0, 2.0))

    path = sess._finalize()
    assert path is not None
    text = path.read_text(encoding="utf-8")
    assert "RUNNING SUMMARY" in text
    assert "[you] hello" in text and "[others] 你好" in text


def test_finalize_still_saves_when_summary_fails(tmp_path: Path) -> None:
    def boom(text, cfg):
        raise SummaryError("deepseek down")

    sess = _session(tmp_path, summarize_fn=boom)
    sess.transcript.add(Segment("others", "important decision", 0.0, 1.0))

    path = sess._finalize()
    assert path is not None
    text = path.read_text(encoding="utf-8")
    assert "Summary unavailable" in text
    assert "important decision" in text  # transcript never lost (R6)


def test_finalize_returns_none_for_empty_transcript(tmp_path: Path) -> None:
    sess = _session(tmp_path, summarize_fn=lambda text, cfg: "unused")
    assert sess._finalize() is None
