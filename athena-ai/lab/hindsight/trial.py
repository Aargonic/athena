"""Memory trial: Hindsight vs a plain Markdown memory file vs the whole history, on the NUC.

Runs as the hslab user, talks only to 127.0.0.1 (Hindsight on 8888, Ollama on 11434). Every
answer is written by the same brain with the same prompt, so only the memory differs.

    python trial.py --deadline 2026-12-03T04:00Z [--only hindsight,wiki,full] [--sessions 30] [--questions 40]

Writes results/<arm>.jsonl (one line per question, resumable) and results/timings.jsonl.
"""
import argparse
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from persona import ASKED_ON, QUESTIONS, SESSIONS, score, transcript  # noqa: E402

OLLAMA = "http://127.0.0.1:11434"
HINDSIGHT = "http://127.0.0.1:8888"
MODEL = "qwen3.5:35b-a3b"
# Same settings as Athena's NUC brain (athena-preload.service), so Ollama doesn't reload it.
OPTIONS = {"num_ctx": 16384, "num_thread": 10, "num_batch": 128, "temperature": 0}
OUT = Path(os.environ.get("HS_OUT", Path(__file__).parent / "results"))
BANK = os.environ.get("HS_BANK", "lerato")

ANSWER_PROMPT = (
    "You are a personal assistant. Today is {today}. Below is what you remember about the user.\n"
    "Answer the user's question in one or two short sentences, using only what you remember. "
    "If facts changed over time, use the most recent one. If it isn't in your memory, say exactly "
    "\"I don't know.\"\n\n=== What you remember ===\n{notes}\n=== End ==="
)

WIKI_PROMPT = (
    "You keep a memory file about the user, in Markdown, with these sections: People, Home, Work, "
    "Health, Pets, Plans and dates, Preferences, Activities. One fact per bullet, each ending with the "
    "date it was said, like (2026-10-05). When a new message changes a fact, replace the old bullet "
    "with the new fact and add 'changed from <old> on <date>'. Keep counts and lists complete (for "
    "example every run or vet visit with its date). Reply with the whole updated file and nothing else."
)


def post(url: str, body: dict, timeout: int = 1800) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def chat(system: str, user: str, max_tokens: int = 200) -> tuple[str, dict]:
    t = time.time()
    r = post(f"{OLLAMA}/api/chat", {
        "model": MODEL, "stream": False, "think": False, "keep_alive": -1,
        "options": {**OPTIONS, "num_predict": max_tokens},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    })
    return r["message"]["content"].strip(), {"seconds": round(time.time() - t, 1),
                                              "read_tokens": r.get("prompt_eval_count"),
                                              "write_tokens": r.get("eval_count")}


def past(deadline: datetime) -> bool:
    return datetime.now(timezone.utc) >= deadline


def log_timing(**kw) -> None:
    with (OUT / "timings.jsonl").open("a") as f:
        f.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **kw}) + "\n")


def answer_all(arm: str, notes_for, questions, deadline) -> None:
    path = OUT / f"{arm}.jsonl"
    done = {json.loads(l)["q"] for l in path.read_text().splitlines()} if path.exists() else set()
    for q in questions:
        if q["q"] in done:
            continue
        if past(deadline):
            log_timing(arm=arm, event="deadline", left=len(questions) - len(done))
            return
        t0 = time.time()
        notes = notes_for(q["q"])
        t_notes = round(time.time() - t0, 1)
        ans, info = chat(ANSWER_PROMPT.format(today=ASKED_ON, notes=notes), q["q"])
        with path.open("a") as f:
            f.write(json.dumps({"q": q["q"], "kind": q["kind"], "answer": ans, "ok": score(ans, q),
                                "notes_seconds": t_notes, "notes_chars": len(notes), **info}) + "\n")
        done.add(q["q"])


