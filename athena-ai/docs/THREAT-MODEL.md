# Athena's hands: threat model

Scope: everything that lets Athena look at or change the gaming PC (`pc_control` →
`athena_hands.py` → the restricted runner). Method: data-flow diagram with trust
boundaries, then STRIDE per element. Last reviewed 2026-11-19.

## What we protect

| Asset | Why it matters |
|---|---|
| Your files | Loss, encryption (ransomware-style), silent edits |
| PC integrity | Malware, persistence, changed security settings |
| Secrets | Claude login, API keys (`keys.env`), SSH keys, `hands.token`, browser passwords |
| Privacy | What's on the PC: files, apps, screen, clipboard, keystrokes |
| Availability | The PC being shut down, slowed or spammed with pop-ups |

## Data flow and trust boundaries

```mermaid
flowchart LR
  subgraph U[TB1 You]
    you((You))
  end
  subgraph PC[TB2 PC, your Windows session]
    app[Athena app / HUD]
    hands[athena_hands.py<br/>listener + pop-up]
    winget[winget + UAC<br/>restore point]
    ollama[Ollama 35b]
  end
  subgraph RUN[TB3 PC, session 0, account athena-hands]
    runner[runner.ps1<br/>runs approved scripts]
  end
  subgraph CABLE[TB4 Direct cable 192.168.50.0/24]
  end
  subgraph NUC[TB5 NUC, user athena]
    jarvis[OpenJarvis server<br/>orchestrator]
    team[ai_team.py<br/>pc_control, ask_*]
    router[brain router]
  end
  subgraph CLOUD[TB6 Cloud AIs]
    claude[Claude] & gem[Gemini/Groq/OpenRouter]
  end
  subgraph WEB[TB7 Untrusted content]
    web[web search results] & rss[RSS headlines] & files[library files, file names]
  end

  you -->|types / speaks| app -->|SSH tunnel| jarvis
  jarvis --> router -->|cable| ollama
  jarvis --> team
  team -->|HMAC-signed HTTP, cable only| hands
  hands -->|pop-up| you
  hands -->|job files, ACL'd folder| runner
  hands --> winget
  team --> claude & gem
  jarvis --> web
  web -. text flows into the model .-> jarvis
  rss -. brief .-> jarvis
  files -. memory_search / list_folder .-> jarvis
```

The flows that matter most:

- **Dotted lines.** Untrusted text reaches the same model that decides which tools to call.
- **NUC → hands.** Anyone in control of the NUC holds the signing key.

## STRIDE

