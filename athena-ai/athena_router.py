"""Athena's brain router (runs on the NUC).

Athena talks to this router instead of straight to Ollama. For every chat it
checks whether the gaming PC's brain is reachable over the direct cable:

  PC on   -> the chat goes to the PC's Ollama (fast, graphics card), using pc_model
  PC off  -> the chat goes to the NUC's own Ollama, using the NUC's own model

So "power mode" switches on and off by itself, even in the middle of a session.
If the PC drops out during a request, that request is retried on the NUC.

Settings come from router.json next to this script (written by nuc-setup.ps1):
  {"listen_port": 11435, "local": "http://127.0.0.1:11434",
   "pc": "http://192.168.50.1:11434", "pc_model": "qwen3.5:35b-a3b"}

Run:  python athena_router.py            (normally started by `athena standby`)
      python athena_router.py --status   (show which brain is in use)
"""

from __future__ import annotations

import http.client
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

CONFIG_FILE = Path(__file__).resolve().parent / "router.json"
DEFAULTS = {
    "listen_port": 11435,
    "local": "http://127.0.0.1:11434",
    "pc": "http://192.168.50.1:11434",
    "pc_model": "qwen3.5:35b-a3b",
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
        attempts = []
        if is_chat and WATCH.pc_up():
            pc_body = body
            try:
                data = json.loads(body)
                data["model"] = CFG["pc_model"]
                pc_body = json.dumps(data).encode()
            except ValueError:
                pass
            attempts.append((CFG["pc"], pc_body))
        attempts.append((CFG["local"], body))  # the NUC itself, with the original model name

        for base, payload in attempts:
            try:
                upstream = _conn(base, timeout=900)
                upstream.request(method, self.path, body=payload or None, headers=headers)
                resp = upstream.getresponse()
            except OSError:
                if base == CFG["pc"]:
                    WATCH.mark_down()  # PC just went away: fall back to the NUC
                    continue
                self.send_error(502, "Athena's brain (Ollama) isn't running on this machine")
                return
            if base == CFG["pc"] and resp.status >= 500:
                # The PC answered but its brain failed (e.g. graphics card out of memory
                # while gaming): answer from the NUC instead of passing the error on.
                resp.read()
                upstream.close()
                continue
            try:
                tail = self._relay(resp)
            finally:
                upstream.close()
            if is_chat and resp.status == 200:
                _record_reply(tail, "PC" if base == CFG["pc"] else "NUC")
            return

    def _relay(self, resp: http.client.HTTPResponse) -> bytes:
        """Stream the response through; return its last bytes (the final JSON object)."""
        self.send_response(resp.status)
        for k, v in resp.getheaders():
            if k.lower() not in HOP_HEADERS:
                self.send_header(k, v)
        self.send_header("Transfer-Encoding", "chunked")
        self.send_header("Connection", "close")
        self.end_headers()
        tail = b""
        while chunk := resp.read1(65536):  # stream tokens through as they arrive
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
    print(f"[router] listening on 127.0.0.1:{port}; PC brain at {CFG['pc']} ({CFG['pc_model']})", flush=True)
    WATCH.pc_up()
    server.serve_forever()


if __name__ == "__main__":
    main()
