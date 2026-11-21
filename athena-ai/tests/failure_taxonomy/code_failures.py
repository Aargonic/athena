"""Count Athena's failures by type from the raw traces (raw/*.json, collected by collect.py).

The per-trace codes below were assigned by reading every trace (open coding); latency is
computed from the data. Origin says who typed the request: "user" = you, "test" = test
harnesses and my own verification runs. Run: python code_failures.py
"""

import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Failure types
TYPES = {
    "LATENCY": "Slow reply (over 30 s to the answer)",
    "SELF": "Wrong belief about her own abilities (refused or blamed the wrong cause without trying)",
    "ARGS": "Wrong tool arguments (bad path, banned .NET call, missing user_words)",
    "SYS": "Our own pipeline bug surfacing (fixed since)",
    "PRIVACY": "Privacy filter rewrote a legitimate request (IP address redacted before Claude saw it)",
    "EMPTY": "Empty or abandoned answer",
    "FAB": "Claimed a tool result without calling the tool",
    "PERSONA": "Persona slip (wrong callsign)",
    "EXTERNAL": "A cloud teammate couldn't do it (no live data, quota)",
}

# Open coding of each trace: id -> (origin, [types], note)
CODES = {
    "pc08": ("test", ["PERSONA"], "called the user 'Chief' (SOUL rule added the same day)"),
    "pc09": ("test", ["FAB"], "gave 'a fun owl fact from Groq' with no ask_groq call"),
    "pc12": ("test", ["EXTERNAL"], "Gemini had no live data; search grounding quota"),
    "pc13": ("test", ["SELF", "SYS"], "blamed 'filters'; really the taint guard blocking web_search"),
    "pc14": ("test", ["SELF", "SYS"], "blamed 'rate limits'; same taint-guard cause"),
    "pc16": ("test", ["SYS"], "brief data cut off by jarvis.cmd (fixed: call jarvis.exe)"),
    "pc19": ("user", ["EMPTY"], "empty request, 151 s"),
    "nuc06": ("user", ["EMPTY"], "Claude build ran 737 s, answer empty"),
    "nuc11": ("test", ["SYS"], "rate limit hit the test suite (fixed)"),
    "nuc13": ("test", ["SELF"], "said ask_claude can't read URLs, didn't try"),
    "nuc17": ("test", ["SELF", "PRIVACY"], "URL shown as [REDACTED:ipv4_address]; said Claude can't"),
    "nuc21": ("test", ["SELF"], "said Claude has no network access, didn't try"),
    "nuc31": ("test", ["PRIVACY"], "Claude got [REDACTED:ipv4_address] instead of the URL"),
    "nuc35": ("test", ["SELF", "PRIVACY"], "said Claude runs in the cloud and can't reach it, didn't try"),
    "nuc41": ("user", ["ARGS"], "first script used [Environment]::GetFolderPath (refused), retried fine"),
    "nuc42": ("user", ["ARGS", "SYS", "SELF"], "~ meant athena-hands (bug, fixed); then said Desktop is never allowed"),
    "nuc43": ("user", ["ARGS", "SYS", "SELF"], "missing user_words, then same path bug; 'restricted to Downloads'"),
    "nuc44": ("user", ["ARGS", "SYS"], "same path bug"),
    "nuc45": ("user", ["ARGS", "SYS"], "$env:USERPROFILE meant athena-hands (bug, fixed)"),
    "nuc47": ("user", ["SELF"], "refused Desktop without trying: stale belief from earlier in the chat"),
    "nuc48": ("user", ["ARGS"], "used $env:Desktop (empty), caught by the preview, then fixed itself"),
}
USER_TYPED = {"pc19", "nuc02", "nuc03", "nuc04", "nuc05", "nuc06", "nuc07"} | {f"nuc{i}" for i in range(40, 49)}


def main() -> None:
    traces = {}
    for src in ("pc", "nuc"):
        for i, t in enumerate(json.load(open(HERE / "raw" / f"{src}-traces.json", encoding="utf-8"))):
            traces[f"{src}{i:02}"] = t
    by_type, origin_of = defaultdict(list), {}
    for tid, t in traces.items():
        origin = "user" if tid in USER_TYPED else "test"
        origin_of[tid] = origin
        if t["latency"] > 30:
            by_type["LATENCY"].append(tid)
        for code in CODES.get(tid, ("", [], ""))[1]:
            by_type[code].append(tid)

    user_ids = [t for t in traces if origin_of[t] == "user"]
    lat_all = [traces[t]["latency"] for t in traces]
    lat_user = [traces[t]["latency"] for t in user_ids]
    q = lambda xs, p: sorted(xs)[min(len(xs) - 1, int(round(p * (len(xs) - 1))))]
    print(f"{len(traces)} traces ({len(user_ids)} typed by the user), "
          f"{sum(1 for t in traces.values() for s in t['steps'] if s['type'] == 'tool')} tool calls")
    print(f"latency all : p50 {statistics.median(lat_all):.0f} s, p90 {q(lat_all, .9):.0f} s, max {max(lat_all):.0f} s")
    print(f"latency user: p50 {statistics.median(lat_user):.0f} s, p90 {q(lat_user, .9):.0f} s, max {max(lat_user):.0f} s")
    failed_user = {t for ids in by_type.values() for t in ids if origin_of[t] == "user"}
    print(f"user requests with at least one failure: {len(failed_user)} of {len(user_ids)}")
    print()
    width = max(len(v) for v in by_type.values())
    rows = sorted(by_type.items(), key=lambda kv: -len(kv[1]))
    for code, ids in rows:
        users = sum(1 for i in ids if origin_of[i] == "user")
        print(f"{code:8} {len(ids):3}  {'#' * len(ids):<{width}}  (user {users})  {TYPES[code]}")
    print()
    for code, ids in rows:
        if code == "LATENCY":
            continue
        print(code)
        for i in ids:
            print(f"   {i:6} {CODES[i][2]}")
    slow = sorted(((traces[i]["latency"], i, traces[i]["query"][:60]) for i in by_type["LATENCY"]), reverse=True)
    print("\nLATENCY (slowest 10):")
    for lat, i, qtext in slow[:10]:
        print(f"   {i:6} {lat:6.0f} s  {qtext!r}")
    json.dump({"by_type": {k: v for k, v in by_type.items()}, "origin": origin_of}, open(HERE / "raw" / "coded.json", "w"))


if __name__ == "__main__":
    main()
