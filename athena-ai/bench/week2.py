"""Speed week 2: one fixed set of everyday requests, timed end to end through Athena's real server.

    python bench/week2.py LABEL [--kinds chat,action] [--rounds 2]

Each request is a new chat, sent the way the app sends it (SSH tunnel -> her server on the NUC,
server key, stream off), so the wait is what you'd wait. For each one it records:
  seconds    sending to the full reply
  brain      which brain answered (her trace's model and the router's choice)
  calls      brain calls (her trace's 'generate' steps) and tool calls
  hands      what the PC's hands log says happened (action, status)
Results go to bench/results/week2/LABEL.jsonl; the summary (p50, p95 per kind, against the
targets in SPEED-PLAN.md) prints at the end. Every request is marked in test_windows.jsonl so
it stays out of the usage baseline and her memory.

Apps open and close on the PC while it runs (Notepad, Calculator), and the volume is muted and
unmuted.
"""
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import trace_request as T  # noqa: E402  (tunnel port, key, NUC trace reader, hands log reader)

CHAT = [
    "What's a good name for a grey cat?",
    "Explain what RAM does in two sentences.",
    "Give me one tip for sleeping better.",
    "What is 17 times 23?",
    "Tell me a short clean joke.",
    "What's the capital of Portugal?",
    "Suggest a quick dinner idea with chicken.",
    "How many days are in a leap year?",
]
# Fresh questions matter: the brain re-uses a prompt it has seen, so repeating a question is
# faster than real use. Each set is used once per run; --set picks which.
CHAT_SETS = {
    "a": CHAT,
    "b": ["Give me a name for a goldfish.", "What does a CPU do, in one sentence?", "One tip for drinking more water?",
          "What is 12 times 14?", "Tell me a fun fact about owls.", "What's the capital of Kenya?",
          "A quick lunch idea with eggs?", "How many weeks are in a year?"],
    "c": ["Suggest a name for a black dog.", "What is an SSD, in one sentence?", "One tip for staying focused?",
          "What is 19 times 21?", "Tell me a fun fact about octopuses.", "What's the capital of Chile?",
          "A quick snack idea without sugar?", "How many hours are in a week?"],
    "d": ["Name for a white rabbit?", "What does a GPU do, in one sentence?", "One tip for a tidy desk?",
          "What is 13 times 27?", "Tell me a fun fact about penguins.", "What's the capital of Ghana?",
          "A quick breakfast idea with oats?", "How many minutes are in a day?"],
}
ACTION = [
    "open Notepad",
    "close Notepad",
    "open Calculator",
    "close Calculator",
    "mute the volume",
    "unmute the volume",
]
TARGETS = {"chat": 3.0, "action": 8.0, "chat_nuc": 30.0, "action_nuc": 30.0}
OUT = Path(__file__).resolve().parent / "results" / "week2"
NUC_TEST_WINDOWS = "~/.openjarvis/test_windows.jsonl"


def mark_memory_window(t0: float, t1: float, label: str) -> None:
    """Keep these chats out of her nightly memory (the NUC's test_windows.jsonl)."""
    line = json.dumps({"start": t0 - 5, "end": t1 + 5, "why": f"speed week 2: {label}"})
    subprocess.run(T.SSH + [T.NUC, f"cat >> {NUC_TEST_WINDOWS}"], input=line + "\n", text=True,
                   creationflags=T.NO_WINDOW)


NUC_TRACE = r'''
import json, sqlite3, sys
t0 = float(sys.argv[1])
c = sqlite3.connect("file:/home/athena/.openjarvis/traces.db?mode=ro", uri=True)
row = c.execute("select trace_id from traces where started_at >= ? order by id limit 1", (t0 - 2,)).fetchone()
if not row:
    print("{}"); sys.exit()
steps = [dict(zip(("i", "type", "dur", "meta", "out"), r)) for r in c.execute(
    "select step_index, step_type, duration_seconds, metadata, output from trace_steps "
    "where trace_id = ? order by step_index", (row[0],))]
for s in steps:   # keep the token counts, not the text
    try:
        o = json.loads(s["out"] or "{}")
        s["out"] = json.dumps({"prompt_tokens": o.get("prompt_tokens"), "completion_tokens": o.get("completion_tokens")})
    except (ValueError, AttributeError):
        s["out"] = "{}"
print(json.dumps({"steps": steps}))
'''


def nuc_trace(t0_nuc: float) -> dict:
    r = subprocess.run(T.SSH + [T.NUC, "python3", "-", str(t0_nuc)], input=NUC_TRACE, text=True,
                       capture_output=True, creationflags=T.NO_WINDOW)
    try:
        return json.loads(r.stdout or "{}")
    except ValueError:
        return {}


