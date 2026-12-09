"""Athena's voice on the PC's speakers (the monitor) for things said to the NUC's microphone.

Starts at logon (Startup folder shortcut "Athena Speaker", made by install.ps1) and runs quietly:
  - keeps an SSH tunnel to the NUC (127.0.0.1:8004 -> the NUC listener's 127.0.0.1:8092),
  - asks the NUC for speech (a long wait, with Athena's server key), plays it on Windows' default
    speakers, and tells the NUC when it's done, so the NUC's mic stays muted meanwhile.
Nothing listens on this PC: it only connects out, so no firewall change is needed.
To stop it: end "pythonw" for athena_speaker in Task Manager, or delete the Startup shortcut.
"""
from __future__ import annotations

import ctypes
import datetime
import http.client
import time
import winsound
from pathlib import Path

HOME = Path.home() / ".openjarvis"
KEY_FILE = HOME / "server.key"
LOG = HOME / "logs" / "speaker.log"
NUC = "athena@192.168.50.2"
PORT = 8004


def log(msg: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.datetime.now().isoformat(timespec='seconds')} {msg}\n")


def one_instance() -> bool:
    ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\AthenaSpeaker")
    return ctypes.windll.kernel32.GetLastError() != 183   # ERROR_ALREADY_EXISTS


def request(method: str, path: str, timeout: float) -> tuple[int, dict, bytes]:
    key = KEY_FILE.read_text(encoding="utf-8").strip()
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=timeout)
    try:
        c.request(method, path, headers={"Authorization": "Bearer " + key})
        r = c.getresponse()
        return r.status, dict(r.getheaders()), r.read()
    finally:
        c.close()


def main() -> None:
    if not one_instance():
        return
    import sys
    sys.path.insert(0, str(HOME))
    from athena_link import Link
    link = Link(NUC, [(PORT, 8092)], log=log)
    link.start()
    link.run_forever_in_thread()
    log("started")
    failures = 0
    while True:
        try:
            code, headers, body = request("GET", "/speech", timeout=40)
            failures = 0
            if code == 200 and body:
                sid = headers.get("X-Speech-Id", "")
                t = time.time()
                winsound.PlaySound(body, winsound.SND_MEMORY)   # Windows' default speakers; waits until done
                request("POST", f"/speech/done/{sid}", timeout=10)
                log(f"played {time.time() - t:.1f} s")
            elif code not in (204,):
                log(f"NUC said {code}")
                time.sleep(5)
        except (OSError, http.client.HTTPException) as e:
            failures += 1
            if failures in (1, 20) or failures % 200 == 0:
                log(f"waiting for the NUC ({type(e).__name__})")
            time.sleep(3)


if __name__ == "__main__":
    main()
