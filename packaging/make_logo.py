"""Draws the logo of the program: three atoms and their bonds, the "structure" icon of the start screen (ui.icons) on a dark tile.

    python packaging/make_logo.py            writes assets/app_icon.png, assets/logo_512.png and packaging/icon.ico
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
TILE, LINE = "#262B35", "#5B8BF7"
BONDS = (((8.3, 9.4), (14.6, 6.8)), ((7.4, 11.6), (10.6, 16.2)), ((17.1, 8.8), (13.9, 16.0)))
ATOMS = ((6.0, 10.0, 2.3), (17.6, 6.0, 2.6), (12.2, 18.6, 2.6))
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def logo(px: int) -> Image.Image:
    """One size, drawn for that size: small ones get a thicker line and less margin, so that the rings stay open and visible."""
    s = 8 if px <= 256 else 4
    n = px * s
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, n - 1, n - 1), radius=round(n * 0.2), fill=TILE)
    small = px <= 32
    k = n * (0.80 if small else 0.70) / 18.0                           # the drawing is about 18 units wide with its lines
    w = (2.1 if px <= 20 else 1.9 if small else 1.7) * k
    at = lambda x, y: (n / 2 + (x - 11.95) * k, n / 2 + (y - 12.3) * k)  # noqa: E731
    for a, b in BONDS:
        d.line((at(*a), at(*b)), fill=LINE, width=round(w))
    for x, y, r in ATOMS:
        cx, cy = at(x, y)
        out = r * k + w / 2
        d.ellipse((cx - out, cy - out, cx + out, cy + out), fill=TILE, outline=LINE, width=round(w))
    return im.resize((px, px), Image.LANCZOS)


def main() -> int:
    logo(256).save(ROOT / "assets" / "app_icon.png")
    logo(512).save(ROOT / "assets" / "logo_512.png")
    logo(256).save(ROOT / "packaging" / "icon.ico", sizes=[(n, n) for n in SIZES], append_images=[logo(n) for n in SIZES[:-1]])
    print("assets/app_icon.png, assets/logo_512.png, packaging/icon.ico")
    return 0


if __name__ == "__main__":
    sys.exit(main())
