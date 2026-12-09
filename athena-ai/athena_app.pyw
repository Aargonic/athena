"""Athena desktop app: her interface in its own window, with no console and no browser.

Started by the Athena shortcut (desktop / Start menu). It:
  1. serves the interface files on 127.0.0.1:5174 (the address her server trusts),
  2. connects to the NUC's Athena over the cable (starts her server there and opens an
     SSH tunnel to it on 127.0.0.1:8001), or, if the NUC isn't reachable, starts this
     PC's own Athena on 127.0.0.1:8000,
  3. shows it all in a native window (Microsoft's WebView2, built into Windows).

Run with --pc to use this PC's Athena even when the NUC is on.
"""

import ctypes
import functools
import json
import http.server
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import webview

HOME = Path(os.environ.get("OPENJARVIS_HOME") or Path.home() / ".openjarvis")
HUD_DIR = HOME / "hud"
ICON = HUD_DIR / "athena.ico"
NUC = "192.168.50.2"
NUC_USER = os.environ.get("ATHENA_NUC_USER", "athena")
SCRIPTS = Path(sys.executable).parent          # the OpenJarvis venv's Scripts folder
JARVIS = SCRIPTS / "jarvis.exe"
NO_WINDOW = subprocess.CREATE_NO_WINDOW
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6"]

children: list[subprocess.Popen] = []          # stopped when the window closes
LINK = None                                    # athena_link.Link to the NUC, when used


def listening(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.3):
            return True
    except OSError:
        return False


def reachable(host: str, port: int, timeout: float = 1.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def wait_for(port: int, seconds: int) -> bool:
    for _ in range(seconds * 2):
        if listening(port):
            return True
        time.sleep(0.5)
    return False


# ------------------------------------------------------------------ interface files
class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")   # always the latest interface
        super().end_headers()


def serve_hud() -> None:
    if listening(5174):
        return  # already served (e.g. by an older `athena hud`)
    handler = functools.partial(QuietHandler, directory=str(HUD_DIR))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 5174), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()


