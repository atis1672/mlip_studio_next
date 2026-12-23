"""Start screen: the one door to MLIP Workbench and MLIP Active Learning Studio.

Four choice cards (calculate a structure, improve a model with DFT, Particle Lab, path to a paper), each with an
icon and the window it opens, and "Continue recent work" rows for the last project of each window. Settings holds the
language and the light / dark / system theme, which the Workbench and Active Learning windows share (ui/theme.py). The data behind it lives in core/start_menu.py (tested without a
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
from ui import theme, widgets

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


# Card look of each choice: icon, tint and the window it opens (badge).
CARDS = (("wb", "structure", "indigo", "MLIP Workbench"),
         ("al", "cycle", "sky", "MLIP Active Learning Studio"), ("lab", "atom", "teal", (("Particle Lab", "particle"), ("Optics Lab", "optics"))), ("paper", "flow", "amber", None))


DESC_WRAP = 470           # card descriptions: two lines at most in both languages (tests/test_start_guide.py)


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
        self.pal = theme.palette()
        theme.apply_ttk(root, self.pal)
        self.lang_var = tk.StringVar(value=i18n.get_language().upper())
        self.body: tk.Frame | None = None
        self.cards: dict[str, tk.Frame] = {}
        self.recent_rows: list[tk.Frame] = []
        self.settings_win: tk.Toplevel | None = None
        self._build()
        self.lang_var.trace_add("write", lambda *_: self._set_lang())
        root.bind("<Escape>", lambda e: root.destroy())

    # ----------------------------------------------------------------------------------- layout
    def _label(self, parent, text, size=9, bold=False, fg=None, wrap=0):
        return tk.Label(parent, text=text, font=(theme.FONT, size, "bold" if bold else "normal"), fg=fg or self.pal["ink"],
                        bg=parent.cget("bg"), anchor="w", justify="left", wraplength=wrap)

    def _build(self) -> None:
        p = self.pal
        if self.body is not None:
            self.body.destroy()
        self.root.title(t("start_title"))
        self.root.configure(bg=p["bg"])
        self.body = body = tk.Frame(self.root, bg=p["bg"], padx=20, pady=10)
        body.pack(fill="both", expand=True)
        self.cards, self.recent_rows = {}, []

        head = tk.Frame(body, bg=p["bg"])
        head.pack(fill="x")
        self._label(head, t("start_title"), 16, True).pack(side="left")
        ttk.Combobox(head, textvariable=self.lang_var, values=["TR", "EN"], width=4, state="readonly").pack(side="right")
        self._label(head, t("start_lang") + ":", fg=p["muted"]).pack(side="right", padx=4)
        self._label(body, t("start_tagline"), wrap=560, fg=p["muted"]).pack(anchor="w", pady=(4, 6))

        actions = {"wb": self.open_workbench, "al": self.open_active_learning, "lab": self.choose_lab,
                   "paper": self.paper_path}
        for key, kind, tint, badge in CARDS:
            self.cards[key] = self._card(body, key, kind, tint, badge, actions[key])

        # Continue recent work
        shadow, box = widgets.soft_card(body, p, pad=10)
        shadow.pack(fill="x", pady=(6, 0))
        self._label(box, t("start_continue"), 9, True, fg=p["muted"]).pack(anchor="w", pady=(0, 4))
        wb = self._safe(start_menu.last_workbench_project)
        al = self._safe(start_menu.last_al_project)
        if not wb and not al:
            self._label(box, t("start_none"), fg=p["muted"]).pack(anchor="w")
        if wb:
            self._recent_row(box, "folder", t("start_cont_wb", n=wb["name"]), wb["path"],
                             lambda p_=wb["path"]: self._finish({"action": "workbench", "project": p_}))
        if al:
            self._recent_row(box, "loop", t("start_cont_al", n=al["name"], r=al.get("round", 0)), al["path"],
                             lambda p_=al["path"]: self._launch_al(project=p_))

        foot = tk.Frame(body, bg=p["bg"])
        foot.pack(fill="x", pady=(8, 0))
        self.btn_settings = tk.Button(foot, text="⚙ " + t("start_settings"), command=self.open_settings, relief="flat", bd=0,
                                      bg=p["bg"], fg=p["muted"], activebackground=p["hover"], activeforeground=p["ink"],
                                      font=(theme.FONT, 9), cursor="hand2")
        self.btn_settings.pack(side="left")
        ttk.Button(foot, text=t("start_close"), command=self.root.destroy).pack(side="right")

    def _card(self, parent, key, kind, tint, badge, command) -> tk.Frame:
        p = self.pal
        shadow, card = widgets.soft_card(parent, p, tint=tint, pad=8)
        shadow.pack(fill="x", pady=2)
        bg = card.cget("bg")
        widgets.icon(card, kind, p[f"{tint}_ink"], bg, 44).pack(side="left", padx=(0, 12))
        txt = tk.Frame(card, bg=bg)
        txt.pack(side="left", fill="x", expand=True)
        # title and badge in a grid: the title column takes the spare width (and wraps), the badge column keeps its
        # own width, so the badge never runs over the title text
        row = tk.Frame(txt, bg=bg)
        row.pack(fill="x")
        row.columnconfigure(0, weight=1)
        row.columnconfigure(1, weight=0)
        title = self._label(row, t(f"start_{key}"), 12, True)
        title.grid(row=0, column=0, sticky="w")
        doors = []                                    # a card with two windows: each badge opens its own
        if badge:
            if isinstance(badge, str):
                b = theme.keep(tk.Label(row, text=badge, bg=p["badge_bg"], fg=p["badge_ink"], font=(theme.FONT, 8, "bold"), padx=6, pady=1))
            else:
                b = tk.Frame(row, bg=bg)
                for text, lab in badge:
                    d = theme.keep(tk.Label(b, text=text + " ›", bg=p["accent"], fg="#ffffff", font=(theme.FONT, 8, "bold"), padx=8, pady=2, cursor="hand2"))
                    d.pack(side="left", padx=(6, 0))
                    doors.append((d, lab))
            b.grid(row=0, column=1, sticky="ne", padx=(8, 0))
            row.bind("<Configure>", lambda e, tl=title, bl=b: tl.configure(wraplength=max(120, e.width - bl.winfo_reqwidth() - 12)), add="+")
        desc = self._label(txt, t(f"start_{key}_d"), 9, fg=p["muted"], wrap=DESC_WRAP)
        desc.pack(anchor="w", pady=(2, 0))
        card._desc = desc
        line = p[f"{tint}_line"]
        card.configure(cursor="hand2", takefocus=1)
        card._command = command

        def enter(_e=None):
            card.configure(highlightbackground=p["accent"], highlightthickness=2, padx=7, pady=7)

        def leave(_e=None):
            if self.root.focus_get() is not card:
                card.configure(highlightbackground=line, highlightthickness=1, padx=8, pady=8)
        widgets.bind_all(card, "<Button-1>", lambda _e: command())
        for d, lab in doors:
            d.bind("<Button-1>", lambda _e, k=lab: self.open_lab(k))
        card._doors = dict((lab, d) for d, lab in doors)
        widgets.bind_all(card, "<Enter>", enter)
        widgets.bind_all(card, "<Leave>", leave)
        card.bind("<FocusIn>", enter)
        card.bind("<FocusOut>", lambda _e: card.configure(highlightbackground=line, highlightthickness=1, padx=8, pady=8))
        card.bind("<Return>", lambda _e: command())
        card.bind("<space>", lambda _e: command())
        return card

    def _recent_row(self, parent, kind, text, path, command) -> None:
        p = self.pal
        row = tk.Frame(parent, bg=p["field"], highlightbackground=p["line"], highlightthickness=1, cursor="hand2",
                       takefocus=1, padx=6, pady=3)
        row.pack(fill="x", pady=2)
        widgets.icon(row, kind, p["muted"], p["field"], 18).pack(side="left", padx=(0, 6))
        lbl = self._label(row, text)
        lbl.pack(side="left", fill="x", expand=True)
        row._command = command
        widgets.bind_all(row, "<Button-1>", lambda _e: command())
        row.bind("<Return>", lambda _e: command())
        widgets.bind_all(row, "<Enter>", lambda _e: row.configure(highlightbackground=p["accent"]))
        widgets.bind_all(row, "<Leave>", lambda _e: row.configure(highlightbackground=p["line"]))
        row.tooltip = widgets.Tooltip(row, t("start_cont_tip", p=path))
        widgets.Tooltip(lbl, t("start_cont_tip", p=path))
        self.recent_rows.append(row)

    @staticmethod
    def _safe(fn):
        try:
            return fn()
        except Exception:
            return None

    def _set_lang(self) -> None:
        i18n.set_language(self.lang_var.get().lower())
        self._build()

    # ---------------------------------------------------------------------------------- settings
    def open_settings(self) -> tk.Toplevel:
        """Language and theme, shared with the Workbench and Active Learning windows."""
        if self.settings_win is not None and self.settings_win.winfo_exists():
            self.settings_win.lift()
            return self.settings_win
        p = self.pal
        self.settings_win = win = tk.Toplevel(self.root, bg=p["bg"])
        win.title(t("start_settings"))
        win.transient(self.root)
        win.resizable(False, False)
        frm = tk.Frame(win, bg=p["bg"], padx=16, pady=14)
        frm.pack(fill="both", expand=True)
        self._label(frm, t("start_lang") + ":").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Combobox(frm, textvariable=self.lang_var, values=["TR", "EN"], width=5, state="readonly").grid(row=0, column=1, sticky="w", padx=8)
        self._label(frm, t("start_theme") + ":").grid(row=1, column=0, sticky="nw", pady=4)
        self.theme_var = tk.StringVar(value=theme.get_mode())
        box = tk.Frame(frm, bg=p["bg"])
        box.grid(row=1, column=1, sticky="w", padx=8)
        for mode in theme.MODES:
            ttk.Radiobutton(box, text=t(f"theme_{mode}"), value=mode, variable=self.theme_var,
                            command=lambda: self.set_theme(self.theme_var.get())).pack(anchor="w")
        self._label(frm, t("start_settings_note"), fg=p["muted"], wrap=300).grid(row=2, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Button(frm, text=t("start_close"), command=win.destroy).grid(row=3, column=1, sticky="e", pady=(12, 0))
        win.bind("<Escape>", lambda e: win.destroy())
        try:
            win.update_idletasks()
            win.geometry(f"+{self.root.winfo_rootx() + 60}+{self.root.winfo_rooty() + 80}")
        except tk.TclError:
            pass
        return win

    def set_theme(self, mode: str) -> None:
        theme.set_mode(mode)
        self.pal = theme.palette()
        theme.apply_ttk(self.root, self.pal)
        if self.settings_win is not None and self.settings_win.winfo_exists():
            self.settings_win.destroy()
        self._build()

    # ---------------------------------------------------------------------------------- actions
    def _finish(self, result: dict | None) -> None:
        self.result = result
        self.root.destroy()

    def _launch_al(self, project=None) -> None:
        try:
            from core.platform_utils import open_active_learning
            open_active_learning(project=project)
        except Exception as exc:
            messagebox.showerror(t("start_title"), t("start_err", msg=str(exc)), parent=self.root)
            return
        self._finish(None)

    def open_workbench(self) -> None:
        self._finish({"action": "workbench", "project": None})

    def open_active_learning(self) -> None:
        self._launch_al()

    def choose_lab(self) -> None:
        """The card itself (mouse beside the two badges, or Enter): a small menu with both laboratories."""
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label="Particle Lab: " + t("start_lab_p"), command=lambda: self.open_lab("particle"))
        m.add_command(label="Optics & Laser Lab: " + t("start_lab_o"), command=lambda: self.open_lab("optics"))
        c = self.cards["lab"]
        try:
            m.tk_popup(c.winfo_rootx() + 60, c.winfo_rooty() + c.winfo_height() // 2)
        finally:
            m.grab_release()

    def open_lab(self, lab: str) -> None:
        try:
            from core.platform_utils import open_lab
            open_lab(lab)
        except Exception as exc:
            messagebox.showerror(t("start_title"), t("start_err", msg=str(exc)), parent=self.root)
            return
        self._finish(None)

    def paper_path(self) -> None:
        show_paper_path(self.root)


def run_start_screen() -> dict | None:
    root = tk.Tk()
    win = StartWindow(root)
    root.mainloop()
    return win.result
