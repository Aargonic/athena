"""Athena knows your voice: calibration and voice recognition for the NUC's microphone.

    python athena_voice.py enroll        read 12 sentences aloud: measures the room and the mic, checks
                                         how well she writes your words down, and learns your voice
    python athena_voice.py check         say one thing; prints how much it sounds like you
    python athena_voice.py score a.wav   how much a recording sounds like you (for tests)

Everything runs on the NUC. No recording is kept: enrolment saves only a "voiceprint" (256 numbers
that describe how you sound, not what you said) in ~/.openjarvis/voiceprint.json (owner-only).
Delete that file and she goes back to accepting any voice.

The voice model is WeSpeaker ResNet34 (VoxCeleb, CC-BY-4.0), run with onnxruntime. Its input is
Kaldi-style 80-band filterbank features, computed here in numpy.
"""
from __future__ import annotations

import datetime
import glob
import json
import os
import re
import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from athena_listen import CHUNK, OFF_FILE, RATE, Ears, Segmenter, Vad, settings  # noqa: E402

VOICEPRINT = Path.home() / ".openjarvis" / "voiceprint.json"
MODEL_GLOB = str(Path.home() / ".cache/huggingface/hub/models--Wespeaker--wespeaker-voxceleb-resnet34-LM"
                 "/snapshots/*/voxceleb_resnet34_LM.onnx")

SENTENCES = [
    "Athena, switch on the PC.",
    "Athena, what's the weather like tomorrow?",
    "Hey Athena, remind me to call the dentist on Friday.",
    "Athena, make me a spreadsheet to track my spending.",
    "Athena, how much free space is left on the gaming PC?",
    "Athena, read me the latest headlines.",
    "Athena, turn the computer on please.",
    "Athena, what's on my calendar this week?",
    "Athena, set a timer for twenty minutes.",
    "Athena, write a short email to say I'll be late.",
    "Athena, what time is it in London right now?",
    "Athena, play some music on the PC.",
]


