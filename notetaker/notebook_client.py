"""open-notebook REST client (U5).

Thin client that resolves-or-creates a target notebook and pushes a meeting's
notes as a ``text`` source for embedding + retrieval. Talks only to a locally
self-hosted open-notebook instance over its REST API.

Contract (confirmed against the live OpenAPI at /openapi.json):
- ``GET  /api/notebooks`` → list of {id, name, ...}
- ``POST /api/notebooks`` (JSON {name, description}) → {id, ...}
- ``POST /api/sources/json`` (JSON {type:"text", notebook_id, title, content, embed:bool})
- auth: ``Authorization: Bearer <OPEN_NOTEBOOK_PASSWORD>``

The HTTP layer is injectable so the logic is tested without a running server.
"""

from __future__ import annotations

from typing import Any, Callable

# request(method, path, *, json=None, data=None) -> parsed JSON (dict | list)
HttpFn = Callable[..., Any]


class NotebookError(Exception):
    """Raised when an open-notebook API call fails."""


def _default_http(base_url: str, headers: dict[str, str]) -> HttpFn:
    import httpx

    def call(method: str, path: str, *, json: Any = None, data: Any = None) -> Any:
        resp = httpx.request(
            method,
            base_url + path,
            headers=headers,
            json=json,
            data=data,
            timeout=30.0,
            follow_redirects=True,
        )
        resp.raise_for_status()
        return resp.json()

    return call


class NotebookClient:
    def __init__(
        self,
        base_url: str,
        password: str = "",
        *,
        api_prefix: str = "/api",
        http: HttpFn | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._prefix = api_prefix.rstrip("/")
        headers = {"Authorization": f"Bearer {password}"} if password else {}
        self._http = http or _default_http(self.base_url, headers)

    def _path(self, p: str) -> str:
        return f"{self._prefix}{p}"

    def ensure_notebook(self, name: str) -> str:
        """Return the id of the notebook named ``name``, creating it if absent."""
        try:
            notebooks = self._http("GET", self._path("/notebooks"))
            for nb in notebooks or []:
                if nb.get("name") == name:
                    return nb["id"]
            created = self._http(
                "POST",
                self._path("/notebooks"),
                json={"name": name, "description": "AI Notetaker meetings"},
            )
            return created["id"]
        except NotebookError:
            raise
        except Exception as exc:
            raise NotebookError(f"ensure_notebook failed: {exc}") from exc

    def push_text_source(
        self, notebook_id: str, title: str, content: str, *, embed: bool = True
    ) -> dict[str, Any]:
        """Push raw text as a source into a notebook (JSON endpoint)."""
        try:
            return self._http(
                "POST",
                self._path("/sources/json"),
                json={
                    "type": "text",
                    "notebook_id": notebook_id,
                    "title": title,
                    "content": content,
                    "embed": embed,
                },
            )
        except Exception as exc:
            raise NotebookError(f"push_text_source failed: {exc}") from exc

    def push_note(self, title: str, content: str, notebook_name: str) -> dict[str, Any]:
        """Convenience: ensure the notebook, then push the note text."""
        notebook_id = self.ensure_notebook(notebook_name)
        return self.push_text_source(notebook_id, title, content)

    # --- knowledge queries (used by the Ask panel) ---

    def default_chat_model(self) -> str:
        """Return the configured default chat model id (raises if unset)."""
        try:
            data = self._http("GET", self._path("/models/defaults"))
        except Exception as exc:
            raise NotebookError(f"could not read model defaults: {exc}") from exc
        model = (data or {}).get("default_chat_model")
        if not model:
            raise NotebookError(
                "No default chat model is configured in open-notebook."
            )
        return model

    def search(self, query: str, *, limit: int = 5) -> list[dict[str, Any]]:
        """Semantic (vector) search across sources; returns the results list."""
        try:
            data = self._http(
                "POST",
                self._path("/search"),
                json={"query": query, "type": "vector", "limit": limit},
            )
            return (data or {}).get("results", [])
        except Exception as exc:
            raise NotebookError(f"search failed: {exc}") from exc

    def ask(self, question: str) -> dict[str, Any]:
        """Cross-source RAG question; returns {answer, question}."""
        model = self.default_chat_model()
        try:
            return self._http(
                "POST",
                self._path("/search/ask/simple"),
                json={
                    "question": question,
                    "strategy_model": model,
                    "answer_model": model,
                    "final_answer_model": model,
                },
            )
        except NotebookError:
            raise
        except Exception as exc:
            raise NotebookError(f"ask failed: {exc}") from exc
