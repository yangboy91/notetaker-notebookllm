---
title: "feat: Thin end-to-end loop (walking skeleton)"
date: 2026-06-27
type: feat
depth: lightweight
status: ready
origin: docs/plans/2026-06-27-001-feat-ai-meeting-notetaker-plan.md
---

# feat: Thin end-to-end loop (walking skeleton)

## Summary

Close the loop. This plan builds the **thinnest usable path** from "start a meeting" to "a saved notes file," so the app becomes daily-usable before any quality tuning. It is a reduced-scope cut of units **U2, U3, U5, U6** from the [v1 plan](2026-06-27-001-feat-ai-meeting-notetaker-plan.md) — same architecture (local Paraformer + DeepSeek + BlackHole), minimal feature surface.

**The thin loop:** menu-bar **Start** → dual-track capture (you + others) → on-device streaming transcription, segments printed live to the console → menu-bar **Stop** → one DeepSeek summary over the full transcript → save a markdown file.

**Deliberately deferred to the optimization phase** (not in this plan): the live web panel (U4), the debounced *live running* summary (the streaming half of U5), the punctuation model, and all latency / memory / accuracy / cost tuning. "Make it work" now; "make it right/fast/cheap" next.

---

## Problem Frame

The scaffold (U1) ships, but nothing runs end-to-end yet. The user's stated priority is to be able to **use it smoothly themselves first**, then optimize. The fastest route to real daily use — and to learning which quality axes actually matter — is a walking skeleton that produces a usable notes file from a real meeting, accepting rough quality (no punctuation, no live UI, single final summary).

---

## Requirements

Advances these v1 requirements at minimal fidelity (full fidelity returns in the optimization phase):

- **R1** — capture meeting audio in the background across Meet/Zoom/腾讯会议 via system-audio loopback.
- **R2** — separate "you" (mic) from "others" (system audio) as two tracks.
- **R3** — on-device real-time bilingual transcription (no punctuation/tuning yet).
- **R6** — on stop, produce a saved transcript + notes markdown file.
- **R7** — audio stays local; only transcript text goes to DeepSeek.
- **R8** — operable from the menu bar (Start / Stop).

Out of scope here (deferred): **R4** (live panel), **R5** (live *running* summary — replaced by a single final summary), **R9** (robustness/graceful-degradation hardening).

---

## Key Technical Decisions

### KTD1 — Console as the "live view" for now
Finalized segments print to stdout where the app runs (terminal), instead of a web panel.
**Rationale:** Gives live feedback that transcription is working with near-zero build cost. The FastAPI/WebSocket panel (v1 U4) is a UX upgrade, not part of the walking skeleton.

### KTD2 — One final summary at Stop, not a live running summary
DeepSeek is called once, over the whole transcript, when the meeting stops.
**Rationale:** Proves the LLM leg of the loop and yields the actual deliverable (a notes file) with a single code path. The debounced live-update loop (v1 U5, KTD5) is deferred — it is an optimization of an already-working summary.

### KTD3 — Skip the punctuation model in the thin cut
Use raw streaming Paraformer output; do not load `ct-punc`.
**Rationale:** Removes a model load and a processing stage from the critical path. Punctuation is a readability optimization, added back in the quality phase.

### KTD4 — Reuse the existing config and model-download machinery (U1)
No new config surface; the thin loop reads `notetaker.config.Config` as-is.
**Rationale:** U1 already provides keys, model paths, save dir, and device match.

---

## High-Level Technical Design

```mermaid
flowchart LR
    MENU[Menu bar: Start/Stop] -->|start| CAP
    subgraph CAP["Capture (U2, sounddevice)"]
        MIC[mic = you]
        BH[BlackHole = others]
    end
    MIC --> ASR
    BH --> ASR
    subgraph ASR["ASR (U3, sherpa-onnx)"]
        REC[OnlineRecognizer per track]
    end
    REC -->|finalized segment| STORE[(transcript store)]
    REC -->|print| CON[console live view]
    MENU -->|stop| FIN
    STORE --> FIN[summarize once + save]
    FIN --> DS[(DeepSeek — text only)]
    FIN --> MD[(notes .md in ~/meeting-notes)]
```

