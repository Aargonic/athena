"""Print raw first moves for cases whose message starts with any of the given texts.
    python show.py BRAIN "text1" "text2" ...     (BRAIN = 2b, 9b, 35b or all)"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
home = os.environ.get("USERPROFILE", "~")
brains = ["2b", "9b", "35b"] if sys.argv[1] == "all" else [sys.argv[1]]
starts = tuple(sys.argv[2:])
for b in brains:
    for r in json.loads((HERE / "output" / f"pass1-{b}.json").read_text(encoding="utf-8"))["results"]["results"]:
        m = r["vars"]["msg"]
        if m.startswith(starts) or r["vars"]["group"] in starts:
            o = json.dumps(r["response"].get("output"), ensure_ascii=False).replace(home.replace("\\", "\\\\"), "<home>")
            print(f"{b} | {'PASS' if r['success'] else 'FAIL'} | {m[:32]} | {o[:300]}")
