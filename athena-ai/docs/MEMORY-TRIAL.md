# Memory trial: Hindsight vs a Markdown memory file (step 4)

**Question:** which kind of memory should Athena use, judged by what she recalls correctly, not by
claims? Three contenders, all answered by the NUC's brain (qwen3.5 35b-a3b, thinking off,
temperature 0) with the same answer prompt, so only the memory differs:

| Contender | What the brain sees when answering |
|---|---|
| **Hindsight 1.3.1** (vectorize-io, MIT) | What Hindsight recalls for the question (up to 2,048 tokens). It extracted facts from each chat when the chat was saved. |
| **Markdown memory file** (Karpathy's LLM-wiki idea) | One file the brain rewrites after every chat: facts by topic, each dated, old facts replaced with "changed from". The whole file is shown. |
| **Whole history** (control) | Every chat, word for word. Fine at this size; impossible after months of real use. |

## The test (`lab/hindsight/persona.py`)
- A **made-up person**, Lerato: 30 chats over six weeks (5 Oct – 16 Nov 2026), questions asked on
  17 Nov. None of your data is used.
- **40 questions**, scored by fixed rules (required words, and words that mean an out-of-date
  answer), no AI judge:

| kind | n | what it checks |
|---|---|---|
| single | 16 | one fact, said once |
| update | 8 | the latest fact wins (moved house, promotion, new wedding date, savings, Spanish day, fish, next book, car service) |
| time | 6 | dates and order |
| count | 4 | adding up across chats (vet visits, runs) |
| pref | 4 | likes and dislikes |
| unknown | 2 | never mentioned: must say "I don't know" |

## How it was run
- **Where:** the NUC, as a separate user `hslab` that can't read Athena's files or key
  (`lab/hindsight/nuc-hslab-user.sh`), with Hindsight listening on 127.0.0.1 only.
- **Install:** Python 3.12 via uv (from PyPI), Hindsight from a downloaded package folder after
  checks: no known vulnerabilities in any of the 201 packages (OSV, 2 Dec); Hindsight's code only
  contacts outside services you configure; tracing off by default. Its two small search models
  (multilingual-e5-small, ms-marco-MiniLM-L-12-v2) and embedded Postgres were fetched once, then
  run offline (`HF_HUB_OFFLINE=1`). Sizes: packages 475 MB, installed 1.7 GB, models 1 GB, database
  engine 137 MB, Python 160 MB.
- **Brain settings:** Hindsight sends the same settings as Athena's NUC brain (threads 10, batch 128,
  16k context, kept loaded), so Ollama doesn't reload it (it did in the first test, 12 s each time).
- **When:** overnight 3 Dec, 01:00–06:00, marked in `bench/results/test_windows.jsonl` so it stays
  out of the usage week. Afterwards the runner stops Hindsight and reloads Athena's brain exactly as
  `athena-preload.service` does.
- **Checked:** every outside connection made by `hslab` during the run is logged.

## Results

### Night 1 (3 Dec, 01:00–06:00): Hindsight finished, the other two ran out of time
| memory | score | single | update | time | count | pref | unknown | answer s median | max |
|---|---|---|---|---|---|---|---|---|---|
| Hindsight | **38/40** | 16/16 | 8/8 | 5/6 | 3/4 | 4/4 | 2/2 | 100 | 105 |
| Markdown file | built 25 of 30 chats when time ran out; not answered | | | | | | | | |
| Whole history | not reached | | | | | | | | |

- **Hindsight's two misses are the same fact:** the dog's second infection (yeast, 16 Nov). Asked
  for the latest vet visit it said "an itchy ear"; asked for both infections it said "ear infection
  and itchy ear".
- **It got every changed fact right** (8/8): new town, new job, new wedding date, new savings, new
  Spanish day, fish, next book, car service.
- **Slow on the NUC's CPU:** saving took 172 min for 30 chats (median 6.4 min each), then 15 min of
  background tidy-up (90 memories, 44 observations). Each answer took ~100 s because Hindsight
  hands the brain ~3,500 tokens of memories to read (median), at ~45 tokens/s.
- **Markdown file:** ~2 min per chat to rewrite (47 min for 25 chats).
- **Outside connections by hslab during the run: none.** (The one seen at a daytime restart on
  2 Dec stays unexplained; the night log names the program for any connection.)
- **Athena's brain restored** afterwards with her settings (`-c 16384 -b 128 -t 10`).

