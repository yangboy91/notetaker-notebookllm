# AI Notetaker

A local-first, bilingual (中文 / English) AI meeting notetaker for macOS. It listens to your
online meetings in the background — **Google Meet, Zoom, 腾讯会议**, any app — and produces a
**live transcript** and a **running summary + action items**, then saves polished notes when you
hang up.

It works across every meeting app because it taps **system audio** rather than integrating any
platform's API — no bot joins the call.

## How it works

| Layer | What | Where it runs |
|-------|------|---------------|
| **Ears** — speech → text | `sherpa-onnx` streaming Paraformer (bilingual zh-en) | **On-device.** ¥0/min. Audio never leaves your Mac. |
| **Brain** — text → notes | **DeepSeek** (summary, decisions, action items) | Cloud. **Only the transcript text is sent — never audio.** |

> The model question, settled: one local Paraformer model handles Chinese, English, and
> code-switching with no language toggling; DeepSeek turns the transcript into notes for pennies
> per meeting. See `docs/plans/` for the full design and rationale.

## Status

Under construction. The **thin end-to-end loop** works: menu-bar **Start** → background dual-track
capture → on-device transcription (prints to the console) → **Stop** → one DeepSeek summary → a
saved markdown notes file. Transcription uses the **int8** model (lower memory) with
**punctuation** restored.

Now also: a **preflight check** warns before a meeting if capture won't work; a **live panel**
(menu → *Show panel*) shows the running transcript + summary in the browser; a user-editable
**`corrections.toml`** fixes recurring name/term mis-transcriptions; and an optional
**open-notebook knowledge layer** gives cross-meeting Q&A / search (see below).

## Requirements

- macOS (Apple Silicon recommended)
- Python 3.11+
- [BlackHole 2ch](https://existential.audio/blackhole/) virtual audio driver — used to capture
  meeting audio (see **Audio setup** below)
- A DeepSeek API key

## Audio setup (one-time)

The app captures the meeting through a virtual loopback so it works with any meeting app. Set it
up once:

1. Install BlackHole 2ch: `brew install blackhole-2ch` (then log out/in, or reboot).
2. Open **Audio MIDI Setup** → **+** → **Create Multi-Output Device**.
3. In the Multi-Output Device, check **both** your speakers/headphones **and** **BlackHole 2ch**.
   (This lets you still *hear* the meeting while it is routed to BlackHole.)
4. Set that Multi-Output Device as your Mac's **system output** (Sound settings, or the menu bar).
5. Leave your microphone as the normal input.

The app reads your mic as **you** and BlackHole as **others**. If BlackHole isn't found, Start
shows an error pointing back here.

## Setup

```bash
# 1. Create a virtual environment and install
python3 -m venv .venv
source .venv/bin/activate
pip install -e .

# 2. Download the on-device ASR + punctuation models (~once, into ./models)
python scripts/download_models.py

# 3. Configure
cp config.example.toml config.toml
#   then edit config.toml and set your DeepSeek key,
#   or export it:  export DEEPSEEK_API_KEY=sk-...

# 4. Run the menu-bar app
ai-notetaker            # or: python -m notetaker.app
```

## Development

```bash
pip install -e ".[dev]"
pytest
```

## Knowledge layer — open-notebook (optional)

Turn your meetings into a searchable, ask-anything knowledge base (a local NotebookLM):

1. Stand up open-notebook locally — see [`integrations/open-notebook/README.md`](integrations/open-notebook/README.md)
   (`docker compose up -d`, then configure DeepSeek chat + local `bge-m3` embeddings in its web UI).
2. In `config.toml`, set `[opennotebook] enabled = true` and the `password` (from
   `integrations/open-notebook/.env`).
3. Each meeting now **auto-pushes** to open-notebook on Stop. Backfill old notes with
   `python scripts/backfill_notebook.py`, or use the menu's **Sync to notebook**.
4. Open open-notebook's web UI (`127.0.0.1:8502`) to ask cross-meeting questions with citations,
   search semantically, and generate audio overviews.

The notetaker only talks to open-notebook's REST API — it does not embed its code.

## Privacy & cost

- **Audio stays on your Mac.** Transcription is fully on-device.
- **Only text leaves the machine**, to DeepSeek, costing pennies per meeting.
- A planned follow-up lets you route summaries to a **local LLM (e.g. your own Hermes server)**
  so even the text stays local. See the plan's *Future Direction* section.
