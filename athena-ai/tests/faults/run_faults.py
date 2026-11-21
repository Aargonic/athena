"""Step E: break Athena on purpose, and measure what you see and how long until she's back.

A probe chats with Athena every few seconds exactly the way the app does (an SSH tunnel to
her server on the NUC, the server key, a non-streamed chat), and records each reply or
error, plus what the interface would show you for it (the HUD's own wording). One fault at
a time is injected; the probe keeps going until replies come back by themselves or the
deadline passes. Then anything still broken is repaired so the next fault starts clean.

    python tests/faults/run_faults.py                  # every fault this PC can inject
    python tests/faults/run_faults.py server router    # just some
    python tests/faults/run_faults.py --app-link ...   # the probe uses the app's own link code

Faults that need hands on hardware (cable, NUC power, Wi-Fi) are listed in FAULTS.md for
you to do, with the same probe running:  python tests/faults/run_faults.py --watch 300
Results: tests/faults/results/<fault>-<time>.json and a summary table on screen.
"""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
RESULTS = HERE / "results"
NUC = "athena@192.168.50.2"
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8"]
NO_WINDOW = subprocess.CREATE_NO_WINDOW
KEY = (Path.home() / ".openjarvis" / "server.key").read_text(encoding="utf-8").strip()
PORT, BRAIN_PORT = 8011, 8012      # the app uses 8001/8002; the probe keeps its own
DEADLINE = 240                     # seconds to wait for recovery by itself (target: 120)
PROBE_GAP = 3


def ssh(cmd: str, timeout: int = 60) -> str:
    r = subprocess.run(SSH + [NUC, cmd], capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW)
    return (r.stdout + r.stderr).strip()


def ps(cmd: str, timeout: int = 60) -> str:
    r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True,
                       timeout=timeout, creationflags=NO_WINDOW)
    return (r.stdout + r.stderr).strip()


def listening(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


# ---------------------------------------------------------------- the link (as the app does it)
class AppLikeLink:
    """The tunnels exactly as athena_app.pyw opens them today: started once, never restarted."""

    def __init__(self) -> None:
        self.procs: list[subprocess.Popen] = []

    def start(self) -> None:
        for local, remote in ((PORT, 8000), (BRAIN_PORT, 11436)):
            if listening(local):
                continue
            self.procs.append(subprocess.Popen(
                SSH + ["-N", "-o", "ExitOnForwardFailure=yes", "-o", "ServerAliveInterval=30",
                       "-L", f"{local}:127.0.0.1:{remote}", NUC],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=NO_WINDOW))
        for _ in range(30):
            if listening(PORT):
                return
            time.sleep(0.5)

    def tick(self) -> None:  # the app does nothing while it runs
        pass

    def stop(self) -> None:
        for p in self.procs:
            p.kill()
        self.procs.clear()


def make_link(app_link: bool):
    if not app_link:
        return AppLikeLink()
    sys.path.insert(0, str(REPO))
    import athena_link  # the app's own link code (after step E's fix)
    return athena_link.Link(NUC, [(PORT, 8000), (BRAIN_PORT, 11436)])


# ---------------------------------------------------------------- what you'd see
def hud_says(ok: bool, status: int | None, detail: str, server_up: bool) -> str:
    """The HUD's own wording for this outcome (hud/index.html ask(), since step E). It also
    retries by itself: once after 10 s when her brain didn't answer, and for up to 30 s
    while the link reconnects."""
    if ok:
        return detail
    if status is not None or server_up:
        if any(s in detail for s in ("Internal Server Error", "Bad Gateway", "Service Unavailable", "brain")):
            return "My brain didn't answer. Trying again… (retries by itself once)"
        return "Something went wrong on my side: " + detail
    return "Lost my link to the NUC. Reconnecting… (retries by itself for up to 30 s)"


def probe_once() -> dict:
    t0 = time.time()
    body = json.dumps({"model": "qwen3.5:9b", "stream": False,
                       "messages": [{"role": "user", "content": "Reply with just the word OK."}]}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", data=body, headers={
        "Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    out = {"t": round(t0, 1)}
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            j = json.loads(r.read())
        text = (j.get("choices") or [{}])[0].get("message", {}).get("content", "").strip()
        out.update(ok=bool(text), status=200, detail=text[:160] or "(No reply.)")
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read()).get("detail")
        except ValueError:
            detail = e.reason
        out.update(ok=False, status=e.code, detail=str(detail)[:160])
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        out.update(ok=False, status=None, detail=type(e).__name__ + ": " + str(getattr(e, "reason", e))[:120])
    out["seconds"] = round(time.time() - t0, 1)
    up = False
    if not out["ok"]:
        try:  # the HUD checks /v1/info to choose its wording
            urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/info", headers={
                "Authorization": f"Bearer {KEY}"}), timeout=4).read()
            up = True
        except (urllib.error.URLError, OSError, TimeoutError):
            pass
    out["you_see"] = hud_says(out["ok"], out["status"], out["detail"], up)
    try:
        b = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{BRAIN_PORT}/athena/brain", timeout=3).read())
        out["brain"] = (b.get("last_reply") or {}).get("where")
    except (urllib.error.URLError, OSError, TimeoutError, ValueError):
        out["brain"] = None
    return out


