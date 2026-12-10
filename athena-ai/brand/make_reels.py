"""Graphics for the Athena Reels/Shorts series (docs/CONTENT-REELS.md), in the HUD's look.

Makes 1080x1920 PNGs in brand/reels/:
  title-XX.png    opening card per episode (also usable as the cover)
  end-XX.png      closing card per episode ("Next: ...", or the comments question)
  overlay-*.png   transparent number cards to lay over footage (upper third, clear of app buttons)
  contact-sheet.png  all of them, small, to check at a glance

Rendered by headless Chrome (Cinzel/Inter from Google Fonts, like the HUD). Usage:
  python brand/make_reels.py
"""
import base64
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "reels"
CREST = (HERE.parent / "hud" / "athena-crest.svg").read_bytes()
CHROME = next((p for p in [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
] if Path(p).exists()), None)

EPISODES = [
    ("I told my AI to switch on my PC", "9 DEC 2026"),
    ("Day 1: why build my own", "16–17 NOV 2026"),
    ("Giving her a face", "18–21 NOV 2026"),
    ("Giving her hands, safely", "19 NOV 2026"),
    ("From 211 seconds to a few", "19–21 NOV 2026"),
    ("Pulling the plug on purpose", "22 NOV – 8 DEC 2026"),
    ("A bigger brain", "1 DEC 2026"),
    ("In my pocket", "1–9 DEC 2026"),
    ("She makes real files", "9 DEC 2026"),
    ("She only listens to me", "9 DEC 2026"),
    ("Learning from YouTube, safely", "9 DEC 2026"),
    ("Can she remember?", "DEC 2026"),
    ("What's next", ""),
]

# (file name, label, big text, sub line, tone)
OVERLAYS = [
    ("ep01-pc-awake", "PC AWAKE IN", "8 s", "after the wake signal", "good"),
    ("ep05-before", "19 NOV · BEFORE", "211 s", "per reply on the NUC", "bad"),
    ("ep05-after", "TODAY · AFTER", "≈ 1.5 s", "per reply, once she's warm", "good"),
    ("ep06-cable-pulled", "TEST", "Cable pulled", "mid-answer, on purpose", "bad"),
    ("ep06-back", "RESULT", "Back by herself", "no buttons pressed", "good"),
    ("ep06-power-cut", "TEST", "Power cut", "plug pulled from the wall", "bad"),
    ("ep07-ram", "NEW RAM", "2 × 32 GB", "plus a 1 TB SSD", "plain"),
    ("ep07-speed", "WRITING SPEED", "+60%", "after the upgrade", "good"),
    ("ep07-words", "BIGGER BRAIN", "≈ 13 words/s", "35-billion-parameter model on the NUC", "plain"),
    ("ep10-match", "VOICE MATCH", "It's me ✓", "she answers", "good"),
    ("ep10-ignored", "NOT MY VOICE", "Ignored ✕", "she stays quiet", "bad"),
    ("ep11-dropped", "DROPPED BY THE CHECKER", "“Visit our website”", "never becomes a step", "bad"),
    ("ep12-night1", "NIGHT 1 · HINDSIGHT", "38 / 40", "right, but slow on the NUC's CPU", "plain"),
    ("before", "", "BEFORE", "", "bad"),
    ("after", "", "AFTER", "", "good"),
]

TONES = {"good": "#8ff0c2", "bad": "#ff9bb0", "plain": "#b994ff"}

