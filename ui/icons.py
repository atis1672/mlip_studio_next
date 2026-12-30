"""The program's own icons, drawn here: one family of thin lines on a 24 x 24 grid (stage 75).

Every icon is drawn large and made small with Pillow, so its lines are smooth at any scaling of the screen, in the colour of the
theme in use. ``put(button, "play")`` gives a button its picture and keeps it right when the theme or the text size changes.
"""
from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk

WIDTH = 1.7                                                   # of a line, on the 24 grid


class _Pen:
    def __init__(self, px: int, width: float = WIDTH) -> None:
        from PIL import Image, ImageDraw
        self.k = 8 * px / 24.0
        self.big = Image.new("L", (8 * px, 8 * px), 0)
        self.d = ImageDraw.Draw(self.big)
        self.w = max(1, round(width * self.k))
        self.r = self.w / 2

    def line(self, *p, close: bool = False):
        p = [(x * self.k, y * self.k) for x, y in p] + ([(p[0][0] * self.k, p[0][1] * self.k)] if close else [])
        self.d.line(p, fill=255, width=self.w, joint="curve")
        for x, y in p:
            self.d.ellipse((x - self.r, y - self.r, x + self.r, y + self.r), fill=255)

    def ring(self, x, y, rad, fill: bool = False):
        k, r = self.k, self.r
        self.d.ellipse(((x - rad) * k - r, (y - rad) * k - r, (x + rad) * k + r, (y + rad) * k + r), outline=255, width=self.w, fill=255 if fill else None)

    def dot(self, x, y, rad=1.2):
        k = self.k
        self.d.ellipse(((x - rad) * k, (y - rad) * k, (x + rad) * k, (y + rad) * k), fill=255)

    def arc(self, x, y, rad, a0, a1, ry: float | None = None):
        """Angles in degrees, 0 to the right, growing clockwise as on the screen."""
        n = max(6, int(abs(a1 - a0) / 6))
        self.line(*[(x + rad * math.cos(math.radians(a0 + (a1 - a0) * i / n)), y + (ry or rad) * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
                    for i in range(n + 1)])

    def box(self, x1, y1, x2, y2, rad=2.0, fill: bool = False):
        k, r = self.k, self.r
        self.d.rounded_rectangle((x1 * k - r, y1 * k - r, x2 * k + r, y2 * k + r), radius=rad * k + r, outline=255, width=self.w, fill=255 if fill else None)

    def hole(self, x1, y1, x2, y2):
        k = self.k
        self.d.rectangle((x1 * k, y1 * k, x2 * k, y2 * k), fill=0)


def _undo(p, m=lambda x: x):
    p.line((m(8.5), 5), (m(4.5), 9), (m(8.5), 13))
    p.line((m(4.5), 9), (m(14.5), 9))
    p.line(*[(m(14.5 + 5 * math.sin(math.pi * i / 24)), 14 - 5 * math.cos(math.pi * i / 24)) for i in range(25)])
    p.line((m(14.5), 19), (m(9), 19))


def _cut(p):
    for y in (6.5, 17.5):
        p.ring(6.5, y, 2.7)
    p.line((8.9, 8.6), (20, 18.5))
    p.line((8.9, 15.4), (20, 5.5))


def _copy(p):
    p.box(9, 9, 20, 20)
    p.line((5.4, 15.2), (4.4, 14.8), (4, 13.8), (4, 5.8), (4.5, 4.5), (5.8, 4), (13.8, 4), (14.8, 4.4), (15.2, 5.4))


def _paste(p):
    p.box(5, 4.8, 19, 20.5)
    p.hole(8.4, 3, 15.6, 7)
    p.box(9, 3, 15, 6.6, 1.2)
    p.line((8.8, 12), (15.2, 12))
    p.line((8.8, 16), (13.2, 16))


def _page(p):
    p.line((13.5, 3.5), (6.5, 3.5), (5.3, 4), (5, 5), (5, 19), (5.4, 20.2), (6.5, 20.5), (17.5, 20.5), (18.6, 20.2), (19, 19), (19, 9), (13.5, 3.5))
    p.line((13.5, 3.5), (13.5, 9), (19, 9))


def _folder(p):
    p.line((3.5, 17.8), (3.5, 6), (4.6, 5), (9, 5), (11.3, 7.5), (19.4, 7.5), (20.5, 8.6), (20.5, 17.8), (19.4, 19), (4.6, 19), close=True)


def _folder_open(p):
    p.line((5.2, 19), (3.5, 17.6), (3.5, 6), (4.6, 5), (8.8, 5), (11, 7.4), (17.6, 7.4), (18.8, 8.6), (18.8, 10.6))
    p.line((5.2, 19), (8, 10.8), (21.4, 10.8), (18.4, 19), close=True)


def _folder_plus(p):
    p.line((12.5, 19), (4.6, 19), (3.5, 17.8), (3.5, 6), (4.6, 5), (9, 5), (11.3, 7.5), (19.4, 7.5), (20.5, 8.6), (20.5, 11.8))
    p.line((18, 15), (18, 21))
    p.line((15, 18), (21, 18))


def _molecule(p):
    """Atoms and bonds: a structure."""
    p.line((8.3, 9.4), (14.6, 6.8))
    p.line((7.4, 11.6), (10.6, 16.2))
    p.line((17.1, 8.8), (13.9, 16))
    p.ring(6, 10, 2.3)
    p.ring(17.6, 6, 2.6)
    p.ring(12.2, 18.6, 2.6)


def _save(p):
    p.line((4, 5), (5, 4), (16, 4), (20, 8), (20, 19), (19, 20), (5, 20), (4, 19), close=True)
    p.line((8, 4), (8, 8.6), (14.5, 8.6), (14.5, 4))
    p.line((7.5, 20), (7.5, 13.5), (16.5, 13.5), (16.5, 20))


def _sliders(p):
    for y, x in ((6, 15), (12, 8), (18, 13.5)):
        p.line((4, y), (x - 2.1, y))
        p.line((x + 2.1, y), (20, y))
        p.ring(x, y, 2.1)


def _play(p):
    p.line((7.5, 4.8), (19, 12), (7.5, 19.2), close=True)


def _queue(p):
    for y in (6, 12, 18):
        p.line((4, y), (12.5 if y > 6 else 20, y))
    p.line((16, 11), (21, 14.6), (16, 18.2), close=True)


def _rotate(p):
    p.arc(12, 12, 7.6, -50, 230)
    p.line((17.4, 2.6), (17, 6.4), (13.2, 6.2))


def _fit(p):
    for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        q = lambda x, y: (12 + sx * (x - 12), 12 + sy * (y - 12))
        p.line(q(4, 9), q(4, 5.2), q(5.2, 4), q(9, 4))
    p.ring(12, 12, 2.4)


def _eye(p):
    p.line(*[(12 + 9 * math.cos(a), 12 - 6 * math.sin(a) ** 1) for a in [math.pi * i / 24 for i in range(25)]])
    p.line(*[(12 + 9 * math.cos(a), 12 + 6 * math.sin(a) ** 1) for a in [math.pi * i / 24 for i in range(25)]])
    p.ring(12, 12, 2.5)


def _pencil(p):
    p.line((4.5, 19.5), (5.4, 15.2), (16, 4.6), (17.4, 4.6), (19.4, 6.6), (19.4, 8), (8.8, 18.6), close=True)
    p.line((14, 6.8), (17.2, 10))


def _trash(p):
    p.line((4.5, 7), (19.5, 7))
    p.line((9, 7), (9.6, 4), (14.4, 4), (15, 7))
    p.line((6.4, 7), (7.4, 20), (16.6, 20), (17.6, 7))
    p.line((10.3, 11), (10.5, 16.4))
    p.line((13.7, 11), (13.5, 16.4))


def _search(p):
    p.ring(10.5, 10.5, 6)
    p.line((15.2, 15.2), (20, 20))


def _mic(p):
    p.box(9.2, 3.5, 14.8, 13, 2.8)
    p.arc(12, 11, 6.6, 0, 180)
    p.line((12, 17.6), (12, 20.8))


def _gear(p):
    pts = []
    for i in range(8):
        a = math.pi * i / 4
        for da, r in ((-0.27, 6.4), (-0.17, 8.9), (0.17, 8.9), (0.27, 6.4)):
            pts.append((12 + r * math.sin(a + da), 12 - r * math.cos(a + da)))
    p.line(*pts, close=True)
    p.ring(12, 12, 2.7)


def _chart(p):
    p.line((4, 4), (4, 20), (20, 20))
    p.line((7.5, 15.5), (11, 10.5), (14, 13), (19, 6.5))


def _table(p):
    p.box(4, 5, 20, 19)
    p.line((4, 9.8), (20, 9.8))
    p.line((4, 14.4), (20, 14.4))
    p.line((10, 9.8), (10, 19))


def _cube(p):
    p.line((12, 3.2), (19.6, 7.5), (19.6, 16.5), (12, 20.8), (4.4, 16.5), (4.4, 7.5), close=True)
    p.line((4.4, 7.5), (12, 11.8), (19.6, 7.5))
    p.line((12, 11.8), (12, 20.8))


def _help(p):
    p.ring(12, 12, 8.4)
    p.line(*[(12 + 2.6 * math.cos(a), 9.6 + 2.6 * math.sin(a)) for a in [math.radians(190 + 220 * i / 14) for i in range(15)]], (12.1, 13), (12, 13.8))
    p.dot(12, 16.9, 1.2)


def _info(p):
    p.ring(12, 12, 8.4)
    p.line((12, 11.4), (12, 16.4))
    p.dot(12, 7.8, 1.2)


def _bulb(p):
    p.line(*[(12 + 6 * math.cos(math.radians(a)), 9.6 + 6 * math.sin(math.radians(a))) for a in range(125, 416, 10)], (14.6, 17), (9.4, 17), close=True)
    p.line((10.2, 20.4), (13.8, 20.4))


def _warn(p):
    p.line((12, 4), (20.6, 19.2), (3.4, 19.2), close=True)
    p.line((12, 9.8), (12, 13.8))
    p.dot(12, 16.6, 1.1)


def _image(p):
    p.box(4, 5, 20, 19)
    p.ring(9, 9.8, 1.4)
    p.line((4.6, 17.2), (9.6, 13), (12.2, 15.4), (15.6, 11.6), (19.6, 15.8))


def _axes(p):
    p.line((8, 16), (8, 4))
    p.line((5.6, 6.4), (8, 4), (10.4, 6.4))
    p.line((8, 16), (20, 16))
    p.line((17.6, 13.6), (20, 16), (17.6, 18.4))
    p.line((8, 16), (3.8, 20.2))


def _tab_arrow(p, up: bool = False):
    p.line((6, 14.8 if up else 9.4), (12, 9 if up else 15.2), (18, 14.8 if up else 9.4))


def _out(p):
    p.line((11, 5), (6, 5), (5, 6), (5, 18), (6, 19), (18, 19), (19, 18), (19, 13))
    p.line((14.4, 4.4), (19.6, 4.4), (19.6, 9.6))
    p.line((19.4, 4.6), (11.6, 12.4))


def _load(p, up: bool = False):
    p.line((4.5, 15.5), (4.5, 18.6), (5.6, 19.8), (18.4, 19.8), (19.5, 18.6), (19.5, 15.5))
    p.line((12, 4), (12, 14.6))
    p.line(*(((7.8, 8.2), (12, 4), (16.2, 8.2)) if up else ((7.8, 10.6), (12, 14.8), (16.2, 10.6))))


def _loop(p):
    """Learning in rounds."""
    p.arc(12, 12, 7.6, 200, 340)
    p.arc(12, 12, 7.6, 20, 160)
    p.line((20.6, 5.2), (19.4, 9.6), (15.2, 8.4))
    p.line((3.4, 18.8), (4.6, 14.4), (8.8, 15.6))


def _drop(p):
    p.line((12, 3.8), *[(12 + 6 * math.cos(math.radians(a)), 14.2 + 6 * math.sin(math.radians(a))) for a in range(-28, 209, 9)], close=True)


def _grow(p, small: bool = False):
    for s in (1, -1):
        q = lambda x, y: (12 + s * (x - 12), 12 + s * (y - 12))
        if small:
            p.line(q(13.8, 5), q(13.8, 10.2), q(19, 10.2))
            p.line(q(13.8, 10.2), q(19.6, 4.4))
        else:
            p.line(q(14, 4.4), q(19.6, 4.4), q(19.6, 10))
            p.line(q(19.6, 4.4), q(13.6, 10.4))


DRAW = {
    "undo": _undo, "redo": lambda p: _undo(p, lambda x: 24 - x), "cut": _cut, "copy": _copy, "paste": _paste,
    "page": _page, "folder": _folder, "open": _folder_open, "new": _folder_plus, "structure": _molecule, "save": _save,
    "setup": _sliders, "play": _play, "stop": lambda p: p.box(6.4, 6.4, 17.6, 17.6, 1.6), "queue": _queue, "mic": _mic,
    "first": lambda p: (p.line((17, 5.5), (10.5, 12), (17, 18.5)), p.line((6.6, 5.5), (6.6, 18.5))),
    "last": lambda p: (p.line((7, 5.5), (13.5, 12), (7, 18.5)), p.line((17.4, 5.5), (17.4, 18.5))),
    "pause": lambda p: (p.line((8.6, 5.4), (8.6, 18.6)), p.line((15.4, 5.4), (15.4, 18.6))),
    "previous": lambda p: p.line((15, 5.5), (8.5, 12), (15, 18.5)), "next": lambda p: p.line((9, 5.5), (15.5, 12), (9, 18.5)),
    "rotate": _rotate, "fit": _fit, "eye": _eye, "edit": _pencil, "delete": _trash, "search": _search, "gear": _gear,
    "chart": _chart, "table": _table, "cube": _cube, "help": _help, "info": _info, "bulb": _bulb, "warning": _warn, "image": _image,
    "axes": _axes, "down": _tab_arrow, "up": lambda p: _tab_arrow(p, True), "out": _out, "load": _load, "export": lambda p: _load(p, True),
    "learning": _loop, "water": _drop, "grow": _grow, "shrink": lambda p: _grow(p, True),
    "close": lambda p: (p.line((6.2, 6.2), (17.8, 17.8)), p.line((17.8, 6.2), (6.2, 17.8))),
    "plus": lambda p: (p.line((12, 5), (12, 19)), p.line((5, 12), (19, 12))),
    "minus": lambda p: p.line((5, 12), (19, 12)), "check": lambda p: p.line((4.8, 12.6), (9.8, 17.6), (19.4, 7)),
    "more": lambda p: [p.dot(x, 12, 1.5) for x in (5.5, 12, 18.5)],
}


def draw(name: str, size: int, colour: str, edge: int = 0, width: float = WIDTH):
    """One icon as a Pillow picture of ``size`` pixels with ``edge`` empty pixels around it. None without Pillow."""
    try:
        from PIL import Image
    except ImportError:                                        # pragma: no cover - comes with matplotlib
        return None
    p = _Pen(size, width)
    DRAW[name](p)
    img = Image.new("RGBA", (size, size), colour)
    img.putalpha(p.big.resize((size, size), Image.LANCZOS))
    if not edge:
        return img
    out = Image.new("RGBA", (size + 2 * edge, size + 2 * edge), (0, 0, 0, 0))
    out.paste(img, (edge, edge))
    return out


def mix(a: str, b: str, f: float) -> str:
    """Colour a with the share f of colour b."""
    x, y = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (a, b))
    return "#" + "".join(f"{round(p + (q - p) * f):02x}" for p, q in zip(x, y))


