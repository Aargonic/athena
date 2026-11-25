# How Athena is built (25 Nov 2026)

This follows real requests through every part, with timings from `bench/trace_request.py`. It
collects what each part logged during one question: her server's trace on the NUC, the router's
log, the PC brain's log and the hands log. Raw output: `bench/results/trace_*.txt`.

## The model and the harness
- **The model** (qwen3.5) only does one thing: given text, it predicts the next word. It knows
  nothing about your PC, the time, your memory, or her tools.
- **The harness** is everything around the model:
  - the prompt (who she is, the rules, your profile, the tool list);
  - the router that picks a brain;
  - the tools that actually do things;
  - the link, the app and the services.

Almost everything you've fixed in steps C–E was in the harness, not the model: speed, stale
"I can't", failures and recovery.

## Level 1: machines and services
```mermaid
flowchart LR
  subgraph PC["Gaming PC (Windows) 192.168.50.1"]
    APP["Athena app + HUD<br/>athena_app.pyw"]
    LINK["Link (SSH tunnels)<br/>athena_link.py"]
    PCB["PC brain: Ollama :11434<br/>qwen3.5 35b-a3b, RTX 4070 Ti SUPER"]
    HANDS["Hands :8765<br/>athena_hands.py (restricted runner, pop-ups)"]
  end
  subgraph NUC["NUC (Ubuntu) 192.168.50.2, always on"]
    SRV["Her server :8000<br/>OpenJarvis (athena-server service)"]
    RT["Brain router :11435<br/>athena_router.py"]
    NB["NUC brain: Ollama :11434<br/>qwen3.5 9b"]
    KUMA["Uptime Kuma :3001"]
  end
  CLOUD["Cloud helpers (only when asked)<br/>Claude, Gemini, Groq, OpenRouter, web search"]
  APP --> LINK -- "cable, SSH, server key" --> SRV
  SRV --> RT
  RT -- "PC on" --> PCB
  RT -- "PC off / failed" --> NB
  SRV -- "pc_control (signed)" --> HANDS
  SRV -. "ask_claude etc." .-> CLOUD
  KUMA -. watches .-> SRV & RT & NB & PCB
```

## Level 2: inside her server, for one question
```mermaid
sequenceDiagram
  participant App as App (PC)
  participant S as Server (NUC)
  participant R as Router (NUC)
  participant B as Brain (PC or NUC)
  participant T as Tool (e.g. hands on PC)
  App->>S: question + server key
  S->>S: build prompt: SOUL.md, USER.md, MEMORY.md, time, tool list
  S->>R: /api/chat (prompt + tools)
  R->>R: move the clock to a per-message stamp; pick a brain
  R->>B: chat
  B-->>S: either text, or "call tool X with these arguments"
  S->>T: run the tool
  T-->>S: result (with STATUS / VERIFIED)
  S->>R: chat again, now with the tool's result
  R->>B: chat
  B-->>S: final answer
  S-->>App: reply
```

## Real traces (PC brain on, warm)
**"In one sentence, what is a heat pump?"** (no tools)

| When | Part | What |
|---|---|---|
| 0.00 s | app | question sent |
| ~0.0 s | server → router → PC brain | one model call, 1.32 s; **first word at 0.62 s** |
| 1.39 s | app | reply received |

Total **1.39 s**: brain 1.31 s, everything else 0.08 s.

**"How much free space is on my C drive?"** (one PC action)

| When | Part | What |
|---|---|---|
| 0.00 s | app | question sent |
| ~0.0 s | PC brain | call 1, 0.96 s: she decides to use `pc_control` → `system_info` |
| 0.86 s | server → hands | the tool, **2.10 s**: a new PowerShell plus four system queries, then the after-check |
| 2.36 s | PC brain | call 2, 1.13 s: writes the answer from the tool's result |
| 4.31 s | app | reply: "672 GB free out of 953 GB" |

Total **4.31 s**: brain 2.01 s, tool 2.10 s, everything else 0.20 s.

