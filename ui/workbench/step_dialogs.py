"""Step settings dialog (built from core.workflow.step_params) and the pre-run check dialog."""
from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any

from core.workflow.preflight import BLOCK, CONFIRM, INFO, Issue
from core.workflow.step_params import ParamDef, coerce, defaults_for, params_for, validate_params
from services.i18n.i18n import t
from ui.edit_actions import History, HistoryProvider, provide
from ui import tips
from ui.textsize import fnt

FILE_TYPES = [("Structure files", "*.cif *.xyz *.extxyz *.vasp *.traj *.pdb POSCAR* CONTCAR* *.json"), ("All files", "*.*")]


def choice_label(p: ParamDef, value: Any) -> str:
    key = f"c_{p.name}_{value}"
    txt = t(key)
    if txt == key and p.name[-2:] in ("_2", "_3", "_4"):             # the second, third, ... of a kind (gases of a mixture) share the names
        key = f"c_{p.name[:-2]}_{value}"
        txt = t(key)
    return str(value) if txt == key else txt


def bool_label(value: bool) -> str:
    return t("c_bool_True") if value else t("c_bool_False")


class StepSettingsDialog(tk.Toplevel):
    """Generic settings form for one workflow step."""

    _filling = False

    def __init__(self, master: tk.Misc, calc_id: str, analyses: list[str], values: dict, kind: str) -> None:
        super().__init__(master)
        self.calc_id = calc_id
        self.analyses = list(analyses)
        self.kind = kind
        self.result: dict | None = None
        self.params = params_for(calc_id, analyses)
        self.values = dict(defaults_for(calc_id, analyses))
        self.values.update(values or {})
        self.vars: dict[str, tk.Variable] = {}
        self.rows: dict[str, list[tk.Widget]] = {}
        self.title(t("ui_settings_title", calc=t(f"calc_{calc_id}")))
        self.transient(master.winfo_toplevel())
        self.resizable(True, True)
        self.columnconfigure(0, weight=1)
        body = ttk.Frame(self, padding=12)
        body.grid(row=0, column=0, sticky="nsew")
        body.columnconfigure(1, weight=1)
        self.body = body
        if not self.params:
            ttk.Label(body, text=t("ui_no_settings")).grid(row=0, column=0, sticky="w")
        for r, p in enumerate(self.params):
            self._add_row(r, p)
        self.hint_var = tk.StringVar(value="")
        self.hint = ttk.Label(body, textvariable=self.hint_var, wraplength=460, justify="left", style="Muted.TLabel")
        self.hint.grid(row=len(self.params), column=0, columnspan=2, sticky="w", pady=(8, 0))
        btns = ttk.Frame(self, padding=(12, 0, 12, 12))
        btns.grid(row=1, column=0, sticky="ew")
        ttk.Button(btns, text=t("ui_defaults"), command=self._defaults).pack(side="left")
        ttk.Button(btns, text=t("ui_cancel"), command=self.destroy).pack(side="right")
        ttk.Button(btns, text=t("ui_ok"), command=self._ok).pack(side="right", padx=(0, 6))
        self.history: History | None = None
        self._update_visibility()
        kinds = {p.name: p.kind for p in self.params}
        self.history = History(lambda: {k: v.get() for k, v in self.vars.items()}, self._restore, typed=lambda n: kinds[n] not in ("choice", "bool"))
        provide(self, HistoryProvider(self.history, lambda what: t("p_" + what[0]) if len(what) == 1 else t("ea_s_several", n=len(what))))
        self.bind("<Escape>", lambda _e: self.destroy())
        self.update_idletasks()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def _add_row(self, r: int, p: ParamDef) -> None:
        unit = f" ({p.unit})" if p.unit else ""
        lbl = ttk.Label(self.body, text=t(f"p_{p.name}") + unit)
        lbl.grid(row=r, column=0, sticky="w", padx=(0, 10), pady=3)
        val = self.values.get(p.name, p.default)
        widgets: list[tk.Widget] = [lbl]
        if p.kind == "bool":
            var = tk.BooleanVar(value=bool(coerce(p, val)))
            w = ttk.Checkbutton(self.body, variable=var, command=self._update_visibility)
            w.grid(row=r, column=1, sticky="w", pady=3)
        elif p.kind == "choice":
            labels = [choice_label(p, c) for c in p.choices]
            var = tk.StringVar(value=choice_label(p, val))
            w = ttk.Combobox(self.body, textvariable=var, values=labels, state="readonly", width=34)
            w.grid(row=r, column=1, sticky="ew", pady=3)
            w.bind("<<ComboboxSelected>>", lambda _e: self._update_visibility())
        elif p.kind == "file":
            var = tk.StringVar(value=str(val or ""))
            fr = ttk.Frame(self.body)
            fr.grid(row=r, column=1, sticky="ew", pady=3)
            fr.columnconfigure(0, weight=1)
            ttk.Entry(fr, textvariable=var, width=40).grid(row=0, column=0, sticky="ew")
            ttk.Button(fr, text=t("ui_browse"), command=lambda v=var, f=p.name.endswith("_dir"): self._browse(v, f)).grid(row=0, column=1, padx=(4, 0))
            w = fr
        else:
            var = tk.StringVar(value=str(val))
            w = ttk.Entry(self.body, textvariable=var, width=36)
            w.grid(row=r, column=1, sticky="ew", pady=3)
            var.trace_add("write", lambda *_a: self._update_visibility())
        widgets.append(w)
        self.vars[p.name] = var
        self.rows[p.name] = widgets
        for w_ in widgets:
            tips.give_tree(w_, tips.setting(self.calc_id, p.name))

    def _browse(self, var: tk.StringVar, folder: bool = False) -> None:
        path = filedialog.askdirectory(parent=self) if folder else filedialog.askopenfilename(parent=self, filetypes=FILE_TYPES)
        if path:
            var.set(path)

    def _raw_values(self) -> dict[str, Any]:
        out = {}
        for p in self.params:
            var = self.vars[p.name]
            if p.kind == "choice":
                label = var.get()
                value = next((c for c in p.choices if choice_label(p, c) == label), p.default)
                out[p.name] = value
            elif p.kind == "bool":
                out[p.name] = bool(var.get())
            else:
                out[p.name] = var.get()
        return out

    def _update_hint(self, raw: dict) -> None:
        """A cost note for calculations whose time depends on the settings (Monte Carlo: number of energy evaluations)."""
        if not hasattr(self, "hint_var"):
            return
        if self.calc_id not in ("mc", "gcmc"):
            self.hint_var.set("")
            return
        try:
            from ui.workbench.step_screens import mc_cost

            n, m, _pts = mc_cost(self.calc_id, raw)
            self.hint_var.set(t("hint_mc", n=n, m=m))
        except (ValueError, ZeroDivisionError):
            self.hint_var.set("")

    def _restore(self, state: dict) -> None:
        for k, v in state.items():
            if self.vars[k].get() != v:
                self.vars[k].set(v)
        self._update_visibility()

    def _update_visibility(self) -> None:
        if self.history is not None and not self._filling:
            self.history.note()
        raw = {k: str(v) for k, v in self._raw_values().items()}
        self._update_hint(raw)
        for p in self.params:
            show = p.visible(raw, self.kind)
            for w in self.rows.get(p.name, []):
                if show:
                    w.grid()
                else:
                    w.grid_remove()

    def _defaults(self) -> None:
        self._filling = True                                   # all of them together are one step
        for p in self.params:
            var = self.vars[p.name]
            if p.kind == "choice":
                var.set(choice_label(p, p.default))
            elif p.kind == "bool":
                var.set(bool(p.default))
            else:
                var.set(str(p.default))
        self._filling = False
        self._update_visibility()

    def _ok(self) -> None:
        raw = self._raw_values()
        errors = validate_params(self.calc_id, raw, self.kind, self.analyses)
        if errors:
            lines = [f"• {t('p_' + name)}: {t(err)}" for name, err in errors]
            messagebox.showerror(t("ui_invalid"), "\n".join(lines), parent=self)
            return
        out = {}
        for p in self.params:
            try:
                out[p.name] = coerce(p, raw[p.name]) if p.kind in ("int", "float", "bool") else raw[p.name]
            except (TypeError, ValueError):
                out[p.name] = raw[p.name]
        self.result = out
        self.destroy()