# ------------------------------------------------------------------ features (Kaldi fbank)
def _mel_banks(n_mels: int = 80, n_fft: int = 512, rate: int = RATE, low: float = 20.0) -> np.ndarray:
    def mel(f):
        return 1127.0 * np.log(1.0 + np.asarray(f) / 700.0)
    high = rate / 2
    lo, hi = mel(low), mel(high)
    centers = lo + (hi - lo) / (n_mels + 1) * np.arange(n_mels + 2)
    bins = mel(np.arange(n_fft // 2) * rate / n_fft)
    banks = np.zeros((n_mels, n_fft // 2), dtype=np.float32)
    for m in range(n_mels):
        left, centre, right = centers[m], centers[m + 1], centers[m + 2]
        up = (bins - left) / (centre - left)
        down = (right - bins) / (right - centre)
        banks[m] = np.maximum(0.0, np.minimum(up, down))
    return banks


_BANKS = _mel_banks()
_WINDOW = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(400) / 399)) ** 0.85   # Povey window


def fbank(audio: np.ndarray) -> np.ndarray:
    """audio: float32 in [-1, 1] at 16 kHz -> (frames, 80) log filterbank, mean-normalised."""
    x = audio.astype(np.float64) * 32768.0
    n = 1 + (len(x) - 400) // 160
    if n < 1:
        return np.zeros((0, 80), dtype=np.float32)
    idx = np.arange(400)[None, :] + 160 * np.arange(n)[:, None]
    frames = x[idx]
    frames = frames - frames.mean(axis=1, keepdims=True)
    frames = np.concatenate([frames[:, :1] * (1 - 0.97), frames[:, 1:] - 0.97 * frames[:, :-1]], axis=1)
    frames = frames * _WINDOW
    power = np.abs(np.fft.rfft(frames, n=512)) ** 2
    feats = np.log(np.maximum(power[:, :256] @ _BANKS.T, np.finfo(np.float32).eps))
    feats = feats - feats.mean(axis=0, keepdims=True)
    return feats.astype(np.float32)


# ------------------------------------------------------------------ voice ID
class VoiceID:
    def __init__(self):
        import onnxruntime
        paths = glob.glob(MODEL_GLOB)
        if not paths:
            raise FileNotFoundError("voice model not downloaded")
        opts = onnxruntime.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.log_severity_level = 4
        self.session = onnxruntime.InferenceSession(paths[0], providers=["CPUExecutionProvider"], sess_options=opts)

    def embed(self, audio: np.ndarray) -> np.ndarray:
        feats = fbank(audio)
        e = self.session.run(None, {"feats": feats[None]})[0][0]
        return e / (np.linalg.norm(e) + 1e-9)


def load_voiceprint() -> dict | None:
    try:
        d = json.loads(VOICEPRINT.read_text(encoding="utf-8"))
        d["vector"] = np.asarray(d["embedding"], dtype=np.float32)
        d["original"] = np.asarray(d.get("enrolled", d["embedding"]), dtype=np.float32)
        return d
    except (OSError, ValueError, KeyError):
        return None


LEARN_FROM = 0.55     # only commands that are clearly you teach the voiceprint
LEARN_RATE = 0.05     # each one moves it 5% of the way
ANCHOR = 0.80         # it never drifts far from the enrolled voice (similarity to it stays >= this)


def learn(vp: dict, e: np.ndarray, score: float) -> bool:
    """Nudge the voiceprint toward how you sound day to day (numbers only; nothing recorded).
    Updates vp in place and on disk. Returns True if it learned."""
    if score < LEARN_FROM or similarity(e, vp["original"]) < LEARN_FROM:
        return False
    v = (1 - LEARN_RATE) * vp["vector"] + LEARN_RATE * e
    v = v / np.linalg.norm(v)
    if similarity(v, vp["original"]) < ANCHOR:
        return False
    vp["vector"] = v.astype(np.float32)
    vp["learned"] = int(vp.get("learned", 0)) + 1
    d = {k: val for k, val in vp.items() if k not in ("vector", "original")}
    d["enrolled"] = [round(float(x), 6) for x in vp["original"]]
    d["embedding"] = [round(float(x), 6) for x in v]
    tmp = VOICEPRINT.with_suffix(".tmp")
    tmp.write_text(json.dumps(d), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(VOICEPRINT)
    return True


def similarity(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


# ------------------------------------------------------------------ microphone
def dbfs(audio: np.ndarray) -> float:
    return float(20 * np.log10(np.sqrt(np.mean(audio.astype(np.float64) ** 2)) + 1e-9))


class Mic:
    """Borrows the microphone from the listener service for as long as it's open."""

    def __enter__(self):
        self.was_off = OFF_FILE.exists()
        if not self.was_off:
            OFF_FILE.touch()
            time.sleep(2.5)   # the listener lets go of the mic within ~1 s
        self.proc = subprocess.Popen(["arecord", "-q", "-D", settings()["mic"], "-f", "S16_LE", "-r", str(RATE),
                                      "-c", "1", "-t", "raw"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return self

    def chunk(self) -> np.ndarray:
        data = self.proc.stdout.read(CHUNK * 2)
        if len(data) < CHUNK * 2:
            raise RuntimeError("the microphone stopped: " + (self.proc.stderr.read() or b"").decode(errors="replace")[:200])
        return np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0

    def seconds(self, s: float) -> np.ndarray:
        return np.concatenate([self.chunk() for _ in range(int(s * RATE / CHUNK))])

    def utterance(self, seg: Segmenter, timeout: float = 12.0) -> np.ndarray | None:
        seg.reset()
        end = time.time() + timeout
        while time.time() < end:
            got = seg.feed(self.chunk())
            if got is not None:
                return got
        return None

    def __exit__(self, *exc):
        self.proc.kill()
        self.proc.wait()
        if not self.was_off:
            OFF_FILE.unlink(missing_ok=True)


# ------------------------------------------------------------------ calibration helpers
def words(text: str) -> list[str]:
    text = text.lower().replace("’", "'")
    text = re.sub(r"\b(twenty)\b", "20", text)
    return re.findall(r"[a-z0-9']+", text)


def wer(expected: str, heard: str) -> tuple[int, int]:
    a, b = words(expected), words(heard)
    d = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(b) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (a[i - 1] != b[j - 1]))
            prev, d[j] = d[j], cur
    return d[len(b)], len(a)


def impostors(vid: VoiceID) -> list[float]:
    """Voices that aren't yours: Athena's own voice saying the same sentences (from her server)."""
    import http.client
    key_file = Path.home() / ".config" / "athena" / "server.key"
    key = key_file.read_text().strip() if key_file.exists() else ""
    out = []
    for text in SENTENCES[:6]:
        try:
            c = http.client.HTTPConnection("127.0.0.1", 8000, timeout=60)
            c.request("POST", "/v1/speech/synthesize", body=json.dumps({"text": text}),
                      headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
            r = c.getresponse()
            data = r.read()
            if r.status != 200:
                continue
            out.append(read_wav_bytes(data))
        except OSError:
            continue
    return out


def read_wav_bytes(data: bytes) -> np.ndarray:
    import io
    with wave.open(io.BytesIO(data)) as w:
        rate, ch = w.getframerate(), w.getnchannels()
        a = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768.0
    a = a.reshape(-1, ch).mean(axis=1)
    if rate != RATE:
        a = np.interp(np.arange(0, len(a), rate / RATE), np.arange(len(a)), a).astype(np.float32)
    return a


# ------------------------------------------------------------------ commands
def enroll() -> None:
    print("Loading the voice models (about 10 s)...")
    vid, ears = VoiceID(), Ears(settings())
    seg = Segmenter(Vad())
    samples, results = [], []
    print()
    input("Press Enter when you're standing where you'd talk to Athena... ")
    with Mic() as mic:
        print("\nStay quiet for 4 seconds while I measure the room...")
        room = dbfs(mic.seconds(4))
        print(f"  room noise: {room:.0f} dBFS\n")
        print("Now read each sentence aloud, at your normal distance and volume, when it appears.\n")
        i = 0
        tries = 0
        while i < len(SENTENCES):
            text = SENTENCES[i]
            print(f"[{i + 1}/{len(SENTENCES)}]  {text}")
            audio = mic.utterance(seg)
            if audio is None:
                tries += 1
                print("  (didn't hear anything; say it again)" if tries < 3 else "  (skipped)")
                if tries >= 3:
                    i, tries = i + 1, 0
                continue
            heard = ears.write_down(audio)
            errors, n = wer(text, heard)
            level = dbfs(audio)
            peak = float(np.max(np.abs(audio)))
            if errors > n / 2:   # mostly not the sentence (a cough, a half-start): don't learn from it
                print(f"  heard: {heard!r}  (that didn't sound like the sentence; say it again)")
                tries += 1
                if tries >= 3:
                    i, tries = i + 1, 0
                continue
            samples.append(vid.embed(audio))
            results.append({"errors": errors, "words": n, "level": level, "peak": peak, "seconds": len(audio) / RATE})
            mark = "ok" if errors == 0 else f"{errors} word(s) off"
            print(f"  heard: {heard!r}  ({mark}; {level:.0f} dBFS)")
            i, tries = i + 1, 0

    if len(samples) < 6:
        print("\nToo few sentences were heard; nothing saved. Check the microphone and run it again.")
        return
    E = np.stack(samples)
    mean = E.mean(axis=0)
    genuine = []
    for k in range(len(E)):   # each sentence against the voiceprint made without it
        rest = (mean * len(E) - E[k]) / (len(E) - 1)
        genuine.append(similarity(E[k], rest))
    voiceprint = mean / np.linalg.norm(mean)
    other = [similarity(vid.embed(a), voiceprint) for a in impostors(vid)]

    g_low = float(np.percentile(genuine, 10))
    i_high = max(other) if other else 0.2
    # At least 0.45: other people's voices can score up to ~0.4 with this model.
    threshold = float(np.clip((g_low + i_high) / 2, 0.45, 0.60))

    speech = float(np.median([r["level"] for r in results]))
    peaks = max(r["peak"] for r in results)
    err = sum(r["errors"] for r in results)
    nwords = sum(r["words"] for r in results)
    VOICEPRINT.write_text(json.dumps({
        "embedding": [round(float(v), 6) for v in voiceprint], "threshold": round(threshold, 3),
        "made": datetime.datetime.now().isoformat(timespec="seconds"), "samples": len(samples),
        "genuine": [round(g, 3) for g in genuine], "impostor": [round(s, 3) for s in other],
        "room_dbfs": round(room, 1), "speech_dbfs": round(speech, 1), "word_error_rate": round(err / nwords, 3),
    }), encoding="utf-8")
    os.chmod(VOICEPRINT, 0o600)

    print("\n=== Calibration ===")
    print(f"room noise     {room:.0f} dBFS")
    print(f"your speech    {speech:.0f} dBFS  (loudness above the room: {speech - room:.0f} dB; loudest peak {peaks:.2f} of 1.00)")
    if speech - room < 15:
        print("               -> quite close to the room noise: move the mic closer or raise its gain")
    if peaks > 0.95:
        print("               -> some sentences clipped: lower the mic gain a little")
    print(f"written down   {nwords - err} of {nwords} words right (word error rate {100 * err / nwords:.1f}%)")
    print("\n=== Your voice ===")
    print(f"you vs your voiceprint      lowest {min(genuine):.2f}, typical {np.median(genuine):.2f}")
    if other:
        print(f"Athena's voice (not you)    highest {max(other):.2f}")
    print(f"accept as you from          {threshold:.2f}")
    if other and g_low <= i_high:
        print("WARNING: some of your sentences scored no higher than the other voice; run enrol again closer to the mic.")
    print(f"\nSaved {VOICEPRINT} (numbers only; no recording kept).")


def check() -> None:
    vp = load_voiceprint()
    if not vp:
        print("No voiceprint yet: run `enroll` first.")
        return
    vid, seg = VoiceID(), Segmenter(Vad())
    with Mic() as mic:
        print("Say something (anything, 2-4 s)...")
        audio = mic.utterance(seg)
    if audio is None:
        print("Didn't hear anything.")
        return
    s = similarity(vid.embed(audio), vp["vector"])
    print(f"sounds like you: {s:.2f} (accept from {vp['threshold']:.2f}) -> {'YOU' if s >= vp['threshold'] else 'not you'}")


def score(path: str) -> None:
    vp = load_voiceprint()
    with open(path, "rb") as f:
        audio = read_wav_bytes(f.read())
    s = similarity(VoiceID().embed(audio), vp["vector"]) if vp else float("nan")
    print(f"{s:.3f}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "enroll":
        enroll()
    elif cmd == "check":
        check()
    elif cmd == "score" and len(sys.argv) > 2:
        score(sys.argv[2])
    else:
        print(__doc__)