def scale(w) -> float:
    """1.0 at 96 dpi (Windows at 100 %), 1.25 at 125 %."""
    try:
        return max(1.0, float(w.tk.call("tk", "scaling")) / 1.3333)
    except (tk.TclError, ValueError):
        return 1.0


def size_of(w, base: int = 16) -> int:
    """The pixels of an icon beside text: it grows with the scaling of the screen and with the text size."""
    from ui import textsize
    return max(14, round((base + 1.5 * textsize.step()) * scale(w)))


def photo(w, name: str, colour: str, size: int = 0, edge: int = 0):
    """The icon as a Tk picture; made once per colour and size and kept with the program. None without Pillow."""
    root = w._root()
    store = root.__dict__.setdefault("_mlip_icons", {})
    key = (name, colour, size or size_of(w), edge)
    if key not in store:
        img = draw(name, key[2], colour, edge)
        if img is None:
            return None
        from PIL import ImageTk
        store[key] = ImageTk.PhotoImage(img, master=root)
    return store[key]


def row(tree, name: str, role: str = "muted", base: int = 14) -> dict:
    """The icon in front of a row of a tree, for its ``insert`` and ``item``."""
    from ui import theme
    pic = photo(tree, name, theme.palette()[role], size_of(tree, base))
    return {"image": pic} if pic is not None else {}


