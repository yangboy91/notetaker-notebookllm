#!/usr/bin/env python3
"""Backfill previously-saved meeting notes into open-notebook (U6).

Pushes every note in the save dir that hasn't been synced yet. Idempotent via
the .synced.json index, so re-running only sends new notes.

Usage:
    python scripts/backfill_notebook.py
"""

from __future__ import annotations

import sys

from notetaker.config import load_config
from notetaker.notebook_sync import sync_unsynced, unsynced_notes


def main() -> int:
    config = load_config()
    if not config.opennotebook_enabled:
        print(
            "open-notebook is disabled. Set [opennotebook].enabled = true in config.toml "
            "and configure url/password first."
        )
        return 1

    pending = unsynced_notes(config)
    if not pending:
        print("All notes already synced.")
        return 0

    print(f"Pushing {len(pending)} note(s) to open-notebook at {config.opennotebook_url} …")
    pushed = sync_unsynced(config)
    print(f"Done. Pushed {pushed}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
