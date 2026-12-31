"""Compute setup: shared state, the summary shown in the "Compute setup" tab and the live log.

The full setup (model family, every model, calculations with Yes / Caution / No,
workflow, step settings) is edited in its own window (setup_window.py, option 1A).
The model catalogue and compatibility table are separate windows (catalog_windows.py,
option 2A); each calculation has its own input screen (step_screens.py, option 3A).
All of them read and change the state kept here, and are told about changes
through ``add_listener``.
"""
from __future__ import annotations

import copy
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from typing import Any, Callable

from core.models.model_registry import committee_variants, get_model, models_in_group
from core.workflow.calc_catalog import PRESETS
from core.workflow.capability import NO, OK, Capability, capability
from core.workflow.planner import Plan, build_plan
from core.workflow.preflight import StructureInfo, has_blockers, run_preflight
from core.workflow.step_params import RETIRED, defaults_for
from core.workflow.structure_kind import detect_structure_kind
from services.i18n import i18n
from services.i18n.i18n import t
from ui.edit_actions import History, touch
from ui.workbench.ui_kit import C, FONT, Scroll, apply_style, autowrap, button, card, label
from ui.textsize import fit_table, fnt
from ui.widgets import ScrolledText

DEFAULT_MODEL = "MACE_MP:medium-mpa-0"

# Kept for code and tests written against v1.2: family -> variants offered.
MODEL_VARIANTS = {
    "MACE_MP": [m.variant for m in models_in_group("mace") if m.family == "MACE_MP"],
    "MACE_OFF23": ["small", "medium", "large"],
    "MACE_POLAR": ["polar-1-s", "polar-1-m", "polar-1-l"],
    "SevenNet": [m.variant for m in models_in_group("sevenn")],
    "ORB": [m.variant for m in models_in_group("orb")],
    "MatterSim": ["MatterSim-v1.0.0-1M", "MatterSim-v1.0.0-5M"],
    "CHGNet": ["0.3.0", "r2scan", "0.2.0"],
}


