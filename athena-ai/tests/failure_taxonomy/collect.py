"""Collect Athena's raw failure data from one machine's traces.db (run on the PC and on
the NUC) and print it as JSON: every trace with its tool calls, tool results, latency and
answer, so failures can be coded by type. Reads only; stdout only.

    python collect.py [path-to-traces.db]
"""

import json
import os
import sqlite3
import sys

db = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/.openjarvis/traces.db")
c = sqlite3.connect(db)
out = []
for tid, q, res, model, t0, lat, toks in c.execute(
        "select trace_id, query, result, model, started_at, total_latency_seconds, total_tokens "
        "from traces order by started_at"):
    steps = []
    for typ, dur, inp, outp in c.execute(
            "select step_type, duration_seconds, input, output from trace_steps where trace_id=? order by step_index",
            (tid,)):
        try:
            i = json.loads(inp or "{}")
        except ValueError:
            i = {}
        try:
            o = json.loads(outp or "{}")
        except ValueError:
            o = {"raw": outp}
        if typ == "tool_call":
            steps.append({"type": "tool", "tool": i.get("tool"), "args": i.get("arguments"),
                          "ok": o.get("success"), "result": str(o.get("result") or o.get("content") or "")[:600],
                          "seconds": round(dur or 0, 1)})
        elif typ == "generate":
            steps.append({"type": "generate", "seconds": round(dur or 0, 1),
                          "prompt_tokens": o.get("prompt_tokens"), "completion_tokens": o.get("completion_tokens")})
    out.append({"id": tid, "time": t0, "query": (q or "")[:300], "answer": (res or "")[:600], "model": model,
                "latency": round(lat or 0, 1), "tokens": toks, "steps": steps})
print(json.dumps(out, ensure_ascii=False))
