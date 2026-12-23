"""Timers left behind by closed laboratory windows (a copy of sweep_timers and install_timer_sweep from ui/widgets.py)."""
from __future__ import annotations

import tkinter as tk


def sweep_timers(root, every: bool = False) -> int:
    """Remove the timers whose Python function went away with its window. Without this Tk reports each of them on stderr as
    'invalid command name "..._poll"'. Returns how many were removed. every: all timers."""
    n = 0
    try:
        for job in root.tk.splitlist(root.tk.call("after", "info")):
            what = root.tk.splitlist(root.tk.call("after", "info", job))
            script = root.tk.splitlist(what[0]) if what else ()
            if every or script and str(script[0])[:1].isdigit() and not root.tk.call("info", "commands", script[0]):     # tkinter's names start with a number
                root.tk.call("after", "cancel", job)
                n += 1
    except tk.TclError:
        pass
    return n


def install_timer_sweep(root) -> None:
    """After every closed window (once per Tk interpreter, from lab_common.theme)."""
    def closed(e):
        if e.widget is root:
            return
        sweep_timers(root)
        try:
            root.after(0, lambda: sweep_timers(root))                  # the window's own timers lose their function just after this event
        except tk.TclError:
            pass

    def ended(e):
        if e.widget is root:                                           # the program (or this window of a test) ends: no timer may outlive it
            sweep_timers(root, every=True)
    root.bind_class("Toplevel", "<Destroy>", closed, add="+")
    root.bind_class(root.winfo_class(), "<Destroy>", ended, add="+")
