# Step E: break it on purpose (2026-11-21)

**Goal:** every fault recovers by itself in under 2 minutes, with a clear message to you in
the meantime.

**How it's measured:** `tests/faults/run_faults.py`.
- **The probe:** it chats with Athena every 3 s along the same path as the app (SSH tunnel to
  her server on the NUC, server key, non-streamed chat). It records each reply or error, the
  exact message the interface would show you, and which brain answered.
- **The faults:** injected one at a time. Recovery counts only if the probe gets answers again
  with nobody touching anything.
- **The raw data:** per-fault JSON in `tests/faults/results/` (git-ignored).

## Before (what the app did on 21 Nov)
| Fault | Back by itself? | Time | What you saw |
|---|---|---|---|
| Brain router crashes (NUC) | yes (systemd) | 7 s | "Something went wrong on my side: Internal Server Error" |
| **Athena's server crashes (NUC)** | **no** | never | "I can't reach my server right now. Start me with: athena hud" |
| **The link to the NUC drops** (what a cable glitch does) | **no** | never | same |
| **Her hands crash (PC)** | **no**, until the next sign-in | | she said her hands were "having trouble" |
| PC brain killed mid-reply / stopped | the NUC answered | **2–4 min** per reply | nothing: a silent wait |

**Why the server and link never came back:**
- The app opened its SSH tunnels once, at start.
- `ServerAliveInterval=30` noticed a dead link only after ~90 s, and nothing reopened it.
- Her server on the NUC was a plain background process nothing restarted.
- The interface's chat request had no time limit.

## Fixes
- **`athena_link.py`, the app's link that comes back by itself:**
  - It checks each tunnel every 3 s and reopens whatever died, backing off while the NUC is
    unreachable.
  - SSH keep-alives every 5 s (a dead link is noticed in ~15 s).
  - If the tunnel is up but her server doesn't answer, it starts the server on the NUC again
    (at most once a minute).
- **Her hands under a supervisor:** `athena_hands.py --supervise` restarts them within 3 s
  after a crash (a crash loop waits a minute). The Startup shortcut and `athena hands on`
  use it.
- **The router:** it reads the first piece of a reply before answering. If the PC's brain
  dies mid-reply, the NUC answers instead of you getting a broken reply (router test:
  "PC dies mid-reply: the NUC answers instead").
- **The interface (hud/index.html):**
  - **Link lost:** "Lost my link to the NUC. Reconnecting…"; it waits up to 30 s and sends
    your message again by itself.
  - **Brain didn't answer** (router restarting): "Trying again…", one retry after 10 s.
  - **No reply after 5 minutes:** it stops waiting and says why (e.g. a game on the PC).
  - **PC brain off:** "on the NUC's slower brain (the PC's is off); this can take a minute
    or two", shown while you wait.
- **Her server as a NUC service** (`nuc-server-service.sh`, also run by `nuc-setup.sh`):
  restarted within 3 s by systemd and started at boot, even with the app closed.
  **Needs your password once; not installed yet** (see "Still to do").

## After (same harness, the app's own link code: `run_faults.py --app-link`)
| Fault | Back by itself? | Time | What you see meanwhile |
|---|---|---|---|
| Brain router crashes | yes | **7.0 s** | "My brain didn't answer. Trying again…" (retries once by itself) |
| Athena's server crashes | yes | **7.5 s** | "Lost my link to the NUC. Reconnecting…" (retries for up to 30 s) |
| The link drops | yes | **9.0 s** | same |
| Her hands crash | yes | under 3 s (no failed answer seen) | nothing: her next answer had the real figures |
| PC brain killed mid-reply | the NUC answers | slow (177 s here: the NUC first finished the long reply the PC dropped) | "on the NUC's slower brain…" |

All five software faults now recover by themselves well inside 2 minutes; the first three
were run twice with the same times. **One honest catch:** with the app closed, the server
fault still needs the NUC service above.

## Still to do
- **Install the server service on the NUC:** `sudo bash ~/athena-ai/nuc-server-service.sh`.
  It needs your password.
- **The faults that need your hands** (`tests/faults/FAULTS.md`): cable unplugged, NUC power
  cut (after the BIOS "Power On" setting), Wi-Fi down, and a game on the PC. Each runs with
  the probe watching.
- **A slow takeover after a mid-reply failure:** the NUC first finishes the reply the PC
  dropped. Cancelling that abandoned reply would make the next answer come sooner.
- **Uptime Kuma** (the outside observer the step asked for): a download onto the NUC, so it
  waits for your OK. The probe above already measures from your side.
