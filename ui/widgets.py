"""Small shared widgets of the redesigned windows: tooltip, line icons drawn on a canvas, soft cards.

The icons are drawn with canvas lines and circles (no image files), so they follow the theme colours and stay
sharp at any scaling.
"""
from __future__ import annotations

import sys
import tkinter as tk
from tkinter import ttk
from ui.textsize import fnt


class Tooltip:
    """Text shown under a widget while the mouse rests on it. ``text`` may be a string or a function."""

    _now: "Tooltip | None" = None      # the one waiting or shown: a box and the button in it both hear the mouse, the inner one wins

    def __init__(self, widget, text, delay: int = 450) -> None:
        self.widget, self.text, self.delay = widget, text, delay
        widget._tooltip = self                                      # one explanation for a widget (ui/tips.py)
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
        if Tooltip._now is not None and Tooltip._now is not self:
            Tooltip._now._hide()
        Tooltip._now = self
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
            from ui import theme
            p, w = theme.palette(), self.widget                 # the theme in use now, both colours from it
            self.tip = tw = theme.keep(tk.Toplevel(w))           # keep: the recolouring of new windows leaves the pair alone
            tw.wm_overrideredirect(True)
            tw.wm_geometry("+-3000+-3000")
            tw.configure(bg=p["tip_line"])
            x0, y0 = w.winfo_vrootx(), w.winfo_vrooty()
            x1, y1 = x0 + max(w.winfo_vrootwidth(), w.winfo_screenwidth()), y0 + max(w.winfo_vrootheight(), w.winfo_screenheight())
            lab = theme.keep(tk.Label(tw, text=text, justify="left", bg=p["tip_bg"], fg=p["tip_ink"], bd=0, padx=7, pady=4,
                                      wraplength=min(440, x1 - x0 - 30)))
            lab.pack(padx=1, pady=1)
            tw.update_idletasks()
            tip_w, tip_h = tw.winfo_reqwidth(), tw.winfo_reqheight()
            x, y = w.winfo_rootx() + 12, w.winfo_rooty() + w.winfo_height() + 4
            if y + tip_h > y1 - 4:                               # no room under the widget: over it
                y = w.winfo_rooty() - tip_h - 4
            tw.wm_geometry(f"+{max(x0 + 2, min(x, x1 - tip_w - 4))}+{max(y0 + 2, min(y, y1 - tip_h - 4))}")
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


def auto_hide(bar: ttk.Scrollbar) -> ttk.Scrollbar:
    """A gridded scrollbar that goes away while there is nothing to scroll."""
    plain = bar.set

    def put(lo, hi):
        plain(lo, hi)
        there = bar.winfo_manager() == "grid"
        if float(lo) <= 0 and float(hi) >= 1:
            if there:
                bar.grid_remove()
        elif not there:
            bar.grid()
    bar.set = put
    return bar


class ScrolledText(tk.Text):
    """tkinter's ScrolledText with the program's own scrollbar: ``frame`` holds both, and packing or gridding the text places it."""

    def __init__(self, master=None, **kw) -> None:
        self.frame = ttk.Frame(master)
        self.vbar = ttk.Scrollbar(self.frame, orient="vertical")
        self.vbar.pack(side="right", fill="y")
        super().__init__(self.frame, yscrollcommand=self.vbar.set, **kw)
        self.pack(side="left", fill="both", expand=True)
        self.vbar.configure(command=self.yview)
        for m in (vars(tk.Pack).keys() | vars(tk.Grid).keys() | vars(tk.Place).keys()) - vars(tk.Text).keys():
            if m[0] != "_" and m not in ("config", "configure"):
                setattr(self, m, getattr(self.frame, m))

    def __str__(self) -> str:
        return str(self.frame)


def icon_button(master, icon: str, command, tip=None, text: str = "", role: str = "ink", style: str = "Tool.TButton", **kw) -> ttk.Button:
    """A button with one of the program's icons (ui/icons.py), alone or beside its text. ``tip``: a text or a function."""
    from ui import icons
    b = icons.put(ttk.Button(master, text=text, style=style, command=command, **kw), icon, role)
    if tip:
        Tooltip(b, tip)
    return b


