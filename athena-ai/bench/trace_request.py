"""Follow one real request through every part of Athena, with timings.

    python bench/trace_request.py "How much free space is on my C drive?"

Sends the question the way the app does (SSH tunnel -> her server on the NUC, server key), then
collects what each part logged during that request:
- her server's own trace (traces.db on the NUC): each model call and tool call, with durations
- the brain router's log (systemd journal on the NUC)
- the PC brain's log (Ollama server.log on this PC): each /api/chat call and how long it took
- the hands log on this PC: any PC action, its check and its result
and prints one timeline, plus where the time went. Read-only apart from the one question.
"""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

NUC = "athena@192.168.50.2"
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8"]
PORT = 8021
KEY = (Path.home() / ".openjarvis" / "server.key").read_text(encoding="utf-8").strip()
OLLAMA_LOG = Path.home() / "AppData" / "Local" / "Ollama" / "server.log"
HANDS_LOG = Path.home() / ".openjarvis" / "logs" / "hands.log"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

NUC_TRACE = r'''
import json, sqlite3, sys
t0 = float(sys.argv[1])
c = sqlite3.connect("file:/home/athena/.openjarvis/traces.db?mode=ro", uri=True)
row = c.execute("select trace_id, model, engine, started_at, ended_at, total_tokens, total_latency_seconds "
                "from traces where started_at >= ? order by id limit 1", (t0 - 2,)).fetchone()
if not row:
    print("{}"); sys.exit()
steps = [dict(zip(("i", "type", "ts", "dur", "meta", "inp"), r)) for r in c.execute(
    "select step_index, step_type, timestamp, duration_seconds, metadata, substr(input, 1, 300) "
    "from trace_steps where trace_id = ? order by step_index", (row[0],))]
print(json.dumps({"trace": dict(zip(("id", "model", "engine", "start", "end", "tokens", "latency"), row)),
                  "steps": steps}))
'''


