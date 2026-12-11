"""athena chats: put your Claude conversations into Athena's library, so she can look them up.

Three sources, merged (a conversation found in more than one place is written once, newest copy wins):
  1. Claude Code sessions on this PC (~/.claude/projects/**/*.jsonl): always there, nothing to set up.
  2. claude.ai chats captured by Memex (C:/Users/sempa/memex/data/memex.db, read-only): current
     while Memex's capture service and its Chrome extension are running.
  3. claude.ai's own export (Settings > Privacy > Export data): a zip in Downloads named
     data-*.zip holding conversations.json. Complete, but only as fresh as the last export.

Only what was said is kept: your messages and Claude's replies. Tool calls and their output,
thinking, attachments and images are left out, and secret-looking strings (keys, tokens,
passwords) are masked with Memex's redaction rules before anything is written.

Notes are written per conversation to %LOCALAPPDATA%/Athena/claude-chats/<source>/<YYYY-MM>/,
then copied to the NUC (~/AthenaFiles/Claude chats/, readable only by Athena's user) and the
library is re-indexed. Nothing goes anywhere else; only Athena's own local brains read them.

  python athena_chats.py            build the notes, copy them to the NUC, re-index
  python athena_chats.py --local    build the notes on this PC only
"""
from __future__ import annotations

import importlib.util
import io
import json
import os
import re
import sqlite3
import subprocess
import sys
import tarfile
import zipfile
from datetime import datetime
from pathlib import Path

HOME = Path.home()
OUT = Path(os.environ.get("LOCALAPPDATA", HOME)) / "Athena" / "claude-chats"
PROJECTS = HOME / ".claude" / "projects"
MEMEX_DB = HOME / "memex" / "data" / "memex.db"
MEMEX_REDACT = HOME / "memex" / "src" / "memex" / "core" / "ingest" / "redact.py"
DOWNLOADS = HOME / "Downloads"
NUC = "athena@192.168.50.2"
NUC_DIR = "AthenaFiles/Claude chats"
LOG = HOME / ".openjarvis" / "logs" / "chats.log"

MSG_CHARS = 4000          # longest single message kept (Claude's long replies are cut here)
NOTE_BYTES = 2_000_000    # a very long session is split into parts below the library's 10 MB limit

TAGS = re.compile(r"<(system-reminder|command-[a-z-]+|local-command-[a-z-]+|bash-[a-z-]+|"
                  r"task-notification|pasted_content[^>]*|user-prompt-submit-hook)>.*?</\1[^>]*>", re.S)
LEFTOVER = re.compile(r"</?[a-z][a-z0-9_-]*(?:\s[^>]{0,200})?>")


def _load_redact():
    """Memex's secret masking (pure Python). Falls back to a smaller built-in set if Memex is gone."""
    try:
        spec = importlib.util.spec_from_file_location("memex_redact", MEMEX_REDACT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.redact_secrets
    except Exception:
        pats = [re.compile(p) for p in (
            r"sk-[A-Za-z0-9_-]{20,}", r"gh[pousr]_[A-Za-z0-9]{30,}", r"tskey-[A-Za-z0-9-]{20,}",
            r"(?i)(bearer\s+)[A-Za-z0-9._~+/-]{20,}", r"(?i)(password|passwd|token|secret|api[_-]?key)\s*[:=]\s*\S+",
            r"\b[A-Fa-f0-9]{40,}\b", r"\b[A-Za-z0-9+/_-]{40,}={0,2}")]
        def redact(text: str) -> str:
            for p in pats:
                text = p.sub("[REDACTED]", text)
            return text
        return redact


redact = _load_redact()


def clean(text: str) -> str:
    text = TAGS.sub(" ", text)
    text = LEFTOVER.sub(" ", text)
    text = re.sub(r"[ \t]+\n", "\n", re.sub(r"\n{3,}", "\n\n", text)).strip()
    if len(text) > MSG_CHARS:
        text = text[:MSG_CHARS].rstrip() + " …(cut)"
    return redact(text)


def log(msg: str) -> None:
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line)
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


# ---------------------------------------------------------------- sources