# ------------------------------------------------------------------------------------------------ on a button
_ON_COLOUR = ("Accent.TButton", "Run.TButton")                 # white text on a coloured ground


def _paint(b) -> None:
    from ui import theme
    name, role, base = b._icon
    p = theme.palette()
    size = size_of(b, base)
    off = mix(p["ink"], p["bg"], 0.68)
    if isinstance(b, ttk.Widget):
        on = "#FFFFFF" if str(b.cget("style")).replace("OnCard.", "") in _ON_COLOUR else p[role]
        a, d = photo(b, name, on, size), photo(b, name, off, size)
        if a is not None:
            b.configure(image=(a, "disabled", d), compound="left" if str(b.cget("text")) and not getattr(b, "_folded", False) else "image")
    else:
        a = photo(b, name, p[role], size)
        if a is not None:
            b.configure(image=a, compound="left" if str(b.cget("text")) else "none")


def put(b, name: str, role: str = "ink", base: int = 16):
    """Give a button (or a label) an icon beside its text; with no text it is the icon alone. ``role``: a palette colour."""
    new = not getattr(b, "_icon_follows", False)
    if getattr(b, "_icon", None) == (name, role, base):
        return b
    b._icon = (name, role, base)
    try:
        _paint(b)
        if new:
            b._icon_follows = True
            b.bind("<<ThemeChanged>>", lambda _e: b.after_idle(_again, b), add="+")
            b.bind("<<TextSize>>", lambda _e: b.after_idle(_again, b), add="+")
    except tk.TclError:
        pass
    return b


