---
title: "feat: Finish the notetaker — hardening, live experience, and open-notebook knowledge layer"
date: 2026-06-28
type: feat
depth: deep
status: ready
origin: docs/plans/2026-06-27-001-feat-ai-meeting-notetaker-plan.md
---

# feat: Finish the notetaker — hardening, live experience, and open-notebook knowledge layer

## Summary

Take the notetaker from "working thin loop" to a **finished, daily-trustworthy product that also has NotebookLM-style abilities**, against four standing requirements: **便宜 / 准确 / 丝滑 / 快** (cheap / accurate / smooth / fast).

Four arcs, in order:
1. **Harden** the capture path so it can't silently fail in a real meeting (preflight self-check + visible status).
2. **Restore the live experience** — an in-meeting panel showing the running transcript and a periodically-updated summary.
3. **Improve accuracy** with a user-editable term/name correction mechanism (hotword-style).
4. **Add the knowledge layer** — run **open-notebook locally (Docker)** and auto-feed every finished meeting into it via its **REST API**, then use open-notebook's own web UI for cross-meeting chat / search / audio overviews.

**Integration stance (answers the core question):** open-notebook is self-hosted — it has no remote SaaS API. We run its official Docker images as a separate background service and our notetaker talks to that instance's REST API at `127.0.0.1:5055`. We do **not** fork or import open-notebook's code. (See KTD4.)

---

## Problem Frame

The notetaker already captures, transcribes (local int8 Paraformer + punctuation), summarizes (DeepSeek), and saves notes, launched one-click from the menu bar. What remains to call it "done":

- It can **silently fail** — if system output isn't the Multi-Output Device, only the user's mic is captured and they discover the useless notes only after the meeting.
- The original **real-time experience** (watch transcript + notes during the call) was deferred in the thin loop.
- **Accuracy** on names/jargon has no correction path.
- The **NotebookLM-style value** — "ask across all my meetings", semantic search, audio overviews — doesn't exist yet; that capability lives in open-notebook and needs wiring.

This plan finishes all four, keeping the committed local-Paraformer + DeepSeek architecture and the privacy posture (audio never leaves the Mac; only text leaves).

---

## Requirements

- **R1** — Starting a meeting surfaces a clear warning when capture won't work (no Multi-Output system output, missing mic permission, bad/absent DeepSeek key) instead of failing silently.
- **R2** — During a meeting the user can see a live transcript (you/others) and a running summary that updates periodically.
- **R3** — The user can maintain a term/name correction list that improves transcript accuracy without retraining.
- **R4** — open-notebook runs locally and is reachable; its chat uses DeepSeek and its embeddings run locally (¥0, private, bilingual).
- **R5** — Every finished meeting is pushed into open-notebook as a source automatically, and existing saved notes can be backfilled.
- **R6** — From open-notebook's web UI the user can ask cross-meeting questions with citations, search semantically, and generate audio overviews.
- **R7** — Recurring cost stays near zero; audio never leaves the Mac; only transcript text reaches DeepSeek and the local open-notebook.
- **R8** — Everything stays operable from the menu bar / one-click launch; no terminal needed for normal use.

