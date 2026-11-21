"""Build Athena's icon and marks from the Athena A crest (brand/*-mask.svg, single-colour
shapes from the "Athena — UI & Symbol Explorations" design: The Athena A, C · Full crest).

The purple version: violet crest (#4B1D7A) on a mist tile (#EEEDF5) for the app icon, and a
lilac-to-violet crest for the dark interface. Small icon sizes (16-32 px) use the A alone,
because the full crest turns to mush that small.

    <OpenJarvis python> brand/make_brand.py      (needs Pillow; writes into hud/)
"""

from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

HERE = Path(__file__).resolve().parent
HUD = HERE.parent / "hud"
VIOLET, MIST = (0x4B, 0x1D, 0x7A), (0xEE, 0xED, 0xF5)
LILAC_TOP, LILAC_BOTTOM = (0xD9, 0xC6, 0xFF), (0x9B, 0x6B, 0xE8)


def shape(svg: Path, size: int) -> Image.Image:
    """The SVG's even-odd filled polygons as an 'L' mask, size x size (4x supersampled)."""
    text = svg.read_text(encoding="utf-8")
    vb = float(re.search(r'viewBox="0 0 ([\d.]+)', text).group(1))
    big = size * 4
    k = big / vb
    mask = Image.new("1", (big, big), 0)
    for d in re.findall(r' d="([^"]+)"', text):
        for sub in re.findall(r"M[^M]*", d):
            pts = [(float(x) * k, float(y) * k) for x, y in re.findall(r"(-?[\d.]+),(-?[\d.]+)", sub)]
            if len(pts) < 3:
                continue
            one = Image.new("1", (big, big), 0)
            ImageDraw.Draw(one).polygon(pts, fill=1)
            mask = ImageChops.logical_xor(mask, one)  # even-odd rule
    return mask.convert("L").resize((size, size), Image.LANCZOS)


def gradient(size: int, top: tuple, bottom: tuple) -> Image.Image:
    col = Image.new("RGB", (1, size))
    for y in range(size):
        t = y / max(size - 1, 1)
        col.putpixel((0, y), tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)))
    return col.resize((size, size))


def tile(mask_svg: Path, size: int, pad: float) -> Image.Image:
    """Violet mark on a rounded mist tile."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    rr = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(rr).rounded_rectangle((0, 0, size * 4 - 1, size * 4 - 1), radius=size * 4 * 0.22, fill=255)
    img.paste(Image.new("RGBA", (size, size), MIST + (255,)), (0, 0), rr.resize((size, size), Image.LANCZOS))
    inner = max(1, round(size * (1 - 2 * pad)))
    # Render big, crop to the drawing itself, then fit it inside the padding.
    m = shape(mask_svg, 600)
    m = m.crop(m.getbbox())
    scale = inner / max(m.size)
    m = m.resize((max(1, round(m.width * scale)), max(1, round(m.height * scale))), Image.LANCZOS)
    off = ((size - m.width) // 2, (size - m.height) // 2)
    img.paste(Image.new("RGBA", m.size, VIOLET + (255,)), off, m)
    return img


def main() -> None:
    crest, glyph = HERE / "athena-crest-mask.svg", HERE / "athena-a-mask.svg"
    # App and shortcut icon: crest for large sizes, the A alone when small.
    sizes = [16, 24, 32, 48, 64, 128, 256]
    frames = [tile(glyph if s <= 32 else crest, s, 0.14 if s <= 32 else 0.06) for s in sizes]
    frames[-1].save(HUD / "athena.ico", sizes=[(s, s) for s in sizes], append_images=frames[:-1])
    # Interface mark (header, loading screen, favicon): lilac-to-violet crest, transparent.
    size = 512
    m = shape(crest, size)
    mark = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    mark.paste(gradient(size, LILAC_TOP, LILAC_BOTTOM), (0, 0), m)
    mark.save(HUD / "athena-mark.png")
    # Same colours as an SVG for the interface's centre emblem (sharp at any size).
    svg = crest.read_text(encoding="utf-8").replace(
        '<path fill="#000"',
        '<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#D9C6FF"/><stop offset="1" stop-color="#9B6BE8"/></linearGradient></defs>'
        '<path fill="url(#g)"', 1)
    (HUD / "athena-crest.svg").write_text(svg, encoding="utf-8")
    tile(crest, 512, 0.06).save(HERE / "athena-icon-preview.png")
    print("wrote hud/athena.ico, hud/athena-mark.png, hud/athena-crest.svg, brand/athena-icon-preview.png")


if __name__ == "__main__":
    main()
