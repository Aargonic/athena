"""Athena's brain router (runs on the NUC).

Athena talks to this router instead of straight to Ollama. For every chat it
checks whether the gaming PC's brain is reachable over the direct cable:

  PC on   -> the chat goes to the PC's Ollama (fast, graphics card), using pc_model
  PC off  -> the chat goes to the NUC's own Ollama, using the NUC's own model

So "power mode" switches on and off by itself, even in the middle of a session.
If the PC drops out during a request, that request is retried on the NUC.

If the PC is on but its brain (Ollama) isn't running, the router asks Athena's hands on the PC
to start it (a signed "brain_on"; the PC won't start it during a game or if BRAIN_STAYS_OFF
exists) and waits up to "wake_wait" seconds (20) for it, so a chat that needs her lands on the
fast brain instead of the slow one. It asks at most once every 90 s, and leaves it 10 minutes
after the PC says no.

Settings come from router.json next to this script (written by nuc-setup.ps1):
  {"listen_port": 11435, "local": "http://127.0.0.1:11434",
   "pc": "http://192.168.50.1:11434", "pc_model": "qwen3.5:35b-a3b"}

Run:  python athena_router.py            (normally started by `athena standby`)
      python athena_router.py --status   (show which brain is in use)
"""

from __future__ import annotations

import hashlib
import hmac
import http.client
import secrets
import socket
import json
import os
import re
import sys
import threading
import time
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

CONFIG_FILE = Path(__file__).resolve().parent / "router.json"
DEFAULTS = {
    "listen_port": 11435,
    "local": "http://127.0.0.1:11434",
    "pc": "http://192.168.50.1:11434",
    "pc_model": "qwen3.5:35b-a3b",
    "hands": "192.168.50.1:8765",   # Athena's hands on the PC (start the brain when needed)
    "wake_wait": 20,                # seconds to wait for the PC's brain after asking for it
}
CHECK_EVERY = 10  # seconds between checks of whether the PC is on
HOP_HEADERS = {"host", "content-length", "connection", "transfer-encoding", "keep-alive"}


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    if CONFIG_FILE.exists():
        cfg.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
    return cfg


CFG = load_config()


def _conn(base: str, timeout: float) -> http.client.HTTPConnection:
    u = urlparse(base)
    return http.client.HTTPConnection(u.hostname, u.port or 80, timeout=timeout)


class PcWatch:
    """Remembers whether the PC's brain is reachable, re-checking every few seconds."""

    def __init__(self) -> None:
        self._up = False
        self._checked = 0.0
        self._lock = threading.Lock()

    @staticmethod
    def check_now() -> bool:
        try:
            c = _conn(CFG["pc"], timeout=1.5)
            c.request("GET", "/api/tags")
            r = c.getresponse()
            ok = r.status == 200 and CFG["pc_model"] in {
                m.get("name") for m in json.loads(r.read()).get("models", [])}
            c.close()
            return ok
        except (OSError, ValueError, http.client.HTTPException):
            return False

    def _set(self, up: bool) -> None:
        if up != self._up:
            print(f"[router] power mode {'ON - using the PC brain' if up else 'OFF - using the NUC brain'}",
                  flush=True)
        self._up = up
        self._checked = time.time()

    def pc_up(self) -> bool:
        with self._lock:
            if time.time() - self._checked > CHECK_EVERY:
                self._set(self.check_now())
            return self._up

    def mark_down(self) -> None:
        with self._lock:
            self._set(False)


WATCH = PcWatch()

HANDS_TOKEN = Path.home() / ".config" / "athena" / "hands.token"
_wake_lock = threading.Lock()
_wake_next = 0.0   # don't ask the PC again before this time


def _hands_brain_on() -> str:
    """Signed request to Athena's hands on the PC (same scheme as athena_phone.hands)."""
    token = HANDS_TOKEN.read_text(encoding="utf-8").strip()
    body = json.dumps({"action": "brain_on", "params": {}, "user_words": "", "reason": "brain router"}).encode()
    ts, nonce = str(int(time.time())), secrets.token_hex(16)
    sig = hmac.new(token.encode(), f"{ts}\n{nonce}\n".encode() + body, hashlib.sha256).hexdigest()
    host, port = CFG["hands"].rsplit(":", 1)
    c = http.client.HTTPConnection(host, int(port), timeout=30)
    try:
        c.request("POST", "/act", body=body, headers={"Content-Type": "application/json", "X-Athena-Time": ts,
                                                      "X-Athena-Nonce": nonce, "X-Athena-Sig": sig})
        r = c.getresponse()
        return json.loads(r.read()).get("result", "") if r.status == 200 else f"PC answered {r.status}"
    finally:
        c.close()


