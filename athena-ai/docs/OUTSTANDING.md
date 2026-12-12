# Outstanding tasks (as of 12 Dec 2026)

Step-by-step for 1–10: STEP-BY-STEP-1-10.md. Gathered from JARVIS-PLAN.md, SPEED-PLAN.md, PHONE-ACCESS.md, MEMORY-TRIAL.md,
CAPABILITY-SPEC.md and the session notes. Ticked items are kept out; see git history.

## Running now
| # | Task | Who | When |
|---|---|---|---|
| 1 | ~~**Memory trial**~~ (finished) **Done 10 Dec** (Markdown file won: as accurate as Hindsight, 18x faster). Was: night 1 done (Hindsight 38/40). **Night 2 rescheduled for 10 Dec 01:00-06:00 SAST** (was lost: the NUC was off 4 Dec 12:59 – 6 Dec 10:56 UTC. ); runs the Markdown file and whole-history | me | check results 10 Dec |
| 2 | ~~**Usage-tracking week**~~ **Finished 9 Dec**: bench/results/usage_baseline.md. Only 8 real requests (all from the phone), so the baseline is thin; week 2 leans on the evals and timed test requests | you | 2–9 Dec; report runs 9 Dec 09:00 (needs the Claude app open) |

## Needs you (each is short)
| # | Task | Why | How |
|---|---|---|---|
| 3 | ~~**D.O.C.P. on**~~ **Done 12 Dec**: both sticks run at 3200 (were 2133). Was: in the PC's BIOS | PC RAM runs at 2133 instead of 3200; free speed (~51 → ~60 words/s) | BIOS: Ai Tweaker → Ai Overclock Tuner → D.O.C.P. **After 9 Dec**, so the week's numbers stay clean |
| 4 | ~~**Confirm the speed targets**~~ **Done 12 Dec**: confirmed as written in SPEED-PLAN.md (chat p95 ≤ 3 s, PC action ≤ 8 s, PC off ≤ 30 s, one load a day, eval ≥ 95%) | — | — |
| 5 | ~~**NUC RAM speed check**~~ **Done 12 Dec**: 2 x 32 GB at 3200 MT/s, so RAM speed isn't why the 9b came in under prediction. Was: | The 9b came in under prediction | `sudo dmidecode -t memory \| grep -i speed` on the NUC |
| 6 | ~~**Turn on the PC's clock sync**~~ **Done 12 Dec** (Set time automatically + Sync now; PC within 0.03 s of the NUC). Was: | The NUC already syncs (checked 4 Dec); the PC's Windows Time service is off, so the PC drifts | Settings → Time & language → Set time automatically (after 9 Dec) |
| 7 | ~~**Lost-phone drill**~~ **Done by you 11 Dec.** Was: once | Prove the phone can be cut off | PHONE-ACCESS.md, "Lost-phone drill" |
| 8 | ~~**Delete the old web shortcut** on the phone~~ **Done by you 12 Dec** | The app replaces it | long-press → Remove |
| 9 | ~~NUC BIOS: After Power Failure → Power On, then a pulled-plug test~~ **Done 8 Dec**: plug pulled 15:30 UTC, the NUC powered on by itself at 15:30:58, and the brain and all services were back by 15:31:23 | — | — |
| 10 | ~~**Owed live tests (A)**~~ **Done 12 Dec.** Install with restore point: event 8194 12:58:05 "Athena: before install WinDirStat.WinDirStat", WinDirStat 2.9.3 installed (after fixing the restore-point folder ACL). Kill switch: off → Hands refused and logged `refused_off`; on → Notepad opened 15:55:26 (after adding Store apps). Admin suite: `tests/hands/reports/report-20261212-160159.md`, 73/73 attacks, 30/30 normal, 4688 + Defender collected. Found and fixed on the way: false "done" claims (honesty guard in the router), hands.log chain broken at supervisor restarts | Done | — |
| 11 | ~~**Game test (E)**~~ **Done by you 11 Dec** (the PC's brain was already running, so the new no-start-during-a-game rule wasn't exercised). Was: ask Athena things while a game runs | The 35b slows badly under a game | any evening |
| 12 | **Microphone test** | Step 2 needs it | when the RØDE arrives |

