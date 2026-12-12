"""Athena's phone gateway, on the NUC: her interface for your phone, private to your Tailscale.

    python3 athena_phone.py            (run by the athena-phone service; nuc-phone-setup.sh)

`tailscale serve` gives it an HTTPS address on your tailnet (https://athena.<tailnet>.ts.net) and
forwards to this gateway on 127.0.0.1:8090, adding who is asking (Tailscale-User-Login). The
gateway then:
  - lets in only the Tailscale logins listed in ~/.config/athena/phone.json ({"allow": [...]});
  - serves the interface (~/.openjarvis/hud) with ?via=phone;
  - passes on only the four calls the interface makes (info, chat, speak, listen) to her server
    on 127.0.0.1:8000, adding the server key itself, so the phone never holds the key;
  - passes /brain/athena/brain to the router's status-only port (the Brain chip), and
    GET /v1/live (her reply as it's being written) to the same port with the server key;
  - keeps each chat reply in memory for 30 minutes under the id the app sends
    (X-Athena-Reply-Id), so a reply still reaches you if you left the app and Android dropped
    the connection: the app asks GET /v1/reply/<id> when you come back (202 = still thinking);
  - lists and downloads the files Athena made (Word/Excel/PowerPoint in Documents\\Athena on the
    PC): GET /v1/files and GET /v1/files/<name>, fetched from her hands on the PC with a signed
    request (the same key and signing as her own pc_control calls);
  - lists your sorted Instagram saves for the app's To-do and Watch later tabs: GET /v1/saves
    (read from the NUC's own files, athena_saves_digest.py);
  - logs every call (time, path, status, seconds; never message text or file names) to logs/phone.log.
Nothing else on her server is reachable this way. To cut off a lost phone, remove it from your
Tailscale admin page (login.tailscale.com/admin/machines).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import http.client
import json
import secrets
import urllib.parse
import mimetypes
import re
import threading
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
HANDS = ("192.168.50.1", 8765)
HANDS_TOKEN = HOME / ".config" / "athena" / "hands.token"
FILE_TYPES = {".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
              ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
              ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation"}
MAX_BODY = 25 * 1024 * 1024  # a spoken message is well under this
REPLY_ID = re.compile(r"[0-9a-f]{32}")
KEEP_SECONDS = 30 * 60
KEEP_MAX = 50
_replies: dict[tuple[str, str], tuple[float, tuple[int, bytes, str] | None]] = {}  # None = still thinking
_replies_lock = threading.Lock()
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


def keep_reply(key: tuple[str, str], reply: tuple[int, bytes, str] | None) -> None:
    """Remember a chat reply (or that one is on its way), in memory only, for KEEP_SECONDS."""
    now = time.time()
    with _replies_lock:
        for k in [k for k, (t, _) in _replies.items() if now - t > KEEP_SECONDS]:
            del _replies[k]
        while len(_replies) >= KEEP_MAX and key not in _replies:
            del _replies[min(_replies, key=lambda k: _replies[k][0])]
        _replies[key] = (now, reply)


def kept_reply(key: tuple[str, str]) -> tuple[bool, tuple[int, bytes, str] | None]:
    """(known, reply): reply is None while Athena is still thinking."""
    with _replies_lock:
        hit = _replies.get(key)
        if hit and time.time() - hit[0] > KEEP_SECONDS:
            del _replies[key]
            hit = None
    return (hit is not None, hit[1] if hit else None)


def hands(action: str, params: dict, timeout: float = 60) -> dict:
    """Ask Athena's hands on the PC (look actions only), signed like ai_team.pc_control_action."""
    token = HANDS_TOKEN.read_text(encoding="utf-8").strip() if HANDS_TOKEN.exists() else ""
    if not token:
        raise OSError("no hands token on the NUC")
    body = json.dumps({"action": action, "params": params, "user_words": "", "reason": "phone app"}).encode()
    ts, nonce = str(int(time.time())), secrets.token_hex(16)
    sig = hmac.new(token.encode(), f"{ts}\n{nonce}\n".encode() + body, hashlib.sha256).hexdigest()
    c = http.client.HTTPConnection(*HANDS, timeout=timeout)
    try:
        c.request("POST", "/act", body=body, headers={"Content-Type": "application/json", "X-Athena-Time": ts,
                                                      "X-Athena-Nonce": nonce, "X-Athena-Sig": sig})
        r = c.getresponse()
        data = r.read()
        if r.status != 200:
            raise OSError(f"the PC answered {r.status}")
        return json.loads(data)
    finally:
        c.close()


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
            elif method == "GET" and path.startswith("/v1/reply/"):
                # A chat reply the app missed (it was in the background and the connection dropped).
                rid = path[len("/v1/reply/"):]
                known, reply = kept_reply((who, rid)) if REPLY_ID.fullmatch(rid) else (False, None)
                if not known:
                    status = 404
                    self._send(404, b"No reply kept under that id.")
                elif reply is None:
                    status = 202
                    self._send(202, b"Still thinking.")
                else:
                    status = reply[0]
                    self._send(*reply)
            elif method == "GET" and (path == "/v1/files" or path.startswith("/v1/files/")):
                status = self._files(path)
                path = "/v1/files" if path == "/v1/files" else "/v1/files/<file>"  # no file names in the log
            elif method == "GET" and path == "/v1/saves":
                status = self._saves()
            elif method == "GET" and path == "/brain/athena/brain":
                status = self._forward(ROUTER_STATUS, "GET", "/athena/brain", None, {}, timeout=5)
            elif method == "GET" and path == "/v1/live":
                # Her reply as it's being written (the router's live feed), so the app can show it
                # word by word. Only two numbers are passed on; the key is added here.
                q = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
                try:
                    seq, ln = int(q.get("seq", ["-1"])[0]), int(q.get("len", ["0"])[0])
                except ValueError:
                    seq, ln = -1, 0
                status = self._forward(ROUTER_STATUS, "GET", f"/athena/live?seq={seq}&len={max(0, ln)}", None,
                                       {"Authorization": "Bearer " + server_key()}, timeout=25)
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
                    rid = (self.headers.get("X-Athena-Reply-Id") or "").lower()
                    keep = (who, rid) if path == "/v1/chat/completions" and REPLY_ID.fullmatch(rid) else None
                    if keep:
                        keep_reply(keep, None)
                    try:
                        status = self._forward(SERVER, method, path, body, headers, timeout=330, keep=keep)
                    except (OSError, http.client.HTTPException):
                        if keep and kept_reply(keep)[1] is None:
                            with _replies_lock:  # no reply is coming; don't leave the app waiting
                                _replies.pop(keep, None)
                        raise
            else:
                status = 404
                self._send(404, b"Not here.")
        except (OSError, http.client.HTTPException) as e:
            if not status or status == 200:
                status = 502  # (for a kept chat reply: answered, but the phone had gone)
                try:
                    self._send(502, json.dumps({"detail": f"Athena's server isn't answering ({type(e).__name__})."}).encode(),
                               "application/json")
                except OSError:
                    pass
        finally:
            if path == "/v1/live" and status == 200:
                return   # several a second while she writes; not worth a log line each
            log(json.dumps({"at": round(t0, 3), "who": who.split("@")[0], "via": "app" if (self.headers.get("User-Agent") or "").startswith("Dalvik/") else "web", "method": method, "path": path,
                            "status": status, "seconds": round(time.time() - t0, 3)}))

    def _saves(self) -> int:
        """The app's To-do and Watch later tabs: your sorted Instagram saves (athena_saves_digest.py),
        read from the NUC's own files. Read-only; nothing is sent anywhere else."""
        try:
            import athena_saves_digest as d
            state = json.loads(d.STATE.read_text(encoding="utf-8")) if d.STATE.exists() else {}
            out: dict = {"todo": [], "watch": []}
            for p in sorted(d.parse_notes(), key=lambda p: p["date"], reverse=True):
                s = state.get(p["id"])
                if not s or s["do"] == "none":
                    continue
                item = {"do": s["do"], "topic": s["topic"], "summary": s["summary"] or p["head"][:80],
                        "by": p["user"], "saved": p["date"].isoformat(), "link": p.get("link", "")}
                out["watch" if s["do"] == "watch" else "todo"].append(item)
            self._send(200, json.dumps(out, ensure_ascii=False).encode(), "application/json")
            return 200
        except (OSError, ValueError) as e:
            self._send(502, json.dumps({"detail": f"Couldn't read the saves ({type(e).__name__})."}).encode(), "application/json")
            return 502

    def _files(self, path: str) -> int:
        """The phone app's Files list and downloads. The files stay on the PC; if it's off, say so."""
        try:
            if path == "/v1/files":
                reply = hands("made_files", {}, timeout=20)
                result = str(reply.get("result", ""))
                if not result.startswith("["):
                    self._send(502, json.dumps({"detail": result[:300]}).encode(), "application/json")
                    return 502
                self._send(200, result.encode(), "application/json")
                return 200
            name = urllib.parse.unquote(path[len("/v1/files/"):])
            ext = Path(name).suffix.lower()
            if name != Path(name).name or ext not in FILE_TYPES:
                self._send(404, b"Not here.")
                return 404
            reply = hands("fetch_made_file", {"name": name}, timeout=120)
            result = str(reply.get("result", ""))
            if not result.startswith("FILE "):
                code = 404 if reply.get("status") == "not_found" else 502
                self._send(code, json.dumps({"detail": result[:300]}).encode(), "application/json")
                return code
            data = base64.b64decode(result[5:])
            self.send_response(200)
            self.send_header("Content-Type", FILE_TYPES[ext])
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(name))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)
            return 200
        except (OSError, http.client.HTTPException, ValueError) as e:
            self._send(503, json.dumps({"detail": "The files are on the gaming PC, and it isn't answering "
                                                  f"(it may be off). They're also in OneDrive. ({type(e).__name__})"}).encode(),
                       "application/json")
            return 503

    def _forward(self, target: tuple[str, int], method: str, path: str, body: bytes | None,
                 headers: dict, timeout: float, keep: tuple[str, str] | None = None) -> int:
        c = http.client.HTTPConnection(*target, timeout=timeout)
        try:
            c.request(method, path, body=body, headers=headers)
            r = c.getresponse()
            data = r.read()
            ctype = r.getheader("Content-Type") or "application/octet-stream"
            if keep:
                keep_reply(keep, (r.status, data, ctype))  # before sending: the phone may be gone
            self._send(r.status, data, ctype)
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
