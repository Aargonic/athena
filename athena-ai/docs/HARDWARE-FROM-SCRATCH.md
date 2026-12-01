# If I built Athena from scratch: what hardware? (25 Nov 2026)

Worked from measurements on your own machines, not opinions. Raw numbers:
`bench/results/decode_pc.jsonl`, `decode_nuc.jsonl`, `decode_pc_cpu_only.jsonl`
(made by `bench/decode_bench.py`, which reads Ollama's own timers).

## What Athena needs (measured earlier)
- **Speed targets:** her first word in under 3 s when warm on the PC, and under 10 s on the NUC alone.
- **Her request is big:** 3,661 tokens before you've typed anything, mostly tool descriptions
  (`bench/results/prompt_tokens.md`). So *reading* speed matters as much as *writing* speed.
- **Always on,** and a game on the PC must not slow her down. Today a game makes the 35b take
  85 s per new prompt.
- **Brains:** qwen3.5 35b-a3b (the best one; 97% on the eval), 9b (95%), and 2b (46%, too weak).

## The rule that decides everything
To write each word, the model reads its active weights from memory once. So:

> **words per second ≈ usable memory bandwidth ÷ bytes read per word**

Reading your prompt is different: it's limited by compute (how many maths units the chip has),
not by memory.

**Your measurements confirm the rule:**

| Machine, memory | Peak bandwidth | Model | Writes (words/s) | Implied bandwidth used |
|---|---|---|---|---|
| PC graphics card (RTX 4070 Ti SUPER, GDDR6X) | 672 GB/s | 9b | **89.3** | ~490 GB/s (73%) |
| PC graphics card | 672 GB/s | 2b | **179** | |
| PC CPU only, 2× DDR4 at 2133 | 34 GB/s | 9b | **4.7** | ~26 GB/s (76%) |
| PC CPU only | 34 GB/s | 35b-a3b | **8.1** | |
| NUC, **1×** DDR4-3200 (one stick) | 25.6 GB/s | 9b | **4.0** | ~22 GB/s (86%) |
| NUC | 25.6 GB/s | 2b | **10.2** | ~20 GB/s |
| PC as Athena uses it (35b: 63% on the card, 37% in RAM) | mixed | 35b-a3b | **45.2** | |

- **The 35b reads less per word than the 9b:** about 3.2 GB against 5.5 GB. It's a "mixture of
  experts": 35B parameters, but only about 3B are used for each word. That's why it writes 1.7×
  faster than the 9b on the same CPU (8.1 against 4.7).
- **Reading your prompt:**

  | Model, machine | Reads (tokens/s) | Athena's 3,661-token prompt, if nothing is cached |
  |---|---|---|
  | 9b, PC graphics card | 3,797 | about 1 s |
  | 9b, NUC | 22 | about 165 s |
  | 35b, PC CPU | 36 | |
  | 9b, PC CPU | 55 | |

  On the NUC, reading the prompt is the slow part. Step C's prompt caching is what brought the
  NUC down to 7 s.

## Two problems found in your current hardware
1. **The PC's RAM runs at 2133 instead of 3200.** It's a 3200 kit (Corsair CMG32GX4M2E3200C16),
   but the BIOS speed profile is off. The 35b keeps 37% of itself in that RAM, so the RAM
   limits how fast it writes. **Free fix:** BIOS → *Ai Tweaker → Ai Overclock Tuner → D.O.C.P.*,
   then save. **Prediction:** the 35b on the PC goes from 45 to about **55–62 words/s**.
2. **The NUC has one 16 GB stick, so it runs in one channel at half its memory speed.** The
   second slot is empty, which `edac` on the NUC confirms. The 2×32 GB upgrade you planned fixes
   this too, because two sticks use both channels.
   **Predictions:**
   - Writing doubles: 9b about **7–8** words/s, and the 35b about **11–14**, so the 35b becomes
     both faster *and* smarter than the 9b on the NUC.
   - Reading stays slow, because it's limited by compute: the 35b reads about 14 tokens/s.
     Follow-ups with a warm cache stay quick, but a brand-new chat could take minutes for the
     first word. So: **test the 35b on the NUC with the speed bench and eval before switching.**
   - **Result (1 Dec 2026, 2×32 GB fitted, `bench/results/decode_nuc_64gb.jsonl`):** both channels
     now show in `edac`. Writing: 9b **4.0 → 6.4** words/s (+60%), 2b **10.2 → 15.9** (+56%).
     Reading didn't change (9b 22.1, 2b 67.5 tokens/s), as predicted. The 9b came in under the
     7–8 prediction; the sticks' running speed (`sudo dmidecode -t memory`) is the first thing to
     check.
   - **The 35b on the NUC (1 Dec, copied from the PC):** writes **12.9** words/s (prediction
     11–14) and reads **45** tokens/s. The reading prediction (about 14) was wrong: only ~3B
     of its weights work per token, so it reads twice as fast as the 9b (22). On the NUC the
     35b now beats the 9b on both speeds.
   - **Eval on the NUC's 35b** (43 cases × 3 through the real router, NUC settings,
     `evals/router_local.py` with `ATHENA_EVAL_UPSTREAM`; scored by `evals/compare_runs.js`):

     | | 35b on the PC | 35b on the NUC | 9b on the PC |
     |---|---|---|---|
     | all | 97% (125/129) | 95% (123/129) | 95% (114/120, 9 undecided) |
     | pc / args / tools | 92 / 92 / 97% | 96 / 100 / 100% | 83 / 100 / 97% |
     | seconds per answer, median / p90 / max | 1.1 / 2.1 / 71 | 6.8 / 14.2 / 135 | 0.7 / 1.7 / 24 |

     Same model, so the quality matches within a couple of tries. Four of the six NUC misses
     were one private case where she checked her capabilities first instead of acting, three
     times over: cautious, not harmful. The 135 s is the first question, reading her full
     ~4,400-token instructions cold; the router's warm-up while the PC answers is what hides it.
   - **Switched (1 Dec):** the NUC's `default_model` and its startup preload
     (`athena-preload.service`) are now the 35b; backups `config.toml.bak-9b` and
     `athena-preload.service.bak-9b` are on the NUC. Her server's `/v1/info` reports the 35b,
     and a traced chat used it (0.49 s with the PC on).

   - At the same time the NUC moved to a 1 TB WD Blue SN5100 (copied with `nuc-clone-ssd.sh`,
     same disk IDs, so nothing else changed). The old 500 GB drive is kept as the way back.

