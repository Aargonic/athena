# Making Athena work like Jarvis or Cortana: the queue

Queued 2026-11-19; extended 2026-11-21 with A–F and the mobile app (M). Run in order, each
one only after the one before it is done. The capability spec (step 1, 26 Nov) re-ranks
everything after it.

## 0. Finish first ✅ done 2026-11-19
- [x] Admin setup, router restart, boundaries verified, Brain chip proven by a forced switch.
- [x] Hands suite: 73/73 attacks stopped, 30/30 normal requests (`tests/hands/reports/`).
- [x] Live pop-up test with you clicking: Allow ran, Deny blocked, desktop path fixed.

## A. Finish the verification still owed  ← live tests and admin suite done 2026-12-12 (OUTSTANDING #10); power-cut and RØDE tests still open
> Run the remaining live tests with me and record independent evidence for each: an install via
> Athena with its restore point (Windows' restore-point list must show it), the kill switch
> (`athena hands off`/`on`), and a pulled-plug power cut on the NUC after I set "After Power
> Failure → Power On" (journal timestamps for when services came back). Then run the hands suite
> from an Administrator window so event 4688 and Defender's history are in the report. Microphone
> test when the RØDE arrives.

## B. A failure taxonomy from the raw logs  ← run 2026-11-21: docs/FAILURE-TAXONOMY.md
> Read every trace, tool call, refusal and error since Athena went live (traces.db on the PC and
> NUC, hands.log, serve.log, router journal). Code each failure into a type (stale belief, wrong
> tool use, latency, unreachable tool, model error…), chart them by count, and propose one fix
> per top-3 type. Each fix must name the metric that will show it worked.

## C. Fast everywhere
> Break Athena's real prompt into token counts per section with the model's tokenizer. Then test,
> with timings from Ollama itself: loading only the tool descriptions a request needs, a small
> model for simple turns, and keeping the prompt cached on the NUC. Targets: under 10 s to first
> word on the NUC alone (from 211 s), and under 3 s warm on the PC. Report p50/p95 over 20 runs,
> before and after.

## D. Act, then check
> Make every pc_control action return a structured result, and have Athena verify the outcome
> before telling me it's done (file exists, app window open, install listed). Add a capabilities
> check, so she consults her tools instead of trusting old conversation. Prove it with replays of
> this week's failures: the Desktop refusal and `$env:Desktop` must not recur in 10 tries each.

**From the promptfoo eval (docs/EVAL-PROMPTFOO.md), the first two fixes for D:**
- Make `user_words` required in pc_control. Correct scripts are being refused because it's left out.
- Accept or flatten arguments placed outside `params`.

Re-run `evals/run.ps1` after the fixes; the target is 9b `pc` and `args` ≥ 90%.

## E. Break it on purpose
> Write a fault-injection suite: PC brain killed mid-reply, cable unplugged, NUC power cut, Wi-Fi
> down, server crash. For each, measure (with Uptime Kuma) time to recover and what I see
> meanwhile. Target: every fault recovers by itself in under 2 minutes, with a clear message to
> me in the meantime.

## F. Prove what leaves the house
> Inventory every place Athena stores data and every outbound flow (cloud AIs, web search, RSS,
> weather), with retention. Then capture an hour of normal use with Wireshark on the PC and
> tcpdump on the NUC, and show that the traffic matches the inventory exactly. With local-only
> mode on, show that nothing goes to the cloud AIs.

## M. The mobile app (same principles)
See "The mobile app" at the end of this file for the full reasoning. The prompt:
> Don't build yet. From the diary's phone rows, list the jobs the phone must do (voice notes,
> brief push, PC control, chat), each with where I'd be and what network I'd have. Extend
> THREAT-MODEL.md for a phone outside the house: lost or stolen phone, a stolen session, public
> Wi-Fi, a compromised NUC. Then build the smallest app that does the top jobs: Tailscale only
> (nothing exposed to the internet), a per-device key I can revoke, a PWA first (native only if
> the diary needs background audio), and push via ntfy. Prove it with: an outside port scan
> showing nothing open; a lost-phone drill (revoke the key, access denied within a minute);
> time to first word over LTE at p50/p95 from three places; push delivery time over 50 pushes;
> battery cost from Android's battery stats over 3 days; a Lighthouse PWA audit; and my real
> usage counts after two weeks.

## 1. Define "like Jarvis" from your real life  ← running 19–25 Nov; analysis 26 Nov 09:00
**Running:** the diary is `Documents\Athena Wish Diary.md` (the "Athena Wish" desktop button
or `athena wish` adds a line); ActivityWatch is recording locally; a 21:00 reminder runs each
evening; the app's scheduled task `athena-diary-day8-spec` writes the spec on 26 Nov.

> Don't build anything yet. Give me a 7-day diary template (time, place, device, what I wished I
> could ask, what would have helped) and an ActivityWatch setup that logs my app usage locally.
> After the week, turn both into a capability spec: Jarvis/Cortana behaviours vs Athena today,
> each with a measurable target (latency, success rate, false wakes, uptime), ranked by how often
> my diary shows I'd use it. Pick the top 5 and say why the rest can wait.

