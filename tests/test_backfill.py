"""Tests for notebook sync state + backfill + session push wiring (U6)."""

from __future__ import annotations

from pathlib import Path

from notetaker.config import Config
from notetaker.notebook_sync import (
    is_synced,
    mark_synced,
    sync_unsynced,
    unsynced_notes,
)
from notetaker.session import Session
from notetaker.transcript import Segment


def _config(tmp_path: Path) -> Config:
    return Config(
        deepseek_api_key="sk-test",
        save_dir=tmp_path,
        opennotebook_enabled=True,
        opennotebook_notebook="Meetings",
    )


class FakeClient:
    def __init__(self) -> None:
        self.pushed: list[str] = []

    def push_note(self, title, content, notebook_name):
        self.pushed.append(title)
        return {"id": f"source:{title}"}


def _note(tmp_path: Path, name: str) -> Path:
    p = tmp_path / name
    p.write_text("notes", encoding="utf-8")
    return p


def test_unsynced_lists_only_unsynced(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    a = _note(tmp_path, "2026-06-28-1000.md")
    _note(tmp_path, "2026-06-28-1100.md")
    mark_synced(cfg, a)
    pending = unsynced_notes(cfg)
    assert [p.name for p in pending] == ["2026-06-28-1100.md"]


def test_mark_and_is_synced_roundtrip(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    n = _note(tmp_path, "x.md")
    assert not is_synced(cfg, n)
    mark_synced(cfg, n)
    assert is_synced(cfg, n)


def test_sync_unsynced_pushes_only_new_and_is_idempotent(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    already = _note(tmp_path, "old.md")
    _note(tmp_path, "new1.md")
    _note(tmp_path, "new2.md")
    mark_synced(cfg, already)

    client = FakeClient()
    pushed = sync_unsynced(cfg, client=client)
    assert pushed == 2
    assert set(client.pushed) == {"new1", "new2"}

    # second run: nothing left
    assert sync_unsynced(cfg, client=client) == 0


def test_session_finalize_pushes_when_enabled(tmp_path: Path) -> None:
    calls: list[Path] = []
    cfg = _config(tmp_path)
    sess = Session(cfg, summarize_fn=lambda t, c: "S", sync_fn=lambda config, path: calls.append(path))
    sess.transcript.add(Segment("you", "hi", 0.0, 1.0))
    path = sess._finalize()
    assert path is not None and calls == [path]


def test_session_push_failure_never_breaks_save(tmp_path: Path) -> None:
    def boom(config, path):
        raise RuntimeError("open-notebook down")

    cfg = _config(tmp_path)
    sess = Session(cfg, summarize_fn=lambda t, c: "S", sync_fn=boom)
    sess.transcript.add(Segment("others", "decision", 0.0, 1.0))
    path = sess._finalize()
    assert path is not None and path.exists()  # note saved despite push failure


def test_session_no_push_when_disabled(tmp_path: Path) -> None:
    calls: list[Path] = []
    cfg = Config(deepseek_api_key="sk-test", save_dir=tmp_path, opennotebook_enabled=False)
    sess = Session(cfg, summarize_fn=lambda t, c: "S", sync_fn=lambda c, p: calls.append(p))
    sess.transcript.add(Segment("you", "hi", 0.0, 1.0))
    sess._finalize()
    assert calls == []
