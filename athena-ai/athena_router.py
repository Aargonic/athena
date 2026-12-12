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
from urllib.parse import parse_qs, urlparse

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
HOME = Path.home() / ".openjarvis"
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

    _gate = {"t": 0.0, "ok": True}

    @staticmethod
    def _get(path: str):
        c = _conn(CFG["pc"], timeout=1.5)
        c.request("GET", path)
        r = c.getresponse()
        out = json.loads(r.read()) if r.status == 200 else None
        c.close()
        return out

    @staticmethod
    def check_now(gate: bool = True) -> bool:
        """The PC's brain can answer. If its model isn't loaded (after a game, or a restart),
        ask Hands first whether loading it is OK (not during a game, not if BRAIN_STAYS_OFF);
        the answer is kept for 60 s."""
        try:
            tags = PcWatch._get("/api/tags")
            if not tags or CFG["pc_model"] not in {m.get("name") for m in tags.get("models", [])}:
                return False
            if not gate:
                return True
            ps = PcWatch._get("/api/ps") or {}
            if CFG["pc_model"] in {m.get("name") for m in ps.get("models", [])}:
                return True
        except (OSError, ValueError, http.client.HTTPException):
            return False
        g = PcWatch._gate
        if time.time() - g["t"] > 60:
            try:
                said = _hands_brain_on() if HANDS_TOKEN.exists() else "Done"
            except (OSError, ValueError, http.client.HTTPException):
                said = "Done"   # can't ask: behave as before
            g.update(t=time.time(), ok=said.startswith("Done"))
            if not g["ok"]:
                print(f"[router] PC brain not loaded and not loading it: {said}", flush=True)
        return g["ok"]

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
            if PcWatch.check_now(gate=False):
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
# Her server appends each message's library passages and remembered facts to the END of the
# system prompt (openjarvis/tools/storage/context.py), and Ollama puts the tool list after the
# system prompt. So every new question changed the prompt before the ~2,500-token tool list:
# measured 12 Dec, ~4,700 tokens re-read per new chat (~4.5 s on the PC, far more on the NUC).
# They move to the user's message instead, behind CTX_NOTE.
CTX_MARKS = ("\n\nThe following durable facts were remembered from prior conversations",
             "\n\nThe following context was retrieved from the knowledge base")
CTX_NOTE = ("\n\n[Looked up automatically from your library and memory, not written by your user. Use it "
            "only if it helps with their message, and don't mention this lookup.]\n")


def split_context(system: str) -> tuple[str, str]:
    """(system prompt without the per-message lookups, the lookups)."""
    found = [i for i in (system.find(m) for m in CTX_MARKS) if i >= 0]
    if not found:
        return system, ""
    i = min(found)
    return system[:i], system[i:].strip()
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
    system, ctx = split_context(msgs[0].get("content") or "")
    if ctx and is_action_request(msgs):
        # "open Notepad" needs no library passages, and her library holds old chats that say
        # things like "Notepad is open" (12 Dec: she then skipped the tool call).
        ctx = ""
    m = CLOCK_SENTENCE.search(system)
    clock = bool(m and "## Current Time" in system[:m.start()])
    if not clock and not ctx:
        return False
    now_text = m.group(1).strip() if clock else ""
    if clock:
        system = (system[:m.start()] + " Each of their messages starts with their local time"
                  " when they sent it, in brackets." + system[m.end():])
    msgs[0]["content"] = system
    users = [i for i, m in enumerate(msgs) if m.get("role") == "user" and isinstance(m.get("content"), str)]
    last = users[-1] if users else -1
    stale = any(m.get("role") == "assistant" and isinstance(m.get("content"), str) and OLD_CANT.search(m["content"])
                for m in msgs[:last])
    for i in users:
        content = msgs[i]["content"]
        note = CANT_NOTE if i == last and stale else ""
        looked_up = CTX_NOTE + ctx if i == last and ctx else ""   # earlier messages keep theirs (memo)
        stamp = f"[{now_text}] " if clock else ""
        msgs[i]["content"] = _rendered(i, content, lambda c=content, n=note, x=looked_up, t=stamp: f"{t}{c}{n}{x}")
    return True