**Success = the four standing bars:** 便宜 (local ASR + local embeddings + DeepSeek-only-for-text), 准确 (punctuation + correction list + multilingual retrieval + cited answers), 丝滑 (no silent fails + live panel + auto-push + open-notebook's polished UI), 快 (sub-second local ASR, fast local embeddings).

---

## Key Technical Decisions

### KTD1 — Preflight self-check on Start, not silent failure
Before capture starts, validate: a Multi-Output-style device is the current system output (so meeting audio reaches BlackHole), BlackHole input device present, mic permission granted, DeepSeek key valid-looking, ASR model present. Block Start with a specific, actionable message on any failure; show a non-blocking warning for "soft" issues.
**Rationale:** Directly kills the highest-impact failure mode (R1, 丝滑). The "only `[you]` captured" problem is invisible until too late; catching it at Start is the single biggest reliability win.

### KTD2 — Live panel as a local web page (FastAPI + WebSocket), menu opens it
Serve a `127.0.0.1` page; push partial/final segments and the running summary over a WebSocket; a menu item opens it in the browser.
**Rationale:** A menu bar can't render a scrolling, auto-updating transcript; a local web page can, and is easy to style (R2, 丝滑). Localhost-only keeps it private. This is the live experience deferred from the thin loop.

### KTD3 — Accuracy via a user-editable post-ASR correction list (hotword-style)
Maintain a simple `wrong → right` correction map (plus a names/terms list) applied to finalized segments before display/summary. Curating the list is feedback-driven by the user.
**Rationale:** Reliable and immediate for names/jargon (R3, 准确), with no model retraining. sherpa-onnx's Paraformer homophone-replacer (`hr_*`) params are an alternative to explore at execution time, but a post-ASR dictionary is the dependable baseline and is the part the user can improve from real use.

### KTD4 — open-notebook self-hosted via Docker, integrated over its REST API (not forked)
Run open-notebook's official images with `docker compose` as a separate background service (web UI `8502`, REST API `5055`, SurrealDB underneath). The notetaker talks only to its REST API; we never import or modify its code.
**Rationale:** open-notebook has no remote API — the API exists only when self-hosted. Loose coupling over REST means independent upgrades, its web UI for free, and no two-codebase entanglement (R4, R6, 丝滑). Forking/embedding would drag in SurrealDB + FastAPI + Next.js + Esperanto as a maintenance burden. (See Alternatives.)

### KTD5 — open-notebook model config: DeepSeek chat + local embeddings
Configure open-notebook's default chat model = DeepSeek (it's a first-class provider), and its embedding model = a **local multilingual** model via Ollama (e.g. `bge-m3`; `nomic-embed-text` is the lighter English-leaning fallback).
**Rationale:** Cheap (DeepSeek text only) and private/accurate retrieval for zh/en (local multilingual embeddings, ¥0) — R4, R7, 便宜+准确. open-notebook requires a separate embedding model for RAG; choosing a multilingual one matters for Chinese meetings.

### KTD6 — Auto-push on Stop, with manual backfill
On meeting end, after the notes file is written, push it as a `text` source into a designated open-notebook notebook via REST. Provide a one-shot backfill for previously saved notes and a menu item to re-sync.
**Rationale:** Zero-friction knowledge capture (R5, 丝滑); the saved markdown is already the right artifact, so push is a thin client. Failure to push never blocks saving the local note.

---

## High-Level Technical Design

### System shape

```mermaid
flowchart LR
    subgraph Mac["Your Mac (all local)"]
        subgraph NT["AI Notetaker (menu bar)"]
            PRE[Preflight check]
            CAP[capture you/others]
            ASR[Paraformer int8 + punct + corrections]
            SUM[DeepSeek summary]
            PANEL[Live panel 127.0.0.1]
            PUSH[notebook push client]
        end
        subgraph ON["open-notebook (Docker)"]
            API[REST API :5055]
            WEB[Web UI :8502]
            DB[(SurrealDB)]
            EMB[local embeddings via Ollama]
        end
        FILE[(~/meeting-notes/*.md)]
    end
    DS[(DeepSeek — text only)]

    PRE --> CAP --> ASR --> SUM
    ASR --> PANEL
    SUM --> PANEL
    SUM --> FILE
    SUM --> DS
    FILE --> PUSH -->|POST source| API
    API --> DB
    API --> EMB
    WEB -->|chat / search / audio| DB
    WEB --> DS
```

### Meeting → knowledge sequence

```mermaid
sequenceDiagram
    participant U as User
    participant NT as Notetaker
    participant ON as open-notebook API
    participant W as open-notebook Web UI

    U->>NT: Stop meeting
    NT->>NT: summarize + save ~/meeting-notes/x.md
    NT->>ON: POST /api/sources (text = notes, embed=true)
    ON-->>NT: 200 (source created, embedding queued)
    Note over U,W: later
    U->>W: "上个月关于定价我们定了什么?"
    W-->>U: cited answer across all meetings
```

---

## Output Structure

```
ai-notetaker/
├── notetaker/
│   ├── preflight.py          # U1 — Start-time capture self-check
│   ├── server.py             # U2 — FastAPI + WebSocket live panel
│   ├── web/                  # U2 — panel.html / panel.js
│   ├── corrections.py        # U3 — user-editable term/name correction
│   ├── notebook_client.py    # U5 — open-notebook REST client
│   └── (existing: app/session/asr/audio/summarizer/persistence/config)
├── corrections.example.toml  # U3 — sample correction list
├── integrations/open-notebook/
│   ├── docker-compose.yml     # U4 — pinned open-notebook + SurrealDB (+ Ollama)
│   └── README.md              # U4 — setup + model-config runbook
└── docs/plans/…
```

