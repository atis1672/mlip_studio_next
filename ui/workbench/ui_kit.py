"""Shared look for the setup, catalogue, step and results windows (cards, badges, tiles)."""
from __future__ import annotations

import sys
import tkinter as tk
from tkinter import ttk

from services.i18n.i18n import t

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
             hint_bg=p["hint"], field=p["field"], hover=p["hover"], shadow=p["shadow"])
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
    import tkinter.font as tkfont

    for name in ("TkDefaultFont", "TkTextFont", "TkHeadingFont", "TkMenuFont"):
        try:
            tkfont.nametofont(name).configure(family=FONT, size=9)
        except tk.TclError:
            pass
    st = ttk.Style(root)
    st.configure("Kit.Treeview", font=(FONT, 9), rowheight=26)
    st.configure("Kit.Treeview.Heading", font=(FONT, 9, "bold"))
    st.map("Kit.Treeview", background=[("selected", C["sel"])], foreground=[("selected", C["text"])])


def card(parent: tk.Misc, title: str | None = None, pad: int = 10, bg: str | None = None) -> tuple[tk.Frame, tk.Frame]:
    """A card with a 1-px border and a thin shadow line under and right of it (card depth of the sketches).
    Returns (outer, body): place ``outer``, put the content in ``body``."""
    bgc = bg or C["card"]
    outer = tk.Frame(parent, bg=C.get("shadow", C["line"]))
    face = tk.Frame(outer, bg=bgc, highlightbackground=C["line"], highlightthickness=1)
    face.pack(fill="both", expand=True, padx=(0, 2), pady=(0, 2))
    if title:
        tk.Label(face, text=title, font=(FONT, 9, "bold"), fg=C["muted"], bg=bgc, anchor="w").pack(fill="x", padx=pad, pady=(pad - 2, 4))
    body = tk.Frame(face, bg=bgc)
    body.pack(fill="both", expand=True, padx=pad, pady=(0 if title else pad, pad))
    return outer, body


def badge(parent: tk.Misc, status: str, text: str | None = None) -> tk.Label:
    bg, fg = status_colors(status)
    return tk.Label(parent, text=text or status_text(status), bg=bg, fg=fg, font=(FONT, 8, "bold"), padx=6, pady=1)


def label(parent: tk.Misc, text: str, size: int = 9, bold: bool = False, color: str | None = None, bg: str | None = None,
          wrap: int = 0, mono: bool = False) -> tk.Label:
    return tk.Label(parent, text=text, font=(MONO if mono else FONT, size, "bold" if bold else "normal"),
                    fg=color or C["text"], bg=bg or parent.cget("bg"), anchor="w", justify="left", wraplength=wrap)


def button(parent: tk.Misc, text: str, command=None, primary: bool = False, small: bool = False, state: str = "normal") -> tk.Button:
    if primary:
        return tk.Button(parent, text=text, command=command, bg=C["blue"], fg="#FFFFFF", activebackground=C["blue_dk"],
                         activeforeground="#fff", font=(FONT, 10 if not small else 9, "bold"), relief="flat",
                         padx=14, pady=6 if not small else 3, bd=0, state=state, disabledforeground="#C9D6F5", cursor="hand2")
    # secondary: flat, a soft 1-px line instead of the black system border
    return tk.Button(parent, text=text, command=command, bg=C["card"], fg=C["text"], font=(FONT, 9), relief="flat", bd=0,
                     highlightthickness=1, highlightbackground=C["line"], highlightcolor=C["blue"], padx=10,
                     pady=2 if small else 3, activebackground=C["hover"], state=state, cursor="hand2")


def checkbox(parent: tk.Misc, checked: bool, auto: bool = False, disabled: bool = False) -> tk.Canvas:
    bg = parent.cget("bg")
    c = tk.Canvas(parent, width=16, height=16, bg=bg, highlightthickness=0)
    if checked:
        c.create_rectangle(1, 1, 15, 15, fill=C["blue"] if not disabled else "#9CA3AF", outline=C["blue"] if not disabled else "#9CA3AF")
        c.create_line(4, 8, 7, 11, 12, 4, fill="#FFFFFF", width=2)
    elif auto:
        c.create_rectangle(1, 1, 15, 15, fill=C["sel"], outline=C["blue"], dash=(2, 2))
        c.create_line(4, 8, 7, 11, 12, 4, fill=C["blue"], width=2)
    else:
        c.create_rectangle(1, 1, 15, 15, fill=C["hover"] if disabled else C["field"], outline="#9CA3AF")
    return c


def bind_click(widget: tk.Misc, callback) -> None:
    """Bind a left click on a widget and all its children."""
    widget.bind("<Button-1>", lambda _e: callback())
    for ch in widget.winfo_children():
        bind_click(ch, callback)


