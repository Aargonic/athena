"""Break Athena's real prompt (bench/data/real_request.json) into token counts per section,
using the model's own tokenizer through Ollama (all qwen3.5 sizes share one tokenizer, so the
small 2b model on this PC counts for the 9b and the 35b too).

Each section is counted as the difference in Ollama's prompt_eval_count between a request
with that section and one without it, so the chat template's own tokens are included.
A random prefix defeats Ollama's prompt cache, so every count is a full count.

    python bench/prompt_tokens.py [ollama-url]      # default http://127.0.0.1:11434
Writes bench/results/prompt_tokens.md (counts only, no prompt text).
"""

from __future__ import annotations

import json
import random
import re
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REQ = json.loads((HERE / "data" / "real_request.json").read_text(encoding="utf-8"))
OLLAMA = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:11434"
MODEL = "qwen3.5:2b"


def count(system: str, tools: list | None, user: str = "x") -> int:
    nonce = f"{random.randint(100000, 999999)} "
    msgs = [{"role": "system", "content": nonce + system}, {"role": "user", "content": user}]
    body = {"model": MODEL, "messages": msgs, "stream": False, "think": False,
            "options": {"num_predict": 1, "num_ctx": 16384}, "keep_alive": "5m"}
    if tools:
        body["tools"] = tools
    r = urllib.request.urlopen(urllib.request.Request(
        OLLAMA + "/api/chat", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}),
        timeout=600)
    return json.loads(r.read())["prompt_eval_count"]


def sections(system: str) -> list[tuple[str, str]]:
    """Split on the '## ' headings OpenJarvis uses to join the prompt parts."""
    cuts = [m.start() for m in re.finditer(r"^## ", system, re.M)]
    cuts = [0] + [c for c in cuts if c > 0] + [len(system)]
    out = []
    for a, b in zip(cuts, cuts[1:]):
        text = system[a:b]
        name = text.splitlines()[0].lstrip("# ").strip() if text.startswith("#") else "Base system prompt"
        out.append((name, text))
    return out


def main() -> None:
    system = REQ["messages"][0]["content"]
    user = REQ["messages"][-1]["content"]
    tools = REQ.get("tools") or []
    empty = count("", None)
    full = count(system, tools, user)
    rows = []
    for name, text in sections(system):
        rows.append(("system", name, count(text, None) - empty, len(text)))
    # Tools: marginal cost (all tools minus this one), plus the shared tool-instructions block.
    all_tools = count("", tools) - empty
    for t in tools:
        rest = [x for x in tools if x is not t]
        rows.append(("tool", t["function"]["name"], all_tools - (count("", rest) - empty), len(json.dumps(t))))
    rows.append(("tool", "shared tool instructions (template)",
                 all_tools - sum(r[2] for r in rows if r[0] == "tool"), 0))
    rows.append(("user", "the user's message", count("", None, user) - empty, len(user)))
    total = sum(r[2] for r in rows)
    tool_total = sum(r[2] for r in rows if r[0] == "tool")
    sys_total = sum(r[2] for r in rows if r[0] == "system")
    lines = [f"# Athena's real prompt, in tokens (qwen3.5 tokenizer via Ollama)", "",
             f"Whole request: **{full} tokens** (sum of parts {total}; the difference is the shared "
             f"template counted once). System prompt {sys_total}, tool descriptions **{tool_total}** "
             f"({len(tools)} tools).", "",
             "| Part | Section | Tokens | Share | Characters |", "|---|---|---|---|---|"]
    for kind, name, toks, chars in sorted(rows, key=lambda r: -r[2]):
        lines.append(f"| {kind} | {name} | {toks} | {100 * toks / total:.0f}% | {chars} |")
    out = HERE / "results" / "prompt_tokens.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
