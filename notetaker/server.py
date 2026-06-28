"""Local live-panel server (U2): FastAPI + WebSocket on 127.0.0.1.

Broadcasts finalized transcript segments and running-summary updates to a
browser panel. Runs uvicorn in a background thread; the (sync) capture/summary
threads push updates via thread-safe scheduling onto the server's event loop.

Pure helpers (``segment_to_event``, ``summary_to_event``) and the bind host are
unit-tested; the live WebSocket plumbing is verified at runtime.
"""

from __future__ import annotations

import asyncio
import threading
from pathlib import Path
from typing import Any

# Imported at module level (not lazily) so FastAPI's get_type_hints can resolve
# the `WebSocket` annotation despite `from __future__ import annotations` — a
# local import leaves it out of module globals and FastAPI then mis-reads the
# `ws` param as a required query field (1008 close → handshake 403).
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

from .transcript import Segment

_WEB_DIR = Path(__file__).parent / "web"


def segment_to_event(seg: Segment) -> dict[str, Any]:
    return {
        "type": "segment",
        "track": seg.track,
        "text": seg.text,
        "start": seg.start_ts,
        "end": seg.end_ts,
    }


def summary_to_event(text: str) -> dict[str, Any]:
    return {"type": "summary", "text": text}


class PanelServer:
    def __init__(self, host: str = "127.0.0.1", port: int = 8765) -> None:
        self.host = host
        self.port = port
        self._clients: set[Any] = set()
        self._segments: list[dict[str, Any]] = []
        self._summary: str = ""
        self._loop: asyncio.AbstractEventLoop | None = None
        self._server: Any = None
        self._thread: threading.Thread | None = None

    # --- public, thread-safe push API (called from capture/summary threads) ---

    def push_segment(self, seg: Segment) -> None:
        event = segment_to_event(seg)
        self._segments.append(event)
        self._schedule(event)

    def push_summary(self, text: str) -> None:
        self._summary = text
        self._schedule(summary_to_event(text))

    def url(self) -> str:
        return f"http://{self.host}:{self.port}/"

    # --- lifecycle ---

    def start(self) -> None:
        import uvicorn

        app = self._build_app()
        config = uvicorn.Config(app, host=self.host, port=self.port, log_level="warning")
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=3)

    # --- internals ---

    def _schedule(self, event: dict[str, Any]) -> None:
        loop = self._loop
        if loop is None:
            return  # server not ready yet; new clients still get it via initial state
        loop.call_soon_threadsafe(lambda: asyncio.create_task(self._broadcast(event)))

    async def _broadcast(self, event: dict[str, Any]) -> None:
        dead = []
        for ws in list(self._clients):
            try:
                await ws.send_json(event)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._clients.discard(ws)

    def _build_app(self) -> "FastAPI":
        app = FastAPI()

        @app.on_event("startup")
        async def _capture_loop() -> None:
            self._loop = asyncio.get_running_loop()

        @app.get("/")
        async def index() -> FileResponse:
            return FileResponse(_WEB_DIR / "panel.html")

        @app.get("/panel.js")
        async def panel_js() -> FileResponse:
            return FileResponse(_WEB_DIR / "panel.js")

        @app.websocket("/ws")
        async def ws_endpoint(ws: WebSocket) -> None:
            await ws.accept()
            self._clients.add(ws)
            # send current state so a late-joining client is caught up
            await ws.send_json({"type": "state", "segments": self._segments, "summary": self._summary})
            try:
                while True:
                    await ws.receive_text()
            except WebSocketDisconnect:
                pass
            finally:
                self._clients.discard(ws)

        return app
