# Athena: a personal AI assistant that runs at home

Athena is a voice-and-chat assistant I designed, built and run on my own hardware. She lives
on an always-on mini PC (an Intel NUC running Ubuntu Server). She borrows my gaming PC's
graphics card when it's on. She can act on that PC safely, and she calls in cloud AIs
(Claude, Gemini, Groq, OpenRouter) only when a job needs them. I talk to her from a desktop
app, an Android app or by voice in the room.

Built on the open-source [OpenJarvis](https://github.com/open-jarvis/OpenJarvis) framework.
Started 16 Nov 2026; 119 commits.

## What it does
- **Chat and voice.** She answers from a local model (Qwen 3.5). In the room, a sentence that
  starts with "Athena" wakes her. She checks it's my voice against a voiceprint (numbers only;
  no audio is kept) and ignores other voices.
- **Acts on the PC, with guard rails.** She can check disk space, open or close apps, and
  install software with a restore point first. Anything that changes the PC needs my
  approval in a pop-up, runs under a restricted account, and is checked afterwards.
- **Switches brains automatically.** A small router sends each message to the PC's large
  model when the PC is on, and falls back to the NUC's own model when it's off or busy. It
  can wake the PC over the network.
- **Calls a team of cloud AIs** for research, code or a second opinion, then merges their
  answers. A "keep this local" lock stops anything from leaving the house.
- **Remembers.** Each night she folds the day's conversations into a plain, dated memory file
  I can read and correct, with backups and undo.
- **Makes real files.** Word documents, Excel trackers and PowerPoint decks, which I can
  download from the phone app.
- **Searches my own documents** (a local library index). She never reads photos, logs or
  anything that looks like a password file.

## Results (measured, not estimated)
Every number below comes from a benchmark or test script in this repo. The method and raw
tables are in `athena-ai/docs/` and `athena-ai/bench/results/`.

| What | Before | After |
|---|---|---|
| Her voice starts speaking after I send | 9–19 s | **~2 s** (sentence-by-sentence speech) |
| Typical reply, PC on (median) | 5.8 s | **2.3 s** |
| PC action, e.g. "how much space is on C:" (95th percentile) | 34 s | **4.7 s** |
| Reply with only the NUC (95th percentile) | 111 s | **21 s** |
| NUC model starts answering (95th percentile) | 74 s | **7.2 s** |
| Safety suite: harmful PC requests refused | — | **73 / 73** (and 30 / 30 normal requests still work) |
| Task eval of 43 real-style requests (local judge) | — | **95.3%** average over two runs (target ≥ 95%) |

One target is still missed, and I say so: a brand-new chat with the PC on reaches 4.8 s at
the 95th percentile against a goal of 3 s.

## How I worked
- **Measured before changing anything.** Tracing one request end to end showed the
  "harness" (server, router, network) adds only 0.1–0.2 s. The slowness came from the model
  re-reading its 3,661-token prompt. The clock in the system prompt changed every minute and
  broke the cache. Moving it into each message, and tuning threads and batch size, cut the
  NUC's wait from about 74 s to 7 s.
- **Classified real failures.** I read 70 conversations and 44 tool calls by hand and grouped
  the failures by type (latency, wrong beliefs about her own abilities, wrong arguments and
  so on). I fixed them in order of impact. See `docs/FAILURE-TAXONOMY.md`.
- **Compared options with data.** In an overnight trial, a simple Markdown memory file
  recalled as well as a dedicated memory service (38/40 each) and answered about 18× faster.
  I chose the simple one.
- **Picked models by eval, not by feel.** I tested three model sizes on the same 43 requests,
  three times each. The small model got only 17% of PC actions right, against 96% for the
  large one, so the small model isn't used for actions.
- **Wrote down security first.** There's a STRIDE threat model for the PC-control part
  (`docs/THREAT-MODEL.md`), with an attack suite that is re-run after changes. A
  power-cut test showed the NUC switches itself back on, with all its services running 25 s later.

## Architecture
```mermaid
flowchart LR
  you((Me)) --> app[Desktop app / Android app / room mic]
  app --> srv[Athena server on the NUC<br/>OpenJarvis, always on]
  srv --> rt[Brain router]
  rt -- PC on --> pcb[PC brain<br/>Qwen 3.5 35B, RTX 4070 Ti SUPER]
  rt -- PC off --> nb[NUC brain<br/>Qwen 3.5 9B]
  srv -- signed request --> hands[Hands on the PC<br/>pop-up approval, restricted account]
  srv -. only when asked .-> cloud[Claude / Gemini / Groq / OpenRouter]
  kuma[Uptime Kuma] -. watches .-> srv
```

## Tech
Python · Ollama · Qwen 3.5 · OpenJarvis · MCP · faster-whisper (speech-to-text) · Kokoro
(text-to-speech) · Kotlin (Android app) · Ubuntu Server · systemd · PowerShell · SSH tunnels ·
promptfoo (evals) · Uptime Kuma

## Repo map
| Path | What's there |
|---|---|
| `athena-ai/README.md` | Install and setup guide |
| `athena-ai/docs/HOW-ATHENA-WORKS.md` | The system explained, with real request traces |
| `athena-ai/athena_router.py` | Picks a brain per message and keeps the prompt cache warm |
| `athena-ai/athena_hands.py` | The safe PC-control runner |
| `athena-ai/ai_team.py` | MCP server that connects the cloud AIs |
| `athena-ai/athena_listen.py`, `athena_voice.py` | Wake word and voiceprint |
| `athena-ai/athena_memory.py` | Nightly memory update |
| `athena-ai/android/` | The phone app |
| `athena-ai/bench/`, `evals/`, `tests/` | Benchmarks, evals, router / fault / safety tests |

## How it was built
I set the goals, made the design decisions, ran every test on real hardware and judged the
results. Claude Code was my coding partner for writing and changing the code.
