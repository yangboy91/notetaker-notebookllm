---
title: "feat: Local-first bilingual AI meeting notetaker (macOS menu-bar)"
date: 2026-06-27
type: feat
depth: deep
status: ready
origin: none (direct planning from user request)
---

# feat: Local-first bilingual AI meeting notetaker (macOS menu-bar)

## Summary

A macOS menu-bar app that listens to your online meetings in the background and produces **live, bilingual (中文/English) notes**. When you start a session, it captures two audio tracks — your microphone ("you") and the meeting's system audio ("others") — transcribes them **on-device in real time**, shows a live scrolling transcript, and maintains a **running summary + action items** that updates during the call. On stop, it writes a polished transcript + notes markdown file.

It works identically across **Google Meet, Zoom, and 腾讯会议** because it taps *system audio* rather than integrating any meeting platform's API — there is no bot joining the call.

**The model stack (the core question in the request):**
- **ASR (speech → text):** `sherpa-onnx` streaming **Paraformer bilingual zh-en** — one model handles both languages and code-switching, runs real-time on Apple Silicon, **¥0 per minute**, audio never leaves the Mac.
- **LLM (summary/notes):** **DeepSeek V4 Flash** for the live running summary, optionally **V4 Pro** for the final polished notes — cheap, strong in both languages, 1M-token context fits a whole meeting.
- Only **text** (the transcript) ever leaves the machine; **audio stays local**.

---

## Problem Frame

The user runs frequent online meetings across Google Meet, Zoom, and 腾讯会议 and wants automatic note-taking that:
1. Runs in the background and listens to the meeting without manual transcription.
2. Understands **both Chinese and English very well**, including code-switching within a sentence.
3. Produces useful notes (summary, decisions, action items) in **real time** during the call.
4. Is **cost-conscious** — the user specifically flagged that streaming meeting audio to the cloud could get expensive, and meeting audio can be confidential.

The user already runs a personal voice-input app on **Paraformer (ASR) + DeepSeek (LLM) + a Python menu-bar app**, so this notetaker should reuse that proven, familiar stack and the same comfort zone (Python on macOS).

---

## Requirements

Traceable requirements this plan must satisfy:

- **R1** — Capture meeting audio in the background across Google Meet, Zoom, and 腾讯会议 without per-platform integration.
- **R2** — Separate "you" (mic) from "others" (system audio) as two clean tracks for speaker attribution at the you-vs-others level.
- **R3** — Transcribe **on-device in real time** with strong zh/en + code-switching accuracy and sub-second-ish latency.
- **R4** — Display a **live** transcript during the meeting, color-coded by track.
- **R5** — Maintain a **live running summary + action items** that updates during the call, via DeepSeek.
- **R6** — On meeting end, produce a polished final transcript + notes file saved locally.
- **R7** — Keep recurring cost near zero and keep **audio on-device**; only text may go to the cloud LLM.
- **R8** — Be operable from a **menu-bar app** with simple Start/Stop and a status indicator, consistent with the user's existing tooling.
- **R9** — Degrade gracefully when the network or the LLM is unavailable — the transcript must always be captured and saved.

---

## Key Technical Decisions

### KTD1 — On-device streaming ASR via sherpa-onnx bilingual Paraformer
Use the `sherpa-onnx-streaming-paraformer-bilingual-zh-en` model through the `sherpa-onnx` Python `OnlineRecognizer`. One model covers Chinese + English + code-switching, runs real-time on Apple Silicon CPU, and has built-in VAD/endpoint detection.
**Rationale:** Satisfies R3 and R7 simultaneously — ¥0/minute, fully local, no language-switch logic, and it is the same Paraformer family the user already trusts. Cloud streaming ASR (rejected) would cost ~¥5/hr for two tracks and send confidential audio off-machine. (See Alternatives.)

### KTD2 — Audio capture via BlackHole loopback (not ScreenCaptureKit)
Capture **mic** via the normal input device and **system audio** via the free **BlackHole 2ch** virtual driver, routed through a macOS **Multi-Output Device** so the user still hears the meeting. Python reads both as standard input streams via `sounddevice`, giving two independent 16 kHz mono tracks.
**Rationale:** From Python, ScreenCaptureKit via PyObjC is unreliable on macOS 15 (`SCStreamErrorDomain -3805`, missing callbacks). BlackHole is the dependable Python path and cleanly yields the you-vs-others split (R2). This reverses the initial ScreenCaptureKit lean once Python is fixed as the language. The cost is a **one-time audio-device setup** (mitigated in U2). (See Risks.)

