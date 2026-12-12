# Usage baseline: 2026-12-02 to 2026-12-09

Real requests: **8** over 7.0 days (1.1 a day); from the phone: 8. Test windows left out: 6. NUC clock +0.68 s vs the PC (corrected).

Seconds from sending to the full reply (the app shows the reply all at once, so this is the wait).

| kind | brain | n | p50 | p95 | max | cold loads | brain calls (median) |
|---|---|---|---|---|---|---|---|
| chat | PC | 6 | 6.6 | 90.5 | 90.5 | 0 | 2 |
| tool | PC | 2 | 68.6 | 68.6 | 68.6 | 0 | 4 |

Warm requests p50 31.3 s, p95 90.5 s; requests that had to load a brain first: 0, p50 - s.

**Tools used:** web_search 2

**Requests by hour of day:** 12h:1 13h:5 17h:2
