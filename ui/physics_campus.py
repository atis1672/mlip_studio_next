"""Where the physics laboratories went (stage 52): from 2.4.0 the Particle Lab and the Optics & Laser Lab are a separate,
free program, Physics Campus. The start screen and Tools > Physics Laboratories open this small window, which says so
and opens the program's page in the browser. Nothing here starts or installs anything."""
from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import ttk

from services.i18n import i18n
from ui.textsize import fnt

t = i18n.t
PAGE = "https://github.com/atis1672/physics-campus"
RELEASES = PAGE + "/releases/latest"


def open_page(url: str = PAGE) -> bool:
    try:
        return bool(webbrowser.open(url))
    except Exception:
        return False


def show_physics_campus(parent) -> tk.Toplevel:
    """Small window: the laboratories are now Physics Campus; buttons open its page and its latest release."""
    win = tk.Toplevel(parent)
    win.title(t("pc_title"))
    win.transient(parent)
    win.resizable(False, False)
    frm = ttk.Frame(win, padding=14)
    frm.pack(fill="both", expand=True)
    ttk.Label(frm, text=t("pc_title"), font=fnt("TkDefaultFont", 13, "bold")).pack(anchor="w")
    ttk.Label(frm, text=t("pc_text"), wraplength=500, justify="left").pack(anchor="w", pady=(6, 4))
    try:
        from ui import theme
        link = theme.palette()["accent"]
    except Exception:
        link = "#2f6fd6"
    ttk.Label(frm, text=PAGE, foreground=link).pack(anchor="w", pady=(0, 10))
    row = ttk.Frame(frm)
    row.pack(fill="x")
    win.btn_page = ttk.Button(row, text=t("pc_open"), command=lambda: open_page(PAGE))
    win.btn_page.pack(side="left")
    win.btn_release = ttk.Button(row, text=t("pc_download"), command=lambda: open_page(RELEASES))
    win.btn_release.pack(side="left", padx=6)
    ttk.Button(row, text=t("start_close"), command=win.destroy).pack(side="right")
    win.bind("<Escape>", lambda e: win.destroy())
    try:
        win.update_idletasks()
        win.geometry(f"+{parent.winfo_rootx() + 40}+{parent.winfo_rooty() + 40}")
    except tk.TclError:
        pass
    return win
