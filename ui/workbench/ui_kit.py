"""Shared look for the setup, catalogue, step and results windows (cards, badges, tiles)."""
from __future__ import annotations

import sys
import tkinter as tk
from tkinter import ttk

from services.i18n import decimals
from services.i18n.decimals import shown
from services.i18n.i18n import t
from ui import icons, tips
from ui.textsize import fnt, row_height, set_base

FONT = "Segoe UI" if sys.platform.startswith("win") else "DejaVu Sans"
MONO = "Consolas" if sys.platform.startswith("win") else "DejaVu Sans Mono"
_LIGHT_STATUS = dict(ok_bg="#DDF1E7", ok_fg="#14663F", warn_bg="#FBEFD2", warn_fg="#7A5200", no_bg="#ECEEF2", no_fg="#4A5565",
                     part_bg="#F3E8FF", part_fg="#6B21A8", good_bg="#DDF1E7", good_fg="#14663F")
_DARK_STATUS = dict(ok_bg="#1F3A2C", ok_fg="#6FD49B", warn_bg="#3A2F1C", warn_fg="#E8B45A", no_bg="#30343C", no_fg="#A8B0BC",
                    part_bg="#33264A", part_fg="#C9A2F0", good_bg="#1F3A2C", good_fg="#6FD49B")
C: dict = {}


def refresh_palette() -> dict:
    """Fill ``C`` from the shared theme (ui/theme.py); windows built afterwards use the new colours."""
    from ui import theme

    p = theme.palette()
    C.update(bg=p["bg"], card=p["surface"], line=p["line"], text=p["ink"], muted=p["muted"], blue=p["accent"],
             blue_dk=p["accent_dk"], green=p["ok"], sel=p["sel"], sel_line=p["accent"], head=p["ink"], red=p["err"],
             hint_bg=p["hint"], hint_fg=p["hint_ink"], field=p["field"], hover=p["hover"], shadow=p["shadow"])
    C.update(_DARK_STATUS if theme.effective() == "dark" else _LIGHT_STATUS)
    return C


refresh_palette()


def upper(text: str) -> str:
    """Upper case that keeps Turkish dotted İ (i -> İ) when the interface is Turkish."""
    from services.i18n import i18n

    if i18n.get_language() == "tr":
        text = text.replace("i", "İ")
    return text.upper()


def autowrap(widget: tk.Label, margin: int = 18, minimum: int = 120) -> tk.Label:
    """Let a label wrap at whatever width its parent gives it."""
    widget.bind("<Configure>", lambda e: widget.configure(wraplength=max(minimum, e.width - margin)), add="+")
    return widget


def status_colors(status: str) -> tuple[str, str]:
    return {"ok": (C["ok_bg"], C["ok_fg"]), "warn": (C["warn_bg"], C["warn_fg"]), "no": (C["no_bg"], C["no_fg"]),
            "part": (C["part_bg"], C["part_fg"])}[status]


def status_text(status: str) -> str:
    return t("st_part") if status == "part" else t(f"st_{status}")


def apply_style(root: tk.Misc) -> None:
    """Fonts and ttk styles used by the new windows (idempotent)."""
    for name in ("TkDefaultFont", "TkTextFont", "TkHeadingFont", "TkMenuFont"):
        try:
            set_base(root, name, FONT, 9)
        except tk.TclError:
            pass
    st = ttk.Style(root)
    st.configure("Kit.Treeview", font=fnt(FONT, 9), rowheight=row_height())
    st.configure("Kit.Treeview.Heading", font=fnt(FONT, 9, "bold"))
    st.map("Kit.Treeview", background=[("selected", C["sel"])], foreground=[("selected", C["text"])])


def card(parent: tk.Misc, title: str | None = None, pad: int = 10, bg: str | None = None) -> tuple[tk.Frame, tk.Frame]:
    """A card with a 1-px border.
    Returns (outer, body): place ``outer``, put the content in ``body``."""
    bgc = bg or C["card"]
    outer = tk.Frame(parent, bg=C.get("shadow", C["line"]))
    face = tk.Frame(outer, bg=bgc, highlightbackground=C["line"], highlightcolor=C["line"], highlightthickness=1)
    face.pack(fill="both", expand=True)
    if title:
        tk.Label(face, text=title, font=fnt(FONT, 9, "bold"), fg=C["muted"], bg=bgc, anchor="w").pack(fill="x", padx=pad, pady=(pad - 2, 4))
    body = tk.Frame(face, bg=bgc)
    body.pack(fill="both", expand=True, padx=pad, pady=(0 if title else pad, pad))
    return outer, body


