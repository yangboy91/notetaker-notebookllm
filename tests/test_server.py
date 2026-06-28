"""Tests for the live panel server seams + summary debounce."""

from __future__ import annotations

from notetaker.config import Config
from notetaker.server import PanelServer, segment_to_event, summary_to_event
from notetaker.session import SummaryDebouncer
from notetaker.transcript import Segment


def test_segment_event_contract() -> None:
    ev = segment_to_event(Segment("you", "hello", 1.0, 2.5))
    assert ev == {"type": "segment", "track": "you", "text": "hello", "start": 1.0, "end": 2.5}


def test_summary_event_contract() -> None:
    assert summary_to_event("notes") == {"type": "summary", "text": "notes"}


def test_push_segment_buffers_state_before_server_up() -> None:
    panel = PanelServer()
    panel.push_segment(Segment("others", "你好", 0.0, 1.0))
    panel.push_summary("running")
    # state is retained so a late client gets caught up
    assert panel._segments[0]["text"] == "你好"
    assert panel._summary == "running"


def test_server_binds_localhost_only() -> None:
    panel = PanelServer(host="127.0.0.1", port=9911)
    assert panel.host == "127.0.0.1"
    assert panel.url() == "http://127.0.0.1:9911/"


class FakeClock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def test_debouncer_fires_on_min_segments() -> None:
    clk = FakeClock()
    d = SummaryDebouncer(interval_s=40, min_segments=3, clock=clk)
    d.note_segment()
    assert not d.ready()  # 1 < 3 and no time elapsed
    d.note_segment()
    d.note_segment()
    assert d.ready()  # hit min_segments


def test_debouncer_fires_on_interval() -> None:
    clk = FakeClock()
    d = SummaryDebouncer(interval_s=40, min_segments=10, clock=clk)
    d.note_segment()
    clk.t = 41.0
    assert d.ready()  # interval elapsed even though min not reached


def test_debouncer_idle_when_no_new_segments() -> None:
    clk = FakeClock()
    d = SummaryDebouncer(interval_s=40, min_segments=3, clock=clk)
    clk.t = 100.0
    assert not d.ready()  # time passed but nothing new to summarize


def test_debouncer_reset_clears_counters() -> None:
    clk = FakeClock()
    d = SummaryDebouncer(interval_s=40, min_segments=2, clock=clk)
    d.note_segment()
    d.note_segment()
    assert d.ready()
    d.reset()
    assert not d.ready()


def test_panel_can_attach_to_session_without_starting() -> None:
    # Session must accept a panel param (wiring contract) without starting it.
    from notetaker.session import Session

    cfg = Config(deepseek_api_key="sk-test")
    sess = Session(cfg, panel=PanelServer())
    assert sess._panel is not None


def test_live_websocket_handshake_and_broadcast() -> None:
    """Real server: WS handshake must succeed and a pushed segment must arrive.

    Regression guard for the `from __future__ import annotations` + locally
    imported WebSocket bug, which made the handshake 403 even though routes existed.
    """
    import asyncio
    import json
    import time

    import httpx
    import websockets

    panel = PanelServer(port=8813)
    panel.start()
    try:
        for _ in range(50):  # wait for HTTP readiness
            try:
                if httpx.get("http://127.0.0.1:8813/").status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.1)

        async def check() -> None:
            async with websockets.connect("ws://127.0.0.1:8813/ws") as ws:
                first = json.loads(await ws.recv())
                assert first["type"] == "state"  # handshake succeeded
                panel.push_segment(Segment("you", "hi", 0.0, 1.0))
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
                assert msg["type"] == "segment" and msg["text"] == "hi"

        asyncio.run(check())
    finally:
        panel.stop()
