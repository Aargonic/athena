"""The app's link to Athena on the NUC: SSH tunnels that come back by themselves.

The app used to open its tunnels once. A cable glitch, a NUC reboot or a dropped SSH session
killed them for good, and Athena stayed "offline" until the app was restarted (step E,
tests/faults). Link keeps each tunnel alive: every few seconds it checks the local port and
the ssh process, and restarts whatever died, backing off while the NUC is unreachable.
It also starts Athena's server on the NUC again if the tunnel is up but nothing answers.

    link = Link("athena@192.168.50.2", [(8001, 8000), (8002, 11436)])
    link.start(); link.run_forever_in_thread()     # the app
    link.start(); ... link.tick() ...               # tests/faults/run_faults.py --app-link
"""

from __future__ import annotations

import socket
import subprocess
import threading
import time

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
       # Notice a dead link within ~15 s instead of ~90 s, and don't hang on it.
       "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=3"]


def listening(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


class Link:
    def __init__(self, target: str, forwards: list[tuple[int, int]], log=print, check_every: float = 3) -> None:
        self.target = target
        self.forwards = forwards
        self.log = log
        self.check_every = check_every
        self.procs: dict[int, subprocess.Popen] = {}
        self.next_try = 0.0
        self.backoff = 2.0
        self.last_server_kick = 0.0
        self._stop = threading.Event()

    def _host(self) -> str:
        return self.target.split("@")[-1]

    def _nuc_reachable(self) -> bool:
        try:
            with socket.create_connection((self._host(), 22), timeout=2):
                return True
        except OSError:
            return False

    def _open(self, local: int, remote: int) -> None:
        old = self.procs.pop(local, None)
        if old and old.poll() is None:
            old.kill()
        self.procs[local] = subprocess.Popen(
            SSH + ["-N", "-o", "ExitOnForwardFailure=yes", "-L", f"127.0.0.1:{local}:127.0.0.1:{remote}", self.target],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)

    def start(self) -> None:
        self.tick(force=True)
        for _ in range(30):
            if all(listening(local) for local, _ in self.forwards):
                return
            time.sleep(0.5)

    def tick(self, force: bool = False) -> None:
        """Repair whatever is down. Cheap when all is well; call every few seconds."""
        broken = [(l, r) for l, r in self.forwards
                  if (self.procs.get(l) is None or self.procs[l].poll() is not None) and not listening(l)]
        if not broken:
            self.backoff = 2.0
            self._kick_server_if_silent()
            return
        if not force and time.time() < self.next_try:
            return
        if not self._nuc_reachable():
            self.next_try = time.time() + self.backoff
            self.backoff = min(self.backoff * 2, 20)
            return
        for local, remote in broken:
            self.log(f"link: reconnecting 127.0.0.1:{local} -> NUC:{remote}")
            self._open(local, remote)
        self.next_try = time.time() + 2

    def _kick_server_if_silent(self) -> None:
        """Tunnel up but Athena's server not answering (it crashed): start it again."""
        main = self.forwards[0][0]
        try:
            with socket.create_connection(("127.0.0.1", main), timeout=2) as s:
                s.sendall(b"GET /health HTTP/1.0\r\n\r\n")
                if s.recv(12).startswith(b"HTTP/"):
                    return
        except OSError:
            pass
        if time.time() - self.last_server_kick < 60:
            return
        self.last_server_kick = time.time()
        self.log("link: Athena's server isn't answering; starting it on the NUC")
        subprocess.Popen(SSH + ["-n", self.target, "~/.local/bin/athena serve"], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)

    def run_forever_in_thread(self) -> threading.Thread:
        def loop():
            while not self._stop.is_set():
                try:
                    self.tick()
                except Exception as e:  # never let the watcher die
                    self.log(f"link: {e!r}")
                self._stop.wait(self.check_every)
        t = threading.Thread(target=loop, daemon=True)
        t.start()
        return t

    def stop(self) -> None:
        self._stop.set()
        for p in self.procs.values():
            if p.poll() is None:
                p.kill()
        self.procs.clear()
