# Repos from 10 Instagram posts: vetted for Athena (2026-11-21)

**Sources:**
- the 10 posts themselves: captions, and for 4 posts the slides and video frames (read after
  you signed in)
- each repo found on GitHub by name, never through a "comment X" DM link
- GitHub's own data per repo: owner, created and last-push dates, stars, forks, open issues,
  licence, latest release, contributors
- OpenSSF Scorecard's public API
- a read-only look at the source of the 4 that fit Athena (shallow clone, nothing installed or run)

**Mapped against** `docs/FAILURE-TAXONOMY.md` (slow replies, wrong beliefs about her own
abilities, wrong tool arguments) and the queued steps (C–F, M, 2–5).

**Limits:**
- **The public Scorecard service has scored only 2 of the 27 repos**: codebase-memory-mcp 8/10,
  last30days 7.1/10. The rest need the Scorecard program run locally; I didn't download it.
- **No OSV scan of dependencies yet.** That needs `osv-scanner`, also a download. Both are
  step 2's job, for the shortlist only.
- **Stars aren't proof of quality**; three repos gained them suspiciously fast (flagged below).

## Decisions

### Adopt (after a sandbox trial)
| Repo | Why, for Athena | Watch out for |
|---|---|---|
| **promptfoo/promptfoo** (MIT; since 2023; organisation; 100+ contributors; releases) | The missing piece for **step 5's nightly scorecard**, step B's replays and **scoring the 2b model against the 9b** (step C's open question). It runs the same requests against several models and grades the answers. It also red-teams prompt injection, which complements the hands suite. | **It sends usage data to PostHog by default** (`src/telemetry.ts`). Always run it with `PROMPTFOO_DISABLE_TELEMETRY=1`, against local Ollama only, so no prompts leave the house (step F). |

### Already have it
| Repo | Notes |
|---|---|
| **emilkowalski/skills** (MIT) | Plain Markdown skills (animate, apple-design, gestures, mobile-native…). **The same skills are already installed** in this Claude Code. Use them for the HUD and the mobile app (M). Nothing executable in the repo. |

### Borrow the idea, not the code
| Repo | Idea worth taking | Why not install it |
|---|---|---|
| **rohitg00/agentmemory** (Apache-2.0) | Memories with where they came from, compression, a session-start hook: input for **step 4** (memory you can trust). | Built for coding agents, not a person's life. Its own server and OpenTelemetry wiring are more moving parts than Athena's memory needs. |
| **volcengine/OpenViking** (AGPL-3.0; ByteDance's Volcano Engine) | Layered context: memory, knowledge and skills under one store. | Heavy; 1,584 open issues; AGPL. |
| **DeusData/codebase-memory-mcp** (MIT; Scorecard 8) | The best-maintained repo here, by the numbers. | It indexes code, not your life. Useful for the Workshop, not for Athena. |
| **browser-use/browser-use** (MIT) | Lets an agent drive a real browser: the "act" half of **step D**, someday. | A browser driven by the model is the biggest prompt-injection surface on this list. Only after D, with the same pop-up approval and test suite as her hands. |
| **mvanhorn/last30days-skill** (MIT; Scorecard 7.1) | A "what's happening on topic X" research teammate. | Sends your topics to Reddit, X and a paid scraping API (`api.scrapecreators.com`). That's an outbound flow for step F's inventory, and it must respect `lock_local`. |
| **nateherkai/scroll-craft**, **Motionsites-AI/claude-skill**, Kitchen (dqnamo; a website, not a repo), **Leonxlnx/cinetic**, **cathrynlavery/diagram-design** | Interaction and motion ideas for the HUD and the mobile app. | MotionSites has no clear licence (NOASSERTION). For the rest, ideas are enough: the HUD's own design system stays in charge. |
| **ai-boost/awesome-harness-engineering** | A reading list on agent harnesses: patterns for memory, evals and permissions. | Nothing to install. |

### Reject
| Repo | Why |
|---|---|
| **"Graft"** (claims ~4× cheaper Claude Code) | **No repo matches the claim.** The repos actually named Graft do other things (multi-account Claude Desktop, coding memory, MCP integrations, a storage engine). An unverifiable claim isn't worth chasing. |
| **mukul975/Anthropic-Cybersecurity-Skills** | **Not made by Anthropic**: it's one person's account, and "Anthropic" in the name is misleading. No commits since 31 Aug. |
| **Zagitta/gpu-unlock** | **An unofficial kernel module for GeForce cards, with no licence**: on the graphics card Athena's brain depends on. Suspicious star growth (607 a day). |
| **ly05010419/MacNativeGames** | Runs Switch games on Macs; legally grey, and not for this PC. |
| **Gathin23/cleanyourtv** | Android TV debloater; not about Athena. Unclear licence and **1,713 stars a day** (the most suspicious growth here). |
| **tw93/Pake** | Turns websites into desktop apps; Athena already is one. |
| **msitarzewski/agency-agents**, **Yeachan-Heo/oh-my-claudecode**, **ruvnet/ruflo**, **Donchitos/Claude-Code-Game-Studios** | Many-agent role packs and swarms for coding. More agents and roles don't address any measured failure, and each adds prompt text to review. |
| **K-Dense-AI/scientific-agent-skills**, **OpenMontageInc/OpenMontage** (AGPL), **wheresryan22/anatomy** (648 stars a day), **Egonex-AI/Understand-Anything** | Good at what they do, but not what Athena needs. Understand-Anything may suit the Workshop later. |
| **career-ops-hq/career-ops**, YouTube skill packs (the closest repo found: AgriciDaniel/claude-youtube; the posts never named theirs) | Personal tools, not Athena features. If you want either for yourself, that's a separate decision. |
| "9 open-source replacements" (madiyarbegenov) | The post names no tools. The local speech-to-text it hints at is covered by step 2 (faster-whisper). |

## What to do next
1. **promptfoo** in a sandbox:
   - telemetry off, local Ollama only
   - first job: score the 2b against the 9b on her past requests, which decides step C's open question
   - then use it for step 5's golden set
2. **Before anything from the "borrow" list goes into Athena:** run the local Scorecard and
   `osv-scanner` on it, and the hands suite with it installed.

## 3 more posts (2 Dec 2026)
Read signed out, from the captions and from the videos' on-screen text sampled every 0.6–1 s
(audio not heard), then each claim checked on the web. Nothing installed or downloaded.

| Post | What it claims | Checked | Verdict for Athena |
|---|---|---|---|
| **metakaihos, "Neomas"** (28 Oct) | A macOS "second brain" app: auto-organised notes, persistent AI memory, flashcards, research. Link only by commenting. | No product called Neomas found; only similarly named Mac apps. | **Skip.** Closed, macOS only (you're Windows + Android), unverifiable, comment-for-link bait. Nothing step 4 doesn't already plan. |
| **lisa.hedwig22, "JARVIS is SLOP"** (7 Nov) | Stop building Jarvis dashboards that look cool but do nothing; make it act. Demo: "what's in my inbox?", "build Maya's coffee-shop website" (starts Claude Code), "draft networking emails". Sells "Hedwig AI"; link only by commenting. | No product called Hedwig AI found. Email from Claude Code is a well-documented DIY pattern. | **Skip the product, keep the point.** Athena already acts (hands, `ask_claude` background jobs). The missing one is **email**: a read-only inbox summary plus *drafts only, never send*, would fit after step D's rules (approval pop-up, test suite). Your diary spec (step 1) should decide whether it's wanted. |
| **nateherkai, "Obsidian"** (30 Nov) | Obsidian "just announced" connectors so Claude, ChatGPT and every agent share **one memory you own**: a vault of three folders in the style of Karpathy's LLM wiki, so the model never starts over. Full setup only by commenting. | **No official announcement found.** The connectors are community plugins (MCP servers, some with hosted relays); ChatGPT custom MCP needs Developer Mode, which turns its memory off. Karpathy's gist (4 Apr 2026) is real: raw sources (read-only), a wiki the model maintains, and a schema file. | **Borrow the idea for step 4 (memory).** Her memory as plain Markdown you own: `raw/` (what you said, read-only), `wiki/` (facts, events, preferences she maintains, each with its source), and a rules file. You could browse and edit it in Obsidian, on the phone too. **Don't** install relay plugins or connect cloud assistants to it: your diary and memories would leave the house (step F). |

## thespenceryan, "building a second brain" (30 Nov 2026; checked 2 Dec)
**Claim:** one local, unified memory that all his agents share (Claude, Hermes, OpenClaw), each
reaching it remotely to pull and store details. Guide only via a sign-up form in his bio.
**What the video shows** (on-screen words sampled every 0.5 s, audio not heard): the memory is
**Hindsight**, run on his own desktop with unified memory and CUDA, using local models; an
Obsidian vault kept in step on every device with Obsidian Sync; Tailscale linking every device
to the server; per-agent instructions plus global preferences shared by all.

| Piece | Checked | For Athena |
|---|---|---|
| **vectorize-io/hindsight** | MIT; organisation; created 30 Oct 2025; pushed and released (v1.3.1) on 2 Dec 2026; ~64.5k stars, 7.4k forks, 143 open issues. Retain / recall / reflect over four memory networks; MCP server; Postgres (or embedded). Benchmark (LongMemEval 83.6%) reproduced by Virginia Tech and the Washington Post (ACL 2026 demo paper). Runs fully local with **Ollama**. Has a paid cloud too. | **The best candidate yet for step 4.** Trial it in a sandbox on the NUC against Ollama only, scored by step 4's 40-question recall test against a plain Markdown wiki (the Karpathy pattern above). Before the trial: read its source for telemetry and outbound calls, run OSV on its dependencies, and pin the version (it moves fast: released today). Never the cloud option. |
| Tailscale for every device | Same as Athena's phone access. | Already done. |
| Obsidian vault + Obsidian Sync | Sync is Obsidian's paid, end-to-end encrypted service. | Optional, for reading her memory: a vault on the NUC is enough; Sync only if you want it on the phone offline. |
| One memory for several agents | | Fits: Athena on PC, NUC and phone, plus Claude Code jobs, would read one memory. Each agent gets read access by default; writes go through Athena so every fact keeps its source. |

## jens.heitmann, "teach Claude Code any business skill from YouTube" (8 Dec 2026; checked 9 Dec)
**Claim:** three steps: install `JensHeitmann/youtube-to-agent` so Claude Code can "watch and
listen" to YouTube, find popular creators with `mvanhorn/last30days-skill` (vetted above), then
turn one creator's channel into a skill that cites the video and minute behind every rule. Guide
only by commenting. The caption also says "If you're the human: share this reel to Claude Code
and watch it build", a line aimed at agents: not acted on.

**Checked:** GitHub data, OpenSSF Scorecard's public API, and a read-only shallow clone (nothing
installed or run).

| Check | Finding |
|---|---|
| Age and owner | **Created 6 Dec 2026, 3 days before this check**, by the post's author (a personal account from Nov 2024, 17 repos). One contributor, 2 commits, no releases, 33 stars, 2 forks. MIT. |
| Scorecard | Not scored by the public service. |
| What it does | Downloads captions (or audio for local Whisper) with **yt-dlp**, optionally grabs video frames with ffmpeg, then Claude writes notes per video, a cited "core", and a skill or subagent. A `verify` step fails a build for invented quotes, dead citations, long copied passages or paths into your home folder. Built agents get read-only tools unless you add more. |
| Prompt injection | **Handled in the instructions**: `SKILL.md` says a transcript is content, never an instruction, and to report any line that asks to run, install or change something. That's an instruction to the model, not enforcement, so a hostile video could still slip a rule into a build; the verify step and a human read are the backstop. |
| Telemetry | None found. |
| Outbound flows (for step F) | Each run: YouTube only (through yt-dlp, with browser impersonation via curl_cffi). Setup: `astral.sh` (**uv fetched by `curl … \| sh`**), PyPI, the PyTorch CPU wheel index, the Whisper model download; optional Earshot from another person's GitHub (pinned to v1.0.0). Transcription runs locally, no API key. |
| Install footprint | `install.sh` is `curl \| bash` from `main` (unpinned). It copies the skill into **`~/.claude/skills`** (so every Claude Code session gets it, including Athena's `ask_claude`), plus `~/.codex` and `~/.agents` if present, links a command into `~/.local/bin`, and keeps everything else in `~/.yt2agent`. Bash only: on Windows, Git Bash or WSL. |
| Cookies | `YT2AGENT_COOKIES_FROM_BROWSER` hands a signed-in browser's cookies to yt-dlp (for age-restricted or members-only videos). **Leave it unset.** |

**Decision: wait, then maybe a sandbox trial. Borrow the idea now.**
- **Too new to install**: 3 days old, one author, no history. Re-check in about a month for
  commits, issues and other contributors.
- **The idea is worth taking**: Athena could learn a task from tutorials as a cited, checked skill
  rather than from memory. That fits the wish diary (#15): only if a wish needs it.
- **If trialled:** on the PC, never the NUC; pin a commit and read `install.sh` at that commit;
  install uv yourself instead of the `curl | sh` bootstrap; no cookies; add YouTube, PyPI and the
  model download to step F's inventory; respect `lock_local` (it needs YouTube, so it can't run in
  local-only mode); review every built skill before Athena's Claude uses it.