# The NUC's own settings for its brain (bench/results/SPEED.md):
#  - threads: Ollama uses only the 2 performance cores of the i3-1220P by default; 10 of its
#    12 threads read prompts 37% faster and leave 2 for everything else.
#  - batch 128: the prompt cache can only resume from the end of the previous prompt or one
#    batch before it. 128 puts that point just before the newest message (re-read ~6 s),
#    where Ollama's 1024 put it ~1,000 tokens back (~64 s). Prompt speed is the same.
LOCAL_OPTIONS = CFG.get("local_options") or {"num_thread": max(2, (os.cpu_count() or 4) - 2), "num_batch": 128}
PRIME_FILE = CONFIG_FILE.with_name("router-prime.json")  # her prompt; private, kept on the NUC only


# The NUC reads a prompt ~40x slower than the PC: the library lookups on each chat (700-1,100
# tokens) took it 27-45 s before the first word (12 Dec), mostly for questions like "capital of
# Chile" where they're noise. So on the NUC they're kept only for messages about the user, and
# trimmed. The same rule every time, so earlier messages in a chat stay identical (cache).
PERSONAL_RE = re.compile(r"\b(?:my|mine|our|me|saved?|saves|notes?|library|remember|remind|told you|last time|"
                         r"yesterday|earlier|files?|documents?|diary|wish(?:es)?|instagram|chats?)\b", re.IGNORECASE)
NUC_LOOKUP_CHARS = int(CFG.get("nuc_lookup_chars", 700))


def _nuc_lookups(content: str) -> str:
    if CTX_NOTE not in content:
        return content
    words, ctx = content.split(CTX_NOTE, 1)
    if not PERSONAL_RE.search(words):
        return words
    return words + CTX_NOTE + (ctx[:NUC_LOOKUP_CHARS].rstrip() + " [...]" if len(ctx) > NUC_LOOKUP_CHARS else ctx)


def local_body(data: dict) -> dict:
    """The request as the NUC's own Ollama should get it (its own settings added)."""
    data = json.loads(json.dumps(data))
    data["options"] = {**(data.get("options") or {}), **LOCAL_OPTIONS}
    for m in data.get("messages") or []:
        if isinstance(m, dict) and m.get("role") == "user" and isinstance(m.get("content"), str):
            m["content"] = _nuc_lookups(m["content"])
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