def _ttft(step: dict) -> float:
    try:
        return float(json.loads(step.get("meta") or "{}").get("ttft") or 0)
    except ValueError:
        return 0.0


def _tok(step: dict) -> int:
    try:
        return int(json.loads(step.get("out") or "{}").get("prompt_tokens") or 0)
    except ValueError:
        return 0


def one(question: str, kind: str, skew: float) -> dict:
    t0, t1, reply = T.ask(question)
    time.sleep(1.5)
    tr = nuc_trace(t0 + skew)
    steps = tr.get("steps", [])
    hands = [h for h in T.hands_events(t0, t1) if h.get("event") in ("act", "refused_off")]
    pc_calls = [c for c in T.ollama_calls(t0, t1) if c["path"] == "/api/chat"]
    return {"time": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t0)), "kind": kind, "q": question,
            "seconds": round(t1 - t0, 2),
            "brain": "PC" if pc_calls else "NUC",
            # Her trace records each brain call twice (the engine's step, then a copy with no
            # timings), so count only the ones with a first-token time.
            "calls": sum(1 for s in steps if s["type"] == "generate" and _ttft(s) > 0),
            "ttft": [round(_ttft(s), 2) for s in steps if s["type"] == "generate" and _ttft(s) > 0],
            "prompt_tokens": max([_tok(s) for s in steps if s["type"] == "generate"] or [0]),
            "tools": sum(1 for s in steps if s["type"] == "tool_call"),
            "pc_brain_seconds": round(sum(c["dur"] for c in pc_calls), 2),
            "hands": [f"{h.get('action')}:{h.get('status', h.get('event'))}" for h in hands],
            "reply": reply.replace("\n", " ")[:160]}


def pct(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    if not xs:
        return float("nan")
    k = (len(xs) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def summary(rows: list[dict]) -> str:
    out = ["| kind | brain | n | p50 s | p95 s | max s | target p95 | calls (median) | tools (median) |",
           "|---|---|---|---|---|---|---|---|---|"]
    groups: dict[tuple, list] = {}
    for r in rows:
        groups.setdefault((r["kind"], r["brain"]), []).append(r)
    for (kind, brain), rs in sorted(groups.items()):
        s = [r["seconds"] for r in rs]
        tgt = TARGETS[kind if brain == "PC" else f"{kind}_nuc"]
        p95 = pct(s, 0.95)
        out.append(f"| {kind} | {brain} | {len(rs)} | {pct(s, .5):.1f} | {p95:.1f} | {max(s):.1f} | "
                   f"≤ {tgt:g} {'✅' if p95 <= tgt else '❌'} | {statistics.median(r['calls'] for r in rs):g} | "
                   f"{statistics.median(r['tools'] for r in rs):g} |")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("label")
    ap.add_argument("--kinds", default="chat,action")
    ap.add_argument("--rounds", type=int, default=1)
    ap.add_argument("--sets", default="b", help="chat question sets, one per round, e.g. b,c")
    a = ap.parse_args()
    kinds = a.kinds.split(",")
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{a.label}.jsonl"
    skew = T.nuc_clock_ahead()
    tunnel = None
    if not T.listening(T.PORT):
        tunnel = subprocess.Popen(T.SSH + ["-N", "-L", f"127.0.0.1:{T.PORT}:127.0.0.1:8000", T.NUC],
                                  stdin=subprocess.DEVNULL, creationflags=T.NO_WINDOW)
        for _ in range(40):
            if T.listening(T.PORT):
                break
            time.sleep(0.25)
    rows, start = [], time.time()
    try:
        for rnd in range(a.rounds):
            for kind in kinds:
                chat = CHAT_SETS[a.sets.split(",")[rnd % len(a.sets.split(","))]]
                for q in (chat if kind == "chat" else ACTION):
                    r = one(q, kind, skew)
                    r["round"] = rnd + 1
                    rows.append(r)
                    with path.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(r, ensure_ascii=False) + "\n")
                    print(f"{r['kind']:6} {r['brain']:3} {r['seconds']:6.1f}s calls={r['calls']} tools={r['tools']} "
                          f"{','.join(r['hands'])[:40]:40} | {r['q']}", flush=True)
                    time.sleep(2)
    finally:
        if tunnel:
            tunnel.kill()
        if rows:
            mark_memory_window(start, time.time(), a.label)
    print()
    sys.stdout.reconfigure(encoding="utf-8")
    print(summary(rows))


if __name__ == "__main__":
    main()
