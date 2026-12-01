"""Run Athena's real brain router (athena_router.py) on this PC for the evals, so every eval
request gets exactly what the router does in real use: the clock moved to a stamp, earlier
messages kept identical, and the note after an earlier "can't".

It forwards to this PC's Ollama as its "local" brain, with no NUC-only settings (threads,
batch) and no PC hop.   python router_local.py [port]   (run.ps1 -ViaRouter starts it)
"""
import json
import os
import sys
import tempfile
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import athena_router as r  # noqa: E402

port = int(sys.argv[1]) if len(sys.argv) > 1 else 11437
# To eval another machine's brain (e.g. the NUC through an ssh tunnel), set
# ATHENA_EVAL_UPSTREAM=http://127.0.0.1:<tunnel port> and ATHENA_EVAL_OPTIONS='{"num_thread":10,...}'.
upstream = os.environ.get("ATHENA_EVAL_UPSTREAM", "http://127.0.0.1:11434")
r.CFG.update(local=upstream, pc="http://127.0.0.1:1")  # no PC hop
r.LOCAL_OPTIONS = json.loads(os.environ.get("ATHENA_EVAL_OPTIONS", "{}"))
r.PRIME_FILE = Path(tempfile.gettempdir()) / "athena-eval-router-prime.json"
r.WATCH.pc_up = lambda: False
print(f"[eval router] 127.0.0.1:{port} -> {upstream} {r.LOCAL_OPTIONS}", flush=True)
ThreadingHTTPServer(("127.0.0.1", port), r.Handler).serve_forever()
