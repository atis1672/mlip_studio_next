"""The "Active Learning Workspace" tab of MLIP Workbench: the Active Learning window built inside the Workbench.

One place answers "where is Active Learning?": the step strip's "4 Send to Active Learning", Active Learning → Active Learning
Studio and the "4 Active Learning" step all open this tab. The window itself is ``active_learning.gui.App``
built in this frame (``host=``); it is made the first time the tab is shown, so the Workbench starts as fast as
before. The separate Active Learning program is on the Active Learning menu ("in its own window").
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from services.i18n import i18n
from ui.textsize import fnt

t = i18n.t


class ALWorkspace(ttk.Frame):
    def __init__(self, master, app, **kw) -> None:
        super().__init__(master, **kw)
        self.wb = app
        self.al = None                 # active_learning.gui.App once built
        self.error: str = ""
        self.head = ttk.Frame(self, padding=(8, 6, 8, 0))
        self.head.pack(fill="x")
        self.title_lbl = ttk.Label(self.head, font=fnt("TkDefaultFont", 11, "bold"))
        self.title_lbl.pack(side="left")
        self.hint_lbl = ttk.Label(self, foreground=app._T["muted"], padding=(8, 0), justify="left")
        self.hint_lbl.pack(fill="x")
        self.bind("<Configure>", lambda e: self.hint_lbl.config(wraplength=max(200, e.width - 24)), add="+")
        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True)
        self.wait_lbl = ttk.Label(self.body, padding=20)
        self.wait_lbl.pack(anchor="w")
        self.retranslate()

    def retranslate(self) -> None:
        self.title_lbl.config(text=t("alw_title"))
        self.hint_lbl.config(text=t("alw_hint"))
        if self.al is None:
            self.wait_lbl.config(text=self.error or t("alw_loading"))

    def ensure(self):
        """Build the Active Learning window in this tab (once). Returns the App or None after an error."""
        if self.al is not None:
            return self.al
        try:
            from active_learning.gui import App
            self.wait_lbl.destroy()
            self.al = App(self.wb.root, host=self.body)
        except Exception as exc:          # a broken Active Learning install must not break the Workbench
            self.error = t("alw_error", msg=str(exc))
            try:
                self.wait_lbl.config(text=self.error)
            except tk.TclError:
                self.wait_lbl = ttk.Label(self.body, text=self.error, padding=20, wraplength=700, justify="left")
                self.wait_lbl.pack(anchor="w")
            return None
        return self.al

    def open_project(self, folder) -> None:
        al = self.ensure()
        if al is not None and folder:
            al._open_path(str(folder))

    def set_language(self, lang: str) -> None:
        self.retranslate()
        if self.al is not None:
            self.al.lang_var.set("TR" if lang == "tr" else "EN")

    def follow_theme(self) -> None:
        if self.al is not None:
            self.al.follow_theme()

    @property
    def busy(self) -> bool:
        return bool(self.al is not None and self.al.busy)
