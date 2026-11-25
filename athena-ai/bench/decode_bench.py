"""Measure each model's reading and writing speed straight from Ollama's own timers.

    python bench/decode_bench.py http://127.0.0.1:11434 qwen3.5:35b-a3b qwen3.5:9b ...

Uses Athena's own settings (16k context) so nothing gets reloaded with odd options, and prints
one JSON line per model: prompt tokens/s (reading), generated tokens/s (writing), load time,
and how much of the model sat on the graphics card.
"""
from __future__ import annotations

import json
import statistics
import sys
import urllib.request

PROMPT = ("Explain, in about 150 words, how a heat pump moves heat from a cold place to a warm "
          "place, and why it can deliver more heat energy than the electricity it uses. ") * 8


def call(base: str, path: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body else None)
    return json.loads(urllib.request.urlopen(req, timeout=900).read())


def run(base: str, model: str, extra: dict, runs: int = 3) -> dict:
    opts = {"num_ctx": 16384, "num_predict": 160, "temperature": 0, **extra}
    call(base, "/api/generate", {"model": model, "prompt": "hi", "stream": False,
                                 "options": {**opts, "num_predict": 1}})  # load it first
    rows = []
    for i in range(runs):
        # a different first word each run, so the prompt cache can't skip the reading part
        r = call(base, "/api/generate", {"model": model, "prompt": f"Run {i}. " + PROMPT,
                                         "stream": False, "think": False, "options": opts})
        rows.append({"read_tps": r["prompt_eval_count"] / (r["prompt_eval_duration"] / 1e9),
                     "write_tps": r["eval_count"] / (r["eval_duration"] / 1e9),
                     "prompt_tokens": r["prompt_eval_count"], "out_tokens": r["eval_count"]})
    ps = [m for m in call(base, "/api/ps").get("models", []) if m["name"] == model]
    size, vram = (ps[0]["size"], ps[0].get("size_vram", 0)) if ps else (0, 0)
    return {"model": model, "runs": runs,
            "read_tps": round(statistics.median(r["read_tps"] for r in rows), 1),
            "write_tps": round(statistics.median(r["write_tps"] for r in rows), 1),
            "prompt_tokens": rows[0]["prompt_tokens"],
            "loaded_gb": round(size / 1e9, 1), "on_gpu_pct": round(100 * vram / size) if size else None}


if __name__ == "__main__":
    base, models = sys.argv[1], sys.argv[2:]
    extra = json.loads(models.pop(0)) if models and models[0].startswith("{") else {}
    for m in models:
        print(json.dumps(run(base, m, extra)), flush=True)