---

## Implementation Units

> U-IDs match the [v1 plan](2026-06-27-001-feat-ai-meeting-notetaker-plan.md); each is the **thin cut** of that unit. The deferred portions remain specified in v1 for the optimization phase.

### U2. Dual-track audio capture (thin)
**Goal:** Open two 16 kHz mono input streams — mic ("you") and the BlackHole loopback ("others") — and push frames to per-track consumers.
**Requirements:** R1, R2, R7.
**Dependencies:** U1.
**Files:** `notetaker/audio.py`, `tests/test_audio.py`, `README.md` (BlackHole + Multi-Output Device setup steps).
**Approach:** Use `sounddevice` to open the default mic and the device whose name matches `config.blackhole_device_match`. Downmix to mono, resample to 16 kHz if needed, push float32 frames onto two thread-safe queues tagged `you` / `others`. If no BlackHole device is found, raise a clear, actionable error pointing at the README setup steps. Thin cut: no status UI, no permission-prompt orchestration (that is U7).
**Patterns to follow:** the user's existing `sounddevice` capture in their voice-input app.
**Test scenarios:**
- Device resolution: given a fake device list containing "BlackHole 2ch", the loopback device is selected; given a list without it, a `RuntimeError` naming the README setup is raised. (Inject the device-list lookup so no real audio hardware is needed.)
- Frame shape: frames handed to consumers are mono float32 at 16 kHz of the configured block size (drive with an injected buffer, not a live device).
- Track tagging: frames from the mic stream are tagged `you`, frames from the loopback stream `others` — never crossed.
- Stop releases both streams (no lingering open streams).
**Verification:** With BlackHole configured, playing a YouTube clip produces frames on `others` and speaking produces frames on `you`.

### U3. Streaming ASR → transcript store + console (thin)
**Goal:** Turn frames into finalized bilingual text segments per track, print them live to the console, and accumulate them in an in-memory store.
**Requirements:** R3.
**Dependencies:** U2.
**Files:** `notetaker/asr.py`, `notetaker/transcript.py`, `tests/test_transcript.py`.
**Approach:** Wrap `sherpa-onnx` `OnlineRecognizer` (bilingual streaming Paraformer) with one recognizer stream per track. Feed frames; on endpoint detection, emit a finalized `Segment(track, text, start_ts, end_ts)`. Print each finalized segment to stdout as `[you] …` / `[others] …`. `transcript.py` holds the append-only store. Thin cut: **no punctuation model**, no partial-hypothesis handling, no tuning.
**Patterns to follow:** sherpa-onnx Python streaming examples.
**Test scenarios** (focused on `transcript.py`, which is hardware-free; the recognizer wrapper is verified manually):
- Append order: segments are stored in arrival order with their track and timestamps intact.
- Full-text assembly: the store renders a combined transcript with `[you]` / `[others]` prefixes in order.
- Empty store: rendering an empty transcript yields an empty string, not an error.
**Verification:** Speaking and playing audio prints readable `[you]` / `[others]` lines to the console within ~1–2 s, and the store holds them.

