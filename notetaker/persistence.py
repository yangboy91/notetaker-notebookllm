"""Write the final transcript + notes markdown file (thin cut)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

_SUMMARY_UNAVAILABLE = (
    "_(Summary unavailable — the DeepSeek call failed. The full transcript is "
    "preserved below.)_"
)


def notes_filename(when: datetime | None = None) -> str:
    when = when or datetime.now()
    return when.strftime("%Y-%m-%d-%H%M") + ".md"


def save_notes(
    save_dir: Path | str,
    transcript_text: str,
    summary: str | None,
    *,
    when: datetime | None = None,
) -> Path:
    """Write notes to ``save_dir/<timestamp>.md`` and return the path.

    When ``summary`` is falsy (the DeepSeek call failed), the transcript is still
    written with an 'unavailable' marker so a meeting is never lost (R6).
    """
    when = when or datetime.now()
    save_dir = Path(save_dir)
    save_dir.mkdir(parents=True, exist_ok=True)
    path = save_dir / notes_filename(when)

    summary_block = summary.strip() if summary and summary.strip() else _SUMMARY_UNAVAILABLE
    content = (
        f"# Meeting notes — {when:%Y-%m-%d %H:%M}\n\n"
        f"## Notes\n\n{summary_block}\n\n"
        f"## Transcript\n\n{transcript_text}\n"
    )
    path.write_text(content, encoding="utf-8")
    return path
