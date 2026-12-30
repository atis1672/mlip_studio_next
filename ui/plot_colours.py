"""Charts on the screen in the theme's colours, on paper always black on white.

``screen(fig)`` repaints a finished matplotlib figure for the dark theme (in the light one it changes nothing). Saving goes through
``fig.savefig``, which puts the first colours back for the moment of writing: a picture for a paper does not depend on the theme.
"""
from __future__ import annotations

# the program's chart colours -> the same ones, light enough for a dark ground
BRIGHT = {"#2459d6": "#6D9BFF", "#b45309": "#E8944A", "#c0392b": "#E8776A", "#1e8e5a": "#4CC38A", "#5a6575": "#9AA4B2"}


def tone(colour: str) -> str:
    """A chart colour as text on a card: brighter in the dark theme."""
    from ui import theme
    return BRIGHT.get(str(colour).lower(), colour) if theme.effective() == "dark" else colour


def screen(fig) -> None:
    from ui import theme
    if theme.effective() != "dark":
        return
    from matplotlib import colors as mc
    from matplotlib.collections import Collection
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    from matplotlib.text import Text

    p, back = theme.palette(), []

    def new(c):
        """The colour for the screen, or None to leave it."""
        try:
            r, g, b, a = mc.to_rgba(c)
        except (ValueError, TypeError):
            return None
        if a == 0:
            return None
        k = mc.to_hex((r, g, b)).lower()
        if k in BRIGHT:
            return mc.to_rgba(BRIGHT[k], a)
        if max(r, g, b) < 0.25:
            return mc.to_rgba(p["ink"], a)
        if min(r, g, b) > 0.97:
            return mc.to_rgba(p["surface"], a)
        if max(r, g, b) - min(r, g, b) < 0.06 and min(r, g, b) > 0.7:           # a pale grey grid line
            return mc.to_rgba(p["line"], a)
        return None

    def change(obj, get: str, put: str) -> None:
        old = getattr(obj, get)()
        c = new(old)
        if c is not None:
            back.append((obj, put, old, c))
            getattr(obj, put)(c)

    for o in fig.findobj():
        if isinstance(o, Text):
            change(o, "get_color", "set_color")
        elif isinstance(o, Line2D):
            for n in ("color", "markerfacecolor", "markeredgecolor"):
                change(o, "get_" + n, "set_" + n)
        elif isinstance(o, Patch):
            change(o, "get_facecolor", "set_facecolor")
            change(o, "get_edgecolor", "set_edgecolor")
        elif isinstance(o, Collection) and o.get_array() is None:
            for n in ("facecolor", "edgecolor"):
                old = getattr(o, "get_" + n)()
                now = [new(c) for c in old]
                if any(c is not None for c in now):
                    now = [c if c is not None else q for c, q in zip(now, old)]
                    back.append((o, "set_" + n, old, now))
                    getattr(o, "set_" + n)(now)
    for ax in fig.axes:                                            # the ticks are made again when the size changes: their rule changes too
        for axis in (ax.xaxis, ax.yaxis):
            axis.set_tick_params(which="both", color=p["muted"], labelcolor=p["ink"])
            back.append((axis, "ticks", None, None))

    save = fig.savefig

    def paint(paper: bool) -> None:
        for obj, put, old, now in back:
            if put == "ticks":
                obj.set_tick_params(which="both", color="black" if paper else p["muted"], labelcolor="black" if paper else p["ink"])
            else:
                getattr(obj, put)(old if paper else now)

    def savefig(*a, **k):
        paint(True)
        try:
            return save(*a, **k)
        finally:
            paint(False)

    fig.savefig = savefig
