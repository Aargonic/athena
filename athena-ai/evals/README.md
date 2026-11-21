# Athena's evals (promptfoo, local only)

Results and method: `docs/EVAL-PROMPTFOO.md`.

**Setup (once):** `npm install --ignore-scripts` in this folder.

**Her real prompt:** run `bench/capture_request.py`, then write `private/system.txt`,
`private/tools.json` and `private/meta.json` as described in the report. They hold your profile
and memory, so they're git-ignored, as are `private/cases.yaml` (your own messages) and
`output/`.

**Run:**
1. `.\run.ps1`: pass 1, each brain's first move on every case (fixed checks, `checks.js`).
2. `node rescore.js` then `python analyse.py`: the summary (re-score after changing
   `checks.js` without asking the models again).
3. `python make_pass2.py`, then `npx promptfoo eval -c pass2.yaml -o output/pass2.json`, with
   the same environment as `run.ps1`: the local 35b grades the plain-text answers.

**Privacy:**
- `run.ps1` switches off promptfoo's telemetry, update checks and sharing.
- It also routes promptfoo's outside traffic to a closed local port, because 0.126.0 still
  sends a "telemetry disabled" event otherwise.
- Only local Ollama is reachable.