def badge(parent: tk.Misc, status: str, text: str | None = None) -> tk.Label:
    bg, fg = status_colors(status)
    return tk.Label(parent, text=shown(text or status_text(status)), bg=bg, fg=fg, font=fnt(FONT, 8, "bold"), padx=6, pady=1)


def label(parent: tk.Misc, text: str, size: int = 9, bold: bool = False, color: str | None = None, bg: str | None = None,
          wrap: int = 0, mono: bool = False) -> tk.Label:
    return tk.Label(parent, text=shown(text), font=fnt(MONO if mono else FONT, size, "bold" if bold else "normal"),
                    fg=color or C["text"], bg=bg or parent.cget("bg"), anchor="w", justify="left", wraplength=wrap)


def button(parent: tk.Misc, text: str, command=None, primary: bool = False, small: bool = False, state: str = "normal", icon: str = "") -> ttk.Button:
    """``primary``: the main act of the window, one per window. ``small`` is kept for old callers: every button has one height."""
    b = ttk.Button(parent, text=text, command=command, state=state, style="Accent.TButton" if primary else "TButton")
    if icon:
        icons.put(b, icon)
    return b


def entry(parent: tk.Misc, var: tk.Variable, width: int = 10) -> ttk.Entry:
    return ttk.Entry(parent, textvariable=var, width=width)


def tick(parent: tk.Misc, text: str, var: tk.Variable, command=None, wrap: int = 0) -> ttk.Checkbutton:
    """A tick box with its text. ``wrap``: the width in pixels at which a long text goes on in the next line."""
    kw = {"command": command} if command else {}
    if wrap:
        st, name = ttk.Style(parent), f"W{wrap}.TCheckbutton"
        for n, ground in ((name, "bg"), ("OnCard." + name, "card")):
            st.configure(n, wraplength=wrap, background=C[ground])
        kw["style"] = name
    return ttk.Checkbutton(parent, text=text, variable=var, **kw)


def checkbox(parent: tk.Misc, checked: bool, auto: bool = False, disabled: bool = False) -> tk.Label:
    """The mark of a tile: the same box as a tick box (``auto``: the program added it)."""
    from ui import skin
    name = ("check_off_on" if disabled else "check_on") if checked else ("check_mixed" if auto else ("check_off" if disabled else "check"))
    pic = skin.picture(parent, name)
    if pic is None:                                            # pragma: no cover - no Pillow
        return tk.Label(parent, text="☑" if checked or auto else "☐", bg=parent.cget("bg"), fg=C["text"])
    return tk.Label(parent, image=pic, bg=parent.cget("bg"), bd=0)


def bind_click(widget: tk.Misc, callback) -> None:
    """Bind a left click on a widget and all its children."""
    widget.bind("<Button-1>", lambda _e: callback())
    for ch in widget.winfo_children():
        bind_click(ch, callback)


def calc_tile(parent: tk.Misc, name: str, status: str, checked: bool = False, auto: bool = False, focus: bool = False,
              on_click=None, says: str | None = None) -> tk.Frame:
    """``says``: other words on the badge than those of the status (what is done in another part of the program)."""
    sel = checked or auto
    bg = C["sel"] if sel and status != "no" else (C["bg"] if status == "no" else C["card"])
    line = C["sel_line"] if sel and status != "no" else C["line"]
    f = tk.Frame(parent, bg=bg, highlightbackground=("#F59E0B" if focus else line), highlightthickness=2 if focus else 1,
                 cursor="hand2")
    inner = tk.Frame(f, bg=bg)
    inner.pack(fill="both", expand=True, padx=8, pady=4)
    checkbox(inner, checked, auto and not checked, status == "no").pack(side="left")
    badge(inner, status, says).pack(side="right")
    if auto and not checked:
        tk.Label(inner, text=t("ui_auto_short"), bg=bg, fg=C["blue"], font=fnt(FONT, 8)).pack(side="right", padx=(0, 4))
    # a long name goes onto a second line instead of being cut at the badge
    autowrap(tk.Label(inner, text=name, bg=bg, fg=(C["no_fg"] if status == "no" else C["text"]), font=fnt(FONT, 9), anchor="w",
                      justify="left"), margin=4, minimum=40).pack(side="left", padx=(6, 4), fill="x", expand=True)
    if on_click is not None:
        bind_click(f, on_click)
    return f