### U5. One-shot DeepSeek summary (thin)
**Goal:** Given a full transcript, produce a structured bilingual notes summary via a single DeepSeek call.
**Requirements:** R7 (text-only egress).
**Dependencies:** U3.
**Files:** `notetaker/summarizer.py`, `tests/test_summarizer.py`.
**Approach:** One function takes the assembled transcript and posts it to DeepSeek (`httpx`, config-driven key/base_url/model) with a structured prompt (摘要 / 决策 / 待办 / 待澄清; reply in the transcript's dominant language). Return the summary text. Thin cut: **no debounce, no live updates, no retry loop** (a single call; on failure, surface the error to the caller so U6 can still save the raw transcript).
**Patterns to follow:** the user's existing DeepSeek client usage in their voice-input app.
**Test scenarios:**
- Prompt shape: with a stubbed HTTP client, the request carries the transcript and the structured-sections instruction; the returned summary text is extracted from the response body.
- Bilingual: a zh-dominant transcript requests a zh summary; en-dominant requests en (assert the instruction the prompt builder emits, not model output).
- Failure surfaces: a stubbed 5xx / network error raises (or returns a sentinel) so the caller can fall back — it does not crash silently.
**Verification:** Given a real transcript and a valid key, the function returns a sensible multi-section summary.

### U6. Lifecycle wiring + persistence (thin)
**Goal:** Wire menu-bar Start/Stop to the loop; on Stop, summarize once and save a markdown file.
**Requirements:** R6, R8.
**Dependencies:** U2, U3, U5.
**Files:** `notetaker/app.py` (replace U1 placeholders), `notetaker/persistence.py`, `tests/test_persistence.py`.
**Approach:** Start launches capture → ASR threads and flips the menu status to recording; Stop tears them down, calls the U5 summary over the accumulated transcript, and writes `~/meeting-notes/YYYY-MM-DD-HHMM.md` (metadata header + summary + full two-track transcript). If the summary call fails, still save the transcript with a "summary unavailable" note. Thin cut: timestamp-only filename (no title heuristic), no status-icon polish, no logging rotation.
**Patterns to follow:** U1 `notetaker/app.py` menu/state handling.
**Test scenarios** (focused on `persistence.py`):
- Well-formed file: given a transcript + summary, writes markdown at the expected timestamped path with both sections present.
- Summary-missing path: given a transcript and `None`/error summary, the file is still written with the transcript and a "summary unavailable" marker (R6 holds even when DeepSeek fails).
- Path safety: the save directory is created if absent; filename has no spaces or invalid characters.
**Verification:** A full Start → talk → Stop cycle produces a saved `.md` with summary + transcript; menu status returns to idle.

---

## Scope Boundaries

**In scope:** the four thin units above — capture, transcribe-to-console, one-shot summary, save.

### Deferred to Follow-Up Work (the optimization phase)
- **Live web panel** (v1 U4) and the **debounced live running summary** (streaming half of v1 U5).
- **Punctuation model** (`ct-punc`) in the ASR path.
- **Robustness/first-run hardening** (v1 U7): status icons, guided precondition checks, logging.
- **Quality tuning**: latency budget (chunk sizing), memory (int8 models, release-on-stop), accuracy (VAD/endpoint tuning, hotword biasing), cost (DeepSeek cadence/caching).
- **open-notebook backend integration** (v1 Future Direction) — phase C, after daily-usable.

### Non-goals (unchanged from v1)
Meeting-bot join; full per-speaker diarization; multi-user/cloud; mobile.

---

## Risks & Mitigations

- **BlackHole setup friction (medium).** The one-time Multi-Output Device setup is the most likely blocker to "just works." *Mitigation:* U2 raises an actionable error and the README carries step-by-step setup; de-risked early by doing capture first.
- **sherpa-onnx streaming API specifics (low–medium).** Exact `OnlineRecognizer` wiring (endpoint config, sample format) is an execution-time unknown. *Mitigation:* resolve against sherpa-onnx Python examples during U3; the `transcript.py` store is decoupled and independently tested.
- **Real-time CPU with two recognizers (low for thin cut).** Two streams + no punctuation should stay real-time on Apple Silicon. *Mitigation:* if pressured, the quality phase introduces int8 models; the thin loop just needs to keep up.

---

## Sources & Research

Architecture, model choices, and capture mechanism are grounded in the [v1 plan](2026-06-27-001-feat-ai-meeting-notetaker-plan.md) and its sources (sherpa-onnx streaming Paraformer, BlackHole+Python capture, DeepSeek API). No new external research was required for this scope cut.
