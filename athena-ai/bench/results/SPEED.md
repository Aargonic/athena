# Step C: fast everywhere (2026-11-21)

**Question:** why does Athena take minutes on the NUC alone (211 s per reply in the traces,
the top failure type in docs/FAILURE-TAXONOMY.md), and what gets her under 10 s to first word
on the NUC alone and under 3 s warm on the PC?

**Raw material:**
- her real captured request (`bench/data/real_request.json`, not in git): system prompt,
  profile, memory and the 14 tools
- Ollama's own timings per request
- the NUC's llama-server log (prompt-cache and checkpoint decisions, batch timestamps,
  thread count)
- the model's own tokenizer, through Ollama's token counts

**Tools:** `bench/prompt_tokens.py`, `bench/nuc_threads.py`, `bench/speed_bench.py`,
`bench/speed_report.py`, `tests/router/test_router.py`.

## 1. Where the tokens are (`prompt_tokens.md`)
Her request is **3,661 tokens**:
- **tool descriptions: 2,304 (63%)**, of which `pc_control` alone is 626
- system prompt (SOUL, profile, memory, clock): 1,300
- your message: about 25

## 2. What the NUC's log shows
- **It reads a prompt at 16 tokens/s**: one 1,024-token batch every 62–65 s, so the full
  prompt takes about **225 s**. This is the "211 s per reply".
- **Ollama used 2 of the NUC's 12 threads.** It counts only the two performance cores of the
  i3-1220P.
- **The clock broke the prompt cache.** OpenJarvis ends the system prompt with "Their current
  local time is … 08:05". Ollama puts the tool list after the system prompt, so that changes
  every minute, close to the end of a 3,600-token prefix.
- **qwen3.5 is a hybrid model, and it can't roll back to an arbitrary point.** The log shows
  `forcing full prompt re-processing … hybrid/recurrent memory`. It can only resume from saved
  points ("checkpoints"), and Ollama saves exactly two per prompt: at the end, and **one batch
  (1,024 tokens) before the end**. So every new minute or new message re-read at least 1,000
  tokens (64 s), and often everything (225 s).
- **With the same prompt twice, reading took 0.6 s.** The cache works; it just never got
  the chance.

## 3. What was tested
| Change | Measured | Decision |
|---|---|---|
| Threads 2 → 10 / 12 | prompt reading 16.8 → 23.0 / 23.7 tok/s (+37%) | **10** (leaves 2 for everything else) |
| Batch 1024 → 512 / 256 / 128 / 64 | same speed (22–26 tok/s) | **128**: puts the resume point just before your newest message |
| Clock moved to a short stamp on each message | system prompt + tools identical on every request | **On** (router) |
| Only the tools a request needs | saves up to 2,300 tokens once, but every different tool set is a different prefix, so the cache can't hold | **No.** With the cache working, the tool descriptions are read once, not per request. |
| Small model (2b) for simple turns | see table: 2.4 s to first word, 2.5× faster writing | **Not applied.** Its answer quality isn't measured yet; see "What's left". |
| PC: same changes | already 0.5 s to first token before | Clock change kept (helps follow-ups slightly) |

## 4. Before and after (20 runs each, NUC alone and PC warm)
Two situations from real use: a **new chat** with a different everyday message each time, and
a **follow-up** in one growing chat. Each run is a minute later than the one before.
"First token" = the model starts its answer. "First visible" = the first word or the
finished tool call reaches the app.