def calc_tile(parent: tk.Misc, name: str, status: str, checked: bool = False, auto: bool = False, focus: bool = False,
              on_click=None) -> tk.Frame:
    sel = checked or auto
    bg = C["sel"] if sel and status != "no" else (C["bg"] if status == "no" else C["card"])
    line = C["sel_line"] if sel and status != "no" else C["line"]
    f = tk.Frame(parent, bg=bg, highlightbackground=("#F59E0B" if focus else line), highlightthickness=2 if focus else 1,
                 cursor="hand2")
    inner = tk.Frame(f, bg=bg)
    inner.pack(fill="both", expand=True, padx=8, pady=4)
    checkbox(inner, checked, auto and not checked, status == "no").pack(side="left")
    badge(inner, status).pack(side="right")
    if auto and not checked:
        tk.Label(inner, text=t("ui_auto_short"), bg=bg, fg=C["blue"], font=(FONT, 8)).pack(side="right", padx=(0, 4))
    # a long name goes onto a second line instead of being cut at the badge
    autowrap(tk.Label(inner, text=name, bg=bg, fg=(C["no_fg"] if status == "no" else C["text"]), font=(FONT, 9), anchor="w",
                      justify="left"), margin=4, minimum=60).pack(side="left", padx=(6, 4), fill="x", expand=True)
    if on_click is not None:
        bind_click(f, on_click)
    return f


def section(parent: tk.Misc, num: str, title: str) -> tk.Label:
    return tk.Label(parent, text=f"{num} · {title}", font=(FONT, 9, "bold"), fg=C["head"], bg=parent.cget("bg"), anchor="w")


def hint(parent: tk.Misc, text: str, color: str | None = None, bg: str | None = None, wrap: int = 520) -> tk.Label:
    return autowrap(tk.Label(parent, text=text, font=(FONT, 9), fg=color or C["blue"], bg=bg or C["hint_bg"], anchor="w",
                             justify="left", padx=8, pady=4, wraplength=wrap))


def stat_card(parent: tk.Misc, title: str, value: str, sub: str = "", color: str | None = None) -> tk.Frame:
    f = tk.Frame(parent, bg=C["card"], highlightbackground=C["line"], highlightthickness=1)
    tk.Label(f, text=title, font=(FONT, 8), fg=C["muted"], bg=C["card"], anchor="w").pack(fill="x", padx=10, pady=(8, 0))
    size = 14 if len(value) <= 11 else (12 if len(value) <= 16 else 10)
    tk.Label(f, text=value, font=(FONT, size, "bold"), fg=color or C["text"], bg=C["card"], anchor="w").pack(fill="x", padx=10)
    tk.Label(f, text=sub, font=(FONT, 8), fg=C["muted"], bg=C["card"], anchor="w").pack(fill="x", padx=10, pady=(0, 8))
    return f


def window_header(parent: tk.Misc, title: str, sub: str = "") -> tk.Frame:
    f = tk.Frame(parent, bg=C["card"], highlightbackground=C["line"], highlightthickness=1)
    tk.Label(f, text=title, font=(FONT, 12, "bold"), bg=C["card"], fg=C["text"]).pack(side="left", padx=14, pady=8)
    if sub:
        tk.Label(f, text=sub, font=(FONT, 9), bg=C["card"], fg=C["muted"]).pack(side="left", padx=4)
    return f


class Scroll(tk.Frame):
    """A vertically scrolling frame (mouse wheel when the pointer is over it)."""

    def __init__(self, master: tk.Misc, bg: str | None = None, **kw) -> None:
        super().__init__(master, bg=bg or C["bg"], **kw)
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0, bg=bg or C["bg"])
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg or C["bg"])
        self.inner.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vsb.grid(row=0, column=1, sticky="ns")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.bind("<Enter>", lambda _e: self._wheel(True))
        self.bind("<Leave>", lambda _e: self._wheel(False))

    def _wheel(self, on: bool) -> None:
        try:
            if on:
                self.canvas.bind_all("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-e.delta / 120) or (-1 if e.delta > 0 else 1), "units"))
                self.canvas.bind_all("<Button-4>", lambda _e: self.canvas.yview_scroll(-3, "units"))
                self.canvas.bind_all("<Button-5>", lambda _e: self.canvas.yview_scroll(3, "units"))
            else:
                self.canvas.unbind_all("<MouseWheel>")
                self.canvas.unbind_all("<Button-4>")
                self.canvas.unbind_all("<Button-5>")
        except tk.TclError:
            pass


def make_figure(w: float = 6.0, h: float = 3.6):
    from matplotlib.figure import Figure

    return Figure(figsize=(w, h), dpi=90)


def place_figure(fig, parent: tk.Misc) -> tk.Widget:
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

    try:
        fig.tight_layout()
    except Exception:
        pass
    cv = FigureCanvasTkAgg(fig, master=parent)
    cv.draw()
    w = cv.get_tk_widget()
    w._mpl_canvas = cv  # keep a reference
    return w
