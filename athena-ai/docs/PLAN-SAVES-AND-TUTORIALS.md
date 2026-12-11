# Plan: your saved Instagram posts in Athena's library, and learning from tutorials safely (9 Dec 2026)

From the Instagram links review (Tonya Drozdova's "saved posts into Obsidian", Kirk Stencell's
"make your bookmarks useful", jens.heitmann's `youtube-to-agent`). Nothing here is built yet.

## Part 1: saved Instagram posts → Athena's library

**Goal:** ask Athena "what was that post about clipping tools?" or "show me the saved posts about
trading" and get the post, who posted it, when you saved it and the link.

### What Instagram's own export gives you
- Use **Accounts Centre → Your information and permissions → Download your information**,
  choose **Some of your information → Saved** (add **Likes** if you want those too),
  **Format: JSON**, **Date range: All time**, media quality low. It arrives as a zip (by email
  link), usually within a day.
- Its `saved_posts.json` lists, for each save: the **account**, the **link** and **when you saved
  it**; `saved_collections.json` adds your collection names. (Update, Dec 2026: it now includes the caption, title, hashtags and owner too.)
- Never a mass-download or scraping script: the post itself warned that platforms add limits
  when they see mass downloads, and your rule is Instagram read-only.

### Steps
| # | Who | What |
|---|---|---|
| 1 | you | Request the export (above), download the zip, tell me where it is. |
| 2 | me | **Done 11 Dec 2026.** `athena_saves.py` reads only `saved_posts.json` and `saved_collections.json` from the zip (never messages, contacts, logins or media) and writes one note per month (`Saved 2026-11.md`): account, link, date saved, collection, the first ~300 characters of the caption and up to 10 hashtags. 1,661 saves → 13 notes (Dec 2025–Dec 2026). |
| 3 | — | **Not needed:** the Dec 2026 export includes captions (1,646 of 1,661). Captions are cut to ~300 characters because a library search hands them to her brain: full captions made one question take 4–5 minutes on the NUC's brain. |
| 4 | Athena, on the NUC | A one-line "what it's about" per post, written by her local brain (nothing goes to a cloud AI). Posts already checked in `REPO-VETTING.md` get a link to that verdict. |
| 5 | me | The notes go in the NUC's library folder (`~/AthenaFiles/Instagram saves/`), which Athena searches, and **not** in OneDrive, so your saves don't sync to Microsoft. `athena library` indexes them. |
| 6 | you + me | Test: 5 questions ("the post about local PDF tools", "posts I saved in November about trading"...). Pass = right post in the top 3 for 5/5. |
| 7 | later | New saves: re-export every month or two; the importer only adds posts it hasn't seen. |

**Privacy:** the export and notes stay on your PC and the NUC; the zip is deleted after import
(it contains more than saves if you tick more boxes). Captions are other people's public posts;
your list of saves is personal, so it stays out of git and cloud AIs, like the wish diary.

## Part 2: `youtube-to-agent`, made safer

The idea is good: learn a task from tutorials as a written guide where every rule cites the video
and minute it came from. The repo is the problem (3 days old, one author, `curl | bash` installer,
installs itself into every Claude Code session). There are two ways to make it safer.

### Option A (recommended): Athena's own version, ideas only, none of its code
**Built 9 Dec (ad51a47): `athena tutor learn <link>` on the NUC.** yt-dlp 2026.12.6 pinned by hash in `~/.local/share/athena-tutor`. Test: a 2:38 cooking video gave 5 checked steps in 78 s (1 uncited step dropped, its "visit our website" flagged, not followed); the checker dropped 5/5 planted hostile or made-up steps and kept 3/3 genuine ones (incl. "install the shelf bracket"). Not yet a tool Athena can call herself; drafts wait in `~/AthenaFiles/Tutorials/_review`.

Everything it needs is already on the NUC or widely used:
| Step | Tool | Why it's safer |
|---|---|---|
| Get the words | **yt-dlp** (10+ years, hundreds of contributors), pinned version, captions only (`--skip-download --write-auto-subs`); audio only when a video has no captions | No browser cookies, no account; only YouTube is contacted |
| Write down audio | **faster-whisper**, already on the NUC (the voice listener uses it) | No new model download, no PyTorch |
| Read and summarise | **Athena's own brain**, locally, with **no tools at all** during this step | A transcript that says "install X" or "run Y" has nothing to run it with: enforced, not just asked |
| Check | A checker (like their `verify` idea): every rule must quote words that are really in the transcript at the cited minute; no commands, URLs to fetch, install steps or file paths in the guide | Made-up rules or slipped-in instructions fail the build |
| Use | The guide becomes a **Markdown note in her library**, not a Claude skill or agent | She reads it like any document; it can't give itself new tools |
| Approve | You read each guide once before it's added (it's short, with links to the minutes) | A person checks the output |

Costs: about a day to build; one download to approve (yt-dlp from PyPI). Runs offline except the
YouTube fetch, so it fits local-only mode for everything but that step.

### Option B: their tool, fenced in
Only if you specifically want their tool (for example, its video-frame grabbing):
1. **Pin and read**: clone one commit into a review folder; read `install.sh` and the code at that
   commit; never `curl | bash`; re-read the diff before any update.
2. **Install uv yourself** (winget, signed) instead of its `curl | sh` bootstrap; dependencies
   from a lock file with hashes.
3. **Not global**: put the skill in one project folder (`Athena\tutorial-lab\.claude\skills`)
   instead of `~/.claude/skills`, so only sessions started there see it; Athena's `ask_claude`
   never does.
4. **Separate account**: run it as a separate Windows user with no access to your files, Athena's
   keys or OneDrive (Windows Home has no Windows Sandbox).
5. **Tools denied by settings, not by prompt**: that folder's Claude Code settings deny Bash,
   web fetch and writing outside the folder while it reads transcripts.
6. **No cookies** (`YT2AGENT_COOKIES_FROM_BROWSER` unset), and its YouTube, PyPI and model
   downloads added to step F's list of everything that leaves the house.
7. **Quarantine the output**: built skills land in a review folder; the same checker as option A
   plus your read before anything moves to where Athena can use it.

Option B still runs a 3-day-old project's code on your PC; option A doesn't run any of it.

## Order
Part 1 first (it's useful now and only needs your export). Part 2 only when the wish diary or you
name a task Athena should learn from tutorials; option A unless there's a reason for B. Re-check
the `youtube-to-agent` repo in early January either way (REPO-VETTING.md).