def draw_icon(canvas: tk.Canvas, kind: str, color: str, size: int = 44) -> None:
    """Line icons of the start screen and the recent-work rows.

    kind: lattice (example crystal), structure (atoms and bonds), cycle (improve with DFT), flow (path to a paper), atom (Particle Lab),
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
    elif kind == "atom":                    # nucleus and three orbits (Particle Lab)
        import math
        m = s / 2
        for k in range(3):
            f0 = math.pi * k / 3
            pts = []
            for i in range(37):
                a = 2 * math.pi * i / 36
                x, y = s * 0.40 * math.cos(a), s * 0.15 * math.sin(a)
                pts += [m + x * math.cos(f0) - y * math.sin(f0), m + x * math.sin(f0) + y * math.cos(f0)]
            c.create_line(*pts, fill=color, width=w, smooth=True)
        c.create_oval(m - s * 0.07, m - s * 0.07, m + s * 0.07, m + s * 0.07, fill=color, outline=color)
    elif kind == "folder":
        c.create_polygon(s * 0.12, s * 0.30, s * 0.40, s * 0.30, s * 0.48, s * 0.40, s * 0.88, s * 0.40, s * 0.88, s * 0.78,
                         s * 0.12, s * 0.78, outline=color, fill="", width=w)


def icon(parent, kind: str, color: str, bg: str, size: int = 44) -> tk.Canvas:
    cv = tk.Canvas(parent, width=size, height=size, bg=bg, highlightthickness=0, bd=0)
    draw_icon(cv, kind, color, size)
    return cv


def soft_card(parent, pal: dict, tint: str | None = None, pad: int = 10):
    """A flat card with a 1-px border. Returns (outer_frame, card_frame); pack/grid the first, put children in the second."""
    bg = pal[f"{tint}_bg"] if tint else pal["surface"]
    line = pal[f"{tint}_line"] if tint else pal["line"]
    shadow = tk.Frame(parent, bg=pal["shadow"])
    card = tk.Frame(shadow, bg=bg, highlightbackground=line, highlightthickness=1, padx=pad, pady=pad)
    card.pack(fill="both", expand=True)
    return shadow, card


def bind_all(widget, sequence: str, callback) -> None:
    """Bind on a widget and all its children (a click anywhere on a card)."""
    widget.bind(sequence, callback, add="+")
    for ch in widget.winfo_children():
        bind_all(ch, sequence, callback)


def _need(w) -> int:
    """The width a widget of a row asks for now (``_flow_need``: a group that knows it before Tk has laid it out)."""
    if getattr(w, "_flow_fill", False):
        return 0
    need = getattr(w, "_flow_need", None)
    return need() if need is not None else w.winfo_reqwidth()


class FlowFrame(tk.Frame):
    """A row of buttons that wraps onto the next line when the frame is too narrow, so no button is ever cut off.
    Add children with ``add(widget, gap=...)``; they are laid out left to right in the order added."""

    def __init__(self, master, gap: int = 3, **kw) -> None:
        if "bg" not in kw and "background" not in kw:   # Tk's grey default would show around the buttons
            try:
                kw["bg"] = ttk.Style(master).lookup("TFrame", "background") or None
            except tk.TclError:
                pass
            if not kw.get("bg"):
                kw.pop("bg", None)
        super().__init__(master, **kw)
        self.gap = gap
        self.items: list[tuple[tk.Widget, int]] = []
        self._width = 0
        self.bind("<Configure>", self._on_configure, add="+")

    def add(self, widget, gap: int | None = None, middle: bool = True, push: bool = False, fill: bool = False, at: int | None = None):
        """``middle``: a low widget stands halfway up its row (all in a row are as high as the highest). ``push``: this and what
        follows go to the right end of the row. ``fill``: it asks for no room and gets what is left. ``at``: its place in the row."""
        self.items.insert(len(self.items) if at is None else at, (widget, self.gap if gap is None else gap))
        widget._flow_middle, widget._flow_push, widget._flow_fill = middle, push, fill
        # a child whose text changes (language switch) changes size: lay the row out again
        widget.bind("<Configure>", lambda _e: self.after_idle(self._relayout_if_needed), add="+")
        self.relayout()
        return widget

    def one_row(self, folds, room=None) -> None:
        """Keep one row on a narrow window: the ``folds`` give up their words one after another (a button keeps its icon; an object with
        ``fold(on)`` folds itself). ``room``: what the filling widget should at least get."""
        self._folds, self._room = tuple(folds), room or (lambda: 0)
        self.relayout()

    def _fit_row(self, width: int) -> None:
        from ui import icons

        def show(w, folded: bool) -> None:
            w.fold(folded) if hasattr(w, "fold") else icons.fold(w, folded)

        here = {str(w) for w, _g in self.items}
        folds = [w for w in self._folds if hasattr(w, "fold") or str(w) in here]
        for w in folds:                                       # first all of them with their words
            show(w, False)
        over = sum(_need(w) + g for w, g in self.items) + self._room() - width
        for w in folds:
            if over <= 0:
                break
            before = _need(getattr(w, "_flow_item", w))
            show(w, True)
            over -= before - _need(getattr(w, "_flow_item", w))
        for w in folds:                                       # a word that is shown only at times (Stop): the row was measured with it
            shows = getattr(w, "_flow_shows", None)
            if shows is not None and not shows():
                show(w, True)

    def add_line(self, gap: int = 8) -> tk.Frame:
        """A thin upright line between two groups; it is not shown where a row begins or ends with it."""
        box = tk.Frame(self, bg=self.cget("bg"), width=1)
        box._flow_line = True
        line = tk.Frame(box, width=1, height=14)
        line.pack(fill="y", expand=True, pady=5)

        def tint(_e=None):
            from ui import theme
            p = theme.palette()
            box.configure(bg=p["bg"])
            line.configure(bg=p["line"])
        box._theme_keep = True
        box.bind("<<ThemeChanged>>", tint, add="+")
        tint()
        return self.add(box, gap=gap)

    def drop(self, widget) -> None:
        """Take a widget off the row (it is not destroyed)."""
        self.items = [(w, g) for w, g in self.items if w is not widget]
        widget.place_forget()
        self.relayout(getattr(self, "_used_width", None))

    def _relayout_if_needed(self) -> None:
        try:
            if self.winfo_exists():
                self.relayout(getattr(self, "_used_width", None))
        except tk.TclError:
            pass

    def _on_configure(self, event) -> None:
        if event.width != self._width:
            self._width = event.width
            self.relayout(event.width)

    def rows(self) -> int:
        return len({int(w.place_info().get("y", 0)) for w, _g in self.items if w.place_info()})

    def relayout(self, width: int | None = None) -> None:
        width = width or self.winfo_width()
        self._used_width = width
        if getattr(self, "_folds", None) and width > 1 and not getattr(self, "_fitting", False):
            self._fitting = True
            try:
                self._fit_row(width)
            finally:
                self._fitting = False
        if width <= 1:                       # not mapped yet: one row (the next <Configure> lays it out for real)
            width = 10 ** 6
        rows: list[list] = [[]]
        x = 0
        for w, gap in self.items:
            rw = _need(w)
            if x and x + rw > width and rw:
                rows.append([])
                x = 0
            rows[-1].append((w, gap, rw))
            x += rw + gap
        y = 0
        for k, row in enumerate(rows):
            while row and getattr(row[-1][0], "_flow_line", False):
                row.pop()[0].place_forget()
            while row and getattr(row[0][0], "_flow_line", False):
                row.pop(0)[0].place_forget()
            if not row:
                continue
            row_h = max(w.winfo_reqheight() for w, _g, _r in row)
            left = max(0, width - sum(r + g for _w, g, r in row) + row[-1][1])          # room not asked for
            if width == 10 ** 6:
                left = 0
            x = 0
            fills = any(getattr(w, "_flow_fill", False) for w, _g, _r in row)
            for w, gap, rw in row:
                if getattr(w, "_flow_fill", False):
                    rw, left = left, 0
                elif getattr(w, "_flow_push", False) and not fills:
                    x, left = x + left, 0
                high = row_h if getattr(w, "_flow_middle", True) else ""
                w.place(x=x, y=y, height=high, width=rw if getattr(w, "_flow_fill", False) else "")
                x += rw + gap
            y += row_h + 3
        y, row_h = (y - 3 if y else 0), 0
        total = y + row_h
        if int(self.cget("height") or 0) != total:
            self.configure(height=total)


# ------------------------------------------------------------------------------------- scrolling panels (stage 22b)
_NO_WHEEL = {"Text", "Treeview", "Listbox"}                          # these scroll themselves
_VALUE_FIELDS = ("TCombobox", "TSpinbox", "Spinbox", "TScale", "Scale")


def keep_values_from_wheel(root) -> None:
    """Once per Tk interpreter (from ui.theme): the wheel never changes a closed list, a number box or a slider (stage 91).

    Tk turns to the next entry of a closed list when the wheel passes over it, so scrolling a page could change the model, the precision
    or the dispersion without a notice. Without these bindings of Tk the wheel goes on to the panel around the field. The open list of
    a combo box is a Listbox and scrolls as before."""
    for cls in _VALUE_FIELDS:
        for seq in root.tk.splitlist(root.tk.call("bind", cls)):
            if any(x in str(seq) for x in ("MouseWheel", "TouchpadScroll", "Button-4", "Button-5", "Button-6", "Button-7")):
                root.tk.call("bind", cls, seq, "")
    install_wheel(root)


def _wheel_steps(event) -> int:
    num = getattr(event, "num", 0)
    if num == 4:
        return -3
    if num == 5:
        return 3
    d = getattr(event, "delta", 0) or 0
    return int(-d / 120) or (-1 if d > 0 else 1)


def _on_wheel(event):
    """One wheel handler for the whole program: it scrolls the panel under the pointer, and leaves alone the widgets
    that scroll themselves (text boxes, tables, open lists) and drawing canvases (the 3D view zooms with the wheel)."""
    try:
        w = event.widget.winfo_containing(event.x_root, event.y_root) if hasattr(event.widget, "winfo_containing") else None
    except (tk.TclError, KeyError):
        w = None
    w = w or event.widget
    if isinstance(w, str):                                             # the open list of a combo box: Tk scrolls it, tkinter has no object for it
        return None
    while w is not None:
        owner = getattr(w, "_scrollframe", None)
        if owner is not None:
            done = owner.wheel(_wheel_steps(event))
            if done:
                return done
            w = getattr(owner, "master", None)       # a panel with nothing to scroll passes the wheel to the one around it
            continue
        try:
            cls = w.winfo_class()
        except tk.TclError:
            return None
        if cls in _NO_WHEEL or cls == "Canvas":
            return None
        w = getattr(w, "master", None)
    return None


def cancel(widget, job) -> None:
    """Stop a timer (``after``) of a widget that is going away; never raises."""
    if job:
        try:
            widget.after_cancel(job)
        except (tk.TclError, ValueError):
            pass


# tkinter names the Tcl command of a Python callback after the object's id and the function's name, e.g. "2312...<lambda>". When a
# widget is destroyed, tkinter deletes the commands of its callbacks, but Tk keeps the timer that would call one. The freed id can
# then go to a new callback of the same name (every lambda is called "<lambda>"), and the old timer calls the new function: with no
# arguments, or as a command it was never meant to run. A language or theme switch builds pages again, so this happens in the
# program too. Every timer is therefore cancelled the moment its widget is destroyed (stage 58).

def _timer_jobs(root):
    """(job id, name of the command it calls) of every pending timer."""
    out = []
    for job in root.tk.splitlist(root.tk.call("after", "info")):
        try:
            what = root.tk.splitlist(root.tk.call("after", "info", job))
        except tk.TclError:                                            # it ran or was cancelled meanwhile
            continue
        script = root.tk.splitlist(what[0]) if what else ()
        out.append((job, str(script[0]) if script else ""))
    return out


def cancel_timers_of(widget) -> int:
    """Cancel the pending timers that would call a callback registered by this widget (tkinter keeps their names in
    ``_tclCommands`` until the widget is gone). Returns how many were cancelled."""
    names = set(getattr(widget, "_tclCommands", None) or ())
    if not names:
        return 0
    n = 0
    try:
        for job, cmd in _timer_jobs(widget):
            if cmd in names:
                widget.tk.call("after", "cancel", job)
                n += 1
    except tk.TclError:
        pass
    return n


def sweep_timers(root, every: bool = False) -> int:
    """Remove the timers whose Python function went away with its window. Without this Tk reports each of them on stderr as
    'invalid command name "..._poll"'. Returns how many were removed. every: all timers."""
    n = 0
    try:
        for job, cmd in _timer_jobs(root):
            if every or cmd[:1].isdigit() and not root.tk.call("info", "commands", cmd):     # tkinter's names start with a number
                root.tk.call("after", "cancel", job)
                n += 1
    except tk.TclError:
        pass
    return n


def _own_cursor_when_shown(e) -> None:
    """A pane gets its arrow the moment it appears, before the mouse ever was on a divider (stage 67)."""
    w = e.widget
    try:
        if getattr(w, "master", None) is not None and w.master.winfo_class() in ("Panedwindow", "TPanedwindow") and not str(w.cget("cursor")):
            w.configure(cursor="arrow")
    except (tk.TclError, AttributeError):                              # a widget without a cursor of its own
        pass


def _own_cursor_for_panes(e) -> None:
    """The panes of a divided window get the arrow as a cursor of their own (stage 65).

    Over a divider Tk gives the whole divided window the resize pointer and takes it back 0.15 s later. A pane without a cursor of its
    own inherits that pointer, and on Windows Tk draws the cursor again only if the mouse is over that very window, not over one inside
    it: the resize pointer then stayed over the 3D view. Text and entry fields keep their own pointer."""
    try:
        for pane in e.widget.tk.splitlist(e.widget.tk.call(str(e.widget), "panes")):
            if not str(e.widget.tk.call(pane, "cget", "-cursor")):
                e.widget.tk.call(pane, "configure", "-cursor", "arrow")
    except (tk.TclError, AttributeError):                              # on its way out, or a widget tkinter does not know
        pass


_RESIZE_POINTERS = ("sb_h_double_arrow", "sb_v_double_arrow", "size_we", "size_ns")


def pointer_over(w) -> str:
    """The cursor Tk means to show over a widget: its own or that of the nearest one above, within its window."""
    try:
        while w is not None:
            name = str(w.cget("cursor")) if "cursor" in w.keys() else ""
            if name or w.winfo_toplevel() is w:
                return name
            w = w.master
    except (tk.TclError, AttributeError):
        pass
    return ""


class PointerGuard:
    """Windows: the resize pointer is seen over a divider and nowhere else (stage 67).

    Windows leaves the pointer as it was until the program sets another, and Tk sets one only when the mouse crosses into another
    widget. A window that opens or is laid out again under a mouse at rest can so keep a resize pointer. This looks at the pointer
    Windows really shows, at each move of the mouse and a few times after a window opens, and puts the right one back."""
    LOOKS = (100, 300, 700, 1500, 3000, 6000)                          # ms after a window opens

    def __init__(self, root):
        import ctypes
        u = ctypes.WinDLL("user32")
        u.LoadCursorW.argtypes, u.LoadCursorW.restype = (ctypes.c_void_p, ctypes.c_void_p), ctypes.c_void_p
        u.SetCursor.argtypes, u.SetCursor.restype = (ctypes.c_void_p,), ctypes.c_void_p
        u.GetCursor.argtypes, u.GetCursor.restype = (), ctypes.c_void_p
        self.root, self.user32 = root, u
        self.shape = {n: u.LoadCursorW(None, i) for n, i in (("arrow", 32512), ("xterm", 32513), ("hand2", 32649), ("we", 32644), ("ns", 32645))}
        root.bind_all("<Motion>", self.moved, add="+")
        root.bind_all("<Enter>", self.moved, add="+")
        root.bind_class("Toplevel", "<Map>", self.opened, add="+")
        root.bind_class(root.winfo_class(), "<Map>", self.opened, add="+")

    def moved(self, e) -> None:
        if not (isinstance(e.state, int) and e.state & 0x700):         # a button is down: a divider may be on its way
            self.mend(e.widget)

    def opened(self, e) -> None:
        try:
            for ms in self.LOOKS:
                self.root.after(ms, self.look)
        except tk.TclError:
            pass

    def look(self) -> None:
        try:
            x, y = self.root.winfo_pointerxy()
            if not self.user32.GetAsyncKeyState(1) & 0x8000:
                self.mend(self.root.winfo_containing(x, y))
        except (tk.TclError, KeyError):                                # the mouse is over a list tkinter does not know
            pass

    def mend(self, w) -> bool:
        """Put the right pointer back if a resize pointer is shown over a widget that has none. True: it was put back."""
        if w is None or isinstance(w, str) or self.user32.GetCursor() not in (self.shape["we"], self.shape["ns"]):
            return False
        name = pointer_over(w)
        if name in _RESIZE_POINTERS:
            return False
        self.user32.SetCursor(self.shape.get(name) or self.shape["arrow"])
        return True


def install_pointer_guard(root):
    """The guard on Windows, None elsewhere (X11 and macOS follow the widget under the mouse by themselves)."""
    if sys.platform != "win32":
        return None
    try:
        return PointerGuard(root)
    except (OSError, AttributeError, tk.TclError):                     # never a reason not to start
        return None


def install_timer_sweep(root) -> None:
    """Once per Tk interpreter (from ui.theme): timers go with their widget, and a closed window leaves none."""
    def destroyed(e):
        w = e.widget
        if isinstance(w, str):                                         # a widget tkinter does not know by its Python object
            try:
                w = root.nametowidget(w)
            except (KeyError, tk.TclError):
                return
        cancel_timers_of(w)

    def closed(e):
        if e.widget is root:
            return
        sweep_timers(root)
        try:
            root.after(0, lambda: sweep_timers(root))                  # timers whose function went with the window
        except tk.TclError:
            pass
    def ended(e):
        if e.widget is root:                                           # the program (or this window of a test) ends: no timer may outlive it
            sweep_timers(root, every=True)
    for cls in ("Panedwindow", "TPanedwindow"):
        root.bind_class(cls, "<Motion>", _own_cursor_for_panes, add="+")   # on a divider (Tk reports no <Enter> coming from a pane)
    root.bind_class("all", "<Map>", _own_cursor_when_shown, add="+")
    root.bind_class("all", "<Destroy>", destroyed, add="+")            # every widget carries the tag "all"
    root.bind_class("Toplevel", "<Destroy>", closed, add="+")
    root.bind_class(root.winfo_class(), "<Destroy>", ended, add="+")


def install_wheel(widget) -> None:
    """Bind the shared wheel handler once per Tk interpreter."""
    root = widget._root()
    if getattr(root, "_scroll_wheel_installed", False):
        return
    root._scroll_wheel_installed = True
    for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        root.bind_all(seq, _on_wheel, add="+")


class ScrollFrame(ttk.Frame):
    """A panel that scrolls vertically when its content is taller than the space it gets, so nothing at the bottom
    is ever cut off. Put children in ``.body``. When there is room the body fills the whole height (widgets packed
    with expand=True still grow); the scrollbar shows only when it is needed; the mouse wheel scrolls the panel
    under the pointer."""

    def __init__(self, master, padding=0, **kw) -> None:
        super().__init__(master, **kw)
        bg = ttk.Style(self).lookup("TFrame", "background") or "#F4F5F7"
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0, bg=bg)
        self.canvas._scrollframe = self
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.body = ttk.Frame(self.canvas, padding=padding)
        self.body._scrollframe_body = self
        self._win = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self._last = None
        self._vsb_on = False
        self.canvas.bind("<Configure>", lambda _e: self.update_layout(), add="+")
        self.body.bind("<Configure>", lambda _e: self.update_layout(), add="+")
        install_wheel(self)
        self._job = self.after(300, self._poll)

    def destroy(self) -> None:
        cancel(self, self._job)
        super().destroy()

    def needs_scroll(self) -> bool:
        return self.body.winfo_reqheight() > max(1, self.canvas.winfo_height()) + 1

    def update_layout(self) -> None:
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        if cw <= 1 or ch <= 1:
            return
        req = self.body.winfo_reqheight()
        h = max(ch, req)
        state = (cw, h)
        if state != self._last:
            self._last = state
            self.canvas.itemconfigure(self._win, width=cw, height=h)
            self.canvas.configure(scrollregion=(0, 0, cw, h))
        on = req > ch + 1
        if on != self._vsb_on:
            self._vsb_on = on
            if on:
                self.vsb.grid(row=0, column=1, sticky="ns")
            else:
                self.vsb.grid_remove()
                self.canvas.yview_moveto(0)

    def _poll(self) -> None:
        """Content can grow without any <Configure> (a label gets longer text): look again now and then."""
        try:
            if not self.winfo_exists():
                return
            if self.winfo_ismapped():
                self.update_layout()
            self._job = self.after(400, self._poll)
        except tk.TclError:
            pass

    def wheel(self, steps: int):
        if self.needs_scroll():
            self.canvas.yview_scroll(steps, "units")
            return "break"
        return None

    def see(self, widget) -> None:
        """Scroll so that ``widget`` (inside the body) is in view."""
        self.update_idletasks()
        self.update_layout()
        y = widget.winfo_rooty() - self.body.winfo_rooty()
        h = max(1, self.body.winfo_height())
        top = self.canvas.canvasy(0)
        ch = self.canvas.winfo_height()
        if y < top or y + widget.winfo_height() > top + ch:
            self.canvas.yview_moveto(max(0.0, min(1.0, (y - 10) / h)))


class ThemedMenuBar(tk.Frame):
    """A menu bar drawn with Tk widgets, for the dark theme on Windows (the native menu bar cannot be recoloured
    there). It shows the cascades of an existing ``tk.Menu`` menu bar and opens the same drop-down menus, so every
    command, check mark and radio button stays one object. Keyboard: Alt + the letter underlined while
    Alt is held opens a menu (each menu has its own letter), F10 opens the first one, Left / Right in an open menu moves to the neighbouring menu."""

    def __init__(self, master, menubar: tk.Menu, pal: dict) -> None:
        super().__init__(master, bg=pal["surface"], highlightthickness=0, bd=0)
        self.menubar = menubar
        self.pal = dict(pal)
        self.items: list[tuple[tk.Label, tk.Menu]] = []
        self._keys: list[str] = []
        self.refresh()

    def _entries(self) -> list[tuple[str, int, tk.Menu]]:
        out = []
        end = self.menubar.index("end")
        for i in range(0 if end is None else end + 1):
            try:
                if self.menubar.type(i) != "cascade":
                    continue
                label = str(self.menubar.entrycget(i, "label"))
                under = int(self.menubar.entrycget(i, "underline") or -1)
                out.append((label, under, self.menubar.nametowidget(self.menubar.entrycget(i, "menu"))))
            except (tk.TclError, ValueError):
                continue
        return out

    def refresh(self, pal: dict | None = None) -> None:
        """Rebuild the labels (after a language change, which renames the menu bar's cascades)."""
        if pal:
            self.pal = dict(pal)
        p = self.pal
        self.configure(bg=p["surface"])
        for lbl, _m in self.items:
            lbl.destroy()
        self.items = []
        top = self.winfo_toplevel()
        for key in self._keys:
            try:
                top.unbind(key)
            except tk.TclError:
                pass
        self._keys = []
        taken: set[str] = set()
        for idx, (label, under, menu) in enumerate(self._entries()):
            # its own letter: the asked one, else the first that no menu to the left has (Analiz A, Aktif Öğrenme K, Araçlar R)
            under = next((i for i in [under, *range(len(label))] if 0 <= i < len(label) and label[i].isalpha() and label[i].lower() not in taken), -1)
            if under >= 0:
                taken.add(label[under].lower())
            lbl = tk.Label(self, text=label, bg=p["surface"], fg=p["ink"], padx=9, pady=3)
            lbl._letter = under
            lbl.pack(side="left")
            lbl.bind("<Enter>", lambda _e, w=lbl: w.configure(bg=p["hover"]))
            lbl.bind("<Leave>", lambda _e, w=lbl: w.configure(bg=p["surface"]))
            lbl.bind("<Button-1>", lambda _e, k=idx: self.open(k))
            self.items.append((lbl, menu))
            letter = label[under].lower() if under >= 0 else ""
            if letter.isalpha():
                for seq in (f"<Alt-KeyPress-{letter}>", f"<Alt-KeyPress-{letter.upper()}>"):
                    try:
                        top.bind(seq, lambda _e, k=idx: (self.open(k), "break")[1])
                        self._keys.append(seq)
                    except tk.TclError:
                        pass
        for seq, on in (("<KeyPress-Alt_L>", True), ("<KeyRelease-Alt_L>", False)):      # the letters show while Alt is held, as in Windows
            top.bind(seq, lambda _e, on=on: self._letters(on))
        try:
            top.bind("<F10>", lambda _e: (self.open(0), "break")[1])
            self._keys.append("<F10>")
        except tk.TclError:
            pass

    def _letters(self, on: bool) -> None:
        for lbl, _m in self.items:
            if lbl.winfo_exists():
                lbl.configure(underline=lbl._letter if on else -1)

    def open(self, k: int) -> None:
        self._letters(False)
        if not self.items:
            return
        k %= len(self.items)
        lbl, menu = self.items[k]
        x, y = lbl.winfo_rootx(), lbl.winfo_rooty() + lbl.winfo_height()
        # Left / Right inside the open menu move to the neighbouring menu, as in a native menu bar
        has_cascade = any(menu.type(i) == "cascade" for i in range(0 if menu.index("end") is None else menu.index("end") + 1))
        if not has_cascade:          # in a menu with sub-menus the arrows keep their own job (open / close a sub-menu)
            menu.bind("<Left>", lambda _e: self._move(menu, k - 1), add="")
            menu.bind("<Right>", lambda _e: self._move(menu, k + 1), add="")
        try:
            menu.tk_popup(x, y, 0)
        finally:
            try:
                menu.grab_release()
            except tk.TclError:
                pass

    def _move(self, menu: tk.Menu, k: int) -> str:
        try:
            menu.unpost()
        except tk.TclError:
            pass
        self.after(1, lambda: self.open(k))
        return "break"


class EmptyHint:
    """A one-line hint shown in the middle of an empty table (Treeview) and hidden as soon as it has rows, e.g.
    'No hops yet: use "Example: simple cubic" or "Take from Workbench NEB results…"'. ``text`` may be a function
    (so it follows the language)."""

    def __init__(self, tree, text, interval: int = 400) -> None:
        self.tree, self.text, self.interval = tree, text, interval
        self.label = tk.Label(tree, justify="center", wraplength=420, font=fnt("Segoe UI", 9, "italic"), bd=0)
        self._job = None
        tree.bind("<Destroy>", lambda _e: cancel(tree, self._job), add="+")
        self._tick()

    def _tick(self) -> None:
        try:
            if not self.tree.winfo_exists():
                return
            empty = not self.tree.get_children("")
            if empty:
                st = ttk.Style(self.tree)
                style = str(self.tree.cget("style") or "Treeview")
                bg = st.lookup(style, "fieldbackground") or st.lookup("Treeview", "fieldbackground") or "#FFFFFF"
                from ui import theme
                self.label.configure(text=self.text() if callable(self.text) else str(self.text), bg=bg,
                                     fg=theme.palette()["muted"],
                                     wraplength=max(160, self.tree.winfo_width() - 40))
                if not self.label.winfo_ismapped():
                    self.label.place(relx=0.5, rely=0.55, anchor="center")
            elif self.label.winfo_ismapped():
                self.label.place_forget()
            self._job = self.tree.after(self.interval, self._tick)
        except tk.TclError:
            pass


def shorten_middle(text: str, font, width_px: int) -> str:
    """``text`` cut in the middle with "…" so that it fits ``width_px`` pixels in ``font`` (a tkinter.font.Font)."""
    if width_px <= 0 or font.measure(text) <= width_px:
        return text
    # a path keeps its file name whole when there is room for the drive, "…" and the name: the middle folders go first
    cut = max(text.rfind("\\"), text.rfind("/"))
    if 0 < cut < len(text) - 1 and font.measure(text[:3] + "…" + text[cut:]) <= width_px:
        folder, name = text[:cut], text[cut:]
        lo, hi, best = 0, len(folder), text[:3] + "…" + name
        while lo <= hi:
            keep = (lo + hi) // 2
            head = min(keep, max(3, (keep + 1) // 2))
            tail = keep - head
            cand = folder[:head] + "…" + (folder[len(folder) - tail:] if tail > 0 else "") + name
            if font.measure(cand) <= width_px:
                best, lo = cand, keep + 1
            else:
                hi = keep - 1
        return best
    lo, hi = 0, len(text)
    best = "…"
    while lo <= hi:
        keep = (lo + hi) // 2
        head = (keep + 1) // 2
        cand = text[:head] + "…" + (text[len(text) - (keep - head):] if keep - head > 0 else "")
        if font.measure(cand) <= width_px:
            best, lo = cand, keep + 1
        else:
            hi = keep - 1
    return best


class PathEntry(ttk.Entry):
    """An entry for a file or folder path: while it is not being edited it shows the path shortened in the middle
    (C:\\Users\\…\\castep.bat), so both the drive and the file name stay visible; a click shows the whole path to edit,
    and the tooltip always shows it. The value lives in ``textvariable`` as usual."""

    def __init__(self, master, textvariable: tk.StringVar, **kw) -> None:
        import tkinter.font as tkfont

        self.real = textvariable
        self.shown = tk.StringVar(master=master)
        super().__init__(master, textvariable=self.shown, **kw)
        try:
            self._font = tkfont.nametofont(str(self.cget("font")) or "TkTextFont")
        except tk.TclError:
            self._font = tkfont.nametofont("TkTextFont")
        self._editing = False
        self.bind("<FocusIn>", self._edit, add="+")
        self.bind("<FocusOut>", self._done, add="+")
        self.bind("<Configure>", lambda _e: self._update(), add="+")
        self._trace = self.real.trace_add("write", lambda *_a: self._update())
        self.bind("<Destroy>", lambda e: e.widget is self and self._untrace(), add="+")
        Tooltip(self, lambda: self.real.get())
        self._update()

    def _untrace(self) -> None:
        try:
            self.real.trace_remove("write", self._trace)
        except (tk.TclError, ValueError):
            pass

    def _edit(self, _e=None) -> None:
        self._editing = True
        self.configure(textvariable=self.real)
        self.icursor("end")
        self.xview_moveto(1.0)

    def _done(self, _e=None) -> None:
        self._editing = False
        self.configure(textvariable=self.shown)
        self._update()

    def _update(self) -> None:
        if self._editing:
            return
        try:
            w = self.winfo_width() - 12
            self.shown.set(shorten_middle(self.real.get(), self._font, w if w > 20 else 10 ** 6))
        except tk.TclError:
            pass
