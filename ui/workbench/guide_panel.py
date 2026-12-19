"""Workbench guide: a step strip and a "What should I do now? / Do it" box under the top bar.

Same idea as the Active Learning window: the box names the next step on the basic path (load a structure, relax,
short MD, send to Active Learning, paper calculations) and "Do it" takes the user there. "Do it" never starts a
calculation by itself: it pre-selects the calculation in Compute Setup and opens it, so the user still sees the model,
the licence and the settings and presses Run. The logic is in core/workflow/guide.py (tested without a display).

The guide can be hidden ("Hide guide"); Help → Show Guide brings it back. The choice is kept in
<studio root>/.workbench_state/guide_settings.json.
"""
from __future__ import annotations

import json
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from core.workflow import guide
from services.i18n import i18n

t = i18n.t


class GuidePanel(ttk.Frame):
    def __init__(self, master, app, theme: dict, **kw) -> None:
        super().__init__(master, **kw)
        self.app = app
        self.theme = theme
        self.state: dict = {"key": "load", "index": 0, "done": [], "trajectory": None}
        self.columnconfigure(0, weight=1)

        self.strip = ttk.Frame(self)
        self.strip.grid(row=0, column=0, sticky="w", pady=(0, 4))
        self.step_lbls: list[tk.Label] = []
        for i, key in enumerate(guide.STEPS):
            lbl = tk.Label(self.strip, padx=10, pady=3, relief="groove", borderwidth=1, font=("TkDefaultFont", 9))
            lbl.pack(side="left", padx=(0, 4))
            self.step_lbls.append(lbl)

        self.box = ttk.LabelFrame(self, padding=(8, 4))
        self.box.grid(row=1, column=0, sticky="ew")
        self.box.columnconfigure(0, weight=1)
        self.text_lbl = ttk.Label(self.box, justify="left", wraplength=900, font=("TkDefaultFont", 10, "bold"))
        self.text_lbl.grid(row=0, column=0, sticky="w")
        btns = ttk.Frame(self.box)
        btns.grid(row=0, column=1, sticky="e", padx=(8, 0))
        self.btn_do = ttk.Button(btns, command=self.do_it)
        self.btn_do.pack(side="left")
        self.btn_sample = ttk.Button(btns, command=self.load_sample)
        self.btn_skip = ttk.Button(btns, command=self.skip)
        self.btn_hide = ttk.Button(btns, command=self.hide)
        self.btn_hide.pack(side="left", padx=(6, 0))
        self.box.bind("<Configure>", lambda e: self.text_lbl.config(wraplength=max(260, e.width - 420)), add="+")

    # ---------------------------------------------------------------------------------- state
    def _structure(self) -> tuple[str, str]:
        panel = self.app.compute_panel
        path = str(getattr(panel, "active_structure_path", "") or "")
        return (path if path and Path(path).exists() else ""), str(getattr(panel, "active_structure_name", "") or "")

    def compute_state(self) -> dict:
        path, name = self._structure()
        project_dir = Path(self.app.project.project_dir)
        return guide.guide_state(path, name, guide.scan_runs(project_dir / "Runs"), guide.load_sent(project_dir),
                                 running=bool(getattr(self.app, "_active_job_id", None)))

    def refresh(self) -> None:
        self.state = st = self.compute_state()
        th = self.theme
        for i, (lbl, key) in enumerate(zip(self.step_lbls, guide.STEPS)):
            done = key in st["done"]
            current = i == st["index"]
            lbl.config(text=("✓ " if done else "") + t(f"guide_step_{key}"),
                       bg=th["accent"] if current else (th["sel"] if done else th["surface"]),
                       fg="#FFFFFF" if current else (th["ink"] if done else th["muted"]))
        self.box.config(text=t("guide_box"))
        key = st["key"]
        if key == "relax":
            panel = self.app.compute_panel
            calcs = guide.calcs_for("relax", panel.kind, bool(getattr(panel.model, "stress", True)))
            text = t("guide_relax", calc=t(f"calc_{calcs[0]}"))
        else:
            text = t(f"guide_{key}")
        self.text_lbl.config(text=text)
        self.btn_do.config(text=t("guide_do"), state="disabled" if key == "running" else "normal")
        self.btn_sample.config(text=t("guide_sample"))
        self.btn_skip.config(text=t("guide_skip"))
        self.btn_hide.config(text=t("guide_hide"))
        for b in (self.btn_sample, self.btn_skip):
            b.pack_forget()
        if key == "load":
            self.btn_sample.pack(side="left", padx=(6, 0), before=self.btn_hide)
        elif key == "send":
            self.btn_skip.pack(side="left", padx=(6, 0), before=self.btn_hide)

    # -------------------------------------------------------------------------------- actions
    def _setup_with(self, calcs: list[str]) -> None:
        panel = self.app.compute_panel
        if calcs:
            panel.set_selection(calcs)
            panel.focus_calc = calcs[-1]
            panel.refresh()
        panel.open_setup_window()

    def do_it(self) -> None:
        key = self.compute_state()["key"]
        panel = self.app.compute_panel
        if key == "load":
            self.app.browse_structure()
        elif key in ("relax", "md"):
            self._setup_with(guide.calcs_for(key, panel.kind, bool(getattr(panel.model, "stress", True))))
        elif key == "send":
            traj = self.compute_state().get("trajectory")
            if traj and self.app.send_trajectory_to_active_learning(traj):
                guide.mark_sent(self.app.project.project_dir, traj)
        elif key == "paper":
            self._setup_with([])
        self.refresh()

    def load_sample(self) -> None:
        try:
            self.app.load_sample_structure()
        except Exception as exc:
            messagebox.showerror(t("guide_box"), t("guide_sample_err", msg=str(exc)), parent=self.app.root)
        self.refresh()

    def skip(self) -> None:
        traj = self.compute_state().get("trajectory")
        if traj:
            guide.mark_sent(self.app.project.project_dir, traj)   # "sent or skipped": the step is handled
        self.refresh()

    def hide(self) -> None:
        self.app.set_guide_visible(False)
        try:
            self.app.status_var.set(t("guide_hidden"))
        except Exception:
            pass


def _settings_file(state_dir) -> Path:
    return Path(state_dir) / "guide_settings.json"


def guide_visible(state_dir) -> bool:
    try:
        return bool(json.loads(_settings_file(state_dir).read_text(encoding="utf-8")).get("visible", True))
    except (OSError, ValueError, AttributeError):
        return True


def save_guide_visible(state_dir, visible: bool) -> None:
    try:
        _settings_file(state_dir).write_text(json.dumps({"visible": bool(visible)}), encoding="utf-8")
    except OSError:
        pass