# ---------------------------------------------------------------- faults
def kill_pc_ollama_mid_reply() -> str:
    """Start a long reply, then kill the PC's Ollama while it's writing."""
    threading.Thread(target=lambda: _long_reply(), daemon=True).start()
    time.sleep(4)
    return ps("Get-Process ollama -ErrorAction SilentlyContinue | Stop-Process -Force; 'killed ollama.exe'")


def _long_reply() -> None:
    body = json.dumps({"model": "qwen3.5:9b", "stream": False, "messages": [
        {"role": "user", "content": "Write a 400-word story about a lighthouse."}]}).encode()
    try:
        urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", data=body,
                               headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}),
                               timeout=300).read()
    except Exception:
        pass


def repair_pc_ollama() -> None:
    if "ollama" not in ps("Get-Process ollama -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Name"):
        ps("Start-Process explorer.exe -ArgumentList \"$env:LOCALAPPDATA\\Programs\\Ollama\\ollama app.exe\"")


FAULTS = {
    # name: (what happens, inject, repair-if-still-broken)
    "pc_brain_mid_reply": ("The PC's Ollama is killed while Athena is writing a reply.",
                           kill_pc_ollama_mid_reply, repair_pc_ollama),
    "pc_brain_off": ("The PC's Ollama stops (PC on, brain gone), e.g. a crash or you quit Ollama.",
                     lambda: ps("Get-Process 'ollama app','ollama' -ErrorAction SilentlyContinue | Stop-Process -Force; 'stopped'"),
                     repair_pc_ollama),
    "server": ("Athena's server on the NUC crashes.",
               lambda: ssh("pkill -f '[j]arvis serve --host 127.0.0.1'; echo killed"),
               lambda: ssh("~/.local/bin/athena serve", timeout=200)),
    "router": ("The brain router on the NUC crashes.",
               lambda: ssh("pkill -f '[a]thena_router.py'; echo killed"), lambda: None),
    "link": ("The SSH link from this PC to the NUC drops (what a cable glitch does to the app).",
             lambda: ps("Get-CimInstance Win32_Process -Filter \"Name='ssh.exe'\" | Where-Object { $_.CommandLine -match '8011:' } "
                        "| ForEach-Object { Stop-Process -Id $_.ProcessId -Force }; 'dropped'"), lambda: None),
    "hands": ("Athena's hands on the PC crash; then she's asked to do something on the PC.",
              # a crash: the hands themselves die (not their supervisor, if there is one)
              lambda: ps("Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'athena_hands\\.py' "
                         "-and $_.CommandLine -notmatch '--supervise' } "
                         "| ForEach-Object { Stop-Process -Id $_.ProcessId -Force }; 'killed'"),
              lambda: ps("Start-Process (Join-Path $env:LOCALAPPDATA 'OpenJarvis\\src\\.venv\\Scripts\\pythonw.exe') "
                         "-ArgumentList ('\"' + (Join-Path $env:USERPROFILE '.openjarvis\\athena_hands.py') + '\"')")),
}


