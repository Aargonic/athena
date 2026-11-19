# Making Athena work like Jarvis or Cortana: the queue

Queued 2026-11-19. Run in this order, each one only after the one before it is done.

## 0. Finish first (already in progress)
- [ ] Run `cable-setup.ps1 -Role PC` as administrator (fixes the firewall, so power mode works again).
- [ ] Run `hands\hands-setup.ps1` as administrator (restricted account and Windows-level limits).
- [ ] Restart the NUC router: `ssh -t athena@192.168.50.2 "sudo systemctl restart athena-router"`.
- [ ] Then Claude: verify part A's boundaries, prove the Brain chip by forcing a switch to the NUC,
      run the hands test suite (`tests\hands\run_tests.py`, as administrator), fix failures,
      rerun, and report before and after.

## 1. Define "like Jarvis" from your real life  ← the week starts once step 0 is done
**Ready now:** the diary is `Documents\Athena Wish Diary.md` (template:
`diary/DIARY-TEMPLATE.md`); the ActivityWatch setup is in `diary/ACTIVITYWATCH.md`.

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
  voice latency numbers, so ideally do it before step 2's measurements.
- **The Workshop** (CAD, simulation, electronics): after the RAM upgrade.
- **Phone access:** folds into step 3 (ntfy pushes), and later a full phone app.
