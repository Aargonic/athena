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
_Filled in after the overnight run._

## Removing it
`sudo bash ~/nuc-hslab-user.sh --remove` deletes the user, everything it installed (Hindsight,
models, database) and its one sudo rule.