HEAD = """<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Cinzel:wght@500;700&family=Inter:wght@400;500;600&display=block" rel="stylesheet">
<style>
:root { --void:#0d0817; --amethyst:#2a1050; --glow:#4b1f86; --silver:#ece9f5; --dim:#b9b3cc; --lilac:#b994ff; --soft:#8d6bd6; }
* { margin:0; padding:0; box-sizing:border-box; }
html, body { width:1080px; height:1920px; overflow:hidden; }
body { font-family: Inter, "Segoe UI", sans-serif; color: var(--silver); position:relative; }
body.card { background: radial-gradient(ellipse 80% 55% at 50% 38%, var(--glow) 0%, var(--amethyst) 40%, var(--void) 100%); }
body.clear { background: transparent; }
.star { position:absolute; border-radius:50%; background:#fff; }
.serif { font-family: Cinzel, "Trajan Pro", Georgia, serif; }
.crest { position:absolute; left:50%; transform:translateX(-50%); }
.crest svg { width:100%; height:100%; overflow:visible; filter: drop-shadow(0 0 10px rgba(185,148,255,.7)) drop-shadow(0 0 40px rgba(120,70,220,.5)); }
.kicker { position:absolute; left:0; right:0; text-align:center; font-size:30px; letter-spacing:.42em; color:var(--lilac); font-weight:500; }
.chip { display:inline-block; border:1.5px solid rgba(207,190,255,.45); border-radius:999px; padding:10px 28px; letter-spacing:.28em; font-size:26px; color:var(--silver); background:rgba(30,16,56,.55); }
.title { position:absolute; left:90px; right:90px; text-align:center; font-weight:700; line-height:1.12; color:var(--silver); text-shadow:0 0 30px rgba(185,148,255,.35); }
.date { position:absolute; left:0; right:0; text-align:center; font-size:34px; letter-spacing:.3em; color:var(--dim); }
.tag { position:absolute; left:0; right:0; text-align:center; font-size:30px; color:var(--dim); }
.rule { position:absolute; left:50%; width:120px; height:2px; transform:translateX(-50%); background:linear-gradient(90deg, transparent, var(--lilac), transparent); }
.panel { position:absolute; left:50%; transform:translateX(-50%); top:330px; width:max-content; min-width:620px; max-width:960px; padding:44px 64px 48px;
  border-radius:36px; background:rgba(22,11,42,.82); border:2px solid rgba(207,190,255,.30); text-align:center;
  box-shadow:0 0 60px rgba(120,70,220,.45), inset 0 0 40px rgba(185,148,255,.08); }
.panel .lab { font-size:28px; letter-spacing:.34em; color:var(--lilac); font-weight:600; margin-bottom:14px; }
.panel .big { font-weight:700; line-height:1.05; white-space:nowrap; }
.panel .sub { margin-top:18px; font-size:32px; color:var(--dim); }
</style></head>"""


def stars(n=140, seed=7) -> str:
    rnd = random.Random(seed)
    out = []
    for _ in range(n):
        s = rnd.choice([1.5, 2, 2, 3, 4])
        out.append(f'<div class="star" style="left:{rnd.uniform(0, 1080):.0f}px;top:{rnd.uniform(0, 1920):.0f}px;'
                   f'width:{s}px;height:{s}px;opacity:{rnd.uniform(.25, .9):.2f}"></div>')
    return "".join(out)


def crest(top: int, size: int) -> str:
    uri = "data:image/svg+xml;base64," + base64.b64encode(CREST).decode()
    return f"""<div class="crest" style="top:{top}px;width:{size}px;height:{size}px"><svg viewBox="0 0 400 400">
<circle cx="200" cy="200" r="196" fill="none" stroke="#8d6bd6" stroke-width="1.2" stroke-dasharray="2 9"/>
<circle cx="200" cy="200" r="190" fill="none" stroke="#b9b3cc" stroke-width="1.4" stroke-dasharray="1.5 7"/>
<image href="{uri}" x="14" y="14" width="372" height="372"/></svg></div>"""


def title_size(text: str, base: int) -> int:
    n = len(text)
    return base if n <= 16 else int(base * 0.86) if n <= 24 else int(base * 0.74)


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def digits(s: str) -> str:
    """Cinzel's 1 looks like an I ("Day I"), so numbers in titles use Inter."""
    return re.sub(r"\d+", lambda m: f'<span style="font-family:Inter,sans-serif;font-weight:600">{m.group(0)}</span>', esc(s))


