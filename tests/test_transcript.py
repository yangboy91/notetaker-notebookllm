"""Tests for notetaker.transcript."""

from __future__ import annotations

from notetaker.transcript import Segment, Transcript


def test_appends_in_arrival_order_with_track_and_timestamps() -> None:
    t = Transcript()
    t.add(Segment("you", "hello", 0.0, 1.0))
    t.add(Segment("others", "你好", 1.0, 2.0))

    segs = t.segments()
    assert [s.track for s in segs] == ["you", "others"]
    assert segs[0].text == "hello"
    assert segs[1].start_ts == 1.0 and segs[1].end_ts == 2.0
    assert len(t) == 2


def test_render_prefixes_tracks_in_order() -> None:
    t = Transcript()
    t.add(Segment("you", "let's start", 0.0, 1.0))
    t.add(Segment("others", "好的", 1.0, 2.0))

    assert t.render() == "[you] let's start\n[others] 好的"


def test_render_skips_blank_segments() -> None:
    t = Transcript()
    t.add(Segment("you", "   ", 0.0, 1.0))
    t.add(Segment("others", "real text", 1.0, 2.0))

    assert t.render() == "[others] real text"


def test_empty_transcript_renders_empty_string() -> None:
    assert Transcript().render() == ""
    assert len(Transcript()) == 0