---

## Implementation Units

### Phase 1 — Make it trustworthy & live

### U1. Preflight self-check on Start
**Goal:** Block or warn on Start when capture won't actually work, with a specific fix message.
**Requirements:** R1, R8.
**Dependencies:** none (builds on existing `notetaker/audio.py`, `config.py`).
**Files:** `notetaker/preflight.py`, `notetaker/app.py` (call before session start), `tests/test_preflight.py`.
**Approach:** A `preflight(config)` returns a list of issues, each with severity (block/warn) and an actionable message. Checks: BlackHole input device present; current default **output** is a multi-output/aggregate device that includes BlackHole (best-effort detection via device query — if undetectable, warn rather than block); mic permission (attempt a short input probe); DeepSeek key non-placeholder; ASR model dir present. `app.py` runs it on "Start", shows blockers as a notification and aborts, shows warns but proceeds.
**Patterns to follow:** `notetaker/audio.py` device querying; existing notification calls in `app.py`.
**Test scenarios:**
- Missing BlackHole input → a block-severity issue naming BlackHole + README.
- Placeholder/empty DeepSeek key → block issue naming the key.
- Missing ASR model dir → block issue naming the download script.
- All good (mocked device list with BlackHole + a multi-output default) → empty issue list, Start proceeds.
- Output device not multi-output → warn (not block), with the "you'll only capture yourself" message.
**Verification:** Starting with system output set to plain speakers shows the warning; with it set to Multi-Output, no warning.

### U2. Live transcript panel + running summary
**Goal:** During a meeting, a local web panel shows the live two-track transcript and a periodically-updated summary.
**Requirements:** R2.
**Dependencies:** U-existing session/transcript; reuses summarizer.
**Files:** `notetaker/server.py`, `notetaker/web/panel.html`, `notetaker/web/panel.js`, `notetaker/session.py` (emit segments to server + drive periodic summary), `tests/test_server.py`.
**Approach:** FastAPI app on `127.0.0.1` with a WebSocket that broadcasts finalized segments (track-colored) and summary updates. The session, in addition to printing, pushes each finalized segment to the server's broadcaster and, on a debounced timer (every ~40s or N segments), calls the existing DeepSeek summarizer over the accumulated transcript and broadcasts the result. A menu item "Show panel" opens the URL. Bind localhost only.
**Patterns to follow:** the v1 plan's U4/U5 design; existing `summarizer.summarize`.
**Test scenarios:**
- WS contract: a finalized segment serializes with track/text/timestamps; client appends a colored line.
- Debounce: summary call fires only after the interval or N new segments, not per segment.
- Summary failure (mocked) does not break the WS stream; last good summary stays shown.
- Server binds `127.0.0.1`, not `0.0.0.0`.
**Verification:** Opening the panel during a session shows live scrolling transcript and a summary that refreshes on the interval.

### U3. Term/name correction mechanism
**Goal:** A user-editable correction list that fixes recurring mis-transcriptions (names, jargon) in finalized text.
**Requirements:** R3.
**Dependencies:** U-existing `asr.py`.
**Files:** `notetaker/corrections.py`, `corrections.example.toml`, `notetaker/asr.py` (apply after punctuation), `notetaker/config.py` (path to corrections file), `tests/test_corrections.py`.
**Approach:** Load a list of `wrong → right` mappings (and a plain names/terms list usable for future biasing) from a user file. Apply as whole-word/substring replacement to finalized segment text after punctuation. Empty/missing file = no-op. Reloadable without restart is a nice-to-have, not required.
**Execution note:** Explore sherpa-onnx Paraformer `hr_*` (homophone replacer) params as an in-engine alternative; if it doesn't fit cleanly, the post-ASR map is the shipped baseline.
**Test scenarios:**
- A mapping `"深度求索" → "DeepSeek"` rewrites finalized text containing it.
- Case/substring rules behave as specified (define and test the exact matching rule).
- Missing corrections file → text unchanged, no error.
- Ordering: corrections apply after punctuation, before storage/summary.
**Verification:** Adding a correction and re-running on a sample transcript yields the corrected text.