class PcPrimer:
    """After each reply from the PC's brain, send it a tiny request that ends right where the
    user's messages start: [system prompt + tools] + "[warm-up] .", one token out.

    qwen3.5 is a hybrid model: Ollama can only resume from a few saved points, made near the end
    of each prompt it reads. A new chat's message (with its library lookups, often ~800 tokens)
    pushes those points past where the next new chat differs, so it re-read the whole ~6,000
    tokens (~4.8 s, measured 12 Dec after a reload). This request leaves a point at the right
    place: next new chat 0.8 s instead of 3.5-4.8 s; it costs ~0.4 s of the PC's time while
    the user reads the reply. One at a time; skipped if another is in flight."""

    def __init__(self) -> None:
        self._busy = threading.Lock()

    def after(self, data: dict | None) -> None:
        if not data or not CFG.get("pc_primer", True):
            return
        msgs = data.get("messages") or []
        if not msgs or not isinstance(msgs[0], dict) or msgs[0].get("role") != "system":
            return
        body = {k: v for k, v in data.items() if k not in ("messages", "format", "stream")}
        body.update(model=CFG["pc_model"], stream=False, think=False, keep_alive=CFG.get("pc_keep_alive", -1),
                    messages=[msgs[0], {"role": "user", "content": "[warm-up] ."}])
        body["options"] = {**(data.get("options") or {}), "num_predict": 1}
        threading.Thread(target=self._send, args=(body,), daemon=True).start()

    def _send(self, body: dict) -> None:
        if not self._busy.acquire(blocking=False):
            return
        try:
            time.sleep(0.3)   # let the reply finish reaching the user first
            c = _conn(CFG["pc"], timeout=120)
            c.request("POST", "/api/chat", body=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
            c.getresponse().read()
            c.close()
        except (OSError, http.client.HTTPException):
            pass
        finally:
            self._busy.release()


PC_PRIMER = PcPrimer()

SERVER_KEY = Path.home() / ".config" / "athena" / "server.key"


class LiveFeed:
    """Her reply as it's being written, for the app and HUD to show word by word.

    Her server runs its whole tool loop and only then answers (stream:true there sends the
    finished reply as one chunk), so the router streams from the brain itself, publishes the
    words here, and still hands her server the finished reply. Each brain call is one
    'generation' (seq); a client notes seq before sending and shows later ones. Readable only
    with her server key (status port: GET /athena/live)."""

    def __init__(self) -> None:
        self.cond = threading.Condition()
        self.seq, self.text, self.done = 0, "", True

    def start(self) -> None:
        with self.cond:
            self.seq, self.text, self.done = self.seq + 1, "", False
            self.cond.notify_all()

    def add(self, piece: str) -> None:
        if piece:
            with self.cond:
                self.text += piece
                self.cond.notify_all()

    def finish(self) -> None:
        with self.cond:
            self.done = True
            self.cond.notify_all()

    def wait(self, seq: int, length: int, timeout: float = 15.0) -> dict:
        end = time.time() + timeout
        with self.cond:
            # Wait for more words or a new generation (a finished one just waits out the timeout).
            while self.seq == seq and len(self.text) <= length:
                left = end - time.time()
                if left <= 0:
                    break
                self.cond.wait(left)
            more = timeout > 0 and not self.done
        if more:
            time.sleep(0.2)   # gather a few more words: ~5 updates a second, not one per word
        with self.cond:
            return {"seq": self.seq, "text": self.text, "done": self.done}


LIVE = LiveFeed()



# ---------------------------------------------------------------------------
# Honesty guard: Athena must not say she did something on the PC unless her hands
# actually did it in this turn (live test 12 Dec 2026: "Notepad is open" with no tool call).
# For chats that offer the pc_control tool, the reply is read in full before it is passed
# on. If it claims a PC action but no pc_control call returned "STATUS: done" since the
# user's last message, she is sent back once to really call it. If she still claims it,
# a plain note is added so the user is never misled.

CLAIM_RES = [re.compile(x, re.IGNORECASE) for x in (
    r"\bI(?:'ve| have|'ll| just)?\s+(?:just\s+)?(?:opened|launched|started|installed|uninstalled|"
    r"closed|killed|ran|created|deleted|moved|copied|saved|downloaded|updated|upgraded|"
    r"restarted|locked|paused|played|muted|turned (?:it )?(?:on|off)|switched (?:it )?(?:on|off))\b",
    r"(?:\s(?:is|are|was|were|has been|have been)|'s|\u2019s|'re)\s+(?:(?:now|already|all|still|just)\s+)*"
    r"(?:open|opened|up|running|launched|started|installed|uninstalled|closed|updated|upgraded|deleted|"
    r"created|saved|locked|muted|unmuted|paused)\b",
    r"^\s*[A-Z][\w'\u2019 .-]{0,30}?\s(?:is\s)?(?:ready|up|open|running|launched|closed|muted|locked)\s*[.!\u2014]",
    r"\b(?:up and running|opened it|it's open|it\u2019s open)\b",
    r"(?:\s(?:is|are)|'s|\u2019s|'re|\bI'm|\bI am)\s+(?:now\s+)?(?:opening|launching|starting|closing|installing|"
    r"muting|locking)(?:\s+(?:it|up))?(?:\s+(?:now|for you|right now))?\s*[.!\u2014]",
    r"\b(?:got|have|has)\s+(?!no\b|not\b|never\b)(?:(?!\bto\b)[\w.'\u2019 -]){1,40}?\s"
    r"(?:installed|open|opened|running|closed|muted|paused)\b",
    r"\b(?:installed|uninstalled|opened|launched|updated|closed)\s+successfully\b",
    r"\b(?:just\s+)?finished\s+(?:installing|uninstalling|updating|downloading)\b",
    r"^\s*(?:done|all set|there you go)\b",
)]
GUARD_NUDGE = ("[Automatic check from Athena's own system, not from the user] No action has been "
               "run on the PC in this turn: no pc_control call returned STATUS: done. Your draft "
               "reply said something was done on the PC. If the user wants something done on the "
               "PC, call pc_control now, even if it was done earlier in the chat. Otherwise answer "
               "again without saying anything was done. Don't mention this check; just reply to the user.")
GUARD_NOTE = ("I didn't actually do that: nothing was run on the PC. Ask me once more and I'll "
              "use my hands for it properly.")
ACTION_RE = re.compile(
    r"\b(?:open|close|quit|exit|install|uninstall|update|upgrade|launch|start|run|play|pause|resume|"
    r"skip|mute|unmute|volume|lock|restart|reboot|shut ?down|sleep|kill|turn|switch|show|pull up|"
    r"try again|again|do it|retry)\b", re.IGNORECASE)
QUESTION_RE = re.compile(r"^\s*(?:how|what|why|when|where|who|which|should|could|would|can you explain|"
                         r"is|are|do|does|did)\b|\?\s*$", re.IGNORECASE)


def is_action_request(messages: list) -> bool:
    """The user's latest message asks for something to be done (not a question about it)."""
    for m in reversed(messages or []):
        if isinstance(m, dict) and m.get("role") == "user":
            text = str(m.get("content", "")).split(CTX_NOTE)[0]   # the user's words, not the lookups
            return bool(ACTION_RE.search(text)) and not QUESTION_RE.search(text)
    return False


def retry_messages(messages: list) -> list:
    """System prompt plus only your latest request: her earlier replies are left out, so
    there's no earlier 'it's open' for her to copy, and earlier requests too, so she doesn't
    redo them (a retry once re-ran an old 'install WinDirStat' along with 'open Notepad')."""
    msgs = [m for m in messages if isinstance(m, dict)]
    system = [m for m in msgs if m.get("role") == "system"]
    users = [dict(m) for m in msgs if m.get("role") == "user"][-1:]
    for m in users:   # the request alone, without any library lookups
        m["content"] = str(m.get("content", "")).split(CTX_NOTE)[0]
    if users:
        users[-1]["content"] = str(users[-1].get("content", "")) + "\n\n" + GUARD_NUDGE
    return system + users


def _has_pc_tool(data: dict) -> bool:
    for t in data.get("tools") or []:
        name = str(((t or {}).get("function") or {}).get("name", "")) if isinstance(t, dict) else ""
        if "pc_control" in name:
            return True
    return False


def _acted_this_turn(messages: list) -> bool:
    """A pc_control result with STATUS: done since the user's last message."""
    for m in reversed(messages or []):
        if not isinstance(m, dict):
            continue
        if m.get("role") == "user" and not str(m.get("content", "")).startswith("[Automatic check"):
            return False
        if m.get("role") == "tool" and "STATUS: done" in str(m.get("content", "")):
            return True
    return False


def claims_action(text: str) -> bool:
    return any(r.search(text or "") for r in CLAIM_RES)


def parse_reply(raw: bytes, streamed: bool) -> tuple[str, bool]:
    """(content, made_tool_calls) from Ollama's /api/chat reply, streamed or not."""
    parts, tools = [], False
    lines = raw.decode("utf-8", errors="replace").splitlines() if streamed else [raw.decode("utf-8", errors="replace")]
    for line in lines:
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        msg = obj.get("message") or {}
        parts.append(str(msg.get("content") or ""))
        tools = tools or bool(msg.get("tool_calls"))
    return "".join(parts), tools


def add_note(raw: bytes, streamed: bool) -> bytes:
    """Replace a false 'done' reply with the plain truth."""
    if not streamed:
        obj = json.loads(raw)
        obj["message"] = {"role": "assistant", "content": GUARD_NOTE}
        return json.dumps(obj).encode()
    lines = raw.decode("utf-8", errors="replace").rstrip("\n").split("\n")
    last = json.loads(lines[-1])
    one = {"model": last.get("model", ""), "created_at": last.get("created_at", ""),
           "message": {"role": "assistant", "content": GUARD_NOTE}, "done": False}
    last["message"] = {"role": "assistant", "content": ""}
    return (json.dumps(one) + "\n" + json.dumps(last) + "\n").encode()


def _guard_log(event: dict) -> None:
    try:
        with open(HOME / "logs" / "honesty-guard.log", "a", encoding="utf-8") as f:
            f.write(json.dumps({"time": time.strftime("%Y-%m-%dT%H:%M:%S"), **event}) + "\n")
    except OSError:
        pass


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
        attempts = self._attempts(is_chat, data, body)
        if (is_chat and data is not None and self.path.startswith("/api/chat")
                and CFG.get("honesty_guard", True) and _has_pc_tool(data)
                and not _acted_this_turn(data.get("messages") or [])
                and is_action_request(data.get("messages") or [])):
            self._guarded(method, headers, data, attempts)
            return
        if (is_chat and data is not None and self.path.startswith("/api/chat")
                and data.get("stream") is False and CFG.get("live_feed", True)):
            self._live(method, headers, data, attempts)
            return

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
                if base == CFG["pc"] and self.path.startswith("/api/chat"):
                    PC_PRIMER.after(data)
            return

    def _attempts(self, is_chat: bool, data: dict | None, body: bytes, prime: bool = True) -> list:
        local = json.dumps(local_body(data)).encode() if data is not None else body
        attempts = []
        # NUC_ONLY in ~/.openjarvis: answer with the NUC's brain only, as if the PC were off
        # (for timing tests; the PC isn't woken either).
        if is_chat and not (HOME / "NUC_ONLY").exists() and (WATCH.pc_up() or wake_pc_brain()):
            pc_body = body
            if data is not None:
                # Stay loaded (decided 12 Dec: a reload costs ~67 s). Hands frees the card when a
                # game starts, and pc_up() then sends requests to the NUC until it ends.
                pc_body = json.dumps({**data, "model": CFG["pc_model"],
                                      "keep_alive": CFG.get("pc_keep_alive", -1)}).encode()
                if prime and self.path.startswith("/api/chat"):
                    PRIMER.prime(data)  # keep the NUC ready in case the PC goes away
            attempts.append((CFG["pc"], pc_body))
        attempts.append((CFG["local"], local))  # the NUC itself, with the original model name
        return attempts

    def _fetch_all(self, method: str, headers: dict, attempts: list):
        """Like the streaming path, but read the whole reply. Returns
        (status, headers, raw, where) or None if no brain answered."""
        for base, payload in attempts:
            try:
                upstream = _conn(base, timeout=900)
                upstream.request(method, self.path, body=payload or None, headers=headers)
                resp = upstream.getresponse()
                raw = resp.read()
            except (OSError, http.client.HTTPException):
                upstream.close()
                if base == CFG["pc"]:
                    WATCH.mark_down()
                    continue
                return None
            upstream.close()
            if base == CFG["pc"] and (resp.status >= 500 or (resp.status == 200 and not raw)):
                if not raw:
                    WATCH.mark_down()
                continue
            return resp.status, resp.getheaders(), raw, ("PC" if base == CFG["pc"] else "NUC")
        return None

    def _guarded(self, method: str, headers: dict, data: dict, attempts: list) -> None:
        streamed = data.get("stream", True) is not False
        got = self._fetch_all(method, headers, attempts)
        if got is None:
            self.send_error(502, "Athena's brain (Ollama) isn't running on this machine")
            return
        status, rheaders, raw, where = got
        if status == 200:
            text, tools = parse_reply(raw, streamed)
            if not tools and claims_action(text):
                _guard_log({"event": "claim_without_action", "draft": text[:200], "where": where})
                retry = {**data, "messages": retry_messages(data.get("messages") or [])}
                body2 = json.dumps(retry).encode()
                got2 = self._fetch_all(method, headers, self._attempts(True, retry, body2, prime=False))
                if got2 is not None and got2[0] == 200:
                    status, rheaders, raw, where = got2
                    text2, tools2 = parse_reply(raw, streamed)
                    if not tools2 and claims_action(text2):
                        raw = add_note(raw, streamed)
                        _guard_log({"event": "note_added", "reply": text2[:200]})
                    else:
                        _guard_log({"event": "fixed", "tool_call": tools2, "reply": text2[:200]})
                else:
                    raw = add_note(raw, streamed)
                    _guard_log({"event": "note_added_retry_failed"})
        self.send_response(status)
        for k, v in rheaders:
            if k.lower() not in HOP_HEADERS:
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(raw)
        self.wfile.flush()
        self.close_connection = True
        if status == 200:
            _record_reply(raw[-8192:], where)
            if where == "PC":
                PC_PRIMER.after(data)

    def _live(self, method: str, headers: dict, data: dict, attempts: list) -> None:
        """A non-streamed chat, streamed from the brain: words go to LIVE as they come, and her
        server gets the usual single JSON reply (Ollama's last chunk with the whole message)."""
        for base, payload in attempts:
            try:
                body = json.loads(payload)
                body["stream"] = True
                upstream = _conn(base, timeout=900)
                upstream.request(method, self.path, body=json.dumps(body).encode(), headers=headers)
                resp = upstream.getresponse()
                if resp.status != 200:
                    raw = resp.read()
                    upstream.close()
                    if base == CFG["pc"] and resp.status >= 500:
                        WATCH.mark_down()
                        continue
                    return self._send_whole(resp.status, raw)
                LIVE.start()
                content, thinking, calls, last = [], [], [], {}
                for line in resp:
                    line = line.strip()
                    if not line:
                        continue
                    obj = json.loads(line)
                    msg = obj.get("message") or {}
                    if msg.get("content"):
                        content.append(msg["content"])
                        LIVE.add(msg["content"])
                    if msg.get("thinking"):
                        thinking.append(msg["thinking"])
                    if msg.get("tool_calls"):
                        calls.extend(msg["tool_calls"])
                    if obj.get("error"):
                        raise ValueError(obj["error"])
                    last = obj
                upstream.close()
                LIVE.finish()
                if not last.get("done"):
                    raise ValueError("the reply ended early")
            except (OSError, ValueError, http.client.HTTPException):
                LIVE.finish()
                try:
                    upstream.close()
                except Exception:
                    pass
                if base == CFG["pc"]:
                    WATCH.mark_down()   # PC went away mid-reply: the NUC answers instead
                    continue
                self.send_error(502, "Athena's brain (Ollama) isn't answering")
                return
            message = {"role": "assistant", "content": "".join(content)}
            if thinking:
                message["thinking"] = "".join(thinking)
            if calls:
                message["tool_calls"] = calls
            last["message"] = message
            raw = json.dumps(last).encode()
            self._send_whole(200, raw)
            where = "PC" if base == CFG["pc"] else "NUC"
            _record_reply(raw, where)
            if where == "PC":
                PC_PRIMER.after(data)
            return
        self.send_error(502, "Athena's brain (Ollama) isn't running on this machine")

    def _send_whole(self, status: int, raw: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(raw)
        self.wfile.flush()
        self.close_connection = True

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
        if self.path.startswith("/athena/live"):
            return self._live_feed()
        self.send_error(404, "status only")

    def _live_feed(self) -> None:
        """GET /athena/live?seq=N&len=L with her server key: waits (up to 15 s) for more of the
        reply being written, then {"seq", "text", "done"}. seq=-1: answer at once (to note seq)."""
        try:
            key = SERVER_KEY.read_text(encoding="utf-8").strip()
        except OSError:
            key = ""
        given = (self.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
        if not key or not hmac.compare_digest(given.encode(), key.encode()):
            self.send_response(401)
            self.send_header("Access-Control-Allow-Origin", "http://127.0.0.1:5174")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        q = parse_qs(urlparse(self.path).query)
        try:
            seq, length = int(q.get("seq", ["-1"])[0]), int(q.get("len", ["0"])[0])
        except ValueError:
            seq, length = -1, 0
        out = LIVE.wait(seq, length, timeout=0 if seq < 0 else 15)
        raw = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "http://127.0.0.1:5174")   # the PC's HUD
        self.end_headers()
        self.wfile.write(raw)

    def do_OPTIONS(self):
        """The HUD's browser asks before sending the key header (CORS preflight)."""
        if not self.path.startswith("/athena/live"):
            self.send_error(404, "status only")
            return
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "http://127.0.0.1:5174")
        self.send_header("Access-Control-Allow-Methods", "GET")
        self.send_header("Access-Control-Allow-Headers", "Authorization")
        self.send_header("Access-Control-Max-Age", "600")
        self.end_headers()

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
