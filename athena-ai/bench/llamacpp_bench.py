"""The same speed test as decode_bench.py, against llama.cpp's own server (llama-server), so the
two engines are compared like for like: same prompt, 160 words out, 16k context, temperature 0,
3 runs that each start differently (so the cache can't skip reading), median reported.

    python bench/llamacpp_bench.py http://127.0.0.1:8099 "<label>"
"""
import json
import statistics
import sys
import urllib.request

sys.path.insert(0, __file__.rsplit("\\", 1)[0].rsplit("/", 1)[0])
from decode_bench import PROMPT  # noqa: E402


def call(base: str, body: dict) -> dict:
    req = urllib.request.Request(base + "/completion", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=600).read())


def main() -> None:
    base, label = sys.argv[1], sys.argv[2]
    call(base, {"prompt": "hi", "n_predict": 1})  # warm up
    reads, writes = [], []
    for i in range(3):
        t = call(base, {"prompt": f"Run {i}. " + PROMPT, "n_predict": 160, "temperature": 0,
                        "cache_prompt": False, "ignore_eos": True})["timings"]
        reads.append(t["prompt_per_second"])
        writes.append(t["predicted_per_second"])
    print(json.dumps({"engine": "llama.cpp b12499", "config": label, "runs": 3,
                      "read_tps": round(statistics.median(reads), 1),
                      "write_tps": round(statistics.median(writes), 1),
                      "prompt_tokens": t["prompt_n"]}))


if __name__ == "__main__":
    main()
