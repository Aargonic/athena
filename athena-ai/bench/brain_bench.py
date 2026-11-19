"""Measure why Athena's first replies are slow, from raw data, and test the settings.

Replays the real request in bench/data/real_request.json (capture_request.py) against
this PC's Ollama, under several server settings, 5 cold + 5 warm runs each:

  - "cold"  = model unloaded (keep_alive 0) but its file still in Windows' file cache
  - "warm"  = model already loaded; a new user message on the same system prompt

For every run it records Ollama's own timings (load, prompt reading, generation),
time to first token, graphics-memory use and the GPU/CPU split, and keeps the raw
material: the Ollama server log with OLLAMA_DEBUG=1 and an `nvidia-smi dmon` trace
per configuration (bench/results/raw/).

Ollama is restarted for each configuration (still listening for the NUC) and the
normal Ollama app is started again at the end.

    python bench/brain_bench.py            # all configurations
    python bench/brain_bench.py baseline   # just some
"""

from __future__ import annotations

import json
import os
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REQ = json.loads((HERE / "data" / "real_request.json").read_text(encoding="utf-8"))
RAW = HERE / "results" / "raw"
RESULTS = HERE / "results"
MODEL = "qwen3.5:35b-a3b"
OLLAMA = "http://127.0.0.1:11434"
RUNS = 5
NO_WINDOW = subprocess.CREATE_NO_WINDOW

# name -> (server environment, request options)
CONFIGS: dict[str, tuple[dict, dict]] = {
    "baseline":      ({"OLLAMA_FLASH_ATTENTION": "0"}, {}),
    "flash":         ({"OLLAMA_FLASH_ATTENTION": "1"}, {}),
    "flash_q8":      ({"OLLAMA_FLASH_ATTENTION": "1", "OLLAMA_KV_CACHE_TYPE": "q8_0"}, {}),
    "ctx_8k":        ({"OLLAMA_FLASH_ATTENTION": "1", "OLLAMA_KV_CACHE_TYPE": "q8_0"}, {"num_ctx": 8192}),
    "ctx_32k":       ({"OLLAMA_FLASH_ATTENTION": "1", "OLLAMA_KV_CACHE_TYPE": "q8_0"}, {"num_ctx": 32768}),
    # Ollama disables mmap on Windows+CUDA by default (server log: reason=windows_cuda);
    # this asks for it back per request.
    "mmap":          ({"OLLAMA_FLASH_ATTENTION": "1", "OLLAMA_KV_CACHE_TYPE": "q8_0"}, {"use_mmap": True}),
}
# GPU layer counts are added at run time from what the server log says it chose.


def http(path: str, body: dict | None = None, timeout: float = 900):
    req = urllib.request.Request(OLLAMA + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout)


def stop_ollama() -> None:
    subprocess.run(["taskkill", "/F", "/IM", "ollama app.exe"], capture_output=True, creationflags=NO_WINDOW)
    subprocess.run(["taskkill", "/F", "/IM", "ollama.exe"], capture_output=True, creationflags=NO_WINDOW)
    time.sleep(3)


def start_server(env_extra: dict, log_path: Path) -> subprocess.Popen:
    env = {k: v for k, v in os.environ.items() if k not in ("OLLAMA_FLASH_ATTENTION", "OLLAMA_KV_CACHE_TYPE")}
    env.update(OLLAMA_HOST="0.0.0.0:11434", OLLAMA_DEBUG="1", **env_extra)
    log = open(log_path, "w", encoding="utf-8", errors="replace")
    p = subprocess.Popen(["ollama", "serve"], env=env, stdout=log, stderr=subprocess.STDOUT,
                         creationflags=NO_WINDOW)
    for _ in range(60):
        try:
            http("/api/version", timeout=2).read()
            return p
        except OSError:
            time.sleep(1)
    raise RuntimeError("Ollama didn't start")


def unload() -> None:
    try:
        http("/api/generate", {"model": MODEL, "keep_alive": 0}, timeout=60).read()
    except OSError:
        pass
    for _ in range(60):
        if not json.loads(http("/api/ps").read()).get("models"):
            return
        time.sleep(1)


def gpu_mem() -> int:
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True, creationflags=NO_WINDOW).stdout
    return int(out.strip().splitlines()[0])


