# open-notebook knowledge layer

Runs [open-notebook](https://github.com/lfnovo/open-notebook) (a self-hosted NotebookLM) locally as
a separate service. The notetaker pushes each meeting's notes into it over REST; you use
open-notebook's own web UI for cross-meeting chat, search, and audio overviews.

**We do not fork or import open-notebook** — we run its official Docker images and talk to its REST
API. (See the plan's KTD4.)

## Prerequisites

- **Docker Desktop** for macOS (`https://www.docker.com/products/docker-desktop/`). Not yet
  installed at time of writing — install it first.
- For local embeddings: **Ollama** (`brew install ollama` or the native app), used for ¥0, private,
  bilingual vector search.

## Bring it up

```bash
cd integrations/open-notebook
cp .env.example .env          # then edit: set a real encryption key + password
docker compose up -d
```

- Web UI → http://127.0.0.1:8502
- REST API → http://127.0.0.1:5055 (interactive docs at http://127.0.0.1:5055/docs)

## Configure models (cheap + accurate + private)

In the web UI:

1. **Settings → API Keys → Add Credential → DeepSeek**, paste your DeepSeek key, test the
   connection. (Same key as the notetaker; chat is cheap.)
2. **Local embeddings via Ollama** — pull a multilingual model so Chinese retrieval is accurate:
   ```bash
   ollama pull bge-m3            # multilingual, recommended
   # or, lighter / English-leaning:  ollama pull nomic-embed-text
   ```
   Add an **Ollama** credential pointing at your local Ollama, or use the official
   `examples/docker-compose-ollama.yml` to run Ollama in the same stack.
3. **Settings → Defaults**: set **chat model = DeepSeek** and **embedding model = bge-m3 (Ollama)**.

## Verify

- Web UI loads at :8502 and Swagger responds at :5055/docs.
- Create a notebook, paste a test source — it embeds and becomes searchable.
- Ask a question in chat and get a cited answer.

## How the notetaker connects (next: U5/U6)

The notetaker reads `open-notebook` connection settings from its `config.toml` (URL, password,
target notebook) and, after each meeting, pushes the saved notes as a `text` source via the REST
API. That client is built against this running instance's live API. Keep this stack running while
you use the notetaker.
