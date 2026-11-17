# Athena: one AI that commands your Claude plus a free team of cloud AIs

A personal AI, with a personality inspired by Cortana from Halo, built on [OpenJarvis](https://github.com/open-jarvis/OpenJarvis).
You talk only to Athena. She runs locally on your PC and calls in your own
Claude, Gemini, Groq or OpenRouter when a job needs research, code or a second
opinion. She then merges their answers into one reply. Nothing costs extra:
Athena runs on your PC, Claude runs through the Claude Code app on your
existing Claude plan, and the rest use free tiers with no credit card.

```
You ──► Athena (local model, memory, personality)
           ├── ask_claude      → YOUR Claude via Claude Code: code, projects, your files
           ├── ask_gemini      → research, long documents, Google search
           ├── ask_groq        → code, reasoning (OpenAI's open gpt-oss model)
           ├── ask_openrouter  → extra opinions (NVIDIA's 550B Nemotron, free)
           └── ask_all         → all of them at once, compared side by side
```

| File | What it does |
|---|---|
| `SOUL.md` | Athena's personality, plus the rules for when to use each AI. |
| `USER.md` | Who you are, including your callsign. **Fill this in.** |
| `MEMORY.md` | Facts she always knows. She adds to it herself. |
| `config.toml` | Local model, tools, voice and agent settings. |
| `ai_team.py` | The connector (an MCP server) that talks to Claude Code, Gemini, Groq and OpenRouter. |
| `athena.ps1` | The launcher behind the `athena` command and the desktop shortcut. |
| `install.ps1` | Copies everything into `%USERPROFILE%\.openjarvis\` and adds the `athena` command and desktop shortcut. |

## Setup (Windows, PowerShell)

1. **Install OpenJarvis.** Answer **N** to the analytics question if you don't
   want usage data sent.
   ```powershell
   irm https://open-jarvis.github.io/OpenJarvis/install.ps1 | iex
   ```
2. **Get free API keys** for the AIs you want. Any subset works, and none
   asks for a credit card. Don't add billing, and you can never be charged.
   - Gemini: https://aistudio.google.com/apikey
   - Groq: https://console.groq.com/keys
   - OpenRouter: https://openrouter.ai/settings/keys

   Free tiers have daily limits (OpenRouter's is about 50 questions a day).
   When a model runs out, the connector tries the next model, then Athena
   uses the other AIs.

   **Your Claude:** no key needed. Log Claude Code in once with your Claude
   account (needs a Pro or Max plan). In PowerShell, run `claude`, type
   `/login`, finish the sign-in, then type `/exit`. Athena's Claude requests
   count toward your plan's normal usage limits.
3. **Save the keys** (you only need to do this once):
   ```powershell
   setx GEMINI_API_KEY "..."
   setx GROQ_API_KEY "gsk_..."
   setx OPENROUTER_API_KEY "sk-or-..."
   ```
   Then **close and reopen PowerShell** so the keys load.
4. **Install Athena** from this folder:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\install.ps1
   ```
5. **Set your callsign** in `%USERPROFILE%\.openjarvis\USER.md` and pull her brain
   (`qwen3.5:35b-a3b`, ~22 GB; use `qwen3.5:9b` on smaller PCs, see Customizing):
   ```powershell
   ollama pull qwen3.5:35b-a3b
   ```
6. **Open a new PowerShell window** and use the `athena` command (or the
   Athena shortcut on your desktop):

   | Command | What it does |
   |---|---|
   | `athena` | Start chatting. Starts Ollama if needed and skips the setup questions. |
   | `athena voice` | Chat by voice: press Enter, speak, then pause. Needs the voice add-on below. |
   | `athena gui` | Chat in a browser window (only reachable from this PC). Same tools as the terminal. |
   | `athena brief` | Morning brief: Johannesburg weather plus world, tech and South Africa headlines, read aloud. `athena brief text` skips the voice. |
   | `athena library` | Update the searchable library of your own documents. Re-run after adding files. |
   | `athena repair` | Reinstall the voice and PDF add-ons (after re-running the OpenJarvis installer). |
   | `athena check` | Show which AIs on her team are connected. |
   | `athena local` | Local-only mode ON: nothing is sent to any cloud AI, until you turn it off. |
   | `athena cloud` | Local-only mode OFF. |
   | `athena status` | Show whether local-only mode is on. |

Try: *"Athena, have Groq review this function…"*, *"Research the best budget
3D printers and compare what all three AIs think"*, or *"Help me plan my app project."*

## Customizing
- **Which model each AI uses:** set `CLAUDE_MODEL`, `GEMINI_MODEL`,
  `GROQ_MODEL` or `OPENROUTER_MODEL` with `setx`. Otherwise each uses a
  strongest-first list and moves down it when a model is retired or hits its
  free limit: Groq tries `openai/gpt-oss-120b`, `qwen/qwen3.8-27b`, then
  `llama-3.3-70b-versatile`, and OpenRouter tries NVIDIA's
  `nemotron-3-ultra-550b-a55b:free`, then `openrouter/free`.
- **Claude and your files:** Claude may only use the folders listed in
  `%USERPROFILE%\.openjarvis\claude-folders.txt` (plus `AthenaWork`, its own
  scratch folder). Add one full path per line to allow more. It changes files
  only when you tell Athena it may, and it can never run commands. `ask_all`
  leaves Claude out to save your Claude limits.
- **Her library:** `athena library` indexes the folders in
  `%USERPROFILE%\.openjarvis\library-folders.txt`. Only documents are read
  (notes, Word, PDF, code), never photos, videos, logs or anything that looks
  like a password file. `skip: <folder>` lines leave out app folders. It all
  stays on your PC, and she uses it automatically when you ask about your files.
- **Web search and personal details:** OpenJarvis blocks web searches in a
  conversation once something like an email address or phone number shows up
  in it (for example from your CV), so personal details can't leak into search
  queries. If she says search is blocked, start a fresh chat.
- **Her brain:** `default_model` in `config.toml`. `qwen3.5:35b-a3b` (default)
  is smart but needs a 16 GB GPU and 32 GB RAM, and the first reply takes ~2
  minutes while it loads. `qwen3.5:9b` is faster; `qwen3.5:4b` suits smaller PCs.
- **When she calls each AI:** edit the "Your team" section of `SOUL.md`.
- **Voice:** OpenJarvis already understands speech (faster-whisper). For her to
  talk back, it needs the Kokoro voice add-on (a few GB, mostly PyTorch).
  `athena repair` installs it, and must be re-run after the OpenJarvis
  installer, which removes it. Change her voice with `voice_id` in `config.toml` (`af_heart`, `af_bella`,
  `af_nicole`, `bf_emma`, …).

## The NUC: Athena's always-on home

The NUC runs Athena all the time. When the gaming PC is on, she automatically
uses its faster brain over a direct Ethernet cable ("power mode"); when it's
off, she uses the NUC's own brain. You never switch anything by hand.

```
NUC (always on) ──direct cable, 192.168.50.x──► gaming PC (when on)
  athena_router.py sends each chat to the PC's 35b brain if it answers,
  otherwise to the NUC's own brain. Only the NUC can reach the PC's brain.
```

1. **Cable:** plug the cable into both machines. On **each** one, open
   PowerShell **as Administrator** in this folder and run:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\cable-setup.ps1 -Role PC    # on the gaming PC
   powershell -ExecutionPolicy Bypass -File .\cable-setup.ps1 -Role NUC   # on the NUC
   ```
   The PC run prints its **MAC address**; note it down for step 3. For waking
   the PC from sleep or off, also turn on *Wake on LAN* / *Power On By PCI-E*
   in the PC's BIOS.
2. **Bring your profile along:** on the gaming PC run `athena export`, then copy
   this whole `athena-ai` folder to the NUC (OneDrive or a USB stick).
3. **Install on the NUC:** in a normal PowerShell window in the copied folder:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\nuc-setup.ps1
   ```
   It installs OpenJarvis if needed, picks the NUC's brain from its RAM
   (32 GB+ → `qwen3.5:35b-a3b`, otherwise `qwen3.5:9b`), installs Athena, sets
   up power mode, asks for the PC's MAC and your free keys, and makes Athena
   start on standby at every sign-in. **Run it again after a RAM upgrade** to
   move to the bigger brain.
4. Sign in to Claude Code on the NUC once: `claude`, then `/login`.

On the NUC: `athena power` shows whether power mode is on. Ask Athena *"is my
gaming PC on?"* or *"wake my gaming PC"*.

**One mouse and keyboard:** install **PowerToys** on both machines and turn on
**Mouse Without Borders**. Because the cable is a private link, add the other
machine under *IP address mapping* (on the PC: `NUC-NAME 192.168.50.2`; on the
NUC: `PC-NAME 192.168.50.1`) so it uses the cable.

**Memories live on each machine.** What Athena learns on the NUC stays on the
NUC. Run `athena export` again (on the machine with the newer memories) and
re-run the installer on the other to copy them across.

## Privacy
Chats stay on your PC, *except* questions Athena sends to Claude, Gemini,
Groq or OpenRouter. Those go to that company, and free tiers may use what you send to
improve their models (Google says so for Gemini's free tier).

**Local-only lock:** say "keep this local" and Athena calls `lock_local`.
From then on the connector itself refuses to send anything to any cloud AI,
whatever she tries, until Athena restarts or you run `athena cloud`. Athena
can switch the lock on but never off. For a lock that also survives restarts,
run `athena local` yourself. The one limit: Athena has to notice the phrase
and call the lock. If you want to be certain, run `athena local` *before*
you share anything private.

The personality is an original write-up inspired by Halo's Cortana. It is not
official Halo material, and it contains no game dialogue or assets.