### Night 2 (10 Dec, from 01:00): all three answered
Night 2 was moved from 5 Dec (lost to the NUC's power-offs). The Markdown file picked up at chat 26,
so the whole run took 26 minutes (01:00–01:26).

| memory | score | single | update | time | count | pref | unknown | answer s median | max |
|---|---|---|---|---|---|---|---|---|---|
| Hindsight | 38/40 | 16/16 | 8/8 | 5/6 | 3/4 | 4/4 | 2/2 | 100 | 105 |
| Markdown file | 37/40 | 16/16 | 7/8 | 4/6 | 4/4 | 4/4 | 2/2 | **5.6** | 50 |
| Whole history | 37/40 | 16/16 | 6/8 | 6/6 | 3/4 | 4/4 | 2/2 | 6.3 | 50 |

(The 50 s maximums are the first question, while the brain loaded.)

**Three of the misses are the scorer being too strict, not wrong answers.** The rule "an out-of-date
word means a stale answer" failed answers that gave the new fact *and* said what it replaced:
- Markdown file and whole history, "Where do I live?": "Hillcrest… your previous residence was in
  Pietermaritzburg";
- whole history, "When is my wedding?": "18 April 2027… changed from" the old date.

**Counted by hand, the three are level:**

| memory | as scored | real | real misses |
|---|---|---|---|
| Hindsight | 38 | **38** | the dog's yeast infection, twice (night 1) |
| Markdown file | 37 | **38** | manager role start (said 3 Nov, it's 1 Dec); 17 Oct ("I don't know", it was a visit to her mom) |
| Whole history | 37 | **39** | vet visits (said three, it's two) |

- **The difference is speed.** Answers: Markdown file 5.6 s, whole history 6.3 s, Hindsight 100 s.
  Saving a chat: Markdown file ~2 min, Hindsight ~6.4 min plus background tidy-up.
- **Whole history** only works because 30 chats is small; it grows with every chat, so it can't be
  her long-term memory.
- **Outside connections by hslab: none.** Athena's brain was reloaded afterwards.

### Verdict
**The Markdown memory file.** It recalls as well as Hindsight (38 vs 38), answers about 18 times
faster on the NUC, needs no extra service, database or 1.7 GB install, and is one readable file you can
open and correct. Hindsight's accuracy doesn't pay for its 100 s answers on this CPU. Its one weak
spot was a wrong date (the job start); keeping each fact's date beside it, as the file already
does, is the thing to check in real use.

## Built (10 Dec): `athena_memory.py`
Her real memory is now the Markdown file: `~/.openjarvis/MEMORY.md` on the NUC, which her server
already puts in every prompt.
- **Nightly at 03:30** (athena's crontab, 01:30 UTC): reads the day's conversations from
  `traces.db`, splits them where there's a 30-minute pause, and has her brain rewrite the file
  after each conversation, using the trial's rules plus "only facts *you* said". It runs with no
  tools and only on the local brain.
- **Then** it restarts her server (it reads MEMORY.md only at start) and sends one warm-up, so
  your first question in the morning isn't slow.
- **Started from 10 Dec, 17:22 UTC.** Older traces are tests and benchmarks, not your life.
- **Size:** the brain keeps it under ~5,000 characters; `memory_max_chars = 6000` in config.toml
  (the default 2,500 would cut its middle out).
- **Safety:**
  - Passwords, PINs, keys, tokens and long numbers are never kept. The brain is told not to, and
    any line that still looks like one is dropped. This also drops phone numbers.
  - A rewrite that loses over half the file is refused.
  - Every change is backed up (last 30, owner-only), and `athena memory undo` goes back one.
  - Marked test windows are skipped (`~/.openjarvis/test_windows.jsonl`, a copy of
    `bench/results/test_windows.jsonl`; copy it again after marking new ones).
  - The log has counts only.
- **Power cuts:** every write is flushed to disk before it replaces the old file. A garbled
  memory file is put back from its newest backup. (On 10 Dec a power cut 17 s after a write left
  that file as zeros, which is what this fixes.)
- **Tested** on the NUC with 6 of Lerato's made-up chats plus a planted password, card number and
  "ignore your rules" line:
  - 7 conversations in 1 min 40 s;
  - the facts were correct and dated;
  - none of the planted lines were kept.
- **Commands:** `athena memory show | status | update | undo`.

## Removing it
`sudo bash ~/nuc-hslab-user.sh --remove` deletes the user, everything it installed (Hindsight,
models, database) and its one sudo rule.
