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