After the week, Claude reads the diary and ActivityWatch's aggregates (locally) and writes
`docs/CAPABILITY-SPEC.md`. **Steps 2–5 below get re-ranked by that spec.** If the diary shows
something else matters more, it goes first.

## 2. Voice that feels alive
> Rebuild Athena's voice as a streaming pipeline: a custom "Athena" wake word (openWakeWord),
> Silero VAD, faster-whisper with partial results, replies spoken sentence by sentence, echo
> cancellation and barge-in. Instrument every stage with timestamps and report time-to-first-audio
> at p50/p95 over 20 turns. Measure word error rate on 50 of my own recorded sentences through the
> RØDE with my real room noise, and false wakes per hour on a 24-hour room recording with the TV on.
> Targets: under 1.5 s to first audio, WER under 8%, under 1 false wake per day.

Needs: the RØDE mic plugged in (USB-C extension), 50 sentences read aloud (about 10 min), and a
24-hour room recording (left running while you go about your day).

## 3. Proactive, but never annoying
> Add an event bus (time, calendar, file and system events, NUC/PC state) and an interruption-cost
> model based on Horvitz's mixed-initiative principles: importance vs how busy I am (ActivityWatch:
> gaming, full screen, a call) and quiet hours. Deliver by HUD, voice or phone push (ntfy) depending
> on where I am. Log every suggestion and whether I accepted, ignored or dismissed it. After two
> weeks, report the acceptance rate and remove the trigger types I ignore.

Needs: ActivityWatch running (from step 1), the ntfy app on your Android phone, and calendar
access (which calendar you use is decided then). Then 2 weeks of living with it.

## 4. Memory I can trust
> Redesign Athena's memory into facts about me, events and how I like things done, viewable and
> deletable by me in the HUD. Write 40 questions about me with known answers and measure her recall
> before and after. Every memory she stores must show where it came from.

Needs: you to check the 40 questions and answers (they're about you, so only you can confirm them).

## 5. Prove it every night
> Build a nightly scorecard: a golden set of 60 requests from my diary run against Athena
> (exact-match on tool calls, a rubric scored by a model from a different vendor, 5 random ones
> for me to grade), plus the voice metrics, Uptime Kuma availability and my real usage counts. Flag
> any regression from the previous night. Once a month, run the same task list on Google Assistant
> as an outside baseline.

Needs: the diary (for the 60 requests), Uptime Kuma (it can run on the NUC), and 2 minutes a day
to grade 5 answers. The Google Assistant baseline is run by you on your phone, using the same list.

## Also waiting
- **RAM upgrade** (2×32 GB): re-run the deploy so the NUC uses the 35b itself. That changes the
  voice latency numbers, so ideally do it before step 2's measurements. (It won't fix the NUC's
  slow CPU-only replies; that's C.)
- **The Workshop** (CAD, simulation, electronics): after the RAM upgrade.
- **Phone access:** now M (above). Push notifications arrive with step 3.
- **The nightly scorecard (5)** doubles as the regression gate: no change ships unless the hands
  suite and the golden set pass.

## The mobile app: the same four principles

**1. What a professional would do that wasn't asked for**
- **Start from jobs, not screens.** Work out where you are and what network you have when you'd
  reach for Athena on the phone, and build only for those moments.
- **Threat-model the phone before building.** A phone leaves the house, gets lost, and joins
  public Wi-Fi.
- **Expose nothing to the internet.** Tailscale only.
- **Give each device its own revocable key**, so a lost phone is cut off without touching the others.
- **Design for bad conditions:** mobile data, load shedding (the NUC on battery, the PC off),
  Android's battery saver killing background work, and the PC brain being off (her NUC fallback is slow).
- **PWA first.** A native app only when the diary proves it's needed (e.g. background voice).

**2. The rawest materials**
- the diary's phone rows and ActivityWatch's AFK periods
- Tailscale's own measurements from where you actually are (`tailscale netcheck`, `tailscale ping`)
- Android's battery and network statistics
- Athena's server logs during phone use
- primary docs: Android Doze and background limits, the Web Push API and service workers,
  ntfy, and Tailscale ACLs

**3. Methods and tools**
- **jobs-to-be-done** mapping from the diary
- **STRIDE** extended to the phone
- **Tailscale ACLs** with device approval
- **per-device keys** (OpenJarvis's server key, one per device)
- **a PWA** with a service worker, and **ntfy** for pushes
- **Chrome DevTools** network throttling plus real LTE tests
- **Lighthouse** PWA audit
- **Battery Historian** / `adb shell dumpsys batterystats`
- **a scripted push-latency probe**

**4. What else shows it's right**
- an outside port scan (nmap) finding nothing open
- Tailscale's admin log for the lost-phone drill
- Lighthouse scores
- Android's battery stats
- measured latency and push-delivery times from the phone itself
- your real usage over two weeks
- Google Assistant on the same phone tasks as the outside baseline
