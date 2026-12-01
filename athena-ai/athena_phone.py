"""Athena's phone gateway, on the NUC: her interface for your phone, private to your Tailscale.

    python3 athena_phone.py            (run by the athena-phone service; nuc-phone-setup.sh)

`tailscale serve` gives it an HTTPS address on your tailnet (https://athena.<tailnet>.ts.net) and
forwards to this gateway on 127.0.0.1:8090, adding who is asking (Tailscale-User-Login). The
gateway then:
  - lets in only the Tailscale logins listed in ~/.config/athena/phone.json ({"allow": [...]});
  - serves the interface (~/.openjarvis/hud) with ?via=phone;
  - passes on only the four calls the interface makes (info, chat, speak, listen) to her server
    on 127.0.0.1:8000, adding the server key itself, so the phone never holds the key;
  - passes /brain/athena/brain to the router's status-only port (the Brain chip);
  - logs every call (time, path, status, seconds; never message text) to logs/phone.log.
Nothing else on her server is reachable this way. To cut off a lost phone, remove it from your
Tailscale admin page (login.tailscale.com/admin/machines).
"""
from __future__ import annotations

import http.client
import json
import mimetypes
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOME = Path.home()
HUD = HOME / ".openjarvis" / "hud"
KEY_FILE = HOME / ".config" / "athena" / "server.key"
ALLOW_FILE = HOME / ".config" / "athena" / "phone.json"
LOG = HOME / ".openjarvis" / "logs" / "phone.log"
LISTEN = ("127.0.0.1", 8090)
SERVER = ("127.0.0.1", 8000)
ROUTER_STATUS = ("127.0.0.1", 11436)
CALLS = {("GET", "/v1/info"), ("POST", "/v1/chat/completions"),
         ("POST", "/v1/speech/synthesize"), ("POST", "/v1/speech/transcribe")}
STATIC = {"/athena-mark.png", "/athena-mark-gold.png", "/athena-crest.svg", "/athena.ico"}
APK = HOME / ".openjarvis" / "app" / "Athena.apk"
MAX_BODY = 25 * 1024 * 1024  # a spoken message is well under this
MANIFEST = json.dumps({
    "name": "Athena", "short_name": "Athena", "start_url": "/?via=phone", "scope": "/",
    "display": "standalone", "background_color": "#0d0817", "theme_color": "#0d0817",
    "icons": [{"src": "/athena-mark.png", "sizes": "512x512", "type": "image/png", "purpose": "any"}],
}).encode()


def allowed() -> set[str]:
    try:
        return set(json.loads(ALLOW_FILE.read_text(encoding="utf-8")).get("allow", []))
    except (OSError, ValueError):
        return set()


def server_key() -> str:
    return KEY_FILE.read_text(encoding="utf-8").strip() if KEY_FILE.exists() else ""


def log(line: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


class Gateway(BaseHTTPRequestHandler):
    server_version = "athena-phone"
    sys_version = ""

    def log_message(self, *args) -> None:  # our own log instead
        pass

    def _send(self, status: int, body: bytes, ctype: str = "text/plain; charset=utf-8", cache: bool = False) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "max-age=3600" if cache else "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def _handle(self, method: str) -> None:
        t0 = time.time()
        path = self.path.split("?", 1)[0]
        who = self.headers.get("Tailscale-User-Login", "")
        status = 0
        try:
            if not who or who not in allowed():
                status = 403
                self._send(403, b"Not allowed. Sign in to Tailscale with your own account.")
            elif method == "GET" and path == "/":
                status = 200
                self._send(200, (HUD / "index.html").read_bytes(), "text/html; charset=utf-8")
            elif method == "GET" and path == "/manifest.webmanifest":
                status = 200
                self._send(200, MANIFEST, "application/manifest+json", cache=True)
            elif method == "GET" and path == "/Athena.apk" and APK.is_file():
                # The Android app (android/), for installing on an allowed phone.
                status = 200
                self._send(200, APK.read_bytes(), "application/vnd.android.package-archive")
            elif method == "GET" and path in STATIC:
                status = 200
                f = HUD / path.lstrip("/")
                self._send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream", cache=True)
            elif method == "GET" and path == "/brain/athena/brain":
                status = self._forward(ROUTER_STATUS, "GET", "/athena/brain", None, {}, timeout=5)
            elif (method, path) in CALLS:
                length = int(self.headers.get("Content-Length") or 0)
                if length > MAX_BODY:
                    status = 413
                    self._send(413, b"Too big.")
                else:
                    body = self.rfile.read(length) if length else None
                    headers = {"Authorization": "Bearer " + server_key()}
                    if self.headers.get("Content-Type"):
                        headers["Content-Type"] = self.headers["Content-Type"]
                    status = self._forward(SERVER, method, path, body, headers, timeout=330)
            else:
                status = 404
                self._send(404, b"Not here.")
        except (OSError, http.client.HTTPException) as e:
            if not status or status == 200:
                status = 502
                try:
                    self._send(502, json.dumps({"detail": f"Athena's server isn't answering ({type(e).__name__})."}).encode(),
                               "application/json")
                except OSError:
                    pass
        finally:
            log(json.dumps({"at": round(t0, 3), "who": who.split("@")[0], "via": "app" if (self.headers.get("User-Agent") or "").startswith("Dalvik/") else "web", "method": method, "path": path,
                            "status": status, "seconds": round(time.time() - t0, 3)}))

    def _forward(self, target: tuple[str, int], method: str, path: str, body: bytes | None,
                 headers: dict, timeout: float) -> int:
        c = http.client.HTTPConnection(*target, timeout=timeout)
        try:
            c.request(method, path, body=body, headers=headers)
            r = c.getresponse()
            data = r.read()
            self._send(r.status, data, r.getheader("Content-Type") or "application/octet-stream")
            return r.status
        finally:
            c.close()

    def do_GET(self) -> None:
        self._handle("GET")

    def do_POST(self) -> None:
        self._handle("POST")


if __name__ == "__main__":
    print(f"[phone] gateway on {LISTEN[0]}:{LISTEN[1]}; allowed logins: {len(allowed())}", flush=True)
    ThreadingHTTPServer(LISTEN, Gateway).serve_forever()
