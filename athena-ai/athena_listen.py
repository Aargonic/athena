"""Athena's ears on the NUC: say "Athena, ..." in the room and she acts, even when the PC is off.

    python athena_listen.py                 run (the athena-listen service does this)
    python athena_listen.py --test a.wav    run a recording through the same steps, act on nothing

How it works, all on the NUC (nothing leaves the house, nothing is saved):
  1. The RØDE mic is read with `arecord` (16 kHz mono).
  2. Silero voice detection (bundled with faster-whisper) finds where speech starts and stops.
  3. Each stretch of speech is written down by faster-whisper (the "base" model, on 4 CPU threads).
  4. Only speech that STARTS with "Athena" (or "Hey Athena") counts; everything else is dropped.
     Saying just "Athena" and pausing works too: the next thing you say in 8 s is the command.
  5. "Switch on / wake the PC" is handled right here (Wake-on-LAN, the same as her gaming_pc tool),
     so it works in a second even when the PC is off. Anything else goes to her server like a chat
     message, and she can use her tools.
  6. Her answer is spoken through a speaker if one is set in listen.json ("out"); without one she
     acts silently.

Privacy: audio is never written to disk, and the log (logs/listen.log) has times and kinds of
events only, never what was said. To turn the microphone off completely:
    touch ~/.openjarvis/LISTEN_OFF        (remove the file to turn it back on)

Settings, all optional, in ~/.openjarvis/listen.json:
    {"mic": "plughw:CARD=MeC,DEV=0", "out": "", "model": "base", "threads": 4}
    out: an ALSA device for her voice, e.g. "plughw:CARD=PCH,DEV=0" (the NUC's jack); "" = silent.
"""
from __future__ import annotations

import datetime
import hmac
import http.client
import http.server
import io
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path

import numpy as np

HOME = Path.home()
OJ = HOME / ".openjarvis"
LOG = OJ / "logs" / "listen.log"
OFF_FILE = OJ / "LISTEN_OFF"
SETTINGS = OJ / "listen.json"
KEY_FILE = HOME / ".config" / "athena" / "server.key"
SERVER = ("127.0.0.1", 8000)
EAR_PORT = 8092              # "listen once" for the HUD's mic button (127.0.0.1 only, needs the server key)

RATE = 16000
CHUNK = 512                  # 32 ms: what Silero expects at 16 kHz
CONTEXT = 64
START_P, END_P = 0.5, 0.35   # speech probability to start / keep a segment
END_SILENCE = 0.7            # seconds of quiet that end a segment
PRE_ROLL = 0.3               # seconds kept from before speech started
MAX_SEGMENT = 12.0
MIN_SEGMENT = 0.4
ARMED_FOR = 8.0              # after a bare "Athena", seconds to wait for the command

WAKE = re.compile(r"^\W*(?:(?:hey|hi|ok|okay|yo)\W+)?(?:athena|athina|atheena|a thena|athene|atena)\b[\s,.!?:;-]*(.*)$",
                  re.IGNORECASE | re.DOTALL)
WAKE_PC = re.compile(
    r"\b(?:switch|turn|power|boot|start|fire)\s*(?:on|up)\b.*\b(?:pc|computer|gaming|desktop)\b"
    r"|\b(?:pc|computer|gaming pc|desktop)\b.*\b(?:on|up)\b"
    r"|\bwake\b.*\b(?:pc|computer|desktop)\b", re.IGNORECASE)
# "Athena, hide the chat" / "show the chat": the PC's HUD hides or shows its conversation. Only a whole
# short command counts (same pattern as CHAT_CMD in hud/index.html); it never goes to her brain.
CHAT_UI = re.compile(
    r"^\s*(?:hey\s+)?(?:athena[\s,!.]*)?(?:please\s+|can you\s+|could you\s+)?"
    r"(hide|close|put away|minimi[sz]e|show|open|unhide|restore|bring back|bring)\s+(?:the\s+|my\s+)?"
    r"(?:chat|conversation|messages)(?:\s+back)?(?:\s+please)?[\s.!?]*$", re.IGNORECASE)