### KTD3 — DeepSeek V4 Flash for live summary, optional V4 Pro for final notes
Run incremental running summaries with **V4 Flash** ($0.14/M input, context caching, 1M context). Optionally regenerate the final notes once with **V4 Pro** for polish.
**Rationale:** Whole-meeting transcripts fit in one context; per-meeting LLM cost is pennies (R7). Flash is explicitly suited to summarization; caching the system prompt cuts repeated-call cost. Strong in both zh and en.

### KTD4 — Python menu-bar app (rumps) + local FastAPI/WebSocket panel for the live view
The menu-bar app (`rumps`) owns lifecycle (Start/Stop/status). Live transcript + summary render in a **local web panel** served by FastAPI over a WebSocket, opened in the browser from the menu.
**Rationale:** Reuses the user's existing menu-bar pattern (R8) while solving the fact that a menu bar can't render a long scrolling, auto-updating transcript. A local web panel handles live two-color transcript + summary cleanly and is easy to style. Nothing is exposed beyond `127.0.0.1`.

### KTD5 — Incremental, debounced summarization
Update the running summary every N seconds (default ~30–45s) or every M finalized segments, over the accumulated transcript — not per utterance.
**Rationale:** Balances summary freshness against API call volume and cost (R5, R7). Avoids thrash on rapid back-and-forth speech.

### KTD6 — Punctuation/readability pass on finalized segments
Apply the `sherpa-onnx` `ct-punc` punctuation model to finalized segments before display/summary.
**Rationale:** Streaming Paraformer output is sparse on punctuation; readable transcript improves both the live view (R4) and summary quality (R5). Local, ¥0.

---

## High-Level Technical Design

### Component / data-flow

```mermaid
flowchart LR
    subgraph Capture["Audio Capture (local)"]
        MIC[Mic input<br/>= you] 
        BH[BlackHole loopback<br/>= others/system audio]
    end
    subgraph ASR["Streaming ASR (local, sherpa-onnx)"]
        R1[OnlineRecognizer:<br/>you-track]
        R2[OnlineRecognizer:<br/>others-track]
        PUNC[ct-punc<br/>punctuation]
    end
    STORE[(Transcript store<br/>segments + tracks + ts)]
    subgraph UI["Live Panel (FastAPI + WebSocket, 127.0.0.1)"]
        WS[WebSocket push]
        WEB[Browser panel:<br/>two-color transcript + summary]
    end
    SUMM[Summarizer loop<br/>debounced]
    DS[(DeepSeek V4<br/>cloud — TEXT only)]
    FILE[(Saved notes .md<br/>~/meeting-notes)]
    MENU[Menu-bar app rumps<br/>Start/Stop/status]

    MIC --> R1 --> PUNC --> STORE
    BH --> R2 --> PUNC
    STORE --> WS --> WEB
    STORE --> SUMM --> DS --> WS
    MENU -.controls.-> Capture
    MENU -.controls.-> SUMM
    STORE -->|on stop| FILE
    SUMM -->|final pass on stop| FILE
```

### Live loop (per finalized segment)

```mermaid
sequenceDiagram
    participant A as Audio capture
    participant R as ASR recognizer
    participant S as Transcript store
    participant W as WS panel
    participant Z as Summarizer
    participant D as DeepSeek

    A->>R: 16kHz frames (per track)
    R->>W: partial hypothesis (live, greyed)
    R->>S: finalized segment (track, text, ts)
    S->>W: append finalized segment (colored)
    Note over Z: every ~30–45s OR N new segments
    Z->>D: accumulated transcript + structured prompt (text only)
    D->>Z: summary + decisions + action items
    Z->>W: replace running-summary pane
```

*Directional guidance for review — not implementation specification.*

---

## Output Structure