def wake_pc_brain() -> bool:
    """The PC is on but its brain isn't: ask for it and wait briefly. True if it's now up."""
    global _wake_next
    if not HANDS_TOKEN.exists():
        return False
    with _wake_lock:   # one request asks; others arriving meanwhile wait for its answer
        if time.time() < _wake_next:
            return WATCH.pc_up()
        _wake_next = time.time() + 90
        host, port = CFG["hands"].rsplit(":", 1)
        try:
            socket.create_connection((host, int(port)), timeout=1).close()
        except OSError:
            return False   # the PC is off or asleep (waking it is the user's call)
        try:
            said = _hands_brain_on()
        except (OSError, ValueError, http.client.HTTPException) as e:
            print(f"[router] couldn't ask the PC for its brain: {e}", flush=True)
            return False
        print(f"[router] asked the PC for its brain: {said}", flush=True)
        if not said.startswith("Done"):
            _wake_next = time.time() + 600   # a game is running or it's set to stay off
            return False
        for _ in range(int(CFG.get("wake_wait", 20))):
            if PcWatch.check_now():
                WATCH._set(True)
                return True
            time.sleep(1)
        return False


LAST_REPLY: dict = {}
_last_lock = threading.Lock()


def _record_reply(tail: bytes, where: str) -> None:
    """Note which model actually wrote the last reply, from the "model" field of the
    final JSON object Ollama sent (streamed or not)."""
    for line in reversed(tail.decode("utf-8", errors="replace").strip().splitlines()):
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if obj.get("model"):
            with _last_lock:
                LAST_REPLY.update(model=obj["model"], where=where, at=time.time())
            return


def _loaded_local_model() -> str | None:
    """The NUC's own brain: the model its Ollama has loaded (kept loaded by athena-preload)."""
    try:
        c = _conn(CFG["local"], timeout=2)
        c.request("GET", "/api/ps")
        models = json.loads(c.getresponse().read()).get("models", [])
        c.close()
        return models[0]["name"] if models else None
    except (OSError, ValueError, KeyError, IndexError, http.client.HTTPException):
        return None


CLOCK_SENTENCE = re.compile(r" ?Their current local time is ([^.]+)\.")
STAMP_KEEP_S = 30 * 60
_stamps: "OrderedDict[tuple[int, str], tuple[str, float]]" = OrderedDict()
_stamps_lock = threading.Lock()


def _rendered(index: int, content: str, make) -> str:
    """How a user message was first sent (time stamp, any note), so the same message looks
    the same in every later request of its chat (the prompt cache only reuses an exact prefix)."""
    key = (index, content)
    with _stamps_lock:
        hit = _stamps.get(key)
        if hit and time.time() - hit[1] < STAMP_KEEP_S:
            return hit[0]
        text = make()
        _stamps[key] = (text, time.time())
        _stamps.move_to_end(key)
        while len(_stamps) > 500:
            _stamps.popitem(last=False)
        return text


# An earlier reply that says something can't be done. Models stick to what they said before
# in a chat, even when it was wrong (docs/EVAL-PROMPTFOO.md, step D replays: the 35b repeated
# "Claude can't read URLs" 10 times out of 10, against its own tool description).
OLD_CANT = re.compile(r"\b(can'?t|cannot|can not|unable to|isn'?t able|not able to|doesn'?t have|"
                      r"don'?t have|no access|not allowed|never allowed|isn'?t allowed)\b", re.IGNORECASE)
CANT_NOTE = ("\n\n[Note: an earlier reply in this chat says something can't be done. That may be out "
             "of date or wrong. Go by your tools' current descriptions: call capabilities, or try "
             "once if it's safe, before repeating it.]")


def cache_friendly(data: dict) -> bool:
    """Keep the start of every prompt identical between requests, so Ollama's prompt cache
    holds. Returns True if it changed anything.

    OpenJarvis ends the system prompt with "## Current Time ... Their current local time is
    Friday 2026-11-20 08:05 ...". Ollama puts the tool list after the system prompt, and a
    hybrid model like qwen3.5 can only resume from a few saved points, so that one changing
    minute made the NUC re-read 1,000-3,600 tokens on every request (64-225 s;
    bench/results/SPEED.md). Here the minute moves to a short stamp at the front of each user
    message (the time zone and instructions stay in the system prompt), and each message keeps
    the stamp it was first sent with.
    """
    msgs = data.get("messages")
    if not isinstance(msgs, list) or not msgs or msgs[0].get("role") != "system":
        return False
    system = msgs[0].get("content") or ""
    m = CLOCK_SENTENCE.search(system)
    if not m or "## Current Time" not in system[:m.start()]:
        return False
    now_text = m.group(1).strip()
    msgs[0]["content"] = (system[:m.start()] + " Each of their messages starts with their local time"
                          " when they sent it, in brackets." + system[m.end():])
    users = [i for i, m in enumerate(msgs) if m.get("role") == "user" and isinstance(m.get("content"), str)]
    last = users[-1] if users else -1
    stale = any(m.get("role") == "assistant" and isinstance(m.get("content"), str) and OLD_CANT.search(m["content"])
                for m in msgs[:last])
    for i in users:
        content = msgs[i]["content"]
        note = CANT_NOTE if i == last and stale else ""
        msgs[i]["content"] = _rendered(i, content, lambda c=content, n=note: f"[{now_text}] {c}{n}")
    return True


