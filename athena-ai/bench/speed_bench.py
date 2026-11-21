"""Step C: Athena's time to first word, before and after the speed changes, in the two
situations that happen in real use. Replays the real request (bench/data/real_request.json:
her real system prompt and all 14 tools) against one Ollama, streaming:

  newchat   a new chat each run, with a different message each time (20 everyday requests)
  followup  one chat that grows: each run adds her previous answer and your next message

Each run is a minute later on the clock than the one before, as in real use.

  before    the request exactly as OpenJarvis sends it, with Ollama's default settings
  after     through athena_router.cache_friendly() (the clock moved out of the system
            prompt) plus the router's settings for this machine (threads, batch size)

Ollama's own timings are recorded per run (tokens actually re-read, prompt-read time,
generation speed) and the time to the first word or tool call. Standard library only, so it
runs on the NUC as it is, next to a copy of athena_router.py:

    python3 speed_bench.py MODEL RUNS newchat:before followup:after ...
    BENCH_OPTS='{"num_thread":10,"num_batch":128}' python3 speed_bench.py ...   # 'after' settings
Writes speed-<host>-<model>-<case>.json next to this file (bench/results/raw/ on the PC).
"""

from __future__ import annotations

import json
import os
import re
import socket
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import athena_router  # noqa: E402  (the real transform, not a copy)

REQ_PATH = next(p for p in (HERE / "data" / "real_request.json", HERE / "real_request.json") if p.exists())
REQ = json.loads(REQ_PATH.read_text(encoding="utf-8"))
OUT = HERE / "results" / "raw" if (HERE / "results").exists() else HERE
OLLAMA = os.environ.get("BENCH_OLLAMA", "http://127.0.0.1:11434")
AFTER_OPTS = json.loads(os.environ.get("BENCH_OPTS", "{}"))
CLOCK = re.compile(r"Their current local time is [^.]+\.")
MESSAGES = [
    "Good morning Athena, how are you today?",
    "What's on my plate today?",
    "Remind me what we talked about yesterday.",
    "How much free space is on my PC?",
    "Thanks, that's all for now.",
    "What's the weather like?",
    "Can you explain what a capacitor does, briefly?",
    "Open my Downloads folder.",
    "Tell me a fun fact.",
    "Is the gaming PC on?",
    "What time is it?",
    "Summarise the news for me.",
    "What's 15% of 2,340?",
    "Ask Claude what the best way to learn FreeCAD is.",
    "Lock yourself to local only.",
    "What do you remember about my projects?",
    "Which apps are using the most memory?",
    "Write me a two-line poem about the NUC.",
    "Should I take an umbrella today?",
    "Goodnight Athena.",
]


def clock(i: int) -> str:
    return f"Their current local time is Friday 2026-11-20 {8 + i // 60:02}:{i % 60:02}."


def request(model: str, mode: str, i: int, history: list) -> dict:
    body = json.loads(json.dumps(REQ))
    body.update(model=model, stream=True, keep_alive=-1 if "9b" in model else "30m")
    # Only the first words are timed, so generation is capped to keep the runs short.
    body["options"] = {**body.get("options", {}), "num_ctx": 16384, "num_predict": 48}
    system = CLOCK.sub(clock(i), body["messages"][0]["content"])
    body["messages"] = [{"role": "system", "content": system}, *json.loads(json.dumps(history)),
                        {"role": "user", "content": MESSAGES[i % len(MESSAGES)]}]
    if mode == "after":
        athena_router.cache_friendly(body)
        body["options"].update(AFTER_OPTS)
    return body


def run(body: dict) -> tuple[dict, dict]:
    req = urllib.request.Request(OLLAMA + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    first, final, text, calls = None, {}, "", []
    with urllib.request.urlopen(req, timeout=3600) as r:
        for line in r:
            if not line.strip():
                continue
            chunk = json.loads(line)
            msg = chunk.get("message") or {}
            text += msg.get("content") or ""
            calls += msg.get("tool_calls") or []
            if first is None and ((msg.get("content") or "").strip() or msg.get("tool_calls")):
                first = time.perf_counter() - t0
            if chunk.get("done"):
                final = chunk
    wall = time.perf_counter() - t0
    ns = 1e9
    reply = {"role": "assistant", "content": text}
    if calls:
        reply["tool_calls"] = calls
    return {"first_word_s": round(first if first is not None else wall, 2), "wall_s": round(wall, 2),
            "load_s": round(final.get("load_duration", 0) / ns, 2),
            "prompt_tokens": final.get("prompt_eval_count", 0),
            "prompt_s": round(final.get("prompt_eval_duration", 0) / ns, 2),
            "gen_tok_s": round(final.get("eval_count", 0) / max(final.get("eval_duration", 1) / ns, 1e-9), 1),
            "tool_call": bool(calls)}, reply


def case(model: str, runs: int, scenario: str, mode: str) -> list:
    results, history = [], []
    run(request(model, mode, 59, []))  # untimed: loads the model with this mode's settings
    for i in range(runs):
        body = request(model, mode, i, history)
        r, reply = run(body)
        results.append(r)
        print(f"{scenario}:{mode} {i}: {r}", flush=True)
        if scenario == "followup":
            history = body["messages"][1:] + [reply]
            if reply.get("tool_calls"):
                history.append({"role": "tool", "content": "(done)"})
            # the next request is built from OpenJarvis's view of the chat (no router stamps)
            for m in history:
                if m["role"] == "user":
                    m["content"] = re.sub(r"^\[[^\]]+\] ", "", m["content"])
    return results


def main() -> None:
    model, runs, cases = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
    host = socket.gethostname().lower()
    for c in cases:
        scenario, mode = c.split(":")
        results = case(model, runs, scenario, mode)
        name = f"speed-{host}-{model.replace(':', '_')}-{scenario}-{mode}.json"
        (OUT / name).write_text(json.dumps({"model": model, "scenario": scenario, "mode": mode,
                                            "opts": AFTER_OPTS if mode == "after" else {}, "runs": results},
                                           indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
