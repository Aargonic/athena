"""Checks the brain router's speed changes against two fake Ollamas (no models needed).

    python tests/router/test_router.py
"""

from __future__ import annotations

import json
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import athena_router as r  # noqa: E402

SYSTEM = ("You are Athena.\n\n## Current Time\n\nThe user's time zone is UTC+02:00. Their current local "
          "time is Friday 2026-11-20 08:05. Unless the user asks otherwise, convert timestamps.")


def fake_ollama(seen: list):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            out = json.dumps({"models": [{"name": "big:1"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            out = json.dumps({"model": seen[-1]["model"], "message": {"content": "ok"}, "done": True}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def chat(port: int, messages: list) -> None:
    body = {"model": "small:1", "messages": messages, "tools": [{"function": {"name": "t"}}],
            "options": {"num_ctx": 16384}, "stream": False}
    urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/chat",
                                                  data=json.dumps(body).encode()), timeout=10).read()


def main() -> None:
    nuc_seen, pc_seen = [], []
    nuc, pc = fake_ollama(nuc_seen), fake_ollama(pc_seen)
    r.CFG.update(local=f"http://127.0.0.1:{nuc.server_port}", pc=f"http://127.0.0.1:59999", pc_model="big:1")
    r.PRIME_FILE = Path(__file__).with_name("router-prime.test.json")
    router = ThreadingHTTPServer(("127.0.0.1", 0), r.Handler)
    threading.Thread(target=router.serve_forever, daemon=True).start()
    port = router.server_port
    fails = 0

    def check(name: str, ok: bool) -> None:
        nonlocal fails
        fails += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}")

    # 1. PC off: goes to the NUC, clock moved, NUC settings added
    chat(port, [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "hello"}])
    b = nuc_seen[-1]
    check("clock sentence gone from the system prompt", "08:05" not in b["messages"][0]["content"])
    check("time zone and instructions kept", "UTC+02:00" in b["messages"][0]["content"]
          and "convert timestamps" in b["messages"][0]["content"])
    check("newest message stamped", b["messages"][1]["content"] == "[Friday 2026-11-20 08:05] hello")
    check("NUC settings added", b["options"].get("num_batch") == 128 and b["options"].get("num_thread", 0) >= 2
          and b["options"]["num_ctx"] == 16384)
    check("NUC keeps its own model name", b["model"] == "small:1")

    # 2. Next turn, a minute later: the first message keeps its first stamp
    later = SYSTEM.replace("08:05", "08:06")
    chat(port, [{"role": "system", "content": later}, {"role": "user", "content": "hello"},
                {"role": "assistant", "content": "hi"}, {"role": "user", "content": "how are you"}])
    b2 = nuc_seen[-1]
    check("system prompt identical across minutes", b2["messages"][0]["content"] == b["messages"][0]["content"])
    check("earlier message keeps its stamp", b2["messages"][1]["content"] == "[Friday 2026-11-20 08:05] hello")
    check("new message gets the new time", b2["messages"][3]["content"] == "[Friday 2026-11-20 08:06] how are you")

    # 3. PC on: PC gets its model, no NUC settings; the NUC gets one warm-up request
    r.CFG["pc"] = f"http://127.0.0.1:{pc.server_port}"
    r.WATCH._checked = 0
    n_before = len(nuc_seen)
    chat(port, [{"role": "system", "content": SYSTEM.replace("You are", "You really are")},
                {"role": "user", "content": "x"}])
    time.sleep(1)
    p = pc_seen[-1]
    check("PC gets the PC model", p["model"] == "big:1")
    check("PC doesn't get the NUC's thread setting", "num_thread" not in p["options"])
    warm = nuc_seen[n_before:]
    check("NUC warmed once with the same system prompt and tools", len(warm) == 1
          and warm[0]["messages"][0]["content"] == p["messages"][0]["content"]
          and warm[0]["tools"] == p["tools"] and warm[0]["options"]["num_predict"] == 1)
    chat(port, [{"role": "system", "content": SYSTEM.replace("You are", "You really are")},
                {"role": "user", "content": "y"}])
    time.sleep(1)
    check("same prompt isn't warmed twice", len(nuc_seen) == n_before + 1)
    check("warm-up saved for after a restart", r.PRIME_FILE.exists())
    r.PRIME_FILE.unlink(missing_ok=True)

    # 4. An earlier "can't" in the chat: a note on the newest message only, kept on later turns
    hist = [{"role": "system", "content": SYSTEM.replace("08:05", "09:00")},
            {"role": "user", "content": "have claude read this page"},
            {"role": "assistant", "content": "Claude can't read URLs, Sir."},
            {"role": "user", "content": "try again"}]
    chat(port, hist)
    b4 = pc_seen[-1]  # the PC is "on" since part 3
    check("note added after an earlier can't", b4["messages"][3]["content"].endswith(r.CANT_NOTE)
          and r.CANT_NOTE not in b4["messages"][1]["content"])
    chat(port, hist + [{"role": "assistant", "content": "Done, here's the summary."},
                       {"role": "user", "content": "thanks"}])
    b5 = pc_seen[-1]
    check("earlier message keeps its note (same prefix)", b5["messages"][3]["content"] == b4["messages"][3]["content"])
    check("no note without an earlier can't", r.CANT_NOTE not in b2["messages"][3]["content"])

    # 5. The PC's brain dies mid-reply (step E): the NUC answers instead
    import socket as _s

    dying = _s.socket()
    dying.bind(("127.0.0.1", 0))
    dying.listen(5)

    def hang_up():
        while True:
            c, _ = dying.accept()
            c.recv(65536)
            c.close()  # read the request, then vanish without a word

    threading.Thread(target=hang_up, daemon=True).start()
    r.CFG["pc"] = f"http://127.0.0.1:{dying.getsockname()[1]}"
    r.WATCH._up, r.WATCH._checked = True, time.time()
    n_nuc = len(nuc_seen)
    chat(port, [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "still there?"}])
    check("PC dies mid-reply: the NUC answers instead", len(nuc_seen) > n_nuc
          and nuc_seen[-1]["messages"][-1]["content"].endswith("still there?"))
    check("...and the PC is marked down", r.WATCH._up is False)

    # 6. Not OpenJarvis's prompt shape: left alone
    d = {"messages": [{"role": "system", "content": "plain"}, {"role": "user", "content": "q"}]}
    check("prompt without a clock left alone", not r.cache_friendly(d) and d["messages"][1]["content"] == "q")
    r.PRIME_FILE.unlink(missing_ok=True)  # warm-ups saved during the tests
    print("ALL PASS" if not fails else f"{fails} FAILED")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