**What the traces show:**
- **The harness adds almost nothing:** 0.1–0.2 s for the server, router, link and cable together.
- **A cold prompt cache costs about 3.5 s.** The very first run of the PC question took 10.2 s:
  the first word came after 3.6 s instead of 0.07 s, and the tool was slower too.
- **A tool means two model calls,** one to decide and one to answer.
- **The PC action (2.1 s) is now as slow as the model.** Most of that is starting PowerShell;
  keeping one PowerShell open in the runner would save most of it.
- **The NUC's clock is 1.1 s ahead of the PC's.** The tracer corrects for it, but it's a sign
  the two machines don't share a time source. The PC should sync its time from the NUC, or both
  from the internet.
- **The NUC-only path** (PC brain off) was measured in step C: first token p95 7.2 s
  (`bench/results/SPEED.md`).

## The ideas underneath, in plain words
- **Tokens:** the model doesn't see letters or words but *tokens*: pieces of words, about ¾ of
  a word each. Athena's request is 3,661 tokens before you've typed anything; the tool list alone
  is 2,304.
- **Writing one token at a time:** for every token she writes, the model reads all its active
  weights from memory once. That's why memory *bandwidth* sets writing speed
  (`HARDWARE-FROM-SCRATCH.md`).
- **Reading the prompt:** this happens all at once and is limited by compute. The NUC reads 22
  tokens/s; the PC's graphics card reads about 3,800.
- **The cache (KV cache):** after reading a prompt, the model keeps its working notes. If the
  next request starts with exactly the same text, those notes are reused and only the new part is
  read. One changed character near the start throws it all away. That's why the router moves the
  clock out of the system prompt (step C).
- **Compression (quantisation):** the weights are stored in about 4.5 bits each (Q4_K_M) instead
  of 16. That's about 3.5× smaller and faster, at a small cost in accuracy. The 2b uses 8 bits.
- **"Mixture of experts":** the 35b has 35B weights, but each token only goes through about 3B of
  them. So it's as clever as a big model and nearly as fast as a small one, but it needs the
  memory to *hold* all 35B (22 GB).
- **Tool calling is just text:** the tool list is text in the prompt. When she "calls a tool",
  the model writes text in a fixed format (the tool's name plus JSON arguments). The server spots
  it, runs the tool, and pastes the result back in as more text. The model never touches your PC
  itself; the hands do, under their own rules (look freely; act only after a pop-up, then check).

## Rebuilding from scratch
In order. Every script is in this repo.

| Step | Machine | Script | What it sets up |
|---|---|---|---|
| 0 | PC | OpenJarvis's own installer, Ollama, `ollama pull qwen3.5:35b-a3b` | the engine and the PC brain |
| 1 | PC | `install.ps1` | her files in `%USERPROFILE%\.openjarvis`: persona, AI team, the app, the link, the hands (Startup, supervised), the `athena` command |
| 2 | NUC | Ubuntu Server from the "ATHENA AI" USB stick | the OS |
| 3 | both | `cable-setup.ps1 -Role PC` / `-Role NUC` (admin) | the direct cable: 192.168.50.1 and .2 |
| 4 | PC → NUC | `deploy-to-nuc.ps1` | your profile and memories, password-free SSH, the kit; then it runs `nuc-setup.sh`, which sets up Wi-Fi (`wifi-setup.sh`), OpenJarvis, Claude Code, Ollama and the 9b, the router service, the preload and the server service |
| 5 | NUC | `nuc-kuma-service.sh` (after Node and Kuma are installed in the home folder, see `STEP-E.md`) | the outside observer |
| 6 | NUC | `nuc-fault-tests.sh` | the two fault tests Claude may run |
| 7 | both | `bench/speed_bench.py`, `evals/run.ps1 -ViaRouter`, `tests/faults/run_faults.py`, `tests/hands/run_tests.py` | **the proof:** each must meet its target |

**Not done yet:** a real rebuild on a blank machine. It needs a spare disk or a second machine.
Until it's been done once from these notes alone, missing steps can hide in "I did that by hand".