def one_request(options: dict, tag: str) -> dict:
    body = json.loads(json.dumps(REQ))
    body["model"] = MODEL
    body["stream"] = True
    body["keep_alive"] = "10m"
    body["options"] = {**body.get("options", {}), **options}
    body["messages"][-1]["content"] += f" ({tag})"   # same system prompt, new user turn
    t0 = time.perf_counter()
    first = None
    final = {}
    with http("/api/chat", body, timeout=1800) as r:
        for line in r:
            if not line.strip():
                continue
            chunk = json.loads(line)
            msg = chunk.get("message") or {}
            if first is None and (msg.get("content") or msg.get("tool_calls") or msg.get("thinking")):
                first = time.perf_counter() - t0
            if chunk.get("done"):
                final = chunk
    wall = time.perf_counter() - t0
    ps = json.loads(http("/api/ps").read()).get("models", [{}])[0]
    ns = 1e9
    return {
        "wall_s": round(wall, 2),
        "ttft_s": round(first if first is not None else wall, 2),
        "load_s": round(final.get("load_duration", 0) / ns, 2),
        "prompt_tokens": final.get("prompt_eval_count", 0),
        "prompt_s": round(final.get("prompt_eval_duration", 0) / ns, 2),
        "gen_tokens": final.get("eval_count", 0),
        "gen_tok_s": round(final.get("eval_count", 0) / max(final.get("eval_duration", 1) / ns, 1e-9), 1),
        "vram_used_mb": gpu_mem(),
        "model_size_gb": round(ps.get("size", 0) / 1e9, 1),
        "model_vram_gb": round(ps.get("size_vram", 0) / 1e9, 1),
        "context": ps.get("context_length"),
    }


def offload_from_log(log_path: Path) -> str:
    text = log_path.read_text(encoding="utf-8", errors="replace")
    import re
    m = re.findall(r"offloaded (\d+)/(\d+) layers to GPU", text)
    return f"{m[-1][0]}/{m[-1][1]}" if m else "?"


def run_config(name: str, env_extra: dict, options: dict) -> dict:
    log_path = RAW / f"server-{name}.log"
    dmon_path = RAW / f"dmon-{name}.csv"
    stop_ollama()
    base_vram = gpu_mem()
    server = start_server(env_extra, log_path)
    dmon = subprocess.Popen(["nvidia-smi", "dmon", "-s", "mu", "-o", "T", "-f", str(dmon_path)],
                            creationflags=NO_WINDOW)
    runs = {"cold": [], "warm": []}
    try:
        for i in range(RUNS):
            unload()
            runs["cold"].append(one_request(options, f"cold {i}"))
            print(f"  {name} cold {i}: {runs['cold'][-1]}", flush=True)
        for i in range(RUNS):
            runs["warm"].append(one_request(options, f"warm {i}"))
            print(f"  {name} warm {i}: {runs['warm'][-1]}", flush=True)
    finally:
        dmon.terminate()
        server.terminate()
    return {"name": name, "env": env_extra, "options": options, "vram_before_ollama_mb": base_vram,
            "gpu_layers": offload_from_log(log_path), "runs": runs}


def summarize(results: list[dict]) -> str:
    def s(vals):
        return f"{statistics.median(vals):.1f} / {max(vals):.1f}"
    rows = ["| Config | Settings | GPU layers | Cold: first word (typ/worst s) | Cold: load s | "
            "Warm: first word (typ/worst s) | Prompt read (warm, s) | Generation tok/s | VRAM in use (MB) | Model on GPU |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        c, w = r["runs"]["cold"], r["runs"]["warm"]
        settings = ", ".join(f"{k.replace('OLLAMA_', '')}={v}" for k, v in r["env"].items())
        if r["options"]:
            settings += ", " + ", ".join(f"{k}={v}" for k, v in r["options"].items())
        rows.append(f"| {r['name']} | {settings} | {r['gpu_layers']} | {s([x['ttft_s'] for x in c])} | "
                    f"{statistics.median([x['load_s'] for x in c]):.1f} | {s([x['ttft_s'] for x in w])} | "
                    f"{statistics.median([x['prompt_s'] for x in w]):.2f} | "
                    f"{statistics.median([x['gen_tok_s'] for x in w + c]):.0f} | "
                    f"{max(x['vram_used_mb'] for x in w)} (before: {r['vram_before_ollama_mb']}) | "
                    f"{w[-1]['model_vram_gb']} of {w[-1]['model_size_gb']} GB |")
    return "\n".join(rows)


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    wanted = sys.argv[1:] or list(CONFIGS)
    results = []
    out_json = RESULTS / "brain_bench.json"
    if out_json.exists() and sys.argv[1:]:
        results = [r for r in json.loads(out_json.read_text()) if r["name"] not in wanted]
    try:
        for name in wanted:
            if name.startswith("gpu_"):    # e.g. gpu_20 = force 20 layers on the GPU
                env, opts = CONFIGS["flash_q8"][0], {"num_gpu": int(name[4:])}
            else:
                env, opts = CONFIGS[name]
            print(f"== {name}", flush=True)
            results.append(run_config(name, env, opts))
            out_json.write_text(json.dumps(results, indent=1), encoding="utf-8")
    finally:
        stop_ollama()
        app = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Ollama" / "ollama app.exe"
        subprocess.Popen([str(app)] if app.exists() else ["ollama", "serve"], creationflags=NO_WINDOW,
                         env=dict(os.environ, OLLAMA_HOST="0.0.0.0:11434"))
    table = summarize(results)
    (RESULTS / "brain_bench.md").write_text(table + "\n", encoding="utf-8")
    print(table)


if __name__ == "__main__":
    main()