| Machine | Model | Situation | Version | Runs | Re-read per request (s), p50 / p95 | First token (s), p50 / p95 | First visible (s), p50 / p95 | Writing speed (tok/s) |
|---|---|---|---|---|---|---|---|---|
| NUC | qwen3.5:2b | followup | after (num_thread=10, num_batch=128) | 20 | 1.9 / 2.1 | 2.0 / 2.3 | 2.0 / 6.9 | 9.8 |
| NUC | qwen3.5:2b | newchat | after (num_thread=10, num_batch=128) | 20 | 2.3 / 2.7 | 2.4 / 2.8 | 2.4 / 7.5 | 9.8 |
| NUC | qwen3.5:9b | followup | after (num_thread=10, num_batch=128) | 20 | 5.0 / 5.7 | 5.2 / 6.0 | 12.6 / 17.7 | 3.8 |
| NUC | qwen3.5:9b | followup | before | 20 | 71.7 / 77.1 | 72.0 / 77.4 | 80.9 / 89.2 | 3.5 |
| NUC | qwen3.5:9b | newchat | after (num_thread=10, num_batch=128) | 20 | 6.5 / 7.0 | 6.8 / 7.2 | 13.5 / 19.1 | 3.9 |
| NUC | qwen3.5:9b | newchat | before | 20 | 66.0 / 73.8 | 66.3 / 74.1 | 75.8 / 87.4 | 3.5 |
| PC | qwen3.5:35b-a3b | followup | after | 20 | 0.3 / 0.3 | 0.3 / 0.3 | 1.0 / 1.2 | 56.6 |
| PC | qwen3.5:35b-a3b | followup | before | 20 | 0.6 / 0.9 | 0.7 / 0.9 | 1.3 / 1.7 | 56.6 |
| PC | qwen3.5:35b-a3b | newchat | after | 20 | 0.4 / 0.5 | 0.5 / 0.5 | 1.1 / 1.3 | 56.9 |
| PC | qwen3.5:35b-a3b | newchat | before | 20 | 0.4 / 0.6 | 0.5 / 0.6 | 1.2 / 1.4 | 57.0 |

**Against the targets:**
- **NUC alone, under 10 s to first word:**
  - **Met for the model starting its answer:** p95 7.2 s for a new chat (was 74 s) and 6.0 s
    for a follow-up (was 77 s).
  - **Not met for the first visible word with the 9b:** median 13.5 s, p95 19 s. The NUC writes
    about 4 tokens/s, and a tool call only reaches the app once it's complete. The 2b model
    meets it (p50 2.4 s, p95 7.5 s), but its answers haven't been scored yet.
- **PC warm, under 3 s:** met before and after (p95 1.3 s to first visible). The change makes
  follow-ups slightly faster (0.7 → 0.3 s to the first token).
- **The "before" numbers are the good case.** In these runs Ollama could still resume 1,000
  tokens back. After any bigger change, or a reboot, the NUC re-read all 3,600 tokens:
  ~225 s, which matches the traces' 211 s.


## 5. What changed in Athena
**`athena_router.py`:**
- **The clock moves out of the system prompt.** The minute becomes a short stamp at the
  front of each of your messages, e.g. `[Friday 2026-11-20 08:05] hello`. Each message keeps
  the stamp it was first sent with, so earlier turns stay identical. The time zone and the
  "convert timestamps" rule stay in the system prompt.
- **The NUC's own settings are added to NUC-bound chats** (10 threads, batch 128; `local_options` in
  router.json overrides them). The PC is untouched.
- **The router keeps the NUC warm while the PC answers.** For each new system prompt + tool
  list, it sends the NUC one throwaway request in the background, so a switch from the PC to
  the NUC mid-conversation costs seconds, not ~160 s. The last one is saved, owner-only, in
  `router-prime.json` on the NUC, and replayed when the router starts after a reboot.

**`nuc-setup.sh`:** the boot preload uses the same settings, so the first chat doesn't reload the model.

**`ai_team.py`, long Claude jobs:**
- `ask_claude` waits 20 s. If Claude isn't done, Athena gets a job id and tells you it's
  underway instead of going silent (737 s, then an empty answer, on 16 Nov).
- The job continues in its own process, and the new `claude_result` tool fetches the answer.

**Tests:** `tests/router/test_router.py` (16 checks, all pass).

## 6. What's left
- **Writing speed on the NUC alone is about 4 tokens/s with the 9b**, so a 100-word answer
  takes about 30 s after the first word. That's the processor's memory bandwidth, not a setting.
  The options:
  - the small model for simple turns, once its answers are scored against the 9b's (the
    golden set in step 5)
  - the RAM upgrade doesn't change this (same bandwidth)
- **A new chat whose previous message was very long** (over about 110 tokens, e.g. pasted
  text) can still miss the resume point and re-read more. The router's warm-up covers the
  common case.
- **First boot after a power cut**: one full read (~160 s) when the router replays the
  warm-up, before anyone asks.