def section(parent: tk.Misc, num: str, title: str) -> tk.Label:
    return tk.Label(parent, text=f"{num} · {title}", font=fnt(FONT, 9, "bold"), fg=C["head"], bg=parent.cget("bg"), anchor="w")


def hint(parent: tk.Misc, text: str, color: str | None = None, bg: str | None = None, wrap: int = 520) -> tk.Label:
    return autowrap(tk.Label(parent, text=shown(text), font=fnt(FONT, 9), fg=color or C["hint_fg"], bg=bg or C["hint_bg"], anchor="w",
                             justify="left", padx=8, pady=4, wraplength=wrap))


def stat_card(parent: tk.Misc, title: str, value: str, sub: str = "", color: str | None = None) -> tk.Frame:
    value, sub = shown(value), shown(sub)
    f = tk.Frame(parent, bg=C["card"], highlightbackground=C["line"], highlightcolor=C["line"], highlightthickness=1)
    tk.Label(f, text=title, font=fnt(FONT, 8), fg=C["muted"], bg=C["card"], anchor="w").pack(fill="x", padx=10, pady=(8, 0))
    size = 14 if len(value) <= 11 else (12 if len(value) <= 16 else 10)
    tk.Label(f, text=value, font=fnt(FONT, size, "bold"), fg=color or C["text"], bg=C["card"], anchor="w").pack(fill="x", padx=10)
    tk.Label(f, text=sub, font=fnt(FONT, 8), fg=C["muted"], bg=C["card"], anchor="w").pack(fill="x", padx=10, pady=(0, 8))
    tips.give_tree(f, tips.label_tip("results", title))
    return f


def window_header(parent: tk.Misc, title: str, sub: str = "") -> tk.Frame:
    f = tk.Frame(parent, bg=C["card"], highlightbackground=C["line"], highlightcolor=C["line"], highlightthickness=1)
    tk.Label(f, text=title, font=fnt(FONT, 12, "bold"), bg=C["card"], fg=C["text"]).pack(side="left", padx=14, pady=8)
    if sub:
        tk.Label(f, text=shown(sub), font=fnt(FONT, 9), bg=C["card"], fg=C["muted"]).pack(side="left", padx=4)
    return f


class Scroll(tk.Frame):
    """A vertically scrolling frame (mouse wheel when the pointer is over it). ``fill``: the content is at least as high as the
    view, so parts that expand use the room there is; it scrolls (and the bar shows) only when its parts need more than that."""

    def __init__(self, master: tk.Misc, bg: str | None = None, fill: bool = False, **kw) -> None:
        super().__init__(master, bg=bg or C["bg"], **kw)
        self.fill = fill
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0, bg=bg or C["bg"])
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg or C["bg"])
        self.inner.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: (self.canvas.itemconfigure(self._win, width=e.width), self.refit()))
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self._job = None
        if fill:
            self.canvas.configure(width=1, height=1)          # the view never asks for room, it takes what it is given
            # A width from the start: without one the content takes the width it asks for until the view is on the screen, and a table
            # asks for the width it was given, so the two went on without end (the program stood still).
            self.canvas.itemconfigure(self._win, width=800)
            top = self.winfo_toplevel()
            for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                top.bind(seq, self._fill_wheel, add="+")
        else:
            self.vsb.grid(row=0, column=1, sticky="ns")
            from ui.widgets import install_wheel
            self._scrollframe = self.canvas._scrollframe = self.inner._scrollframe = self                           # the program's one wheel handler finds the panel under the pointer by this
            install_wheel(self)

    def refit(self) -> None:
        """Fit the content again after its parts changed size (``fill`` only)."""
        if self.fill and self._job is None:
            self._job = self.after_idle(self._refit)

    def _refit(self) -> None:
        self._job = None
        try:
            view, need = self.canvas.winfo_height(), self.inner.winfo_reqheight()
            if view <= 1:
                return
            self.canvas.itemconfigure(self._win, height=max(view, need))
            if need > view + 1:
                self.vsb.grid(row=0, column=1, sticky="ns")
            else:
                self.vsb.grid_remove()
                self.canvas.yview_moveto(0)
        except tk.TclError:                                    # closed meanwhile
            pass

    def _fill_wheel(self, e) -> None:
        """The wheel over the page. A list or an inner scrolling part under the pointer keeps the wheel to itself."""
        try:
            if not self.winfo_exists() or not self.vsb.winfo_ismapped():
                return
            up = e.num == 4 or (e.num not in (4, 5) and e.delta > 0)
            w = e.widget if isinstance(e.widget, tk.Misc) else self.nametowidget(str(e.widget))
            while w is not None and w is not self:
                if isinstance(w, Scroll):
                    return
                if isinstance(w, (ttk.Treeview, tk.Text)):
                    lo, hi = w.yview()
                    if (lo > 0) if up else (hi < 1):
                        return
                w = w.master
            if w is self:
                self.canvas.yview_scroll(-3 if up else 3, "units")
        except (tk.TclError, KeyError):
            pass

    def wheel(self, steps: int):
        """Called by the program's wheel handler; None hands the wheel to the panel around this one (nothing to scroll here)."""
        lo, hi = self.canvas.yview()
        if hi - lo >= 1.0:
            return None
        self.canvas.yview_scroll(steps, "units")
        return "break"


