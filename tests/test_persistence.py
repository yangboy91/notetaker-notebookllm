"""Tests for notetaker.persistence."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from notetaker.persistence import notes_filename, save_notes

WHEN = datetime(2026, 6, 27, 14, 30)


def test_writes_well_formed_file_with_both_sections(tmp_path: Path) -> None:
    path = save_notes(tmp_path, "[you] hello", "## 摘要 / Summary\n done", when=WHEN)
    text = path.read_text(encoding="utf-8")
    assert path.name == "2026-06-27-1430.md"
    assert "## Notes" in text
    assert "## 摘要 / Summary" in text
    assert "## Transcript" in text
    assert "[you] hello" in text


def test_missing_summary_still_writes_transcript_with_marker(tmp_path: Path) -> None:
    path = save_notes(tmp_path, "[others] 你好", None, when=WHEN)
    text = path.read_text(encoding="utf-8")
    assert "Summary unavailable" in text
    assert "[others] 你好" in text  # transcript preserved (R6)


def test_empty_summary_string_treated_as_unavailable(tmp_path: Path) -> None:
    path = save_notes(tmp_path, "[you] hi", "   ", when=WHEN)
    assert "Summary unavailable" in path.read_text(encoding="utf-8")


def test_creates_save_dir_if_absent(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "meeting-notes"
    path = save_notes(target, "[you] hi", "summary", when=WHEN)
    assert path.exists()
    assert path.parent == target


def test_filename_has_no_spaces_or_invalid_chars() -> None:
    name = notes_filename(WHEN)
    assert " " not in name
    assert ":" not in name
    assert name.endswith(".md")