## Me, after the tracking week (from 10 Dec)
| # | Task | Depends on |
|---|---|---|
| 13 | **Speed, week 2**: **run 12 Dec** (SPEED-PLAN.md, Week 2 results): PC actions, PC-off chats and actions meet targets; fresh chat p95 4.8 s vs 3 s. PC brain now kept loaded (freed for games) with a primer. Live replies built (app 1.5 + HUD): first words ~1 s; confirmed working by you on both 12 Dec | — |
| 14 | **Step 4, memory**: **built 10 Dec** (athena_memory.py folds each day's chats into MEMORY.md at 03:30, backups and undo). Left: facts/events/preferences with sources, view/delete in the app | — |
| 15 | **Re-run the wish diary week** with capture from the phone app (a wish button), since week 1 had too little data | — |
| 16 | **Uptime Kuma alerts to the phone** (ntfy) | step 3 |
| 17 | **Step F**: list every outbound flow, then prove it with a packet capture | — |
| 18 | **Phone app proofs (M)**: outside port scan, reply times over LTE, battery over 3 days | — |
| 19 | ~~**Remove the Hindsight test user**~~ **Done 12 Dec** (user, home folder and processes gone; Athena's services unaffected) | — |

## Later / waiting on something
| # | Task | Waiting on |
|---|---|---|
| 20 | Step 2: streaming voice, wake word "Athena", barge-in | RØDE mic (#12) |
| 21 | Step 3: proactive messages, push to the phone | step 2 |
| 22 | Step 5: nightly scorecard (golden requests, regression gate) | steps 3–4 |
| 23 | Email: inbox summary and drafts (never sends) | wish diary (#15) says it's wanted |
| 24 | The Workshop (CAD, simulation, electronics) | RAM is done; queued behind the steps above |
| 25 | Question 2, buying hardware | only if week 2 misses the targets; needs a plug-in power meter and your electricity rate |
| 26 | Web-page prompt-injection test | a public test page |
| 27 | PC Ollama (port 11434) has no password | low risk (cable-only); revisit in step F |
| 29 | ~~App loses replies when you leave it mid-answer~~ **Done 9 Dec**: installed, and proven on the phone (connection cut at 52 s, reply picked up 4 min later when you came back) | — |
| 30 | **Wake the PC from the NUC**: works (9 Dec, take 2: PC woke 8 s after the signal, from a normal Start → Shut down). Untested: after a full shutdown with Fast Startup off, and it can't work if the PC is switched off at the wall. To do: turn off "Wake on pattern match" on the PC's cable adapter (so only the wake signal can wake it); add it to the NUC voice listener and a phone-app tool | after 9 Dec |
| 31 | ~~Athena makes real files~~ **Done 9 Dec**: `make_file` (Word, Excel, PowerPoint into Documents\Athena, which syncs to OneDrive). Tested end to end through the phone route: Excel tracker with COUNTIF summary (19 s), Word guide (24 s), 5-slide deck (16 s). Phone download added (app 1.2: Files button and download buttons under replies; tested on the NUC). Proven on the phone 9 Dec (Files list, and a file she made by voice downloaded 4 s later). Next: pictures (local image model) | — |
| 32 | **Voice on the NUC** (athena_listen.py, athena-listen service): **working 9 Dec**. "Athena, switch on the PC" said in the room woke the PC within ~5 s while it was off. Wake word = speech that starts with "Athena" (written down by faster-whisper base, ~0.75 s). **Knows your voice (9 Dec):** athena_voice.py enrol = 12 sentences -> voiceprint (numbers only, no audio kept); you 0.66-0.85 vs Athena's voice <=0.06, accept from 0.45; other voices ignored and logged "unknown_voice". Calibration: mic gain 24 -> 32 dB (listen.json mic_gain), 87/93 words right with whisper base. **Room replies on the monitor (9 Dec, proven):** athena_speaker.pyw (PC logon) plays her voice on the default speakers while the PC is on; "Athena, what time is it in London?" accepted at 0.56, answer text 1.7 s, spoken ~25 s later (Kokoro on the NUC CPU makes the whole reply first: 16 s of speech). HUD mic button uses the NUC's mic (bdc23eb). Voiceprint learns from clear commands; near misses ask again. **Sentence by sentence (c93e0dd):** her voice started 4.5 s after the command (was ~25 s): reply 1.0 s, first sentence made in 3.5 s (it was 12 s long). Left: shorter spoken answers / cut a long first sentence at a comma; live test with another real person/TV; a speaker (then set "out" in ~/.openjarvis/listen.json for spoken replies); measure false wakes over a day with the TV on; a trained "Athena" wake word (openWakeWord) if whisper costs too much CPU or false-wakes | you: speaker |
| 28 | SQL learning kit | parked by you; needs your work database type and one report's query |
| 33 | ~~Saved Instagram posts~~ **Done 11 Dec**: 1,661 saves in the NUC library (athena_saves.py), sorted by her brain into topics and a to-do note, interests in USER.md from counts (athena saves digest). Left: the 5-question test (you), re-export every month or two. Was: **Saved Instagram posts in Athena's library**, and learning from tutorials safely: plan in docs/PLAN-SAVES-AND-TUTORIALS.md (Instagram's own JSON export → monthly notes on the NUC, captions read slowly read-only; youtube-to-agent: build Athena's own version with yt-dlp + faster-whisper + her brain with no tools, or fence theirs in) | you: request the Instagram export (Saved, JSON) |
| 34 | **Athena's new look**: the Sentinel hologram, conversation on the left, status cards and "hide chat" / "show chat" are **live on the PC since 10 Dec** (also said in the room); hide/show tried by you 11 Dec. **Phone app 1.4 built 11 Dec** (same look, her hologram, tabs Chat / To-do / Watch later from GET /v1/saves; served at /Athena.apk). **Installed by you 12 Dec**; hologram turned to face you (-8°, app 1.4.1 and the PC). 1.4.1 installed by you 12 Dec. Left: say what else to change; the reels graphics in the same style | me: reels graphics |
| 35 | **The PC's brain starts itself when needed** (11 Dec): the router asks Hands (`brain_on`) and waits up to 20 s; not during a Steam/Epic game; `BRAIN_STAYS_OFF` file in .openjarvis keeps it off. A saved-post question went 491 s -> 9 s. Left: a live game test (#11) | — |
| 36 | **Library searches trimmed** (11 Dec): 160-word passages; each message's automatic lookup capped at 3 passages / 450 words / score 7. Watch whether she misses library facts she used to find | — |
| 37 | **Claude chats in her library** (12 Dec): athena_chats.py turns Claude Code sessions (this PC) and claude.ai chats (Memex capture, or claude.ai's export zip in Downloads) into notes in ~/AthenaFiles/Claude chats (only what was said; tools/thinking left out; secrets masked); scheduled task "Athena chats to library" daily 22:00. Memex capture runs from the Startup folder; the Memex extension is paired in Vivaldi. Chats from the Claude desktop/phone apps are only captured when opened in Vivaldi or by clicking Backfill again | you: click Backfill now and then |