# ---------------------------------------------------------------- arm 1: Hindsight
def hindsight(sessions, questions, deadline) -> None:
    from hindsight_client import Hindsight
    hs = Hindsight(base_url=HINDSIGHT, timeout=3600)
    state = OUT / "hindsight_retained.txt"
    retained = set(state.read_text().split()) if state.exists() else set()
    if not retained:
        hs.create_bank(BANK, name="Lerato (made-up)", mission="Remember facts about the user, Lerato.")
    for i, s in enumerate(sessions):
        sid = f"s{i:02d}"
        if sid in retained:
            continue
        if past(deadline):
            log_timing(arm="hindsight", event="deadline", stage="retain", left=len(sessions) - len(retained))
            return
        t = time.time()
        hs.retain(BANK, transcript(s), timestamp=s[0] + ":00+02:00", document_id=sid, context="chat with assistant")
        log_timing(arm="hindsight", event="retain", session=sid, seconds=round(time.time() - t, 1))
        with state.open("a") as f:
            f.write(sid + "\n")
        retained.add(sid)

    # Hindsight keeps working after a save (consolidating facts into observations). Let it finish
    # before the questions, so its background work doesn't compete with the answers; the wait
    # counts as build time.
    t = time.time()
    while not past(deadline):
        st = json.loads(urllib.request.urlopen(f"{HINDSIGHT}/v1/default/banks/{BANK}/stats", timeout=30).read())
        if not st.get("pending_operations") and not st.get("pending_consolidation"):
            break
        time.sleep(20)
    log_timing(arm="hindsight", event="settle", seconds=round(time.time() - t, 1),
               memories=st.get("total_nodes"), observations=st.get("total_observations"))

    def notes_for(question: str) -> str:
        r = hs.recall(BANK, question, max_tokens=2048, query_timestamp=ASKED_ON + "T12:00:00+02:00")
        lines = []
        for m in r.results or []:
            when = getattr(m, "occurred_start", None) or getattr(m, "mentioned_at", None) or ""
            lines.append(f"- {m.text}" + (f" ({str(when)[:10]})" if when else ""))
        return "\n".join(lines) or "(nothing found)"

    answer_all("hindsight", notes_for, questions, deadline)


# ---------------------------------------------------------------- arm 2: Markdown memory file
def wiki(sessions, questions, deadline) -> None:
    wfile = OUT / "wiki.md"
    state = OUT / "wiki_done.txt"
    done = set(state.read_text().split()) if state.exists() else set()
    for i, s in enumerate(sessions):
        sid = f"s{i:02d}"
        if sid in done:
            continue
        if past(deadline):
            log_timing(arm="wiki", event="deadline", stage="build", left=len(sessions) - len(done))
            return
        current = wfile.read_text() if wfile.exists() else "(empty)"
        new, info = chat(WIKI_PROMPT, f"Current memory file:\n{current}\n\nNew conversation:\n{transcript(s)}", max_tokens=2500)
        new = new.strip().removeprefix("```markdown").removeprefix("```").removesuffix("```").strip()
        wfile.write_text(new + "\n")
        log_timing(arm="wiki", event="update", session=sid, **info)
        with state.open("a") as f:
            f.write(sid + "\n")
    text = wfile.read_text()
    answer_all("wiki", lambda q: text, questions, deadline)


# ---------------------------------------------------------------- arm 3: no memory system, the whole history
def full(sessions, questions, deadline) -> None:
    text = "\n".join(transcript(s) for s in sessions)
    answer_all("full", lambda q: text, questions, deadline)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--deadline", required=True, help="UTC, e.g. 2026-12-03T04:00Z")
    ap.add_argument("--only", default="hindsight,wiki,full")
    ap.add_argument("--sessions", type=int, default=len(SESSIONS))
    ap.add_argument("--questions", type=int, default=len(QUESTIONS))
    a = ap.parse_args()
    deadline = datetime.fromisoformat(a.deadline.replace("Z", "+00:00"))
    OUT.mkdir(exist_ok=True)
    arms = {"hindsight": hindsight, "wiki": wiki, "full": full}
    for name in a.only.split(","):
        t = time.time()
        log_timing(arm=name, event="start")
        try:
            arms[name](SESSIONS[: a.sessions], QUESTIONS[: a.questions], deadline)
        except Exception as e:  # keep going with the next arm, but record why this one stopped
            log_timing(arm=name, event="error", error=f"{type(e).__name__}: {e}"[:500])
        log_timing(arm=name, event="end", seconds=round(time.time() - t, 1))


if __name__ == "__main__":
    main()
