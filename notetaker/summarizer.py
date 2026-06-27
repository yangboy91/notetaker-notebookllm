"""One-shot DeepSeek summary (thin cut).

A single call over the full transcript at the end of a meeting. No debounce, no
live updates, no retry loop — those are optimization-phase concerns. Only text
is sent; audio never reaches this layer.
"""

from __future__ import annotations

from typing import Any, Callable

from .config import Config

# Poster takes (config, payload) and returns the parsed JSON response dict.
Poster = Callable[[Config, dict[str, Any]], dict[str, Any]]

_SECTION_INSTRUCTION = (
    "You are a meeting notetaker. Summarize the transcript below into these "
    "sections, using the section headers verbatim:\n"
    "## 摘要 / Summary\n## 决策 / Decisions\n## 待办 / Action items\n"
    "## 待澄清 / Open questions\n"
    "Be concise and faithful to the transcript. Omit a section only if it has "
    "no content."
)


class SummaryError(Exception):
    """Raised when the summary could not be produced."""


def detect_language(text: str) -> str:
    """Dominant-language detection for bilingual transcripts.

    Compares CJK *characters* to Latin *words* (not letters) — one Chinese word
    is ~1-2 characters, so counting English letters would over-weight a handful
    of embedded tech terms ("sprint", "deadline") and wrongly flip a Chinese
    meeting to English.
    """
    import re

    cjk = sum(1 for ch in text if "一" <= ch <= "鿿")
    latin_words = len(re.findall(r"[A-Za-z]+", text))
    return "zh" if cjk > 0 and cjk >= latin_words else "en"


def build_messages(transcript_text: str, language: str = "auto") -> list[dict[str, str]]:
    """Build the chat-completion messages, baking in the target output language."""
    target = detect_language(transcript_text) if language == "auto" else language
    lang_directive = (
        "请用中文输出。" if target == "zh" else "Respond in English."
    )
    system = f"{_SECTION_INSTRUCTION}\n{lang_directive}"
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": transcript_text},
    ]


def summarize(
    transcript_text: str,
    config: Config,
    *,
    poster: Poster | None = None,
) -> str:
    """Summarize a transcript via DeepSeek. Raises :class:`SummaryError` on failure."""
    poster = poster or _httpx_poster
    payload = {
        "model": config.deepseek_model,
        "messages": build_messages(transcript_text, config.language),
        "stream": False,
    }
    try:
        data = poster(config, payload)
        return data["choices"][0]["message"]["content"]
    except SummaryError:
        raise
    except Exception as exc:  # network error, bad response shape, etc.
        raise SummaryError(f"DeepSeek summary failed: {exc}") from exc


def _httpx_poster(config: Config, payload: dict[str, Any]) -> dict[str, Any]:
    import httpx

    resp = httpx.post(
        f"{config.deepseek_base_url}/chat/completions",
        headers={"Authorization": f"Bearer {config.deepseek_api_key}"},
        json=payload,
        timeout=60.0,
    )
    resp.raise_for_status()
    return resp.json()
