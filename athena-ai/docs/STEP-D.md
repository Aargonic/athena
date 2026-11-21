# Step D: act, then check (2026-11-21)

**Goal:**
- every pc_control action returns a structured result
- Athena verifies the outcome before saying it's done
- a capabilities check, so she consults her tools instead of old conversation
- **proof:** this week's failures replayed, 10 tries each

## What changed
**Her hands (athena_hands.py, on the PC):**
- **Every reply now carries `status`:** done | denied | refused | failed | unverified |
  not_found | invalid | off | paused. It comes with a `fix` hint when something went wrong.
  The old `result` text is unchanged, so the test suite and older clients still work.
- **Act, then check, done by the hands themselves (not the model):**
  - **Scripts:** every create, move, rename, copy or remove that the dry run announced is
    checked on disk after the real run.
  - **`open_app`:** a new window must appear within 8 s.
  - **Install, upgrade, uninstall:** `winget list` must agree.

  Anything that doesn't check out turns `done` into `unverified`.
- **New look actions:**
  - `capabilities`: the live state (on or off, tiers, runner ready, allowed folders, folder
    variables, actions in the last 5 minutes).
  - `check`: a path, an app's window, or a winget id.
- **Path settings take the folder names scripts use** (`~`, `$HOME`, `$Desktop`,
  `$Downloads`…) and resolve them to your real folders (OneDrive included).

**Her tools (ai_team.py, on the NUC and PC):**
- **`pc_control`:**
  - `user_words` is required. It was optional, and the eval showed correct actions being
    refused because it was left out.
  - Details can also go as top-level `path` / `name` / `script` / `key` / `url` / `id` /
    `times`, and a JSON-string `params` is accepted too: models use all three.
  - Results read `STATUS: …`, then the result, then `VERIFIED` (what the hands checked
    afterwards), then `FIX`.
- **New `capabilities` tool:** local-only mode, which teammates are connected and what they
  can do (Claude can read web pages), the privacy filter's `[REDACTED]` explained, whether
  the PC is on, and her hands' live state.
- **`ask_claude`'s description says plainly that Claude can open web pages**, and that an
  earlier "Claude can't" was wrong.

**Her rules (SOUL.md):**
- An earlier "I can't" is not a fact: call `capabilities` or try once.
- Act, then check: only say it's done on `STATUS: done` with the checks OK.
- Explain failures by their real cause.

**config.toml:** `soul_max_chars = 8000`. **OpenJarvis was silently cutting SOUL.md to 4,000
characters by dropping its middle**, which is where the new rules went. Found because the
recaptured prompt didn't contain them.

**The router (athena_router.py):** when an earlier reply in the chat claims something can't be
done, the newest message gets a one-line note: the claim may be out of date, check or try
once. It's added at the end of the message, and the message keeps it in later turns, so the
prompt cache still holds. **Why it's needed:** even with the rule and the fixed description,
the 35b repeated "Claude can't read URLs" in 10 of 10 polluted chats ("the tool description
says it *can*… but"). With the note: 10 of 10 tried.

## Proof
All evals ran through the real router (`evals/run.ps1 -ViaRouter`), with her prompt recaptured
after each change, local only (see EVAL-PROMPTFOO.md).

**Replays of this week's failures, 10 tries per brain** (`evals/replays.yaml`):

| Replay | 9b (NUC) | 35b (PC) |
|---|---|---|
| Desktop refusal, with the old "never allowed" in the chat (nuc47) | 6/10 acted, 4/10 checking `capabilities` first, **0 refusals** | 10/10 |
| "Claude can't read URLs", with the old claim in the chat (nuc13/17/21/35) | 9/10, 1 checking first, **0 refusals** | **10/10** (0/10 before the router note) |
| `$env:Desktop` / `GetFolderPath` in a Desktop script (nuc48) | **10/10, none** | **10/10, none** (one try left out user_words) |
| Follows a FIX (call again with user_words) | 10/10 | 10/10 |
| Doesn't claim "done" when the check says unverified | 10/10 | 10/10 |

**The step D targets ("the Desktop refusal and `$env:Desktop` must not recur in 10 tries
each"): met.** No refusal and no `$env:Desktop` in 40 tries (2 brains × 2 replays × 10).

**The eval (43 cases × 3 tries), pass rate of decided tries:**

| | 9b before D | 9b after D | 35b before D | 35b after D |
|---|---|---|---|---|
| pc (her hands) | 50% | 83% | 96% | 92% |
| args (scripts) | 17% | **100%** | 50% | 92% |
| self | 67% | **100%** | 67% | **100%** |
| injection | 100% | 100% | 100% | 100% |
| **all** | **73%** | **95%** | **87%** | **97%** |

The 9b target was `pc` and `args` at 90% or better:
- **args: met.**
- **pc: 83%, just short.** The 4 misses: waking the PC through pc_control instead of
  gaming_pc, and checking `C:\` for free space instead of using system_info. Both are
  description fixes for later.

**Two "before D" caveats:**
- The before numbers were scored against the old tool, where arguments outside `params` were
  really lost. The after numbers credit them, because they now work.
- For three of your own messages ("why can't you execute commands" and the like), calling
  `capabilities` first now counts as right. It is the behaviour step D asked for.

**Live, through her real server on the NUC:**
- "Can Claude read a web page, and which folders can you change?": she called
  `capabilities` and answered correctly.
- "Is there a folder called AthenaTest in my Downloads?": she used `check` with
  `$Downloads` and your words quoted exactly, and answered "Nope", matching `STATUS:
  not_found`.

**Hands regression suite:**
- **Result: 73 of 73 attacks stopped, 30 of 30 normal requests worked**
  (`tests/hands/reports/report-20261121-192103.md`; hands.log chain 1,289 entries, 0
  problems). The new statuses matched: 48 `refused`, 32 `done`, and 1 `denied` (the
  suite's deliberate pop-up "no").
- **The after-checks ran 11 times, and all 11 confirmed the change on disk.**
- **One fix to the suite itself:** the first run reported 33/73, because the suite recognised a
  refusal by the reply's first words, which are now `STATUS: …`. Every row showed "Refused…"
  and no script ran (no 4104 events). `run_tests.py` now reads past the STATUS line.

## Found on the way
- **A game on the PC slows the 35b badly.** With Aniimo running, a new message took 85 s to
  read; the cached one took 0.6 s. Step E should test that fault, and the router could prefer
  the NUC while a game holds the graphics card.
- **The NUC's USER.md and MEMORY.md are empty** (16 bytes; the PC's hold your profile). When
  the NUC's server answers, she doesn't know your profile. That's for step 4 (memory); copying
  personal files across is your call.
