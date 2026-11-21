"""Run Athena's real brain router (athena_router.py) on this PC for the evals, so every eval
request gets exactly what the router does in real use: the clock moved to a stamp, earlier
messages kept identical, and the note after an earlier "can't".

It forwards to this PC's Ollama as its "local" brain, with no NUC-only settings (threads,
batch) and no PC hop.   python router_local.py [port]   (run.ps1 -ViaRouter starts it)
"""
import sys
import tempfile
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import athena_router as r  # noqa: E402

port = int(sys.argv[1]) if len(sys.argv) > 1 else 11437
r.CFG.update(local="http://127.0.0.1:11434", pc="http://127.0.0.1:1")  # no PC hop
r.LOCAL_OPTIONS = {}
r.PRIME_FILE = Path(tempfile.gettempdir()) / "athena-eval-router-prime.json"
r.WATCH.pc_up = lambda: False
print(f"[eval router] 127.0.0.1:{port} -> this PC's Ollama", flush=True)
ThreadingHTTPServer(("127.0.0.1", port), r.Handler).serve_forever()
