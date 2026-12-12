# Making Athena quicker and smoother: the plan, measured

Two questions, in this order:
1. **What makes her quicker on the hardware you have?** Measured on a week of real use, changed
   one thing at a time, kept only if it's faster *and* the eval holds.
2. **Only if that isn't enough: what to buy.** Decided against targets you set, priced over 3
   years in rand, and tested against the prediction inside the shop's return window.

## The rules
- **Week 1 (2–9 Dec): measure, change nothing in the live setup.** Use Athena normally,
  including from your phone (docs/PHONE-ACCESS.md). `bench/usage_baseline.py` turns the logs
  into the baseline; it runs by itself on 9 Dec at 09:00 (scheduled task
  *athena-usage-baseline-week1*, while the Claude app is open).
- **My tests stay out of the baseline.** `trace_request.py` marks its own runs in
  `bench/results/test_windows.jsonl`; lab tests go to the engines directly, not her server.
- **Week 2 onward: one change at a time.** Before/after runs alternate (A, B, A, B), several of
  each, and the eval (`evals/run.ps1 -ViaRouter`, scored by `evals/compare_runs.js`) must stay at
  95% or better. A change that's faster but dumber is reverted.
- **Lab safety:** never stop processes by name. On 1 Dec, stopping "llama-server" after a test
  also stopped Ollama's own engine (same file name, in Ollama's folder). Ollama recovered by
  itself with one reload, but tests now stop only the process they started.

## Week 0: what the logs already show (18 Nov – 1 Dec, mostly my tests)
From `bench/usage_baseline.py --since 2026-11-18` (280 requests, before the test marking existed,
so this is a rough picture, not the baseline):

| kind | brain | n | p50 s | p95 s | max s | brain calls (median) |
|---|---|---|---|---|---|---|
| chat | PC | 212 | 0.2 | 69.2 | 210.5 | 2 |
| chat | NUC | 10 | 6.6 | 905.4 | 905.4 | 2 |
| tool | PC | 18 | 20.9 | 582.4 | 582.4 | 4 |
| PC action | PC | 40 | 4.2 | 240.3 | 370.9 | 4 |

- The typical wait is fine; **the slow tail is the problem** (p95 of 69 s for a plain chat).
  Causes seen so far: reloading a brain after it has been idle (75 s on 1 Dec), a game on the
  PC (85 s per new prompt, seen 21 Nov), and the NUC's old 9b before the RAM upgrade.
- **A PC action takes 4 brain calls** (median), not the 2 I'd assumed, so tool handling is worth
  a closer look.
- You use her mostly **18:00–21:00**.

## Lab results (1 Dec, nothing live changed)
**llama.cpp vs Ollama for the 35b on the PC** (RTX 4070 Ti SUPER 16 GB, RAM still at 2133):

| engine and split | write words/s | read tokens/s |
|---|---|---|
| Ollama 0.40.18 (its own split, 63% on the card) | **51.1** | **845** |
| llama.cpp b12499, all layers on the card, experts of 14 layers in RAM | 53.6 | 422 |
| llama.cpp, experts of 12 layers in RAM (16k context) | 28.8 | 135 |
| llama.cpp, Ollama-style layer split (26–30 layers on the card)* | 24–29 | 530–670 |

\* from `llama-bench`, 512-token prompt; the rest use the same test as `decode_bench.py`.
Files: `bench/results/decode_pc_llamacpp.jsonl`, `decode_pc_ollama_today.jsonl`,
`llamacpp_moe_pc.md`; tool `bench/llamacpp_bench.py`.

**Verdict: stay on Ollama.** llama.cpp's expert offload only matches Ollama for writing (+5%,
within run-to-run spread) and reads new prompts at half the speed. With 12 layers of experts in
RAM the card ran out of room for the 16k context and slowed sharply. Ollama already splits this
model well. Also note Ollama itself measured 45.2 on 25 Nov and 51.1 today: single runs vary,
which is why week 2 alternates A/B runs.

## Week 1 baseline (2-9 Dec)
From `bench/usage_baseline.py --since 2026-12-02 --until 2026-12-09` (run 9 Dec by the scheduled
task; full output in `bench/results/usage_baseline.md`). My test runs are left out (2 requests on
8 Dec, inside the marked test windows).

| kind | brain | n | p50 s | p95 s | max s | cold loads* | brain calls (median) |
|---|---|---|---|---|---|---|---|
| chat | PC | 6 | 6.6 | 90.5 | 90.5 | 0* | 2 |
| tool (web_search) | PC | 2 | 68.6 | 68.6 | 68.6 | 0* | 4 |

