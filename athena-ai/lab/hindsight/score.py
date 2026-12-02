"""Scores the memory trial from results/*.jsonl and prints a Markdown table. Numbers only.

    python score.py results/
"""
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from persona import QUESTIONS, score  # noqa: E402

KINDS = ["single", "update", "time", "count", "pref", "unknown"]
BY_Q = {q["q"]: q for q in QUESTIONS}


def main() -> None:
    d = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
    rows = []
    for arm in ("hindsight", "wiki", "full"):
        p = d / f"{arm}.jsonl"
        if not p.exists():
            continue
        rs = [json.loads(l) for l in p.read_text().splitlines()]
        ok = [score(r["answer"], BY_Q[r["q"]]) for r in rs]  # rescored, so key fixes apply
        secs = [r["seconds"] + r.get("notes_seconds", 0) for r in rs]
        per = []
        for k in KINDS:
            ks = [o for r, o in zip(rs, ok) if r["kind"] == k]
            per.append(f"{sum(ks)}/{len(ks)}" if ks else "–")
        rows.append([arm, f"{sum(ok)}/{len(rs)}", *per,
                     f"{statistics.median(secs):.1f}", f"{max(secs):.1f}"])
    print("| memory | score | " + " | ".join(KINDS) + " | answer s median | max |")
    print("|---|---|" + "---|" * len(KINDS) + "---|---|")
    for r in rows:
        print("| " + " | ".join(r) + " |")
    t = d / "timings.jsonl"
    if t.exists():
        ev = [json.loads(l) for l in t.read_text().splitlines()]
        for arm, kind in (("hindsight", "retain"), ("wiki", "update")):
            s = [e["seconds"] for e in ev if e.get("arm") == arm and e.get("event") == kind]
            if s:
                print(f"\n{arm} build: {len(s)} chats, {sum(s)/60:.0f} min total, median {statistics.median(s):.0f} s per chat")
        for e in ev:
            if e.get("event") == "settle":
                print(f"hindsight background tidy-up after saving: {e['seconds']/60:.0f} min "
                      f"({e.get('memories')} memories, {e.get('observations')} observations)")
        for e in ev:
            if e.get("event") in ("error", "deadline"):
                print(f"- {e['arm']}: {e['event']} {e.get('error', '')}{e.get('left', '')}")


if __name__ == "__main__":
    main()
