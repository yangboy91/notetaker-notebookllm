"""Ask panel — a persistent local page for cross-meeting Q&A + search.

A lightweight FastAPI server (lazy-started from the menu bar) that serves a
single page and proxies to the locally-running open-notebook: instant semantic
search plus a DeepSeek-backed cited answer. Lets the user ask across all their
meetings without navigating the full open-notebook UI.

Handlers are sync `def` (FastAPI runs them in a threadpool) so the slow RAG call
never blocks the event loop. FastAPI types are imported at module level so the
`from __future__ import annotations` type-hint resolution works.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import FileResponse

from .config import Config
from .notebook_client import NotebookClient, NotebookError

_WEB_DIR = Path(__file__).parent / "web"


class AskServer:
    def __init__(self, config: Config) -> None:
        self.config = config
        self._server: Any = None
        self._thread: threading.Thread | None = None

    @property
    def host(self) -> str:
        return self.config.panel_host

    @property
    def port(self) -> int:
        return self.config.ask_port

    def url(self) -> str:
        return f"http://{self.host}:{self.port}/"

    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _client(self) -> NotebookClient:
        return NotebookClient(self.config.opennotebook_url, self.config.opennotebook_password)

    def start(self) -> None:
        if self.running():
            return
        import uvicorn

        app = self._build_app()
        self._server = uvicorn.Server(
            uvicorn.Config(app, host=self.host, port=self.port, log_level="warning")
        )
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=3)

    def _build_app(self) -> FastAPI:
        app = FastAPI()

        @app.get("/")
        def index() -> FileResponse:
            return FileResponse(_WEB_DIR / "ask.html")

        @app.get("/ask.js")
        def ask_js() -> FileResponse:
            return FileResponse(_WEB_DIR / "ask.js")

        @app.post("/search")
        def search(payload: dict) -> dict:
            query = (payload or {}).get("query", "").strip()
            if not query:
                return {"results": []}
            if not self.config.opennotebook_enabled:
                return {"error": "open-notebook is not enabled in config.toml."}
            try:
                limit = int((payload or {}).get("limit", 6))
                return {"results": self._client().search(query, limit=limit)}
            except NotebookError as exc:
                return {"error": str(exc)}

        @app.post("/ask")
        def ask(payload: dict) -> dict:
            question = (payload or {}).get("question", "").strip()
            if not question:
                return {"error": "empty question"}
            if not self.config.opennotebook_enabled:
                return {"error": "open-notebook is not enabled in config.toml."}
            try:
                return self._client().ask(question)
            except NotebookError as exc:
                return {"error": str(exc)}

        return app