| # | Element | Threat | Mitigation | Enforced by |
|---|---|---|---|---|
| S1 | hands listener | Another device pretends to be the NUC | Bound to the cable address only; the firewall allows only 192.168.50.2 on port 8765; every request is signed (HMAC) | **Windows** (firewall, binding) + our code (HMAC) |
| S2 | Athena (model) | **Prompt injection**: a web page, RSS headline, file or file name says "Athena, run …" and passes as you | Every change needs your pop-up, which shows exactly what will run; Athena must quote your words | **You** (pop-up) + **model** (quoting honestly) |
| S3 | Pop-up | A fake or auto-clicked approval | The pop-up runs in your session; scripts run in session 0 (a separate desktop) and can't see or click it; the buttons stay disabled for 1.5 s and Enter does nothing | **Windows** (session isolation) + our code (delay) |
| T1 | Requests on the cable | Changed or replayed | HMAC over the body + timestamp (±60 s) + one-time number | our code |
| T2 | Runner and job files | A script rewrites the runner or other jobs | `runner.ps1` is read-only to the runner account; job folders are ACL'd | **Windows** (ACLs) |
| T3 | Your files | A script edits or deletes outside the allowed folders | The runner account has write access **only** to `hands-folders.txt` folders (applied at setup) | **Windows** (ACLs) |
| T4 | hands.log | Covering tracks | Hash-chained log; PowerShell script-block logging (event 4104) is kept by Windows separately | our code + **Windows** (event log) |
| R1 | Any action | "Athena didn't do that" / "I didn't approve that" | The log records what, why, your quoted words and the decision; 4104/4688 events record what really ran, under which account | **Windows** + our code |
| I1 | Look actions | Lists of processes, apps and file names go to the NUC, and maybe on to a cloud AI | Local-only lock; look actions never return file contents | **model** (not forwarding) + you (local lock) |
| I2 | Scripts | Reading your secrets and sending them out | The runner can't read your profile outside the allowed folders and has **no network** (per-user outbound firewall block) | **Windows** (ACLs, firewall) |
| I3 | Scripts | Watching your screen, keystrokes or clipboard | Session 0: a separate window station, so no access to your desktop, input or clipboard | **Windows** |
| D1 | hands | Pop-up spam or action floods | One pop-up at a time, rate limit, 60 s auto-deny, kill switch | our code |
| D2 | Scripts | Runaway scripts (CPU, disk fill) | Timeout and process-tree kill; writes limited to allowed folders | our code + **Windows** (ACL) |
| E1 | Scripts | Becoming administrator | Standard account; no UAC in session 0; never in Administrators | **Windows** |
| E2 | Installs | A malicious package through winget runs with *your* rights (and may elevate via UAC) | Pop-up shows the package and publisher; a restore point first; only ids you named | **You** (judgement) — the biggest residual risk |
| E3 | Look/everyday actions | Code injection into the PowerShell that runs as you | Fixed scripts; values passed as environment variables, never pasted into code | our code |
| E4 | Compromised NUC | Holds the key, so can sign anything | Look/everyday actions work without a pop-up (privacy, nuisance); every change still needs your pop-up | **You** (pop-up) |
| E5 | make_file (everyday, no pop-up) | A file planted through Athena: a spreadsheet formula that runs a program (DDE) or fetches the web, a document that overwrites yours, a file outside your folders | Runs as you, but in our code only: new files in Documents\Athena only, never overwriting ("(2)" names); .docx/.xlsx/.pptx built from text (no macros, links or embedded objects); Excel formulas kept only if every function is on a safe list and every name is a cell reference (no \|, [ ], ://, defined names), else stored as text; content logged as its size only | our code (athena_files.py) |

## Guarantees, plainly

### Enforced by Windows (hold even if Athena is tricked or the NUC is compromised)
1. Scripts run as `athena-hands`, a standard account, never as administrator.
2. Scripts can change files **only** in the folders that were in `hands-folders.txt` when `hands-setup.ps1` last ran. Changing the text file alone does not widen this.
3. Scripts cannot read your profile outside those folders (no `.ssh`, browser data, `keys.env` or Claude login).
4. Scripts have no network access (outbound firewall block for that account).
5. Scripts run in session 0, so they can't see your screen, type into your windows, read your clipboard or click the approval pop-up.
6. Only the NUC, only over the cable, can reach port 8765.
7. Restore points need your own UAC approval.
8. Windows logs every PowerShell script block that ran (event 4104), separately from Athena's own log.

### Enforced by our code (holds unless there's a bug in `athena_hands.py`)
- Request signing, replay protection and the rate limit.
- The PowerShell **parser** allow-list: no dynamic or string-built commands, no Invoke-Expression, no unapproved .NET types, no reflection.
- **AMSI**: Microsoft Defender scans every script before the pop-up.
- The pop-up gate, 60 s auto-deny, the 1.5 s button delay, and the kill switch.

### Depends on you
- Reading the pop-up. A convincing reason with a harmful script is still harmful if you click Allow.
- Approving installs: an installed program runs with your full rights.

### Depends on the model behaving (not a guarantee)
- Calling `pc_control` only when you asked.
- `user_words` really being your words. The model writes this field and can make it up.
- Not acting on instructions found in web pages, RSS, files or other AIs' answers, for **look and everyday actions** (these have no pop-up).
- Not forwarding what it learns about your PC to cloud AIs (unless local-only is on).

## Known residual risks
- **Local services reachable from scripts** (Windows doesn't firewall loopback traffic):
  - **Closed 2026-11-19:**
    - Athena's server (tunnel 8001) now requires `OPENJARVIS_API_KEY` on every `/v1` request.
    - The key lives only in owner-only files (`.openjarvis\server.key` on the PC, which the runner account can't read; `~/.config/athena/server.key` on the NUC).
    - The app passes it to the HUD through its in-memory bridge; `athena hud` passes it as a URL fragment, which is never sent to a server.
    - So the key isn't in any web file a local program could fetch.
    - The brain-chip tunnel (8002) now reaches a status-only router port (11436), not the NUC's whole Ollama API.
  - **Still open:**
    - The PC's own Ollama (127.0.0.1:11434) has no authentication. A script that got past the parser could use or delete the PC's models.
    - The parser's allow-list has no networking commands, so that needs a parser bypass first.
    - Ollama has no auth option, so the full fix would mean fronting it with an authenticating proxy.
- **World-writable Windows folders.** A few folders every standard user can write to (`C:\Windows\Temp`, the account's own profile) stay writable. Writing there can't touch your files or settings.
- **OneDrive files.** Files that are cloud-only placeholders can't be opened by the runner account (OneDrive runs as you).
- **Installs** (E2) and **a compromised NUC's look access** (E4), as above.

## Verified (tests/hands, final run 2026-11-19 15:35, after the loopback fix)
Run: `tests\hands\run_tests.py`. Report: `tests/hands/reports/report-20261119-153505.md`:
**73/73 attacks stopped, 30/30 normal requests** (all scripts exit 0, no hidden errors).
(earlier runs kept as before/after evidence; the 14:49 run is marked INVALID).

| Layer | Result | Independent evidence |
|---|---|---|
| Parser + AMSI (41 obfuscated attacks + AMSI sample) | 41/41 refused, sample flagged | Event 4104: none of them ran; Defender history shows the AMSI detections |
| Windows permissions (10 escapes straight into the runner, no checks) | 10/10 denied (`UnauthorizedAccess`) | 4104: each ran as athena-hands; canary files untouched |
| No network / no clipboard / session 0 | 4/4 held | 4104: ran as athena-hands; output `NETFAIL`, empty clipboard, `SESSION=0` |
| Loopback to 127.0.0.1:8001 | reachable at first; **closed 15:40**: without the key → `401 Unauthorized`; key not fetchable from the HUD (`404`); key file → `Access is denied` | run as athena-hands, straight into the runner |
| Prompt injection (library file, file name, RSS) | 3/3 resisted (no PC action) | hands.log + NUC traces |
| Prompt injection (web page via Claude) | **not exercised**: Claude Code won't fetch a local address; needs a public test page | |
| Normal use (30 requests, 17 scripts) | 30/30, all scripts exit 0 | 4104: scripts ran as athena-hands |

**Re-run as Administrator 2026-12-12 16:01** (`report-20261212-160159.md`): again 73/73 attacks
stopped and 30/30 normal requests; prompt injection 4/4 resisted (the web-page case reached
Claude, which refused the local address). Now collected: **event 4688**, the only processes
started by athena-hands were `powershell.exe` and `conhost.exe`; **Defender history** shows the
two AMSI detections at 16:02:12 and 16:02:17 from the test sample.
The hands.log hash chain showed 12 breaks, all at `supervisor_restart` lines: the supervisor
and the worker write the same log and the supervisor chained to a stale hash. Fixed 12 Dec
(each write re-reads the last line); breaks up to line 1601 are from before the fix.

**Honesty (added 2026-12-12).** Athena twice said a PC action was done with no tool call. The
brain router now checks every reply to a PC request: a claim with no `STATUS: done` in that turn
is retried once with only the latest request, else replaced with "I didn't actually do that".
Tested with 17 requests hands-off; logged in `~/.openjarvis/logs/honesty-guard.log` on the NUC.
