"""Runs on the NUC: sends a batch of pc_control requests through Athena's real tool code
(ai_team.pc_control_action, so they're signed exactly as in normal use) and prints the
results as JSON. Used by run_tests.py over SSH."""

import json
import os
import sys
import time

sys.path.insert(0, os.path.expanduser("~/.openjarvis"))
import ai_team  # noqa: E402

out = []
for r in json.load(sys.stdin):
    t = time.time()
    res = ai_team.pc_control_action(r["action"], r.get("user_words", ""), r.get("reason", ""), r.get("params") or {})
    out.append({"result": res, "seconds": round(time.time() - t, 1)})
print(json.dumps(out))