# What a button does -> its icon, by its English text, so the same act has the same picture in every window. OK, Cancel and Close
# have none.
BY_TEXT = {
    "play": ("Run", "Calculate", "Calculate and save", "Compare", "Compare and write the report", "Run Analysis"),
    "stop": ("Stop",),
    "queue": ("Add to queue", "Queue the selected structures", "Queue for several models", "Queue with several models", "Run the queue"),
    "folder": ("Open folder", "Open step folder"),
    "open": ("Choose file", "Choose", "Browse", "Choose results.json", "Add files"),
    "page": ("Open report", "Open the report", "Open licence text"),
    "chart": ("Open the plot",),
    "table": ("Save CSV", "Save table as CSV", "Model catalogue"),
    "image": ("Save plot (PNG/SVG/PDF)",),
    "save": ("Save", "Save and load", "Save as a set", "Save key", "Save (CSV, plot, report)", "Save report (MD + CSV)", "Save Note to Project"),
    "load": ("Download structures", "Download selected", "Download all not ready", "Download model", "Download and load", "Download only"),
    "search": ("Search", "Find matches", "Find", "Find sites"),
    "plus": ("Add", "Add row", "Add atom", "Add and select"),
    "delete": ("Remove selected", "Delete set", "Remove key"),
    "copy": ("Copy the text", "Copy matrix", "Copy Context"),
    "paste": ("Paste from clipboard",),
    "setup": ("Settings", "Calculation setup"),
    "structure": ("Load structure into the 3D view",),
    "learning": ("Send MD frames to Active Learning",),
    "eye": ("Live view",),
    "export": ("Add to paper package",),
}


def fold(b, on: bool) -> None:
    """Show a button by its icon alone (its text stays its name: the tooltip and the language switch use it), or with its word."""
    if getattr(b, "_folded", False) != bool(on):
        b._folded = bool(on)
        b.configure(compound="image" if on or not str(b.cget("text")) else "left")


def clear(b) -> None:
    """The button (or label) without its icon."""
    b._icon = None
    b.configure(image="")


def by_text(b) -> None:
    """The icon of an ordinary button, found by its text in either language."""
    if getattr(b, "_icon", None) is not None or getattr(b, "_no_icon", False):
        return
    from ui import tips
    text = tips._bare(str(b.cget("text")))
    if not text:
        return
    known = {text, *tips._index().get(text, ())}
    for name, texts in BY_TEXT.items():
        if known.intersection(texts):
            put(b, name)
            return


def _again(b) -> None:
    try:
        if b.winfo_exists() and b._icon:
            _paint(b)
    except (tk.TclError, KeyError):
        pass
