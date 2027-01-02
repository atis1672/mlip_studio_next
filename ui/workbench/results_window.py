"""Workflow results (option 3A): every calculation type has its own page.

Left: structures and their steps. Right: the selected step's page — key numbers
as cards, the plots and tables that belong to that calculation, model-specific
outputs (magnetic moments, dipole, uncertainty) and the files written. Tables
export to CSV, plots to PNG / SVG / PDF.
"""
from __future__ import annotations

import csv
import json
import os
import re
import subprocess
import sys
import textwrap
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, font as tkfont, messagebox, ttk
from typing import Any, Callable

from services.i18n import decimals, i18n
from services.i18n.decimals import cell, shown
from services.i18n.i18n import t
from ui import plot_colours
from ui.icons import mix
from ui.workbench.ui_kit import C, FONT, MONO, Flow, Scroll, apply_style, autowrap, badge, button, card, hint, keep_layout, label, stat_card, window_header
from ui.textsize import fnt

try:
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    from matplotlib.figure import Figure
    from matplotlib.ticker import AutoLocator

    HAS_MPL = True
except Exception:  # pragma: no cover
    HAS_MPL = False

EV_K_TO_J_MOL_K = 96485.332  # eV/K per cell -> J/(mol·K) per mole of cells
BLUE, ORANGE, RED, GREEN, GREY = "#2459D6", "#B45309", "#C0392B", "#1E8E5A", "#5A6575"

CHART_MIN, ROWS_MIN = 170, 4                                     # smallest chart (px at 100 %) and table (rows) of a page that grows
WARN_LINES = 2                                                   # warnings shown in one line each while the list is folded


def open_folder(path: str) -> None:
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception:
        pass


