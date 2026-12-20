"""Small shared widgets of the redesigned windows: tooltip, line icons drawn on a canvas, soft cards.

The icons are drawn with canvas lines and circles (no image files), so they follow the theme colours and stay
sharp at any scaling.
"""
from __future__ import annotations

import tkinter as tk


class Tooltip:
    """Text shown under a widget while the mouse rests on it. ``text`` may be a string or a function."""

    def __init__(self, widget, text, delay: int = 450) -> None:
        self.widget, self.text, self.delay = widget, text, delay
        self.tip: tk.Toplevel | None = None
        self._job = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def current_text(self) -> str:
        try:
            return str(self.text() if callable(self.text) else self.text)
        except Exception:
            return ""

    def _schedule(self, _e=None) -> None:
        self._cancel()
        self._job = self.widget.after(self.delay, self.show)

    def _cancel(self) -> None:
        if self._job is not None:
            try:
                self.widget.after_cancel(self._job)
            except Exception:
                pass
            self._job = None

    def show(self) -> None:
        text = self.current_text()
        if not text or self.tip is not None:
            return
        try:
            x = self.widget.winfo_rootx() + 12
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
            self.tip = tw = tk.Toplevel(self.widget)
            tw.wm_overrideredirect(True)
            tw.wm_geometry(f"+{x}+{y}")
            tk.Label(tw, text=text, justify="left", bg="#FFFBE6", fg="#1B2430", relief="solid", borderwidth=1,
                     padx=6, pady=3, wraplength=520).pack()
        except tk.TclError:
            self.tip = None

    def _hide(self, _e=None) -> None:
        self._cancel()
        if self.tip is not None:
            try:
                self.tip.destroy()
            except tk.TclError:
                pass
            self.tip = None


def draw_icon(canvas: tk.Canvas, kind: str, color: str, size: int = 44) -> None:
    """Line icons of the start screen and the recent-work rows.

    kind: lattice (example crystal), structure (atoms and bonds), cycle (improve with DFT), flow (path to a paper),
    folder, loop (small cycle)."""
    c, s = canvas, size
    w = max(1, round(s / 22))

    def atom(x, y, r):
        c.create_oval(x - r, y - r, x + r, y + r, outline=color, width=w, fill=canvas.cget("bg"))

    if kind == "lattice":
        a, o = s * 0.22, s * 0.16           # front square corner, depth offset
        f = [(a, a + o), (s - a - o, a + o), (s - a - o, s - a), (a, s - a)]
        b = [(x + o, y - o) for x, y in f]
        for p, q in zip(f, f[1:] + f[:1]):
            c.create_line(*p, *q, fill=color, width=w)
        for p, q in zip(b, b[1:] + b[:1]):
            c.create_line(*p, *q, fill=color, width=w, dash=(2, 2))
        for p, q in zip(f, b):
            c.create_line(*p, *q, fill=color, width=w)
        for x, y in f + b:
            atom(x, y, s * 0.06)
        atom((f[0][0] + f[2][0]) / 2 + o / 2, (f[0][1] + f[2][1]) / 2 - o / 2, s * 0.08)
    elif kind == "structure":
        pts = [(s * 0.25, s * 0.30), (s * 0.55, s * 0.20), (s * 0.78, s * 0.42), (s * 0.62, s * 0.74), (s * 0.30, s * 0.70), (s * 0.48, s * 0.47)]
        for i, j in ((0, 1), (1, 2), (2, 3), (3, 4), (4, 0), (5, 0), (5, 2), (5, 3)):
            c.create_line(*pts[i], *pts[j], fill=color, width=w)
        for k, (x, y) in enumerate(pts):
            atom(x, y, s * (0.09 if k == 5 else 0.065))
    elif kind in ("cycle", "loop"):
        m, r = s / 2, s * (0.30 if kind == "cycle" else 0.32)
        c.create_arc(m - r, m - r, m + r, m + r, start=20, extent=150, style="arc", outline=color, width=w + 1)
        c.create_arc(m - r, m - r, m + r, m + r, start=200, extent=150, style="arc", outline=color, width=w + 1)
        h = s * 0.09
        # arrow heads at the end of each arc (170° and 350°)
        x1, y1 = m - r * 0.98, m - r * 0.17
        c.create_polygon(x1 - h, y1 - h * 0.2, x1 + h, y1 - h * 0.2, x1, y1 + h, fill=color, outline=color)
        x2, y2 = m + r * 0.98, m + r * 0.17
        c.create_polygon(x2 - h, y2 + h * 0.2, x2 + h, y2 + h * 0.2, x2, y2 - h, fill=color, outline=color)
    elif kind == "flow":
        bw, bh = s * 0.26, s * 0.18
        boxes = [(s * 0.12, s * 0.16), (s * 0.58, s * 0.16), (s * 0.35, s * 0.62)]
        for x, y in boxes:
            c.create_rectangle(x, y, x + bw, y + bh, outline=color, width=w)
        c.create_line(boxes[0][0] + bw, boxes[0][1] + bh / 2, boxes[1][0], boxes[1][1] + bh / 2, fill=color, width=w, arrow="last")
        c.create_line(boxes[1][0] + bw / 2, boxes[1][1] + bh, boxes[1][0] + bw / 2, s * 0.50, boxes[2][0] + bw, s * 0.50,
                      boxes[2][0] + bw, boxes[2][1], fill=color, width=w, arrow="last")
    elif kind == "folder":
        c.create_polygon(s * 0.12, s * 0.30, s * 0.40, s * 0.30, s * 0.48, s * 0.40, s * 0.88, s * 0.40, s * 0.88, s * 0.78,
                         s * 0.12, s * 0.78, outline=color, fill="", width=w)