```
ai-notetaker/
├── pyproject.toml                # deps: sherpa-onnx, sounddevice, numpy, rumps, fastapi, uvicorn, websockets, httpx, tomli
├── README.md                     # setup incl. BlackHole + Multi-Output device walkthrough
├── config.example.toml           # API key, model paths, summary cadence, language, save dir
├── scripts/
│   └── download_models.py        # fetch sherpa-onnx paraformer-bilingual + ct-punc models
├── models/                       # downloaded ASR models (gitignored)
└── notetaker/
    ├── __init__.py
    ├── app.py                    # rumps menu-bar entrypoint, lifecycle wiring
    ├── config.py                 # load/validate config.toml + env
    ├── audio.py                  # device discovery, BlackHole check, dual-track capture
    ├── asr.py                    # sherpa-onnx OnlineRecognizer wrapper + punctuation
    ├── transcript.py             # segment model + in-memory transcript store
    ├── summarizer.py             # debounced DeepSeek running-summary + final pass
    ├── server.py                 # FastAPI + WebSocket live panel
    ├── persistence.py            # write transcript + notes markdown
    └── web/
        ├── panel.html            # two-color live transcript + summary pane
        └── panel.js              # WebSocket client, auto-scroll
```

*Scope declaration, not a constraint — the implementer may adjust layout.*

---

## Implementation Units

### U1. Project scaffold, config, and model download
**Goal:** Stand up the Python project, dependency set, config loading, and a one-command model download, plus a do-nothing menu-bar skeleton.
**Requirements:** R8 (menu-bar shell), foundation for all others.
**Dependencies:** none.
**Files:** `pyproject.toml`, `README.md`, `config.example.toml`, `notetaker/__init__.py`, `notetaker/config.py`, `notetaker/app.py`, `scripts/download_models.py`, `.gitignore`
**Approach:** `git init`. Use `uv`/venv. `config.py` loads `config.toml` (DeepSeek API key via env override, model paths, summary cadence, language preference, save directory) and validates required fields with clear errors. `app.py` is a `rumps.App` with Start/Stop/Show-panel/Quit items wired to stubs and a status title (idle). `download_models.py` fetches and extracts the `streaming-paraformer-bilingual-zh-en` and `ct-punc` model archives into `models/`.
**Patterns to follow:** mirror the user's existing menu-bar voice-input app structure (rumps + config) for consistency.
**Test scenarios:**
- `config.py`: valid config loads; missing API key raises a clear error naming the field; env var overrides file value.
- `download_models.py`: skips re-download when model dir already populated; surfaces a clear message on network failure.
- Menu-bar app launches and shows idle status without a meeting running.
**Verification:** `python -m notetaker.app` shows the menu-bar icon; `python scripts/download_models.py` populates `models/`.

### U2. Dual-track audio capture (you vs. others)
**Goal:** Capture mic ("you") and BlackHole system audio ("others") as two synchronized 16 kHz mono streams, with first-run device validation.
**Requirements:** R1, R2, R7 (audio stays local).
**Dependencies:** U1.
**Files:** `notetaker/audio.py`, `README.md` (BlackHole + Multi-Output Device walkthrough)
**Approach:** Use `sounddevice` to open two input streams: the default mic and the BlackHole 2ch device (auto-detected by name). Downmix to mono, resample to 16 kHz, push frames to per-track callbacks via a thread-safe queue/ring buffer. On start, **detect whether BlackHole and a Multi-Output Device are present**; if not, raise a guided error linking the README setup steps. Document the one-time Audio MIDI Setup: create a Multi-Output Device = speakers + BlackHole, select it as system output so the user still hears the call while it is routed to BlackHole.
**Patterns to follow:** the user's existing `sounddevice` capture in the voice-input app.
**Test scenarios:**
- Frame format: emitted frames are 16 kHz mono float32 of the expected chunk size (test with a synthetic device or injected buffer).
- Missing BlackHole → start raises a clear, actionable error (not a raw PortAudio exception).
- Two tracks remain independently labeled end-to-end (you-frames never tagged others).
- Stop releases both streams cleanly (no lingering PortAudio streams).
**Verification:** With BlackHole configured, playing audio in a browser tab produces frames on the "others" track and speaking produces frames on the "you" track.

