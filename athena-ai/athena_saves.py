"""Your saved Instagram posts -> one Markdown note per month, for Athena's library.

  python -I athena_saves.py <instagram export .zip> <output folder>

Reads ONLY your_instagram_activity/saved/saved_posts.json and saved_collections.json from
Instagram's own "Download your information" export (JSON). Nothing is unpacked: the rest of the
zip (messages, contacts, logins, media) is never read. No network, no scraping.

Each note ("Saved 2026-11.md") lists the posts you saved that month: who posted it, the link,
the date you saved it, your collection, the caption and hashtags. Re-running with a newer export
rewrites the notes from scratch (an "All time" export holds every save), so a post you unsaved
drops out. Your saves are personal: keep the notes on your own machines (the NUC's
~/AthenaFiles/Instagram saves/), out of git, OneDrive and cloud AIs.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

SAVED = "your_instagram_activity/saved/"
CAPTION_CHARS = 300


def fix(s: str) -> str:
    """Instagram's export writes UTF-8 bytes as Latin-1 escapes; undo that (emoji, accents)."""
    try:
        return s.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s


def flatten(label_values: list) -> dict:
    """label_values -> {"URL": ..., "Caption": ..., "Owner": [{...}], "Hashtags": [...], ...}."""
    out: dict = {}
    for e in label_values:
        if "label" in e:
            v = e.get("value", e.get("timestamp_value", ""))
            out[e["label"]] = fix(v) if isinstance(v, str) else v
        elif "dict" in e:
            items = []
            for sub in e["dict"]:
                if isinstance(sub, dict) and "dict" in sub:
                    items.append(flatten(sub["dict"]))
                elif isinstance(sub, dict):
                    items.append(flatten([sub]))
            out[e.get("title") or "?"] = items
    return out


def key(url: str) -> str:
    m = re.search(r"instagram\.com/(?:[^/]+/)?(p|reel|reels|tv)/([^/?#]+)", url or "")
    return m.group(2) if m else (url or "").rstrip("/")


def owner_of(rec: dict) -> tuple[str, str]:
    for o in rec.get("Owner") or []:
        return o.get("Username", ""), o.get("Name", "")
    return "", ""


def tags_of(rec: dict) -> list[str]:
    tags = []
    for t in rec.get("Hashtags") or []:
        name = t.get("Name") or t.get("Value") or ""
        if name:
            tags.append(name if name.startswith("#") else "#" + name)
    return tags


def one_line(s: str, n: int) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def main(zip_path: str, out_dir: str) -> None:
    with zipfile.ZipFile(zip_path) as z:
        posts = json.loads(z.read(SAVED + "saved_posts.json"))
        try:
            colls = json.loads(z.read(SAVED + "saved_collections.json"))
        except KeyError:
            colls = []

    # collection name for each post
    in_coll: dict[str, list[str]] = defaultdict(list)
    for c in colls:
        rec = flatten(c.get("label_values", []))
        name = rec.get("Name") or "Collection"
        for m in rec.get("Media") or []:
            k = key(m.get("URL", ""))
            if k and name not in in_coll[k]:
                in_coll[k].append(name)

    by_month: dict[str, list] = defaultdict(list)
    seen = set()
    for p in posts:
        rec = flatten(p.get("label_values", []))
        url = rec.get("URL", "")
        k = key(url)
        if not k or k in seen:
            continue
        seen.add(k)
        when = dt.datetime.fromtimestamp(p.get("timestamp") or 0)
        by_month[when.strftime("%Y-%m")].append((when, url, k, rec))

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("Saved *.md"):
        old.unlink()
    total = 0
    for month, items in sorted(by_month.items()):
        items.sort(key=lambda x: x[0], reverse=True)
        lines = [f"# Instagram posts I saved in {dt.datetime.strptime(month, '%Y-%m'):%B %Y}", "",
                 f"{len(items)} saved posts. From Instagram's export; newest first.", ""]
        for when, url, k, rec in items:
            user, name = owner_of(rec)
            caption = (rec.get("Caption") or "").strip()
            title = (rec.get("Title") or "").strip()
            kind = "Reel" if "/reel" in url else "Post"
            head = one_line(title or caption.split("\n")[0], 90) or (f"{kind} by @{user}" if user else kind)
            lines += [f"## {head}", "",
                      f"- **Saved:** {when:%d %B %Y}",
                      f"- **By:** @{user}" + (f" ({name})" if name and name != user else "") if user else "- **By:** unknown",
                      f"- **Link:** {url}",
                      f"- **Type:** {kind}"]
            if in_coll.get(k):
                lines.append(f"- **My collection:** {', '.join(in_coll[k])}")
            tags = tags_of(rec)
            if tags:
                lines.append(f"- **Hashtags:** {' '.join(tags[:10])}")
            lines.append("")
            if caption:
                # Short on purpose: a library search hands these to her brain, and long captions
                # made one question take minutes on the NUC. The link has the rest.
                lines.append("> " + one_line(caption, CAPTION_CHARS))
                lines.append("")
            else:
                lines += ["_(No caption in the export.)_", ""]
            total += 1
        (out / f"Saved {month}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with_caption = sum(1 for its in by_month.values() for *_, r in its if (r.get("Caption") or "").strip())
    print(f"{total} saved posts -> {len(by_month)} monthly notes in {out} "
          f"({with_caption} with captions, {sum(1 for v in in_coll.values() if v)} in collections)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