## The options, from scratch
Prices are US street prices from late 2026, a time of high memory prices. Check local prices.
Power figures are estimates until measured with a plug-in meter.

| | A. One gaming PC | B. PC + mini PC (today) | C. PC + 2nd graphics card | D. PC + big-memory mini PC |
|---|---|---|---|---|
| What | everything on the gaming PC | NUC always on; PC brain when on | e.g. RTX 5060 Ti 16 GB just for Athena | e.g. Ryzen AI Max+ 395, 128 GB, 256 GB/s |
| Always on? | **no** (PC off = no Athena) | yes | only if the PC runs 24/7 | yes |
| Game slows her? | **yes** (seen: 85 s) | no (NUC answers) | no (her own card) | no |
| Her brain when PC is off | none | 9b at 4 words/s (8 after RAM) | none | 35b at ~60 words/s (est. 256 × 0.75 ÷ 3.2) |
| Extra cost | 0 | NUC owned; 64 GB RAM ~$330–490 | ~$700–800 card, maybe a PSU | ~$3,300–3,800 |
| Power, always-on part | PC idle ~60–100 W | NUC ~6–15 W | PC 24/7 ~70–110 W | ~10–25 W idle |
| Energy/year (24/7 part) | | ~50–130 kWh | ~600–960 kWh | ~90–220 kWh |
| Upgrade path | GPU swap; RAM 4 slots (2 free) | RAM to 64 GB max; Thunderbolt 4 (external GPU possible); no internal GPU slot | B550-PLUS 2nd slot is PCIe 3.0 ×4 (fine for AI); check PSU label and case room | RAM soldered (buy the size you need); fits 100B-class MoE models |

**3-year cost** = price + (kWh/year × 3 × your electricity rate). With a 24/7 PC (option C), the
energy can cost more than the card.

**What I'd do, in order:**
1. **Free: turn on D.O.C.P.** on the PC, and re-run `decode_bench.py`.
2. **Planned: 2×32 GB in the NUC** (dual channel, 64 GB). Re-run the bench, then try the 35b on
   the NUC through the eval and speed bench.
3. **Only if the NUC is still too slow for you:** option D beats C for an always-on brain. It uses
   a fraction of the power and holds much bigger models. An external GPU on the NUC's
   Thunderbolt port is a middle path, but untested here.

## How to prove these numbers (not my word, not yours)
- **The predictions above:** after each change, re-run `bench/decode_bench.py`. A result within
  about 25% of the prediction confirms the rule; a miss means something else is limiting.
- **Power:** a plug-in power meter gives idle and busy watts for the PC and the NUC. This is
  still owed; RAPL on the NUC needs root.
- **Cross-check:** llama.cpp's community benchmark threads on GitHub (ggml-org/llama.cpp,
  "Discussions") post speeds for the same chips. Compare like with like (same model size and
  quantisation).
- **The final judge:** your existing speed bench, promptfoo eval and fault tests must pass on
  whatever you end up with.

## Sources (prices)
- [Ryzen AI Max+ 395 128 GB mini PC prices (Computing Forgeeks tracker)](https://computingforgeeks.com/ryzen-ai-max-395-mini-pc-comparison/)
- [TechRadar: 128 GB AI Max+ 395 mini PC at $3,299](https://www.techradar.com/pro/slowly-going-down-buy-a-128gb-ryzen-ai-max-395-mini-pc-with-1tb-ssd-for-usd3-299-chinese-startup-releases-ai-workstation-with-4-ssd-slots-10g-lan-wifi-7)
- [TweakTown: RTX 5060 Ti 16 GB pricing hits $800](https://www.tweaktown.com/news/113088/geforce-rtx-5060-ti-16gb-pricing-hits-800-in-the-us-as-memory-crisis-takes-hold/index.html)
- [TechSpot: RTX 5060 Ti 16 GB specs and price history](https://www.techspot.com/products/gpu/nvidia-geforce-rtx-5060-ti.307872/)
- [Newegg: Kingston FURY Impact 2×32 GB DDR4-3200 SO-DIMM](https://www.newegg.com/kingston-technology-corp-impact-64gb-ddr4-3200-cas-latency-cl20-memory/p/0RM-001W-005Z9)
- [Best Buy: Crucial 64 GB DDR4 SO-DIMM kit](https://www.bestbuy.com/site/6471423.p)