class ComputeSetupPanel(ttk.Frame):
    _batch = False

    def __init__(
        self,
        master: tk.Misc,
        default_device: str = "cpu",
        on_queue_job: Callable[[dict[str, Any]], Any] | None = None,
        on_run_job: Callable[[dict[str, Any]], Any] | None = None,
        structures_provider: Callable[[], list[str]] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(master, **kwargs)
        apply_style(self)
        self.on_queue_job = on_queue_job
        self.on_run_job = on_run_job
        self.structures_provider = structures_provider
        self.on_live_view: Callable[[], Any] | None = None     # the Workbench's "Live view" window
        self.active_structure_name = ""
        self.active_structure_path = ""
        self.detected_kind: tuple[str, int | None] = ("bulk", None)
        self._struct_info: StructureInfo | None = None
        self._atoms = None

        self.group = "mace"
        self.model_key = DEFAULT_MODEL
        self.model_opts: dict[str, str] = {"modal": "", "head": "", "charge": "0", "spin": "1", "custom_path": "",
                                           "custom_type": "mace"}
        self.device = default_device
        self.precision = "float64"
        self.d3 = "none"
        self.kind_choice = "auto"
        self.selected: list[str] = []
        self.focus_calc: str | None = None
        self.step_params: dict[str, dict] = {}
        self.chain = True
        self.structures_mode = "current"
        self.on_fail = "stop"
        self._plan: Plan | None = None
        self._listeners: list[Callable[[], None]] = []
        self._log_text = ""
        self.setup_window = None
        self.on_open_results: Callable[[], Any] | None = None
        self.on_open_finetune: Callable[[], Any] | None = None
        self.on_open_analysis: Callable[[], Any] | None = None   # the Workbench's "Structure and trajectory analysis" window
        self.running = False
        self.catalog_window = None
        self.matrix_window = None

        self.history: History | None = None
        self._build()
        self.refresh()
        # what was chosen can be taken back; jobs hold a copy of their settings, so one that runs or waits never changes
        self.history = History(self._choices, self._restore, typed=("opt:charge", "opt:spin", "opt:custom_path"), quiet=("focus_calc", "group"),
                               on_change=lambda: touch(self))
        i18n.add_listener(self._on_language)
        self.bind("<Destroy>", self._on_destroy, add="+")

    # -------------------------------------------------------- undo and redo of the settings
    _SINGLE = ("group", "model_key", "device", "precision", "d3", "kind_choice", "chain", "structures_mode", "on_fail", "focus_calc")

    def _choices(self) -> dict:
        out = {k: getattr(self, k) for k in self._SINGLE}
        out["selected"] = list(self.selected)
        out.update({"opt:" + k: v for k, v in self.model_opts.items()})
        out.update({"step:" + k: copy.deepcopy(v) for k, v in self.step_params.items()})
        return out

    def _restore(self, state: dict) -> None:
        for k in self._SINGLE:
            setattr(self, k, state[k])
        self.selected = list(state["selected"])
        self.model_opts = {k[4:]: v for k, v in state.items() if k.startswith("opt:")}
        self.step_params = {k[5:]: copy.deepcopy(v) for k, v in state.items() if k.startswith("step:")}
        self.refresh()

    def change(self, name: str, value) -> None:
        """Set one of the choices that need no new plan (device, precision, D3, ...); it can be undone."""
        setattr(self, name, value)
        self._note()

    def _note(self) -> None:
        if self.history is not None and not self._batch:
            self.history.note()

    @staticmethod
    def choice_name(what: tuple) -> str:
        """The changed settings in a word or two; the others that changed with a model or a calculation are not listed."""
        if "model_key" in what:
            return t("ea_s_model")
        if "selected" in what:
            return t("ea_s_selected")
        steps = [w[5:] for w in what if w.startswith("step:")]
        if steps:
            return t("ea_s_step", calc=t(f"calc_{steps[0]}")) if len(steps) == 1 else t("ea_s_several", n=len(steps))
        if any(w.startswith("opt:") for w in what):
            return t("ea_s_model_opts")
        k = what[0] if what else ""
        return t("ea_s_" + k) if k in ("device", "precision", "d3", "kind_choice") else (t("ea_s_workflow") if k else "")

    # ---------------------------------------------------------------- state API
    @property
    def model(self):
        return get_model(self.model_key) or get_model(DEFAULT_MODEL)

    @property
    def kind(self) -> str:
        return self.detected_kind[0] if self.kind_choice == "auto" else self.kind_choice

    def _make_plan(self) -> Plan:
        plan = build_plan(self.selected, self.model, self.kind, self.chain, self.model_opts.get("custom_type", "mace"))
        for s in plan.steps:                     # a start chosen by hand replaces the loaded / previous structure
            if s.id == "neb" and str(self.step_params.get("neb", {}).get("initial_file", "") or "").strip():
                s.input_key, s.input_kw = "input_neb_files", {}
        return plan

    @property
    def plan(self) -> Plan:
        if self._plan is None:
            self._plan = self._make_plan()
        return self._plan

    @property
    def atoms(self):
        return self._atoms

    def capability_of(self, cid: str) -> Capability:
        return capability(cid, self.model, self.kind, self.model_opts.get("custom_type", "mace"))

    def add_listener(self, cb: Callable[[], None]) -> None:
        if cb not in self._listeners:
            self._listeners.append(cb)

    def remove_listener(self, cb: Callable[[], None]) -> None:
        if cb in self._listeners:
            self._listeners.remove(cb)

    def refresh(self) -> None:
        self._note()
        self._plan = self._make_plan()
        self._refresh_summary()
        for cb in list(self._listeners):
            try:
                cb()
            except tk.TclError:
                self.remove_listener(cb)
        if self.history is not None and not self._batch:
            self.history.absorb()                            # what a window filled in by itself (the first head of a model)

    def set_group(self, group: str) -> None:
        self.group = group
        models = models_in_group(group)
        if self.model_key not in [m.key for m in models]:
            self.model_key = models[0].key
        self.refresh()

    def select_model(self, key: str) -> None:
        entry = get_model(key)
        if entry is None:
            return
        self.group = entry.group
        self.model_key = key
        if entry.d3 != "optional":
            self.d3 = "none"
        if entry.modals and self.model_opts.get("modal") not in entry.modals:
            self.model_opts["modal"] = entry.modals[0]
        self.refresh()

    def set_opt(self, key: str, value: str) -> None:
        self.model_opts[key] = value
        if key == "custom_type":
            self.refresh()
        else:
            self._note()

    def set_kind_choice(self, kind: str) -> None:
        self.kind_choice = kind
        self.refresh()

    def toggle_calc(self, cid: str) -> None:
        self.focus_calc = cid
        if self.capability_of(cid).status == NO:
            self.refresh()
            return
        if cid in self.selected:
            self.selected.remove(cid)
        else:
            self.selected.append(cid)
        self.refresh()

    def set_focus(self, cid: str) -> None:
        self.focus_calc = cid
        self.refresh()

    def apply_preset(self, key: str) -> None:
        self.selected = list(PRESETS[key])
        self.focus_calc = self.selected[-1]
        self.refresh()

    _apply_preset = apply_preset  # v1.3.0 name

    def clear_selection(self) -> None:
        self.selected = []
        self.refresh()

    def set_selection(self, calc_ids: list[str]) -> None:
        self.selected = list(calc_ids)
        self.refresh()

    def set_chain(self, on: bool) -> None:
        self.chain = bool(on)
        self.refresh()

    def set_step_params(self, cid: str, values: dict) -> None:
        self.step_params[cid] = dict(values)
        self.refresh()

    def params_for_step(self, cid: str) -> dict:
        pos = self.plan.position(cid)
        analyses = self.plan.steps[pos].analyses if pos is not None else []
        vals = defaults_for(cid, analyses)
        vals.update({k: v for k, v in self.step_params.get(cid, {}).items() if k not in RETIRED.get(cid, ())})
        return vals

    # ------------------------------------------------------------- structure
    def set_structure(self, name: str, path: str) -> None:
        self.active_structure_name = name
        self.active_structure_path = path
        self._struct_info = None
        self._atoms = None
        self.detected_kind = ("bulk", None)
        if path and Path(path).exists():
            try:
                from ase.io import read

                at = read(path)
                at = at[0] if isinstance(at, list) else at
                self._atoms = at
                self.detected_kind = detect_structure_kind(at)
                self._struct_info = StructureInfo(path, len(at), self.detected_kind[0], self.detected_kind[1],
                                                  tuple(at.get_chemical_symbols()))
            except Exception:
                pass
        try:
            self.refresh()
        except tk.TclError:
            pass

    def structure_label(self) -> str:
        name = self.active_structure_name or "—"
        n = self._struct_info.natoms if self._struct_info else 0
        formula = self._atoms.get_chemical_formula() if self._atoms is not None else ""
        return f"{name}" + (f" · {formula} · {n} {t('ui_atoms')}" if n else "")

    def kind_label(self) -> str:
        if self.kind_choice == "auto":
            return t("ui_kind_auto", kind=t(f"kind_{self.detected_kind[0]}"))
        return t(f"kind_{self.kind_choice}")

    # ------------------------------------------------------------------ jobs
    def _structure_paths(self) -> list[str]:
        if getattr(self, "_structures_override", None):      # batch screening (stage 35)
            return list(self._structures_override)
        if self.structures_mode == "all" and self.structures_provider is not None:
            paths = [p for p in self.structures_provider() if p and Path(p).exists()]
            if paths:
                return paths
        return [self.active_structure_path] if self.active_structure_path else []

    @staticmethod
    def _errbar_members(m, plan) -> list[str]:
        """Stage 30: with "uncertainty" ticked, other models of the same family give every property an error bar."""
        if "unc" not in list(getattr(plan, "extras", []) or []):
            return []
        from core.models.model_catalog import ModelLicenseHub
        from core.models.model_registry import spread_members
        try:
            accepted = ModelLicenseHub().accepted()
        except Exception:
            accepted = set()
        return spread_members(m, accepted)

    def get_job_spec(self) -> dict[str, Any]:
        plan = self.plan
        m = self.model
        steps = []
        for s in plan.steps:
            params = defaults_for(s.id, s.analyses)
            params.update(self.step_params.get(s.id, {}))
            steps.append({"id": s.id, "auto": s.auto, "analyses": list(s.analyses), "params": params})
        opts = {k: v for k, v in self.model_opts.items() if v not in ("", None)}
        if not m.charge_spin:
            opts.pop("charge", None)
            opts.pop("spin", None)
        if not m.custom:
            opts.pop("custom_path", None)
            opts.pop("custom_type", None)
        if not m.head:
            opts.pop("head", None)
        if not m.modals and not m.custom:
            opts.pop("modal", None)
        structures = self._structure_paths()
        return {
            "workflow": "Workflow",
            "structure_name": self.active_structure_name,
            "structure_path": self.active_structure_path or (structures[0] if structures else ""),
            "structures": structures,
            "model_key": m.key,
            "model_family": m.family,
            "model_variant": m.variant,
            "model_name": m.name,
            "model_options": opts,
            "model_caps": dict(energy=m.energy, stress=m.stress, dipole=m.dipole,
                               magmom=m.magmom or (m.custom and opts.get("custom_type") == "chgnet"),
                               confidence=m.confidence, committee=m.committee, charge_spin=m.charge_spin,
                               molecular=m.molecular, direct=m.direct),
            "committee_variants": committee_variants(m.variant) if m.committee else [],
            "errbar_members": self._errbar_members(m, plan),
            "device": self.device,
            "precision": self.precision,
            "d3_dispersion": self.d3 if m.d3 == "optional" else "none",
            "structure_kind": None if self.kind_choice == "auto" else self.kind_choice,
            "chain": self.chain,
            "on_fail": self.on_fail,
            "steps": steps,
            "extras": list(plan.extras),
            "lang": i18n.get_language(),
            "params": {},
        }

    def preflight(self) -> list:
        plan = self.plan
        infos = []
        for p in self._structure_paths():
            if p == self.active_structure_path and self._struct_info is not None:
                infos.append(self._struct_info)
                continue
            try:
                from ase.io import read

                at = read(p)
                at = at[0] if isinstance(at, list) else at
                k, v = detect_structure_kind(at)
                infos.append(StructureInfo(p, len(at), k, v, tuple(at.get_chemical_symbols())))
            except Exception:
                infos.append(StructureInfo(p))
        if infos and self.kind_choice != "auto":
            infos[0].kind = self.kind_choice
        params = {s.id: {**defaults_for(s.id, s.analyses), **self.step_params.get(s.id, {})} for s in plan.steps}
        return run_preflight(plan, params, self.model, self.model_opts, infos)

    def confirm_preflight(self, parent: tk.Misc | None = None) -> bool:
        from ui.workbench.step_dialogs import PreflightDialog

        issues = self.preflight()
        if not issues:
            return True
        dlg = PreflightDialog(parent or self, issues)
        (parent or self).wait_window(dlg)
        return dlg.ok and not has_blockers(issues)

    def run(self, parent: tk.Misc | None = None) -> bool:
        if self.on_run_job and self.confirm_preflight(parent):
            self.on_run_job(self.get_job_spec())
            return True
        return False

    def queue(self, parent: tk.Misc | None = None) -> bool:
        if self.on_queue_job and self.confirm_preflight(parent):
            self.on_queue_job(self.get_job_spec())
            return True
        return False

    _handle_run = run
    _handle_queue = queue

    def queue_models(self, keys: list[str], parent: tk.Misc | None = None) -> tuple[list[str], list[tuple[str, str]]]:
        """Add one queued job per model in ``keys``, each with the calculations, settings and structure chosen now.

        Returns (queued keys, [(skipped key, reason)]); reason is "no_queue", "unknown", "no_calcs" (the model can run none of the
        chosen calculations) or "preflight" (the pre-flight check was cancelled or blocked).
        D3 goes only to models that offer it. The panel's own model, family, D3 and options are put back
        afterwards, also when queueing raises."""
        keys = list(keys)
        if self.on_queue_job is None:
            return [], [(k, "no_queue") for k in keys]
        saved = (self.group, self.model_key, self.d3, self.model_opts)
        self._batch = True                                   # the models tried one after the other are no choice of the user
        done: list[str] = []
        skipped: list[tuple[str, str]] = []
        try:
            for key in keys:
                entry = get_model(key)
                if entry is None:
                    skipped.append((key, "unknown"))
                    continue
                opts = dict(saved[3])
                if entry.modals and opts.get("modal") not in entry.modals:
                    opts["modal"] = entry.modals[0]
                self.group, self.model_key, self.d3, self.model_opts = entry.group, key, saved[2], opts
                self._plan = None
                if not self.plan.steps:
                    skipped.append((key, "no_calcs"))
                    continue
                if not self.confirm_preflight(parent):
                    skipped.append((key, "preflight"))
                    continue
                self.on_queue_job(self.get_job_spec())
                done.append(key)
        finally:
            self.group, self.model_key, self.d3, self.model_opts = saved
            self._batch = False
            self._plan = None
            try:
                self.refresh()
            except tk.TclError:
                pass
        return done, skipped

    def queue_batch(self, paths: list[str], keys: list[str] | None = None, name: str = "",
                    parent: tk.Misc | None = None) -> tuple[list[str], list[tuple[str, str]]]:
        """Stage 35: queue the current calculations for every structure in ``paths`` as one "Screening" job (one row per
        structure in screening.csv), once for the panel's model or once for each model in ``keys``."""
        if self.on_queue_job is None or not paths:
            return [], []
        if not self.plan.steps:
            return [], [(self.model_key, "no_calcs")]
        orig = self.on_queue_job

        def tag(spec):
            spec = dict(spec, workflow="Screening", structure_name=name or f"{len(paths)} structures",
                        structure_path=str(paths[0]))
            return orig(spec)
        self._structures_override = [str(p) for p in paths]
        self.on_queue_job = tag
        try:
            if keys:
                return self.queue_models(keys, parent)
            ok = self.queue(parent)
            return ([self.model_key], []) if ok else ([], [(self.model_key, "preflight")])
        finally:
            self.on_queue_job = orig
            self._structures_override = None

    def queue_many(self, parent: tk.Misc | None = None) -> tuple[list[str], list[tuple[str, str]]]:
        """Tick several models in a small window and queue the current setup once for each."""
        from tkinter import messagebox

        from ui.workbench.setup_window import MultiModelDialog

        parent = parent or self.winfo_toplevel()
        if not self.selected:
            messagebox.showinfo(t("mm_title"), t("mm_no_calcs"), parent=parent)
            return [], []
        dlg = MultiModelDialog(parent, self)
        parent.wait_window(dlg)
        if not dlg.result:
            return [], []
        done, skipped = self.queue_models(dlg.result, parent)
        msg = t("mm_done", n=len(done))
        if skipped:
            names = ", ".join((get_model(k).name if get_model(k) else k) for k, _r in skipped)
            msg += "\n\n" + t("mm_skipped", names=names)
        messagebox.showinfo(t("mm_title"), msg, parent=parent)
        return done, skipped

    # --------------------------------------------------------------- windows
    def open_setup_window(self):
        from ui.workbench.setup_window import SetupWindow

        if self.setup_window is not None and self.setup_window.winfo_exists():
            self.setup_window.deiconify()
            self.setup_window.lift()
            return self.setup_window
        self.setup_window = SetupWindow(self)
        return self.setup_window

    def open_catalog(self):
        from ui.workbench.catalog_windows import CatalogWindow

        if self.catalog_window is not None and self.catalog_window.winfo_exists():
            self.catalog_window.lift()
            return self.catalog_window
        self.catalog_window = CatalogWindow(self)
        return self.catalog_window

    def open_matrix(self):
        from ui.workbench.catalog_windows import MatrixWindow

        if self.matrix_window is not None and self.matrix_window.winfo_exists():
            self.matrix_window.lift()
            return self.matrix_window
        self.matrix_window = MatrixWindow(self)
        return self.matrix_window

    def open_step_editor(self, cid: str, parent: tk.Misc | None = None) -> dict | None:
        from ui.workbench.step_screens import StepScreen

        pos = self.plan.position(cid)
        step = self.plan.steps[pos] if pos is not None else None
        dlg = StepScreen.create(parent or self, self, cid, step)
        (parent or self).wait_window(dlg)
        self.apply_editor_result(cid, dlg)
        return dlg.result

    def apply_editor_result(self, cid: str, dlg) -> None:
        """Keep what a settings window gave: the values, and for an MD step the analyses ticked there."""
        if dlg.result is None:
            return
        boxes = getattr(dlg, "an_vars", None)
        if boxes:
            for a in boxes:
                on = a in dlg.analyses
                if on and a not in self.selected:
                    self.selected.append(a)
                elif not on and a in self.selected:
                    self.selected.remove(a)
            if not dlg.analyses and cid not in self.selected:                # it was there only for the analyses: the MD itself stays
                self.selected.append(cid)
        self.set_step_params(cid, dlg.result)

    # -------------------------------------------------------------- tab view
    def _on_destroy(self, e: tk.Event) -> None:
        if e.widget is self:
            i18n.remove_listener(self._on_language)

    def _on_language(self, _lang: str) -> None:
        try:
            if self.winfo_exists():
                self._log_text = self.live_log.get("1.0", "end-1c")
                for ch in self.winfo_children():
                    ch.destroy()
                self._build()
                self.refresh()
        except tk.TclError:
            pass

    def _build(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        paned = ttk.PanedWindow(self, orient="vertical")
        paned.grid(row=0, column=0, sticky="nsew", padx=8, pady=(6, 0))
        log_f = ttk.Labelframe(paned, text=t("ui_log"), padding=4)
        paned.add(log_f, weight=3)
        sc = Scroll(paned)
        paned.add(sc, weight=2)
        log_f.columnconfigure(0, weight=1)
        log_f.rowconfigure(0, weight=1)
        self.live_log = ScrolledText(log_f, height=8, wrap="word", font=fnt("Consolas", 9), bg=C["card"], fg=C["text"], relief="solid", borderwidth=1)
        self.live_log._program_text = True                   # the program writes here: nothing to undo
        self.live_log.grid(row=0, column=0, sticky="nsew")
        if self._log_text:
            self.live_log.insert("1.0", self._log_text)
        lb = ttk.Frame(log_f)
        lb.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        ttk.Button(lb, text=t("ui_clear_log"), command=self.clear_log).pack(side="left")
        ttk.Button(lb, text=t("ui_results_btn"), command=self._open_results).pack(side="left", padx=6)
        ttk.Button(lb, text=t("lv_button"), command=lambda: self.on_live_view and self.on_live_view()).pack(side="left")
        self.progress = ttk.Progressbar(lb, mode="determinate", length=220)
        self.progress.pack(side="right")

        body = sc.inner
        body.columnconfigure(0, weight=1)
        o, b = card(body, t("ui_summary"))
        o.grid(row=0, column=0, sticky="ew", pady=8)
        self.sum_model = label(b, "", 10, True)
        self.sum_model.pack(fill="x")
        self.sum_lic = tk.Label(b, text="", font=fnt(FONT, 8, "bold"), padx=6, pady=2)
        self.sum_lic.pack(anchor="w", pady=(2, 4))
        self.sum_struct = autowrap(label(b, "", 9, color=C["muted"], wrap=480))
        self.sum_struct.pack(fill="x")
        cols = ("n", "calc", "status", "input")
        self.wf_tree = ttk.Treeview(b, columns=cols, show="headings", height=6, selectmode="browse", style="Kit.Treeview")
        for c, w in zip(cols, (30, 190, 70, 280)):
            self.wf_tree.heading(c, text=t(f"ui_wf_col_{c}"))
            self.wf_tree.column(c, width=w, stretch=c == "input")
        fit_table(self.wf_tree)
        self.wf_tree.tag_configure("auto", foreground=C["blue"])
        from ui.widgets import EmptyHint
        self._wf_empty = EmptyHint(self.wf_tree, lambda: t("ui_wf_empty"))
        self.wf_tree.pack(fill="x", pady=(8, 2))
        self.wf_tree.bind("<Double-1>", lambda _e: self._edit_from_tree())
        self.sum_notes = autowrap(label(b, "", 9, color=C["muted"], wrap=480))
        self.sum_notes.pack(fill="x")

    def _edit_from_tree(self) -> None:
        sel = self.wf_tree.selection()
        if sel:
            self.open_step_editor(sel[0], self.winfo_toplevel())

    def _open_results(self) -> None:
        if self.on_open_results is not None:
            self.on_open_results()

    def set_running(self, on: bool) -> None:
        """Called by the workbench while a job runs: Start stays disabled until it ends."""
        self.running = bool(on)
        self.refresh()

    def _refresh_summary(self) -> None:
        if not hasattr(self, "sum_model"):
            return
        m = self.model
        plan = self._plan
        try:
            self.sum_model.configure(text=f"{t('ui_col_model')}: {m.name if not m.custom else t('grp_custom')}")
            if m.license == "ASL":
                self.sum_lic.configure(text=t("lic_asl_short"), bg=C["warn_bg"], fg=C["warn_fg"])
            elif m.license == "Custom":
                self.sum_lic.configure(text=t("lic_custom_short"), bg=C["no_bg"], fg=C["no_fg"])
            else:
                self.sum_lic.configure(text=f"{m.license} · {t('lic_free_short')}", bg=C["good_bg"], fg=C["good_fg"])
            self.sum_struct.configure(text=f"{t('ui_structures')}: {self.structure_label()} · {self.kind_label()}")
            self.wf_tree.delete(*self.wf_tree.get_children())
            for i, s in enumerate(plan.steps):
                st = s.capability.status if s.capability else OK
                self.wf_tree.insert("", "end", iid=s.id, values=(i + 1, t(f"calc_{s.id}") + (f" · {t('ui_auto_short')}" if s.auto else ""),
                                                                 t(f"st_{st}"), t(s.input_key, **s.input_kw)),
                                    tags=("auto",) if s.auto else ())
            notes = []
            if plan.extras:
                notes.append(t("ui_wf_extras", names=", ".join(t(f"calc_{c}") for c in plan.extras)))
            if plan.dropped:
                notes.append(t("ui_wf_dropped", names=", ".join(t(f"calc_{c}") for c, _ in plan.dropped)))
            if not plan.steps:
                notes.append(t("ui_wf_empty"))
            self.sum_notes.configure(text="\n".join(notes))
        except tk.TclError:
            pass

    # ------------------------------------------------------------------- log
    def append_log(self, text: str) -> None:
        self.live_log.insert("end", text)
        self.live_log.see("end")

    def clear_log(self) -> None:
        self.live_log.delete("1.0", "end")
        self.progress.configure(value=0)

    def set_progress(self, done: int, total: int) -> None:
        self.progress.configure(maximum=max(1, total), value=done)

    def refresh_preview(self) -> None:  # v1.2 API, kept for callers
        self.refresh()
