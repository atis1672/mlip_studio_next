"""Workbench guide: a step strip and a "What should I do now? / Do it" box under the top bar.

Same idea as the Active Learning window: the box names the next step on the basic path (load a structure, relax,
short MD, send to Active Learning) and "Do it" takes the user there. "Do it" never starts a
calculation by itself: it pre-selects the calculation in Compute Setup and opens it, so the user still sees the model,
the licence and the settings and presses Run. The logic is in core/workflow/guide.py (tested without a display).

The step strip stays; each step is a button that goes to that step (4 opens the Active Learning workspace). The
"What should I do now?" text opens under the strip on request; it starts collapsed, so the guide is one row (next step
and "Do it" at its end) and the room goes to the 3D view.
The guide can be closed (✕); View → Guide or Help → Show Guide brings it back. Both choices are kept in
<studio root>/.workbench_state/guide_settings.json.
"""
from __future__ import annotations

import json
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from core.workflow import guide
from services.i18n import i18n
from ui.textsize import fnt

t = i18n.t


class _Fold:
    """One stage of the steps giving up their words on a narrow bar (FlowFrame.one_row): the others first, then the one that is next."""

    def __init__(self, panel, now: bool) -> None:
        self.panel, self.now, self._flow_item, self.on = panel, now, panel.strip, False

    def fold(self, on: bool) -> None:
        if self.on != on:
            self.on = on
            self.panel._write_steps()