### U3. Streaming ASR engine wrapper
**Goal:** Turn audio frames into finalized, punctuated, bilingual transcript segments in real time, per track.
**Requirements:** R3.
**Dependencies:** U2.
**Files:** `notetaker/asr.py`, `notetaker/transcript.py`
**Approach:** Wrap `sherpa-onnx` `OnlineRecognizer` (bilingual Paraformer) with one recognizer stream per track. Feed frames; emit **partial** hypotheses continuously and **finalized** segments on endpoint detection (built-in VAD/endpointing). Run finalized text through the `ct-punc` punctuation model. `transcript.py` defines the `Segment` (track, text, start_ts, end_ts, final flag) and an in-memory append-only store with a subscriber hook. Tune chunk size for ~480–600 ms latency.
**Patterns to follow:** sherpa-onnx Python streaming examples.
**Test scenarios:**
- Feed a fixed bilingual WAV → recognizer yields expected finalized segments (golden-ish assertion on key tokens, tolerant of minor variance).
- Code-switch clip ("我们这个 sprint 的 deadline 是 Friday") → output preserves both languages.
- Endpoint silence triggers a finalized segment; punctuation pass adds terminal punctuation.
- `transcript.py`: appends in order; subscriber fires once per finalized segment; partials never persisted as final.
**Verification:** Speaking and playing meeting audio yields readable, punctuated finalized segments tagged by track within ~1s.

### U4. Live transcript panel (FastAPI + WebSocket)
**Goal:** A local browser panel showing the live two-color transcript (you vs. others) with auto-scroll, plus a placeholder summary pane.
**Requirements:** R4.
**Dependencies:** U3.
**Files:** `notetaker/server.py`, `notetaker/web/panel.html`, `notetaker/web/panel.js`
**Approach:** FastAPI app on `127.0.0.1` with a WebSocket endpoint. Subscribe to the transcript store; push partial (greyed) and finalized (colored by track) segment events as JSON. `panel.html`/`panel.js` render an auto-scrolling transcript column and a summary pane; reconnect on socket drop. Menu-bar "Show panel" opens the URL. Bind localhost only.
**Patterns to follow:** standard FastAPI WebSocket broadcast pattern.
**Test scenarios:**
- WS message contract: finalized-segment event serializes with track, text, timestamps; client renders correct color per track.
- Partial vs final: partial updates replace the in-progress line; finalized appends a new line.
- Reconnect: client re-subscribes after a dropped socket without duplicating prior segments.
- Server binds only to `127.0.0.1` (not `0.0.0.0`).
**Verification:** Opening the panel during a session shows live transcript scrolling, you/others in distinct colors.

