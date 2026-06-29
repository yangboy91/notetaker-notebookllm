"""Tests for the Ask panel server (real HTTP, open-notebook client stubbed)."""

from __future__ import annotations

import time

import httpx

from notetaker.ask_server import AskServer
from notetaker.config import Config
from notetaker.notebook_client import NotebookError


class FakeClient:
    def ask(self, question):
        return {"answer": f"answer to {question}", "question": question}

    def search(self, query, *, limit=6):
        return [{"id": "source:1", "title": "M", "similarity": 0.7, "matches": [query]}]


def _server(tmp_path, enabled=True, client=None):
    cfg = Config(deepseek_api_key="sk-test", opennotebook_enabled=enabled, ask_port=8821, save_dir=tmp_path)
    srv = AskServer(cfg)
    if client is not None:
        srv._client = lambda: client  # type: ignore[assignment]
    return srv


def test_ask_and_search_served_live(tmp_path) -> None:
    srv = _server(tmp_path, client=FakeClient())
    srv.start()
    try:
        for _ in range(50):
            try:
                if httpx.get("http://127.0.0.1:8821/").status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.1)
        # page serves
        assert "Ask my meetings" in httpx.get("http://127.0.0.1:8821/").text
        # search
        r = httpx.post("http://127.0.0.1:8821/search", json={"query": "定价"}, timeout=10).json()
        assert r["results"][0]["id"] == "source:1"
        # ask
        a = httpx.post("http://127.0.0.1:8821/ask", json={"question": "定价?"}, timeout=10).json()
        assert a["answer"] == "answer to 定价?"
    finally:
        srv.stop()


def test_disabled_returns_error(tmp_path) -> None:
    srv = _server(tmp_path, enabled=False)
    srv.config.ask_port = 8822
    srv.start()
    try:
        for _ in range(50):
            try:
                if httpx.get("http://127.0.0.1:8822/").status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.1)
        a = httpx.post("http://127.0.0.1:8822/ask", json={"question": "x"}, timeout=10).json()
        assert "error" in a and "not enabled" in a["error"]
    finally:
        srv.stop()


def test_client_error_surfaces_as_error_field(tmp_path) -> None:
    class Boom:
        def ask(self, q):
            raise NotebookError("down")

        def search(self, q, *, limit=6):
            raise NotebookError("down")

    srv = _server(tmp_path, client=Boom())
    srv.config.ask_port = 8823
    srv.start()
    try:
        for _ in range(50):
            try:
                if httpx.get("http://127.0.0.1:8823/").status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.1)
        a = httpx.post("http://127.0.0.1:8823/ask", json={"question": "x"}, timeout=10).json()
        assert a["error"] == "down"
    finally:
        srv.stop()