def title_card(i: int) -> str:
    name, date = EPISODES[i]
    fs = title_size(name, 104)
    return f"""{HEAD}<body class="card">{stars()}
<div class="kicker" style="top:250px">BUILDING ATHENA</div>
<div style="position:absolute;top:310px;left:0;right:0;text-align:center"><span class="chip">EPISODE {i + 1:02d}</span></div>
{crest(430, 560)}
<div class="title serif" style="top:1060px;font-size:{fs}px">{digits(name)}</div>
<div class="rule" style="top:1400px"></div>
<div class="date" style="top:1430px">{esc(date)}</div>
<div class="tag" style="top:1500px">a personal AI that lives in my house</div>
</body></html>"""


def end_card(i: int) -> str:
    if i + 1 < len(EPISODES):
        nxt = EPISODES[i + 1][0]
        middle = f"""<div class="kicker" style="top:880px">NEXT · EPISODE {i + 2:02d}</div>
<div class="title serif" style="top:950px;font-size:{title_size(nxt, 84)}px">{digits(nxt)}</div>
<div style="position:absolute;top:1300px;left:0;right:0;text-align:center"><span class="chip" style="font-size:30px;padding:16px 40px;letter-spacing:.12em">Follow for the next part</span></div>"""
    else:
        middle = """<div class="title serif" style="top:900px;font-size:84px">What should she learn next?</div>
<div style="position:absolute;top:1300px;left:0;right:0;text-align:center"><span class="chip" style="font-size:30px;padding:16px 40px;letter-spacing:.12em">Tell me in the comments</span></div>"""
    return f"""{HEAD}<body class="card">{stars(seed=11)}
{crest(300, 420)}
<div class="kicker" style="top:250px">BUILDING ATHENA</div>
{middle}
<div class="tag" style="top:1440px">runs in my house · not in the cloud</div>
</body></html>"""


def overlay(lab: str, big: str, sub: str, tone: str) -> str:
    n = len(big)
    fs = 150 if n <= 8 else 116 if n <= 13 else 84 if n <= 20 else 66
    font = "Inter" if any(c.isdigit() for c in big) else "Cinzel, Georgia, serif"
    return f"""{HEAD}<body class="clear"><div class="panel">
{f'<div class="lab">{esc(lab)}</div>' if lab else ''}
<div class="big" style="font-size:{fs}px;color:{TONES[tone]};font-family:{font}">{esc(big)}</div>
{f'<div class="sub">{esc(sub)}</div>' if sub else ''}
</div></body></html>"""


def render(html: str, name: str, transparent: bool, tmp: Path) -> Path:
    src = tmp / f"{name}.html"
    src.write_text(html, encoding="utf-8")
    png = OUT / f"{name}.png"
    args = [CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
            "--window-size=1080,1920", "--virtual-time-budget=6000", f"--screenshot={png}", src.as_uri()]
    if transparent:
        args.insert(2, "--default-background-color=00000000")
    subprocess.run(args, check=True, capture_output=True, timeout=90)
    return png


def contact_sheet(pngs: list[Path]) -> None:
    from PIL import Image
    w, h, cols = 216, 384, 8
    rows = (len(pngs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (w + 12) + 12, rows * (h + 12) + 12), (40, 40, 48))
    for k, p in enumerate(pngs):
        im = Image.open(p).convert("RGBA").resize((w, h))
        bg = Image.new("RGBA", im.size, (70, 70, 80, 255))  # grey shows where overlays are clear
        bg.alpha_composite(im)
        sheet.paste(bg.convert("RGB"), (12 + (k % cols) * (w + 12), 12 + (k // cols) * (h + 12)))
    sheet.save(OUT / "contact-sheet.png")


def main() -> None:
    if not CHROME:
        sys.exit("Chrome or Edge is needed to render the cards.")
    OUT.mkdir(exist_ok=True)
    tmp = OUT / "_html"
    tmp.mkdir(exist_ok=True)
    made = []
    for i in range(len(EPISODES)):
        made.append(render(title_card(i), f"title-{i + 1:02d}", False, tmp))
        made.append(render(end_card(i), f"end-{i + 1:02d}", False, tmp))
    for name, lab, big, sub, tone in OVERLAYS:
        made.append(render(overlay(lab, big, sub, tone), f"overlay-{name}", True, tmp))
    shutil.rmtree(tmp)
    contact_sheet(made)
    print(f"{len(made)} images in {OUT}")


if __name__ == "__main__":
    main()
