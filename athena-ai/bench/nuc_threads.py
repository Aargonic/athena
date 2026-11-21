"""How fast the NUC reads a prompt and writes words, per CPU thread count (Ollama's own timings).

Ollama picks the number of *performance* cores by default: 2 on the NUC's i3-1220P, which also
has 8 efficiency cores (12 threads in all). Each run uses a fresh ~600-token prompt (a random
first line defeats the prompt cache) from the real system prompt, after one untimed request
that loads the model with that thread count. Runs on the NUC (standard library only):

    python3 nuc_threads.py [model] 2 4 8 10 12 10x128 10x256
"""

import json
import random
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REQ = json.loads(next(p for p in (HERE / "data" / "real_request.json", HERE / "real_request.json")
                      if p.exists()).read_text(encoding="utf-8"))
SYSTEM = REQ["messages"][0]["content"]


def go(model: str, threads: int, chars: int, batch: int = 1024) -> dict:
    body = {"model": model, "stream": False, "think": False, "keep_alive": -1 if "9b" in model else "10m",
            "messages": [{"role": "system", "content": f"{random.random()}\n" + SYSTEM[:chars]},
                         {"role": "user", "content": "Reply with one word."}],
            "options": {"num_ctx": 16384, "num_predict": 32, "num_thread": threads, "num_batch": batch}}
    t0 = time.time()
    r = json.loads(urllib.request.urlopen(urllib.request.Request(
        "http://127.0.0.1:11434/api/chat", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"}), timeout=3600).read())
    ns = 1e9
    return {"model": model, "threads": threads, "batch": batch, "load_s": round(r["load_duration"] / ns, 1),
            "prompt_tokens": r["prompt_eval_count"],
            "prompt_tok_s": round(r["prompt_eval_count"] / (r["prompt_eval_duration"] / ns), 1),
            "gen_tok_s": round(r["eval_count"] / (r["eval_duration"] / ns), 1), "wall_s": round(time.time() - t0, 1)}


def main() -> None:
    args = sys.argv[1:]
    model = args.pop(0) if args and not args[0][0].isdigit() else "qwen3.5:9b"
    # "10x128" = 10 threads, batch 128; a bare number keeps Ollama's batch (1024 here)
    for a in args:
        n, _, b = a.partition("x")
        n, b = int(n), int(b or 1024)
        go(model, n, 200, b)  # (re)load with these settings
        print(json.dumps(go(model, n, 2400, b)), flush=True)


if __name__ == "__main__":
    main()