def load_results(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


_MINUS_ZERO = re.compile(r"(?<![\w.,])-(0(?:[.,]0+)?)(?![\d.,]*\d|[eE][-+\d])")


def _zero(text: Any) -> Any:
    """"-0.0000" is only a rounded zero: written without the sign."""
    return _MINUS_ZERO.sub(r"\1", text) if isinstance(text, str) else text


def _fmt(v: Any, nd: int = 4) -> str:
    if v is None:
        return "—"
    if isinstance(v, bool):
        return t("c_bool_True") if v else t("c_bool_False")
    if isinstance(v, float):
        return "0" if v == 0 else f"{v:.{nd}g}" if abs(v) < 1e-3 or abs(v) >= 1e5 else f"{v:.{nd}f}".rstrip("0").rstrip(".")
    if isinstance(v, list) and len(v) <= 8:
        return ", ".join(_fmt(x, nd) for x in v)
    if isinstance(v, list):
        return t("r_n_values", n=len(v))
    return str(v)


def _yes(ok: bool, yes_key: str, no_key: str) -> tuple[str, str]:
    return ("✓ " + t(yes_key), C["good_fg"]) if ok else ("⚠ " + t(no_key), C["warn_fg"])


def _int_ticks(ax) -> None:
    from matplotlib.ticker import MaxNLocator

    ax.xaxis.set_major_locator(MaxNLocator(integer=True))


def _px(w: tk.Misc) -> float:
    """1.25 on a screen at 125 %."""
    try:
        return max(1.0, float(w.tk.call("tk", "scaling")) / 1.3333)
    except tk.TclError:
        return 1.0


def _own_height(w: tk.Misc) -> bool:
    """Inside a scrolling tab or a box that does not grow: a table or chart there keeps its own height."""
    while w is not None and not isinstance(w, StepPage):
        if getattr(w, "_fixed", False) or isinstance(w, Scroll):
            return True
        w = w.master
    return False


def _lab(x: str) -> str:
    return "Γ" if x == "G" else x


def _headline(step: dict) -> str:
    """The step's one line in the language of the window (the job wrote it in the language it ran in); jobs before stage 54 also wrote
    the volume of the empty box of a molecule there."""
    from services.calculators.mlip_worker import headline_in
    line = _zero(headline_in(i18n.get_language(), step))
    return line.split(", V = ")[0] if step.get("kind") == "molecule" and step.get("id") == "opt" else line


_LIMIT = re.compile(r"-(zengin|rich|fakir|poor)\b")
_LIMITS = {"element": "r_lim_element", "saf element": "r_lim_element", "pure element": "r_lim_element", "kendi μ değerleriniz": "r_lim_own", "your μ values": "r_lim_own"}


def _limit_name(name: str) -> str:
    """"Cu-zengin / Au-fakir" or "Cu-rich / Au-poor", whatever language the job wrote it in."""
    if name in _LIMITS:
        return t(_LIMITS[name])
    return _LIMIT.sub(lambda m: "-" + t("r_lim_rich" if m.group(1) in ("zengin", "rich") else "r_lim_poor"), name)


def _word(prefix: str, name: Any) -> str:
    """The name a job uses for a thing ("trajectory", "vinet") in words; one without words as it is."""
    key = f"{prefix}{name}"
    return str(name) if t(key) == key else t(key)


def _need(w: tk.Misc, px: float) -> int:
    """The width at which nothing in ``w`` is cut: tables with their columns, charts readable, texts that can wrap a few words wide."""
    if hasattr(w, "_need_w"):
        return w._need_w
    if isinstance(w, tk.Canvas):
        return int(260 * px)
    if isinstance(w, Flow):
        return max((i.winfo_reqwidth() for i in w.items), default=0) + 2 * w.pad
    kids = w.winfo_children()
    if isinstance(w, tk.Label) or not kids:
        return int(120 * px) if isinstance(w, tk.Label) and int(str(w.cget("wraplength"))) > 0 else (w.winfo_reqwidth() if kids or not isinstance(w, tk.Frame) else 0)
    if hasattr(w, "_cards_cols") or not all(k.winfo_class() == "Label" for k in kids) or len(kids) < 2:
        return max(_need(k, px) for k in kids) + (0 if isinstance(w, StepPage) else 8)
    return min(w.winfo_reqwidth(), sum(_need(k, px) for k in kids) + 12)


class StepPage(tk.Frame):
    """One step's page; the render_* functions fill it."""

    def __init__(self, master: tk.Misc, window: "WorkflowResultsWindow") -> None:
        super().__init__(master, bg=C["bg"])
        self.window = window
        self.step: dict = {}                                     # the saved step that the page shows
        self.figures: list[tuple[str, Any]] = []
        self.tables: list[tuple[str, list[str], list[list[Any]]]] = []
        self.shown: list[tuple[str, str, str]] = []              # what the cards say
        self.nb: ttk.Notebook | None = None
        self.strip: Flow | None = None                           # the names of the tabs in several lines

    # building blocks ---------------------------------------------------------
    @property
    def area(self) -> tk.Frame:
        """Main tab of the page (created on first use)."""
        if getattr(self, "_area", None) is None:
            self._area = self.tab(t("r_t_result"))
        return self._area

    def said(self, text: Any) -> str:
        """A text that the job wrote (a warning, an error, a note) in the language of the window."""
        from services.calculators.mlip_worker import said_in
        return said_in(i18n.get_language(), self.step, str(text or ""))

    def cards(self, items: list[tuple[str, str, str, str | None]], parent: tk.Misc | None = None) -> None:
        row = tk.Frame(parent or self, bg=C["bg"])
        row.pack(fill="x", pady=(0, 8))
        boxes = [stat_card(row, k, _zero(v), _zero(sub), col and plot_colours.tone(col)) for (k, v, sub, col) in items]
        self.shown += [(k, _zero(v), _zero(sub)) for (k, v, sub, _col) in items]
        row._cards_cols, row._cards_key = 0, None

        def _lay(_e=None):
            # as few lines as hold the cards whole, about the same number in each (a value is never cut)
            if not boxes or not row.winfo_exists():
                return
            req = [b.winfo_reqwidth() + 4 for b in boxes]
            width = row.winfo_width() if row.winfo_width() > 1 else max(req) * len(boxes)

            def lines(counts):
                out, at = [], 0
                for c in counts:
                    out.append(list(range(at, at + c)))
                    at += c
                return out
            for k in range(1, len(boxes) + 1):
                split = lines([len(boxes) // k + (i < len(boxes) % k) for i in range(k)])
                if all(sum(req[i] for i in ln) <= width for ln in split):
                    break
            even = all(max(req) * len(ln) <= width for ln in split)                 # equal widths where they fit, otherwise each as wide as it needs
            key = (tuple(map(len, split)), even)
            if key == row._cards_key:
                return
            row._cards_cols, row._cards_key = max(map(len, split)), key
            for old in row.winfo_children():
                if getattr(old, "_line", False):
                    old.destroy()
            for r, ln in enumerate(split):
                line = tk.Frame(row, bg=C["bg"])
                line._line = True
                line.pack(fill="x", pady=(0 if r == 0 else 4, 0))
                line.lower()
                for c, i in enumerate(ln):
                    boxes[i].grid(in_=line, row=0, column=c, sticky="nsew", padx=(0 if c == 0 else 4, 0))
                    line.columnconfigure(c, weight=1, uniform="s" if even else "")

        _lay()
        row.bind("<Configure>", _lay, add="+")

    def notebook(self) -> ttk.Notebook:
        if self.nb is None:
            self.nb = ttk.Notebook(self)
            self.nb.pack(fill="both", expand=True)
            self.nb.bind("<Configure>", lambda e: self._tab_row(e.width), add="+")
        return self.nb

    def _tab_row(self, width: int) -> None:
        """Every tab name whole: narrower tabs when they do not fit side by side, and with still too many of them a strip of names in two or more lines."""
        nb, st = self.nb, ttk.Style(self)
        names = [str(nb.tab(k, "text")) for k in nb.tabs()]
        meter, px = tkfont.Font(root=self, font=st.lookup("TNotebook.Tab", "font") or "TkDefaultFont"), _px(self)
        need = [sum(meter.measure(n) + 2 * int(pad * px) + 4 for n in names) for pad in (12, 5)]
        kind = "TNotebook" if need[0] <= width else "Many.TNotebook" if need[1] <= width else "Bare.TNotebook"
        if kind == "Many.TNotebook" and not st.configure("Many.TNotebook.Tab", "padding"):
            st.configure("Many.TNotebook.Tab", padding=(int(5 * px), int(6 * px)))       # once: every change of a style draws all windows again
        if str(nb.cget("style") or "TNotebook") != kind:
            nb.configure(style=kind)
        if (self.strip is not None) == (kind == "Bare.TNotebook"):
            return
        if self.strip is not None:
            self.strip.destroy()
            self.strip = None
            return
        self.strip = Flow(self, gap=0, pad=0, bg=C["bg"])
        self.strip.pack(fill="x", before=nb)
        self._tab_var = tk.StringVar(self, nb.select())
        for k, n in zip(nb.tabs(), names):
            self.strip.add(ttk.Radiobutton(self.strip, text=n, value=k, variable=self._tab_var, style="Tab.Toolbutton", command=lambda k=k: nb.select(k)))
        nb.bind("<<NotebookTabChanged>>", lambda _e: self.strip is not None and self._tab_var.set(nb.select()), add="+")

    def tab(self, title: str) -> tk.Frame:
        f = tk.Frame(self.notebook(), bg=C["bg"], padx=6, pady=6)
        self.notebook().add(f, text=title)
        return f

    def split(self, parent: tk.Misc, weights: tuple[int, int] = (3, 2)) -> tuple[tk.Frame, tk.Frame]:
        """Two parts side by side, or one under the other where the window is too narrow for both (the page scrolls then)."""
        g = tk.Frame(parent, bg=C["bg"])
        g.pack(fill="both", expand=True)
        a, b = tk.Frame(g, bg=C["bg"]), tk.Frame(g, bg=C["bg"])
        g._way = None

        def lay(_e=None):
            if not g.winfo_exists():
                return
            px, width = _px(g), g.winfo_width()
            na, nb = _need(a, px) + 5, _need(b, px) + 5
            wa = min(max(width * weights[0] // sum(weights), na), width - nb)       # the wished share, moved where one part needs more
            way = "one" if not (a.winfo_children() and b.winfo_children()) else "under" if width > 1 and na + nb > width else (wa, width - wa) if width > 1 else weights
            if way == g._way:
                return
            g._way = way
            beside = isinstance(way, tuple)
            for c in (0, 1):
                g.columnconfigure(c, weight=way[c] if beside else 1 - c, uniform="sp" if beside else "")
                g.rowconfigure(c, weight=1 if c == 0 or way == "under" else 0)
            a.grid(row=0, column=0, sticky="nsew", padx=(0, 5 if beside else 0))
            b.grid(row=0 if beside else 1, column=1 if beside else 0, sticky="nsew", padx=(5 if beside else 0, 0))
        lay()
        g.bind("<Configure>", lambda _e: g.after_idle(lay), add="+")
        return a, b

    def box(self, parent: tk.Misc, title: str, expand: bool = True) -> tk.Frame:
        o, b = card(parent, title)
        head = b.master.winfo_children()[0]
        if head is not b:                                        # a long title in a narrow box goes on in a second line
            head.configure(justify="left", wraplength=2000)
            autowrap(head, margin=2)
        o.pack(fill="both" if expand else "x", expand=expand, pady=(0, 8))
        b._fixed = not expand
        return b

    def figure(self, parent: tk.Misc, name: str, w: float = 6.4, h: float = 3.6):
        if not HAS_MPL:
            label(parent, t("r_no_plot")).pack()
            return None
        fig = Figure(figsize=(w, h), dpi=92)
        self.figures.append((name, fig))
        return fig

    def show(self, fig, parent: tk.Misc) -> None:
        if fig is None:
            return
        for ax in fig.axes:                                      # a long title beside a low chart: two or three lines
            text = ax.get_ylabel().replace("\n", " ")
            if len(text) > 16:
                n = min(3, -(-len(text) // 16))                  # the narrowest lines that make no more than n of them
                ax.set_ylabel(next((x for x in ("\n".join(textwrap.wrap(text, w, break_long_words=False, break_on_hyphens=False)) for w in range(len(text) // n, len(text) + 1)) if x.count("\n") < n), text))
            grid = ax.get_subplotspec()
            if grid is not None and grid.get_gridspec().ncols > 2 and isinstance(ax.xaxis.get_major_locator(), AutoLocator):
                ax.locator_params(axis="x", nbins=max(2, 6 - grid.get_gridspec().ncols))      # narrow charts: fewer numbers, so they do not touch
                ax.tick_params(axis="x", labelsize=8)
            leg = ax.get_legend()
            if leg is not None and len(leg.get_texts()) > 3 and hasattr(leg, "set_ncols") and leg.get_bbox_to_anchor().width:
                leg.set_ncols(2)                                 # a long list of names beside each other, so it stays inside the axes
        decimals.figure(fig)
        plot_colours.screen(fig)                                 # dark on the screen in the dark theme, saved black on white
        keep_layout(fig)
        cv = FigureCanvasTkAgg(fig, master=parent)
        w = cv.get_tk_widget()
        if not _own_height(parent):                              # grows with the window, but stays readable (the page scrolls then)
            def _least(_e=None):
                w.configure(width=200, height=int(CHART_MIN * _px(self)))
                if _e is not None:
                    self.window.refit()
            _least()
            w.bind("<Map>", _least, add="+")                     # matplotlib writes its own size there once, on a scaled screen
        w.pack(fill="both", expand=True)
        cv.draw()
        self.window.canvas = cv

    def table(self, parent: tk.Misc, name: str, cols: list[str], rows: list[list[Any]], widths: list[int] | None = None,
              height: int = 10, tags: list[str] | None = None, export: bool = True, short: list[str] | None = None) -> ttk.Treeview:
        """``short``: shorter headings for the screen; the saved CSV keeps ``cols``."""
        if export:
            self.tables.append((name, cols, rows))
        cols = short or cols
        rows = [[_zero(x) for x in r] for r in rows]
        says = [[cell(_fmt(x) if isinstance(x, (float, bool)) or x is None else x) for x in r] for r in rows]      # as the screen shows them
        words = [i == 0 or any(isinstance(r[i], str) and (r[i][:1].isalpha() or " " in r[i].strip() or len(r[i]) > 20) for r in rows[:50] if i < len(r)) for i in range(len(cols))]
        fr = tk.Frame(parent, bg=C["card"])
        fr.pack(fill="both", expand=True)
        ids = [f"c{i}" for i in range(len(cols))]
        shown = min(height, max(1, len(rows)))
        tv = ttk.Treeview(fr, columns=ids, show="headings", height=shown if _own_height(parent) else min(shown, ROWS_MIN), style="Kit.Treeview")
        head = tkfont.Font(root=self, font=fnt(FONT, 9, "bold"))
        gap = int(14 * _px(self)) + 4                                # the room a heading needs beside its text
        asked = []
        for i, c in enumerate(cols):
            asked.append(max(widths[i] if widths and i < len(widths) else 100, head.measure(c) + gap))
            tv.heading(ids[i], text=c, anchor="w" if words[i] else "e")       # texts begin at the left, numbers end at the right
            tv.column(ids[i], width=asked[i], anchor="w" if words[i] else "e", stretch=True)

        body = tkfont.Font(root=self, font=ttk.Style(self).lookup("Kit.Treeview", "font") or "TkDefaultFont")
        least = [max([head.measure(c) + gap] + [min(300, body.measure(str(r[i])) + 14) for r in says[:50] if i < len(r)])
                 for i, c in enumerate(cols)]
        tv._need_w = min(sum(least), int(420 * _px(self))) + 24       # what split() counts with: a wider table scrolls sideways

        def _cols(e):                                            # every heading whole: what is left is shared, and with nothing left the table
            spare = e.width - 4 - sum(least)                     # scrolls sideways
            for i in range(len(cols)):
                tv.column(ids[i], width=least[i] + int(max(0, spare) * asked[i] / sum(asked)), stretch=spare >= 0)
            # Whether the bar below is needed counts with the bar at the side, there or not. Otherwise each of the two bars could
            # call and dismiss the other without end at some window sizes, and the program stood still.
            tight = max(e.width, fr.winfo_width()) - sb.winfo_reqwidth() - 4 < sum(least)
            if tight and not xs.winfo_manager():
                xs.pack(side="bottom", fill="x", before=tv)
            elif not tight and xs.winfo_manager():
                xs.pack_forget()
        tv.bind("<Configure>", _cols, add="+")
        tv.tag_configure("warn", foreground=C["warn_fg"])
        tv.tag_configure("bad", foreground=C["red"])
        tv.tag_configure("best", background=C["sel"])
        for k, r in enumerate(says):
            tv.insert("", "end", values=r, tags=((tags[k],) if tags and tags[k] else ()))
        sb = ttk.Scrollbar(fr, orient="vertical", command=tv.yview)
        xs = ttk.Scrollbar(fr, orient="horizontal", command=tv.xview)

        def _bar(lo, hi):                                        # the bar shows whenever a row is out of view, also in a small window
            sb.set(lo, hi)
            out = float(lo) > 0 or float(hi) < 1
            if out and not sb.winfo_manager():
                sb.pack(side="right", fill="y", before=tv)
            elif not out and sb.winfo_manager():
                sb.pack_forget()
        tv.configure(yscrollcommand=_bar, xscrollcommand=xs.set)
        tv.pack(side="left", fill="both", expand=True)
        return tv

    def kv(self, parent: tk.Misc, rows: list[tuple[str, str]]) -> None:
        for k, v in rows:
            r = tk.Frame(parent, bg=C["card"])
            r.pack(fill="x", pady=1)
            name = tk.Label(r, text=k, font=fnt(FONT, 9), fg=C["muted"], bg=C["card"], anchor="w")
            name.pack(side="left")
            says = tk.Label(r, text=shown(_zero(v)), font=fnt(FONT, 9, "bold"), fg=C["text"], bg=C["card"], anchor="e", wraplength=420, justify="right")
            says.pack(side="right")
            r.bind("<Configure>", lambda e, name=name, says=says: says.configure(wraplength=max(100, e.width - name.winfo_reqwidth() - 10)), add="+")

    def note(self, parent: tk.Misc, text: str, warn: bool = False) -> None:
        hint(parent, text, C["warn_fg"] if warn else C["muted"], C["warn_bg"] if warn else C["bg"], wrap=760).pack(fill="x", pady=(6, 0))


    def warnings(self, items: list[str]) -> None:
        """One or two warnings in full. More: their count and the first ones on one line each, so the results below keep their
        room; the button shows all of them in full (and stays so for the next page)."""
        items = [shown(self.said(w)) for w in items]
        if len(items) <= 2:
            for w in items:
                self.note(self, "⚠ " + w, warn=True)
            return
        box = tk.Frame(self, bg=C["warn_bg"])
        box.pack(fill="x", pady=(6, 0))
        head = tk.Frame(box, bg=C["warn_bg"])
        head.pack(fill="x")
        tk.Label(head, text="⚠ " + t("r_warnings_n", n=len(items)), font=fnt(FONT, 9, "bold"), fg=C["warn_fg"], bg=C["warn_bg"], padx=8, pady=3).pack(side="left")
        more = tk.Button(head, font=fnt(FONT, 9, "underline"), fg=C["warn_fg"], bg=C["warn_bg"], activebackground=C["warn_bg"], activeforeground=C["warn_fg"], relief="flat",
                         bd=0, highlightthickness=0, cursor="hand2", padx=6, pady=1)
        more.pack(side="left", padx=(6, 0))
        body = tk.Frame(box, bg=C["warn_bg"])
        body.pack(fill="x", pady=(0, 4))
        font = fnt(FONT, 9)
        meter = tkfont.Font(root=self, font=font)
        lines: list[tk.Label] = []

        def fit(_e=None):
            if self.window.warnings_open:
                return
            room = body.winfo_width() - 34
            for lab, w in zip(lines, items):
                text = "• " + w
                if room > 80 and meter.measure(text) > room:
                    lo, hi = 0, len(text)
                    while lo < hi:                               # the longest beginning that fits with "…"
                        mid = (lo + hi + 1) // 2
                        lo, hi = (mid, hi) if meter.measure(text[:mid].rstrip() + "…") <= room else (lo, mid - 1)
                    text = text[:lo].rstrip() + "…"
                if lab.cget("text") != text:
                    lab.configure(text=text)

        def fill():
            for lab in lines:
                lab.destroy()
            lines.clear()
            opened = self.window.warnings_open
            more.configure(text=t("r_warnings_less") if opened else t("r_warnings_all"))
            for w in items if opened else items[:WARN_LINES]:
                lab = tk.Label(body, text="• " + w, font=font, fg=C["warn_fg"], bg=C["warn_bg"], anchor="w", justify="left", padx=16)
                lab.pack(fill="x", pady=(0, 2 if opened else 0))
                if opened:
                    autowrap(lab, margin=36)
                lines.append(lab)
            fit()

        def toggle():
            self.window.warnings_open = not self.window.warnings_open
            fill()
            self.after_idle(self.window.refit)
        more.configure(command=toggle)
        body.bind("<Configure>", fit, add="+")
        fill()


# --------------------------------------------------------------------------- renderers
def render_opt(p: StepPage, r: dict, step: dict) -> None:
    conv = bool(r.get("converged"))
    ctext, ccol = _yes(conv, "r_converged", "r_not_converged")
    items = [(t("r_c_final_e"), f"{r.get('final_energy_ev', 0):.5f} eV", t("r_c_per_atom", v=f"{r.get('energy_per_atom_ev', 0):.5f}"), BLUE),
             (t("r_c_delta_e"), f"{r.get('delta_e_ev', 0):+.4f} eV", t("r_c_from_start"), None),
             (t("r_c_fmax"), f"{r.get('fmax_ev_a', 0):.4f} eV/Å", ctext, ccol),
             (t("r_c_steps"), str(r.get("steps", "—")), t("r_c_fixed", n=r.get("n_fixed", 0)), None)]
    boxed = step.get("kind") == "molecule"                       # the cell is only an empty box: its volume says nothing about the molecule
    if r.get("volume_a3") is not None and not boxed:
        items.append((t("r_c_volume"), f"{r['volume_a3']:.3f} Å³", f"{r.get('delta_vol_pct', 0):+.2f} %", None))
    p.cards(items)
    a, b = p.split(p.area, (3, 2))
    steps = r.get("opt_steps") or []
    bx = p.box(a, t("r_b_convergence"))
    fig = p.figure(bx, "convergence", 6.2, 3.4)
    if fig is not None and steps:
        ax = fig.add_subplot(121)
        ax.plot([x["step"] for x in steps], [x["energy_ev"] for x in steps], "o-", ms=3, color=BLUE)
        ax.set_xlabel(t("r_ax_step"))
        ax.set_ylabel("E (eV)")
        ax2 = fig.add_subplot(122)
        ax2.semilogy([x["step"] for x in steps], [max(x["fmax_ev_a"], 1e-6) for x in steps], "o-", ms=3, color=ORANGE)
        ax2.set_xlabel(t("r_ax_step"))
        ax2.set_ylabel("fmax (eV/Å)")
        p.show(fig, bx)
    bb = p.box(b, (t("r_b_box") if boxed else t("r_b_cell")) if r.get("cell_lengths_a") else t("r_b_steps"))
    if r.get("cell_lengths_a"):
        L, A = r["cell_lengths_a"], r.get("cell_angles_deg", [0, 0, 0])
        p.table(bb, "cell", [t("r_col_param"), t("r_col_value")],
                [["a (Å)", f"{L[0]:.5f}"], ["b (Å)", f"{L[1]:.5f}"], ["c (Å)", f"{L[2]:.5f}"], ["α (°)", f"{A[0]:.3f}"],
                 ["β (°)", f"{A[1]:.3f}"], ["γ (°)", f"{A[2]:.3f}"], ["V (Å³)", f"{r['volume_a3']:.4f}"]]
                + [[f"{n} ({t('r_col_of_conv')}, {u})", f"{x:.{nd}f}"] for n, u, nd, x in zip("abcαβγ", ("Å",) * 3 + ("°",) * 3, (4,) * 3 + (3,) * 3, r.get("conventional_cell") or []) if nd == 4 or abs(x - 90) > 0.05]
                + ([] if boxed else [[t("r_space_group_tol" if r.get("space_group_symprec_a") else "r_space_group"), str(r.get("space_group", "—"))]])
                + ([[t("r_space_group_tight"), str(r["space_group_tight"])]] if r.get("space_group_tight") and not boxed else []), [140, 120])
    if steps:
        p.tables.append(("steps", [t("r_ax_step"), "E (eV)", "fmax (eV/Å)"], [[x["step"], x["energy_ev"], x["fmax_ev_a"]] for x in steps]))
        if not r.get("cell_lengths_a"):
            p.table(bb, "steps_view", [t("r_ax_step"), "E (eV)", "fmax (eV/Å)"],
                    [[x["step"], f"{x['energy_ev']:.5f}", f"{x['fmax_ev_a']:.4f}"] for x in steps], [60, 110, 100], 12, export=False)


def render_sp(p: StepPage, r: dict, step: dict) -> None:
    boxed = step.get("kind") == "molecule"                       # stress and pressure of an empty box around a molecule mean nothing
    items = [(t("r_c_energy"), f"{r.get('energy_ev', 0):.5f} eV", t("r_c_per_atom", v=f"{r.get('energy_per_atom_ev', 0):.5f}"), BLUE),
             (t("r_c_fmax"), f"{r.get('fmax_ev_a', 0):.4f} eV/Å", t("r_c_atom", n=r.get("fmax_atom", "—")), None)]
    if r.get("pressure_gpa") is not None and not boxed:
        items.append((t("r_c_pressure"), f"{r['pressure_gpa']:.3f} GPa", "−tr(σ)/3", None))
    p.cards(items)
    a, b = (p.area, p.area) if boxed else p.split(p.area, (1, 1))
    if r.get("stress_gpa") and not boxed:
        s = r["stress_gpa"]
        bb = p.box(a, t("r_b_stress"))
        p.table(bb, "stress", [t("r_col_comp"), "σ (GPa)"], [[n, f"{v:.4f}"] for n, v in zip(("xx", "yy", "zz", "yz", "xz", "xy"), s)], [120, 120])
        p.note(bb, t("r_axes_loaded"))
    pe = r.get("per_atom_energies_ev")
    if pe:
        bb = p.box(b, t("r_b_per_atom_e"))
        fig = p.figure(bb, "per_atom_energy", 5.0, 3.2)
        if fig is not None:
            ax = fig.add_subplot(111)
            ax.bar(range(1, len(pe) + 1), pe, color=BLUE)
            ax.set_xlabel(t("r_ax_atom"))
            ax.set_ylabel("E_i (eV)")
            p.show(fig, bb)
        p.tables.append(("per_atom_energy", [t("r_ax_atom"), "E_i (eV)"], [[i + 1, e] for i, e in enumerate(pe)]))


def render_eos(p: StepPage, r: dict, step: dict) -> None:
    p.cards([(t("r_c_v0"), f"{r['v0_a3']:.3f} Å³", t("r_c_per_atom_v", v=f"{r.get('v0_per_atom_a3', 0):.3f}"), BLUE),
             (t("r_c_b"), f"{r['bulk_modulus_gpa']:.1f} GPa", t("r_c_bulk_modulus"), None),
             ("B′", f"{r.get('b_prime', 0):.2f}", t("r_c_b_prime"), None),
             (t("r_c_e0"), f"{r.get('e0_ev', 0):.5f} eV", "", None),
             (t("r_c_eos_type"), _word("c_eos_type_", r.get("eos_type", "")), t({"relaxed": "r_c_shape_relaxed", "scaled": "r_c_shape_scaled"}.get(r.get("cell_shape"), "r_c_points"), n=len(r.get("volumes", []))), None)])
    a, b = p.split(p.area, (3, 2))
    bb = p.box(a, t("r_b_ev"))
    fig = p.figure(bb, "eos", 6.2, 3.6)
    if fig is not None:
        ax = fig.add_subplot(111)
        ax.plot(r["volumes"], r["energies"], "o", color=BLUE, label=t("r_lbl_mlip"))
        if r.get("fit_volumes"):
            ax.plot(r["fit_volumes"], r["fit_energies"], "-", color=BLUE, alpha=0.7, label=_word("c_eos_type_", r.get("eos_type", "")) or "fit")
        ax.axvline(r["v0_a3"], ls=":", color=GREY)
        ax.set_xlabel("V (Å³)")
        ax.set_ylabel("E (eV)")
        ax.legend(fontsize=8)
        p.show(fig, bb)
    bb = p.box(b, t("r_b_points"))
    pts = [[f"{v:.4f}", f"{e:.6f}"] for v, e in zip(r["volumes"], r["energies"])]
    p.table(bb, "eos_points", ["V (Å³)", "E (eV)"], pts, [110, 120], 14, export=False)
    cells = r.get("cells") or []                                 # the saved table also has the cell at each volume
    p.tables.append(("eos_points", ["V (Å³)", "E (eV)"] + ([f"{n} ({t('r_col_of_conv' if r.get('cells_of') == 'conventional' else 'r_col_of_loaded')}, {u})" for n, u in zip("abcαβγ", ("Å",) * 3 + ("°",) * 3)] if cells else []), [x + list(c) for x, c in zip(pts, cells)] if cells else pts))


def elastic_axes(r: dict) -> str:
    """Along which axes the elastic constants of a result stand."""
    if r.get("dimension") == "2D":
        return t("r_el_axes_2d")
    return crystal_axes_text(r, "r_el_axes_old")


def lattice_name(longname: str) -> str:
    """ASE's name of a Bravais lattice in the language of the window."""
    key = "lat_" + longname.replace(" ", "_").replace("-", "_")
    return longname if t(key) == key else t(key)


def crystal_axes_text(r: dict, old: str, edges: bool = False) -> str:
    """Along which axes a result stands; ``old``: what to say of a result that does not tell. ``edges``: a, b, c themselves, not x, y, z."""
    if r.get("c_axes") != "crystal":
        return t(("r_edges_cell" if edges else "r_el_axes_cell") if r.get("c_axes") == "cell" else old)
    rule, (a, b, c, al, be, ga) = r["c_axes_rule"], r["c_axes_cell"]
    dec = "," if i18n.get_language() == "tr" else "."
    num = lambda x, n: f"{x:.{n}f}".replace(".", dec)  # noqa: E731
    lengths = f"a = b = c = {num(a, 3)} Å" if max(a, b, c) - min(a, b, c) < 5e-4 else (f"a = b = {num(a, 3)} Å, c = {num(c, 3)} Å" if abs(a - b) < 5e-4 else f"a = {num(a, 3)} Å, b = {num(b, 3)} Å, c = {num(c, 3)} Å")
    angles = "".join(f", {n} = {num(x, 1)}°" for n, x in zip("αβγ", (al, be, ga)) if abs(x - 90) > 0.05)
    if edges:
        return t("r_edges", sg=r["c_axes_space_group"], cell=lengths + angles)
    return t("r_el_axes", w="x ∥ a, y ∥ b, z ∥ c" if rule == "abc" else t(f"r_el_axes_{rule}"), sg=r["c_axes_space_group"], cell=lengths + angles)


def render_elastic(p: StepPage, r: dict, step: dict) -> None:
    stable = bool(r.get("born_stable"))
    stxt, scol = _yes(stable, "r_stable", "r_unstable")
    if r.get("dimension") == "2D":
        p.cards([("C11", f"{r.get('c11_n_m', 0):.2f} N/m", "", BLUE), ("C22", f"{r.get('c22_n_m', 0):.2f} N/m", "", None),
                 ("C12", f"{r.get('c12_n_m', 0):.2f} N/m", "", None), ("C66", f"{r.get('c66_n_m', 0):.2f} N/m", "", None),
                 (t("r_c_young2d"), f"{_fmt(r.get('young_x_n_m'))} / {_fmt(r.get('young_y_n_m'))}", "x / y (N/m)", None),
                 (t("r_c_born"), stxt, "C11>0, C66>0, C11·C22>C12²", scol)])
        M, labels, unit = r["c2d_n_m"], r.get("labels", ["xx", "yy", "xy"]), "N/m"
    else:
        p.cards([("K (Hill)", f"{r.get('k_hill_gpa', r.get('k_voigt_gpa', 0)):.1f} GPa", t("r_c_bulk_modulus"), BLUE),
                 ("G (Hill)", f"{r.get('g_hill_gpa', r.get('g_voigt_gpa', 0)):.1f} GPa", t("r_c_shear_modulus"), None),
                 (t("r_c_young"), f"{_fmt(r.get('young_gpa'))} GPa", "", None), (t("r_c_poisson"), _fmt(r.get("poisson")), "ν", None),
                 (t("r_c_pugh"), _fmt(r.get("pugh_ratio")), t("r_c_pugh_sub"), None), (t("r_c_born"), stxt, t("r_c_born_sub"), scol)])
        M, labels, unit = r["c_gpa"], ["xx", "yy", "zz", "yz", "xz", "xy"], "GPa"
    a, b = p.split(p.area, (3, 2))
    bb = p.box(a, f"Cij ({unit})")
    g = tk.Frame(bb, bg=C["card"])
    g.pack(anchor="w")
    vmax = max(abs(x) for row in M for x in row) or 1.0
    for j, lb in enumerate(labels):
        tk.Label(g, text=lb, font=fnt(FONT, 9, "bold"), bg=C["card"], fg=C["muted"], width=7).grid(row=0, column=j + 1)
        tk.Label(g, text=lb, font=fnt(FONT, 9, "bold"), bg=C["card"], fg=C["muted"], width=4).grid(row=j + 1, column=0)
    for i in range(len(M)):
        for j in range(len(M)):
            v = M[i][j]
            v = 0.0 if abs(v) < 0.05 else v
            f = abs(v) / vmax
            shade = mix(C["card"], C["blue"], 0.29 if f > 0.6 else (0.18 if f > 0.25 else (0.08 if f > 0.05 else 0.0)))
            tk.Label(g, text=shown(f"{v:.1f}"), font=fnt(MONO, 9), bg=shade, fg=C["text"], width=7, relief="solid", bd=1).grid(row=i + 1, column=j + 1, padx=1, pady=1)
    g.update_idletasks()
    g._need_w = g.winfo_reqwidth()                               # its columns cannot get narrower
    p.tables.append(("cij", [f"Cij ({unit}). {elastic_axes(r)}"] + labels, [[labels[i]] + list(M[i]) for i in range(len(M))]))
    axes = label(bb, elastic_axes(r), 9, color=C["muted"], wrap=420)
    autowrap(axes).pack(fill="x", pady=(8, 0))

    def _copy() -> None:
        txt = "\n".join("\t".join(f"{x:.3f}" for x in row) for row in M)
        p.clipboard_clear()
        p.clipboard_append(txt)
        p.window.flash(t("r_copied"))

    button(bb, t("r_copy_matrix"), _copy, small=True).pack(anchor="w", pady=(8, 0))
    if r.get("dimension") != "2D":
        bb = p.box(b, t("r_b_vrh"))
        p.table(bb, "vrh", ["", "Voigt", "Reuss", "Hill"],
                [["K (GPa)", _fmt(r.get("k_voigt_gpa")), _fmt(r.get("k_reuss_gpa")), _fmt(r.get("k_hill_gpa"))],
                 ["G (GPa)", _fmt(r.get("g_voigt_gpa")), _fmt(r.get("g_reuss_gpa")), _fmt(r.get("g_hill_gpa"))]], [90, 90, 90, 90], 2)
        if r.get("eigenvalues_gpa"):
            autowrap(label(bb, t("r_eigenvalues") + ": " + ", ".join(f"{e:.1f}" for e in r["eigenvalues_gpa"]), 9, color=C["muted"],
                           wrap=420)).pack(fill="x", pady=(10, 0))
    else:
        bb = p.box(b, t("r_b_2d"))
        p.kv(bb, [(t("r_c_poisson") + " (xy)", _fmt(r.get("poisson_xy")))])
        p.note(bb, t("r_note_2d"))
        return
    render_engineering(p, p.tab(t("en_tab")), r, step)


def _signed(x: float | None, nd: int = 1) -> str:
    return "—" if x is None else _zero(f"{x:+.{nd}f}").replace("+0.0", "0.0").replace("-", "−")


def render_engineering(p: StepPage, tab: tk.Frame, r: dict, step: dict) -> None:
    """Debye temperature and approximate hardness from the same calculation, and the Materials Project's values for the same crystal beside them."""
    from core.reports import mp_elastic
    tab._fixed = True                                            # its parts keep their height; the page scrolls
    if not r.get("born_stable"):
        p.note(tab, t("en_unstable"), warn=True)
        return
    g = r.get("engineering")
    if not g:
        p.note(tab, t("en_old"))
        return
    found = step.get("_mp_elastic") or mp_elastic.load(step)
    beside = bool(found) and found.get("status") == "ok"
    a, b = p.split(tab, (3, 2))
    a.master.pack_configure(expand=False)                        # the list of entries follows directly
    bb = p.box(a, t("en_tab"), expand=False)
    rows, raw = [], []
    for key, unit, ours, theirs, diff, nd in mp_elastic.rows(r, found):
        name = t(key) + (f" ({unit})" if unit else "")
        show = lambda x, nd=nd: "—" if x is None else f"{x:.{nd}f}"  # noqa: E731
        rows.append([name, show(ours)] + ([show(theirs), _signed(diff)] if beside else []))
        raw.append([name, ours] + ([theirs, None if diff is None else round(diff, 2)] if beside else []))
    cols = [t("en_col_prop"), t("en_col_ours")] + ([f"{t('en_col_mp')} {found['match']}", t("en_col_diff")] if beside else [])
    p.table(bb, "engineering", cols, rows, [210, 90, 120, 90][:len(cols)], len(rows), export=False)
    p.tables.append(("engineering", cols[:2] + ([f"{cols[2]} (DFT, PBE)", cols[3]] if beside else []), raw))
    if g.get("hardness_chen_gpa") is None:
        p.note(bb, t("en_chen_neg", v=f"{g['hardness_chen_formula']:.1f}"), warn=True)
    if (r.get("pugh_ratio") or 0) > 1.75:
        p.note(bb, t("en_ductile", v=f"{r['pugh_ratio']:.2f}"), warn=True)
    p.note(bb, t("en_note_theta"))
    p.note(bb, t("en_note_hard"))
    _materials_project(p, b, r, step, found)
    if found and found.get("entries"):                           # over the whole width, under both parts
        why = lambda e: t("em_w_same" if e.get("elastic") else "em_w_same_no") if e["same"] else t("em_w_" + (e.get("why") or "sg"), dv=f"{abs(100 * e.get('dvol', 0.0)):.1f}")  # noqa: E731
        bb = p.box(tab, t("em_list"), expand=False)
        p.table(bb, "mp_entries", [t("em_l_id"), t("em_l_sg"), t("em_l_eh"), t("em_l_why")],
                [[e["id"], e["space_group"], "—" if e.get("e_hull") is None else f"{e['e_hull']:.3f}", why(e)] for e in found["entries"]], [90, 90, 110, 200], 6)


def _materials_project(p: StepPage, right: tk.Frame, r: dict, step: dict, found: dict | None) -> None:
    from core.reports import mp_elastic, mp_refs
    from services.calculators.mlip_worker import ENGINEERING_MAX_ATOMS
    bb = p.box(right, t("em_box"), expand=False)
    ours = mp_elastic.atoms_of(r)
    if ours is None:
        p.note(bb, t("em_large", n=ENGINEERING_MAX_ATOMS))
        return
    window, say = p.window, tk.StringVar(p, "")
    failed = step.get("_mp_error")
    if found:
        st, entry = found["status"], next((e for e in found.get("entries") or [] if e["id"] == found.get("match")), {})
        kw = dict(id=found.get("match", ""), f=found.get("formula", ""), sg=entry.get("space_group") or "—", n=found.get("n_entries", 0), dv=f"{abs(100 * entry.get('dvol', 0.0)):.1f}")
        if st == "bad":
            m = found.get("bad_moduli") or {}
            kw["why"] = t("em_bad_" + found.get("fault", "range"), k=f"{m.get('k_hill_gpa') or 0:.0f}", g=f"{m.get('g_hill_gpa') or 0:.0f}")
        p.note(bb, t("em_" + st, **kw), warn=st != "ok")
        if st == "ok":
            p.note(bb, t("em_from"))
            if found.get("warnings"):
                p.note(bb, t("em_warnings", w="; ".join(found["warnings"])), warn=True)
        p.note(bb, t("em_when_db", when=found.get("fetched", ""), db=found["db_version"]) if found.get("db_version") else t("em_when", when=found.get("fetched", "")))
    else:
        p.note(bb, t("em_intro", f=mp_elastic.formula_of(ours)))
    if failed:
        p.note(bb, t("em_failed", e=failed if t(failed) == failed else t(failed)), warn=True)
    key = tk.StringVar(p, mp_refs.load_key())
    if not key.get() or failed == "em_e_key":                    # the key of the structure search and of the competing phases; asked for only when there is none
        label(bb, t("em_key")).pack(fill="x", pady=(8, 2))
        box = ttk.Entry(bb, textvariable=key, show="•", width=12)
        box.pack(fill="x")
        box.bind("<Return>", lambda _e: get())
        p.note(bb, t("em_key_hint"))

    def get() -> None:
        if not key.get().strip():
            say.set(t("mp_no_key"))
            return
        go.configure(state="disabled")
        say.set(t("em_working"))
        window.fetch_elastic(step, r, key.get().strip())

    line = tk.Frame(bb, bg=C["card"])
    line.pack(fill="x", pady=(8, 0))
    go = button(line, t("em_again" if found else "em_get"), get, small=True)
    go.pack(side="left")
    said = tk.Label(line, textvariable=say, font=fnt(FONT, 9), fg=C["muted"], bg=C["card"], anchor="w", justify="left")
    said.pack(side="left", padx=(8, 0), fill="x", expand=True)
    autowrap(said, margin=2, minimum=80)
    if id(step) in window.mp_busy:
        go.configure(state="disabled")
        say.set(t("em_working"))
    if not found:
        return
    if found["status"] == "ok":
        p.note(bb, t("em_cite"))
        c = mp_elastic.constants(r, found)
        cb = p.box(right, t("em_c_box"), expand=False)
        if c:
            cols = [t("em_c_col"), t("en_col_ours"), f"{t('en_col_mp')} {found['match']}", t("en_col_diff")]
            p.table(cb, "mp_constants", cols, [[n, f"{x:.1f}", f"{y:.0f}", _signed(d)] for n, x, y, d in c], [70, 80, 110, 90], len(c), export=False)
            p.tables.append(("mp_constants", cols[:2] + [f"{cols[2]} (DFT, PBE)", cols[3]], [[n, round(x, 2), y, None if d is None else round(d, 2)] for n, x, y, d in c]))
            p.note(cb, t("em_c_note") + (" " + t("em_c_sign") if any(n in ("C14", "C15", "C16") for n, *_x in c) else ""))
        else:
            p.note(cb, t("em_c_no_" + found.get("c_why", "matrix")))


def render_phon(p: StepPage, r: dict, step: dict) -> None:
    stable = bool(r.get("dynamically_stable"))
    stxt, scol = _yes(stable, "r_stable", "r_unstable")
    note = t("r_c_no_imag") if stable else t("r_c_imag")
    if "dynamically_stable" in r and r["dynamically_stable"] is None:     # imaginary only between the q points that fit the supercell
        stxt, scol, note = t("r_undecided"), None, t("r_c_small_sc")
    mf = r.get("min_freq_thz", 0.0)
    mf = 0.0 if abs(mf) < 5e-4 else mf
    sc = r.get("supercell", [1, 1, 1])
    p.cards([(t("r_c_min_freq"), f"{mf:.3f} THz", t("r_c_min_freq_sub"), None), (t("r_c_dyn_stability"), stxt, note, scol),
             ("ZPE", f"{r.get('zpe_ev_per_cell', 0):.4f} eV", t("r_c_per_cell"), BLUE),
             ("F (300 K)", f"{_fmt(r.get('f_300k_ev'))} eV", t("r_c_vib_free"), None),
             ("Cv (300 K)", f"{(r.get('cv_300k_ev_k') or 0) * EV_K_TO_J_MOL_K:.1f} J/(mol·K)", t("r_c_supercell", s="×".join(map(str, sc))), None)])
    f1 = p.tab(t("r_t_bands_dos"))
    fig = p.figure(f1, "bands_dos", 9.6, 4.2)
    if fig is not None:
        gs = fig.add_gridspec(1, 4)
        ax = fig.add_subplot(gs[0, :3])
        x = r["band_x"]
        for bnd in zip(*r["band_thz"]):
            ax.plot(x, bnd, color=BLUE, lw=1)
        for xs in r.get("band_special_x", []):
            ax.axvline(xs, color=GREY, lw=0.5)
        ax.axhline(0, color="black", lw=0.5)
        ticks: list[list] = []
        for xs, lb in zip(r.get("band_special_x", []), r.get("band_labels", [])):
            if ticks and abs(ticks[-1][0] - xs) < 1e-6:          # the path jumps here: X|M, not one letter over the other
                ticks[-1][1] += "|" + _lab(lb) if _lab(lb) != ticks[-1][1] else ""
            else:
                ticks.append([xs, _lab(lb)])
        ax.set_xticks([x_ for x_, _l in ticks])
        ax.set_xticklabels([l_ for _x, l_ in ticks])
        ax.set_xlim(x[0], x[-1])
        ax.set_ylabel("ν (THz)")
        ax2 = fig.add_subplot(gs[0, 3], sharey=ax)
        ax2.fill_betweenx(r["dos_thz"], 0, r["dos"], color="#9DB6EE")
        ax2.set_xlabel("DOS")
        ax2.tick_params(labelleft=False)
        p.show(fig, f1)
    if r.get("band_lattice"):
        n = int(r.get("cells_per_primitive") or 1)
        p.note(f1, t("r_note_path", lat=lattice_name(r["band_lattice"])) + (" " + t("r_note_folded", n=n) if n > 1 else ""))
    f2 = p.tab(t("r_t_thermal"))
    T = r.get("temperatures_k", [])
    fig = p.figure(f2, "thermal", 9.6, 4.0)
    if fig is not None and T:
        ax = fig.add_subplot(131)
        ax.plot(T, r["free_energy_ev"], color=BLUE)
        ax.set_xlabel("T (K)")
        ax.set_ylabel("F (eV)")
        ax = fig.add_subplot(132)
        ax.plot(T, [v * EV_K_TO_J_MOL_K for v in r["entropy_ev_k"]], color=ORANGE)
        ax.set_xlabel("T (K)")
        ax.set_ylabel("S (J/mol·K)")
        ax = fig.add_subplot(133)
        ax.plot(T, [v * EV_K_TO_J_MOL_K for v in r["cv_ev_k"]], color=GREEN)
        ax.set_xlabel("T (K)")
        ax.set_ylabel("Cv (J/mol·K)")
        p.show(fig, f2)
    nb = len(r["band_thz"][0]) if r.get("band_thz") else 0
    p.tables.append(("bands", ["x"] + [f"branch_{i + 1}_THz" for i in range(nb)], [[x] + list(e) for x, e in zip(r.get("band_x", []), r.get("band_thz", []))]))
    p.tables.append(("dos", ["nu_THz", "DOS"], [list(z) for z in zip(r.get("dos_thz", []), r.get("dos", []))]))
    p.tables.append(("thermal", ["T_K", "F_eV", "S_eV_K", "Cv_eV_K"], [list(z) for z in zip(T, r.get("free_energy_ev", []), r.get("entropy_ev_k", []), r.get("cv_ev_k", []))]))


def render_qha(p: StepPage, r: dict, step: dict) -> None:
    Tr, ax_ref = r["t_ref_k"], r["alpha_axes_ref_1e6_k"]
    at = t("r_c_at_t", t=Tr)
    sp = r.get("alpha_spread_ref_1e6_k")
    one = max(ax_ref) - min(ax_ref) < 0.02
    p.cards([(t("r_c_alpha_v"), f"{r['alpha_v_ref_1e6_k']:.2f}·10⁻⁶ 1/K", at + ("" if sp is None else " · " + t("r_c_alpha_spread", v=sp)), BLUE),
             (t("r_c_alpha_l"), f"{ax_ref[0]:.2f}·10⁻⁶" if one else " / ".join(f"{x:.2f}" for x in ax_ref), "1/K" if one else "10⁻⁶ 1/K", None),
             (t("r_c_v_t"), f"{r['v_ref_a3']:.3f} Å³", t("r_c_v_static", v=r["v_static_a3"]) if r.get("v_static_a3") else at, None),
             (t("r_c_bt"), f"{r['b_t_ref_gpa']:.1f} GPa", t("r_c_bs", v=r["b_s_ref_gpa"]), None),
             (t("r_c_cp"), f"{r['cp_ref_j_mol_k']:.2f} J/(mol·K)", t("r_c_per_fu", f=r.get("formula", "")), None),
             (t("r_c_gruneisen"), f"{r['gruneisen_ref']:.2f}", at, None)])
    T = r["temperatures_k"]
    f1 = p.tab(t("r_t_qha_alpha"))
    fig = p.figure(f1, "qha_expansion", 9.6, 4.0)
    if fig is not None:
        ax = fig.add_subplot(131)
        ax.plot(T, r["alpha_v_1e6_k"], color=BLUE)
        ax.axhline(0, color=GREY, lw=0.5)
        ax.set_xlabel("T (K)")
        ax.set_ylabel("α_V (10⁻⁶ 1/K)")
        ax = fig.add_subplot(132)
        cols = list(zip(*r["alpha_axes_1e6_k"]))
        for k, (n, c) in enumerate(zip("abc", (BLUE, ORANGE, GREEN))):
            if one and k:
                break
            ax.plot(T, cols[k], color=c, label="a = b = c" if one else n)
        ax.set_xlabel("T (K)")
        ax.set_ylabel("α (10⁻⁶ 1/K)")
        ax.legend(fontsize=8)
        ax = fig.add_subplot(133)
        ax.plot(T, r["volume_a3"], color=BLUE)
        ax.set_xlabel("T (K)")
        ax.set_ylabel("V (Å³)")
        p.show(fig, f1)
    p.note(f1, crystal_axes_text(r, "r_edges_old", edges=True))
    f2 = p.tab(t("r_t_qha_thermo"))
    fig = p.figure(f2, "qha_thermo", 9.6, 4.0)
    if fig is not None:
        ax = fig.add_subplot(131)
        ax.plot(T, r["cp_j_mol_k"], color=BLUE, label="C_p")
        ax.plot(T, r["cv_j_mol_k"], color=ORANGE, label="C_V")
        ax.set_xlabel("T (K)")
        ax.set_ylabel("J/(mol·K)")
        ax.legend(fontsize=8)
        ax = fig.add_subplot(132)
        ax.plot(T, r["b_t_gpa"], color=BLUE, label="B_T")
        ax.plot(T, r["b_s_gpa"], color=ORANGE, label="B_S")
        ax.set_xlabel("T (K)")
        ax.set_ylabel("B (GPa)")
        ax.legend(fontsize=8)
        ax = fig.add_subplot(133)
        ax.plot(T, [float("nan") if g is None else g for g in r["gruneisen"]], color=GREEN)
        ax.set_xlabel("T (K)")
        ax.set_ylabel("γ")
        p.show(fig, f2)
    f3 = p.tab(t("r_t_qha_fv"))
    p.note(f3, t("r_note_qha_fv"))
    fig = p.figure(f3, "qha_fv", 9.6, 4.0)
    fv = r.get("fv") or {}
    if fig is not None and fv.get("curves"):
        ax = fig.add_subplot(111)
        n = max(1, len(fv["curves"]) - 1)
        nat = max(1, int(r.get("natoms_cell") or 1))
        for i, c in enumerate(fv["curves"]):
            col = (0.18 + 0.7 * i / n, 0.38 - 0.1 * i / n, 0.85 - 0.65 * i / n)
            ax.plot(fv["volumes"], [y / nat for y in c["f"]], color=col, lw=1.2, label=f"{c['t']:g} K")
            ax.plot(fv["point_volumes"], [y / nat for y in c["points"]], "o", ms=3, color=col)
            if c["t"] in T:
                v = r["volume_a3"][T.index(c["t"])]
                if fv["volumes"][0] <= v <= fv["volumes"][-1]:
                    j = min(range(len(fv["volumes"])), key=lambda q: abs(fv["volumes"][q] - v))
                    ax.plot([v], [c["f"][j] / nat], "x", ms=7, color="black")
        ax.set_xlabel("V (Å³)")
        ax.set_ylabel("F (eV/atom)")
        ax.legend(fontsize=8, loc="center left", bbox_to_anchor=(1.0, 0.5))
        p.show(fig, f3)
    f4 = p.tab(t("r_t_qha_table"))
    a, b = p.split(f4, (3, 2))
    bb = p.box(a, t("r_t_qha_alpha"))
    head = ["T (K)", "V (Å³)", "α_V", "α_a", "α_b", "α_c", "C_p", "B_T"]
    rows = [[f"{x:g}", f"{v:.4f}", f"{q:.3f}"] + [f"{y:.3f}" for y in ax3] + [f"{c:.3f}", f"{bt:.2f}"]
            for x, v, q, ax3, c, bt in zip(T, r["volume_a3"], r["alpha_v_1e6_k"], r["alpha_axes_1e6_k"], r["cp_j_mol_k"], r["b_t_gpa"])]
    p.table(bb, "qha", ["T (K)", "V (Å³)", "alpha_V (1e-6/K)", "alpha_a (1e-6/K)", "alpha_b (1e-6/K)", "alpha_c (1e-6/K)", "Cp (J/mol/K)", "B_T (GPa)"], rows,
            [58, 78, 66, 60, 60, 60, 66, 66], 12, short=head)
    bb = p.box(b, t("ss_sec_qha_volumes"))
    p.table(bb, "qha_volumes", ["V (Å³)", "E (eV)", t("r_col_lowest"), t("r_col_used")],
            [[f"{v:.4f}", f"{e:.6f}", f"{m:.2f}", "✓" if u else "–"] for v, e, m, u in zip(r["volumes_a3"], r["energies_ev"], r["min_freq_thz"], r["used"])], [80, 100, 100, 80], 12)


def _kappa(x: float) -> str:
    """A mesh that is far too coarse gives numbers with fifty digits."""
    return f"{x:.3f}" if abs(x) < 1e6 else f"{x:.3g}"


def render_bte(p: StepPage, r: dict, step: dict) -> None:
    Tr = r["t_ref_k"]
    ax3 = [r["kappa_xx_ref_w_mk"], r["kappa_yy_ref_w_mk"], r["kappa_zz_ref_w_mk"]]
    one = max(ax3) - min(ax3) < 0.005 * max(ax3)
    full = r.get("solution") == "lbte"
    cards = [(t("r_c_kappa"), f"{r['kappa_ref_w_mk']:.2f} W/(m·K)", t("r_c_at_t", t=Tr) + (" · " + t("r_c_kappa_rta", v=r["kappa_rta_ref_w_mk"]) if full else ""), BLUE)]
    if not one:
        cards.append((t("r_c_kappa_axes"), " / ".join(f"{x:.2f}" for x in ax3), "W/(m·K)", None))
    cards += [(t("r_c_solution"), "LBTE" if full else "RTA", t("r_c_bte_mesh", m=r.get("mesh_final", "").replace("x", "×")), None),
              (t("r_c_mfp"), f"{r['mfp_half_nm']:.1f} nm", t("r_c_mfp_sub"), None)]
    if r.get("mesh_change_pct") is not None:
        cards.append((t("r_c_mesh_change"), f"{r['mesh_change_pct']:+.1f} %", t("r_c_mesh_change_sub"), C["good_fg"] if abs(r["mesh_change_pct"]) <= 5 else C["warn_fg"]))
    cuts = r.get("cutoff_convergence") or []
    if r.get("cutoff_change_pct") is not None and len(cuts) >= 2:
        cards.append((t("r_c_cut_change"), f"{r['cutoff_change_pct']:+.1f} %", t("r_c_cut_change_sub", r=cuts[-2]["cutoff_a"]), C["good_fg"] if abs(r["cutoff_change_pct"]) <= 15 else C["warn_fg"]))
    p.cards(cards)
    T = r["temperatures_k"]
    k = list(zip(*r["kappa_w_mk"]))
    kr = list(zip(*r["kappa_rta_w_mk"]))
    f1 = p.tab("κ(T)")
    fig = p.figure(f1, "kappa_t", 9.6, 4.0)
    if fig is not None:
        for j, log in enumerate((False, True)):
            ax = fig.add_subplot(1, 2, j + 1)
            for i, (n, c) in enumerate(zip(("xx", "yy", "zz"), (BLUE, ORANGE, GREEN))):
                if one and i:
                    break
                ax.plot(T, k[i], "-o", ms=3, color=c, label=("κ" if one else f"κ_{n}") + (" (LBTE)" if full else " (RTA)"))
                if full:                                                 # one entry for the dashed lines: a longer list would squeeze a low chart
                    ax.plot(T, kr[i], "--", lw=1, color=c, label="RTA" if i == (0 if one else 2) else "_")
            ax.set_xlabel("T (K)")
            ax.set_ylabel("κ (W/(m·K))")
            if log:
                ax.set_xscale("log")
                ax.set_yscale("log")
            else:
                ax.set_ylim(bottom=0)
                ax.legend(fontsize=8)
        p.show(fig, f1)
    axes = crystal_axes_text(r, "r_axes_old")
    p.note(f1, axes)
    f2 = p.tab(t("r_t_bte_modes"))
    fig = p.figure(f2, "kappa_modes", 9.6, 4.0)
    acc, sp, mo = r["accumulation"], r["spectral"], r["modes"]
    if fig is not None:
        ax = fig.add_subplot(131)
        ax.fill_between(sp["freq_thz"], 0, sp["kappa"], step="mid", color="#9DB6EE")
        ax.set_xlabel("ν (THz)")
        ax.set_ylabel("κ(ν) (W/(m·K·THz))")
        ax = fig.add_subplot(132)
        ax.semilogx(acc["mfp_nm"], acc["share"], color=BLUE)
        ax.axvline(r["mfp_half_nm"], color=GREY, lw=0.7, ls=":")
        ax.set_ylim(0, 1.02)
        ax.set_xlabel(t("r_bte_path"))
        ax.set_ylabel(t("r_bte_share"))
        ax = fig.add_subplot(133)
        ax.semilogy(mo["freq_thz"], mo["lifetime_ps"], ".", ms=2, color=BLUE)
        ax.set_xlabel("ν (THz)")
        ax.set_ylabel(t("r_bte_life"))
        p.show(fig, f2)
    f3 = p.tab(t("r_t_bte_conv"))
    a, b = p.split(f3, (1, 1))
    bb = p.box(a, t("r_b_bte_mesh", t=Tr))
    p.table(bb, "kappa_mesh", [t("r_col_mesh"), "xx", "yy", "zz", t("r_col_time_s")],
            [["×".join(map(str, c["mesh"]))] + [_kappa(x) for x in c["kappa"][:3]] + [f"{c['seconds']:g}"] for c in r["mesh_convergence"]], [84, 66, 66, 66, 72], 6)
    bb = p.box(b, t("r_b_bte_cut"))
    p.table(bb, "kappa_cutoff", [t("r_col_cutoff"), "κ (W/(m·K))"], [[t("r_bte_full") if c["cutoff_a"] is None else f"{c['cutoff_a']:g}", _kappa(c["kappa"])] for c in cuts], [100, 120], 6)
    f4 = p.tab(t("r_t_qha_table"))
    names = ["xx", "yy", "zz", "yz", "xz", "xy"]
    rows = [[f"{x:g}"] + [f"{0.0 if abs(y) < 5e-5 else y:.3f}" for y in row] for x, row in zip(T, r["kappa_w_mk"])]
    p.table(f4, "kappa", ["T (K)"] + [f"kappa_{n} (W/m/K)" for n in names], rows, [70] + [84] * 6, 12, short=["T (K)"] + [f"κ_{n}" for n in names])
    p.note(f4, axes)


def render_freq(p: StepPage, r: dict, step: dict, ts_expected: bool = False) -> None:
    f = r.get("frequencies_cm1", [])
    n_imag = int(r.get("n_imag", 0))
    if ts_expected:
        good = n_imag == 1
        sub = t("r_c_ts_expect_ok") if good else t("r_c_ts_expect")
    else:
        good = n_imag == 0
        sub = t("r_c_min_expect_ok") if good else t("r_c_min_expect")
    imag = ", ".join(f"{abs(x):.0f}i" for x in r.get("imag_cm1", [])[:4])
    p.cards([("ZPE", f"{r.get('zpe_ev', 0):.4f} eV", t("r_c_atoms_n", n=len(r.get("indices", []))), BLUE),
             (t("r_c_n_imag"), str(n_imag) + (f"  ({imag} cm⁻¹)" if imag else ""), sub, C["good_fg"] if good else C["warn_fg"]),
             ("U_vib", f"{_fmt(r.get('u_vib_ev'))} eV", f"T = {_fmt(r.get('temperature_k'))} K", None),
             ("S_vib", f"{(r.get('s_vib_ev_k') or 0) * 1000:.4f} meV/K", "", None),
             ("F_vib", f"{_fmt(r.get('f_vib_ev'))} eV", "U − TS", None)])
    a, b = p.split(p.area, (3, 2))
    bb = p.box(a, t("r_b_modes"))
    fig = p.figure(bb, "modes", 6.2, 3.4)
    if fig is not None:
        ax = fig.add_subplot(111)
        ax.bar(range(1, len(f) + 1), f, color=[RED if v < 0 else BLUE for v in f])
        ax.axhline(0, color="black", lw=0.5)
        ax.set_xlabel(t("r_ax_mode"))
        ax.set_ylabel("ν (cm⁻¹)")
        ax.set_title(t("r_ax_imag_neg"), fontsize=8, loc="left")
        p.show(fig, bb)
    bb = p.box(b, t("r_b_mode_table"))
    p.table(bb, "modes", [t("r_ax_mode"), "ν (cm⁻¹)", "meV"], [[i + 1, f"{v:.1f}" if v >= 0 else f"{-v:.1f}i", f"{abs(v) / 8.0655:.2f}"] for i, v in enumerate(f)],
            [60, 100, 80], 14, tags=["bad" if v < 0 else "" for v in f])


def render_ir(p: StepPage, r: dict, step: dict) -> None:
    f, I = r.get("frequencies_cm1", []), r.get("intensities", [])
    k = max(range(len(I)), key=lambda i: I[i]) if I else None
    p.cards([(t("r_c_modes"), str(len(f)), "", None),
             (t("r_c_strongest"), f"{f[k]:.0f} cm⁻¹" if k is not None else "—", f"I = {I[k]:.3g} {r.get('intensity_unit', '')}" if k is not None else "", BLUE),
             (t("r_c_width"), f"{_fmt(r.get('width_cm1'))} cm⁻¹", "Lorentz", None)])
    a, b = p.split(p.area, (3, 2))
    bb = p.box(a, t("r_b_spectrum"))
    fig = p.figure(bb, "ir_spectrum", 6.2, 3.4)
    if fig is not None:
        ax = fig.add_subplot(111)
        ax.plot(r["spectrum_x"], r["spectrum_y"], color=BLUE)
        ax.set_xlabel("ν (cm⁻¹)")
        ax.set_ylabel(r.get("intensity_unit", "I"))
        ax.invert_xaxis()
        p.show(fig, bb)
    bb = p.box(b, t("r_b_mode_table"))
    p.table(bb, "ir_modes", [t("r_ax_mode"), "ν (cm⁻¹)", "I"], [[i + 1, f"{v:.1f}" if v > -0.05 else f"{-v:.1f}i", f"{w:.4g}"] for i, (v, w) in enumerate(zip(f, I))], [60, 100, 100], 14)
    p.tables.append(("ir_spectrum", ["nu_cm1", "I"], [list(z) for z in zip(r.get("spectrum_x", []), r.get("spectrum_y", []))]))


def render_neb(p: StepPage, r: dict, step: dict) -> None:
    ts = r.get("ts_check") or {}
    conv = bool(r.get("converged"))
    ctext, ccol = _yes(conv, "r_converged", "r_not_converged")
    n_imag = ts.get("n_imag")
    tsv = (t("r_c_imag_n", n=n_imag), C["good_fg"] if n_imag == 1 else C["warn_fg"]) if n_imag is not None else ("—", None)
    p.cards([(t("r_c_ea_fwd"), f"{r['barrier_forward_ev']:.3f} eV", "IS → TS", BLUE),
             (t("r_c_ea_back"), f"{r.get('barrier_backward_ev', 0):.3f} eV", "FS → TS", None),
             (t("r_c_de"), f"{r['reaction_energy_ev']:+.3f} eV", "FS − IS", None),
             (t("r_c_ts_image"), f"{r.get('ts_image', '—')} / {len(r.get('energies_ev', [])) - 1}", t("r_c_highest"), None),
             (t("r_c_ts_check"), tsv[0], t("r_c_ts_expect"), tsv[1]),
             (t("r_c_convergence"), ctext, " · ".join(x for x in (str(r.get("method", "")), t("r_c_fixed", n=r["n_fixed"]) if r.get("n_fixed") else "") if x), ccol)])
    a, b = p.split(p.area, (3, 2))
    bb = p.box(a, t("r_b_profile"))
    fig = p.figure(bb, "neb_profile", 6.2, 3.6)
    if fig is not None:
        ax = fig.add_subplot(111)
        if r.get("path_a"):
            if r.get("fit_path_a"):
                ax.plot(r["fit_path_a"], r["fit_energy_ev"], "-", color=BLUE)
            ax.plot(r["path_a"], r["energies_ev"], "o", color=BLUE)
            ti = r.get("ts_image")
            if ti is not None and ti < len(r["path_a"]):
                ax.plot([r["path_a"][ti]], [r["energies_ev"][ti]], "o", ms=10, mfc="none", mec=RED, mew=2)
            ax.set_xlabel(t("r_ax_reaction"))
        else:
            ax.plot(range(len(r["energies_ev"])), r["energies_ev"], "o-", color=BLUE)
            ax.set_xlabel(t("r_ax_image"))
        ax.axhline(0, color=GREY, lw=0.6)
        ax.set_ylabel("E − E(IS) (eV)")
        ax.margins(y=0.14)                                       # the ring around the highest image stays inside
        p.show(fig, bb)
    bb = p.box(b, t("r_b_images"))
    path = r.get("path_a") or list(range(len(r["energies_ev"])))
    rows = [[f"{i}" + (" (TS)" if i == r.get("ts_image") else ""), f"{s:.3f}", f"{e:.4f}"] for i, (s, e) in enumerate(zip(path, r["energies_ev"]))]
    p.table(bb, "neb_images", [t("r_ax_image"), t("r_col_path"), "E (eV)"], rows, [90, 90, 90], 12,
            tags=["best" if i == r.get("ts_image") else "" for i in range(len(rows))])
    p.note(bb, t("ss_note_mlip_barrier"), warn=True)


def render_ts(p: StepPage, r: dict, step: dict) -> None:
    ts = r.get("ts_check") or {}
    conv = bool(r.get("converged"))
    ctext, ccol = _yes(conv, "r_converged", "r_not_converged")
    n_imag = ts.get("n_imag")
    imag = ", ".join(f"{abs(x):.0f}i" for x in ts.get("imag_cm1", [])[:3])
    p.cards([(t("r_c_energy"), f"{r.get('energy_ev', 0):.5f} eV", "", BLUE),
             (t("r_c_fmax"), f"{r.get('fmax_ev_a', 0):.4f} eV/Å", ctext, ccol),
             (t("r_c_curvature"), _fmt(r.get("curvature")), t("r_c_curv_sub"), None),
             (t("r_c_initial_mode"), str(r.get("initial_mode", "—")), "", None),
             (t("r_c_ts_check"), t("r_c_imag_n", n=n_imag) if n_imag is not None else "—", imag + (" cm⁻¹" if imag else ""),
              C["good_fg"] if n_imag == 1 else C["warn_fg"])])
    bb = p.box(p.area, t("r_b_result"), expand=False)
    p.note(bb, t("r_note_ts"))


def render_ads(p: StepPage, r: dict, step: dict) -> None:
    best = str(r.get("best_site", ""))
    name, _, nb = best.partition(" ")
    ref = str(r.get("reference", "")).replace("1·", "").replace(" - ", " − ")
    p.cards([(t("r_c_best_site"), name, nb.strip("()"), BLUE),
             ("E_ads", f"{r.get('best_e_ads_ev', 0):.3f} eV", t("r_c_at_best"), None),
             (t("r_c_sites_tried"), str(r.get("n_sites", 0)), "", None),
             (t("r_c_reference", a=r.get("adsorbate", "")), ref, f"E_ref = {_fmt(r.get('e_ref_ev'))} eV", None),
             (t("r_c_slab"), f"{r.get('slab_natoms', '—')} {t('ui_atoms')}", f"E = {_fmt(r.get('e_slab_ev'))} eV", None)])
    a, b = p.split(p.area, (3, 2))
    sites = r.get("sites", [])
    bb = p.box(a, t("r_b_sites"))
    rows = [[s["site"], f"{s['e_ads_ev']:.3f}", f"{s.get('height_a', 0):.2f}", f"{s.get('lateral_shift_a', 0):.2f}",
             "✓" if s.get("converged") else "⚠"] for s in sites]
    tags = ["warn" if s.get("lateral_shift_a", 0) > 1.0 else ("best" if s["site"] == best else "") for s in sites]
    p.table(bb, "sites", [t("ss_ads_site"), "E_ads (eV)", t("r_col_height"), t("r_col_shift"), t("r_col_conv")], rows, [170, 80, 95, 110, 80], 12, tags)
    p.note(bb, t("r_note_shift"))
    bb = p.box(b, t("r_b_compare"))
    fig = p.figure(bb, "sites", 4.6, 3.4)
    if fig is not None and sites:
        ax = fig.add_subplot(111)
        names = [s["site"].split(" ")[0] for s in sites][::-1]
        ax.barh(names, [s["e_ads_ev"] for s in sites][::-1], color=[ORANGE if s.get("lateral_shift_a", 0) > 1.0 else BLUE for s in sites][::-1])
        ax.axvline(0, color="black", lw=0.5)
        ax.set_xlabel("E_ads (eV)")
        p.show(fig, bb)


def render_surf(p: StepPage, r: dict, step: dict) -> None:
    p.cards([("γ", f"{r.get('gamma_j_m2', 0):.3f} J/m²", f"{r.get('gamma_ev_a2', 0):.5f} eV/Å²", BLUE),
             (t("r_c_area"), f"{r.get('area_a2', 0):.3f} Å²", "", None),
             (t("r_c_slab"), f"{r.get('slab_natoms', '—')} {t('ui_atoms')}", f"E = {_fmt(r.get('e_slab_ev'))} eV", None),
             (t("r_c_bulk_units"), _fmt(r.get("n_bulk_units")), f"E_bulk/atom = {_fmt(r.get('e_bulk_per_atom_ev'))} eV", None)])
    bb = p.box(p.area, t("r_b_formula"), expand=False)
    autowrap(label(bb, "γ = (E_slab − n · E_bulk/atom) / (2A)", 11, True), 2).pack(fill="x")
    p.note(bb, t("r_note_surf"))


def render_vac(p: StepPage, r: dict, step: dict) -> None:
    p.cards([(t("r_c_vac_e"), f"{r.get('e_vacancy_ev', 0):.3f} eV", f"{r.get('removed_element', '')} {r.get('removed_index', '')}", BLUE),
             ("μ", f"{_fmt(r.get('mu_ev'))} eV", p.said(r.get("mu_source")), None),
             (t("r_c_host"), f"{r.get('host_natoms', '—')} {t('ui_atoms')}", "", None),
             (t("r_c_perfect"), f"{_fmt(r.get('e_perfect_ev'))} eV", t("r_c_defect", v=_fmt(r.get("e_defect_ev"))), None)])
    bb = p.box(p.area, t("r_b_formula"), expand=False)
    autowrap(label(bb, "E_vac = E(defect) − E(perfect) + μ", 11, True), 2).pack(fill="x")
    p.note(bb, t("r_note_vac"))


def render_defect(p: StepPage, r: dict, step: dict) -> None:
    """Neutral point-defect formation energy over the chemical-potential limits (stage 34)."""
    ch = " ".join(f"{e}{v:+d}" for e, v in (r.get("change") or {}).items())
    p.cards([(t("r_c_def_range"), f"{_fmt(r.get('e_f_min_ev'))} … {_fmt(r.get('e_f_max_ev'))}", "eV", BLUE),
             (t("r_c_def_mu0"), f"{_fmt(r.get('e_f_elements_ev'))} eV", "Δμ = 0", None),
             (t("r_c_def_change"), ch or "—", t("r_c_def_atoms", h=r.get("host_natoms", "—"), d=r.get("defect_natoms", "—")), None),
             (t("r_c_def_host_dh"), f"{_fmt(r.get('host_formation_ev_atom'))}", "eV/" + t("r_atom_short"), None)])
    rows = []
    els = sorted({e for x in r.get("limits") or [] for e in x["dmu"]})
    for x in r.get("limits") or []:
        rows.append([_limit_name(x["limit"])] + [x["dmu"].get(e) for e in els] + [x["e_f_ev"]])
    bb = p.box(p.area, t("r_b_def_limits"))
    p.table(bb, "defect_limits", [t("r_col_limit")] + [f"Δμ({e}) eV" for e in els] + ["E_f (eV)"], rows,
            [170] + [100] * len(els) + [100], height=8)
    fb = p.box(p.area, t("r_b_formula"), expand=False)
    autowrap(label(fb, "E_f = E(defect) − E(host) − Σ nᵢ (μᵢ° + Δμᵢ)", 11, True), 2).pack(fill="x")
    p.note(fb, t("r_note_defect"))


def render_hull(p: StepPage, r: dict, step: dict) -> None:
    """Formation energy and energy above the hull (stage 33); for two elements also the hull plot."""
    stable = bool(r.get("stable"))
    eah = r.get("e_above_hull_ev_atom", 0.0)
    p.cards([(t("r_c_hull_ef"), f"{r.get('formation_energy_ev_atom', 0):.4f}", "eV/" + t("r_atom_short"), BLUE),
             (t("r_c_hull_eah"), f"{eah:.4f}", "eV/" + t("r_atom_short"), GREEN if stable else (ORANGE if eah < 0.1 else RED)),
             (t("r_c_hull_ed"), f"{r.get('decomposition_energy_ev_atom', 0):+.4f}", t("r_hull_stable") if stable else t("r_hull_unstable"), None),
             (t("r_c_hull_refs"), str(len(r.get("references") or [])), t("r_hull_from_folder", n=r.get("n_folder_refs", 0)), None)])
    dec = r.get("decomposition") or []
    bb = p.box(p.area, t("r_b_hull_decomp"), expand=False)
    autowrap(label(bb, " + ".join(f"{d['fraction']:.3f} × {d['phase']}" for d in dec) or "—", 10, True), 2).pack(fill="x")
    autowrap(label(bb, "  ".join(f"μ({el}) = {v['e_per_atom_ev']:.4f} eV · {v['reference']}" for el, v in (r.get("mu") or {}).items()), 9), 2).pack(fill="x", pady=(4, 0))
    p.note(bb, t("r_note_hull"))
    refs = r.get("references") or []
    rows = [[x["name"], x["formula"], t("r_hull_src_" + x.get("source", "folder")), x["e_per_atom_ev"], x["formation_energy_ev_atom"],
             x["e_above_hull_ev_atom"]] for x in refs]
    tags = ["best" if (x.get("e_above_hull_ev_atom") or 0) <= 1e-6 else "" for x in refs]
    tb = p.box(p.area, t("r_b_hull_refs"))
    p.table(tb, "hull_references", [t("r_col_phase"), t("r_col_formula"), t("r_col_source"), "E (eV/atom)", "ΔH_f (eV/atom)",
                                     "E_hull (eV/atom)"], rows, [170, 80, 100, 100, 110, 110], height=8, tags=tags)
    els = r.get("elements") or []
    if len(els) == 2:
        f1 = p.tab(t("r_t_hull_plot"))
        fig = p.figure(f1, "hull", 7.6, 4.2)
        if fig is not None:
            b = els[1]
            ax = fig.add_subplot(111)
            pts = [(x["composition"].get(b, 0.0), x["formation_energy_ev_atom"], x["name"], x["e_above_hull_ev_atom"] or 0.0) for x in refs]
            on = sorted((q for q in pts if q[3] <= 1e-6), key=lambda q: q[0])
            if on:
                ax.plot([q[0] for q in on], [q[1] for q in on], "-", color=GREY, lw=1)
            for x, y, name, e in sorted(pts, key=lambda q: q[3] <= 1e-6):   # points on the hull drawn last
                ax.plot(x, y, "o", color=GREEN if e <= 1e-6 else GREY, ms=6)
                if e <= 1e-6:                       # names on the hull only, so stacked points stay readable
                    ax.annotate(name, (x, y), textcoords="offset points", xytext=(4 if x < 0.9 else -4, 4), ha="left" if x < 0.9 else "right", fontsize=7)
            xt = r["composition"].get(b, 0.0)
            ax.plot(xt, r["formation_energy_ev_atom"], "*", color=BLUE if r.get("stable") else RED, ms=13, label=r.get("formula", ""))
            ax.axhline(0, color=GREY, lw=0.6, ls=":")
            ax.set_xlim(-0.03, 1.03)
            ax.margins(y=0.16)                                   # room for the names over the points
            ax.set_xlabel(t("r_hull_x", el=b))
            ax.set_ylabel("ΔH_f (eV/atom)")
            ax.legend(loc="best", fontsize=8)
            p.show(fig, f1)


def render_md(p: StepPage, r: dict, step: dict) -> None:
    sid = step["id"]
    items = [(t("r_c_avg", q="T"), f"{r.get('avg_temperature_k', 0):.1f} K", f"σ = {r.get('std_temperature_k', 0):.1f} K", BLUE),
             (t("r_c_avg", q="E_pot"), f"{r.get('avg_epot_ev_atom', 0):.4f}", f"eV/{t('r_atom_short')} · {r.get('thermostat', '')}", None)]
    if sid == "nve" and r.get("energy_drift_ev_atom_ps") is not None:
        items.append((t("r_c_drift"), f"{r['energy_drift_ev_atom_ps']:.2e}", "eV/atom/ps", None))
    boxed = step.get("kind") == "molecule"
    if r.get("avg_volume_a3") is not None and not boxed:
        items.append((t("r_c_avg", q="V"), f"{r['avg_volume_a3']:.2f} Å³", f"ρ = {_fmt(r.get('avg_density_g_cm3'))} g/cm³", None))
    if r.get("avg_pressure_bar") is not None and not boxed:
        items.append((t("r_c_avg", q="P"), f"{r['avg_pressure_bar']:.0f} bar", "", None))
    msd = r.get("msd") or {}
    mols = msd.get("per_molecule") or {}
    if mols:
        # as many molecules as there is room for: the row holds six cards, the last one is the number of steps
        items += [(f"D · {k}", f"{v['D_cm2_s']:.2e}", "cm²/s · " + t("r_msd_mols", n=v.get("n_molecules", "?")), None) for k, v in list(mols.items())[:max(1, 5 - len(items))]]
        items = items[:5]
    elif msd.get("D_cm2_s") is not None:
        items.append(("D (MSD)", f"{msd['D_cm2_s']:.2e}", "cm²/s", None))
    items.append((t("r_c_md_steps"), str(r.get("steps", "—")), t("r_c_atoms_n", n=r.get("natoms", "—")), None))
    p.cards(items[:6])
    s = r.get("series") or {}
    if boxed:
        s = {k: v for k, v in s.items() if k not in ("volume_a3", "pressure_bar")}
    if s:
        f1 = p.tab(t("r_t_t_e"))
        fig = p.figure(f1, "md_t_e", 9.6, 3.8)
        if fig is not None:
            ax = fig.add_subplot(121)
            ax.plot(s["time_fs"], s["temperature_k"], lw=1, color=ORANGE)
            ax.set_xlabel("t (fs)")
            ax.set_ylabel("T (K)")
            ax = fig.add_subplot(122)
            ax.plot(s["time_fs"], s["epot_ev_atom"], lw=1, color=BLUE, label="E_pot")
            if sid == "nve":
                ax.plot(s["time_fs"], s["etot_ev_atom"], lw=1, color=GREEN, label="E_tot")
                ax.legend(fontsize=8)
            ax.set_xlabel("t (fs)")
            ax.set_ylabel("eV/atom")
            p.show(fig, f1)
        fig = None
        if not boxed:
            f2 = p.tab(t("r_t_v_p"))
            fig = p.figure(f2, "md_v_p", 9.6, 3.8)
        if fig is not None:
            ax = fig.add_subplot(121)
            ax.plot(s["time_fs"], s.get("volume_a3", []), lw=1, color=ORANGE)
            ax.set_xlabel("t (fs)")
            ax.set_ylabel("V (Å³)")
            ax = fig.add_subplot(122)
            ax.plot(s["time_fs"], s.get("pressure_bar", []), lw=1, color=BLUE)
            ax.set_xlabel("t (fs)")
            ax.set_ylabel("P (bar)")
            p.show(fig, f2)
        keys = [k for k in ("time_fs", "temperature_k", "epot_ev_atom", "etot_ev_atom", "volume_a3", "pressure_bar") if k in s]
        p.tables.append(("md_series", keys, [list(z) for z in zip(*[s[k] for k in keys])]))
    if msd and msd.get("msd_a2"):
        f3 = p.tab("MSD")
        fig = p.figure(f3, "msd", 9.6, 3.8)
        if fig is not None:
            ax = fig.add_subplot(111)
            ax.plot(msd["lag_fs"], msd["msd_a2"], color="black", label=t("r_lbl_all"))
            for part, lw in (("per_molecule", 2), ("per_element", 1)):
                for el, rec in (msd.get(part) or {}).items():
                    d = rec.get("D_cm2_s")
                    ax.plot(msd["lag_fs"], rec["msd_a2"], lw=lw, label=f"{el}" + (f" (D = {d:.2e})" if d is not None else ""))
            ax.set_xlabel(t("r_ax_lag"))
            ax.set_ylabel("MSD (Å²)")
            if len(ax.lines) > 3:                                # many kinds: the names beside the chart, not over the curves
                ax.legend(fontsize=8, loc="center left", bbox_to_anchor=(1.0, 0.5))
            else:
                ax.legend(fontsize=8)
            p.show(fig, f3)
        if msd.get("reference"):
            autowrap(label(f3, t("r_msd_ref_" + msd["reference"], n=msd.get("framework_atoms", 0), d=f"{msd.get('drift_removed_a', 0):.2g}"), 8, color=C["muted"], bg=C["bg"])).pack(
                side="bottom", fill="x", padx=8, pady=(0, 4))
        curves = [(k, rec["msd_a2"]) for part in ("per_molecule", "per_element") for k, rec in (msd.get(part) or {}).items()]
        cols = ["lag_fs", "msd_all_A2"] + [f"msd_{k}_A2" for k, _y in curves]
        data = [msd["lag_fs"], msd["msd_a2"]] + [y for _k, y in curves]
        p.tables.append(("msd", cols, [list(z) for z in zip(*data)]))
    rdf = r.get("rdf") or {}
    _render_rdf(p, rdf)
    for key in ("msd", "rdf"):
        if (r.get(key) or {}).get("error"):
            p.note(p, f"{key.upper()}: {p.said(r[key]['error'])}", warn=True)


def _render_rdf(p: StepPage, rdf: dict) -> None:
    if any(rdf.get("g_total") or []):                            # a cell too small to hold one neighbour distance gives only zeros
        f4 = p.tab("RDF")
        fig = p.figure(f4, "rdf", 9.6, 3.8)
        if fig is not None:
            ax = fig.add_subplot(111)
            ax.plot(rdf["r_a"], rdf["g_total"], color="black", label=t("r_lbl_total"))
            for pair, gp in (rdf.get("partials") or {}).items():
                ax.plot(rdf["r_a"], gp, lw=1, label=pair)
            ax.set_xlabel("r (Å)")
            ax.set_ylabel("g(r)")
            ax.legend(fontsize=8)
            p.show(fig, f4)
        cols = ["r_A", "g_total"] + [f"g_{k}" for k in (rdf.get("partials") or {})]
        data = [rdf["r_a"], rdf["g_total"]] + list((rdf.get("partials") or {}).values())
        p.tables.append(("rdf", cols, [list(z) for z in zip(*data)]))


def _render_mc_search(p: StepPage, r: dict) -> None:
    p.cards([(t("r_mc_best"), f"{r['final_energy_ev']:.5f} eV", f"{r['final_energy_ev'] / max(1, r.get('natoms', 1)):.5f} eV/{t('r_atom_short')}", BLUE),
             (t("r_mc_gain"), f"{r.get('gain_ev', 0):+.4f} eV", "", None),
             (t("r_mc_found"), f"{r.get('found_in_runs', 0)} / {r.get('n_chains', 1)}", "", GREEN if r.get("found_in_runs", 0) > 1 else ORANGE),
             (t("r_mc_minima"), str(r.get("n_minima", 0)), "", None),
             (t("r_mc_calls"), str(r.get("energy_calls", "—")), "", None)])
    f0 = p.tab(t("r_mc_minima"))
    bb = p.box(f0, t("r_mc_minima"))
    p.table(bb, "mc_minima", [t("r_mc_rank"), "E (eV)", "ΔE (meV/atom)", t("r_mc_hits"), t("r_mc_found"), "fmax (eV/Å)"],
            [[m["rank"], f"{m['energy_ev']:.5f}", f"{m['de_mev_atom']:.3f}", m["hits"], m["runs"], f"{m['fmax_ev_a']:.4f}"] for m in r["minima"]],
            [60, 130, 130, 110, 130, 110], 10)
    s = r.get("series") or {}
    if s.get("step"):
        f1 = p.tab(t("r_mc_trace"))
        fig = p.figure(f1, "mc_search", 9.6, 3.6)
        if fig is not None:
            ax = fig.add_subplot(111)
            ax.plot(s["step"], s["energy_ev_atom"], lw=1, color=BLUE)
            ax.set_xlabel(t("r_mc_step"))
            ax.set_ylabel(t("r_mc_e"))
            p.show(fig, f1)
        p.tables.append(("mc_search", ["step", "energy_eV_per_atom"], [list(z) for z in zip(s["step"], s["energy_ev_atom"])]))


def render_mc(p: StepPage, r: dict, step: dict) -> None:
    if r.get("minima"):
        _render_mc_search(p, r)
        return
    unc = r.get("uncertainty") or {}
    items = [(t("r_mc_acc"), f"{r.get('acceptance_prod', 0):.2f}", f"Δt = {r['timestep_fs']:g} fs" if r.get("timestep_fs") else f"{t('r_mc_step')}: {r.get('step_final_a', '—')} Å", BLUE),
             (t("r_mc_ess"), f"{r.get('ess_saved', 0):.1f} / {r.get('n_saved', 0)}", "", None),
             (t("r_mc_tau"), f"{r.get('tau_steps', 0):.1f}", "" if r.get("tau_reliable") else t("r_mc_tau_short"), None if r.get("tau_reliable") else C["warn_fg"]),
             (t("r_c_avg", q="E"), f"{_fmt(r.get('mean_energy_ev_atom'))}",
              f"± {_fmt(r.get('energy_error_ev_atom'))} eV/{t('r_atom_short')}" if r.get("energy_error_ev_atom") is not None
              else f"eV/{t('r_atom_short')}", None)]
    if r.get("rhat") is not None:
        ok = r["rhat"] <= 1.05
        items.append((t("r_mc_rhat"), f"{r['rhat']:.3f}", t("r_mc_rhat_ok" if ok else "r_mc_rhat_bad"), GREEN if ok else RED))
    vol = r.get("volume") or {}
    if vol:
        items.append((t("r_mc_vol"), f"{vol['mean_a3']:.3f} Å³", f"± {vol['error_a3']:.3f} · {vol['pressure_gpa']:g} GPa", None))
    if r.get("cv_kb_atom") is not None:
        items.append((t("r_mc_cv"), f"{r['cv_kb_atom']:.3f} ± {r.get('cv_error_kb_atom') or 0:.3f}", t("r_mc_cv_unit"), None))
    if unc:
        items.append((t("r_mc_flag"), str(unc.get("n_flagged", 0)), f"> {unc.get('threshold_ev_a')} eV/Å · {unc.get('model')}",
                      RED if unc.get("n_flagged") else None))
    items.append((t("r_mc_steps"), f"{r.get('n_equil', 0)} + {r.get('n_prod', 0)}", t("r_c_atoms_n", n=r.get("natoms", "—")), None))
    p.cards(items[:7])
    if vol:
        p.note(p, t("r_mc_vol_line", a=", ".join(f"{x:.4f}" for x in vol["cell_lengths_a"]), d=f"{vol['density_g_cm3']:.4f}",
                    b=f"{vol['bulk_modulus_gpa']:.0f}" if vol.get("bulk_modulus_gpa") else "—", r=vol.get("rhat") or "—"))
    if r.get("n_water"):
        p.note(p, t("r_mc_water", n=r["n_water"]))
    s = r.get("series") or {}
    if s.get("step"):
        f1 = p.tab(t("r_mc_trace"))
        fig = p.figure(f1, "mc_energy", 9.6, 3.6)
        if fig is not None:
            ax = fig.add_subplot(111)
            ax.plot(s["step"], s["energy_ev_atom"], lw=1, color=BLUE)
            for x0 in (s.get("chain_starts") or [])[1:]:
                ax.axvline(x0, color=C["muted"], ls=":", lw=1)
            ax.set_xlabel(t("r_mc_step"))
            ax.set_ylabel(t("r_mc_e"))
            p.show(fig, f1)
        p.tables.append(("mc_energy", ["step", "energy_eV_per_atom"], [list(z) for z in zip(s["step"], s["energy_ev_atom"])]))
    if unc.get("step"):
        f2 = p.tab(t("r_mc_unc"))
        fig = p.figure(f2, "mc_uncertainty", 9.6, 3.6)
        if fig is not None:
            ax = fig.add_subplot(111)
            ax.plot(unc["step"], unc["max_force_diff_ev_a"], marker="o", ms=3, lw=1, color=ORANGE)
            ax.axhline(unc.get("threshold_ev_a", 0.3), color=RED, ls="--", lw=1)
            ax.set_xlabel(t("r_mc_step"))
            ax.set_ylabel(t("r_mc_df"))
            p.show(fig, f2)
        p.tables.append(("mc_uncertainty", ["step", "max_force_diff_eV_per_A"], [list(z) for z in zip(unc["step"], unc["max_force_diff_ev_a"])]))
    pt = r.get("tempering") or {}
    if pt.get("replicas"):
        rep = pt["replicas"]
        f3 = p.tab(t("r_mc_pt"))
        fig = p.figure(f3, "mc_tempering", 9.6, 3.6)
        if fig is not None:
            tt = [x["temperature_k"] for x in rep]
            ax = fig.add_subplot(121)
            ax.errorbar(tt, [x["mean_energy_ev_atom"] for x in rep], yerr=[x["energy_error_ev_atom"] or 0 for x in rep],
                        marker="o", ms=4, lw=1, color=BLUE, capsize=3)
            ax.set_xlabel(t("r_mc_pt_t"))
            ax.set_ylabel(t("r_mc_e"))
            ax2 = fig.add_subplot(122)
            ax2.errorbar(tt, [x["cv_kb_atom"] or 0 for x in rep], yerr=[x["cv_error_kb_atom"] or 0 for x in rep],
                         marker="s", ms=4, lw=1, color=ORANGE, capsize=3)
            ax2.set_xlabel(t("r_mc_pt_t"))
            ax2.set_ylabel(t("r_mc_cv_axis"))
            fig.tight_layout()
            p.show(fig, f3)
        p.tables.append(("mc_tempering", ["T_K", "E_eV_per_atom", "E_err", "Cv_kB_per_atom", "Cv_err", "acceptance", "step_A"],
                         [[x["temperature_k"], x["mean_energy_ev_atom"], x["energy_error_ev_atom"], x["cv_kb_atom"],
                           x["cv_error_kb_atom"], x["acceptance"], x["step_final_a"]] for x in rep]))
        bb = p.box(f3, t("r_mc_pt_swaps"))
        p.table(bb, "mc_swaps", [t("r_mc_pt_pair"), t("r_mc_prop"), t("r_mc_accn"), t("r_mc_pt_rate")],
                [[w["pair"], w["tried"], w["accepted"], f"{w['rate']:.2f}" if w["rate"] is not None else "—"] for w in pt.get("swaps", [])],
                [160, 100, 100, 100], 6)
        p.note(f3, t("r_mc_pt_trips", n=pt.get("round_trips", 0)))
    rdf = r.get("rdf") or {}
    _render_rdf(p, rdf)
    if rdf.get("error"):
        p.note(p, f"RDF: {p.said(rdf['error'])}", warn=True)
    mv = r.get("moves") or {}
    if mv:
        bb = p.box(p.tab(t("r_mc_moves")), t("r_mc_moves"))
        rows = [[_word("r_mv_", k), v["proposed"], v["accepted"], f"{v['accepted'] / v['proposed']:.2f}" if v["proposed"] else "—"] for k, v in mv.items()]
        p.table(bb, "mc_moves", [t("r_mc_move"), t("r_mc_prop"), t("r_mc_accn"), t("r_mc_acc")], rows, [160, 100, 100, 100], 6)


def render_ce(p: StepPage, r: dict, step: dict) -> None:
    f = r.get("fit") or {}
    m = r.get("mc") or {}
    rows = m.get("rows") or []
    items = [(t("r_ce_cv"), f"{f.get('rmse_cv_mev', float('nan')):.2f}", f"meV/{t('r_site_short')} · " + t("r_ce_train_err", v=f"{f.get('rmse_train_mev', 0):.2f}"), BLUE),
             (t("r_ce_params"), f"{f.get('n_nonzero', 0)} / {f.get('n_parameters', 0)}", str(f.get("method", "")), None),
             (t("r_ce_train"), str(f.get("n_train", 0)), f"{r.get('n_enumerated', 0)} + {r.get('n_random', 0)}", None)]
    if rows:
        low = rows[-1]
        sro = low.get("sro_first_shell") or {}
        items.append((t("r_ce_sro"), ", ".join(f"{k} {v:+.3f}" for k, v in list(sro.items())[:2]) or "—", f"{low['temperature_k']:g} K", None))
        items.append((t("r_ce_lowest"), f"{_fmt(m.get('lowest_t_energy_ev_site'))}", f"eV/{t('r_site_short')}", None))
    p.cards(items[:6])
    if f.get("y_mlip_ev"):
        f1 = p.tab(t("r_ce_parity"))
        fig = p.figure(f1, "ce_parity", 5.6, 4.6)
        if fig is not None:
            ax = fig.add_subplot(111)
            x, y = f["y_mlip_ev"], f["y_ce_ev"]
            ax.scatter(x, y, s=12, color=BLUE)
            lo, hi = min(min(x), min(y)), max(max(x), max(y))
            ax.plot([lo, hi], [lo, hi], color="gray", lw=1, ls="--")
            ax.set_xlabel(t("r_ce_mlip"))
            ax.set_ylabel(t("r_ce_pred"))
            p.show(fig, f1)
        p.tables.append(("ce_parity", ["E_MLIP_eV_per_site", "E_CE_eV_per_site"], [list(z) for z in zip(f["y_mlip_ev"], f["y_ce_ev"])]))
    orb = f.get("orbits") or []
    if orb:
        bb = p.box(p.tab(t("r_ce_eci")), t("r_ce_eci"))
        tab_rows = [[o.get("order"), o.get("radius_a"), o.get("multiplicity"), o.get("eci_mev")] for o in orb]
        p.table(bb, "ce_eci", [t("r_ce_order"), t("r_ce_radius"), t("r_ce_mult"), "ECI (meV)"], tab_rows, [100, 120, 100, 140], 12)
    if rows:
        f2 = p.tab(t("r_ce_mc"))
        fig = p.figure(f2, "ce_mc", 9.6, 3.6)
        if fig is not None:
            tt = [q["temperature_k"] for q in rows]
            ax = fig.add_subplot(131)
            ax.errorbar(tt, [q["mean_energy_ev_site"] for q in rows], yerr=[q["energy_error_ev_site"] or 0 for q in rows], marker="o", ms=3,
                        lw=1, color=BLUE, capsize=2)
            ax.set_xlabel("T (K)")
            ax.set_ylabel(f"E (eV/{t('r_site_short')})")
            ax2 = fig.add_subplot(132)
            ax2.errorbar(tt, [q["cv_kb_site"] or 0 for q in rows], yerr=[q["cv_error_kb_site"] or 0 for q in rows], marker="s", ms=3,
                         lw=1, color=ORANGE, capsize=2)
            ax2.set_xlabel("T (K)")
            ax2.set_ylabel(f"Cv (kB/{t('r_site_short')})")
            ax3 = fig.add_subplot(133)
            keys = sorted({k for q in rows for k in (q.get("sro_first_shell") or {})})
            for k in keys[:4]:
                ax3.plot(tt, [(q.get("sro_first_shell") or {}).get(k, float("nan")) for q in rows], marker="o", ms=3, lw=1, label=k)
            conc_keys = sorted({k for q in rows for k in (q.get("concentration") or {})})
            if m.get("mode") == "sgc" and conc_keys:
                ax3.cla()
                for k in conc_keys:
                    ax3.plot(tt, [(q.get("concentration") or {}).get(k, float("nan")) for q in rows], marker="o", ms=3, lw=1, label=k)
                ax3.set_ylabel(t("r_ce_conc"))
            else:
                ax3.set_ylabel("α₁ (SRO)")
            ax3.set_xlabel("T (K)")
            if keys or conc_keys:
                ax3.legend(fontsize=7)
            fig.tight_layout()
            p.show(fig, f2)
        cols = ["T_K", "E_eV_per_site", "E_err", "Cv_kB_per_site", "Cv_err", "acceptance"]
        sro_keys = sorted({k for q in rows for k in (q.get("sro_first_shell") or {})})
        conc_keys = sorted({k for q in rows for k in (q.get("concentration") or {})})
        cols += [f"SRO1_{k}" for k in sro_keys] + [f"c_{k}" for k in conc_keys]
        data = [[q["temperature_k"], q["mean_energy_ev_site"], q["energy_error_ev_site"], q["cv_kb_site"], q["cv_error_kb_site"], q.get("acceptance")]
                + [(q.get("sro_first_shell") or {}).get(k) for k in sro_keys] + [(q.get("concentration") or {}).get(k) for k in conc_keys]
                for q in rows]
        p.tables.append(("ce_mc", cols, data))


def _gcmc_pair_tab(p: StepPage, c: dict, molecule: str) -> None:
    """Attraction of two guest molecules, checked before the isotherm (stage 51)."""
    ref, st = c.get("reference_kj_mol"), str(c.get("status"))
    f = p.tab(t("r_gcmc_pair") + (f" · {molecule}" if molecule else ""))
    rows = [(t("r_gcmc_pair_e"), f"{c['e_min_kj_mol']:.2f} kJ/mol"),
            (t("r_gcmc_pair_ref"), t("r_gcmc_pair_noref") if ref is None else f"{ref:.2f} kJ/mol · {c.get('reference')}")]
    if ref is not None:
        rows.append((t("r_gcmc_pair_diff"), f"{c['difference_kj_mol']:+.2f} / ±{c['limit_kj_mol']:.2f} kJ/mol"))
    rows.append((t("r_gcmc_pair_d"), f"{c['distance_a']:.2f} Å"))
    p.kv(p.box(f, f"{t('r_gcmc_pair')} · {molecule}", expand=False), rows)
    p.note(f, t("r_gcmc_pair_" + st) if st in ("ok", "too_strong", "too_weak", "no_reference") else st, warn=st in ("too_strong", "too_weak"))
    cv = c.get("curve") or {}
    if not cv.get("distance_a"):
        return
    fig = p.figure(f, f"gcmc_pair_{molecule}" if "-" in molecule else "gcmc_pair", 7.6, 3.0)
    if fig is not None:
        ax = fig.add_subplot(111)
        ax.plot(cv["distance_a"], cv["e_kj_mol"], marker="o", ms=3, lw=1.2, color=BLUE, label=t("r_gcmc_pair_model"))
        lo = min(cv["e_kj_mol"])
        if ref is not None:
            ax.axhline(ref, color=ORANGE, ls="--", lw=1.2, label=t("r_gcmc_pair_ref"))
            lo = min(lo, ref)
        ax.axhline(0.0, color=C["muted"], lw=0.8)
        ax.set_ylim(1.15 * lo, max(0.3 * abs(lo), 0.1))
        ax.set_xlabel(t("r_gcmc_pair_d") + " (Å)")
        ax.set_ylabel("E (kJ/mol)")
        ax.legend(fontsize=8, frameon=False)
        p.show(fig, f)
    p.tables.append(("gcmc_pair", ["distance_A", "energy_kJ_per_mol"], [list(z) for z in zip(cv["distance_a"], cv["e_kj_mol"])]))


GAS_COLORS = (BLUE, ORANGE, "#2a9d6f", "#8e5bc0")


def _sel_text(c: dict) -> str:
    """"41.2 ± 1.3", "> 120" (the second gas was never adsorbed) or "—"."""
    if c.get("value") is not None:
        return f"{c['value']:.3g}" + (f" ± {c['err']:.2g}" if c.get("err") is not None else "")
    return f"> {c['above']:.2g}" if c.get("above") is not None else f"< {c['below']:.2g}" if c.get("below") is not None else "—"


def _gcmc_selectivity_tab(p: StepPage, r: dict, pts: list, xl: str) -> None:
    """Selectivity of every pair of gases against the pressure; a bound is drawn as an arrow head, not as a value."""
    f = p.tab(t("r_gcmc_sel"))
    fig = p.figure(f, "gcmc_selectivity", 7.6, 3.2)
    pairs = [(c["of"], c["over"]) for c in pts[0].get("selectivity") or []]
    xs = [q["value_kpa"] for q in pts]
    if fig is not None and pairs:
        ax = fig.add_subplot(111)
        for k, (a, b) in enumerate(pairs):
            cs = [q["selectivity"][k] for q in pts]
            col = (GAS_COLORS + ("#c0504d", "#6b7280"))[k % 6]
            v = [(x, c["value"], c["err"] or 0.0) for x, c in zip(xs, cs) if c["value"] is not None]
            if v:
                ax.errorbar(*zip(*[(x, s) for x, s, _e in v]), yerr=[e for _x, _s, e in v], marker="o", ms=5, capsize=3, color=col, label=f"{a}/{b}")
            for key, mark in (("above", "^"), ("below", "v")):
                w = [(x, c[key]) for x, c in zip(xs, cs) if c[key] is not None]
                if w:
                    ax.plot(*zip(*w), ls="", marker=mark, ms=9, mfc="none", color=col, label=f"{a}/{b} {'>' if key == 'above' else '<'}")
        if ax.has_data():
            ax.legend(fontsize=8, frameon=False)
            ax.axhline(1.0, color=C["muted"], lw=0.8, ls=":")
        if len(xs) > 1 and max(xs) / max(min(xs), 1e-30) > 50:
            ax.set_xscale("log")
        ax.set_xlabel(xl)
        ax.set_ylabel(t("r_gcmc_sel_axis"))
        p.show(fig, f)
    p.table(p.box(f, t("r_gcmc_sel")), "gcmc_selectivity", [xl] + [f"S {a}/{b}" for a, b in pairs],
            [[q["value_kpa"]] + [_sel_text(c) for c in q["selectivity"]] for q in pts], [110] + [130] * len(pairs), 5)
    p.note(f, t("r_gcmc_sel_note"))


def render_gcmc(p: StepPage, r: dict, step: dict) -> None:
    if r.get("mode") == "widom":
        q, dq = r.get("q_st0_kj_mol"), r.get("q_st0_err_kj_mol")
        p.cards([(t("r_gcmc_kh"), f"{r['henry_mol_kg_pa']:.4g}", f"± {r['henry_err_mol_kg_pa']:.2g} mol/(kg·Pa)", BLUE),
                 (t("r_gcmc_q0"), "—" if q is None else f"{q:.2f}", ("" if dq is None else f"± {dq:.2f} ") + "kJ/mol", None),
                 (t("r_gcmc_neff"), f"{r['effective_insertions']:.0f} / {r['n_insertions']}", "", RED if r["effective_insertions"] < 30 else None),
                 (t("r_gcmc_emol"), f"{r.get('e_mol_ev', 0):.4f} eV", f"{r.get('molecule', '')} · {r.get('temperature_k', '—')} K", None)])
        p.tables.append(("widom", ["T_K", "K_H_mol_per_kg_Pa", "K_H_err", "q_st0_kJ_per_mol", "q_st0_err"],
                         [[r["temperature_k"], r["henry_mol_kg_pa"], r["henry_err_mol_kg_pa"], q, dq]]))
        return
    pts = r.get("points") or []
    unc = r.get("uncertainty") or {}
    fug = r.get("pressure_kind") == "fugacity"
    xl = t("r_gcmc_f") if fug else t("r_gcmc_p")
    top = pts[-1] if pts else {}
    surf = r.get("kind") == "slab" and all("per_nm2" in q for q in pts)  # on a surface the loading per area means more
    yk, yl = ("per_nm2", t("r_gcmc_nm2")) if surf else ("mmol_g", t("r_gcmc_mmol"))
    acc_i = [q["acceptance"].get("insert") for q in pts if q.get("acceptance", {}).get("insert") is not None]
    mix = bool(r.get("gases")) and all(q.get("gases") for q in pts)
    unit = "/nm²" if surf else "mmol/g"
    acc_txt = f"{min(acc_i):.3f}–{max(acc_i):.3f}" if acc_i else "—"

    def heat(g: dict) -> str:
        return "—" if g.get("q_st_kj_mol") is None else f"{g['q_st_kj_mol']:.1f}" + (f" ± {g['q_st_err_kj_mol']:.1f}" if g.get("q_st_err_kj_mol") is not None else "")

    if mix:
        # loading, selectivity and heat first: that is what an isotherm of a mixture is made for
        tg = top.get("gases") or []
        items = [(t("r_gcmc_mix_load") + f", {unit}", " · ".join(f"{g['label']} {g.get(yk, 0):.3g}" for g in tg), f"{top.get('value_kpa', '—')} kPa · {r.get('temperature_k', '—')} K", BLUE)]
        for c in (top.get("selectivity") or [])[:2]:
            items.append((t("r_gcmc_sel_card", a=c["of"], b=c["over"]), _sel_text(c),
                          f"{top.get('value_kpa', '—')} kPa" + (" · " + t("r_gcmc_sel_noerr") if c.get("value") is not None and c.get("err") is None else ""), BLUE))
        items.append((t("r_gcmc_q_card") + ", kJ/mol", " · ".join(f"{g['label']} {'—' if g.get('q_st_kj_mol') is None else format(g['q_st_kj_mol'], '.1f')}" for g in tg),
                      " · ".join(f"± {g['q_st_err_kj_mol']:.1f}" if g.get("q_st_err_kj_mol") is not None else "± ?" for g in tg), None))
    else:
        items = [(t("r_gcmc_load"), f"{top.get(yk, 0):.3f} {unit}", f"{top.get('value_kpa', '—')} kPa · N = {top.get('mean_n', 0):.2f}", BLUE),
                 (t("r_gcmc_q_card"), heat(top) + " kJ/mol", f"{top.get('value_kpa', '—')} kPa", BLUE),
                 (t("r_gcmc_points"), str(len(pts)), f"{r.get('temperature_k', '—')} K · {r.get('molecule', '')}", None)]
    items.append((t("r_gcmc_acc_ins"), acc_txt, "", None))
    if unc:
        items.append((t("r_mc_flag"), str(unc.get("n_flagged", 0)), f"> {unc.get('threshold_ev_a')} eV/Å · {unc.get('model')}",
                      RED if unc.get("n_flagged") else None))
    elif not mix:
        items.append((t("r_gcmc_emol"), f"{r.get('e_mol_ev', 0):.4f} eV", r.get("molecule", ""), None))
    p.cards(items[:5])
    f1 = p.tab(t("r_gcmc_iso"))
    fig = p.figure(f1, "gcmc_isotherm", 9.6, 3.8)
    if fig is not None and pts:
        xs = [q["value_kpa"] for q in pts]
        scale = 100.0 / (r.get("area_ab_a2") or 1.0) if surf else 1000.0 / (r.get("host_mass_g_mol") or 1.0)
        curves = [(g["label"], [q["gases"][i] for q in pts]) for i, g in enumerate(r["gases"])] if mix else [("", pts)]
        with_q = any(z.get("q_st_kj_mol") is not None for _l, c in curves for z in c)
        ax = fig.add_subplot(121 if with_q else 111)
        aq = fig.add_subplot(122) if with_q else None
        for k, (name, c) in enumerate(curves):
            st = {"marker": "osD^"[k % 4], "capsize": 3, "color": GAS_COLORS[k % 4], "label": name or None, "ms": 5}
            ax.errorbar(xs, [z[yk] for z in c], yerr=[scale * (z["err_n"] or 0.0) for z in c], **st)
            here = [(x, z["q_st_kj_mol"], z.get("q_st_err_kj_mol") or 0.0) for x, z in zip(xs, c) if z.get("q_st_kj_mol") is not None]
            if aq is not None and here:
                hx, hq, he = zip(*here)
                aq.errorbar(hx, hq, yerr=he, **st)
        ax.set_ylabel(yl)
        if aq is not None:
            aq.set_ylabel(t("r_gcmc_q_axis"))
        for z in (ax, aq):
            if z is None:
                continue
            if len(xs) > 1 and max(xs) / max(min(xs), 1e-30) > 50:
                z.set_xscale("log")
            z.set_xlabel(xl)
            if mix:
                z.legend(fontsize=8, frameon=False)
        p.show(fig, f1)
    if mix:
        _gcmc_selectivity_tab(p, r, pts, xl)
        rows = [[q["value_kpa"], g["label"], f"{g['y']:g}", "—" if g["x"] is None else f"{g['x']:.4f}", f"{g['mean_n']:.3f}", "—" if g["err_n"] is None else f"{g['err_n']:.3f}",
                 f"{g[yk]:.4f}", heat(g), "—" if g.get("acc_insert") is None else f"{g['acc_insert']:.3f}"] for q in pts for g in q["gases"]]
        bb = p.box(p.tab(t("r_gcmc_points")), t("r_gcmc_points"))
        p.table(bb, "gcmc_isotherm", [xl, t("r_gcmc_gas"), t("r_gcmc_y"), t("r_gcmc_x"), t("r_gcmc_n"), t("r_gcmc_err"), yl, t("r_gcmc_qst") + " (kJ/mol)", t("r_gcmc_acc_ins")], rows,
                [90, 70, 80, 90, 80, 70, 100, 120, 80], 10,
                short=[xl, t("r_gcmc_gas"), "y", "x", t("r_gcmc_n_s"), t("r_gcmc_err"), t("r_gcmc_nm2").split(" (")[0] if surf else yl, "q_st (kJ/mol)", t("r_gcmc_acc_s")])
    else:
        rows = [[q["value_kpa"], f"{q['mean_n']:.3f}", "—" if q["err_n"] is None else f"{q['err_n']:.3f}", f"{q[yk]:.4f}",
                 "—" if q.get("u_int_per_molecule_ev") is None else f"{q['u_int_per_molecule_ev']:.4f}",
                 "—" if q.get("q_st_kj_mol") is None else f"{q['q_st_kj_mol']:.2f}" + (
                     f" ± {q['q_st_err_kj_mol']:.2f}" if q.get("q_st_err_kj_mol") is not None else ""),
                 "—" if q["acceptance"].get("insert") is None else f"{q['acceptance']['insert']:.3f}"] for q in pts]
        bb = p.box(p.tab(t("r_gcmc_points")), t("r_gcmc_points"))
        p.table(bb, "gcmc_isotherm", [xl, t("r_gcmc_n"), t("r_gcmc_err"), yl, t("r_gcmc_u"), t("r_gcmc_qst") + " (kJ/mol)",
                                      t("r_gcmc_acc_ins")], rows, [110, 110, 80, 110, 130, 150, 120], 8,
                short=[xl, t("r_gcmc_n_s"), t("r_gcmc_err"), t("r_gcmc_nm2").split(" (")[0] if surf else yl, t("r_gcmc_u_s"), "q_st (kJ/mol)", t("r_gcmc_acc_s")])
    s = r.get("series") or {}
    mv = r.get("moves") or {}
    f2 = p.tab(t("r_gcmc_trace")) if s.get("step") or mv else None      # the count and the moves that change it, on one tab
    if s.get("step"):
        fig = p.figure(f2, "gcmc_count", 9.6, 3.6)
        if fig is not None:
            ax = fig.add_subplot(111)
            if mix:
                for k, g in enumerate(r["gases"]):
                    ax.plot(s["step"], s[f"n_{g['label']}"], lw=1, color=GAS_COLORS[k % 4], drawstyle="steps-post", label=g["label"])
                ax.legend(fontsize=8, frameon=False)
            else:
                ax.plot(s["step"], s["n"], lw=1, color=BLUE, drawstyle="steps-post")
            for x0 in (s.get("point_starts") or [])[1:]:
                ax.axvline(x0, color=C["muted"], ls=":", lw=1)
            ax.set_xlabel(t("r_mc_step"))
            ax.set_ylabel(t("r_gcmc_nmol"))
            p.show(fig, f2)
        cols = [s["n"]] + [s[f"n_{g['label']}"] for g in (r["gases"] if mix else ())]
        p.tables.append(("gcmc_count", ["production_step", "n_molecules"] + [f"n_{g['label']}" for g in (r["gases"] if mix else ())],
                         [list(z) for z in zip(s["step"], *cols)]))
    if mv:
        bb = p.box(f2, t("r_mc_moves"), expand=False)
        mrows = [[_word("r_mv_", k), v["proposed"], v["accepted"], f"{v['accepted'] / v['proposed']:.3f}" if v["proposed"] else "—"] for k, v in mv.items()]
        p.table(bb, "gcmc_moves", [t("r_mc_move"), t("r_mc_prop"), t("r_mc_accn"), t("r_mc_acc")], mrows, [160, 100, 100, 100], 6)
    # the check of two molecules is the program's own business: it has a tab only when there is something to say about it
    for c in r.get("pair_checks") or ([r["pair_check"]] if r.get("pair_check") else []):
        if c.get("status") in ("too_strong", "too_weak"):
            _gcmc_pair_tab(p, c, c.get("molecules") or r.get("molecule", ""))
    dens = [q for q in pts if q.get("density_xy")]
    if dens:
        f3 = p.tab(t("r_gcmc_density"))
        q = dens[-1]
        fig = p.figure(f3, "gcmc_density_xy", 6.0, 4.6)
        if fig is not None:
            import numpy as _np

            ax = fig.add_subplot(111)
            im = ax.imshow(_np.asarray(q["density_xy"]).T, origin="lower", cmap="viridis", aspect="auto")
            fig.colorbar(im, ax=ax).set_label(t("r_gcmc_dens_ax", p=q["value_kpa"]).replace(" (", "\n(", 1), fontsize=8)
            ax.set_xlabel("a")
            ax.set_ylabel("b")
            p.show(fig, f3)
        p.note(f3, t("r_gcmc_cube"))
    if unc.get("step"):
        f4 = p.tab(t("r_mc_unc"))
        fig = p.figure(f4, "gcmc_uncertainty", 9.6, 3.6)
        if fig is not None:
            ax = fig.add_subplot(111)
            ax.plot(unc["step"], unc["max_force_diff_ev_a"], marker="o", ms=3, lw=1, color=ORANGE)
            ax.axhline(unc.get("threshold_ev_a", 0.3), color=RED, ls="--", lw=1)
            ax.set_xlabel(t("r_mc_step"))
            ax.set_ylabel(t("r_mc_df"))
            p.show(fig, f4)
        p.tables.append(("gcmc_uncertainty", ["production_step", "max_force_diff_eV_per_A"],
                         [list(z) for z in zip(unc["step"], unc["max_force_diff_ev_a"])]))


def render_generic(p: StepPage, r: dict, step: dict) -> None:
    bb = p.box(p.area, t("r_b_result"), expand=False)
    p.kv(bb, [(k, _fmt(v)) for k, v in r.items() if not isinstance(v, dict) and k != "extras"])


RENDERERS: dict[str, Callable] = {"opt": render_opt, "cell": render_opt, "sp": render_sp, "eos": render_eos, "elastic": render_elastic,
                                  "phon": render_phon, "qha": render_qha, "bte": render_bte, "freq": render_freq, "ir": render_ir, "neb": render_neb, "ts": render_ts,
                                  "ads": render_ads, "surf": render_surf, "vac": render_vac, "nve": render_md, "nvt": render_md,
                                  "npt": render_md, "mc": render_mc, "gcmc": render_gcmc, "ce": render_ce, "hull": render_hull, "defect": render_defect}


EB_NAMES = {"energy_per_atom_ev": ("r_eb_e_atom", "eV"), "pressure_gpa": ("r_eb_p", "GPa"), "v0_a3": ("r_c_v0", "Å³"),
            "bulk_modulus_gpa": ("r_c_b", "GPa"), "c11_gpa": ("C11", "GPa"), "c12_gpa": ("C12", "GPa"), "c44_gpa": ("C44", "GPa"),
            "k_hill_gpa": ("K_H", "GPa"), "g_hill_gpa": ("G_H", "GPa"), "young_gpa": ("r_eb_young", "GPa"),
            "best_e_ads_ev": ("E_ads", "eV"), "gamma_j_m2": ("γ", "J/m²"), "e_vacancy_ev": ("E_f", "eV"),
            "formation_energy_ev_atom": ("r_c_hull_ef", "eV/atom"), "e_f_elements_ev": ("E_f (Δμ = 0)", "eV")}


def render_errorbars(p: StepPage, parent: tk.Frame, eb: dict) -> None:
    """Stage 30: each property with its committee spread, the members' own values, and the out-of-distribution check."""
    if eb.get("error"):
        p.note(parent, p.said(eb["error"]), warn=True)
        return
    members = list(eb.get("members") or [])
    ood = bool(eb.get("out_of_distribution"))
    p.cards([(t("r_eb_members"), str(len(members)), ", ".join(m.split("/", 1)[-1] or m for m in members), None),
             (t("r_eb_fspread"), f"{eb.get('force_spread_max_ev_a', 0):.3f} eV/Å", t("r_eb_limit", v="0.15 eV/Å"),
              C["warn_fg"] if ood else C["good_fg"]),
             (t("r_eb_espread"), f"{eb.get('energy_spread_mev_atom', 0):.1f} meV/atom", t("r_eb_limit", v="25 meV/atom"),
              C["warn_fg"] if ood else C["good_fg"])], parent=parent)
    rows = []
    for key, v in (eb.get("values") or {}).items():
        name, unit = EB_NAMES.get(key, (key, ""))
        name = t(name) if name.startswith("r_") else name
        val = v.get("value")
        rows.append([f"{name} ({unit})" if unit else name, _fmt(val) if val is not None else "—", f"± {v.get('std', 0):g}"]
                    + [_fmt(v.get("members", {}).get(m)) for m in members])
    bb = p.box(parent, t("r_b_errorbars"))
    p.table(bb, "errorbars", [t("r_col_property"), t("r_col_value"), "±"] + [m.split("/", 1)[-1] or m for m in members],
            rows, [170, 100, 80] + [110] * len(members), 12)
    p.note(bb, p.said(eb.get("note")))
    if ood:
        p.note(bb, t("r_eb_ood"), warn=True)


def render_extras(p: StepPage, parent: tk.Frame, ex: dict) -> None:
    """Model-specific outputs saved with the step (magnetic moments, dipole/charges, uncertainty)."""
    if ex.get("error"):
        p.note(parent, p.said(ex["error"]), warn=True)
    syms = ex.get("symbols") or []
    if ex.get("magmoms"):
        m = ex["magmoms"]
        mean = sum(m) / len(m)
        p.cards([(t("r_c_total_mag"), f"{ex.get('total_magmom', sum(m)):.2f} μB", t("r_c_atoms_n", n=len(m)), BLUE),
                 (t("r_c_mean"), f"{mean:.3f} μB/{t('r_atom_short')}", "", None),
                 (t("r_c_max"), f"{max(m):.3f} μB", t("r_c_atom", n=m.index(max(m)) + 1), None),
                 (t("r_c_min"), f"{min(m):.3f} μB", t("r_c_atom", n=m.index(min(m)) + 1), None)], parent)
        a, b = p.split(parent, (2, 3))
        bb = p.box(a, t("r_b_magmoms"))
        p.table(bb, "magmoms", [t("r_ax_atom"), "m (μB)"], [[f"{i + 1}  {syms[i] if i < len(syms) else ''}", f"{v:.3f}"] for i, v in enumerate(m)], [120, 100], 14)
        bb = p.box(b, t("r_b_distribution"))
        fig = p.figure(bb, "magmoms", 5.6, 3.4)
        if fig is not None:
            ax = fig.add_subplot(111)
            low = [v < mean - 0.05 * max(1.0, abs(mean)) for v in m]
            ax.bar(range(1, len(m) + 1), m, color=[RED if x else BLUE for x in low])
            ax.set_xlabel(t("r_ax_atom"))
            ax.set_ylabel("m (μB)")
            _int_ticks(ax)
            ax.set_title(t("r_mag_red"), fontsize=8)
            p.show(fig, bb)
    if ex.get("dipole_eA") is not None or ex.get("charges"):
        bb = p.box(parent, t("r_b_dipole"), expand=False)
        if ex.get("dipole_eA") is not None:
            d = ex["dipole_eA"]
            p.kv(bb, [("μ (e·Å)", ", ".join(f"{x:.4f}" for x in d)), ("|μ| (D)", _fmt(ex.get("dipole_debye")))])
            p.note(bb, t("r_axes_loaded"))
        if ex.get("charges"):
            q = ex["charges"]
            p.table(bb, "charges", [t("r_ax_atom"), "q (e)"], [[f"{i + 1}  {syms[i] if i < len(syms) else ''}", f"{v:.4f}"] for i, v in enumerate(q)], [120, 100], 10)
        if ex.get("fukui_functions"):
            label(bb, "Fukui: " + _fmt(ex["fukui_functions"]), 9, color=C["muted"], wrap=700).pack(fill="x", pady=(6, 0))
        if ex.get("polarizability"):
            label(bb, t("out_polarizability") + ": " + _fmt(ex["polarizability"]), 9, color=C["muted"], wrap=700).pack(fill="x")
    unc = ex.get("force_error_est_ev_a") or ex.get("committee_force_std_per_atom")
    if unc:
        conf = bool(ex.get("force_error_est_ev_a"))
        thr = 0.1
        p.cards([(t("r_c_unc_max"), f"{max(unc):.3f} eV/Å", t("r_c_unc_conf") if conf else t("r_c_unc_committee"), BLUE),
                 (t("r_c_unc_mean"), f"{sum(unc) / len(unc):.3f} eV/Å", "", None),
                 (t("r_c_unc_over"), str(sum(1 for u in unc if u > thr)), t("r_c_unc_thr", v=thr), C["warn_fg"] if max(unc) > thr else C["good_fg"])]
                + ([(t("r_c_unc_e"), f"{ex['committee_energy_std_ev']:.4f} eV", "σ(E)", None)] if ex.get("committee_energy_std_ev") is not None else []),
                parent)
        bb = p.box(parent, t("r_b_uncertainty"))
        fig = p.figure(bb, "uncertainty", 8.0, 3.2)
        if fig is not None:
            ax = fig.add_subplot(111)
            ax.bar(range(1, len(unc) + 1), unc, color=[ORANGE if u > thr else BLUE for u in unc])
            ax.axhline(thr, color=RED, ls="--", lw=0.8)
            _int_ticks(ax)
            ax.set_xlabel(t("r_ax_atom"))
            ax.set_ylabel("eV/Å")
            p.show(fig, bb)
        p.tables.append(("uncertainty", [t("r_ax_atom"), "eV/Å"], [[i + 1, u] for i, u in enumerate(unc)]))
    if ex.get("committee_error"):
        p.note(parent, p.said(ex["committee_error"]), warn=True)


class WorkflowResultsWindow(tk.Toplevel):
    def __init__(self, master: tk.Misc, data: dict, on_load_structure: Callable[[str], Any] | None = None,
                 on_send_md: Callable[[str], Any] | None = None, on_paper_project: Callable[[tk.Misc], Any] | None = None,
                 on_analyse: Callable[[str], Any] | None = None) -> None:
        super().__init__(master)
        self.data = data
        self.on_load_structure = on_load_structure
        self.on_send_md = on_send_md
        self.on_analyse = on_analyse
        self.on_paper_project = on_paper_project  # returns the Active Learning project folder to add to (or None)
        self.fill_area = lambda: (0, 0, self.winfo_screenwidth(), self.winfo_screenheight() - 60)
        self._fill_restore = None
        self.canvas = None
        self.page: StepPage | None = None
        self.warnings_open = False
        self.mp_busy: set[int] = set()                             # steps whose comparison is being fetched
        self.mp_endpoint: str | None = None                        # another address of the Materials Project (tests)
        self._dragged = False                                      # the divider between the list and the page, by hand
        apply_style(self)
        self.configure(bg=C["bg"])
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{min(1400, sw - 40)}x{min(880, sh - 80)}+30+30")
        self._own_size = True                                      # see ui/theme.py, _roomy
        self.minsize(560, 300)
        self._index: dict[str, tuple[int, int | None]] = {}
        i18n.add_listener(self._on_language)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self._build()
        self._drawn_in = C["bg"]
        self.bind("<<ThemeChanged>>", lambda e: e.widget is self and self.after(80, self._recolour), add="+")

    def _recolour(self) -> None:
        """Charts and numbers in the colours of a new theme. Tk reports every small change of a style too: only a real change draws again."""
        if self.winfo_exists() and self._drawn_in != C["bg"]:
            self._drawn_in = C["bg"]
            self._show()

    def close(self) -> None:
        i18n.remove_listener(self._on_language)
        self.destroy()

    def _on_language(self, _lang: str) -> None:
        try:
            sel = self.tree.selection()
            for ch in self.winfo_children():
                ch.destroy()
            self._build(sel[0] if sel else None)
        except tk.TclError:
            pass

    def _build(self, select: str | None = None) -> None:
        d = self.data
        self.title(t("r_title"))
        counts = d.get("counts", {})
        sub = (" / ".join(str(x) for x in (d.get("model_family"), d.get("model_variant")) if x) + " · " +
               t("r_finished", ok=counts.get("ok", 0), failed=counts.get("failed", 0), skipped=counts.get("skipped", 0)) +
               f" · {d.get('time_s', '')} s")
        sub = shown(sub)
        head = window_header(self, t("r_title"), sub)
        head.pack(fill="x")
        about = head.winfo_children()[1]
        from ui import icons
        from ui.widgets import Tooltip
        folder = icons.put(button(head, t("r_open_folder"), lambda: open_folder(str(d.get("output_dir", ""))), small=True), "folder")
        icons.fold(folder, True)
        Tooltip(folder, t("r_open_folder"))
        folder.pack(side="right", padx=10)
        # ⤢ Enlarge: fills the Workbench's work area when it opened from there (fill_area), else the screen
        from ui.workbench.child_windows import add_fill_button
        self.fill_button = add_fill_button(self, head, lambda: self.fill_area(),
                                           make_button=lambda h, txt, cmd: button(h, txt, cmd, small=True))
        self.fill_button.pack(side="right")
        self.msg = tk.Label(head, text="", font=fnt(FONT, 9), bg=C["card"], fg=C["good_fg"])
        self.msg.pack(side="right", padx=6)
        about.pack_forget()                                        # last: in a narrow window this line gets shorter, not the buttons
        about.configure(anchor="w")
        about.pack(side="left", padx=4, fill="x", expand=True)
        meter = tkfont.Font(root=self, font=about.cget("font"))

        def _shorter(e):
            n = len(sub)
            if meter.measure(sub) > e.width - 2:
                n = max(0, int(n * e.width / meter.measure(sub)))
                while n > 0 and meter.measure(sub[:n] + "…") > e.width - 2:
                    n -= 1
            text = sub if n == len(sub) else sub[:n].rstrip() + "…" if n > 3 else ""
            if about.cget("text") != text:
                about.configure(text=text)
        about.bind("<Configure>", _shorter, add="+")
        foot = Flow(self, bg=C["card"], highlightbackground=C["line"], highlightthickness=1)
        foot.pack(side="bottom", fill="x", padx=10, pady=(0, 10))
        body = self.panes = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=10, pady=10)
        left = tk.Frame(body, bg=C["card"], highlightbackground=C["line"], highlightthickness=1)
        body.add(left, weight=0)
        cols = ("status", "time")
        self.tree = ttk.Treeview(left, columns=cols, show="tree headings", selectmode="browse", style="Kit.Treeview")
        self.tree.heading("#0", text=t("r_col_step"))
        self.tree.heading("status", text=t("r_col_status"))
        self.tree.heading("time", text=t("r_col_time"))
        bold = tkfont.Font(root=self, font=fnt(FONT, 9, "bold"))
        names = [f"{s.get('name')} ({s.get('formula')})" for s in d.get("structures", [])]
        steps = [f"{k + 1}. {t('calc_' + x['id'])}" + (f" · {t('ui_auto_short')}" if x.get("auto") else "") for s in d.get("structures", [])
                 for k, x in enumerate(s.get("steps", []))]
        need = max([bold.measure(t("r_col_step")) + 20] + [bold.measure(x) + 34 for x in names] + [bold.measure(x) + 54 for x in steps])
        self.tree.column("#0", width=need, minwidth=60)
        wide = {}
        for key, texts, w0 in (("status", [t("r_col_status")] + [t("r_status_" + k) for k in ("ok", "failed", "skipped")], 60),
                               ("time", [t("r_col_time"), "99999 s"], 50)):
            wide[key] = max(w0, max(bold.measure(x) for x in texts) + 14)
            self.tree.column(key, width=wide[key], stretch=False, anchor="e" if key == "time" else "w")
            self.tree.heading(key, anchor="e" if key == "time" else "w")
        self.tree.tag_configure("failed", foreground=C["red"])
        self.tree.tag_configure("skipped", foreground=C["muted"])
        self.tree.tag_configure("struct", font=fnt(FONT, 9, "bold"))
        bar = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)

        def _bar(lo, hi):
            bar.set(lo, hi)
            out = float(lo) > 0 or float(hi) < 1
            if out and not bar.winfo_manager():
                bar.pack(side="right", fill="y", before=self.tree)
            elif not out and bar.winfo_manager():
                bar.pack_forget()
        self.tree.configure(yscrollcommand=_bar)
        self.tree.pack(side="left", fill="both", expand=True, padx=4, pady=4)

        def _which(e):                                            # a narrow list leaves out the time, which stands on the page too, not the names
            want = tuple(k for k in cols if k == "status" or need + sum(wide.values()) <= e.width)
            if tuple(map(str, self.tree["displaycolumns"])) != want:
                self.tree.configure(displaycolumns=want)
            room = e.width - sum(wide[k] for k in want) - 8
            for iid, text in self._names.items():                # a name longer than its column ends in "…"
                left_, f_ = room - (24 if "_" not in iid else 44), bold if "_" not in iid else plain
                full = long.setdefault(iid, f_.measure(text))
                n_ = len(text) if full <= left_ else max(4, int(len(text) * left_ / full))
                while 4 < n_ < len(text) and f_.measure(text[:n_] + "…") > left_:
                    n_ -= 1
                self.tree.item(iid, text=text if n_ == len(text) else text[:n_].rstrip() + "…")
        self.tree.bind("<Configure>", _which, add="+")
        self._list_need = need + sum(wide.values()) + 40
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._show())
        plain = tkfont.Font(root=self, font=ttk.Style(self).lookup("Kit.Treeview", "font") or "TkDefaultFont")
        self._names: dict[str, str] = {}
        long: dict[str, int] = {}                                 # their widths, measured once
        first = None
        for si, s in enumerate(d.get("structures", [])):
            sid = f"s{si}"
            self.tree.insert("", "end", iid=sid, text=f"{s.get('name')} ({s.get('formula')})", open=True, tags=("struct",))
            self._index[sid] = (si, None)
            self._names[sid] = f"{s.get('name')} ({s.get('formula')})"
            for ri, r in enumerate(s.get("steps", [])):
                rid = f"s{si}_{ri}"
                auto = f" · {t('ui_auto_short')}" if r.get("auto") else ""
                self.tree.insert(sid, "end", iid=rid, text=f"{ri + 1}. {t('calc_' + r['id'])}{auto}",
                                 values=(t("r_status_" + r["status"]), f"{r.get('time_s', 0):.0f} s"), tags=(r["status"],))
                self._index[rid] = (si, ri)
                self._names[rid] = f"{ri + 1}. {t('calc_' + r['id'])}{auto}"
                if first is None and r["status"] == "ok":
                    first = rid
        self.right = tk.Frame(body, bg=C["bg"], padx=4)
        body.add(self.right, weight=1)
        body.bind("<Configure>", lambda _e: self.after_idle(self._share), add="+")
        body.bind("<B1-Motion>", lambda _e: setattr(self, "_dragged", True), add="+")
        self.right.rowconfigure(1, weight=1)
        self.right.columnconfigure(0, weight=1)
        self.page_head = tk.Frame(self.right, bg=C["bg"])
        self.page_head.grid(row=0, column=0, sticky="ew")
        self.page_scroll = Scroll(self.right, fill=True)           # scrolls only when the page needs more than the window has
        self.bind("<Configure>", lambda _e: self.refit(), add="+")   # any part that changed size (a note that wraps, a chart) counts
        self.page_holder = self.page_scroll.inner
        self.page_scroll.grid(row=1, column=0, sticky="nsew")
        self.btn_load = button(foot, t("r_load_structure"), self._load, small=True)
        foot.add(self.btn_load)
        self.btn_csv = button(foot, t("r_export_csv"), self._export_csv, small=True)
        foot.add(self.btn_csv)
        self.btn_fig = button(foot, t("r_export_fig"), self._export_fig, small=True)
        foot.add(self.btn_fig)
        self.btn_folder = button(foot, t("r_open_step_folder"), self._open_step_folder, small=True)
        foot.add(self.btn_folder)
        if self.on_analyse:
            self.btn_analyse = button(foot, t("r_analyse"), self._analyse, small=True)
            foot.add(self.btn_analyse)
        if self.on_send_md:
            self.btn_md = button(foot, t("r_send_md"), self._send_md, small=True)
            foot.add(self.btn_md)
        self.btn_paper = None
        if self.on_paper_project:
            self.btn_paper = button(foot, t("r_add_paper"), self._add_to_paper, small=True)
            foot.add(self.btn_paper)
        target = select if select and self.tree.exists(select) else (first or ("s0" if self.tree.exists("s0") else None))
        if target:
            self.tree.selection_set(target)
            self.tree.see(target)
            self._show()

    def _share(self) -> None:
        """The list gets what it needs, at most a third of the window, until the divider is moved by hand."""
        if self._dragged or not self.panes.winfo_exists() or self.panes.winfo_width() <= 1:
            return
        width = self.panes.winfo_width()
        want = min(self._list_need, max(int(0.34 * width), int(min(190 * _px(self), 0.38 * width))))
        if self.panes.sashpos(0) != want:
            self.panes.sashpos(0, want)

    def flash(self, text: str) -> None:
        try:
            self.msg.configure(text=text)
            self.after(2500, lambda: self.msg.winfo_exists() and self.msg.configure(text=""))
        except tk.TclError:
            pass

    # ------------------------------------------------------------------
    def _current(self) -> tuple[dict, dict | None]:
        sel = self.tree.selection()
        if not sel:
            return {}, None
        si, ri = self._index[sel[0]]
        s = self.data["structures"][si]
        return s, (s["steps"][ri] if ri is not None else None)

    def _structure_file(self) -> str | None:
        s, r = self._current()
        if r is not None:
            files = r.get("files", [])
            for pref in ("best_adsorption", "transition_state", "relaxed", "optimized", "vacancy", "slab", "_last_frame", "structure"):
                f = next((f for f in files if pref in Path(f).name and f.endswith(".extxyz")), None)
                if f:
                    return f
            f = next((f for f in files if f.endswith((".extxyz", ".cif")) and "trajectory" not in f and "neb_images" not in f), None)
            if f:
                return f
            return None
        return s.get("final_structure")

    def _load(self) -> None:
        path = self._structure_file()
        if path and self.on_load_structure:
            self.on_load_structure(path)
            self.flash(t("r_loaded"))

    def _trajectory_file(self) -> str | None:
        _s, r = self._current()
        files = (r or {}).get("files") or []
        return next((f for f in files if f.endswith(".extxyz") and "trajectory" in Path(f).name and "neb_images" not in f
                     and Path(f).exists()), None)

    def _analyse(self) -> None:
        """The step's trajectory, or its final structure when it has none, in the analysis window."""
        path = self._trajectory_file() or self._structure_file()
        if path:
            self.on_analyse(path)

    def _send_md(self) -> None:
        path = self._trajectory_file()
        if not path:
            messagebox.showinfo(t("r_send_md"), t("r_send_md_none"), parent=self)
            return
        if self.on_send_md:
            self.on_send_md(path)

    def add_to_paper(self, al_project_root) -> Path | None:
        """Write the shown result (plots, tables, settings) into the paper package of an Active Learning project."""
        from core.reports.paper_export import add_result
        if self.page is None or not (self.page.figures or self.page.tables):
            return None
        s, r = self._current()
        return add_result(al_project_root, self.data, s, r, figures=list(self.page.figures), tables=list(self.page.tables))

    def _add_to_paper(self) -> None:
        if self.page is None or not (self.page.figures or self.page.tables):
            messagebox.showinfo(t("r_add_paper"), t("r_add_paper_none"), parent=self)
            return
        try:
            target = self.on_paper_project(self) if self.on_paper_project else None
            if not target:
                return
            folder = self.add_to_paper(target)
        except Exception as exc:
            messagebox.showerror(t("r_add_paper"), f"{exc}", parent=self)
            return
        if folder is not None:
            messagebox.showinfo(t("r_add_paper"), t("r_add_paper_done", f=str(folder)), parent=self)

    def _open_step_folder(self) -> None:
        s, r = self._current()
        files = (r or {}).get("files") or []
        if files:
            open_folder(str(Path(files[0]).parent))
        elif s.get("final_structure"):
            open_folder(str(Path(s["final_structure"]).parent))
        else:
            open_folder(str(self.data.get("output_dir", "")))

    def _export_csv(self) -> None:
        if self.page is None or not self.page.tables:
            return
        s, r = self._current()
        stem = f"{s.get('name', 'result')}_{r['id'] if r else 'summary'}"
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".csv", initialfile=f"{stem}.csv",
                                            initialdir=str(self.data.get("output_dir", "")), filetypes=[("CSV", "*.csv")])
        if not path:
            return
        written = self.write_csv(path)
        self.flash(t("r_saved_n", n=len(written)))

    def write_csv(self, path: str) -> list[str]:
        """Write the page's tables: the first to ``path``, the others next to it with their name appended."""
        base = Path(path)
        out = []
        for k, (name, cols, rows) in enumerate(self.page.tables if self.page else []):
            target = base if k == 0 else base.with_name(f"{base.stem}_{name}{base.suffix or '.csv'}")
            with open(target, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(cols)
                w.writerows(rows)
            out.append(str(target))
        return out

    def _export_fig(self) -> None:
        if self.page is None or not self.page.figures:
            return
        fig_name, fig = self._visible_figure()
        s, r = self._current()
        stem = f"{s.get('name', 'result')}_{fig_name}"
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".png", initialfile=f"{stem}.png",
                                            initialdir=str(self.data.get("output_dir", "")),
                                            filetypes=[("PNG", "*.png"), ("SVG", "*.svg"), ("PDF", "*.pdf")])
        if path:
            fig.savefig(path, dpi=200, bbox_inches="tight")
            self.flash(t("r_saved_n", n=1))

    def _visible_figure(self):
        p = self.page
        if p.nb is not None:
            try:
                tab = p.nb.nametowidget(p.nb.select())
                for name, fig in p.figures:
                    w = fig.canvas.get_tk_widget() if hasattr(fig.canvas, "get_tk_widget") else None
                    if w is not None and str(w).startswith(str(tab)):
                        return name, fig
            except (tk.TclError, KeyError):
                pass
        return p.figures[0]

    # ------------------------------------------------------------------
    def _show(self) -> None:
        s, r = self._current()
        for ch in self.page_head.winfo_children():
            ch.destroy()
        self.page_head.unbind("<Configure>")
        for ch in self.page_holder.winfo_children():
            ch.destroy()
        self.canvas = None
        page = StepPage(self.page_holder, self)
        page.pack(fill="both", expand=True)
        self.page = page
        if r is None:
            self._overview(page, s)
        else:
            self._step(page, s, r)
        has_struct = bool(self._structure_file())
        self.btn_load.configure(state="normal" if has_struct and self.on_load_structure else "disabled")
        self.btn_csv.configure(state="normal" if page.tables else "disabled")
        self.btn_fig.configure(state="normal" if page.figures else "disabled")
        if self.btn_paper is not None:
            self.btn_paper.configure(state="normal" if (page.figures or page.tables) else "disabled")
        if page.nb is not None:
            page.nb.bind("<<NotebookTabChanged>>", lambda _e: self.after_idle(self.refit), add="+")
        self.refit()

    def fetch_elastic(self, step: dict, r: dict, key: str) -> None:
        """Ask the Materials Project about the crystal of an elastic step, in the background; the answer is kept in the folder of the step."""
        import threading
        from core.reports import mp_elastic, mp_refs
        if id(step) in self.mp_busy:
            return
        self.mp_busy.add(id(step))
        box: dict = {}

        def work() -> None:
            try:
                box["found"] = mp_elastic.fetch(r, key, endpoint=self.mp_endpoint or mp_refs.ENDPOINT)
            except Exception as exc:                             # the messages of MPError never hold the key
                e = str(exc)
                box["error"] = "em_e_key" if "401" in e else "em_e_net" if "no connection" in e or isinstance(exc, OSError) else "em_e_spglib" if "spglib" in e else f"{e}."

        def done() -> None:
            if th.is_alive():
                self.after(150, done)
                return
            self.mp_busy.discard(id(step))
            step.pop("_mp_error", None)
            if "error" in box:
                step["_mp_error"] = box["error"]
            else:
                mp_refs.save_key(key)                            # it worked
                step["_mp_elastic"] = box["found"]
                mp_elastic.save(step, box["found"])
            if self._current()[1] is step:                       # the same page is still open: draw it again, on the same tab
                at = self.page.nb.index("current") if self.page is not None and self.page.nb is not None else 0
                top = self.page_scroll.canvas.yview()[0]
                self._show()
                self.page.nb.select(at)
                self.refit()
                self.after_idle(lambda: self.winfo_exists() and self.page_scroll.canvas.yview_moveto(top))
        th = threading.Thread(target=work, daemon=True)
        th.start()
        self.after(150, done)

    def refit(self) -> None:
        if not self.page_scroll.winfo_exists():
            return
        nb = getattr(self.page, "nb", None)
        if nb is not None and nb.winfo_exists() and nb.select():  # the page is as high as the open tab needs, not as the highest one
            need = nb.nametowidget(nb.select()).winfo_reqheight()
            if need > 1 and need != int(str(nb.cget("height")) or 0):
                nb.configure(height=need)
        self.page_scroll.refit()

    def _overview(self, page: StepPage, s: dict) -> None:
        size = label(self.page_head, f"   {s.get('natoms')} {t('ui_atoms')} · {t('kind_' + s.get('kind', 'bulk'))}", 10, color=C["muted"], bg=C["bg"])
        size.pack(side="right")                                  # packed first: a long name goes on in a second line and leaves it its place
        name = label(self.page_head, f"{s.get('name')} · {s.get('formula')}", 13, True, bg=C["bg"])
        autowrap(name, margin=4).pack(side="left", fill="x", expand=True)
        steps = s.get("steps", [])
        n = {k: sum(1 for x in steps if x["status"] == k) for k in ("ok", "failed", "skipped")}
        page.cards([(t("r_status_ok"), str(n["ok"]), "", C["good_fg"]), (t("r_status_failed"), str(n["failed"]), "", RED if n["failed"] else None),
                    (t("r_status_skipped"), str(n["skipped"]), "", None),
                    (t("r_c_total_time"), f"{sum(x.get('time_s', 0) for x in steps):.0f} s", "", None)])
        from services.calculators.mlip_worker import said_in
        bb = page.box(page, t("r_b_summary"))
        rows = [[f"{i + 1}. {t('calc_' + x['id'])}", t("r_status_" + x["status"]), _headline(x) or said_in(i18n.get_language(), x, x.get("error") or "")] for i, x in enumerate(steps)]
        page.table(bb, "summary", [t("r_col_step"), t("r_col_status"), t("r_col_headline")], rows, [220, 80, 560], 16,
                   tags=["bad" if x["status"] == "failed" else ("warn" if x["status"] == "skipped" else "") for x in steps])
        if s.get("final_structure"):
            page.note(bb, t("r_final_structure", path=s["final_structure"]))

    def _step(self, page: StepPage, s: dict, r: dict) -> None:
        status, page.step = r["status"], r
        name = label(self.page_head, t("calc_" + r["id"]), 13, True, bg=C["bg"])
        name.pack(side="left")
        st_map = {"ok": "ok", "failed": "warn", "skipped": "no"}
        badge(self.page_head, st_map.get(status, "no"), t("r_status_" + status)).pack(side="left", padx=8)
        label(self.page_head, f"{r.get('time_s', 0):.1f} s · {t('kind_' + r['kind']) if r.get('kind') else ''}", 9, color=C["muted"],
              bg=C["bg"]).pack(side="left")
        line = label(self.page_head, _headline(r), 9, bg=C["bg"]) if r.get("headline") else None
        rest = self.page_head.winfo_children()[1:3]

        def put(_e=None, head=self.page_head):                   # the name wraps in a narrow window; the key numbers beside it when they fit, otherwise on a line of their own
            if not name.winfo_exists():
                return
            room = head.winfo_width()
            beside_name = sum(w.winfo_reqwidth() for w in rest) + 34
            if room > 1:
                name.configure(font=fnt(FONT, 13, "bold"), wraplength=0)
                if name.winfo_reqwidth() + beside_name > room:
                    name.configure(font=fnt(FONT, 10, "bold"), wraplength=max(120, room - beside_name))
            if line is None:
                return
            line.configure(wraplength=max(200, room - 4))
            beside = name.winfo_reqwidth() + beside_name + line.winfo_reqwidth() <= room or room <= 1
            if line._beside != beside:
                line._beside = beside
                line.pack_forget()
                if beside:
                    line.pack(side="left", padx=(12, 0))
                else:
                    line.pack(side="bottom", anchor="w", before=head.winfo_children()[0])
        if line is not None:
            line._beside = None
        self._head_bind = self.page_head.bind("<Configure>", put)
        put()
        if status != "ok":
            page.note(page, page.said(r.get("error")) or t("r_status_" + status), warn=status == "failed")
            return
        page.warnings(r.get("warnings") or [])
        tk.Frame(page, height=6, bg=C["bg"]).pack()
        res = r.get("results") or {}
        ex = res.get("extras") or {}
        files = r.get("files") or []
        render = RENDERERS.get(r["id"], render_generic)
        try:
            if r["id"] == "freq" and self._after_ts(s, r):
                render_freq(page, res, r, ts_expected=True)
            else:
                render(page, res, r)
        except Exception as exc:  # a broken page must not break the window
            page.note(page, f"{t('r_no_plot')} ({type(exc).__name__}: {exc})", warn=True)
            render_generic(page, res, r)
        if not page.tables and page.shown:                       # a result of a few numbers can be saved and put into the paper package too
            page.tables.append(("result", [t("r_col_property"), t("r_col_value"), ""], [list(x) for x in page.shown]))
        if res.get("errorbars"):
            tb = page.tab(t("r_t_errorbars"))
            tb._fixed = True                                     # its parts keep their height; the page scrolls
            render_errorbars(page, tb, res["errorbars"])
        if ex:
            tb = page.tab(t("r_t_extras"))
            tb._fixed = True                                     # its parts keep their height; the page scrolls
            render_extras(page, tb, ex)
        if files:
            tv = page.table(page.tab(t("r_t_files")), "files", [t("r_col_file")], [[f] for f in files], [900], 14, export=False)
            tv.bind("<Double-1>", lambda _e: self._open_step_folder())

    @staticmethod
    def _after_ts(s: dict, r: dict) -> bool:
        """Frequencies run on a transition state (last branch step before them is NEB or TS): one imaginary mode expected."""
        ids = [x["id"] for x in s.get("steps", [])]
        k = s["steps"].index(r)
        branch = [i for i in ids[:k] if i in ("ads", "neb", "ts")]
        return bool(branch) and branch[-1] in ("neb", "ts")
