"""User-editable transcript corrections (U3).

A simple ``wrong → right`` substitution applied to finalized transcript text,
for recurring mis-transcriptions (names, jargon, product terms). The user
curates the list from real meetings; the mechanism ships empty.

Substitution rule: plain substring replacement, **longest source first** so a
more specific phrase wins over a shorter overlapping one.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

from .config import Config


class Corrector:
    def __init__(self, mappings: dict[str, str]) -> None:
        # longest source first → specific phrases beat shorter overlapping ones
        self._items = sorted(
            ((w, r) for w, r in mappings.items() if w),
            key=lambda kv: len(kv[0]),
            reverse=True,
        )

    def apply(self, text: str) -> str:
        for wrong, right in self._items:
            text = text.replace(wrong, right)
        return text

    def __bool__(self) -> bool:
        return bool(self._items)


def load_corrector(config: Config) -> Corrector:
    """Build a Corrector from the user's corrections file (empty if absent)."""
    path = Path(config.corrections_file)
    if not path.exists():
        return Corrector({})
    with path.open("rb") as fh:
        data = tomllib.load(fh)
    pairs = data.get("correction", [])
    mappings = {
        str(p["wrong"]): str(p.get("right", ""))
        for p in pairs
        if isinstance(p, dict) and p.get("wrong")
    }
    return Corrector(mappings)
