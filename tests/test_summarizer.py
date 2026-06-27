"""Tests for notetaker.summarizer."""

from __future__ import annotations

import pytest

from notetaker.config import Config
from notetaker.summarizer import (
    SummaryError,
    build_messages,
    detect_language,
    summarize,
)


def _config() -> Config:
    return Config(deepseek_api_key="sk-test", language="auto")


def test_detect_language_picks_zh_for_chinese_dominant() -> None:
    assert detect_language("我们下周一开会讨论 roadmap") == "zh"


def test_detect_language_picks_en_for_english_dominant() -> None:
    assert detect_language("let's meet on Monday to discuss the roadmap") == "en"


def test_build_messages_requests_chinese_for_zh_transcript() -> None:
    msgs = build_messages("这个 sprint 的 deadline 是周五", language="auto")
    system = msgs[0]["content"]
    assert "请用中文输出" in system
    assert "## 摘要 / Summary" in system
    assert msgs[1]["content"] == "这个 sprint 的 deadline 是周五"


def test_build_messages_requests_english_for_en_transcript() -> None:
    msgs = build_messages("the deadline for this sprint is Friday", language="auto")
    assert "Respond in English." in msgs[0]["content"]


def test_summarize_extracts_content_and_sends_transcript() -> None:
    captured = {}

    def fake_poster(config, payload):
        captured["payload"] = payload
        return {"choices": [{"message": {"content": "## 摘要 / Summary\n done"}}]}

    out = summarize("[you] hello\n[others] 你好", _config(), poster=fake_poster)
    assert out == "## 摘要 / Summary\n done"
    # the transcript is sent as the user message
    assert captured["payload"]["messages"][1]["content"] == "[you] hello\n[others] 你好"
    assert captured["payload"]["model"] == "deepseek-chat"


def test_summarize_wraps_network_failure_in_summary_error() -> None:
    def failing_poster(config, payload):
        raise ConnectionError("network down")

    with pytest.raises(SummaryError) as exc:
        summarize("anything", _config(), poster=failing_poster)
    assert "network down" in str(exc.value)


def test_summarize_wraps_malformed_response() -> None:
    def bad_shape_poster(config, payload):
        return {"unexpected": "shape"}

    with pytest.raises(SummaryError):
        summarize("anything", _config(), poster=bad_shape_poster)