### U5. Running summary + action items (DeepSeek)
**Goal:** Maintain a live, debounced running summary (key points, decisions, action items, open questions) that updates during the meeting.
**Requirements:** R5, R7 (text-only egress), R9 (graceful degradation).
**Dependencies:** U3 (transcript), U4 (panel to display into).
**Files:** `notetaker/summarizer.py`
**Approach:** Background async task that, every ~30–45 s or every M new finalized segments (KTD5), sends the accumulated transcript to **DeepSeek V4 Flash** with a structured bilingual prompt (output sections: 摘要/Summary, 决策/Decisions, 待办/Action items, 待澄清/Open questions; respond in the meeting's dominant language). Use the chat completions API via `httpx`; cache the system prompt. Replace the panel's summary pane on each update. On API/network error: log, keep last good summary, retry next cycle — never crash the session.
**Patterns to follow:** the user's existing DeepSeek client usage in the voice-input app.
**Test scenarios:**
- Mocked DeepSeek: given a transcript, summarizer posts the expected prompt shape and renders returned sections to the panel.
- Debounce: no API call when fewer than M new segments and the interval has not elapsed.
- Network failure (mocked 5xx/timeout): no crash, prior summary retained, retried next cycle.
- Bilingual: zh-dominant transcript yields zh summary; en-dominant yields en summary.
**Verification:** During a live session the summary pane visibly updates every cadence interval with sensible sections.

### U6. Session lifecycle + persistence
**Goal:** Wire Start/Stop through the menu bar; on stop, run a final high-quality summary and save transcript + notes to disk.
**Requirements:** R6, R8, R9.
**Dependencies:** U2, U3, U4, U5.
**Files:** `notetaker/app.py` (wire lifecycle), `notetaker/persistence.py`
**Approach:** Start spins up capture → ASR → server → summarizer and sets menu status to "● recording"; Stop tears them down in order. On stop, run **one final pass** over the full transcript (optionally DeepSeek V4 Pro per KTD3) and write a markdown file to the configured dir (default `~/meeting-notes/`), filename `YYYY-MM-DD-HHMM-<title>.md`. Title heuristic: timestamp plus, when available, the frontmost meeting app/window name; otherwise prompt-free default. File contains: metadata header, final notes (summary/decisions/actions), then full two-track transcript with timestamps.
**Patterns to follow:** existing persistence/menu-state handling in the voice-input app.
**Test scenarios:**
- `persistence.py`: given a transcript + summary, writes a well-formed markdown file at the expected path; filename sanitized.
- Stop with no network: file still written using the last good running summary (R9).
- Lifecycle: Start then Stop leaves no lingering audio streams, server, or tasks; status returns to idle.
- Final-pass failure falls back to the last running summary rather than aborting the save.
**Verification:** A full start→talk→stop cycle yields a saved `.md` with notes + transcript; menu status reflects each state.

### U7. Robustness, status, and first-run experience
**Goal:** Make daily use reliable: clear error states, a menu status indicator, and a guided first-run setup check.
**Requirements:** R8, R9.
**Dependencies:** U1–U6.
**Files:** `notetaker/app.py`, `notetaker/audio.py`, `notetaker/config.py`, `README.md`
**Approach:** Centralize a status enum (idle / recording / summarizing / error) reflected in the menu-bar title/icon. First-run check validates: models present, BlackHole + Multi-Output device present, mic permission granted, DeepSeek key set — each failure links its README fix. Structured logging to a rotating file under the save dir. Mic-permission denial surfaces a guided message (System Settings → Privacy → Microphone).
**Execution note:** none — integration/wiring unit.
**Test scenarios:**
- Each precondition failure (missing model / missing BlackHole / missing key) maps to its specific actionable message.
- Status transitions: recording→error on capture failure, and recovers to idle on stop.
- Log file is created and rotates at the configured size.
**Verification:** Launching with a deliberately broken precondition shows the exact guided fix; normal launch reports "ready".

---

## Scope Boundaries

**In scope:** Local macOS menu-bar app; dual-track (you/others) background capture across Meet/Zoom/腾讯会议 via system-audio loopback; on-device real-time bilingual transcription; live panel; debounced DeepSeek running summary; final saved notes; cost-near-zero, audio-local design.

### Deferred to Follow-Up Work
- **NotebookLM-style knowledge layer via open-notebook integration** — feed each meeting's notes/transcript into a self-hosted [open-notebook](https://github.com/lfnovo/open-notebook) instance to gain cross-meeting RAG chat, vector/full-text search, citations, and podcast/audio overviews without rebuilding any of it. See **Future Direction** below.
- **Packaging as a signed `.app` bundle + launchd auto-start** — ship as a runnable Python project first; bundle later.
- **Route summarization to the user's local Hermes server** (per existing home-Mac setup) for *fully* private, text-too-stays-local summaries — a natural privacy upgrade over DeepSeek once the pipeline works. Worth designing the summarizer's LLM client to be backend-swappable (DeepSeek ↔ local OpenAI-compatible endpoint) to make this cheap later.
- **Meeting-title / calendar enrichment** — pull the actual meeting title from Google/macOS Calendar instead of the window-name heuristic.
- **Inline translation pane** (zh↔en) alongside the transcript.

### Outside this product's identity (non-goals)
- A **bot that joins the meeting** as a participant (Recall.ai-style) — rejected in favor of system-audio capture (works for 腾讯会议 too, no per-platform API).
- **Full per-speaker diarization** of remote participants — single-channel system audio makes this unreliable; you-vs-others is the committed granularity.
- **Multi-user / cloud-hosted service** and **mobile** — this is a personal, single-Mac tool.

---

## Risks & Mitigations

- **BlackHole / Multi-Output setup friction (medium).** One-time Audio MIDI Setup is fiddly. *Mitigation:* U2 first-run check detects misconfiguration and links a step-by-step README; consider a helper script later.
- **Real-time CPU load of two ASR streams (medium).** Two concurrent recognizers + punctuation on Apple Silicon must stay real-time. *Mitigation:* tune chunk size (480–600 ms), run recognizers in separate threads; if pressured, drop punctuation to a periodic pass. Verify early in U3.
- **Code-switch / overlapping-speaker accuracy (medium).** Single-channel "others" with cross-talk lowers ASR quality. *Mitigation:* acceptable for notes; the DeepSeek summary smooths errors; user-facing transcript is a secondary artifact.
- **Confidential text to DeepSeek (medium).** Transcript text leaves the machine even though audio does not. *Mitigation:* documented clearly; the deferred local-Hermes backend removes it entirely — design the LLM client to be swappable now.
- **DeepSeek availability / latency (low).** *Mitigation:* R9 graceful degradation — transcript always captured and saved; summary retries.
- **macOS permission prompts (low).** Mic permission required. *Mitigation:* U7 guided first-run check.

---

## Alternatives Considered

- **Cloud streaming ASR (Aliyun Paraformer real-time).** Rejected: ~¥5/hr for two tracks (~¥50/mo at moderate use) and sends confidential audio off-machine — directly contradicts R7 and the user's cost concern. Local sherpa-onnx is ¥0 and private with comparable accuracy.
- **ScreenCaptureKit native capture.** Cleaner system-audio API, but unreliable from Python/PyObjC on macOS 15; would force a native Swift app and abandon the user's Python stack. Revisit only if the project later moves to Swift.
- **Whisper (whisper.cpp / faster-whisper) for ASR.** Strong general model but weaker than Paraformer on Chinese and on real-time streaming endpointing; also unfamiliar relative to the user's existing Paraformer stack.
- **Native SwiftUI menu-bar app end-to-end.** Best OS integration (ScreenCaptureKit, signing) but highest build cost and outside the user's comfort zone; deferred packaging covers the main gap.

---

## Future Direction — NotebookLM-style knowledge layer

**Goal beyond v1:** after the notetaker transcribes and organizes a meeting, gain Google NotebookLM-style abilities — ask questions across *all* past meetings, get cited answers, search semantically, and generate audio/podcast overviews.

**Decision: integrate, do not rebuild.** [open-notebook](https://github.com/lfnovo/open-notebook) is a self-hosted NotebookLM alternative whose stack aligns with this project — Python + FastAPI backend, SurrealDB store, LangChain/Esperanto LLM access supporting 18+ providers **including Ollama / LM Studio and any OpenAI-compatible endpoint** (so DeepSeek *and* the user's local Hermes both work). It already provides multi-notebook organization, multi-modal source ingestion, **full-text + vector search (RAG)**, **context-aware chat with citations**, AI transformations, and **multi-speaker podcast generation**. Reimplementing those inside the notetaker would be months of work and weaker on privacy/cost.

**Division of responsibility:**
- **Notetaker (this plan)** = the live **capture front-end** open-notebook lacks: real-time system-audio capture, you-vs-others tracks, on-device bilingual transcription, live summary.
- **open-notebook** = the **knowledge back-end**: stores meetings as sources, answers cross-meeting questions with citations, generates audio overviews.

**Integration seam (already produced by v1):** the per-meeting markdown notes + transcript from **U6** is exactly the right hand-off artifact. A thin post-stop step pushes it into open-notebook as a Source via its **REST API** (or a watched-folder drop). The summarizer's **backend-swappable LLM client** (see Deferred: local Hermes) means both systems can share one DeepSeek key or one local model — no duplicate config.

**Suggested staging:** (1) ship v1 capture/transcribe/notes; (2) stand up open-notebook in Docker and push notes via API as a Source; (3) optionally wire a "Send to notebook" menu item and surface open-notebook's chat in the panel. None of this requires changes to the v1 capture/ASR pipeline — it hangs entirely off the saved-notes artifact.

---

## Sources & Research

- sherpa-onnx streaming Paraformer bilingual zh-en model — https://k2-fsa.github.io/sherpa/onnx/pretrained_models/online-paraformer/paraformer-models.html
- sherpa-onnx project — https://github.com/k2-fsa/sherpa-onnx
- FunASR (streaming Paraformer latency configs) — https://github.com/modelscope/FunASR
- BlackHole + Python system-audio capture — https://medium.com/@mehsamadi/how-to-record-mac-system-audio-using-python-and-blackhole-a45d06eaad0f
- ScreenCaptureKit + PyObjC unreliability (macOS 15) — https://github.com/ronaldoussoren/pyobjc/issues/647
- DeepSeek API pricing / context / summarization — https://api-docs.deepseek.com/quick_start/pricing
- open-notebook (self-hosted NotebookLM alternative; integration target) — https://github.com/lfnovo/open-notebook