class GuidePanel(ttk.Frame):
    def __init__(self, master, app, theme: dict, bar=None, **kw) -> None:
        super().__init__(master, **kw)
        self.app = app
        self.theme = theme
        self.state: dict = {"key": "load", "index": 0, "done": [], "trajectory": None}
        self.columnconfigure(0, weight=1)
        self.collapsed_pref = guide_collapsed(getattr(app, "state_dir", None))
        self.visible = True

        from ui import icons
        from ui.widgets import FlowFrame, Tooltip, icon_button
        self.bar = bar
        if bar is None:                                      # on its own: a row above the box
            self.bar = FlowFrame(self, bg=theme["bg"])
            self.bar.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        self.strip = ttk.Frame(self.bar)
        self.strip._flow_need = lambda: sum(w.winfo_reqwidth() + _pads(w) for w in self.strip.pack_slaves())
        self.folds = (_Fold(self, False), _Fold(self, True))
        self.step_btns: list[ttk.Button] = []
        for i, key in enumerate(guide.STEPS):
            if i:
                icons.put(ttk.Label(self.strip), "next", "muted", base=11).pack(side="left")
            b = ttk.Button(self.strip, style="Tool.TButton", cursor="hand2", command=lambda k=key: self.go_step(k))
            b.pack(side="left")
            Tooltip(b, lambda k=key: self._step_tip(k))
            self.step_btns.append(b)
        # the example for the first step, "skip" for the last one: only while that step is next
        self.btn_sample_top = icon_button(self.strip, "cube", self.load_sample, lambda: t("guide_sample_tip"))
        self.btn_skip_top = ttk.Button(self.strip, style="Tool.TButton", command=self.skip)
        self.btn_more = icon_button(self.strip, "bulb", lambda: self.set_collapsed(not self.collapsed), lambda: t("guide_more") + "\n" + self.text())
        self.btn_more.pack(side="left", padx=(4, 0))

        self.box = ttk.LabelFrame(self, padding=(8, 4))
        self.box.grid(row=1, column=0, sticky="ew")
        self._text = ""
        self.box.columnconfigure(0, weight=1)
        self.text_lbl = ttk.Label(self.box, justify="left", wraplength=900, font=fnt("TkDefaultFont", 10, "bold"))
        self.text_lbl.grid(row=0, column=0, sticky="w")
        btns = ttk.Frame(self.box)
        btns.grid(row=0, column=1, sticky="e", padx=(8, 0))
        self.btn_do = ttk.Button(btns, command=self.do_it, style="Accent.TButton")
        self.btn_do.pack(side="left")
        self.btn_sample = ttk.Button(btns, command=self.load_sample)
        self.btn_skip = ttk.Button(btns, command=self.skip)
        self.btn_less = ttk.Button(btns, command=lambda: self.set_collapsed(True))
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
        from ui import icons
        for i, (b, key) in enumerate(zip(self.step_btns, guide.STEPS)):
            done = key in st["done"]
            b.state(["selected" if i == st["index"] else "!selected"])
            if done:
                icons.put(b, "check", "ok")
            elif getattr(b, "_icon", None):
                b._icon = None
                b.configure(image="")
        self._write_steps()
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
        self.btn_less.config(text=t("guide_less"))
        self._text = text
        self.btn_skip_top.config(text=t("guide_skip"))
        for b in (self.btn_sample_top, self.btn_skip_top, self.btn_do):
            b.pack_forget()
        if key != "done":                                   # nothing left on the path: no "Do it"
            self.btn_do.pack(side="left", before=self.btn_hide)
        if key == "load":
            self.btn_sample_top.pack(side="left", padx=(4, 0), before=self.btn_more)
        elif key == "send":
            self.btn_skip_top.pack(side="left", padx=(4, 0), before=self.btn_more)
        for b in (self.btn_sample, self.btn_skip, self.btn_less):
            b.pack_forget()
        if key == "load":
            self.btn_sample.pack(side="left", padx=(6, 0), before=self.btn_hide)
        elif key == "send":
            self.btn_skip.pack(side="left", padx=(6, 0), before=self.btn_hide)
        self.btn_less.pack(side="left", padx=(6, 0), before=self.btn_hide)
        self._show_box(not self.collapsed)
        self.bar.relayout()

    @property
    def collapsed(self) -> bool:
        return bool(self.collapsed_pref)

    def text(self) -> str:
        """What to do now, in a sentence or two."""
        return self._text

    def _step_tip(self, key: str) -> str:
        now = guide.STEPS.index(key) == self.state["index"]
        return t(f"guide_step_{key}") + "\n" + (self._text if now and self._text else t("guide_step_tip"))

    def _write_steps(self) -> None:
        """The steps with their words, or only their numbers where the bar is too narrow."""
        for i, (b, key) in enumerate(zip(self.step_btns, guide.STEPS)):
            short = self.folds[1 if i == self.state["index"] else 0].on
            words = t(f"guide_step_{key}")
            b.configure(text=words.split(" ")[0] if short else words, width=0 if short else "")

    def show(self, visible: bool) -> None:
        """The whole guide: the steps on the top bar and, when it is open, the box."""
        self.visible = bool(visible)
        there = any(w is self.strip for w, _g in self.bar.items)
        if self.visible and not there:
            self.bar.add(self.strip, push=True, at=next((i for i, (w, _g) in enumerate(self.bar.items) if getattr(w, "_bar_end", False)), None))
        elif there and not self.visible:
            self.bar.drop(self.strip)
        self._show_box(not self.collapsed)

    def _show_box(self, show: bool) -> None:
        """An empty panel takes no line at all."""
        if show and self.visible:
            self.grid()
            self.box.grid()
        else:
            self.box.grid_remove()
            self.grid_remove()

    def set_collapsed(self, value: bool) -> None:
        self.collapsed_pref = bool(value)
        save_guide_collapsed(getattr(self.app, "state_dir", None), self.collapsed_pref)
        self._show_box(not self.collapsed)

    def go_step(self, key: str) -> None:
        """A click on a step of the strip: go to that step (nothing is started by itself)."""
        panel = self.app.compute_panel
        if key == "load":
            self.app.browse_structure()
        elif key in ("relax", "md"):
            self._setup_with(guide.calcs_for(key, panel.kind, bool(getattr(panel.model, "stress", True))))
        elif key == "send" and self.state["key"] == "send":     # the step that is next: do it
            self.do_it()
        elif key == "send":
            opener = getattr(self.app, "open_al_workspace", None)
            if opener is not None:
                opener()
        self.refresh()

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


def _pads(w) -> int:
    pad = w.pack_info()["padx"]
    return sum(int(str(p)) for p in pad) if isinstance(pad, tuple) else 2 * int(str(pad))


def _settings_file(state_dir) -> Path:
    return Path(state_dir) / "guide_settings.json"


def _read(state_dir) -> dict:
    try:
        data = json.loads(_settings_file(state_dir).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def _write(state_dir, **values) -> None:
    if state_dir is None:
        return
    data = _read(state_dir)
    data.update(values)
    try:
        _settings_file(state_dir).write_text(json.dumps(data), encoding="utf-8")
    except OSError:
        pass


def guide_visible(state_dir) -> bool:
    return bool(_read(state_dir).get("visible", True))


def save_guide_visible(state_dir, visible: bool) -> None:
    _write(state_dir, visible=bool(visible))


def guide_collapsed(state_dir) -> bool:
    """The box is folded away (default yes: the guide stays one row)."""
    if state_dir is None:
        return True
    return bool(_read(state_dir).get("collapsed", True))


def save_guide_collapsed(state_dir, collapsed: bool) -> None:
    _write(state_dir, collapsed=bool(collapsed))