### Phase 2 — Stand up the knowledge layer

### U4. open-notebook local deployment + model config
**Goal:** A reproducible local open-notebook (Docker) with DeepSeek chat + local embeddings, reachable at `127.0.0.1:5055/8502`.
**Requirements:** R4, R7.
**Dependencies:** Docker installed (prerequisite, documented).
**Files:** `integrations/open-notebook/docker-compose.yml`, `integrations/open-notebook/README.md`.
**Approach:** Pin a `docker-compose.yml` (open-notebook + SurrealDB, optionally Ollama) from open-notebook's official quick-start, with `OPEN_NOTEBOOK_PASSWORD` and `OPEN_NOTEBOOK_ENCRYPTION_KEY` set locally (gitignored secrets, example provided). Runbook covers: `docker compose up -d`; in Settings → API Keys add DeepSeek; Settings → Defaults set chat = DeepSeek and embedding = local (`bge-m3` via Ollama, `nomic-embed-text` fallback). This unit is configuration + runbook, not application code.
**Patterns to follow:** open-notebook official docker-compose and ai-providers docs.
**Test scenarios:** `Test expectation: none — deployment/config unit.` Verification is operational (below).
**Verification:** `docker compose up -d` brings the stack up; the web UI loads at `127.0.0.1:8502`; a manual test source embeds and is searchable; `127.0.0.1:5055/docs` (Swagger) responds.

### Phase 3 — Wire them together

### U5. open-notebook REST client in the notetaker
**Goal:** A thin client that ensures a target notebook exists and pushes a meeting's notes as a `text` source with embedding.
**Requirements:** R5, R7.
**Dependencies:** U4 (a running instance to talk to).
**Files:** `notetaker/notebook_client.py`, `notetaker/config.py` (open-notebook URL, password, notebook name), `tests/test_notebook_client.py`.
**Approach:** Using `httpx` with `Authorization: Bearer <OPEN_NOTEBOOK_PASSWORD>`: resolve-or-create the target notebook (`GET/POST /api/notebooks`), then `POST` the notes markdown as a text source (`notebook_id`, type `text`, content, `embed=true`, a title from the meeting timestamp). Inject the HTTP layer for testability. All endpoints/payload shapes confirmed against the running instance's Swagger at execution time.
**Patterns to follow:** `notetaker/summarizer.py` (injectable poster, `SummaryError`-style wrapping).
**Test scenarios:**
- Resolve-or-create: when the notebook exists (stubbed list), no create call; when absent, a create call then source push.
- Source push payload carries notebook_id, type `text`, the notes content, and embed flag.
- Auth header carries the bearer token.
- Network/5xx failure (stubbed) raises a typed error the caller can swallow — never crashes.
**Verification:** Against a live local instance, a pushed note appears as a source in the web UI and becomes searchable.

### U6. Auto-push on meeting end + backfill + menu
**Goal:** Every finished meeting auto-pushes to open-notebook; existing notes can be backfilled; a menu item re-syncs.
**Requirements:** R5, R8.
**Dependencies:** U5.
**Files:** `notetaker/session.py` (push after save), `notetaker/app.py` (menu item "Sync to notebook" + backfill), `scripts/backfill_notebook.py`, `tests/test_backfill.py`.
**Approach:** After `save_notes`, call the U5 client; push failure logs + notifies but never blocks the saved file (R7/R9 spirit). `backfill_notebook.py` iterates `~/meeting-notes/*.md` and pushes any not yet sent (track sent state via a small local marker/index). Menu item triggers a sync of unsent notes.
**Patterns to follow:** `notetaker/session.py` finalize flow; existing menu wiring.
**Test scenarios:**
- After a (stubbed) successful save, the push client is called once with that note.
- Push failure: the local note still exists; a failure notification is shown; meeting flow completes.
- Backfill: given 3 note files with 1 already sent, only 2 are pushed (idempotent via the sent-marker).
**Verification:** Finishing a real meeting makes it appear in open-notebook within seconds; running backfill imports historical notes once.

### Phase 4 — Finish & verify

