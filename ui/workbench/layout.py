"""Which parts of the Workbench window are open, and how large: remembered between starts.

The 3D view is what the window is for, so everything around it can be closed and opened again: the Project Explorer
(left), the Inspector (right), the jobs table (below) and the guide row. A closed side panel leaves a narrow strip at
the window's edge that opens it with one click; the Window menu has the same switches. Widths and the height of the
jobs table are changed by dragging the dividers.

The choices are kept in <studio root>/.workbench_state/layout.json. As long as the user has made no choice, the size of
the window decides: on a laptop screen the Inspector and the jobs table start closed.
"""
from __future__ import annotations

import json
import tkinter as tk
from pathlib import Path

from services.i18n import i18n
from ui.textsize import fnt

WIDE = 1600        # from this window width on, the Inspector starts open
TALL = 900         # from this window height on, the jobs table starts open
LIMITS = {"left_w": (200, 700), "right_w": (240, 800), "jobs_h": (90, 700)}
DEFAULTS = {"left_w": 284, "right_w": 310, "jobs_h": 150}


def load(state_dir) -> dict:
    """The stored choices; a damaged or missing file gives none."""
    try:
        data = json.loads((Path(state_dir) / "layout.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    if not isinstance(data, dict):
        return {}
    out = {k: data[k] for k in ("left", "right", "jobs") if isinstance(data.get(k), bool)}
    if isinstance(data.get("window"), str):                    # size and place of the main window (basics.py)
        out["window"] = data["window"]
    if isinstance(data.get("zoomed"), bool):
        out["zoomed"] = data["zoomed"]
    for k, (lo, hi) in LIMITS.items():
        v = data.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            out[k] = int(min(hi, max(lo, v)))
    return out


def save(state_dir, **values) -> dict:
    data = load(state_dir)
    data.update(values)
    try:
        (Path(state_dir) / "layout.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    except (OSError, TypeError):
        pass
    return data


def is_open(data: dict, part: str, width: int, height: int) -> bool:
    """The user's choice, else what fits: the explorer always, the Inspector on a wide, the jobs on a tall window."""
    if part in data:
        return data[part]
    return {"left": True, "right": width >= WIDE, "jobs": height >= TALL}[part]


class EdgeStrip(tk.Canvas):
    """The narrow strip a closed side panel leaves at the window's edge: its name, written upwards. A click opens it."""

    def __init__(self, master, key: str, arrow: str, pal: dict, command) -> None:
        super().__init__(master, width=24, highlightthickness=1, highlightbackground=pal["line"], bg=pal["surface"], cursor="hand2",
                         takefocus=1)
        self._theme_keep = True                    # coloured here (also after a theme change, see retint)
        self.key, self.arrow, self.pal = key, arrow, pal
        self.command = command
        self.bind("<Button-1>", lambda _e: self.command())
        for k in ("<Return>", "<space>"):
            self.bind(k, lambda _e: self.command())
        self.bind("<Enter>", lambda _e: self.configure(bg=self.pal["hover"]))
        self.bind("<Leave>", lambda _e: self.configure(bg=self.pal["surface"]))
        self.bind("<Configure>", lambda _e: self.draw())
        from ui.widgets import Tooltip
        Tooltip(self, lambda: i18n.t("lo_open_tip"))

    def draw(self) -> None:
        self.delete("all")
        w = max(24, self.winfo_width())
        self.create_text(w // 2, 14, text=self.arrow, fill=self.pal["accent"], font=fnt("Segoe UI", 10, "bold"))
        self.create_text(w // 2, 30, text=i18n.t(self.key), angle=90, anchor="e", fill=self.pal["ink"], font=fnt("Segoe UI", 9))

    def retint(self) -> None:
        self.configure(bg=self.pal["surface"], highlightbackground=self.pal["line"])
        self.draw()


def grip(paned: tk.PanedWindow) -> None:
    """Dividers one can see and find: a wider line in a clearer colour and the resize pointer."""
    vertical = str(paned.cget("orient")) == "vertical"
    paned.configure(sashwidth=7, sashrelief="raised", sashpad=0, opaqueresize=True, borderwidth=0,
                    sashcursor="sb_v_double_arrow" if vertical else "sb_h_double_arrow")
