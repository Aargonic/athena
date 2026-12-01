"""How long Athena makes you wait in real use: a week (or any span) of real requests, measured.

    python bench/usage_baseline.py --since 2026-12-02 [--until 2026-12-09]

Reads, read-only:
- her server's traces (traces.db on the NUC): when each request started and ended, which tools
  it used, how many brain calls it took;
- the router's journal on the NUC: whether the PC's brain or the NUC's was in use at the time;
- Ollama's logs on the PC (server*.log) and the NUC (journal): when a brain had to be loaded
  ("loaded runners"), which is the long wait after it has been idle;
- the phone gateway's log on the NUC: which requests came from your phone.
Requests inside the windows in bench/results/test_windows.jsonl (my own test runs) are left out.

Writes bench/results/usage_baseline.md: numbers only (counts, seconds, tool names, hours of the
day), never message text, so it is safe to commit.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

NUC = "athena@192.168.50.2"
HERE = Path(__file__).resolve().parent
OUT = HERE / "results" / "usage_baseline.md"
TEST_WINDOWS = HERE / "results" / "test_windows.jsonl"
OLLAMA_LOGS = Path.home() / "AppData" / "Local" / "Ollama"
PC_TOOLS = {"pc_control", "system_info", "run_script", "gaming_pc", "lock_local", "capabilities"}

NUC_SCRIPT = r'''
import json, os, sqlite3, subprocess, sys
since, until = float(sys.argv[1]), float(sys.argv[2])
c = sqlite3.connect("file:" + os.path.expanduser("~/.openjarvis/traces.db") + "?mode=ro", uri=True)
traces = []
for tid, start, end, model in c.execute(
        "select trace_id, started_at, ended_at, model from traces where started_at >= ? and started_at < ?",
        (since, until)):
    gens, tools = 0, []
    for st, inp in c.execute("select step_type, input from trace_steps where trace_id = ?", (tid,)):
        if st == "generate":
            gens += 1
        elif st == "tool_call":
            try:
                tools.append(json.loads(inp).get("tool", "?"))
            except Exception:
                tools.append("?")
    traces.append({"start": start, "end": end, "model": model, "gens": gens, "tools": tools})
def journal(unit, pattern):
    out = subprocess.run(["journalctl", "-u", unit, "--since", "@%d" % (since - 86400), "--until", "@%d" % until,
                          "-o", "short-unix", "--no-pager", "-q"], capture_output=True, text=True).stdout
    return [(float(l.split()[0]), l) for l in out.splitlines() if pattern in l]
power = [(t, "ON" in l) for t, l in journal("athena-router", "power mode")]
loads = [t for t, _ in journal("ollama", "loaded runners")]
phone = []
p = os.path.expanduser("~/.openjarvis/logs/phone.log")
if os.path.exists(p):
    for line in open(p, encoding="utf-8"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if since <= e["at"] < until and e["path"] == "/v1/chat/completions":
            phone.append(e["at"])
print(json.dumps({"traces": traces, "power": power, "loads": loads, "phone": phone}))
'''


def nuc_clock_ahead() -> float:
    """Seconds the NUC's clock is ahead of this PC's (median of 3)."""
    diffs = []
    for _ in range(3):
        t0 = datetime.now().timestamp()
        nuc = float(subprocess.run(["ssh", NUC, "date +%s.%N"], capture_output=True, text=True, check=True).stdout)
        t1 = datetime.now().timestamp()
        diffs.append(nuc - (t0 + t1) / 2)
    return statistics.median(diffs)


def pc_loads(since: float, until: float) -> list[float]:
    out = []
    for f in OLLAMA_LOGS.glob("server*.log"):
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            if 'msg="loaded runners"' in line:
                m = re.match(r"time=(\S+)", line)
                if m:
                    t = datetime.fromisoformat(m.group(1)).timestamp()
                    if since - 600 <= t < until:
                        out.append(t)
    return sorted(set(out))


def pct(xs: list[float], p: float) -> str:
    if not xs:
        return "-"
    xs = sorted(xs)
    return f"{xs[min(len(xs) - 1, int(p * len(xs)))]:.1f}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", required=True, help="YYYY-MM-DD (local time)")
    ap.add_argument("--until", default=None, help="YYYY-MM-DD, default now")
    a = ap.parse_args()
    since = datetime.fromisoformat(a.since).timestamp()
    until = datetime.fromisoformat(a.until).timestamp() if a.until else datetime.now().timestamp()
    skew = nuc_clock_ahead()
    raw = subprocess.run(["ssh", NUC, "python3", "-", str(since + skew), str(until + skew)], input=NUC_SCRIPT,
                         capture_output=True, text=True, check=True).stdout
    d = json.loads(raw)
    fix = lambda t: t - skew  # NUC time -> PC time
    windows = []
    if TEST_WINDOWS.exists():
        windows = [json.loads(l) for l in TEST_WINDOWS.read_text(encoding="utf-8").splitlines() if l.strip()]
    power = sorted((fix(t), on) for t, on in d["power"])
    loads_pc, loads_nuc = pc_loads(since, until), [fix(t) for t in d["loads"]]
    phone = [fix(t) for t in d["phone"]]

    rows = []
    for t in d["traces"]:
        start, end = fix(t["start"]), fix(t["end"])
        if any(w["start"] <= start <= w["end"] for w in windows):
            continue
        on = [p for p in power if p[0] <= start]
        brain = "PC" if (on[-1][1] if on else True) else "NUC"
        tools = t["tools"]
        kind = "PC action" if PC_TOOLS & set(tools) else ("tool" if tools else "chat")
        loads = loads_pc if brain == "PC" else loads_nuc
        cold = any(start - 1 <= x <= end + 1 for x in loads)
        rows.append({"start": start, "secs": end - start, "brain": brain, "kind": kind, "cold": cold,
                     "gens": t["gens"], "tools": tools,
                     "phone": any(abs(p - start) < 3 for p in phone)})

    days = max(1.0, (until - since) / 86400)
    L = [f"# Usage baseline: {a.since} to {a.until or datetime.now().date().isoformat()}", "",
         f"Real requests: **{len(rows)}** over {days:.1f} days ({len(rows) / days:.1f} a day); "
         f"from the phone: {sum(r['phone'] for r in rows)}. "
         f"Test windows left out: {len(windows)}. NUC clock {skew:+.2f} s vs the PC (corrected).", "",
         "Seconds from sending to the full reply (the app shows the reply all at once, so this is the wait).", "",
         "| kind | brain | n | p50 | p95 | max | cold loads | brain calls (median) |", "|---|---|---|---|---|---|---|---|"]
    groups = defaultdict(list)
    for r in rows:
        groups[(r["kind"], r["brain"])].append(r)
    for (kind, brain), rs in sorted(groups.items()):
        s = [r["secs"] for r in rs]
        L.append(f"| {kind} | {brain} | {len(rs)} | {pct(s, .5)} | {pct(s, .95)} | {max(s):.1f} | "
                 f"{sum(r['cold'] for r in rs)} | {statistics.median(r['gens'] for r in rs):.0f} |")
    warm = [r["secs"] for r in rows if not r["cold"]]
    cold = [r["secs"] for r in rows if r["cold"]]
    L += ["", f"Warm requests p50 {pct(warm, .5)} s, p95 {pct(warm, .95)} s; "
              f"requests that had to load a brain first: {len(cold)}, p50 {pct(cold, .5)} s.", "",
          "**Tools used:** " + (", ".join(f"{k} {v}" for k, v in Counter(t for r in rows for t in r["tools"]).most_common())
                                or "none"), "",
          "**Requests by hour of day:** " + (" ".join(f"{h:02d}h:{n}" for h, n in sorted(
              Counter(datetime.fromtimestamp(r["start"]).hour for r in rows).items())) or "none"), ""]
    OUT.write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