def settings() -> dict:
    s = {"mic": "plughw:CARD=MeC,DEV=0", "out": "", "model": "base", "threads": 4, "only_me": True}
    try:
        s.update(json.loads(SETTINGS.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return s


DRY = False   # --test: print, log nothing, act on nothing


def log(event: str, **fields) -> None:
    """Times and kinds of events only; never what was said."""
    if DRY:
        return
    LOG.parent.mkdir(parents=True, exist_ok=True)
    entry = {"time": datetime.datetime.now().isoformat(timespec="seconds"), "event": event, **fields}
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


# ------------------------------------------------------------------ hearing
class Vad:
    """Silero voice detection, one 32 ms chunk at a time (faster-whisper's bundled model)."""

    def __init__(self):
        import onnxruntime
        from faster_whisper.vad import get_assets_path
        opts = onnxruntime.SessionOptions()
        opts.inter_op_num_threads = opts.intra_op_num_threads = 1
        opts.log_severity_level = 4
        self.session = onnxruntime.InferenceSession(os.path.join(get_assets_path(), "silero_vad_v6.onnx"),
                                                    providers=["CPUExecutionProvider"], sess_options=opts)
        self.reset()

    def reset(self) -> None:
        self.h = np.zeros((1, 1, 128), dtype="float32")
        self.c = np.zeros((1, 1, 128), dtype="float32")
        self.context = np.zeros((1, CONTEXT), dtype="float32")

    def __call__(self, chunk: np.ndarray) -> float:
        x = np.concatenate([self.context, chunk.reshape(1, CHUNK)], axis=1)
        out, self.h, self.c = self.session.run(None, {"input": x, "h": self.h, "c": self.c})
        self.context = chunk.reshape(1, CHUNK)[:, -CONTEXT:]
        return float(np.asarray(out).reshape(-1)[0])


class Segmenter:
    """Turns a stream of chunks into stretches of speech."""

    def __init__(self, vad: Vad):
        self.vad = vad
        self.pre: list[np.ndarray] = []
        self.speech: list[np.ndarray] | None = None
        self.quiet = 0

    def reset(self) -> None:
        self.vad.reset()
        self.pre, self.speech, self.quiet = [], None, 0

    def feed(self, chunk: np.ndarray) -> np.ndarray | None:
        p = self.vad(chunk)
        if self.speech is None:
            self.pre = (self.pre + [chunk])[-int(PRE_ROLL * RATE / CHUNK):]
            if p >= START_P:
                self.speech, self.quiet = self.pre + [chunk], 0
            return None
        self.speech.append(chunk)
        self.quiet = 0 if p >= END_P else self.quiet + 1
        too_long = len(self.speech) * CHUNK / RATE >= MAX_SEGMENT
        if self.quiet * CHUNK / RATE >= END_SILENCE or too_long:
            seg = np.concatenate(self.speech)
            self.speech, self.pre, self.quiet = None, [], 0
            if too_long:
                self.vad.reset()
            return seg if len(seg) / RATE >= MIN_SEGMENT else None
        return None


class Ears:
    def __init__(self, cfg: dict):
        from faster_whisper import WhisperModel
        self.model = WhisperModel(cfg["model"], device="cpu", compute_type="int8", cpu_threads=int(cfg["threads"]))

    def write_down(self, audio: np.ndarray) -> str:
        segments, _ = self.model.transcribe(audio, language="en", beam_size=1, vad_filter=False,
                                            condition_on_previous_text=False, initial_prompt="Athena,")
        return " ".join(s.text.strip() for s in segments).strip()


# ------------------------------------------------------------------ acting
def server_key() -> str:
    return KEY_FILE.read_text(encoding="utf-8").strip() if KEY_FILE.exists() else ""


def server(method: str, path: str, body: dict | None = None, timeout: float = 330) -> tuple[int, bytes]:
    c = http.client.HTTPConnection(*SERVER, timeout=timeout)
    try:
        headers = {"Authorization": "Bearer " + server_key()}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        c.request(method, path, body=data, headers=headers)
        r = c.getresponse()
        return r.status, r.read()
    finally:
        c.close()


class PcSpeaker:
    """The PC's speakers (the monitor), while the PC is on: athena_speaker.pyw on the PC asks for
    speech over its SSH tunnel (GET /speech, a long wait), plays it, and says when it's done."""

    def __init__(self):
        self.lock = threading.Condition()
        self.pending: tuple[str, bytes, float] | None = None   # (id, wav, when queued)
        self.played: set[str] = set()
        self.last_seen = 0.0

    def connected(self) -> bool:
        return time.time() - self.last_seen < 40   # it asks again at least every ~25 s

    def play(self, wav: bytes, seconds: float) -> bool:
        """Queue it and wait until the PC has played it (False if it didn't in time)."""
        sid = os.urandom(8).hex()
        with self.lock:
            self.pending = (sid, wav, time.time())
            self.lock.notify_all()
            ok = self.lock.wait_for(lambda: sid in self.played, timeout=seconds + 10)
            if self.pending and self.pending[0] == sid:
                self.pending = None
            self.played.discard(sid)
            return ok

    def take(self, wait: float = 25) -> tuple[str, bytes] | None:
        """For the PC's GET /speech."""
        with self.lock:
            self.last_seen = time.time()
            self.lock.wait_for(lambda: self.pending is not None and time.time() - self.pending[2] < 20, timeout=wait)
            self.last_seen = time.time()
            if self.pending and time.time() - self.pending[2] < 20:
                sid, wav, _ = self.pending
                self.pending = None
                return sid, wav
            return None

    def done(self, sid: str) -> None:
        with self.lock:
            self.played.add(sid)
            self.lock.notify_all()


def wav_seconds(wav: bytes) -> float:
    try:
        with wave.open(io.BytesIO(wav)) as w:
            return w.getnframes() / w.getframerate()
    except (wave.Error, EOFError):
        return 30.0


class Feed:
    """What happened in the room, for the HUD (GET /events): kept in memory only, the last 30."""

    def __init__(self):
        self.lock = threading.Condition()
        self.items: list[dict] = []
        self.seq = 0

    def publish(self, kind: str, **fields) -> None:
        with self.lock:
            self.seq += 1
            self.items = (self.items + [{"id": self.seq, "time": time.time(), "kind": kind, **fields}])[-30:]
            self.lock.notify_all()

    def after(self, last: int, wait: float = 25) -> dict:
        with self.lock:
            if last < 0:
                return {"last": self.seq, "events": []}
            self.lock.wait_for(lambda: self.seq > last, timeout=wait)
            return {"last": self.seq, "events": [e for e in self.items if e["id"] > last]}


FEED = Feed()


class Mouth:
    """Speaks through the NUC's own speaker if one is set ("out"), else through the PC's speakers
    while the PC is on, else stays silent. The mic is muted while she talks."""

    def __init__(self, cfg: dict):
        self.out = cfg.get("out") or ""
        self.pc = PcSpeaker()
        self.talking = threading.Event()

    def can_speak(self) -> bool:
        return bool(self.out) or self.pc.connected()

    @staticmethod
    def sentences(text: str) -> list[str]:
        """Speakable pieces: one sentence each, tiny ones joined to the next, long ones cut at commas."""
        text = re.sub(r"[*_#`>|\[\]]", "", text)[:3000]
        text = re.sub(r"\s+", " ", text).strip()
        raw = re.split(r"(?<=[.!?;:])\s+(?=[A-Z0-9\"'(])", text)
        out: list[str] = []
        for r in raw:
            while len(r) > 300:   # a very long sentence: cut at a comma near the middle
                cut = r.rfind(", ", 0, 300)
                cut = cut + 1 if cut > 60 else (r.rfind(" ", 0, 300) if r.rfind(" ", 0, 300) > 60 else 300)
                out.append(r[:cut].strip())
                r = r[cut:].strip()
            if out and len(out[-1]) < 25:
                out[-1] = out[-1] + " " + r
            elif r:
                out.append(r)
        return [o for o in out if o.strip(" .,!?")]

    @staticmethod
    def synth(text: str) -> bytes | None:
        try:
            code, wav = server("POST", "/v1/speech/synthesize", {"text": text}, timeout=120)
            return wav if code == 200 else None
        except (OSError, http.client.HTTPException):
            return None

    def warm(self) -> None:
        """Load the speech model now, so the first reply isn't slow (its first use takes ~20 s)."""
        threading.Thread(target=self.synth, args=("Ready.",), daemon=True).start()

    def say(self, text: str) -> None:
        """Speak sentence by sentence: the first plays while the next ones are being made."""
        if not text.strip() or not self.can_speak():
            return
        parts = self.sentences(text)
        if not parts:
            return
        made: queue.Queue = queue.Queue()

        def make() -> None:
            for part in parts:
                made.put(self.synth(part))
            made.put(None)

        t0 = time.time()
        first = None
        played = 0
        threading.Thread(target=make, daemon=True).start()
        self.talking.set()
        try:
            while True:
                wav = made.get(timeout=180)
                if wav is None:
                    break
                if first is None:
                    first = time.time() - t0
                if self.out:
                    subprocess.run(["aplay", "-q", "-D", self.out, "-"], input=wav, timeout=300, check=False)
                elif not self.pc.play(wav, wav_seconds(wav)):
                    break   # the PC went away
                played += 1
        except (OSError, subprocess.SubprocessError, queue.Empty):
            pass
        finally:
            log("spoke", where="nuc" if self.out else "pc", pieces=len(parts), played=played,
                first_audio_s=round(first, 1) if first is not None else None, total_s=round(time.time() - t0, 1))
            time.sleep(0.5)   # let the room go quiet before listening again
            self.talking.clear()


class Brain:
    """Hands each command to Athena, with the last few minutes of voice conversation."""

    def __init__(self):
        self.history: list[dict] = []
        self.last = 0.0
        self.model = ""

    def ask(self, text: str) -> str:
        if time.time() - self.last > 300:
            self.history = []
        if not self.model:
            code, b = server("GET", "/v1/info", timeout=10)
            self.model = json.loads(b).get("model", "") if code == 200 else ""
        self.history.append({"role": "user", "content": text})
        msgs = [{"role": "system", "content": "Your user said this out loud in the room, through the microphone on "
                                                "the NUC; they may not be at a screen. Answer in one or two short "
                                                "spoken sentences."}] + self.history[-8:]
        code, b = server("POST", "/v1/chat/completions", {"model": self.model, "messages": msgs, "stream": False})
        reply = json.loads(b)["choices"][0]["message"].get("content", "").strip() if code == 200 else ""
        if reply:
            self.history.append({"role": "assistant", "content": reply})
        self.last = time.time()
        return reply


def wake_pc() -> str:
    sys.path.insert(0, str(OJ))
    from ai_team import gaming_pc_action   # Wake-on-LAN, the same code as her gaming_pc tool
    return gaming_pc_action("wake")


# ------------------------------------------------------------------ the loop
def parse(text: str, armed: bool) -> tuple[str, str]:
    """('ignore' | 'armed' | 'command', command text)."""
    m = WAKE.match(text)
    if m:
        rest = m.group(1).strip(" .,!?")
        return ("command", rest) if rest else ("armed", "")
    if armed and text.strip(" .,!?"):
        return "command", text.strip(" .,!?")
    return "ignore", ""


def _distance(a: str, b: str) -> int:
    d = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(b) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (a[i - 1] != b[j - 1]))
            prev, d[j] = d[j], cur
    return d[len(b)]


def close_to_athena(text: str) -> bool:
    w = re.findall(r"[a-z]+", text.lower())
    w = w[1:] if w[:1] and w[0] in ("hey", "hi", "ok", "okay", "yo") else w
    return any(_distance(cand, "athena") <= 2 for cand in (w[0] if w else "", "".join(w[:2]), "".join(w[:3])))


def kind_of(command: str) -> str:
    if CHAT_UI.match(command):
        return "chat_ui"
    return "wake_pc" if WAKE_PC.search(command) else "chat"


class Listener:
    def __init__(self, cfg: dict, dry: bool = False):
        self.cfg, self.dry = cfg, dry
        self.ears = Ears(cfg)
        self.seg = Segmenter(Vad())
        self.mouth = Mouth(cfg)
        self.brain = Brain()
        self.armed_until = 0.0
        self.armed_seg: np.ndarray | None = None
        self.retry: tuple[np.ndarray, float] | None = None   # a near miss, judged again with the next try
        self.ptt_lock = threading.Lock()      # one HUD request at a time
        self.ptt_until = 0.0                  # while > now, the next speech goes to the HUD
        self.ptt_reset = False
        self.ptt_done = threading.Event()
        self.ptt_result: dict = {}
        self.voice = self._voice() if cfg.get("only_me", True) else None
        self.work: queue.Queue = queue.Queue(maxsize=4)
        threading.Thread(target=self._worker, daemon=True).start()

    def feed(self, chunk_i16: np.ndarray) -> None:
        if self.mouth.talking.is_set():
            self.seg.reset()   # don't hear herself
            return
        if self.ptt_reset:
            self.ptt_reset = False
            self.seg.reset()   # start the HUD's request clean, without speech from before the click
        seg = self.seg.feed(chunk_i16.astype("float32") / 32768.0)
        if seg is not None:
            try:
                self.work.put_nowait(seg)
            except queue.Full:
                log("dropped", reason="busy")

    def _worker(self) -> None:
        while True:
            seg = self.work.get()
            try:
                self.handle(seg)
            except Exception as e:  # keep listening whatever happens
                log("error", what=type(e).__name__)
            finally:
                self.work.task_done()

    @staticmethod
    def _voice():
        """(VoiceID, voiceprint) once your voice is enrolled (athena_voice.py enroll); else None = any voice."""
        try:
            from athena_voice import VoiceID, load_voiceprint
            vp = load_voiceprint()
            return (VoiceID(), vp) if vp else None
        except Exception as e:
            log("voiceprint_unavailable", what=type(e).__name__)
            return None

    def is_you(self, audio: np.ndarray) -> tuple[bool, float]:
        if not self.voice:
            return True, 1.0
        from athena_voice import similarity
        vid, vp = self.voice
        s = similarity(vid.embed(audio), vp["vector"])
        return s >= vp["threshold"], s

    NEAR = 0.10        # this far under the cut-off counts as "maybe you": ask again
    RETRY_FOR = 30.0   # seconds a near miss is kept to judge together with the next try

    def voice_check(self, audio: np.ndarray) -> tuple[str, float]:
        """'you' | 'again' (near miss: ask to repeat; the next try is judged together with this one) | 'no'."""
        if not self.voice:
            return "you", 1.0
        from athena_voice import learn, similarity
        vid, vp = self.voice
        retry = self.retry if self.retry and time.time() - self.retry[1] < self.RETRY_FOR else None
        self.retry = None
        e = vid.embed(audio)
        s = similarity(e, vp["vector"])
        if retry is not None and s < vp["threshold"]:
            s = max(s, similarity(vid.embed(np.concatenate([retry[0], audio])), vp["vector"]))
        if s >= vp["threshold"]:
            if learn(vp, e, similarity(e, vp["vector"])):
                log("voice_learned", times=vp["learned"])
            return "you", s
        if retry is None and s >= vp["threshold"] - self.NEAR:
            self.retry = (audio, time.time())
            return "again", s
        return "no", s

    def listen_once(self, wait: float = 15.0) -> dict:
        """The HUD's mic button: the next thing said (no "Athena" needed), if it's your voice."""
        if not self.ptt_lock.acquire(blocking=False):
            return {"error": "busy"}
        try:
            self.ptt_done.clear()
            self.ptt_result = {}
            self.ptt_reset = True
            self.ptt_until = time.time() + wait
            if not self.ptt_done.wait(wait):
                busy = self.seg.speech is not None or not self.work.empty()
                if not busy or not self.ptt_done.wait(15):   # still talking or being written down
                    return {"error": "nothing"}
            return self.ptt_result
        finally:
            self.ptt_until = 0.0
            self.ptt_lock.release()

    def handle(self, seg: np.ndarray) -> None:
        t0 = time.time()
        text = self.ears.write_down(seg)
        heard = time.time() - t0
        if time.time() < self.ptt_until and not self.ptt_done.is_set():
            m = WAKE.match(text)
            said = (m.group(1) if m else text).strip(" ,")
            if not said.strip(" .,!?"):
                return   # just "Athena" or a noise: keep waiting
            verdict, likeness = self.voice_check(seg)
            log("hud_listen", voice=verdict, likeness=round(likeness, 2) if self.voice else None, write_down_s=round(heard, 2))
            self.ptt_result = ({"text": said, "you": True} if verdict == "you"
                               else {"error": "again" if verdict == "again" else "not_you"})
            self.ptt_done.set()
            return
        what, command = parse(text, time.time() < self.armed_until)
        if what == "ignore":
            # Never the words; only how long, and whether it began with something close to "Athena"
            # (to tell "didn't hear me" from "misheard her name").
            log("ignored", speech_s=round(len(seg) / RATE, 1), close_to_athena=close_to_athena(text))
            if self.dry:
                print(f"  (ignored {len(seg) / RATE:.1f} s of speech: {text!r})")
            return
        if what == "armed":
            self.armed_until = time.time() + ARMED_FOR
            self.armed_seg = seg
            log("wake", seconds=round(heard, 2))
            if self.dry:
                print(f"  wake word alone: {text!r} -> listening for the command")
            return
        self.armed_until = 0.0
        said = seg if WAKE.match(text) or self.armed_seg is None else np.concatenate([self.armed_seg, seg])
        self.armed_seg = None
        verdict, likeness = self.voice_check(said)
        if verdict == "again":
            log("voice_unsure", likeness=round(likeness, 2))
            if self.dry:
                print(f"  NOT SURE IT'S YOU ({likeness:.2f}), asking again: {command!r}")
                return
            self.armed_until = time.time() + ARMED_FOR   # the repeat needn't start with "Athena"
            FEED.publish("again", likeness=round(likeness, 2))
            self.mouth.say("Sorry, I didn't quite catch that. Say it again?")
            return
        if verdict == "no":
            log("unknown_voice", likeness=round(likeness, 2))
            FEED.publish("not_you", likeness=round(likeness, 2))   # never a stranger's words
            if self.dry:
                print(f"  NOT YOUR VOICE ({likeness:.2f}), ignored: {command!r}")
            return
        kind = kind_of(command)
        log("command", kind=kind, speech_s=round(len(seg) / RATE, 1), write_down_s=round(heard, 2),
            likeness=round(likeness, 2) if self.voice else None)
        if self.dry:
            print(f"  COMMAND ({kind}) heard in {heard:.2f} s, voice {likeness:.2f}: {command!r}")
            return
        t1 = time.time()
        FEED.publish("heard", text=command, likeness=round(likeness, 2) if self.voice else None, what=kind)
        if kind == "chat_ui":
            hide = CHAT_UI.match(command).group(1).lower() in ("hide", "close", "put away", "minimise", "minimize")
            FEED.publish("ui", action="hide_chat" if hide else "show_chat")
            log("done", kind=kind, seconds=round(time.time() - t1, 1), ok=True)
            self.mouth.say("Done.")
            return
        if kind == "wake_pc":
            # Waking takes a second; waiting for its brain to answer can take ~90 s, so that
            # wait runs on its own and she keeps listening meanwhile.
            def wake() -> None:
                self.mouth.say("Waking the PC.")
                result = wake_pc()
                log("done", kind=kind, seconds=round(time.time() - t1, 1), ok="awake" in result or "already on" in result)
                said_back = ("The PC is already on." if "already on" in result else "The PC is on." if "awake" in result
                             else "I sent the wake signal, but the PC hasn't answered yet.")
                FEED.publish("reply", text=said_back)
                self.mouth.say(said_back)
            threading.Thread(target=wake, daemon=True).start()
            return
        reply = self.brain.ask(command)
        log("done", kind=kind, seconds=round(time.time() - t1, 1), ok=bool(reply), spoken=self.mouth.can_speak())
        FEED.publish("reply", text=reply or "(no answer)", seconds=round(time.time() - t1, 1))
        self.mouth.say(reply)


def set_mic_gain(cfg: dict) -> None:
    """listen.json "mic_gain": the RØDE's capture level, 0-36 (dB); it resets at reboot, so it's set at start."""
    if "mic_gain" not in cfg:
        return
    card = re.search(r"CARD=([^,]+)", cfg["mic"])
    subprocess.run(["amixer", "-q", "-c", card.group(1) if card else "0", "sset", "Mic", str(int(cfg["mic_gain"]))],
                   check=False, timeout=10)


class Ear(http.server.BaseHTTPRequestHandler):
    """All need Bearer = Athena's server key, except /health.
    POST /listen          -> {"text": ...} or {"error": busy|nothing|not_you|mic_off}   (the HUD's mic button)
    GET  /speech          -> 200 audio/wav + X-Speech-Id, or 204 after ~25 s             (the PC's speaker)
    POST /speech/done/<id>                                                               (played it)"""
    listener: "Listener" = None

    def _authed(self) -> bool:
        key = server_key()
        given = self.headers.get("Authorization", "")
        if not key or not hmac.compare_digest(given.encode(), ("Bearer " + key).encode()):
            self._send(401, {"error": "key"})
            return False
        return True

    def do_GET(self):
        if self.path == "/health":
            return self._send(200, {"ok": True})
        m = re.fullmatch(r"/events\?after=(-?\d{1,9})", self.path)
        if m:
            if self._authed():
                self._send(200, FEED.after(int(m.group(1))))
            return
        if self.path != "/speech":
            return self._send(404, {"error": "not found"})
        if not self._authed():
            return
        got = self.listener.mouth.pc.take()
        if not got:
            return self._send(204, None)
        sid, wav = got
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("X-Speech-Id", sid)
        self.send_header("Content-Length", str(len(wav)))
        self.end_headers()
        self.wfile.write(wav)

    def do_POST(self):
        if self.path.startswith("/speech/done/"):
            if self._authed():
                self.listener.mouth.pc.done(self.path.rsplit("/", 1)[1][:32])
                self._send(200, {"ok": True})
            return
        if self.path != "/listen":
            return self._send(404, {"error": "not found"})
        if not self._authed():
            return
        if OFF_FILE.exists():
            return self._send(503, {"error": "mic_off"})
        self._send(200, self.listener.listen_once())

    def do_OPTIONS(self):
        self._send(204, None)

    def _send(self, code: int, body: dict | None) -> None:
        data = json.dumps(body).encode() if body is not None else b""
        self.send_response(code)
        origin = self.headers.get("Origin", "")
        if re.fullmatch(r"http://127\.0\.0\.1:\d+", origin):   # the HUD on the PC (through the tunnel)
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):   # nothing about requests in the journal
        pass


