"""Summarise speed_bench.py results (bench/results/raw/speed-*.json) into p50/p95 tables.

"First token" = when the model starts its answer (Ollama's load + prompt-read time + one
token). "First visible" = when the first word or the finished tool call reached the client:
tool calls only arrive once complete, and with output capped at 48 tokens a long tool call may
never arrive (then the whole run counts).

    python bench/speed_report.py > bench/results/speed_tables.md
"""

from __future__ import annotations

import json
from pathlib import Path

RAW = Path(__file__).resolve().parent / "results" / "raw"


def pct(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    k = (len(xs) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def main() -> None:
    print("| Machine | Model | Situation | Version | Runs | Re-read per request (s), p50 / p95 | "
          "First token (s), p50 / p95 | First visible (s), p50 / p95 | Writing speed (tok/s) |")
    print("|---|---|---|---|---|---|---|---|---|")
    files = sorted(RAW.glob("speed-*-*-*-*.json"))
    for f in files:
        d = json.loads(f.read_text(encoding="utf-8"))
        runs = d["runs"]
        host = f.name.split("-")[1]
        first_tok = [x["load_s"] + x["prompt_s"] + 1 / max(x["gen_tok_s"], 0.1) for x in runs]
        vis = [x["first_word_s"] for x in runs]
        rd = [x["prompt_s"] for x in runs]
        gen = sorted(x["gen_tok_s"] for x in runs)[len(runs) // 2]
        opts = ", ".join(f"{k}={v}" for k, v in d.get("opts", {}).items())
        print(f"| {'NUC' if host == 'athena' else 'PC'} | {d['model']} | {d['scenario']} | {d['mode']}"
              f"{' (' + opts + ')' if opts else ''} | {len(runs)} | {pct(rd, .5):.1f} / {pct(rd, .95):.1f} | "
              f"{pct(first_tok, .5):.1f} / {pct(first_tok, .95):.1f} | {pct(vis, .5):.1f} / {pct(vis, .95):.1f} | "
              f"{gen:.1f} |")


if __name__ == "__main__":
    main()
