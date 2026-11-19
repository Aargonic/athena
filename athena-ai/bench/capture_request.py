"""Capture one real request Athena sends to her brain, for the benchmarks to replay.

Copies this PC's Athena config to a temp folder, points its engine at a small recording
proxy on 127.0.0.1:11499 (which forwards to Ollama), asks one question with `jarvis ask`,
and saves the first /api/chat body to bench/data/real_request.json.

That file holds Athena's real system prompt, your profile and memories and her tool list,
so bench/data/ is git-ignored. Run with OpenJarvis's Python:
    python bench/capture_request.py
"""

import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

OUT = Path(__file__).resolve().parent / "data" / "real_request.json"
SRC_HOME = Path(os.environ.get("OPENJARVIS_HOME") or Path.home() / ".openjarvis")
captured: list[bytes] = []


class Proxy(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _forward(self, method: str) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if self.path.startswith("/api/chat") and not captured:
            captured.append(body)
        c = http.client.HTTPConnection("127.0.0.1", 11434, timeout=900)
        c.request(method, self.path, body=body or None,
                  headers={k: v for k, v in self.headers.items() if k.lower() not in ("host", "content-length")})
        r = c.getresponse()
        data = r.read()
        self.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() not in ("transfer-encoding", "content-length", "connection"):
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._forward("GET")

    def do_POST(self):
        self._forward("POST")


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 11499), Proxy)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    tmp = Path(tempfile.mkdtemp(prefix="athena-capture-"))
    try:
        for name in ("config.toml", "SOUL.md", "USER.md", "MEMORY.md", "mcp-servers.json", "ai_team.py",
                     "hands.token", "claude-folders.txt"):
            if (SRC_HOME / name).exists():
                shutil.copy(SRC_HOME / name, tmp / name)
        cfg = (tmp / "config.toml").read_text(encoding="utf-8")
        (tmp / "config.toml").write_text(cfg.replace('host = "http://127.0.0.1:11434"', 'host = "http://127.0.0.1:11499"'),
                                         encoding="utf-8")
        # mcp-servers.json points at the real ai_team.py; that's fine (same tools).
        jarvis = Path(sys.executable).with_name("jarvis.exe")
        env = dict(os.environ, OPENJARVIS_HOME=str(tmp))
        q = "Athena, scan my PC and tell me what you find: specs, free space and what's using the most memory."
        subprocess.run([str(jarvis), "ask", q], env=env, timeout=900, capture_output=True)
    finally:
        server.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)
    if not captured:
        sys.exit("No request was captured.")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_bytes(captured[0])
    req = json.loads(captured[0])
    sys_chars = sum(len(m.get("content") or "") for m in req.get("messages", []))
    print(f"Captured: {len(req.get('messages', []))} messages ({sys_chars} chars), "
          f"{len(req.get('tools') or [])} tools, options={req.get('options')} -> {OUT}")


if __name__ == "__main__":
    main()
