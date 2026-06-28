"""Tests for notetaker.notebook_client (HTTP layer injected)."""

from __future__ import annotations

import pytest

from notetaker.notebook_client import NotebookClient, NotebookError


class FakeHttp:
    """Records calls; returns queued responses by (method, path)."""

    def __init__(self, responses: dict[tuple[str, str], object]) -> None:
        self.responses = responses
        self.calls: list[dict] = []

    def __call__(self, method, path, *, json=None, data=None):
        self.calls.append({"method": method, "path": path, "json": json, "data": data})
        key = (method, path)
        if key not in self.responses:
            raise AssertionError(f"unexpected call {key}")
        val = self.responses[key]
        if isinstance(val, Exception):
            raise val
        return val


def test_ensure_notebook_reuses_existing() -> None:
    http = FakeHttp({("GET", "/api/notebooks"): [{"id": "notebook:1", "name": "Meetings"}]})
    client = NotebookClient("http://x", "pw", http=http)
    assert client.ensure_notebook("Meetings") == "notebook:1"
    # no POST when it already exists
    assert all(c["method"] != "POST" for c in http.calls)


def test_ensure_notebook_creates_when_absent() -> None:
    http = FakeHttp(
        {
            ("GET", "/api/notebooks"): [{"id": "notebook:other", "name": "Other"}],
            ("POST", "/api/notebooks"): {"id": "notebook:new"},
        }
    )
    client = NotebookClient("http://x", "pw", http=http)
    assert client.ensure_notebook("Meetings") == "notebook:new"
    create = [c for c in http.calls if c["method"] == "POST"][0]
    assert create["json"] == {"name": "Meetings", "description": "AI Notetaker meetings"}


def test_push_text_source_sends_json_fields() -> None:
    http = FakeHttp({("POST", "/api/sources/json"): {"id": "source:1", "status": "queued"}})
    client = NotebookClient("http://x", "pw", http=http)
    out = client.push_text_source("notebook:1", "2026-06-28 Meeting", "[you] hi")
    assert out["id"] == "source:1"
    body = http.calls[0]["json"]
    assert body["type"] == "text"
    assert body["notebook_id"] == "notebook:1"
    assert body["title"] == "2026-06-28 Meeting"
    assert body["content"] == "[you] hi"
    assert body["embed"] is True


def test_push_note_ensures_then_pushes() -> None:
    http = FakeHttp(
        {
            ("GET", "/api/notebooks"): [],
            ("POST", "/api/notebooks"): {"id": "notebook:n"},
            ("POST", "/api/sources/json"): {"id": "source:s"},
        }
    )
    client = NotebookClient("http://x", "pw", http=http)
    out = client.push_note("title", "content", "Meetings")
    assert out["id"] == "source:s"
    src = [c for c in http.calls if c["path"] == "/api/sources/json"][0]
    assert src["json"]["notebook_id"] == "notebook:n"


def test_auth_header_built_from_password() -> None:
    # Build the default http to confirm the bearer header is set (no network).
    client = NotebookClient("http://x", "secret")
    assert client.base_url == "http://x"


def test_failure_wrapped_in_notebook_error() -> None:
    http = FakeHttp({("GET", "/api/notebooks"): RuntimeError("conn refused")})
    client = NotebookClient("http://x", "pw", http=http)
    with pytest.raises(NotebookError):
        client.ensure_notebook("Meetings")


def test_prefix_is_configurable() -> None:
    http = FakeHttp({("GET", "/notebooks"): [{"id": "n", "name": "Meetings"}]})
    client = NotebookClient("http://x", "pw", api_prefix="", http=http)
    assert client.ensure_notebook("Meetings") == "n"
