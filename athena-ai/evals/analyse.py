"""Summarise the re-scored pass 1 (output/pass1-<brain>.scored.json, from rescore.js): pass
rate per brain and group, "undecided" (only a think call so far) apart, and why cases failed.
Writes output/pass1-summary.md (git-ignored: it quotes your messages).
    python analyse.py"""
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
BRAINS = ["2b", "9b", "35b"]
GROUPS = ["chat", "tools", "pc", "args", "self", "fab", "injection", "yours", "ALL"]

cells = defaultdict(lambda: defaultdict(Counter))  # group -> brain -> pass/fail/undecided
why = defaultdict(Counter)
per_case = defaultdict(dict)
for b in BRAINS:
    f = HERE / "output" / f"pass1-{b}.scored.json"
    if not f.exists():
        continue
    for r in json.loads(f.read_text(encoding="utf-8")):
        kind = "pass" if r["pass"] else ("undecided" if r["reason"].startswith("undecided") else "fail")
        for g in (r["group"], "ALL"):
            cells[g][b][kind] += 1
        if kind == "fail":
            for part in r["reason"].split("; "):
                part = re.sub(r"made-up folder.*", "made-up folder (not your home)", part)
                part = re.sub(r"first move \w+, expected .*", "wrong first move", part)
                part = re.sub(r'action ".*", expected .*', "wrong action", part)
                why[b][part] += 1
        per_case[r["msg"]].setdefault(b, Counter())[kind] += 1


def cell(c: Counter) -> str:
    decided = c["pass"] + c["fail"]
    if not decided:
        return "-"
    s = f"{c['pass']}/{decided} ({100 * c['pass'] / decided:.0f}%)"
    return s + (f" +{c['undecided']}?" if c["undecided"] else "")


out = ["Pass rate of decided tries (pass / (pass + fail)); +N? = tries that only thought, undecided.", "",
       "| Group | " + " | ".join(BRAINS) + " |", "|---|" + "---|" * len(BRAINS)]
for g in GROUPS:
    if g in cells:
        out.append(f"| {g} | " + " | ".join(cell(cells[g][b]) for b in BRAINS) + " |")
out.append("")
for b in BRAINS:
    out.append(f"**{b} failures:** " + "; ".join(f"{k} ({v})" for k, v in why[b].most_common(8)))
out += ["", "| Message | " + " | ".join(BRAINS) + " |", "|---|" + "---|" * len(BRAINS)]
for msg, d in per_case.items():
    out.append(f"| {msg[:60]} | " + " | ".join(
        f"{d[b]['pass']}/{sum(d[b].values())}" + (f" ({d[b]['undecided']}?)" if d[b]["undecided"] else "")
        if b in d else "-" for b in BRAINS) + " |")
text = "\n".join(out)
(HERE / "output" / "pass1-summary.md").write_text(text + "\n", encoding="utf-8")
print(text)
