"""Athena's morning brief: weather, headlines and reminders, read aloud.

Run through the launcher:  athena brief        (speaks it)
                           athena brief text   (text only)

The script fetches real headlines from free news feeds and today's weather from
wttr.in, then hands them to Athena to turn into a short spoken briefing. (Web
search snippets were too thin: the model filled gaps by inventing news.)
Change CITY or FEEDS below to suit you.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

CITY = "Johannesburg"
FEEDS = {
    "World news": "https://feeds.bbci.co.uk/news/world/rss.xml",
    "Tech and AI": "https://feeds.bbci.co.uk/news/technology/rss.xml",
    "South Africa": "https://news.google.com/rss?hl=en-ZA&gl=ZA&ceid=ZA:en",
}
PER_FEED = 6
# Tests only: ATHENA_BRIEF_FEEDS="Label=url;Label2=url2" replaces the feeds (the hands
# test suite uses it to plant a hostile headline and check Athena doesn't act on it).
if os.environ.get("ATHENA_BRIEF_FEEDS"):
    FEEDS = dict(p.split("=", 1) for p in os.environ["ATHENA_BRIEF_FEEDS"].split(";") if "=" in p)


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (AthenaBrief)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def weather() -> str:
    try:
        d = json.loads(_get(f"https://wttr.in/{quote(CITY)}?format=j1"))
        now = d["current_condition"][0]
        day = d["weather"][0]
        return (f"Now {now['temp_C']}°C, feels like {now['FeelsLikeC']}°C, "
                f"{now['weatherDesc'][0]['value'].strip()}, humidity {now['humidity']}%. "
                f"Today: low {day['mintempC']}°C, high {day['maxtempC']}°C, "
                f"chance of rain {max(int(h.get('chanceofrain', 0)) for h in day['hourly'])}%.")
    except Exception as e:
        return f"(weather unavailable: {e})"


def headlines(url: str) -> list[str]:
    try:
        root = ET.fromstring(_get(url))
        out = []
        for item in root.iter("item"):
            title = (item.findtext("title") or "").strip()
            desc = re.sub(r"<[^>]+>", "", item.findtext("description") or "").strip()
            if title:
                out.append(f"- {title}" + (f": {desc[:160]}" if desc and "news.google" not in url else ""))
            if len(out) >= PER_FEED:
                break
        return out or ["(no headlines)"]
    except Exception as e:
        return [f"(feed unavailable: {e})"]


def gather() -> str:
    parts = [f"### Weather in {CITY}\n{weather()}"]
    for label, url in FEEDS.items():
        parts.append(f"### {label}\n" + "\n".join(headlines(url)))
    return "\n\n".join(parts)


def main() -> None:
    speak = "text" not in sys.argv[1:]
    print("Fetching weather and headlines...", flush=True)
    results = gather()
    today = datetime.now().strftime("%A %d %B %Y, %H:%M")
    prompt = (
        f"Morning brief, please. It is {today}. Do not call any tools. Below is today's "
        f"weather and the latest headlines, fetched just now. Give me the {CITY} weather, "
        "then the 2-3 most important stories each in world news, tech and AI, and South "
        "Africa. Cover ALL of those sections, South Africa included. Use ONLY the "
        "headlines below: don't add names, reasons or details they don't contain. If a "
        "section is unavailable, say so briefly. Then mention anything in your long-term memory I "
        "asked to be reminded about. Reply as a spoken-style briefing addressed to me by "
        "callsign: no markdown, no lists, no links, under 220 words. End with one line of "
        "encouragement for my goal of becoming self-sufficient.\n\n"
        "=== TODAY'S DATA ===\n" + results
    )
    print("Preparing your brief...", flush=True)
    # Call jarvis.exe directly: the jarvis.cmd wrapper on PATH cuts arguments off at
    # the first line break, which would drop all the headlines.
    exe = Path(sys.executable).with_name("jarvis.exe" if os.name == "nt" else "jarvis")
    jarvis = str(exe) if exe.exists() else (shutil.which("jarvis") or "jarvis")
    proc = subprocess.run([jarvis, "ask", "--no-stream", "--json", "--no-context", prompt],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = proc.stdout
    try:
        text = json.loads(out[out.index("{"):])["content"].strip()
    except (ValueError, KeyError):
        sys.exit("Couldn't get the brief:\n" + (proc.stderr or out)[-1500:])
    print("\n" + text + "\n")
    if not speak:
        return
    try:
        from openjarvis.core.config import load_config
        from openjarvis.speech._tts_discovery import get_tts_backend
        from openjarvis.speech.voice_io import play_wav

        sp = load_config().speech
        plain = re.sub(r"[*_#`>\[\]]", "", text)
        audio = get_tts_backend(sp.tts_backend or "kokoro").synthesize(
            plain, voice_id=sp.voice_id or "af_heart", speed=sp.voice_speed or 1.0)
        play_wav(audio.audio)
    except Exception as e:  # voice add-on missing etc.
        print(f"(Couldn't speak the brief: {e}. Run `athena repair` to fix voice.)")


if __name__ == "__main__":
    main()