### U7. End-to-end verification + runbook
**Goal:** Prove the whole loop and document daily operation.
**Requirements:** R6, R8.
**Dependencies:** U1–U6.
**Files:** `README.md` (update), `integrations/open-notebook/README.md` (cross-link), `docs/` runbook section.
**Approach:** Document and walk the full path: launch app → preflight → meeting with live panel → notes saved + auto-pushed → in open-notebook, ask a cross-meeting question (cited), search, and generate an audio overview. Capture the one-time setup order (Docker up → model config → first run) and the daily flow (just click the menu-bar app; open-notebook stays running).
**Test scenarios:** `Test expectation: none — verification/docs unit` (the behavior it verifies is covered by U1–U6 tests).
**Verification:** A fresh run-through following only the runbook reaches a cited cross-meeting answer and an audio overview.

---

## Scope Boundaries

**In scope:** preflight reliability, live panel + running summary, post-ASR correction mechanism, local open-notebook deployment + model config, auto-push integration + backfill, end-to-end runbook.

### Deferred to Follow-Up Work
- **Curating the actual correction word-list** — the *mechanism* ships (U3); the specific names/terms come from the user's real-meeting feedback.
- **Latency/chunk tuning and int8-vs-fp32 trade-off measurement** — feedback-driven; current settings are adequate.
- **Calendar-based meeting titles** and **inline zh↔en translation pane**.
- **Tuning open-notebook's podcast/audio voices and transformation prompts** — use defaults first.

### Non-goals
- **Rebuilding NotebookLM features inside the menu-bar app** — chat/search/audio live in open-notebook's web UI.
- **Forking or importing open-notebook's code** — it runs as a separate Docker service over REST (KTD4).
- **Multi-user / cloud-hosted / mobile** — single-Mac personal tool.

---

## Risks & Mitigations

- **Silent capture still possible if output-device detection is unreliable (medium).** Detecting "is the current output a multi-output that includes BlackHole" is heuristic. *Mitigation:* when undetectable, U1 warns rather than false-blocks, and the panel (U2) lets the user see within seconds whether `[others]` is flowing.
- **open-notebook API shape drift (medium).** Exact endpoint/payload names are confirmed at execution time via the instance's Swagger, and the client is pinned against a specific image tag (U4). *Mitigation:* pin the Docker image tag; U5 isolates all API specifics in one client module.
- **Embedding model memory on the Mac (low–medium).** A local multilingual embedder + Docker + the ASR model all run on one machine. *Mitigation:* `bge-m3` is modest; `nomic-embed-text` (~270MB) is the lighter fallback; open-notebook can run only while needed.
- **Two services to keep running (low).** open-notebook (Docker) must be up for push to succeed. *Mitigation:* push failure never blocks the local note; backfill re-syncs anything missed.
- **Confidential text reaches DeepSeek and local open-notebook (low).** Audio stays local; transcript text goes to DeepSeek and the local DB. *Mitigation:* documented; pointing open-notebook's chat at a local Hermes (deferred) removes the last text egress.

---

## Alternatives Considered

- **Fork / embed open-notebook as a library** (the user's explicit question). Rejected: it would pull SurrealDB + FastAPI + Next.js + Esperanto into this project and couple two large codebases, killing the low-maintenance, independent-upgrade benefit. Running its Docker images and talking REST gives the same features with none of the entanglement (KTD4).
- **Skip open-notebook, build RAG ourselves** (embeddings + vector store + chat in the menu-bar app). Rejected: months of work to reproduce what open-notebook already does, and worse on the four bars.
- **Use a hosted NotebookLM / cloud RAG service.** Rejected: contradicts 便宜 + privacy (meeting text to a third party); open-notebook self-hosted keeps it local and free.
- **Cloud embeddings for open-notebook.** Rejected as default: local multilingual embeddings are ¥0 and private; cloud embeddings add cost and egress for no accuracy need.

---

## Sources & Research

- open-notebook REST API reference — https://github.com/lfnovo/open-notebook/blob/main/docs/7-DEVELOPMENT/api-reference.md
- open-notebook Docker Compose install — https://github.com/lfnovo/open-notebook/blob/main/docs/1-INSTALLATION/docker-compose.md
- open-notebook AI providers / model config (DeepSeek, Ollama embeddings) — https://github.com/lfnovo/open-notebook/blob/main/docs/5-CONFIGURATION/ai-providers.md
- open-notebook repo — https://github.com/lfnovo/open-notebook
- Local embedding model note (nomic-embed-text / multilingual) — open-notebook docs + Ollama model library
