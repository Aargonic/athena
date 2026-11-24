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
  Installed 21 Nov.

## After (same harness, the app's own link code: `run_faults.py --app-link`)
| Fault | Back by itself? | Time | What you see meanwhile |
|---|---|---|---|
| Brain router crashes | yes | **7.0 s** | "My brain didn't answer. Trying again…" (retries once by itself) |
| Athena's server crashes | yes | **7.5 s** | "Lost my link to the NUC. Reconnecting…" (retries for up to 30 s) |
| The link drops | yes | **9.0 s** | same |
| Her hands crash | yes | under 3 s (no failed answer seen) | nothing: her next answer had the real figures |
| PC brain killed mid-reply | the NUC answers | slow (177 s here: the NUC first finished the long reply the PC dropped) | "on the NUC's slower brain…" |

All five software faults now recover by themselves well inside 2 minutes; the first three
were run twice with the same times.

**With the app closed** (the probe's own tunnel, nothing to restart the server but the NUC
service): the server crash was back in **10.5 s**. systemd counted one restart and started a
new process.

## The outside observer: Uptime Kuma (21 Nov)
Uptime Kuma watches Athena's parts and keeps a record of every outage, separately from Athena
and from the probe.
- **Where:** on the NUC, as the `athena-kuma` service (`nuc-kuma-service.sh`). It starts at boot
  and restarts if it stops.
- **Versions:** Uptime Kuma 2.5.12 (the latest stable; it fixes security holes in earlier 2.5.x)
  on Node.js 22.23.5 (the patched release Kuma's notes ask for; checked against nodejs.org's
  SHASUMS256). Both live in the NUC's home folder (`~/uptime-kuma`, `~/.local/opt/node`).
- **Who can reach it:** the NUC only (127.0.0.1:3001). The app's link forwards it, so it's at
  http://localhost:3001 on the PC while the app is open. Your admin login protects it.
- **No calls home:** the update check is off. The only outside traffic is the internet ping.
- **Its data** (`~/uptime-kuma/data`) is readable by Athena's account only.

| Monitor | Checks | Every |
|---|---|---|
| Athena's server (NUC) | `127.0.0.1:8000/health` | 20 s |
| Brain router (NUC) | `127.0.0.1:11435/api/version` | 20 s |
| NUC brain (Ollama) | `127.0.0.1:11434/api/version` | 20 s |
| PC brain | `192.168.50.1:11434/api/version` (down whenever the PC is off or asleep) | 20 s |
| Internet (NUC Wi-Fi) | ping 1.1.1.1 | 60 s |

**Proof that it sees a fault:** the PC brain was stopped twice. Kuma recorded each outage and
each recovery on its own:
- down at 19:43:49, back at 19:46:49
- down at 19:48:49, back at 19:50:49

**Its blind spot:** it checks every 20 s, so an outage that heals faster can fall between two
checks. The 13 s server crash in the same run never showed up. Those quick ones are what the
probe and systemd's restart count (`systemctl show athena-server -p NRestarts`) are for.

**A probe fix found on the way:** with the PC brain off, the NUC answers, so the probe never
saw a failure and never restarted the PC's Ollama. It now restarts it after the two PC-brain
faults.

## Network faults (24 Nov)
`nuc-fault-tests.sh` (installed once with your password) adds two fixed root-owned tests and a
sudo rule that lets the athena account run exactly those two, with no arguments, without a
password; `--remove` takes them away.
- **`athena-wifi-test`:** Wi-Fi off for 120 s.
- **`athena-cable-test`:** the NUC's cable port off for 60 s.

Each runs as a systemd job and switches the network back on by itself, even when the SSH session
that started it drops. So Claude can run these two with the probe watching.

| Fault | Chat during it | Back by itself? | What you'd see | Kuma's record |
|---|---|---|---|---|
| **Wi-Fi off** 2 min | **kept working**: 69/69 probe chats ok | yes, internet back 2 s after the Wi-Fi | nothing; a web question got *"I can't pull live headlines… want me to try again in a minute?"* (no made-up answer) | Internet down 16:07:42, up 16:09:42 (it checks once a minute) |
| **Cable port off** 60 s (software; NUC side) | lost, as expected | yes, **11 s** after the port came back (76 s in all) | "Lost my link to the NUC. Reconnecting…", then after 30 s: "I can't reach my server on the NUC right now… check the cable or whether the NUC is on." | PC brain down 16:12:24, up 16:13:24 |

**Notes:**
- After the Wi-Fi came back, the router gave the NUC a new local address. Nothing depends on it.
- The software cable test switches off only the NUC's side. Pulling the real cable also tests the
  plug and the PC's side, so one real unplug is still worth doing.
- Logs: `tests/faults/results/manual-wifi.log` and `manual-cable-soft.log` (git-ignored).

## Still to do
- **The faults that need your hands** (`tests/faults/FAULTS.md`): a game on the PC, the NUC
  power cut (after the BIOS "Power On" setting), and optionally one real cable unplug. Each
  runs with the probe watching. Wi-Fi and the software cable test are done (above).
- **A slow takeover after a mid-reply failure:** the NUC first finishes the reply the PC
  dropped. Cancelling that abandoned reply would make the next answer come sooner.
- **Alerts from Kuma:** it records outages but doesn't tell anyone yet. ntfy to your phone
  belongs to step 3 of the Jarvis plan.
