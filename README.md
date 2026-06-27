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
**punctuation** restored. Live web panel, live running summary, and further latency/accuracy tuning
are the next phase (see `docs/plans/`).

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

## Privacy & cost

- **Audio stays on your Mac.** Transcription is fully on-device.
- **Only text leaves the machine**, to DeepSeek, costing pennies per meeting.
- A planned follow-up lets you route summaries to a **local LLM (e.g. your own Hermes server)**
  so even the text stays local. See the plan's *Future Direction* section.