def listening(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def ask(question: str) -> tuple[float, float, str]:
    # Ask for her server's own model (default_model in config.toml on the NUC, from /v1/info),
    # or set ATHENA_TRACE_MODEL to ask for a specific one.
    model = os.environ.get("ATHENA_TRACE_MODEL") or json.loads(urllib.request.urlopen(
        urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/info", headers={"Authorization": f"Bearer {KEY}"}),
        timeout=10).read())["model"]
    body = json.dumps({"model": model, "stream": False,
                       "messages": [{"role": "user", "content": question}]}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", data=body, headers={
        "Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    t0 = time.time()
    out = json.loads(urllib.request.urlopen(req, timeout=600).read())
    t1 = time.time()
    # Mark this as a test, so bench/usage_baseline.py leaves it out of real use.
    with (Path(__file__).resolve().parent / "results" / "test_windows.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"start": t0 - 2, "end": t1 + 2, "by": "trace_request"}) + "\n")
    return t0, t1, out["choices"][0]["message"]["content"]


def ollama_calls(t0: float, t1: float) -> list[dict]:
    """[GIN] 2026/11/25 - 15:15:24 | 200 |  2.31s | 192.168.50.2 | POST "/api/chat" (end time, local)."""
    rows = []
    pat = re.compile(r"\[GIN\] (\S+) - (\S+) \| (\d+) \|\s+(\S+) \|\s+(\S+) \| (\w+)\s+\"(\S+)\"")
    for line in OLLAMA_LOG.read_text(encoding="utf-8", errors="replace").splitlines()[-4000:]:
        m = pat.search(line)
        if not m or m.group(7) == "/api/version":
            continue
        end = datetime.strptime(f"{m.group(1)} {m.group(2)}", "%Y/%m/%d %H:%M:%S").timestamp()
        if t0 - 1 <= end <= t1 + 2:
            rows.append({"end": end, "dur": parse_dur(m.group(4)), "status": m.group(3),
                         "from": m.group(5), "path": m.group(7)})
    return rows


def parse_dur(s: str) -> float:
    total = 0.0
    for num, unit in re.findall(r"([\d.]+)(ms|µs|us|ns|m|h|s)", s):
        total += float(num) * {"h": 3600, "m": 60, "s": 1, "ms": 1e-3, "µs": 1e-6, "us": 1e-6, "ns": 1e-9}[unit]
    return total


def hands_events(t0: float, t1: float) -> list[dict]:
    out = []
    if not HANDS_LOG.exists():
        return out
    for line in HANDS_LOG.read_text(encoding="utf-8", errors="replace").splitlines()[-500:]:
        try:
            e = json.loads(line)
            ts = datetime.fromisoformat(e["time"]).timestamp()
        except Exception:
            continue
        if t0 - 1 <= ts <= t1 + 2:
            out.append({"ts": ts, **{k: e[k] for k in ("event", "action", "status") if k in e}})
    return out


def nuc_clock_ahead() -> float:
    """How far the NUC's clock is ahead of this PC's (median of 3), so both logs share one timeline."""
    offs = []
    for _ in range(3):
        a = time.time()
        n = float(subprocess.run(SSH + [NUC, "date +%s.%N"], capture_output=True, text=True,
                                 creationflags=NO_WINDOW).stdout)
        offs.append(n - (a + time.time()) / 2)
    return sorted(offs)[1]


def main() -> None:
    question = sys.argv[1] if len(sys.argv) > 1 else "How much free space is on my C drive?"
    skew = nuc_clock_ahead()
    tunnel = None
    if not listening(PORT):
        tunnel = subprocess.Popen(SSH + ["-N", "-L", f"127.0.0.1:{PORT}:127.0.0.1:8000", NUC],
                                  stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        for _ in range(40):
            if listening(PORT):
                break
            time.sleep(0.25)
    try:
        t0, t1, reply = ask(question)
    finally:
        if tunnel:
            tunnel.kill()
    time.sleep(1)
    trace = json.loads(subprocess.run(SSH + [NUC, "python3", "-", str(t0)], input=NUC_TRACE, text=True,
                                      capture_output=True, creationflags=NO_WINDOW).stdout or "{}")
    router = subprocess.run(SSH + [NUC, f"journalctl -u athena-router --since @{int(t0) - 1} --until @{int(t1) + 2} "
                                        "--no-pager -o short-unix -q"], capture_output=True, text=True,
                            creationflags=NO_WINDOW).stdout.strip().splitlines()

    ev = [(t0, "app", "question sent")]
    for s in trace.get("steps", []):
        meta = json.loads(s["meta"] or "{}")
        extra = f" first token {meta['ttft']:.2f}s" if meta.get("ttft") else ""
        what = s["type"] + (f" {json.loads(s['inp']).get('tool', '')}" if s["type"] == "tool_call" else "")
        ev.append((s["ts"] - skew, "server", f"{what} took {s['dur']:.2f}s{extra}"))
    for c in ollama_calls(t0, t1):
        ev.append((c["end"] - c["dur"], "PC brain", f"{c['path']} from {c['from']} took {c['dur']:.2f}s"))
    for h in hands_events(t0, t1):
        ev.append((h["ts"], "hands", " ".join(str(v) for k, v in h.items() if k != "ts")))
    for line in router:
        p = line.split(" ", 1)
        ev.append((float(p[0]) - skew, "router", p[1].split(": ", 1)[-1] if len(p) > 1 else line))
    ev.append((t1, "app", "reply received"))

    print(f"Question: {question}\nReply: {reply[:300]}\n(NUC clock {skew:+.2f}s vs this PC, corrected; "
          "the PC brain's log has 1 s resolution)\n")
    for ts, who, what in sorted(ev):
        print(f"+{ts - t0:7.2f}s  {who:9} {what}")
    total = t1 - t0
    model = sum(c["dur"] for c in ollama_calls(t0, t1) if c["path"] == "/api/chat")
    tools = sum(s["dur"] for s in trace.get("steps", []) if s["type"] == "tool_call")
    print(f"\nTotal {total:.2f}s = PC brain {model:.2f}s + tools {tools:.2f}s + everything else "
          f"{total - model - tools:.2f}s (server, router, network, NUC brain if it answered)")
    print(json.dumps({"question": question, "total": round(total, 2), "pc_brain": round(model, 2),
                      "tools": round(tools, 2), "steps": len(trace.get("steps", []))}))


if __name__ == "__main__":
    main()