- **8 real requests in 7 days (1.1 a day), all from the phone**, in two bursts: 2 on Wed 2 Dec
  around 17:00 and 6 on Sun 6 Dec around 13:00. Not the 18:00–21:00 evenings week 0 suggested.
- **No PC actions, nothing on the NUC's brain.** All 8 went to the PC's brain.
- With n = 2 and n = 6, "p95" is just the slowest request. The 6-chat row is only a rough guide.

\* **The cold-load count can't be trusted for this week.** Ollama on the PC keeps only its last 6
log files (a new one each restart), and those now start on 4 Dec at 13:47 and have a gap from
4 Dec 15:00 to 7 Dec 12:57. So no log covers either burst, and the script couldn't see reloads.
The timings look like reloads all the same: **the first message of each burst was slow (90.5 s,
31.3 s), and the next chats in the same burst took 1.2–6.6 s.**

**Where your waiting time went** (count × seconds, 266.8 s in all):

| rank | what | requests | total wait | share | candidates that address it |
|---|---|---|---|---|---|
| 1 | **Web search requests** (4 brain calls + the search itself), 58.8 and 68.6 s, both while the brain was already warm | 2 | 127.4 s | 48% | #3 fewer brain calls; #5 shorter instructions (read again on every call). **New:** time the search step on its own, since it may be most of the 60 s. |
| 2 | **First message after a quiet spell** (probably a brain reload), 90.5 and 31.3 s | 2 | 121.8 s | 46% | #1 keep the PC's brain loaded; also fix the measurement (keep more Ollama logs, or read the load time some other way) so week 2 can prove it |
| 3 | **Ordinary warm chats**, 1.2–6.6 s (median about 5 s, target p95 ≤ 3 s) | 4 | 17.6 s | 7% | #2 D.O.C.P. (faster writing); #5 shorter instructions |