def issue_text(i: Issue) -> str:
    kw = dict(i.kw)
    if "why" in kw:
        kw["why"] = t(kw["why"])
    if "reason" in kw:
        kw["reason"] = t(kw["reason"])
    if "err" in kw:
        kw["err"] = t(kw["err"])
    if "param" in kw:
        kw["param"] = t("p_" + kw["param"])
    text = t(i.key, **kw)
    if i.step:
        text = f"{t('calc_' + i.step)}: {text}"
    return text


class PreflightDialog(tk.Toplevel):
    """Lists blockers, warnings to confirm and information; returns True to start."""

    def __init__(self, master: tk.Misc, issues: list[Issue]) -> None:
        super().__init__(master)
        self.ok = False
        self.title(t("pf_title"))
        self.transient(master.winfo_toplevel())
        self.geometry("720x460")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        txt = tk.Text(self, wrap="word", relief="flat", padx=14, pady=12, font=fnt("Segoe UI", 10))
        txt.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(self, orient="vertical", command=txt.yview)
        sb.grid(row=0, column=1, sticky="ns")
        txt.configure(yscrollcommand=sb.set)
        from ui import theme
        pal = theme.palette()                                  # headings readable in both themes
        txt.tag_configure("h_block", foreground=pal["err"], font=fnt("Segoe UI", 11, "bold"), spacing1=6, spacing3=4)
        txt.tag_configure("h_confirm", foreground=pal["warn"], font=fnt("Segoe UI", 11, "bold"), spacing1=6, spacing3=4)
        txt.tag_configure("h_info", foreground=pal["accent"], font=fnt("Segoe UI", 11, "bold"), spacing1=6, spacing3=4)
        txt.tag_configure("item", lmargin1=12, lmargin2=26, spacing3=3)
        groups = ((BLOCK, "pf_blockers", "h_block"), (CONFIRM, "pf_confirms", "h_confirm"), (INFO, "pf_infos", "h_info"))
        any_issue = False
        for level, key, tag in groups:
            items = [i for i in issues if i.level == level]
            if not items:
                continue
            any_issue = True
            txt.insert("end", t(key) + "\n", tag)
            for i in items:
                txt.insert("end", "• " + issue_text(i) + "\n", "item")
        if not any_issue:
            txt.insert("end", t("pf_none") + "\n", "item")
        txt.configure(state="disabled")
        blockers = any(i.level == BLOCK for i in issues)
        confirms = any(i.level == CONFIRM for i in issues)
        btns = ttk.Frame(self, padding=10)
        btns.grid(row=1, column=0, columnspan=2, sticky="ew")
        ttk.Button(btns, text=t("ui_cancel"), command=self.destroy).pack(side="right")
        if blockers:
            ttk.Label(btns, text=t("pf_fix_first"), foreground=pal["err"]).pack(side="left")
        else:
            label = t("pf_start") if confirms else t("pf_start_plain")
            self.btn_start = tk.Button(btns, text=label, bg="#15803d", fg="#ffffff", padx=12, pady=3, command=self._start)
            self.btn_start.pack(side="right", padx=(0, 8))
        self.bind("<Escape>", lambda _e: self.destroy())
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def _start(self) -> None:
        self.ok = True
        self.destroy()