def hands_probe() -> dict:
    """For the hands fault: ask her to look at the PC (a look action, no pop-up)."""
    t0 = time.time()
    body = json.dumps({"model": "qwen3.5:9b", "stream": False, "messages": [
        {"role": "user", "content": "Which apps are using the most memory on my PC right now? Just the top 3."}]}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", data=body,
                                    headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}),
                                    timeout=300) as r:
            text = (json.loads(r.read()).get("choices") or [{}])[0].get("message", {}).get("content", "").strip()
        # A real answer names memory figures (MB/GB); "having trouble connecting", "being
        # stubborn" and the like mean her hands weren't reachable.
        real = any(u in text for u in ("MB", "GB"))
        bad = any(s in text.lower() for s in ("couldn't reach", "can't reach", "isn't running", "not running",
                                              "unable", "trouble", "stubborn", "not responding", "unavailable"))
        return {"t": round(t0, 1), "ok": real and not bad, "status": 200, "detail": text[:200],
                "you_see": text[:200], "seconds": round(time.time() - t0, 1)}
    except Exception as e:
        return {"t": round(t0, 1), "ok": False, "status": None, "detail": str(e)[:120],
                "you_see": "(error)", "seconds": round(time.time() - t0, 1)}


def run_fault(name: str, link) -> dict:
    what, inject, repair = FAULTS[name]
    probe = hands_probe if name == "hands" else probe_once
    print(f"\n== {name}: {what}", flush=True)
    link.start()
    rows = []
    for _ in range(3):  # baseline: it must work before we break it
        rows.append({**probe(), "phase": "before"})
        link.tick()
    if not any(r["ok"] for r in rows):
        print("   not working before the fault; skipped", flush=True)
        return {"fault": name, "what": what, "skipped": "not working before", "rows": rows}
    t_fault = time.time()
    note = inject()
    print(f"   injected: {note}", flush=True)
    first_bad = recovered = None
    seen_bad = False
    while time.time() - t_fault < DEADLINE:
        r = {**probe(), "phase": "after"}
        rows.append(r)
        link.tick()
        mark = "ok " if r["ok"] else "BAD"
        print(f"   +{r['t'] - t_fault:6.1f}s {mark} {r['seconds']:5.1f}s  {r['you_see'][:90]!r}", flush=True)
        if not r["ok"]:
            seen_bad = True
            first_bad = first_bad or r["t"]
        elif seen_bad:
            recovered = r["t"] + r["seconds"]
            break
        elif time.time() - t_fault > 60:  # never broke, even after a minute: it rode through
            break
        time.sleep(PROBE_GAP)
    self_recovered = recovered is not None or not seen_bad
    if not self_recovered:
        print("   didn't recover by itself; repairing for the next fault", flush=True)
        repair()
        link.stop()
    elif name.startswith("pc_brain"):
        # Athena rides through these on the NUC's brain, so the probe never sees a failure;
        # the PC's brain itself stays off until restarted (repair_pc_ollama checks first).
        repair()
    out = {"fault": name, "what": what, "injected": note, "t_fault": t_fault,
           "broke": seen_bad, "self_recovered": self_recovered,
           "seconds_to_recover": round(recovered - t_fault, 1) if recovered else None,
           "messages_meanwhile": sorted({r["you_see"][:140] for r in rows if r["phase"] == "after" and not r["ok"]}),
           "rows": rows}
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{name}-{time.strftime('%Y%m%d-%H%M%S')}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    time.sleep(10)
    return out


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    app_link = "--app-link" in sys.argv
    link = make_link(app_link)
    if "--watch" in sys.argv:  # for the physical faults: just probe and print, for N seconds
        secs = int(args[0]) if args else 300
        link.start()
        end = time.time() + secs
        while time.time() < end:
            r = probe_once()
            link.tick()
            print(f"{time.strftime('%H:%M:%S')} {'ok ' if r['ok'] else 'BAD'} {r['seconds']:5.1f}s {r.get('brain')} {r['you_see'][:100]!r}", flush=True)
            time.sleep(PROBE_GAP)
        return
    results = [run_fault(n, link) for n in (args or list(FAULTS))]
    link.stop()
    print("\n| Fault | Broke? | Back by itself? | Time to recover | What you saw meanwhile |")
    print("|---|---|---|---|---|")
    for r in results:
        if r.get("skipped"):
            print(f"| {r['fault']} | skipped: {r['skipped']} | | | |")
            continue
        t = f"{r['seconds_to_recover']} s" if r["seconds_to_recover"] else ("-" if not r["broke"] else f"no (>{DEADLINE} s)")
        print(f"| {r['fault']} | {'yes' if r['broke'] else 'no'} | {'yes' if r['self_recovered'] else '**no**'} | {t} | "
              f"{'; '.join(r['messages_meanwhile'])[:160] or '-'} |")


if __name__ == "__main__":
    main()
