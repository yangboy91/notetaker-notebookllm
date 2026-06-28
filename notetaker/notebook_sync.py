"""Push saved meeting notes into open-notebook, with idempotent sync state (U6).

A small JSON index in the save dir records which note files have been pushed, so
auto-push on Stop and the backfill never double-import.
"""

from __future__ import annotations

import json
from pathlib import Path

from .config import Config
from .notebook_client import NotebookClient

_INDEX_NAME = ".synced.json"


def _index_path(config: Config) -> Path:
    return Path(config.save_dir) / _INDEX_NAME


def _load_index(config: Config) -> set[str]:
    path = _index_path(config)
    if not path.exists():
        return set()
    try:
        return set(json.loads(path.read_text(encoding="utf-8")))
    except Exception:
        return set()


def _save_index(config: Config, names: set[str]) -> None:
    _index_path(config).write_text(json.dumps(sorted(names)), encoding="utf-8")


def is_synced(config: Config, note: Path) -> bool:
    return note.name in _load_index(config)


def mark_synced(config: Config, note: Path) -> None:
    names = _load_index(config)
    names.add(note.name)
    _save_index(config, names)


def unsynced_notes(config: Config) -> list[Path]:
    synced = _load_index(config)
    save_dir = Path(config.save_dir)
    if not save_dir.exists():
        return []
    return sorted(p for p in save_dir.glob("*.md") if p.name not in synced)


def push_note_file(config: Config, note: Path, *, client: NotebookClient | None = None) -> None:
    """Push one note file as a source and mark it synced. Raises on failure."""
    client = client or NotebookClient(config.opennotebook_url, config.opennotebook_password)
    client.push_note(note.stem, note.read_text(encoding="utf-8"), config.opennotebook_notebook)
    mark_synced(config, note)


def sync_unsynced(config: Config, *, client: NotebookClient | None = None) -> int:
    """Push every not-yet-synced note. Returns the count pushed."""
    client = client or NotebookClient(config.opennotebook_url, config.opennotebook_password)
    pushed = 0
    for note in unsynced_notes(config):
        push_note_file(config, note, client=client)
        pushed += 1
    return pushed
