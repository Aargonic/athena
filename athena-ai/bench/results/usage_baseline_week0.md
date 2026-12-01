# Usage baseline: 2026-11-18 to 2026-12-01

Real requests: **280** over 13.8 days (20.3 a day); from the phone: 1. Test windows left out: 0. NUC clock +1.26 s vs the PC (corrected).

Seconds from sending to the full reply (the app shows the reply all at once, so this is the wait).

| kind | brain | n | p50 | p95 | max | cold loads | brain calls (median) |
|---|---|---|---|---|---|---|---|
| PC action | PC | 40 | 4.2 | 240.3 | 370.9 | 0 | 4 |
| chat | NUC | 10 | 6.6 | 905.4 | 905.4 | 0 | 2 |
| chat | PC | 212 | 0.2 | 69.2 | 210.5 | 2 | 2 |
| tool | PC | 18 | 20.9 | 582.4 | 582.4 | 1 | 4 |

Warm requests p50 0.3 s, p95 124.5 s; requests that had to load a brain first: 3, p50 80.4 s.

**Tools used:** pc_control 47, ask_claude 8, memory_search 8, gaming_pc 4, web_search 3, capabilities 2, ask_openrouter 1, ask_groq 1, ask_gemini 1

**Requests by hour of day:** 09h:2 11h:1 14h:16 15h:18 17h:3 18h:136 19h:41 20h:44 21h:19
