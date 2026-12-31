"""Where child windows go: cascade and tile inside an area (no tkinter; tested without a display).

An area and a window are (x, y, width, height) in screen pixels. Every result lies inside the area, so a cascade
never runs off the screen: when the next offset would push a window out, the cascade starts again at the top left,
shifted a little to the right so the windows do not sit exactly on top of each other.
"""
from __future__ import annotations

Rect = tuple[int, int, int, int]


def clamp(rect: Rect, area: Rect) -> Rect:
    x, y, w, h = rect
    ax, ay, aw, ah = area
    w, h = max(1, min(w, aw)), max(1, min(h, ah))
    x = min(max(x, ax), ax + aw - w)
    y = min(max(y, ay), ay + ah - h)
    return int(x), int(y), int(w), int(h)


def cascade(n: int, area: Rect, size: tuple[int, int] | None = None, step: int = 28) -> list[Rect]:
    ax, ay, aw, ah = area
    w, h = size or (int(aw * 0.55), int(ah * 0.6))
    w, h = max(1, min(w, aw)), max(1, min(h, ah))
    out, k, lap = [], 0, 0
    for _ in range(n):
        x, y = ax + k * step + lap * step // 2, ay + k * step
        if x + w > ax + aw or y + h > ay + ah:
            k, lap = 0, lap + 1
            x, y = ax + lap * step // 2, ay
            if x + w > ax + aw:
                lap, x = 0, ax
        out.append(clamp((x, y, w, h), area))
        k += 1
    return out


def tile(n: int, area: Rect, orient: str = "horizontal", least: tuple[int, int] = (0, 0)) -> list[Rect]:
    """Windows convention: 'horizontal' stacks the windows as rows (full width), 'vertical' puts them side by side
    as columns (full height). Leftover pixels go to the last window so the area is filled exactly.
    ``least`` is the smallest useful (width, height): when the rows or columns would be smaller, more of them stand side by side."""
    if n <= 0:
        return []
    ax, ay, aw, ah = area
    across = orient == "vertical"
    long, need = (aw, least[0]) if across else (ah, least[1])
    if n > 1 and need and long // n < need:
        line = max(1, min(n, long // need))                            # how many fit one after the other
        bands = -(-n // line)
        line = -(-n // bands)                                          # evenly: four windows are two and two, not three and one
        out = []
        for b in range(bands):
            m = min(line, n - b * line)
            if across:
                t = ah // bands
                out += tile(m, (ax, ay + b * t, aw, t if b < bands - 1 else ah - t * b), orient)
            else:
                t = aw // bands
                out += tile(m, (ax + b * t, ay, t if b < bands - 1 else aw - t * b, ah), orient)
        return out
    out = []
    if orient == "vertical":
        cw = aw // n
        for i in range(n):
            out.append((ax + i * cw, ay, cw if i < n - 1 else aw - cw * (n - 1), ah))
    else:
        rh = ah // n
        for i in range(n):
            out.append((ax, ay + i * rh, aw, rh if i < n - 1 else ah - rh * (n - 1)))
    return out


def visible_area(window: Rect, screen: tuple[int, int], margin: int = 0) -> Rect:
    """The part of ``window`` that is on the screen (the Workbench may stick out of it), less a margin."""
    x, y, w, h = window
    sw, sh = screen
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(sw, x + w), min(sh, y + h)
    if x1 - x0 < 200 or y1 - y0 < 150:          # window mostly off the screen: use the screen
        x0, y0, x1, y1 = 0, 0, sw, sh
    return x0 + margin, y0 + margin, max(1, x1 - x0 - 2 * margin), max(1, y1 - y0 - 2 * margin)