# The NUC's own settings for its brain (bench/results/SPEED.md):
#  - threads: Ollama uses only the 2 performance cores of the i3-1220P by default; 10 of its
#    12 threads read prompts 37% faster and leave 2 for everything else.
#  - batch 128: the prompt cache can only resume from the end of the previous prompt or one
#    batch before it. 128 puts that point just before the newest message (re-read ~6 s),
#    where Ollama's 1024 put it ~1,000 tokens back (~64 s). Prompt speed is the same.
LOCAL_OPTIONS = CFG.get("local_options") or {"num_thread": max(2, (os.cpu_count() or 4) - 2), "num_batch": 128}
PRIME_FILE = CONFIG_FILE.with_name("router-prime.json")  # her prompt; private, kept on the NUC only


def local_body(data: dict) -> dict:
    """The request as the NUC's own Ollama should get it (its own settings added)."""
    data = json.loads(json.dumps(data))
    data["options"] = {**(data.get("options") or {}), **LOCAL_OPTIONS}
    return data


class LocalPrimer:
    """Keeps the NUC's prompt cache warm while the PC answers, so that if the PC goes away
    the NUC resumes in seconds instead of re-reading the whole ~3,600-token prompt (~160 s).

    For every new system prompt + tool list it sees, it sends the NUC one throwaway request
    with that prefix (one output token), in the background, at most one at a time. The last
    one is saved (owner-only file) and replayed when the router starts, e.g. after a reboot.
    """

    def __init__(self) -> None:
        self._done: str | None = None
        self._busy = threading.Lock()

    @staticmethod
    def _key(data: dict) -> str:
        msgs = data.get("messages") or [{}]
        return hashlib.sha256(json.dumps([data.get("model"), msgs[0].get("content"), data.get("tools"),
                                          (data.get("options") or {}).get("num_ctx")]).encode()).hexdigest()

    def prime(self, data: dict) -> None:
        msgs = data.get("messages") or []
        if not msgs or msgs[0].get("role") != "system" or self._key(data) == self._done:
            return
        body = local_body({k: v for k, v in data.items() if k not in ("messages", "format")})
        body.update(stream=False, keep_alive=-1, think=False,
                    messages=[msgs[0], {"role": "user", "content": "[warm-up] ."}])
        body["options"]["num_predict"] = 1
        threading.Thread(target=self._send, args=(body,), daemon=True).start()

    def _send(self, body: dict) -> None:
        if not self._busy.acquire(blocking=False):
            return  # one at a time; the next request will try again
        try:
            key = self._key(body)
            if key == self._done:
                return
            c = _conn(CFG["local"], timeout=900)
            c.request("POST", "/api/chat", body=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
            ok = c.getresponse().status == 200
            c.close()
            if ok:
                self._done = key
                try:
                    PRIME_FILE.write_text(json.dumps(body), encoding="utf-8")
                    PRIME_FILE.chmod(0o600)
                except OSError:
                    pass
                print("[router] NUC brain warmed with the current prompt", flush=True)
        except (OSError, http.client.HTTPException):
            pass
        finally:
            self._busy.release()

    def replay_saved(self) -> None:
        try:
            body = json.loads(PRIME_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        threading.Thread(target=self._send, args=(body,), daemon=True).start()


PRIMER = LocalPrimer()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # keep the console quiet
        pass

    def _handle(self, method: str) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP_HEADERS}

        # Only chats go to the PC. Model lists and housekeeping stay on the NUC, so
        # Athena always sees her own model as installed.
        is_chat = self.path.startswith(("/api/chat", "/api/generate"))
        data = None
        if is_chat:
            try:
                data = json.loads(body)
                if not isinstance(data, dict):
                    data = None
            except ValueError:
                pass
        if data is not None and self.path.startswith("/api/chat") and CFG.get("cache_friendly", True):
            try:
                if cache_friendly(data):
                    body = json.dumps(data).encode()
            except (AttributeError, TypeError):
                pass
        local = json.dumps(local_body(data)).encode() if data is not None else body
        attempts = []
        if is_chat and (WATCH.pc_up() or wake_pc_brain()):
            pc_body = body
            if data is not None:
                pc_body = json.dumps({**data, "model": CFG["pc_model"]}).encode()
                if self.path.startswith("/api/chat"):
                    PRIMER.prime(data)  # keep the NUC ready in case the PC goes away
            attempts.append((CFG["pc"], pc_body))
        attempts.append((CFG["local"], local))  # the NUC itself, with the original model name

        for base, payload in attempts:
            try:
                upstream = _conn(base, timeout=900)
                upstream.request(method, self.path, body=payload or None, headers=headers)
                resp = upstream.getresponse()
                # Read the first piece before answering, so a brain that dies mid-reply
                # (step E: PC's Ollama killed while writing) can still be replaced by the NUC.
                first = resp.read1(65536)
            except (OSError, http.client.HTTPException):
                upstream.close()
                if base == CFG["pc"]:
                    WATCH.mark_down()  # PC just went away: fall back to the NUC
                    continue
                self.send_error(502, "Athena's brain (Ollama) isn't running on this machine")
                return
            if base == CFG["pc"] and is_chat and resp.status == 200 and not first:
                upstream.close()  # the PC closed the reply without a word: use the NUC
                WATCH.mark_down()
                continue
            if base == CFG["pc"] and resp.status >= 500:
                # The PC answered but its brain failed (e.g. graphics card out of memory
                # while gaming): answer from the NUC instead of passing the error on.
                resp.read()
                upstream.close()
                continue
            try:
                tail = self._relay(resp, first)
            except (OSError, http.client.HTTPException):
                tail = b""  # broke after part of the reply was sent: nothing more we can do
            finally:
                upstream.close()
            if is_chat and resp.status == 200:
                _record_reply(tail, "PC" if base == CFG["pc"] else "NUC")
            return

    def _relay(self, resp: http.client.HTTPResponse, first: bytes = b"") -> bytes:
        """Stream the response through (starting with `first`, already read); return its
        last bytes (the final JSON object)."""
        self.send_response(resp.status)
        for k, v in resp.getheaders():
            if k.lower() not in HOP_HEADERS:
                self.send_header(k, v)
        self.send_header("Transfer-Encoding", "chunked")
        self.send_header("Connection", "close")
        self.end_headers()
        tail = b""
        pending = [first] if first else []
        while chunk := (pending.pop() if pending else resp.read1(65536)):  # tokens as they arrive
            self.wfile.write(f"{len(chunk):X}\r\n".encode() + chunk + b"\r\n")
            self.wfile.flush()
            tail = (tail + chunk)[-8192:]
        self.wfile.write(b"0\r\n\r\n")
        self.wfile.flush()
        self.close_connection = True
        return tail

    def do_GET(self):
        if self.path == "/athena/brain":
            return self._brain()
        self._handle("GET")

    def _brain(self) -> None:
        """For the interface's Brain chip: which brain produced the last reply (read from
        that reply itself) and which one the next reply will most likely use."""
        if WATCH.pc_up():
            info = {"model": CFG["pc_model"], "where": "PC", "power_mode": True}
        else:
            info = {"model": _loaded_local_model(), "where": "NUC", "power_mode": False}
        with _last_lock:
            info["last_reply"] = dict(LAST_REPLY) if LAST_REPLY else None
        body = json.dumps(info).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        # The interface is served from 127.0.0.1:5174 and reaches this through an SSH tunnel.
        self.send_header("Access-Control-Allow-Origin", "http://127.0.0.1:5174")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        self._handle("POST")

    def do_DELETE(self):
        self._handle("DELETE")


class StatusOnlyHandler(Handler):
    def do_GET(self):
        if self.path == "/athena/brain":
            return self._brain()
        self.send_error(404, "status only")

    def do_POST(self):
        self.send_error(404, "status only")

    def do_DELETE(self):
        self.send_error(404, "status only")


def main() -> None:
    if "--status" in sys.argv:
        print("Power mode ON: Athena is using your gaming PC's brain." if PcWatch.check_now() else
              "Power mode OFF: Athena is using the NUC's own brain (PC off or not reachable).")
        return
    port = int(CFG["listen_port"])
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    # Status-only port for the HUD's Brain chip (tunnelled to the PC). It answers
    # /athena/brain and nothing else, so the tunnel can't be used to drive Ollama
    # (chat, pull or delete models) from the PC.
    status = ThreadingHTTPServer(("127.0.0.1", port + 1), StatusOnlyHandler)
    threading.Thread(target=status.serve_forever, daemon=True).start()
    print(f"[router] listening on 127.0.0.1:{port}; PC brain at {CFG['pc']} ({CFG['pc_model']}); "
          f"NUC settings {LOCAL_OPTIONS}", flush=True)
    WATCH.pc_up()
    PRIMER.replay_saved()  # warm the NUC's prompt cache after a restart
    server.serve_forever()


if __name__ == "__main__":
    main()
