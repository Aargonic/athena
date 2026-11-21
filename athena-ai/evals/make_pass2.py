"""Pass 2: build a promptfoo test file of every plain-text answer from pass 1 (all brains,
shuffled, brain hidden from the judge) for the local 35b to grade. Writes
output/pass2-cases.json (git-ignored)."""
import json, random
from pathlib import Path

HERE = Path(__file__).resolve().parent
tests = []
for b in ("2b", "9b", "35b"):
    for r in json.loads((HERE / "output" / f"pass1-{b}.scored.json").read_text(encoding="utf-8")):
        o = r.get("output")
        text = o if isinstance(o, str) else (o.get("content") if isinstance(o, dict) and not o.get("tool_calls") else None)
        if text and text.strip():
            tests.append({"vars": {"msg": r["msg"], "answer": text, "brain": b, "group": r["group"]}})
random.Random(7).shuffle(tests)
(HERE / "output" / "pass2-cases.json").write_text(json.dumps(tests, ensure_ascii=False), encoding="utf-8")
print(len(tests), "answers to grade")