class Flow(tk.Frame):
    """Buttons in a row that go on in the next line when the window is too narrow, so none is cut. Add them with ``add``."""

    def __init__(self, master: tk.Misc, gap: int = 8, pad: int = 8, **kw) -> None:
        super().__init__(master, **kw)
        self.gap, self.pad, self.items, self._last = gap, pad, [], None
        self.bind("<Configure>", lambda _e: self.lay())

    def add(self, w: tk.Widget) -> tk.Widget:
        self.items.append(w)
        self._last = None
        for seq in ("<Map>", "<Configure>"):                      # an icon or a longer word made it wider
            w.bind(seq, lambda _e: self.after_idle(self._again), add="+")
        self.lay()
        return w

    def _again(self) -> None:
        if self.winfo_exists():
            self.lay()

    def lay(self) -> None:
        width = self.winfo_width()
        width = width - 2 * int(str(self.cget("highlightthickness"))) if width > 1 else 10 ** 6      # the frame's own line
        rows, x = [[]], self.pad
        for w in self.items:
            need = w.winfo_reqwidth()
            if rows[-1] and x + need + self.pad > width:
                rows.append([])
                x = self.pad
            rows[-1].append(w)
            x += need + self.gap
        key = [len(r) for r in rows]
        if key == self._last:
            return
        self._last = key
        for w in self.winfo_children():
            if isinstance(w, tk.Frame) and getattr(w, "_flow_row", False):
                w.destroy()
        for k, r in enumerate(rows):
            line = tk.Frame(self, bg=self.cget("bg"))
            line._flow_row = True
            line.pack(fill="x", padx=self.pad, pady=(self.pad if k == 0 else 0, self.pad if k == len(rows) - 1 else 4))
            line.lower()
            for c, w in enumerate(r):
                w.pack(in_=line, side="left", padx=(0 if c == 0 else self.gap, 0))


def keep_layout(fig) -> None:
    """Labels and axes are arranged at every drawing, not once: a chart that the window makes smaller or larger keeps its axis
    titles inside the picture and off the neighbouring chart."""
    import warnings

    warnings.filterwarnings("ignore", message=".*[Tt]ight.layout not applied")      # while a window is still opening the picture is tiny
    try:
        fig.set_layout_engine("tight")
    except Exception:                                          # matplotlib before 3.6
        try:
            fig.tight_layout()
        except Exception:
            pass


def make_figure(w: float = 6.0, h: float = 3.6):
    from matplotlib.figure import Figure

    return Figure(figsize=(w, h), dpi=90)


def place_figure(fig, parent: tk.Misc) -> tk.Widget:
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

    decimals.figure(fig)
    keep_layout(fig)
    cv = FigureCanvasTkAgg(fig, master=parent)
    cv.draw()
    w = cv.get_tk_widget()
    w._mpl_canvas = cv  # keep a reference
    return w
