"""Start screen: the one door to MLIP Workbench and MLIP Active Learning Studio.

Four choices (try the example, calculate a structure, improve a model with DFT, path to a paper) and "Continue"
buttons for the last project of each window. The data behind it lives in core/start_menu.py (tested without a
display); the texts are start_* keys in services/i18n/strings_guide.py.

``run_start_screen()`` returns what the Workbench launcher should do next:
    {"action": "workbench", "project": <folder or None>}   open the Workbench (in this process)
    None                                                   nothing more here (closed, or Active Learning started)
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from core import start_menu
from services.i18n import i18n

t = i18n.t


def show_paper_path(parent) -> tk.Toplevel:
    """Small window with the suggested steps from a structure to a paper (shared by the start screen and the
    Workbench Help menu)."""
    win = tk.Toplevel(parent)
    win.title(t("start_paper"))
    win.transient(parent)
    frm = ttk.Frame(win, padding=14)
    frm.pack(fill="both", expand=True)
    ttk.Label(frm, text=t("start_paper"), font=("TkDefaultFont", 13, "bold")).pack(anchor="w")
    ttk.Label(frm, text=t("start_paper_intro"), wraplength=560, justify="left").pack(anchor="w", pady=(4, 10))
    for i, key in enumerate(start_menu.PAPER_STEPS, 1):
        row = ttk.Frame(frm)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text=f"{i}.", width=3, font=("TkDefaultFont", 10, "bold")).pack(side="left", anchor="n")
        ttk.Label(row, text=t(f"start_paper_{key}"), wraplength=520, justify="left").pack(side="left", fill="x")
    ttk.Button(frm, text=t("start_close"), command=win.destroy).pack(anchor="e", pady=(12, 0))
    win.bind("<Escape>", lambda e: win.destroy())
    try:
        win.update_idletasks()
        win.geometry(f"+{parent.winfo_rootx() + 40}+{parent.winfo_rooty() + 40}")
    except tk.TclError:
        pass
    return win


class StartWindow:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.result: dict | None = None
        root.title(t("start_title"))
        try:
            from core.app_icon import apply_app_icon
            apply_app_icon(root)
        except Exception:
            pass
        root.resizable(False, False)
        style = ttk.Style(root)
        style.configure("Start.TButton", font=("TkDefaultFont", 11, "bold"), padding=(12, 8))
        self.lang_var = tk.StringVar(value=i18n.get_language().upper())
        self.body: ttk.Frame | None = None
        self._build()
        self.lang_var.trace_add("write", lambda *_: self._set_lang())
        root.bind("<Escape>", lambda e: root.destroy())

    # ----------------------------------------------------------------------------------- layout
    def _build(self) -> None:
        if self.body is not None:
            self.body.destroy()
        self.root.title(t("start_title"))
        self.body = body = ttk.Frame(self.root, padding=18)
        body.pack(fill="both", expand=True)

        head = ttk.Frame(body)
        head.pack(fill="x")
        ttk.Label(head, text=t("start_title"), font=("TkDefaultFont", 16, "bold")).pack(side="left")
        ttk.Combobox(head, textvariable=self.lang_var, values=["TR", "EN"], width=4, state="readonly").pack(side="right")
        ttk.Label(head, text=t("start_lang") + ":").pack(side="right", padx=4)
        ttk.Label(body, text=t("start_tagline"), wraplength=520, justify="left").pack(anchor="w", pady=(6, 12))

        for key, cmd in (("example", self.try_example), ("wb", self.open_workbench), ("al", self.open_active_learning),
                         ("paper", self.paper_path)):
            card = ttk.Frame(body, padding=(0, 4))
            card.pack(fill="x")
            ttk.Button(card, text=t(f"start_{key}"), style="Start.TButton", command=cmd).pack(fill="x")
            ttk.Label(card, text=t(f"start_{key}_d"), wraplength=520, justify="left", foreground="#555").pack(anchor="w", padx=4, pady=(2, 6))

        box = ttk.LabelFrame(body, text=t("start_continue"), padding=8)
        box.pack(fill="x", pady=(8, 0))
        wb = self._safe(start_menu.last_workbench_project)
        al = self._safe(start_menu.last_al_project)
        if not wb and not al:
            ttk.Label(box, text=t("start_none")).pack(anchor="w")
        if wb:
            ttk.Button(box, text=t("start_cont_wb", n=wb["name"]),
                       command=lambda p=wb["path"]: self._finish({"action": "workbench", "project": p})).pack(fill="x", pady=2)
        if al:
            ttk.Button(box, text=t("start_cont_al", n=al["name"], r=al.get("round", 0)),
                       command=lambda p=al["path"]: self._launch_al(project=p)).pack(fill="x", pady=2)

        ttk.Button(body, text=t("start_close"), command=self.root.destroy).pack(anchor="e", pady=(12, 0))

    @staticmethod
    def _safe(fn):
        try:
            return fn()
        except Exception:
            return None

    def _set_lang(self) -> None:
        i18n.set_language(self.lang_var.get().lower())
        self._build()

    # ---------------------------------------------------------------------------------- actions
    def _finish(self, result: dict | None) -> None:
        self.result = result
        self.root.destroy()

    def _launch_al(self, project=None, demo: bool = False) -> None:
        try:
            from core.platform_utils import open_active_learning
            open_active_learning(project=project, demo=demo)
        except Exception as exc:
            messagebox.showerror(t("start_title"), t("start_err", msg=str(exc)), parent=self.root)
            return
        self._finish(None)

    def try_example(self) -> None:
        self._launch_al(demo=True)

    def open_workbench(self) -> None:
        self._finish({"action": "workbench", "project": None})

    def open_active_learning(self) -> None:
        self._launch_al()

    def paper_path(self) -> None:
        show_paper_path(self.root)


def run_start_screen() -> dict | None:
    root = tk.Tk()
    win = StartWindow(root)
    root.mainloop()
    return win.result