def icon(parent, kind: str, color: str, bg: str, size: int = 44) -> tk.Canvas:
    cv = tk.Canvas(parent, width=size, height=size, bg=bg, highlightthickness=0, bd=0)
    draw_icon(cv, kind, color, size)
    return cv


def soft_card(parent, pal: dict, tint: str | None = None, pad: int = 10):
    """A card with a 1-px border and a thin shadow line under it (the "card depth" of the sketches).
    Returns (shadow_frame, card_frame); pack/grid the first, put children in the second."""
    bg = pal[f"{tint}_bg"] if tint else pal["surface"]
    line = pal[f"{tint}_line"] if tint else pal["line"]
    shadow = tk.Frame(parent, bg=pal["shadow"])
    card = tk.Frame(shadow, bg=bg, highlightbackground=line, highlightthickness=1, padx=pad, pady=pad)
    card.pack(fill="both", expand=True, padx=(0, 2), pady=(0, 2))
    return shadow, card


def bind_all(widget, sequence: str, callback) -> None:
    """Bind on a widget and all its children (a click anywhere on a card)."""
    widget.bind(sequence, callback, add="+")
    for ch in widget.winfo_children():
        bind_all(ch, sequence, callback)


class FlowFrame(tk.Frame):
    """A row of buttons that wraps onto the next line when the frame is too narrow, so no button is ever cut off.
    Add children with ``add(widget, gap=...)``; they are laid out left to right in the order added."""

    def __init__(self, master, gap: int = 3, **kw) -> None:
        super().__init__(master, **kw)
        self.gap = gap
        self.items: list[tuple[tk.Widget, int]] = []
        self._width = 0
        self.bind("<Configure>", self._on_configure, add="+")

    def add(self, widget, gap: int | None = None):
        self.items.append((widget, self.gap if gap is None else gap))
        self.relayout()
        return widget

    def _on_configure(self, event) -> None:
        if event.width != self._width:
            self._width = event.width
            self.relayout(event.width)

    def rows(self) -> int:
        return len({int(w.place_info().get("y", 0)) for w, _g in self.items if w.place_info()})

    def relayout(self, width: int | None = None) -> None:
        width = width or self.winfo_width()
        if width <= 1:                       # not mapped yet: one row (the next <Configure> lays it out for real)
            width = 10 ** 6
        x = y = row_h = 0
        for w, gap in self.items:
            rw, rh = w.winfo_reqwidth(), w.winfo_reqheight()
            if x and x + rw > width:
                x, y, row_h = 0, y + row_h + 3, 0
            w.place(x=x, y=y)
            x += rw + gap
            row_h = max(row_h, rh)
        total = y + row_h
        if int(self.cget("height") or 0) != total:
            self.configure(height=total)
