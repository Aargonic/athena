# Athena's failures, by type (step B, 2026-11-21)

**Data:**
- every trace since Athena went live (16–19 Nov): 70 conversations and 44 tool calls,
  21 of them on the PC and 49 on the NUC
- `hands.log` (991 lines)
- the NUC's server log and router journal
- Athena's own answers

Each trace was read and coded by hand (open coding); latency comes from the traces
themselves. Reproduce with `tests/failure_taxonomy/collect.py` and `code_failures.py`. The
raw data stays out of git because it contains your conversations.

**Caveats:**
- **The sample is small.**
- **Most traces come from testing.** Only **16 of the 70 requests were typed by you**.
- **Latency includes your think time** for actions that needed a pop-up approval.
- **Traces record the model Athena *asked for* (9b), not the one that answered.** That's
  often the PC's 35b; see finding 5.

## The headline
- **14 of your 16 requests had at least one failure.**
- Your requests: **median reply 30 s; 90th percentile 401 s; slowest 737 s.**

## Count by type
```
LATENCY   21  #####################  (yours: 8)  over 30 s to the answer
SELF       9  #########              (yours: 3)  wrong belief about her own abilities
SYS        8  ########               (yours: 4)  our own pipeline bugs (all fixed since)
ARGS       6  ######                 (yours: 6)  wrong tool arguments
PRIVACY    3  ###                    (yours: 0)  privacy filter rewrote a legitimate request
EMPTY      2  ##                     (yours: 2)  empty or abandoned answer
PERSONA    1  #                                  wrong callsign ("Chief"; fixed 16 Nov)
FAB        1  #                                  claimed a Groq answer without calling Groq
EXTERNAL   1  #                                  Gemini had no live data
```
Several requests have more than one code. The 8 SYS failures were already fixed during the
week (the path mapping, the brief's `jarvis.cmd` truncation, the suite's own rate limit), so
the top unresolved types are **LATENCY, SELF and ARGS**.

## The top 3, each with one fix and the metric that proves it

### 1. LATENCY: 21 traces, your median 30 s
**Where the time goes:**
- **Cold model loads**, about 65 s each (bench/results/FINDINGS.md).
- **The NUC answering alone on its processor**: 421 s for "Reply with one word".
- **Long Claude jobs** that block the whole reply: 737 s, then an empty answer.

**Fix (= step C plus one addition):**
- the measured settings and the app's pre-warm, already applied
- tool descriptions loaded only when needed, a small model for simple turns, and the prompt
  cached on the NUC
- **new:** long tool jobs (Claude builds) run in the background with an immediate "working on
  it" reply, instead of blocking the conversation

**Metric:**
- your time to first word at p95: under 10 s on the NUC alone, under 3 s warm on the PC
- **zero empty answers**
- every Claude job over 30 s acknowledged within 5 s

Measured from traces over 20 runs per case.

### 2. SELF: 9 traces (wrong beliefs about her own abilities)
Two patterns:
- **Refusing without trying** (6 traces):
  - "Claude can't read URLs" (4 times; when she did try, it worked apart from the privacy
    filter)
  - "Desktop is never allowed" (stale from earlier in the chat)
- **Blaming the wrong cause** (2 traces): "rate limits" or "filters" when it was really the
  taint guard.

**Fix (= step D):**
- **A capabilities check:** her tools report what's currently allowed and *why* a call failed.
- **A rule:** a past failure is not a capability fact; try once before refusing, unless it's
  dangerous.
- **Clearer error messages** that name the real cause (taint guard, privacy filter, rate limit).

**Metric:** replay her four stale-belief prompts (Desktop, Claude URL, home folder, web search
after private data) 10 times each in fresh *and* polluted chats. **0 refusals without a tool
call**, and every failure explanation matches the real cause in the log.

### 3. ARGS: 6 traces, all yours
- She used `~`/`$HOME`/`$env:USERPROFILE`, which in the restricted runner meant `athena-hands`
  (fixed 19 Nov).
- She used `$env:Desktop` instead of `$Desktop` (tool description fixed 19 Nov).
- She used `[Environment]::GetFolderPath`, which the parser refuses.
- She left out `user_words` once.

**Fix (= step D):**
- **Structured results:** tool results carry a machine-readable `fix:` hint the model can act
  on (e.g. `use $Desktop`).
- **Examples:** `pc_control`'s description gets one worked example per common job.
- **A self-check:** the nightly scorecard includes 20 representative scripting requests.

**Metric:** **first-try success ≥ 90%** on those 20 requests. Today it's 2 of 9 of your
scripting requests (nuc41–48).

## Smaller findings worth fixing soon
4. **PRIVACY (3).**
   - **What happens:** OpenJarvis's `BoundaryGuard` redacts IP addresses in anything sent to
     cloud tools, so Claude received `[REDACTED:ipv4_address]` instead of a URL. It's a
     privacy feature working as designed, but it fails silently.
   - **Fix:** when it redacts, the tool result should say so, and private LAN addresses meant
     for local tools shouldn't be sent to a cloud teammate in the first place.
   - **Metric:** a redaction is always reported to you.
5. **Traces record the wrong model.**
   - **What happens:** every NUC trace says `qwen3.5:9b`, even when the PC's 35b answered (the
     router rewrites the model).
   - **Fix:** store the router's `last_reply` model in the trace.
   - **Metric:** the trace model matches the router journal for 20 replies.
6. **FAB (1, the most serious kind).** On 16 Nov she reported "a fun fact from Groq" without
   calling Groq. The SOUL rule added that day hasn't failed since, but nothing checks it.
   - **Fix:** a nightly check that every claimed tool result has a matching tool call in the
     trace (part of step 5's scorecard).
   - **Metric:** 0 unmatched claims.
7. **EMPTY (2).** Both on your requests, both after very long waits. Fixed by item 1's
   background jobs.

## How this re-ranks the queue
**C (speed) and D (act, then check) carry the top three failure types**, so they should come
first after A. The 26 Nov capability spec can still re-rank, but these failures already
happened to *you*.
