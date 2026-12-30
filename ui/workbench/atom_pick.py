"""Choose the atoms to keep fixed by clicking them in 3D.

Opened from the "Fixed atoms" part of a step's settings. The atoms that are fixed now (whatever rule chose them) are
marked with a cross; a click frees or fixes an atom, a whole atomic layer or all atoms of an element. OK writes the
choice as atom numbers, the same numbers the settings screen, the pre-run check and the calculation use.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from services.i18n.i18n import t
from ui.edit_actions import EditStrip, History, HistoryProvider, provide
from ui.viewer.structure_3d_canvas import Structure3DViewer
from ui.workbench.ui_kit import C, FONT, apply_style, button
from ui.textsize import fnt


def index_text(indices) -> str:
    """0-based indices -> "1,3,5-8" (1-based, runs joined); the reverse of mlip_worker.parse_index_list."""
    idx = sorted({int(i) for i in indices})
    out, k = [], 0
    while k < len(idx):
        j = k
        while j + 1 < len(idx) and idx[j + 1] == idx[j] + 1:
            j += 1
        out.append(str(idx[k] + 1) if j == k else f"{idx[k] + 1}{',' if j == k + 1 else '-'}{idx[j] + 1}")
        k = j + 1
    return ",".join(out)


def group_of(atoms, i: int, mode: str, axis: int = 2) -> set[int]:
    """The atoms a click on atom ``i`` means: itself, its atomic layer or every atom of its element."""
    if mode == "layer":
        from services.calculators.mlip_worker import layer_groups
        return next((set(g) for g in layer_groups(atoms.positions[:, axis]) if i in g), {i})
    if mode == "element":
        return {k for k, s in enumerate(atoms.get_chemical_symbols()) if s == atoms[i].symbol}
    return {i}


class AtomPickWindow(tk.Toplevel):
    MODES = ("atom", "layer", "element")

    def __init__(self, master, atoms, fixed, axis: int = 2, name: str = "", on_ok=None, layered: bool = False) -> None:
        super().__init__(master)
        self.atoms, self.axis, self.on_ok = atoms, axis, on_ok
        self.fixed: set[int] = {int(i) for i in fixed}
        self.result: list[int] | None = None
        apply_style(self)
        self.configure(bg=C["bg"])
        self.title(t("ap_title"))
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{min(980, sw - 80)}x{min(720, sh - 120)}+90+50")
        self.minsize(620, 420)
        self.transient(master.winfo_toplevel())

        foot = tk.Frame(self, bg=C["card"], highlightbackground=C["line"], highlightthickness=1)
        foot.pack(side="bottom", fill="x")
        button(foot, t("ui_ok"), self._ok, primary=True, small=True).pack(side="right", padx=10, pady=8)
        button(foot, t("ui_cancel"), self.destroy, small=True).pack(side="right")
        self.count_lbl = tk.Label(foot, bg=C["card"], fg=C["text"], font=fnt(FONT, 9, "bold"), anchor="w", justify="left")
        self.count_lbl.pack(side="left", fill="x", expand=True, padx=10)
        self.count_lbl.bind("<Configure>", lambda e: self.count_lbl.configure(wraplength=max(120, e.width - 6)), add="+")

        from ui.widgets import FlowFrame
        bar = FlowFrame(self, gap=6, bg=C["bg"])
        bar.pack(side="top", fill="x", padx=10, pady=(8, 4))
        self.history: History | None = None
        self.edit_strip = bar.add(EditStrip(bar, ("undo", "redo")), middle=True)
        bar.add(tk.Label(bar, text=t("ap_click"), bg=C["bg"], fg=C["muted"], font=fnt(FONT, 9)))
        self.mode_var = tk.StringVar(master=self, value="atom")
        for m in self.MODES:
            bar.add(tk.Radiobutton(bar, text=t("ap_" + m), value=m, variable=self.mode_var, bg=C["bg"], fg=C["text"], activebackground=C["bg"],
                                   activeforeground=C["text"], selectcolor=C["field"], font=fnt(FONT, 9)))
        bar.add(button(bar, t("ap_clear"), lambda: self.set_fixed(()), small=True))
        bar.add(button(bar, t("ap_invert"), lambda: self.set_fixed(set(range(len(self.atoms))) - self.fixed), small=True))
        self.viewer = Structure3DViewer(self)
        self.viewer.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        self.viewer.quiet = True
        self.viewer.show_tools(False)                        # looking and choosing only: no editing here
        self.viewer.cell_mode_user = self.viewer.cell_mode_user or "cell"
        side = {0: (0.0, 0.0), 1: (270.0, -90.0), 2: (0.0, -90.0)}[axis]        # the layers seen edge-on
        for key, view in (("ap_side", side), ("ap_oblique", (240.0, 22.0))):
            bar.add(button(bar, t(key), lambda v=view: self.viewer.set_view(*v), small=True))
        bar.add(button(bar, t("ap_fit"), self.viewer.fit_view, small=True))
        self.viewer.on_pick = self.pick
        self.viewer.set_atoms(atoms, name=name)
        if layered:
            self.viewer.set_view(*side)
        self.set_fixed(self.fixed)
        self.history = History(lambda: {"fixed": frozenset(self.fixed)}, lambda s: self.set_fixed(s["fixed"]))
        provide(self, HistoryProvider(self.history, lambda _w: t("ea_s_fixed")))
        self.bind("<Escape>", lambda _e: self.destroy())
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def pick(self, i: int) -> None:
        group = group_of(self.atoms, i, self.mode_var.get(), self.axis)
        self.set_fixed(self.fixed - group if i in self.fixed else self.fixed | group)

    def set_fixed(self, indices) -> None:
        self.fixed = {int(i) for i in indices}
        self.viewer.set_marked(self.fixed)
        n = len(self.fixed)
        text = t("ss_fixed_count", n=n, total=len(self.atoms))
        if n:
            shown = index_text(self.fixed)
            text += "  ·  " + (shown if len(shown) <= 90 else shown[:88] + "…")
        self.count_lbl.configure(text=text)
        if self.history is not None:
            self.history.note()

    def _ok(self) -> None:
        self.result = sorted(self.fixed)
        if self.on_ok is not None:
            self.on_ok(self.result)
        self.destroy()