# ------------------------------------------------------------------ Athena's server
def connect_nuc(status) -> str | None:
    """Start the NUC's server and tunnel it here. Returns the API address, or None."""
    status("Waking Athena on the NUC…")
    try:
        # stdin from /dev/null: under pythonw there's no console for ssh to inherit.
        r = subprocess.run(SSH + ["-n", f"{NUC_USER}@{NUC}", "~/.local/bin/athena serve"],
                           capture_output=True, stdin=subprocess.DEVNULL, timeout=180,
                           creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as e:
        log(f"NUC: {e!r}")
        return None
    if r.returncode != 0:
        log(f"NUC: athena serve exit {r.returncode}: {r.stderr.decode(errors='replace')[-300:]}")
        return None
    # 8001 -> her server (needs the key); 8002 -> the router's status-only port (Brain chip);
    # 8003 -> the NUC listener's "listen once" (the HUD's mic button uses the NUC's mic).
    # The link reconnects by itself after a cable glitch or a NUC restart, and starts her
    # server again if it crashed (athena_link.py; measured in tests/faults).
    global LINK
    status("Connecting over the cable…")
    from athena_link import Link
    LINK = Link(f"{NUC_USER}@{NUC}", [(8001, 8000), (8002, 11436), (3001, 3001), (8003, 8092)], log=log)
    LINK.start()
    if not wait_for(8001, 15):
        return None
    LINK.run_forever_in_thread()
    return "http://127.0.0.1:8001"


def start_pc(status) -> str | None:
    """Start this PC's own Athena (Ollama + her server). Returns the API address, or None."""
    if not listening(11434):
        status("Starting her brain…")
        app = Path(os.environ["LOCALAPPDATA"]) / "Programs/Ollama/ollama app.exe"
        if app.exists():
            subprocess.Popen([str(app)], creationflags=NO_WINDOW, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen(["ollama", "serve"], creationflags=NO_WINDOW, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        wait_for(11434, 30)
    if not listening(8000):
        status("Starting Athena…")
        env = dict(os.environ, VIRTUAL_ENV=str(SCRIPTS.parent))
        if server_key():
            env["OPENJARVIS_API_KEY"] = server_key()
        # Left running after the window closes, like `athena hud`, so reopening is instant.
        subprocess.Popen([str(JARVIS), "serve", "--host", "127.0.0.1", "--port", "8000"],
                         env=env, creationflags=NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if not wait_for(8000, 120):
            return None
    return "http://127.0.0.1:8000"


def prewarm_pc_brain() -> None:
    import json
    import urllib.request
    try:
        cfg = json.loads((HOME / "router.json").read_text(encoding="utf-8")) if (HOME / "router.json").exists() else {}
        model = cfg.get("pc_model", "qwen3.5:35b-a3b")
        # Same context size as Athena's real requests, or Ollama would reload on the first one.
        body = json.dumps({"model": model, "keep_alive": "30m", "options": {"num_ctx": 16384}}).encode()
        urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/generate", data=body,
                                                      headers={"Content-Type": "application/json"}), timeout=300).read()
        log(f"pre-warmed {model}")
    except Exception as e:
        log(f"pre-warm skipped: {e!r}")


# ------------------------------------------------------------------ window
LOADING = """<!doctype html><html><head><meta charset="utf-8"><style>
html{height:100%;background:radial-gradient(ellipse at center,#2a1450 0%,#0d0718 70%)}
body{margin:0;height:100%;color:#ece8f6;font-family:Segoe UI,system-ui,sans-serif;
display:flex;align-items:center;justify-content:center}
.box{text-align:center} img{width:120px;opacity:.95;animation:p 2.4s ease-in-out infinite}
h1{letter-spacing:.5em;font-weight:300;margin:18px 0 6px 0.5em;font-size:22px}
p{color:#b8acd6;font-size:14px;margin:0} @keyframes p{50%{opacity:.55}}
</style></head><body><div class="box"><img src="http://127.0.0.1:5174/athena-mark.png" alt="">
<h1>ATHENA</h1><p id="s">Starting…</p></div></body></html>"""


def set_icon(window) -> None:
    """Give the window Athena's icon instead of Python's (Windows Forms underneath)."""
    if not ICON.exists():
        return
    try:
        import clr  # noqa: F401  (pythonnet, installed with pywebview)
        from System.Drawing import Icon
        from System import Action
        form = window.native
        form.Invoke(Action(lambda: setattr(form, "Icon", Icon(str(ICON)))))
    except Exception:
        pass


LOG = HOME / "logs" / "app.log"


def log(msg: str) -> None:
    try:
        LOG.parent.mkdir(exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


def boot(window) -> None:
    try:
        _boot(window)
    except Exception as e:  # never leave the window stuck on "Starting…" silently
        log(f"boot failed: {e!r}")
        try:
            window.evaluate_js(f"document.getElementById('s').textContent = {('Something went wrong: ' + str(e))!r}")
        except Exception:
            pass


def _boot(window) -> None:
    log("starting")
    set_icon(window)

    def status(text: str) -> None:
        log(text)
        try:
            window.evaluate_js(f"document.getElementById('s').textContent = {text!r}")
        except Exception:
            pass

    api, where = None, ""
    if "--pc" not in sys.argv and reachable(NUC, 22):
        api = connect_nuc(status)
        where = "nuc" if api else ""
        if not api:
            status("The NUC didn't answer; using this PC's Athena…")
    if not api:
        api = start_pc(status)
    if not api:
        status("Athena's server didn't start. Try `athena hud` in PowerShell to see why.")
        return
    # Start loading the PC's brain now, so the ~65 s cold load happens while you type
    # (measured in bench/results/brain_bench.md). Harmless if it's already loaded.
    threading.Thread(target=prewarm_pc_brain, daemon=True).start()
    url = "http://127.0.0.1:5174/"
    if where:
        url += f"?api={api}&where={where}&brain=http://127.0.0.1:8002&ear=http://127.0.0.1:8003"
    log(f"opening {url}")

    # Hand the HUD its server key from here, after each page load (reloads too), rather than
    # only waiting for the page to ask through window.pywebview.api: after load_url that
    # bridge sometimes never answers, which left the HUD "Server offline". In memory only.
    def give_key() -> None:
        key = server_key()
        if not key:
            return
        for _ in range(10):
            try:
                if window.evaluate_js(f"window.athenaSetKey ? window.athenaSetKey({json.dumps(key)}) : false"):
                    return
            except Exception:
                pass
            time.sleep(1)
        log("couldn't hand the HUD its key")

    window.events.loaded += lambda *_: threading.Thread(target=give_key, daemon=True).start()
    window.load_url(url)


KEY_FILE = HOME / "server.key"


def server_key() -> str:
    return KEY_FILE.read_text(encoding="utf-8").strip() if KEY_FILE.exists() else ""


class Api:
    """Called from the interface (window.pywebview.api): full screen, and the server key.
    The key reaches the HUD only through this bridge (in memory), never as a web file,
    so other programs on the PC can't fetch it over 127.0.0.1."""

    def __init__(self) -> None:
        self._window = None  # private: pywebview would otherwise expose the native window to the page

    def server_key(self) -> str:
        return server_key()

    def toggle_fullscreen(self) -> None:
        if self._window:
            self._window.toggle_fullscreen()


def main() -> None:
    # Group the window under Athena's own taskbar icon rather than Python's.
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Athena.Desktop")
    except Exception:
        pass
    serve_hud()
    api = Api()
    window = webview.create_window("Athena", html=LOADING, width=1280, height=820,
                                   min_size=(720, 520), background_color="#0d0718", js_api=api)
    api._window = window
    window.events.closed += lambda: ([p.terminate() for p in children if p.poll() is None],
                                     LINK and LINK.stop())
    # A saved profile (not private mode) so the microphone permission and settings stick.
    webview.start(boot, window, private_mode=False, storage_path=str(HOME / "app-data"),
                  icon=str(ICON) if ICON.exists() else None)


if __name__ == "__main__":
    main()