def serve_ear(lis: "Listener") -> None:
    Ear.listener = lis
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", EAR_PORT), Ear)
    threading.Thread(target=srv.serve_forever, daemon=True).start()


def run() -> None:
    cfg = settings()
    lis = Listener(cfg)
    serve_ear(lis)
    set_mic_gain(cfg)
    lis.mouth.warm()
    log("start", model=cfg["model"], speaker=bool(cfg.get("out")))
    while True:
        if OFF_FILE.exists():
            log("mic_off")
            while OFF_FILE.exists():
                time.sleep(1)
            log("mic_on")
        rec = subprocess.Popen(["arecord", "-q", "-D", cfg["mic"], "-f", "S16_LE", "-r", str(RATE), "-c", "1", "-t", "raw"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        lis.seg.reset()
        last_off_check = time.time()
        try:
            while True:
                data = rec.stdout.read(CHUNK * 2)
                if len(data) < CHUNK * 2:
                    err = (rec.stderr.read() or b"").decode(errors="replace").strip()[:200]
                    log("mic_lost", detail=err)
                    break
                lis.feed(np.frombuffer(data, dtype="<i2"))
                if time.time() - last_off_check > 1:
                    last_off_check = time.time()
                    if OFF_FILE.exists():
                        break
        finally:
            rec.kill()
            rec.wait()
        time.sleep(2)   # the mic was unplugged or turned off: try again shortly


def test(path: str) -> None:
    """Run a WAV recording through the same steps; prints what would happen, does nothing."""
    global DRY
    DRY = True
    with wave.open(path) as w:
        rate, ch, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    a = np.frombuffer(raw, dtype={2: "<i2", 4: "<i4"}[width]).astype("float32")
    a = a.reshape(-1, ch).mean(axis=1) / (32768.0 if width == 2 else 2147483648.0)
    if rate != RATE:   # simple resampling is enough for speech
        a = np.interp(np.arange(0, len(a), rate / RATE), np.arange(len(a)), a)
    a = np.concatenate([np.zeros(RATE // 2), a, np.zeros(RATE)])   # quiet before and after
    a = a[: len(a) // CHUNK * CHUNK]
    lis = Listener(settings(), dry=True)
    t0 = time.time()
    for i in range(0, len(a), CHUNK):
        lis.feed((a[i:i + CHUNK] * 32767).astype("<i2"))
        if lis.work.full():
            lis.work.join()   # a file is read faster than real time: let the worker keep up
    lis.work.join()
    print(f"done: {len(a) / RATE:.1f} s of audio in {time.time() - t0:.1f} s")


if __name__ == "__main__":
    if "--test" in sys.argv:
        test(sys.argv[sys.argv.index("--test") + 1])
    else:
        run()