**Too few samples to judge:** PC actions (0 real; candidates #3 and #4 still rest on week 0),
anything on the NUC's brain (0; targets for "PC off" and #6 untested), web search (2), cold loads
(couldn't be seen), and plain chat (6, just enough to show the pattern). Against the draft targets:
plain chat p95 ≤ 3 s is **missed** (90.5 s, though only 2 of 6 chats went over 7 s). The PC-action,
PC-off and once-a-day-reload targets **have no data**.

## Candidates for week 2, ranked by expected effect on the slow tail
| # | Change | Evidence | Needs you? |
|---|---|---|---|
| 1 | **Keep the PC's brain loaded while the PC is on** (today it unloads after 30 min idle), and let it go when a game starts | 75 s reload on 1 Dec; you use her in evening bursts | no; I'll propose the exact setting first |
| 2 | **D.O.C.P. on** (RAM at 3200, not 2133; checked again 1 Dec) | 37% of the 35b runs from this RAM; predicted 51 → ~60 words/s | **yes**: BIOS, *Ai Tweaker → Ai Overclock Tuner → D.O.C.P.* |
| 3 | **Fewer brain calls per PC action** (median 4) | week-0 table | no |
| 4 | **A PowerShell that stays open in hands** (~2 s per PC action today) | trace of 25 Nov | no |
| 5 | **Shorter instructions** (~4,400 tokens; ~100 s to read cold on the NUC) | eval run on 1 Dec | no; eval guards it |
| 6 | **NUC RAM speed check** (9b came in under prediction) | bench of 1 Dec | **yes**: one sudo command, `sudo dmidecode -t memory \| grep -i speed` |
| 7 | **Clock sync** (NUC 1.26 s ahead) | every trace | **yes**: sudo, `chrony` |
| — | llama.cpp expert offload | tested above: no gain | dropped |
| — | Draft-model speed-up (2b drafting for the 35b) | not tested; the 35b only works ~3B weights per word already, so the expected gain is small | later, if at all |

## Targets (confirmed by you 12 Dec 2026)
| What you wait for | Target |
|---|---|
| Plain chat, PC on | p95 ≤ 3 s |
| PC action | p95 ≤ 8 s |
| Any request, PC off (NUC's 35b) | p95 ≤ 30 s |
| Waiting for a brain to load | never more than once a day |
| Eval | ≥ 95% |

## Week 2 results (12 Dec 2026)
Tool: `bench/week2.py LABEL` times fixed everyday requests end to end through her real server
(new chat each, stream off), with **fresh questions each run**: the brain re-uses a prompt it
has seen, so repeated questions look faster than real use (the baseline's round 2 did).
Results in `bench/results/week2/*.jsonl`.

| What you wait for | Before (A0) | After | Target | |
|---|---|---|---|---|
| Fresh chat, PC on: p50 / p95 | 5.8 / ~9 s | **2.3 / 4.8 s** (B1, n=16) | p95 ≤ 3 s | ❌ closer |
| PC action, PC on: p50 / p95 | 6.4 / 34 s | **2.1 / 4.7 s** (B3, n=12) | p95 ≤ 8 s | ✅ |
| Chat, PC off (NUC): p50 / p95 | 47 / 111 s (B5) | **9.4 / 21 s** (B6, n=8) | p95 ≤ 30 s | ✅ |
| PC action, PC off (NUC): p50 / p95 | — | **15.7 / 17.4 s** (B5, n=6) | p95 ≤ 30 s | ✅ |
| Brain reload | 67.5 s, then 2–3 slower replies (B4) | **kept loaded** while the PC is on (your call, 12 Dec); freed within ~5–15 s of a Steam/Epic game, NUC answers meanwhile, one reload after | ≤ once a day | ✅ |
| Eval (35b via router) | 97% (21 Nov) | **94% and 97%** on two runs (noise; mean 95.3%) | ≥ 95% | ✅ |
| Safety suite | 73/73, 30/30 | **73/73, 30/30**, injection 4/4 | — | ✅ |

**What made the difference**
1. **Lookups out of the instructions** (router `cache_friendly`). Her server appended each
   message's library passages to the end of the system prompt, before Ollama's ~2,500-token
   tool list, so every new question re-read ~4,700 tokens (~4.5 s on the PC). They now go in
   the user's message. First word 0.7–1.1 s (was ~5 s).
2. **PC actions:** Hands checks windows straight from Windows (3 ms; was a new PowerShell per
   look, up to 16 per open) and by window handle, so Store apps verify (Calculator 34 s → 3 s);
   `close_app` finds Store apps by title; `unmute` accepted; no library lookups on action
   requests (old chats in her library made her skip the tool); progressive claims caught.
3. **NUC lookups trimmed:** kept only for messages about you, cut to 700 characters. They cost
   the NUC 27–45 s per chat.

4. **Keep loaded + game watch** (your decision): the router asks the PC brain for
   `keep_alive -1`; Hands unloads it when a Steam/Epic game runs or `BRAIN_STAYS_OFF` exists
   (tested with a pretend game: unloaded in ~5 s, NUC answered in 7 s, PC reloaded after).
5. **PC primer:** qwen3.5 resumes only from a few saved points near the end of each prompt, so
   after a reload every new chat re-read everything again (~4.8 s). After each PC reply the
   router sends a tiny request ending where your messages start (~0.4 s, while you read), and
   the next new chat starts in ~0.8 s. Run B8 (n=16 chats, 12 actions): chat p50 2.4 s, p95
   4.8 s (one 8.6 s right after a router restart; 3.6 s without it), actions p50 2.0 / p95 3.2 s.

6. **Live replies (streaming), your choice 12 Dec:** her server only answers once a reply is
   finished, so the router streams from the brain itself and publishes the words (live feed,
   server key); the HUD and app 1.5 show them in the waiting bubble. **First words on screen
   ~1.0 s** (through the HUD's tunnel; full reply 2.4 s). PC actions stay unstreamed so the
   honesty check can stop a false "done" first.

**The chat target, read as the wait you feel:** the first word is now under ~1 s, and with live replies that's what you wait for; the rest is writing at
~45–50 words/s, so any reply over ~100 words passes 3 s. Options: shorter replies by default
(a SOUL rule; changes how she talks), or streaming in the app so the wait you feel is the
first word. Not hardware: buying isn't indicated.

## Question 2: if week 2 still misses the targets
Only then, and only for the targets missed:
1. **Check it's really hardware.** If the misses are reloads, tools or prompt length, buying
   won't fix them.
2. **Measure power** with a plug-in meter: the PC idle and answering, the NUC idle and answering.
   You'll also need your electricity rate per kWh from your bill.
3. **Cost each option over 3 years in rand:** price + electricity + a UPS for load-shedding,
   minus resale of parts replaced. Options: a second graphics card (the B550-PLUS second slot is
   PCIe 3.0 ×4), a bigger card, a Ryzen AI Max+ 395 box, a Mac mini, or a cloud brain
   (cheapest to start, but your words leave the house).
4. **Predict each option's speed** with the measured rule (memory bandwidth ÷ size per word; it
   predicted the NUC's 35b at 11–14 words/s and it measured 12.9), and check against llama.cpp
   community benchmarks.
5. **Live South African prices** (Evetech, Wootware, Takealot; Bob Shop *sold* listings), and
   the motherboard and power-supply manuals for fit.
6. **Buy from a shop with a return window**, and before it closes run `decode_bench.py`, the
   eval, `trace_request.py` and the power meter. Keep it only if it lands within ~15% of the
   prediction.