def claude_code() -> list[dict]:
    """Claude Code sessions: typed messages and Claude's text replies, in order."""
    convs = []
    for f in sorted(PROJECTS.rglob("*.jsonl")):
        if "subagents" in f.parts:
            continue
        msgs, title, cwd, first, last = [], "", "", "", ""
        try:
            lines = f.open(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in lines:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            t = d.get("type")
            if t == "custom-title":
                title = d.get("customTitle") or d.get("title") or title
                continue
            if t not in ("user", "assistant") or d.get("isSidechain") or d.get("isMeta") or d.get("isCompactSummary"):
                continue
            c = d.get("message", {}).get("content")
            if isinstance(c, str):
                parts = [c]
            elif isinstance(c, list):
                parts = [b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text"]
            else:
                parts = []
            text = clean("\n".join(p for p in parts if p))
            if not text:
                continue
            ts = d.get("timestamp", "")
            first = first or ts
            last = ts or last
            cwd = cwd or d.get("cwd", "")
            msgs.append(("You" if t == "user" else "Claude", ts, text))
        if msgs and any(m[0] == "You" for m in msgs):
            convs.append({"id": f.stem, "source": "Claude Code", "title": title or msgs[0][2].split("\n")[0][:80],
                          "where": cwd, "started": first, "updated": last, "messages": msgs})
    return convs


def memex() -> list[dict]:
    """claude.ai chats Memex captured (read-only; never writes to its database)."""
    if not MEMEX_DB.exists():
        return []
    convs = []
    c = sqlite3.connect(f"file:{MEMEX_DB.as_posix()}?mode=ro", uri=True)
    try:
        for uuid, title, created, updated in c.execute(
                "select uuid, title, created_at, updated_at from conversations"):
            msgs = []
            for sender, text, ts in c.execute(
                    "select sender, text, created_at from messages where conversation_uuid = ? order by created_at", (uuid,)):
                text = clean(text or "")
                if text:
                    msgs.append(("You" if sender == "human" else "Claude", ts or "", text))
            if msgs:
                convs.append({"id": uuid, "source": "claude.ai", "title": title or msgs[0][2][:80], "where": "claude.ai",
                              "started": created or "", "updated": updated or "", "messages": msgs})
    finally:
        c.close()
    return convs


def export_zips() -> list[dict]:
    """claude.ai's own data export: the newest data-*.zip in Downloads that holds conversations.json."""
    zips = sorted((p for p in DOWNLOADS.glob("data-*.zip")), key=lambda p: p.stat().st_mtime, reverse=True)
    for z in zips:
        try:
            with zipfile.ZipFile(z) as zf:
                name = next((n for n in zf.namelist() if n.endswith("conversations.json")), None)
                if not name:
                    continue
                data = json.loads(zf.read(name))     # read in memory; nothing else in the zip is touched
        except (OSError, zipfile.BadZipFile, ValueError):
            continue
        convs = []
        for conv in data:
            msgs = []
            for m in conv.get("chat_messages", []):
                text = m.get("text") or "\n".join(b.get("text", "") for b in m.get("content", []) if b.get("type") == "text")
                text = clean(text or "")
                if text:
                    msgs.append(("You" if m.get("sender") == "human" else "Claude", m.get("created_at", ""), text))
            if msgs:
                convs.append({"id": conv.get("uuid", ""), "source": "claude.ai", "title": conv.get("name") or msgs[0][2][:80],
                              "where": "claude.ai", "started": conv.get("created_at", ""), "updated": conv.get("updated_at", ""),
                              "messages": msgs})
        log(f"export {z.name}: {len(convs)} conversations")
        return convs
    return []


# ---------------------------------------------------------------- notes

def safe(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", name).strip(" .")
    return (name or "Untitled")[:70]


def write_notes(convs: list[dict]) -> int:
    staging = OUT.with_name("claude-chats.new")
    if staging.exists():
        import shutil
        shutil.rmtree(staging)
    n = 0
    for conv in convs:
        day = (conv["started"] or conv["updated"] or "0000-00-00")[:10]
        folder = staging / conv["source"] / day[:7]
        folder.mkdir(parents=True, exist_ok=True)
        head = (f"# Claude chat: {conv['title']}\n\n"
                f"- Where: {conv['source']}" + (f" ({conv['where']})" if conv["where"] and conv["where"] != "claude.ai" else "") + "\n"
                f"- Started: {day}\n- Last message: {(conv['updated'] or '')[:10]}\n\n")
        parts, body = [], head
        for who, ts, text in conv["messages"]:
            block = f"## {who} · {ts[:16].replace('T', ' ')}\n\n{text}\n\n"
            if len(body.encode()) + len(block.encode()) > NOTE_BYTES and body != head:
                parts.append(body)
                body = head
            body += block
        parts.append(body)
        base = f"{day} {safe(conv['title'])} [{conv['id'][:8]}]"
        for i, text in enumerate(parts):
            name = base + (f" (part {i + 1})" if len(parts) > 1 else "") + ".md"
            (folder / name).write_text(text, encoding="utf-8")
            n += 1
    if OUT.exists():
        import shutil
        shutil.rmtree(OUT)
    staging.rename(OUT)
    return n


def push() -> None:
    """Copy the notes to the NUC (replacing the old copy) and re-index her library."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        tar.add(OUT, arcname="Claude chats")
    remote = (f"set -e; cd ~/AthenaFiles; rm -rf '.chats-new'; mkdir '.chats-new'; tar -xzf - -C '.chats-new'; "
              f"rm -rf '{NUC_DIR.split('/')[1]}'; mv '.chats-new/Claude chats' .; rmdir '.chats-new'; "
              f"chmod -R go-rwx 'Claude chats'; ~/.local/bin/athena library | tail -1")
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", NUC, remote],
                       input=buf.getvalue(), capture_output=True, timeout=900)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode(errors="replace").strip()[-300:] or f"ssh exit {r.returncode}")
    log("NUC: " + r.stdout.decode(errors="replace").strip()[-200:])


def main() -> int:
    by_id: dict[str, dict] = {}
    found = {"Claude Code": 0, "Memex": 0, "export": 0}
    for label, src in (("Claude Code", claude_code), ("Memex", memex), ("export", export_zips)):
        try:
            convs = src()
        except Exception as e:  # one broken source never stops the others
            log(f"{label}: skipped ({type(e).__name__}: {e})")
            continue
        found[label] = len(convs)
        for conv in convs:
            old = by_id.get(conv["id"])
            if not old or (conv["updated"], len(conv["messages"])) > (old["updated"], len(old["messages"])):
                by_id[conv["id"]] = conv
    notes = write_notes(list(by_id.values()))
    log(f"built {notes} notes from {len(by_id)} conversations "
        f"(Claude Code {found['Claude Code']}, Memex {found['Memex']}, export {found['export']})")
    if "--local" not in sys.argv:
        try:
            push()
        except Exception as e:
            log(f"NUC copy failed, will retry next run: {e}")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
