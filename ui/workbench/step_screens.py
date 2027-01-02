"""Calculation-specific input screens (option 3A).

Each workflow step opens its own window: settings grouped in numbered sections on
the left, a preview and a live summary on the right. Values are the same
parameters as core.workflow.step_params, so the pre-run check and the worker read
them unchanged.
"""
from __future__ import annotations

import math
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any

import numpy as np

from core.workflow.step_params import coerce, defaults_for, params_for, parse_hkl, parse_supercell, validate_params
from services.i18n import decimals
from services.i18n.i18n import get_language, t
from ui.edit_actions import EditStrip, History, HistoryProvider, provide, touch
from ui.workbench.step_dialogs import FILE_TYPES, choice_label
from ui.workbench.ui_kit import C, FONT, Scroll, apply_style, autowrap, button, card, entry, hint, keep_layout, label, section, tick, window_header
from ui import tips
from ui.skin import row_mark
from ui.textsize import fit_table, fnt, px

_OPT = ("optimizer", "fmax", "steps")
_FIX = ("fix", "fix_value")
_MD_TP = ("temperature_k", "thermostat", "friction", "tdamp_fs", "andersen_prob", "barostat", "pressure_bar", "pdamp_fs",
          "compressibility")

SECTIONS: dict[str, list[tuple[str, tuple[str, ...]]]] = {
    "opt": [("ss_sec_optimizer", _OPT), ("ss_sec_fix", _FIX)],
    "cell": [("ss_sec_optimizer", _OPT), ("ss_sec_pressure", ("pressure_gpa",)), ("ss_sec_fix", _FIX)],
    "eos": [("ss_sec_eos", ("eos_type", "strain_pct", "points")), ("ss_sec_relax", ("eos_shape", "relax_ions", "fmax"))],
    "elastic": [("ss_sec_strain", ("strain_pct", "points")), ("ss_sec_relax", ("relax_ions", "fmax"))],
    "freq": [("ss_sec_atoms", ("indices", "index_list")), ("ss_sec_displacement", ("delta", "nfree")),
             ("ss_sec_thermo", ("temperature_k",))],
    "ir": [("ss_sec_atoms", ("indices", "index_list")), ("ss_sec_displacement", ("delta",)), ("ss_sec_spectrum", ("width_cm1",))],
    "phon": [("ss_sec_supercell", ("supercell", "min_length_a")), ("ss_sec_displacement", ("delta",)),
             ("ss_sec_bandpath", ("npoints",)), ("ss_sec_dos_thermal", ("dos_mesh", "t_max", "t_step"))],
    "qha": [("ss_sec_qha_volumes", ("vol_min_pct", "vol_max_pct", "points", "pressure_gpa")), ("ss_sec_relax", ("qha_shape", "fmax")),
            ("ss_sec_supercell", ("supercell", "min_length_a")), ("ss_sec_displacement", ("delta",)),
            ("ss_sec_qha_temps", ("temperature_k", "t_max", "t_step", "dos_mesh"))],
    "bte": [("ss_sec_bte_fc", ("supercell", "min_length_a", "fc2_length_a", "pair_cutoff_a", "delta", "born_file")),
            ("ss_sec_bte_solve", ("bte_solution", "q_length_a", "grain_um", "isotopes", "check_cutoff")),
            ("ss_sec_bte_temps", ("temperature_k", "t_min", "t_max", "t_step")), ("ss_sec_bte_cost", ("max_hours",))],
    "neb": [("ss_sec_structures", ("initial_file", "final_file", "ts_guess_file")),
            ("ss_sec_band", ("n_images", "interpolation", "k", "method", "tangent")),
            ("ss_sec_optimization", ("optimizer", "fmax", "steps", "relax_endpoints", "endpoint_fmax")),
            ("ss_sec_fix", _FIX), ("ss_sec_checks", ("ts_freq_check",))],
    "ts": [("ss_sec_structures", ("guess_file",)), ("ss_sec_dimer", ("displacement", "fmax", "steps")), ("ss_sec_fix", _FIX),
           ("ss_sec_checks", ("ts_freq_check",))],
    "ads": [("ss_sec_surface", ("hkl", "layers", "vacuum_a", "repeat")), ("ss_sec_adsorbate", ("adsorbate", "adsorbate_file", "height_a")),
            ("ss_sec_sites", ("site_types", "max_sites")), ("ss_sec_reference", ("reference", "ref_energy")),
            ("ss_sec_fix_opt", ("fix", "fix_value", "fmax", "steps"))],
    "surf": [("ss_sec_surface", ("hkl", "layers", "vacuum_a", "bulk_file")), ("ss_sec_relax", ("relax_slab", "fmax"))],
    "defect": [("ss_sec_defect_host", ("host_file",)), ("ss_sec_mu", ("mu_mode", "ref_dir", "mu_text")),
               ("ss_sec_relax", ("relax", "fmax", "steps"))],
    "hull": [("ss_sec_hull_refs", ("refs", "ref_dir")), ("ss_sec_relax", ("relax", "relax_refs", "fmax", "steps"))],
    "vac": [("ss_sec_vacancy", ("index", "supercell")), ("ss_sec_mu", ("mu", "mu_value")), ("ss_sec_relax", ("relax", "fmax"))],
}
_MC_CHECK = ("uncertainty_model", "uncertainty_custom", "uncertainty_every", "uncertainty_threshold")
SECTIONS["mc"] = [("ss_sec_mc_method", ("method", "temperature_k", "n_chains", "seed")),
                  ("ss_sec_mc_sampling", ("steps_unit", "n_equil", "n_prod", "thin")),
                  ("ss_sec_mc_search", ("search_steps", "anneal_t_max_k", "hop_step", "search_fmax")),
                  ("ss_sec_mc_moves", ("hmc_steps", "hmc_timestep_fs", "step", "p_all", "adapt", "water_moves", "water_move_prob", "rotation_deg",
                                       "swap_pairs", "swap_prob")),
                  ("ss_sec_mc_ensemble", ("ensemble", "mc_pressure_gpa", "cell_shape", "volume_move_prob")),
                  ("ss_sec_fix", _FIX),
                  ("ss_sec_mc_tempering", ("tempering", "t_max_k", "n_replicas", "swap_every")),
                  ("ss_sec_mc_observers", ("rdf", "rdf_rmax")),
                  ("ss_sec_mc_check", _MC_CHECK)]
SECTIONS["gcmc"] = [("ss_sec_gcmc_guest", ("gcmc_mode", "n_gases", "n_insertions", "molecule", "y_1", "molecule_file", "molecule_2", "y_2", "molecule_file_2",
                                            "molecule_3", "y_3", "molecule_file_3", "molecule_4", "molecule_file_4", "relax_template", "existing")),
                    ("ss_sec_gcmc_reservoir", ("temperature_k", "pressure_kind", "pressures_kpa", "pr_kij")),
                    ("ss_sec_mc_sampling", ("n_equil", "n_prod", "thin", "seed")),
                    ("ss_sec_mc_moves", ("exchange_prob", "identity_prob", "step", "rotation_deg", "framework", "framework_move_prob")),
                    ("ss_sec_gcmc_region", ("min_distance_a", "region_z_min", "region_z_max")),
                    ("ss_sec_mc_check", _MC_CHECK)]
SECTIONS["ce"] = [("ss_sec_ce_lattice", ("substitutions", "cutoffs")),
                  ("ss_sec_ce_training", ("n_train", "enum_max_size", "random_max_sites", "train_relax", "fmax", "fit_method", "seed")),
                  ("ss_sec_ce_mc", ("mc_mode", "mc_composition", "mc_dmu", "mc_temperatures", "mc_supercell", "mc_sites", "mc_sweeps"))]
for _md in ("nve", "nvt", "npt"):
    SECTIONS[_md] = [("ss_sec_system", ("supercell", "velocities")), ("ss_sec_temp_press", _MD_TP),
                     ("ss_sec_duration", ("steps", "timestep_fs")), ("ss_sec_recording", ("traj_interval", "equil_fraction")),
                     ("ss_sec_analyses", ("msd_molecules", "msd_fit_start_pct", "msd_fit_end_pct", "rdf_rmax", "rdf_nbins", "rdf_pairs", "rdf_pair_list"))]

HIDDEN = {"selected_sites"}
WIDE_KINDS = ("file",)
WHOLE_ROW = {"relax_template"}                                     # a long line with a tick
NEW_ROW = {"molecule", "molecule_2", "molecule_3", "molecule_4"}   # every gas of a mixture on a line of its own, its share beside it


def _f(v: Any, default: float = 0.0) -> float:
    try:
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return default


def mc_cost(cid: str, v: dict, n_free: int = 1) -> tuple[int, int, int]:
    """Estimated energy evaluations for Monte Carlo / GCMC, the check-model force evaluations and the number of pressure
    points. ``n_free``: atoms that may move (a sweep is that many steps). GCMC adds the host energy, the start energy and
    up to 300 steps relaxing the single molecule."""
    from core.workflow.step_params import parse_numlist

    n_eq, n_prod = int(_f(v.get("n_equil"), 0)), int(_f(v.get("n_prod"), 0))
    thin = max(1, int(_f(v.get("thin"), 1)))
    every = max(1, int(_f(v.get("uncertainty_every"), 1)))
    from core.workflow.step_params import gcmc_gas_names

    relax = v.get("relax_template", True) in (True, "True")
    relax_mol = sum(300 if relax and g != "ar" else 1 for g in gcmc_gas_names(v))
    if cid == "gcmc" and str(v.get("gcmc_mode")) == "widom":
        return int(_f(v.get("n_insertions"), 0)) + 2 + relax_mol, 0, 1
    method = str(v.get("method", "metropolis")) if cid == "mc" else ""
    chains = max(1, int(_f(v.get("n_chains"), 1))) if cid == "mc" else 1
    leap = max(1, int(_f(v.get("hmc_steps"), 10)))
    if method in ("anneal", "basin"):
        n = int(_f(v.get("search_steps"), 0))
        return chains * (n * leap + 600 if method == "anneal" else (n + 1) * 100), 0, 1
    pts = 1
    if cid == "gcmc":
        pts = len(parse_numlist(str(v.get("pressures_kpa", ""))) or [1])
    tempering = method == "metropolis" and str(v.get("tempering", "off")) == "on" and str(v.get("ensemble", "nvt")) != "npt"
    chains = 1 if tempering else chains
    saved = (n_prod // thin) * pts * chains
    check = 0 if str(v.get("uncertainty_model")) == "none" else -(-saved // every) * 2
    calls = pts * (n_eq + n_prod) * chains
    if method == "hmc":
        calls *= leap
    elif method == "metropolis" and str(v.get("steps_unit", "step")) == "sweep":
        calls *= max(1, n_free)
    if tempering:
        calls *= max(2, int(_f(v.get("n_replicas"), 2)))
    if cid == "gcmc":
        calls += 2 + relax_mol
    return calls, check, pts


GAS_SHORT = {"water": "H₂O", "co2": "CO₂", "ch4": "CH₄", "n2": "N₂", "h2": "H₂", "ar": "Ar"}


def gas_phase(v: dict) -> list[str]:
    """["CO₂ 15 %", "N₂ 85 %"]: the gases with their shares, the last one the rest ("?" while the shares do not add up)."""
    from core.workflow.preflight import gcmc_rest
    from core.workflow.step_params import gcmc_gas_names

    names = gcmc_gas_names(v)
    out = []
    for i, n in enumerate(names, 1):
        short = GAS_SHORT.get(n) or Path(str(v.get("molecule_file" if i == 1 else f"molecule_file_{i}", "") or "")).stem or t("c_molecule_file")
        share = _f(v.get(f"y_{i}")) if i < len(names) else gcmc_rest(v)
        txt = "?" if share is None or share <= 0 else f"{share:.6g}"
        out.append(f"{short} {txt.replace('.', ',') if get_language() == 'tr' else txt} %")
    return out


def load_atoms(path: str):
    from ase.io import read

    at = read(path)
    return at[0] if isinstance(at, list) else at


def fixed_count(atoms, mode: str, value: Any, kind: str, axis: int = 2) -> int:
    """Number of atoms the worker would fix (same rule as mlip_worker.apply_fix)."""
    if atoms is None:
        return 0
    from services.calculators import mlip_worker as w

    at = atoms.copy()
    try:
        return len(w.apply_fix(at, mode, value, kind, axis))
    except Exception:
        return 0


def auto_supercell(atoms, lmin: float, skip_axis: int | None = None) -> tuple[int, int, int]:
    from services.calculators.mlip_worker import axis_heights

    h = axis_heights(atoms.cell.array)
    return tuple(1 if i == skip_axis else max(1, int(math.ceil(lmin / h[i] - 1e-6))) for i in range(3))


def draw_top_view(ax, atoms, axis: int = 2, layers: int = 2, highlight: dict[int, str] | None = None) -> None:
    """Top view of a structure: the top ``layers`` atomic layers (all atoms when 0), coloured by element,
    with the neighbouring periodic images around the cell outline."""
    from matplotlib.patches import Circle

    from ase.data import covalent_radii
    from ase.data.colors import jmol_colors

    from services.calculators.mlip_worker import layer_groups

    pos = atoms.positions
    plane = [i for i in range(3) if i != axis]
    if layers:
        groups = layer_groups(pos[:, axis])[-layers:]
        rank = {i: len(groups) - 1 - k for k, g in enumerate(groups) for i in g}
    else:
        rank = {i: 0 for i in range(len(atoms))}
    c = atoms.cell.array
    periodic = bool(atoms.pbc[plane[0]] and atoms.pbc[plane[1]]) and abs(np.linalg.det(c)) > 1e-6
    a, b = (c[plane[0]][plane], c[plane[1]][plane]) if periodic else (np.zeros(2), np.zeros(2))
    corners = np.array([[0, 0], a, a + b, b]) if periodic else pos[:, plane]
    lo, hi = corners.min(axis=0) - 1.6, corners.max(axis=0) + 1.6
    shifts = [(i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)] if periodic else [(0, 0)]
    order = sorted(rank, key=lambda i: pos[i, axis])
    for i, j in shifts:
        off = i * a + j * b
        image = (i, j) != (0, 0)
        for k in order:
            xy = pos[k, plane] + off
            if not (lo[0] < xy[0] < hi[0] and lo[1] < xy[1] < hi[1]):
                continue
            n = atoms.numbers[k]
            alpha = (1.0, 0.8, 0.55)[min(rank[k], 2)] * (0.45 if image else 1.0)
            hl = highlight.get(k) if (highlight and not image) else None
            ax.add_patch(Circle(xy, 0.72 * covalent_radii[n], facecolor=jmol_colors[n], alpha=alpha,
                                edgecolor=hl or "#3F3F46", linewidth=2.0 if hl else 0.6, zorder=2 + (2 - min(rank[k], 2))))
    if periodic:
        poly = np.array([[0, 0], a, a + b, b, [0, 0]])
        ax.plot(poly[:, 0], poly[:, 1], "--", color="#374151", lw=0.9, zorder=6)
    ax.set_xlim(lo[0], hi[0])
    ax.set_ylim(lo[1], hi[1])
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])


class StepScreen(tk.Toplevel):
    """Base input screen: sections left, preview and summary right."""

    PREVIEW = False

    @staticmethod
    def create(master: tk.Misc, panel, cid: str, step=None) -> "StepScreen":
        cls = SCREENS.get(cid, StepScreen)
        return cls(master, panel, cid, step)

    def __init__(self, master: tk.Misc, panel, cid: str, step=None) -> None:
        super().__init__(master.winfo_toplevel())
        self.panel = panel
        self.cid = cid
        self.step = step
        self.analyses = list(step.analyses) if step is not None else []
        self.kind = panel.kind
        self.atoms = panel.atoms
        self.vac_axis = panel.detected_kind[1] if panel.detected_kind[1] is not None else 2
        self.params = [p for p in params_for(cid, self.offered_analyses())]
        self.pdefs = {p.name: p for p in self.params}
        self.values = defaults_for(cid, self.analyses)
        self.values.update(panel.step_params.get(cid, {}))
        self.vars: dict[str, tk.Variable] = {}
        self.boxes: dict[str, tk.Widget] = {}
        self.sec_cards: dict[str, tuple[tk.Frame, tk.Label]] = {}
        self.sec_names: dict[str, list[str]] = {}
        self._shown: set[str] | None = None
        self.section_hints: dict[str, tk.Label] = {}
        self.result: dict | None = None
        self._pending = False
        self.history: History | None = None
        apply_style(self)
        self.configure(bg=C["bg"])
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{min(1200, sw - 60)}x{min(800, sh - 90)}+60+40")
        self.minsize(800, 520)
        self.transient(master.winfo_toplevel())
        self.title(t("ss_title", calc=t(f"calc_{cid}")))
        self._build_shell()
        self.build_sections()
        self.build_right()
        self.refresh()
        self.history = History(self.state, self._restore, typed=self._is_typed, on_change=lambda: touch(self))
        provide(self, HistoryProvider(self.history, self.step_name))
        self.bind("<Escape>", lambda _e: self.destroy())
        try:
            self.grab_set()
        except tk.TclError:
            pass

    # ------------------------------------------------------- undo and redo in this window (OK is one step of the setup)
    def state(self) -> dict:
        """Every setting as it stands. Subclasses add what is not in a box (ticked adsorption sites, analyses)."""
        out = {k: v.get() for k, v in self.vars.items()}
        out.update({"=" + k: v for k, v in self.values.items() if k not in self.vars})
        return out

    def restore(self, state: dict) -> None:
        for k, v in state.items():
            if k in self.vars:
                if self.vars[k].get() != v:
                    self.vars[k].set(v)
            elif k.startswith("="):
                self.values[k[1:]] = v

    def _restore(self, state: dict) -> None:
        self.restore(state)
        self.refresh()

    def _is_typed(self, name: str) -> bool:
        return name in self.pdefs and self.pdefs[name].kind not in ("choice", "bool")

    def step_name(self, what: tuple) -> str:
        if "#sites" in what:
            return t("ea_s_sites")
        if "#analyses" in what:
            return t("ea_s_analyses")
        names = [w for w in what if w in self.vars]
        if "fix" in names or "fix_value" in names:
            return t("ea_s_fixed") if len(names) <= 2 else t("ea_s_several", n=len(names))
        if len(names) != 1:
            return t("ea_s_several", n=len(names)) if names else ""
        return self.field_name(names[0])

    def field_name(self, name: str) -> str:
        return t("p_md_steps") if name == "steps" and self.cid in ("nve", "nvt", "npt") else t(f"p_{name}")

    def offered_analyses(self) -> list[str]:
        """Analyses whose settings this window holds (the MD screen offers those that are off, too)."""
        return self.analyses

    # ------------------------------------------------------------------ shell
    def _build_shell(self) -> None:
        pos = self.panel.plan.position(self.cid)
        sub = t("ss_sub", n=(pos + 1) if pos is not None else "–",
                input=t(self.step.input_key, **self.step.input_kw) if self.step is not None else t("input_loaded"))
        head = window_header(self, t("ss_title", calc=t(f"calc_{self.cid}")), sub)
        head.pack(fill="x")
        self.edit_strip = EditStrip(head, ground="surface")
        self.edit_strip.pack(side="right", padx=8, before=head.winfo_children()[0])
        foot = tk.Frame(self, bg=C["card"], highlightbackground=C["line"], highlightthickness=1)
        foot.pack(fill="x", side="bottom")
        button(foot, t("ui_defaults"), self._defaults, small=True).pack(side="left", padx=10, pady=8)
        self.btn_ok = button(foot, t("ui_ok"), self._ok, primary=True, small=True)
        self.btn_ok.pack(side="right", padx=10, pady=8)
        button(foot, t("ui_cancel"), self.destroy, small=True).pack(side="right")
        body = tk.Frame(self, bg=C["bg"])
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=3, uniform="b")
        body.columnconfigure(1, weight=2, uniform="b")
        body.rowconfigure(0, weight=1)
        ls = Scroll(body)
        ls.grid(row=0, column=0, sticky="nsew", padx=(10, 5), pady=10)
        self.left = ls.inner
        rs = Scroll(body)
        rs.grid(row=0, column=1, sticky="nsew", padx=(5, 10), pady=10)
        self.right = rs.inner
        # until the window is on the screen the columns take their width from the window's size, not from the texts in them: a hint
        # that wraps to the width and a width that follows the hint would chase each other for ever
        full = int(self.geometry().split("x")[0]) if self.geometry().split("x")[0].isdigit() else 0
        full = full if full > 1 else min(1200, self.winfo_screenwidth() - 60)
        for s_, share in ((ls, 0.6), (rs, 0.4)):
            s_.canvas.itemconfigure(s_._win, width=int(full * share) - 40)

    def sec(self, num: int, title_key: str) -> tuple[tk.Frame, tk.Frame]:
        o, b = card(self.left)
        o.pack(fill="x", pady=(0, 8))
        lbl = section(b, str(num), t(title_key))
        lbl.pack(fill="x", pady=(0, 4))
        self.sec_cards[title_key] = (o, lbl)
        g = tk.Frame(b, bg=C["card"])
        g.pack(fill="x")
        h = hint(b, "", wrap=600)
        self.section_hints[title_key] = h
        return b, g

    def field(self, grid: tk.Frame, row: int, col: int, name: str) -> None:
        p = self.pdefs[name]
        box = tk.Frame(grid, bg=C["card"])
        span = 3 if p.kind in WIDE_KINDS or name in WHOLE_ROW else 1
        box.grid(row=row, column=col, columnspan=span, sticky="w", padx=(0, 14), pady=3)
        val = self.values.get(name, p.default)
        unit = f" ({p.unit})" if p.unit else ""
        text = self.field_name(name)
        if p.kind == "bool":
            var = tk.BooleanVar(value=bool(coerce(p, val)))
            tick(box, text, var).pack(anchor="w", pady=(px(18), 0))
        else:
            tk.Label(box, text=text + unit, font=fnt(FONT, 8), fg=C["muted"], bg=C["card"], anchor="w").pack(anchor="w")
            if p.kind == "choice":
                labels = [choice_label(p, c) for c in p.choices]
                var = tk.StringVar(value=choice_label(p, val))
                width = max(8, min(42, max(len(x) for x in labels) + 2))
                ttk.Combobox(box, textvariable=var, values=labels, state="readonly", width=width).pack(anchor="w")
            elif p.kind == "file":
                var = tk.StringVar(value=str(val or ""))
                row_ = tk.Frame(box, bg=C["card"])
                row_.pack(anchor="w")
                button(row_, t("ui_browse"), lambda v=var, f=name.endswith("_dir"): self._browse(v, f), small=True).pack(side="right", padx=(6, 0))
                entry(row_, var, 48).pack(side="left")
            else:
                var = tk.StringVar(value=str(val))
                w = 10 if p.kind in ("int", "float", "supercell", "grid", "hkl") else 22
                entry(box, var, w).pack(anchor="w")
        var.trace_add("write", lambda *_a: self.schedule_refresh())
        self.vars[name] = var
        self.boxes[name] = box
        tips.give_tree(box, tips.setting(self.cid, name))

    def place_fields(self, grid: tk.Frame, names: tuple[str, ...] | list[str], per_row: int = 3) -> None:
        r = c = 0
        for name in names:
            if name not in self.pdefs or name in HIDDEN:
                continue
            p = self.pdefs[name]
            if p.kind in WIDE_KINDS and c:
                r, c = r + 1, 0
            self.field(grid, r, c, name)
            if p.kind in WIDE_KINDS:
                r, c = r + 1, 0
            else:
                c += 1
                if c >= per_row:
                    r, c = r + 1, 0

    def build_sections(self) -> None:
        listed: set[str] = set()
        n = 0
        for key, names in SECTIONS.get(self.cid, []):
            names = [x for x in names if x in self.pdefs]
            if not names and key != "ss_sec_analyses":
                continue
            n += 1
            b, g = self.sec(n, key)
            self.place_fields(g, names)
            self.sec_names[key] = names
            if "fix" in names:
                self._fix_tools(b)
            self.after_section(key, b, g)
            listed.update(names)
        rest = [p.name for p in self.params if p.name not in listed and p.name not in HIDDEN]
        if rest:
            n += 1
            b, g = self.sec(n, "ss_sec_other")
            self.place_fields(g, rest)
        if not self.params:
            o, b = card(self.left)
            o.pack(fill="x")
            label(b, t("ss_no_settings"), 10, wrap=600).pack(fill="x")
        self.extra_left()
        self.left.bind("<Configure>", lambda _e: self._reflow(), add="+")

    def after_section(self, key: str, body: tk.Frame, grid: tk.Frame) -> None:
        """Hook: add widgets under a section."""

    # ----------------------------------------------------------- fixed atoms
    def fix_structure(self) -> tuple[Any, str, int]:
        """The structure the fixing rule applies to, its kind and the axis of its layers."""
        return self.atoms, self.kind, self.vac_axis

    def fixed_now(self, v: dict) -> list[int]:
        """The atoms the calculation would fix with these settings (0-based, same rule as mlip_worker.apply_fix)."""
        from services.calculators import mlip_worker as w

        atoms, kind, axis = self.fix_structure()
        if atoms is None:
            return []
        try:
            return sorted(int(i) for i in (w.apply_fix(atoms.copy(), v.get("fix", "auto"), v.get("fix_value", "2"), kind, axis) or []))
        except Exception:
            return []

    def _fix_tools(self, body: tk.Frame) -> None:
        """Choose in 3D, and one line on what is usually fixed for this kind of structure."""
        self.btn_pick = button(body, t("ap_open"), self.pick_fixed, small=True)
        self.btn_pick.pack(anchor="w", pady=(2, 4))
        self.fix_why = autowrap(label(body, "", 9, color=C["muted"], wrap=600))
        self.fix_why.pack(fill="x")

    def pick_fixed(self):
        """The 3D window: shows the atoms fixed now and takes clicks. OK writes them as atom numbers."""
        from ui.workbench.atom_pick import AtomPickWindow, index_text

        atoms, kind, axis = self.fix_structure()
        if atoms is None:
            messagebox.showinfo(t("ap_title"), t("ap_no_structure"), parent=self)
            return None

        def use(indices) -> None:
            self.set_value("fix", "indices" if indices else "none")
            if indices:
                self.set_value("fix_value", index_text(indices))

        win = AtomPickWindow(self, atoms, self.fixed_now(self.raw()), axis, atoms.get_chemical_formula(), use, kind == "slab")
        win.bind("<Destroy>", lambda e: e.widget is win and self._grab_again(), add="+")
        return win

    def _grab_again(self) -> None:
        try:
            if self.winfo_exists():
                self.grab_set()
        except tk.TclError:
            pass

    def _refresh_fix(self, v: dict) -> None:
        if not hasattr(self, "fix_why"):
            return
        atoms, kind, _axis = self.fix_structure()
        self.btn_pick.configure(state="normal" if atoms is not None else "disabled")
        text = t(f"ss_fix_why_{kind}")
        if self.cid in ("neb", "ts"):
            text += " " + t("ss_fix_why_path")
        self.fix_why.configure(text=text)

    def extra_left(self) -> None:
        """Hook: extra cards after the sections."""

    def build_right(self) -> None:
        if self.PREVIEW:
            o, b = card(self.right, t("ss_preview"))
            o.pack(fill="x", pady=(0, 8))
            self.preview_box = b
        o, b = card(self.right, t("ss_summary"))
        o.pack(fill="x", pady=(0, 8))
        self.summary_box = b
        self.notes_box = tk.Frame(self.right, bg=C["bg"])
        self.notes_box.pack(fill="x")

    # --------------------------------------------------------------- values
    def raw(self) -> dict[str, Any]:
        out = dict(self.values)
        for name, var in self.vars.items():
            p = self.pdefs[name]
            if p.kind == "choice":
                lab = var.get()
                out[name] = next((c for c in p.choices if choice_label(p, c) == lab), p.default)
            elif p.kind == "bool":
                out[name] = bool(var.get())
            else:
                out[name] = var.get()
        return out

    def set_value(self, name: str, value: Any) -> None:
        if name in self.vars:
            p = self.pdefs[name]
            var = self.vars[name]
            var.set(choice_label(p, value) if p.kind == "choice" else (bool(value) if p.kind == "bool" else str(value)))
        else:
            self.values[name] = value
            self.schedule_refresh()

    def schedule_refresh(self) -> None:
        if not self._pending:
            self._pending = True
            self.after_idle(self.refresh)

    def switched_off(self) -> set[str]:
        """Hook: settings hidden for another reason than their own rule."""
        return set()

    def _place_boxes(self, names: list[str]) -> None:
        """The settings of a section side by side: three to a row, two or one where three would be cut off."""
        room = self.left.winfo_width() - 40
        for per_row in (3, 2, 1):
            cells, r, c = [], 0, 0
            for name in names:
                wide = self.pdefs[name].kind in WIDE_KINDS or name in WHOLE_ROW
                if (wide or name in NEW_ROW) and c:
                    r, c = r + 1, 0
                cells.append((name, r, c, wide))
                c += 1
                if wide or c >= per_row:
                    r, c = r + 1, 0
            cols = [max((self.boxes[n].winfo_reqwidth() + 14 for n, _r, k, w in cells if k == col and not w), default=0) for col in range(per_row)]
            if room < 200 or sum(cols) <= room:             # not shown yet, or it fits
                break
        for name, r, c, _w in cells:
            self.boxes[name].grid_configure(row=r, column=c)

    def _reflow(self) -> None:
        """Another width: lay the sections out again."""
        width = self.left.winfo_width()
        if abs(width - getattr(self, "_flow_width", 0)) < 8:
            return
        self._flow_width = width
        shown = getattr(self, "_visible", set(self.boxes))
        for names in self.sec_names.values():
            self._place_boxes([n for n in names if n in self.boxes and n in shown])
            for n in names:
                if n in self.boxes and n not in shown:
                    self.boxes[n].grid_remove()

    def _arrange(self, shown: set[str]) -> None:
        """The settings of the chosen method side by side without holes; a section with nothing to set is not shown."""
        if shown == self._shown:
            return
        self._shown = set(shown)
        for o, _lbl in self.sec_cards.values():
            o.pack_forget()
        n = 0
        for key, names in self.sec_names.items():
            names = [x for x in names if x in shown and x in self.boxes]
            if not names and key != "ss_sec_analyses":
                continue
            n += 1
            self._place_boxes(names)
            o, lbl = self.sec_cards[key]
            lbl.configure(text=f"{n} · {t(key)}")
            o.pack(fill="x", pady=(0, 8))

    def refresh(self) -> None:
        self._pending = False
        if not self.winfo_exists():
            return
        v = self.raw()
        sv = {k: str(x) for k, x in v.items()}
        shown = {name for name in self.boxes if self.pdefs[name].visible(sv, self.kind)} - self.switched_off()
        if self.cid in ("mc", "gcmc", "nve", "nvt", "npt"):
            self._arrange(shown)
        self._visible = shown
        for name, box in self.boxes.items():
            if name in shown:
                box.grid()
            else:
                box.grid_remove()
        self._refresh_fix(v)
        hints = self.hints(v)
        for key, h in self.section_hints.items():
            txt, level = hints.get(key, ("", "info"))
            if txt:
                fg, bg = {"info": (C["hint_fg"], C["hint_bg"]), "good": (C["good_fg"], C["good_bg"]),
                          "warn": (C["warn_fg"], C["warn_bg"])}[level]
                h.configure(text=txt, fg=fg, bg=bg)
                h.pack(fill="x", pady=(6, 0))
            else:
                h.pack_forget()
        for ch in self.summary_box.winfo_children():
            ch.destroy()
        for k, val in self.summary(v):
            r = tk.Frame(self.summary_box, bg=C["card"])
            r.pack(fill="x", pady=1)
            name = tk.Label(r, text=k, font=fnt(FONT, 9), fg=C["muted"], bg=C["card"], anchor="w")
            name.pack(side="left")
            says = tk.Label(r, text=decimals.shown(val), font=fnt(FONT, 9, "bold"), fg=C["text"], bg=C["card"], anchor="e", wraplength=260, justify="right")
            says.pack(side="right")
            r.bind("<Configure>", lambda e, name=name, says=says: says.configure(wraplength=max(100, e.width - name.winfo_reqwidth() - 10)), add="+")
        for ch in self.notes_box.winfo_children():
            ch.destroy()
        for txt in self.notes(v):
            hint(self.notes_box, txt, C["warn_fg"], C["warn_bg"], wrap=400).pack(fill="x", pady=(0, 6))
        if self.PREVIEW:
            self.update_preview(v)
        if self.history is not None:
            self.history.note()

    # ------------------------------------------------------- per-calc hooks
    def hints(self, v: dict) -> dict[str, tuple[str, str]]:
        out: dict[str, tuple[str, str]] = {}
        if "fix" in self.pdefs and self.atoms is not None:
            at, _k, _a = self.fix_structure()
            fixed = self.fixed_now(v)
            key = "ss_sec_fix_opt" if self.cid == "ads" else "ss_sec_fix"
            if at is not None and (self.cid != "ads" or self.kind != "bulk"):
                out[key] = (self.fixed_text(fixed, at), "warn" if fixed and len(fixed) == len(at) else "info")
        plane = self.plane_text(v) if self.cid == "surf" else ""
        if plane:
            out["ss_sec_surface"] = (plane, "warn")
        return out

    def plane_text(self, v: dict) -> str:
        """Which plane of the conventional cell the Miller indices mean, where the loaded cell is another one ("" where it is not)."""
        if self.kind != "bulk" or self.atoms is None:
            return ""
        from services.calculators.mlip_worker import crystal_axes, hkl_note

        if not hasattr(self, "_axes"):                              # looked up once per window
            self._axes = crystal_axes(self.atoms)
        hkl = parse_hkl(str(v.get("hkl", "1,1,1")))
        if not self._axes or self._axes["own"] or not hkl or not any(hkl):
            return ""
        plane, says = hkl_note(self.atoms, hkl)
        if says is None:
            return ""
        return t("ss_hkl_loaded", sg=self._axes["space_group"], h=" ".join(map(str, hkl)), c=" ".join(map(str, plane)))

    @staticmethod
    def fixed_text(fixed: list[int], atoms) -> str:
        """"→ 24 of 72 atoms fixed (1-24)": how many and which."""
        from ui.workbench.atom_pick import index_text

        text = t("ss_fixed_count", n=len(fixed), total=len(atoms))
        if fixed:
            nos = index_text(fixed)
            text += f" ({nos if len(nos) <= 60 else nos[:58] + '…'})"
        return text

    def structure_row(self) -> tuple[str, str]:
        if self.atoms is None:
            return t("ss_structure"), "—"
        return t("ss_structure"), f"{self.atoms.get_chemical_formula()} · {len(self.atoms)} {t('ui_atoms')} · {t('kind_' + self.kind)}"

    def summary(self, v: dict) -> list[tuple[str, str]]:
        rows = [self.structure_row()]
        if self.step is not None:
            rows.append((t("sw_input"), t(self.step.input_key, **self.step.input_kw)))
        if "optimizer" in v and "fmax" in v:
            rows.append((t("ss_optimizer_row"), f"{v.get('optimizer')} · fmax {v.get('fmax')} eV/Å"))
        if self.cid == "cell":
            mode = t("ss_cell_inplane") if self.kind == "slab" else t("ss_cell_full")
            rows.append((t("ss_cell_mode"), mode))
        if self.cid == "eos":
            rows.append((t("ss_calc_count"), str(int(_f(v.get("points"), 9)))))
            s = _f(v.get("strain_pct"), 2)
            rows.append((t("ss_volume_range"), f"±{s:g} % · ±{3 * s:.1f} % V"))
        if self.cid in ("freq", "ir") and self.atoms is not None:
            n = self._vib_atoms(v)
            nfree = int(_f(v.get("nfree", 2), 2))
            rows.append((t("ss_vib_atoms"), str(n)))
            rows.append((t("ss_calc_count"), str(3 * n * nfree + 1)))
        if self.cid == "vac" and self.atoms is not None:
            i = int(_f(v.get("index"), 1))
            sc = parse_supercell(str(v.get("supercell", "1x1x1")), allow_auto=False) or (1, 1, 1)
            if 1 <= i <= len(self.atoms):
                rows.append((t("ss_removed_atom"), f"{self.atoms[i - 1].symbol} {i}"))
            rows.append((t("ss_supercell_atoms"), str(len(self.atoms) * sc[0] * sc[1] * sc[2])))
        if self.cid == "surf":
            if self.kind == "bulk":
                hkl = parse_hkl(str(v.get("hkl")))
                rows.append((t("ss_surface"), f"({''.join(str(x) for x in hkl)}) · {v.get('layers')} {t('ss_layers')}" if hkl else "—"))
            rows.append((t("ss_formula"), "γ = (E_slab − n·E_bulk) / 2A"))
        if self.cid in ("mc", "gcmc"):
            n_fix = fixed_count(self.atoms, v.get("fix", "auto"), v.get("fix_value", "2"), self.kind, self.vac_axis) if self.cid == "mc" else 0
            n_calls, n_check, n_pts = mc_cost(self.cid, v, max(1, len(self.atoms) - n_fix) if self.atoms is not None else 1)
            if n_fix:
                rows.append((t("ss_fixed_atoms"), str(n_fix)))
            if self.cid == "gcmc":
                if len(gases := gas_phase(v)) > 1:
                    rows.append((t("ss_gcmc_gas"), " · ".join(gases)))
                rows.append((t("ss_gcmc_points"), str(n_pts)))
                p = self.pdefs["pressure_kind"]
                rows.append((t("ss_gcmc_mu"), choice_label(p, v.get("pressure_kind", "ideal"))))
            rows.append((t("ss_calls_estimate"), str(n_calls)))
            if n_check:
                rows.append((t("ss_check_calls"), str(n_check)))
        if self.cid == "ce":
            n = int(_f(v.get("n_train"), 0))
            rows.append((t("ss_calls_estimate"), str(n) if str(v.get("train_relax", "none")) == "none" else f"{n} × ≤100"))
        if self.cid == "sp":
            extras = self.panel.plan.extras
            rows.append((t("ss_outputs"), ", ".join(["E", "F", "σ"] + [t(f"calc_{c}") for c in extras])))
        return rows

    def notes(self, v: dict) -> list[str]:
        out = []
        if self.step is not None and self.step.input_key not in ("input_loaded", "input_builds_slab", "input_neb") and self.atoms is not None:
            out.append(t("ss_note_chain"))
        if self.cid == "cell" and self.kind == "slab":
            out.append(t("ss_note_cell_slab"))
        if self.cid == "surf" and self.kind == "slab" and not str(v.get("bulk_file", "")).strip():
            out.append(t("ss_note_surf_bulk"))
        if self.cid == "mc":
            out.append(t("ss_note_mc_" + str(v.get("method", "hmc"))))
            if str(v.get("method")) in ("hmc", "metropolis") and int(_f(v.get("n_chains"), 1)) < 2 and str(v.get("tempering")) != "on":
                out.append(t("ss_note_mc_chains"))
        if self.cid == "gcmc":
            out.append(t("ss_note_gcmc_cost"))
            from core.models.model_registry import dispersion_in_data

            if (getattr(self.panel, "d3", "none") in ("none", "", None)
                    and not dispersion_in_data(getattr(self.panel, "model", None), getattr(self.panel, "model_opts", None))):
                out.append(t("ss_note_gcmc_dispersion"))
            if self.kind == "slab" and _f(v.get("region_z_min"), 0) <= 0 and _f(v.get("region_z_max"), 1) >= 1:
                out.append(t("ss_note_gcmc_slab"))
            if self.kind == "slab" and _f(v.get("region_z_min"), 0) >= _f(v.get("region_z_max"), 1):
                out.append(t("pf_gcmc_region"))
            from core.workflow.preflight import _gcmc_mixture_problem

            wrong = _gcmc_mixture_problem(v)
            if wrong:
                out.insert(0, t(wrong))
        if self.cid == "ts" and not str(v.get("guess_file", "")).strip() and not (self.step and self.step.input_key == "input_ts_from_neb"):
            out.append(t("ss_note_ts_guess"))
        return out

    def _vib_atoms(self, v: dict) -> int:
        n = len(self.atoms)
        mode = str(v.get("indices", "auto"))
        if mode == "all":
            return n
        if mode == "list":
            from services.calculators.mlip_worker import parse_index_list

            try:
                return len(parse_index_list(v.get("index_list", ""), n))
            except Exception:
                return 0
        if mode == "adsorbate" or (mode == "auto" and "ads" in self.panel.plan.step_ids):
            ads = self.panel.params_for_step("ads").get("adsorbate", "O") if "ads" in self.panel.plan.step_ids else "O"
            return {"H": 1, "O": 1, "N": 1, "C": 1, "S": 1, "OH": 2, "H2O": 3, "CO": 2, "CO2": 3, "N2": 2, "NH3": 4, "CH4": 5,
                    "H2": 2, "O2": 2}.get(str(ads), 1)
        from services.calculators.mlip_worker import fixed_indices

        free = n - len(fixed_indices(self.atoms))
        return free or n

    def update_preview(self, v: dict) -> None:
        """Hook: redraw the preview."""

    # -------------------------------------------------------------- actions
    def _browse(self, var: tk.StringVar, folder: bool = False) -> None:
        path = filedialog.askdirectory(parent=self) if folder else filedialog.askopenfilename(parent=self, filetypes=FILE_TYPES)
        if path:
            var.set(path)

    def _defaults(self) -> None:
        d = defaults_for(self.cid, self.analyses)
        for name in self.vars:
            self.set_value(name, d.get(name, self.pdefs[name].default))
        for name in HIDDEN & set(self.pdefs):
            self.values[name] = d.get(name, "")
        self.refresh()

    def _ok(self) -> None:
        raw = self.raw()
        errors = validate_params(self.cid, raw, self.kind, self.analyses)
        if errors:
            lines = [f"• {t('p_' + name)}: {t(err)}" for name, err in errors]
            messagebox.showerror(t("ui_invalid"), "\n".join(lines), parent=self)
            return
        out = {}
        for p in self.params:
            val = raw.get(p.name, p.default)
            try:
                out[p.name] = coerce(p, val) if p.kind in ("int", "float", "bool") else val
            except (TypeError, ValueError):
                out[p.name] = val
        self.result = out
        self.destroy()

    def figure(self, w: float = 4.0, h: float = 3.4):
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
        from matplotlib.figure import Figure

        for ch in self.preview_box.winfo_children():
            ch.destroy()
        fig = Figure(figsize=(w, h), dpi=90, facecolor=C["card"])
        ax = fig.add_subplot(111)
        ax.set_facecolor(C["card"])                    # the preview follows the light / dark theme
        for sp in ax.spines.values():
            sp.set_color(C["line"])
        ax.tick_params(colors=C["muted"])
        for txt in (ax.xaxis.label, ax.yaxis.label, ax.title):
            txt.set_color(C["text"])
        cv = FigureCanvasTkAgg(fig, master=self.preview_box)
        cv.get_tk_widget().configure(bg=C["card"])
        cv.get_tk_widget().pack(fill="x")
        return fig, ax, cv


# --------------------------------------------------------------------- NEB
class NEBScreen(StepScreen):
    PREVIEW = True

    def __init__(self, *a, **kw) -> None:
        self._files: dict[str, Any] = {}
        super().__init__(*a, **kw)

    # the first row, "Initial structure", is filled in: the loaded structure or the step before. A file replaces it.
    def _chain_text(self) -> str:
        """What the path starts from when no file is chosen."""
        plan = self.panel.plan
        pos = plan.position("neb")
        for i in range((pos or 0) - 1, -1, -1):
            if plan.chain and plan.steps[i].id in ("cell", "opt", "npt", "nvt", "nve"):
                return t("ss_neb_from_step", n=i + 1, calc=t(f"calc_{plan.steps[i].id}"))
        name = getattr(self.panel, "active_structure_name", "") or ""
        return t("ss_neb_from_loaded", name=name) if name else t("ss_neb_from_none")

    def after_section(self, key: str, body: tk.Frame, grid: tk.Frame) -> None:
        if key != "ss_sec_structures":
            return
        self._is_text = self._chain_text()
        var = self.vars["initial_file"]
        if not var.get().strip():
            var.set(self._is_text)
        row = self.boxes["initial_file"].winfo_children()[-1]
        self.btn_is_back = button(row, t("ss_neb_is_back"), lambda: var.set(self._is_text), small=True)
        for name in ("initial_file", "final_file"):              # the two ends stand out from the optional guess
            self.boxes[name].winfo_children()[0].configure(font=fnt(FONT, 9, "bold"), fg=C["text"])

    def raw(self) -> dict[str, Any]:
        out = super().raw()
        if str(out.get("initial_file", "")).strip() == getattr(self, "_is_text", None):
            out["initial_file"] = ""
        return out

    def _defaults(self) -> None:
        super()._defaults()
        self.vars["initial_file"].set(self._is_text)

    def _read(self, path: str):
        path = str(path or "").strip()
        if not path or not Path(path).expanduser().exists():
            return None
        if path not in self._files:
            try:
                self._files[path] = load_atoms(str(Path(path).expanduser()))
            except Exception:
                self._files[path] = None
        return self._files[path]

    def _initial(self, v: dict):
        path = str(v.get("initial_file", "") or "").strip()
        return self._read(path) if path else self.atoms

    def _final(self, v: dict):
        return self._read(v.get("final_file", ""))

    def fix_structure(self) -> tuple[Any, str, int]:
        v = self.raw()
        if not str(v.get("initial_file", "") or "").strip():
            return self.atoms, self.kind, self.vac_axis
        from services.calculators.mlip_worker import detect_kind

        IS = self._initial(v)
        if IS is None:
            return None, self.kind, self.vac_axis
        kind, axis = detect_kind(IS)
        return IS, kind, axis if axis is not None else 2

    def refresh(self) -> None:
        super().refresh()
        if self.winfo_exists() and hasattr(self, "btn_is_back"):
            if str(self.raw().get("initial_file", "")).strip():
                self.btn_is_back.pack(side="left", padx=(6, 0))
            else:
                self.btn_is_back.pack_forget()

    def _compare(self, v: dict) -> tuple[str, str, list[tuple[int, float]]]:
        IS, FS = self._initial(v), self._final(v)
        if IS is None and str(v.get("initial_file", "") or "").strip():
            return t("ss_neb_is_unreadable"), "warn", []
        if FS is None:
            path = str(v.get("final_file", "")).strip()
            return (t("ss_neb_fs_missing") if not path else t("ss_neb_fs_unreadable")), "warn", []
        if IS is None:
            return t("ss_neb_fs_ok_n", n=len(FS)), "good", []
        if len(IS) != len(FS):
            return t("ss_neb_n_mismatch", a=len(IS), b=len(FS)), "warn", []
        if IS.get_chemical_symbols() != FS.get_chemical_symbols():
            return t("ss_neb_order_mismatch"), "warn", []
        if not np.allclose(IS.cell.array, FS.cell.array, atol=0.05):
            return t("ss_neb_cell_mismatch"), "warn", []
        from ase.geometry import find_mic

        dv, dl = find_mic(FS.positions - IS.positions, IS.cell, IS.pbc)
        order = np.argsort(dl)[::-1][:3]
        moved = [(int(i), float(dl[i])) for i in order if dl[i] > 0.05] or [(int(order[0]), float(dl[order[0]]))]
        txt = ", ".join(f"{IS[i].symbol} {i + 1} ({d:.2f} Å)" for i, d in moved)
        return t("ss_neb_fs_ok", n=len(IS), moved=txt), "good", moved

    def hints(self, v: dict) -> dict:
        out = super().hints(v)
        txt, level, moved = self._compare(v)
        out["ss_sec_structures"] = (txt, level)
        at, _kind, _axis = self.fix_structure()
        FS = self._final(v)
        if at is not None and FS is not None and level == "good" and "ss_sec_fix" in out:
            from services.calculators.mlip_worker import fixed_that_move

            bad = fixed_that_move(at, FS, self.fixed_now(v))
            if bad:                                          # a fixed atom that must move: the path cannot be right
                out["ss_sec_fix"] = (out["ss_sec_fix"][0] + "\n" + t("ss_neb_fixed_moves", what=", ".join(
                    f"{at[i].symbol} {i + 1}" for i in bad[:6])), "warn")
        n = int(_f(v.get("n_images"), 7))
        out["ss_sec_band"] = (t("ss_neb_band_hint", n=n, total=n + 2), "info")
        return out

    def summary(self, v: dict) -> list[tuple[str, str]]:
        n = int(_f(v.get("n_images"), 7))
        method = choice_label(self.pdefs["method"], v.get("method"))
        rows = [self.structure_row(), (t("sw_input"), t(self.step.input_key, **self.step.input_kw)) if self.step else ("", ""),
                (t("ss_neb_images"), str(n + 2)), (t("ss_neb_force_calls"), str(n)),
                (t("ss_neb_method"), f"{method} · {v.get('optimizer')}")]
        if str(v.get("initial_file", "") or "").strip():
            rows[1] = (t("sw_input"), t("input_neb_files"))
        at, kind, _axis = self.fix_structure()
        if at is not None:
            rows[0] = (t("ss_structure"), f"{at.get_chemical_formula()} · {len(at)} {t('ui_atoms')} · {t('kind_' + kind)}")
            rows.append((t("ss_fixed_atoms"), str(len(self.fixed_now(v)))))
        return [r for r in rows if r[0]]

    def notes(self, v: dict) -> list[str]:
        return super().notes(v) + [t("ss_note_mlip_barrier")]

    def update_preview(self, v: dict) -> None:
        IS, kind, axis = self.fix_structure()
        FS = self._final(v)
        if IS is None:
            return
        _, _, moved = self._compare(v)
        fig, ax, cv = self.figure()
        axis = axis if kind == "slab" else 2
        hl = {i: "#C0392B" for i, d in moved if d > 0.3}
        draw_top_view(ax, IS, axis, layers=3 if kind == "slab" else 0, highlight=hl)
        if FS is not None and moved:
            from ase.geometry import find_mic

            plane = [i for i in range(3) if i != axis]
            for i, d in moved:
                if d < 0.3:
                    continue
                dv, _ = find_mic((FS.positions[i] - IS.positions[i])[None, :], IS.cell, IS.pbc)
                p0 = IS.positions[i][plane]
                p1 = p0 + dv[0][plane]
                ax.scatter([p1[0]], [p1[1]], s=150, facecolors="none", edgecolors="#C0392B", linewidths=2, zorder=6)
                ax.annotate("", xy=p1, xytext=p0, arrowprops=dict(arrowstyle="->", color=C["blue"], lw=2), zorder=7)
        ax.set_title(t("ss_neb_preview_title"), fontsize=9)
        decimals.figure(fig)
        keep_layout(fig)
        cv.draw()


# ---------------------------------------------------------------- Adsorption
class AdsScreen(StepScreen):
    PREVIEW = True

    def __init__(self, *a, **kw) -> None:
        self.sites: list[dict] = []
        self.site_slab = None
        self.checked: set[str] = set()
        super().__init__(*a, **kw)
        pre = [s for s in str(self.values.get("selected_sites", "") or "").split(";") if s.strip()]
        self.checked = set(pre)
        self._find_sites(initial=True)
        self.history.reset()

    def state(self) -> dict:
        return {**super().state(), "#sites": (self.sites, self.site_slab, frozenset(self.checked))}

    def restore(self, state: dict) -> None:
        super().restore(state)
        self.sites, self.site_slab, checked = state["#sites"]
        self.checked = set(checked)
        self.site_msg.configure(text=t("ss_ads_found", n=len(self.sites)) if self.site_slab is not None else t("ss_ads_no_slab"))
        self._fill_sites()

    def after_section(self, key: str, body: tk.Frame, grid: tk.Frame) -> None:
        if key == "ss_sec_surface":
            src = t("ss_ads_src_bulk") if self.kind == "bulk" else t("ss_ads_src_slab", n=len(self.atoms) if self.atoms is not None else 0)
            label(body, src, 9, color=C["muted"], wrap=600).pack(fill="x", pady=(4, 0))
        if key == "ss_sec_sites":
            bar = tk.Frame(body, bg=C["card"])
            bar.pack(fill="x", pady=(6, 2))
            button(bar, t("ss_ads_find"), self._find_sites, small=True).pack(side="left")
            button(bar, t("ss_ads_all"), lambda: self._check_all(True), small=True).pack(side="left", padx=(6, 0))
            button(bar, t("ss_ads_none"), lambda: self._check_all(False), small=True).pack(side="left", padx=(6, 0))
            self.site_msg = label(bar, "", 9, color=C["blue"])
            self.site_msg.pack(side="left", padx=8)
            self.site_tree = ttk.Treeview(body, columns=("type", "nb"), show="tree headings", height=6, style="Kit.Treeview",
                                          selectmode="none")
            self.site_tree.heading("#0", text=t("ss_ads_site"))
            self.site_tree.heading("type", text=t("ss_ads_type"))
            self.site_tree.heading("nb", text=t("ss_ads_neighbours"))
            self.site_tree.column("#0", width=190)
            self.site_tree.column("type", width=90)
            self.site_tree.column("nb", width=140)
            fit_table(self.site_tree)
            self.site_tree.pack(fill="x")
            self.site_tree.bind("<Button-1>", self._on_site_click)
            label(body, t("ss_ads_sites_hint"), 8, color=C["muted"], wrap=600).pack(fill="x", pady=(4, 0))
        if key == "ss_sec_reference":
            self.ref_formula = hint(body, "", wrap=600)
            self.ref_formula.pack(fill="x", pady=(6, 0))

    def fix_structure(self) -> tuple[Any, str, int]:
        return self.site_slab, "slab", self.vac_axis if self.kind == "slab" else 2

    def _slab(self, v: dict):
        from services.calculators import mlip_worker as w

        if self.atoms is None:
            return None
        if self.kind == "bulk":
            hkl = parse_hkl(str(v.get("hkl", "1,1,1")))
            rep = parse_supercell(str(v.get("repeat", "2x2")), allow_auto=False, dims=2)
            layers = int(_f(v.get("layers"), 4))
            if hkl is None or rep is None or layers < 1:
                return None
            try:
                return w.build_slab(self.atoms, hkl, layers, _f(v.get("vacuum_a"), 12.0), rep)
            except Exception:
                return None
        return self.atoms.copy()

    def _find_sites(self, initial: bool = False) -> None:
        from services.calculators import mlip_worker as w

        v = self.raw()
        slab = self._slab(v)
        self.site_slab = slab
        if slab is None:
            self.sites = []
            self.site_msg.configure(text=t("ss_ads_no_slab"))
        else:
            axis = self.vac_axis if self.kind == "slab" else 2
            try:
                self.sites = w.find_sites(slab, "all", 200, axis)
            except Exception as exc:  # pragma: no cover - geometry edge cases
                self.sites = []
                self.site_msg.configure(text=str(exc))
            labels = [s["label"] for s in self.sites]
            if initial and self.checked:
                self.checked &= set(labels)
            if not self.checked:
                st = str(v.get("site_types", "all"))
                mx = int(_f(v.get("max_sites"), 6))
                auto = [s["label"] for s in self.sites if st == "all" or s["type"] == st][:mx]
                self.checked = set(auto)
            self.site_msg.configure(text=t("ss_ads_found", n=len(self.sites)))
        self._fill_sites()
        self.refresh()

    def _fill_sites(self) -> None:
        self.site_tree.delete(*self.site_tree.get_children())
        for k, s in enumerate(self.sites):
            name, _, nb = s["label"].partition(" ")
            self.site_tree.insert("", "end", iid=str(k), text=name, **row_mark(self.site_tree, s["label"] in self.checked), values=(s["type"], nb.strip("()")))
        self.site_tree.configure(height=max(3, min(10, len(self.sites))))

    def _on_site_click(self, e: tk.Event) -> str:
        iid = self.site_tree.identify_row(e.y)
        if iid:
            lab = self.sites[int(iid)]["label"]
            self.checked.symmetric_difference_update({lab})
            self._fill_sites()
            self.refresh()
        return "break"

    def _check_all(self, on: bool) -> None:
        self.checked = {s["label"] for s in self.sites} if on else set()
        self._fill_sites()
        self.refresh()

    def raw(self) -> dict[str, Any]:
        out = super().raw()
        if hasattr(self, "sites") and self.sites:
            labels = [s["label"] for s in self.sites if s["label"] in self.checked]
            out["selected_sites"] = ";".join(labels)
        return out

    def _ref_text(self, v: dict) -> str:
        from services.calculators.mlip_worker import REF_RECIPES

        name = str(v.get("adsorbate", "O"))
        if str(v.get("reference")) == "custom":
            ref = f"{_f(v.get('ref_energy')):g} eV"
        elif name in REF_RECIPES:
            ref = " ".join(f"{'+' if c > 0 else '−'} {abs(c):g}·E({m})" for m, c in REF_RECIPES[name].items()).lstrip("+ ")
            ref = f"[{ref}]"
        elif name == "file":
            ref = "E(" + t("ss_ads_gas_file") + ")"
        else:
            ref = f"E({name})"
        shown = name if name != "file" else "X"
        return f"E_ads = E({t('ss_ads_slab')}+{shown}) − E({t('ss_ads_slab')}) − {ref}"

    def refresh(self) -> None:
        super().refresh()
        if hasattr(self, "ref_formula") and self.winfo_exists():
            self.ref_formula.configure(text=self._ref_text(self.raw()))

    def hints(self, v: dict) -> dict:
        out = super().hints(v)
        if self.site_slab is not None:
            out["ss_sec_fix_opt"] = (self.fixed_text(self.fixed_now(v), self.site_slab), "info")
            if self.kind == "bulk":
                plane = self.plane_text(v)
                out["ss_sec_surface"] = (t("ss_ads_built", n=len(self.site_slab)) + ("\n" + plane if plane else ""), "warn" if plane else "info")
        elif self.kind == "bulk":
            out["ss_sec_surface"] = (t("ss_ads_no_slab"), "warn")
        return out

    def summary(self, v: dict) -> list[tuple[str, str]]:
        n = len([s for s in self.sites if s["label"] in self.checked]) if self.sites else int(_f(v.get("max_sites"), 6))
        from services.calculators.mlip_worker import REF_RECIPES

        name = str(v.get("adsorbate", "O"))
        gases = len(REF_RECIPES.get(name, {})) if str(v.get("reference")) != "custom" else 0
        if str(v.get("reference")) != "custom" and name not in REF_RECIPES:
            gases = 1
        rows = [self.structure_row()]
        if self.site_slab is not None:
            rows.append((t("ss_ads_slab_row"), f"{self.site_slab.get_chemical_formula()} · {len(self.site_slab)} {t('ui_atoms')}"))
        rows += [(t("ss_ads_sites_row"), str(n)), (t("ss_ads_relax_row"), t("ss_ads_relax_val", n=n, g=gases))]
        if "freq" in self.panel.plan.step_ids:
            rows.append((t("ss_ads_then"), t("ss_ads_then_freq")))
        return rows

    def notes(self, v: dict) -> list[str]:
        out = super().notes(v)
        if self.sites and not self.checked:
            out.append(t("ss_ads_none_checked"))
        if str(v.get("adsorbate")) == "O2":
            out.append(t("ss_note_o2"))
        return out

    def update_preview(self, v: dict) -> None:
        slab = self.site_slab
        if slab is None:
            return
        fig, ax, cv = self.figure(4.0, 3.6)
        axis = self.vac_axis if self.kind == "slab" else 2
        draw_top_view(ax, slab, axis, layers=2)
        colors = {"top": "#2459D6", "bridge": "#1E8E5A", "hollow": "#C0392B"}
        markers = {"top": "x", "bridge": "+", "hollow": "^"}
        for k, s in enumerate(self.sites):
            on = s["label"] in self.checked
            xy = s["xy"]
            ax.scatter([xy[0]], [xy[1]], marker=markers[s["type"]], s=90 if on else 40, c=colors[s["type"]], alpha=1.0 if on else 0.35,
                       zorder=8, linewidths=2 if on else 1)
            if on:
                ax.annotate(str(k + 1), xy, textcoords="offset points", xytext=(4, 4), fontsize=7, color=colors[s["type"]], zorder=9)
        ax.set_title(t("ss_ads_preview_title"), fontsize=9)
        decimals.figure(fig)
        keep_layout(fig)
        cv.draw()


# ------------------------------------------------------------------- Phonons
class PhononScreen(StepScreen):
    def _sc(self, v: dict):
        if self.atoms is None:
            return None
        sc = parse_supercell(str(v.get("supercell", "auto")), allow_auto=True)
        if sc == "auto":
            skip = self.vac_axis if self.kind == "slab" else None
            return auto_supercell(self.atoms, _f(v.get("min_length_a"), 10.0), skip)
        return sc

    def _path(self, v: dict) -> tuple[str, str]:
        if self.atoms is None:
            return "", ""
        try:
            pbc = [not (self.kind == "slab" and i == self.vac_axis) for i in range(3)]
            from ase.dft.kpoints import parse_path_string

            bp = self.atoms.cell.bandpath(npoints=10, pbc=pbc)
            lat = self.atoms.cell.get_bravais_lattice(pbc=pbc)
            segs = parse_path_string(bp.path)
            path = " | ".join(" – ".join("Γ" if x == "G" else x for x in seg) for seg in segs)
            from ui.workbench.results_window import lattice_name

            return lattice_name(lat.longname), path
        except Exception:
            return "", ""

    def hints(self, v: dict) -> dict:
        out = super().hints(v)
        sc = self._sc(v)
        if sc is not None and self.atoms is not None:
            n = len(self.atoms)
            out["ss_sec_supercell"] = (t("ss_phon_sc_hint", a=sc[0], b=sc[1], c=sc[2], n=n * sc[0] * sc[1] * sc[2], d=6 * n), "info")
        lat, path = self._path(v)
        if path:
            out["ss_sec_bandpath"] = (t("ss_phon_path_hint", lat=lat, path=path), "info")
        return out

    def summary(self, v: dict) -> list[tuple[str, str]]:
        rows = [self.structure_row()]
        sc = self._sc(v)
        if sc is not None:
            n = len(self.atoms)
            rows += [(t("ss_supercell_row"), f"{sc[0]}×{sc[1]}×{sc[2]} = {n * sc[0] * sc[1] * sc[2]} {t('ui_atoms')}"),
                     (t("ss_calc_count"), str(6 * n))]
        rows.append((t("ss_outputs"), t("ss_phon_outputs")))
        return rows

    def notes(self, v: dict) -> list[str]:
        out = super().notes(v) + [t("ss_note_phon_imag")]
        sc = self._sc(v)
        if sc is not None and len(self.atoms) * sc[0] * sc[1] * sc[2] > 500:
            out.append(t("ss_note_phon_big"))
        return out


class QHAScreen(PhononScreen):
    """Thermal expansion: phonons at several volumes, so the cost is that of the phonons times the number of volumes."""

    def hints(self, v: dict) -> dict:
        out = StepScreen.hints(self, v)
        nv = max(5, int(_f(v.get("points"), 7)))
        out["ss_sec_qha_volumes"] = (t("ss_qha_vol_hint", n=nv, a=f"{_f(v.get('vol_min_pct'), -3):+g}", b=f"{_f(v.get('vol_max_pct'), 6):+g}"), "info")
        sc = self._sc(v)
        if sc is not None and self.atoms is not None:
            n = len(self.atoms)
            out["ss_sec_supercell"] = (t("ss_qha_sc_hint", a=sc[0], b=sc[1], c=sc[2], n=n * sc[0] * sc[1] * sc[2], v=nv, d=6 * n, m=nv * 6 * n), "info")
        return out

    def summary(self, v: dict) -> list[tuple[str, str]]:
        rows = [self.structure_row()]
        sc = self._sc(v)
        if sc is not None:
            n = len(self.atoms)
            rows += [(t("ss_supercell_row"), f"{sc[0]}×{sc[1]}×{sc[2]} = {n * sc[0] * sc[1] * sc[2]} {t('ui_atoms')}"),
                     (t("ss_calc_count"), str(6 * n * max(5, int(_f(v.get("points"), 7)))))]
        rows.append((t("ss_outputs"), t("ss_qha_outputs")))
        return rows

    def notes(self, v: dict) -> list[str]:
        out = super().notes(v) + [t("ss_note_qha_valid")]
        if abs(_f(v.get("pressure_gpa"), 0.0)) > 1e-9:
            out.append(t("ss_note_qha_pressure"))
        return out


class BTEScreen(PhononScreen):
    """Thermal conductivity: the number of displaced supercells (after symmetry) decides the cost, so it is counted here before the start."""

    _counted: tuple | None = None

    def _cost(self, v: dict):
        """(supercell, second-order supercell, displaced supercells) or None."""
        if self.atoms is None:
            return None
        from services.calculators.mlip_worker import fc3_displacement_count

        sc = parse_supercell(str(v.get("supercell", "auto")), allow_auto=True)
        if sc == "auto":
            sc = auto_supercell(self.atoms, max(1.0, _f(v.get("min_length_a"), 8.0)))
        if sc is None:
            return None
        sc2 = tuple(max(a, b) for a, b in zip(sc, auto_supercell(self.atoms, max(0.1, _f(v.get("fc2_length_a"), 12.0)))))
        key = (sc, round(_f(v.get("pair_cutoff_a"), 0.0), 3))
        if self._counted is None or self._counted[0] != key:
            try:
                self._counted = (key, fc3_displacement_count(self.atoms, sc, key[1]))
            except Exception:
                return None
        return sc, sc2, self._counted[1]

    def hints(self, v: dict) -> dict:
        out = StepScreen.hints(self, v)
        c = self._cost(v)
        if c is not None:
            sc, sc2, n = c
            nat = len(self.atoms)
            text = t("ss_bte_count", n=n, m=nat * sc[0] * sc[1] * sc[2], a=sc[0], b=sc[1], c=sc[2])
            if sc2 != sc:
                text += t("ss_bte_count2", m=nat * sc2[0] * sc2[1] * sc2[2], a=sc2[0], b=sc2[1], c=sc2[2])
            out["ss_sec_bte_fc"] = (text, "info")
        out["ss_sec_bte_solve"] = (t("ss_bte_mesh_hint"), "info")
        out["ss_sec_bte_cost"] = (t("ss_bte_cost_hint"), "info")
        return out

    def summary(self, v: dict) -> list[tuple[str, str]]:
        rows = [self.structure_row()]
        c = self._cost(v)
        if c is not None:
            rows.append((t("ss_calc_count"), t("ss_bte_calls", n=c[2], m=len(self.atoms) * c[0][0] * c[0][1] * c[0][2])))
        rows.append((t("ss_outputs"), t("ss_bte_outputs")))
        return rows

    def notes(self, v: dict) -> list[str]:
        out = StepScreen.notes(self, v) + [t("ss_note_bte_model")]
        c = self._cost(v)
        if c is not None and c[2] > 1000:
            out.append(t("ss_note_bte_big", n=c[2]))
        if str(v.get("bte_solution")) == "rta":
            out.append(t("ss_note_bte_rta"))
        from services.calculators.mlip_worker import is_polar

        if self.atoms is not None and is_polar(self.atoms) and not str(v.get("born_file", "") or "").strip():
            out.append(t("ss_note_bte_polar"))
        return out


# ------------------------------------------------------------------------ MD
class MDScreen(StepScreen):
    def build_sections(self) -> None:
        seg = tk.Frame(self.left, bg=C["bg"])
        seg.pack(fill="x", pady=(0, 8))
        for cid in ("nve", "nvt", "npt"):
            on = cid == self.cid
            tk.Label(seg, text=cid.upper(), bg=C["sel"] if on else C["bg"], fg=C["text"] if on else C["muted"], font=fnt(FONT, 9, "bold"), padx=16, pady=4,
                     highlightbackground=C["sel_line"] if on else C["line"], highlightthickness=1).pack(side="left")
        label(seg, "  " + t(f"ss_md_{self.cid}_desc"), 9, color=C["muted"], bg=C["bg"]).pack(side="left")
        super().build_sections()

    # MSD and RDF: analyses of this MD's trajectory, switched on and off here. They belong to the last MD step of the workflow.
    def _is_last_md(self) -> bool:
        md = [s.id for s in self.panel.plan.steps if s.id in ("npt", "nvt", "nve")]
        return not md or md[-1] == self.cid

    def offered_analyses(self) -> list[str]:
        allowed = [a for a in ("msd", "rdf") if self.panel.capability_of(a).status != "no"]
        return allowed if self._is_last_md() else []

    def after_section(self, key: str, body: tk.Frame, grid: tk.Frame) -> None:
        if key != "ss_sec_analyses":
            return
        self.an_vars: dict[str, tk.BooleanVar] = {}
        self._species = None
        self._thermostat_mine = "thermostat" in self.panel.step_params.get(self.cid, {})
        bar = tk.Frame(body, bg=C["card"])
        bar.pack(fill="x", before=grid)
        for a in self.offered_analyses():
            var = tk.BooleanVar(value=a in self.analyses)
            tick(bar, t(f"calc_{a}"), var, self.on_analyses).pack(side="left", padx=(0, 14))
            self.an_vars[a] = var
        self.btn_analysis = button(bar, t("ss_an_saved"), self._open_analysis, small=True)
        self.btn_analysis.pack(side="right")

    def _open_analysis(self) -> None:
        go = getattr(self.panel, "on_open_analysis", None)
        if go is not None:
            try:
                self.grab_release()                                          # this window stays open with its settings; the analysis window needs the input
            except tk.TclError:
                pass
            go()

    def on_analyses(self) -> None:
        before = defaults_for(self.cid, self.analyses).get("thermostat")
        self.analyses = [a for a, var in self.an_vars.items() if var.get()]
        after = defaults_for(self.cid, self.analyses).get("thermostat")
        if after != before and not self._thermostat_mine and self.raw().get("thermostat") == before:
            self.set_value("thermostat", after)                              # not chosen by hand: the program's choice follows the MSD
        self.schedule_refresh()

    def state(self) -> dict:
        return {**super().state(), "#analyses": tuple(self.analyses)}

    def restore(self, state: dict) -> None:
        super().restore(state)
        self.analyses = list(state["#analyses"])
        for a, var in getattr(self, "an_vars", {}).items():
            var.set(a in self.analyses)

    def switched_off(self) -> set[str]:
        return {n for n in self.boxes for a in ("msd", "rdf") if n.startswith(a + "_") and a not in self.analyses}

    def _ok(self) -> None:
        super()._ok()
        if self.result is not None and "thermostat" in self.result and not self._thermostat_mine:
            if self.result["thermostat"] == defaults_for(self.cid, self.analyses).get("thermostat"):
                del self.result["thermostat"]                                # still the program's choice, so it may change with the analyses

    def _species_hint(self) -> str:
        """What the MSD will follow in this structure (same rule as the calculation)."""
        from services.calculators import mlip_worker as w

        if self.atoms is None:
            return ""
        text = str(self.raw().get("msd_molecules", "auto"))
        if self._species is None or self._species[0] != text:
            try:
                self._species = (text, w.find_species(self.atoms, w.species_asked(text)))
            except Exception:
                self._species = (text, ({}, []))
        found, frame = self._species[1]
        if not found:
            return t("ss_an_crystal")
        return t("ss_an_found", mols=", ".join(f"{len(g)} {k}" for k, g in sorted(found.items())), frame=t("ss_an_frame", n=len(frame)) if len(frame) else t("ss_an_no_frame"))

    def _natoms(self, v: dict) -> int:
        if self.atoms is None:
            return 0
        sc = parse_supercell(str(v.get("supercell", "1x1x1")), allow_auto=False) or (1, 1, 1)
        return len(self.atoms) * sc[0] * sc[1] * sc[2]

    def _times(self, v: dict) -> tuple[float, int, float]:
        steps = int(_f(v.get("steps"), 2000))
        dt = _f(v.get("timestep_fs"), 1.0)
        ps = steps * dt / 1000.0
        frames = steps // max(1, int(_f(v.get("traj_interval"), 10)))
        avg_ps = ps * (1 - min(0.95, max(0.0, _f(v.get("equil_fraction"), 0.5))))
        return ps, frames, avg_ps

    def hints(self, v: dict) -> dict:
        out = super().hints(v)
        if self.atoms is not None:
            out["ss_sec_system"] = (t("ss_md_atoms_hint", n=self._natoms(v), f=self.atoms.get_chemical_formula()), "info")
        ps, frames, avg = self._times(v)
        out["ss_sec_duration"] = (t("ss_md_ps", ps=f"{ps:g}"), "info")
        out["ss_sec_recording"] = (t("ss_md_frames", n=frames, avg=f"{avg:g}"), "info")
        if not self._is_last_md():
            out["ss_sec_analyses"] = (t("ss_an_last_only"), "info")
        elif self.analyses:
            from core.workflow.preflight import selection_problem

            bad = selection_problem(self.atoms, v, self.analyses) if self.atoms is not None else None
            lines = [t(f"pf_sel_{bad[0]}", what=bad[1])] if bad else []
            if "msd" in self.analyses:
                lines.append(self._species_hint())
            if "rdf" in self.analyses and not bad and v.get("rdf_pairs"):
                lines.append(t("ss_an_pairs"))
            out["ss_sec_analyses"] = ("\n".join(x for x in lines if x), "warn" if bad else "info")
        return out

    def summary(self, v: dict) -> list[tuple[str, str]]:
        ps, frames, _ = self._times(v)
        ens = self.cid.upper()
        if self.cid == "nvt":
            ens += f" ({choice_label(self.pdefs['thermostat'], v.get('thermostat'))})"
        elif self.cid == "npt":
            ens += f" ({choice_label(self.pdefs['barostat'], v.get('barostat'))})"
        rows = [self.structure_row(), (t("ss_md_ensemble"), ens), (t("ss_md_natoms"), str(self._natoms(v))),
                (t("ss_md_duration"), f"{ps:g} ps"), (t("ss_md_frames_row"), str(frames))]
        if self.cid != "nve":
            rows.append((t("p_temperature_k"), f"{_f(v.get('temperature_k')):g} K"))
        if self.cid == "npt":
            rows.append((t("p_pressure_bar"), f"{_f(v.get('pressure_bar')):g} bar"))
        if self.analyses:
            rows.append((t("ss_md_analysis_row"), ", ".join(t(f"calc_{a}") for a in self.analyses)))
        return rows

    def notes(self, v: dict) -> list[str]:
        out = super().notes(v)
        if self.cid == "npt" and self.kind == "slab":
            out.append(t("ss_note_npt_slab"))
        if "msd" in self.analyses:
            # seen: about 3 Å (9 Å²) of travel within the lag times of the fit, i.e. half of the frames kept x the end of the fit window
            _ps, _frames, avg = self._times(v)
            lag = avg * 0.5 * min(1.0, max(0.05, _f(v.get("msd_fit_end_pct"), 80.0) / 100))
            dt = max(1e-3, _f(v.get("timestep_fs"), 1.0))
            need = 9.0 / (6.0 * 0.1) * 1000.0 / dt * (avg / lag if lag else 1) / max(0.05, 1 - min(0.95, _f(v.get("equil_fraction"), 0.5)))      # D = 0.1 Å²/ps
            if lag and 9.0 / (6.0 * lag) * 1e-4 > 1e-5:
                nice = int(math.ceil(need / 10000.0) * 10000)
                out.append(t("ss_an_length", ps=f"{avg:.3g}", d=f"{9.0 / (6.0 * lag) * 1e-4:.0e}".replace("e-0", "e-"), n=f"{nice:,}".replace(",", " ")))
            if self.cid == "npt":
                out.append(t("pf_msd_npt"))
            if self.cid == "nvt" and str(v.get("thermostat")) in ("langevin", "andersen"):
                out.append(t("pf_msd_thermostat"))
        if _f(v.get("timestep_fs"), 1.0) > 2.0 and self.atoms is not None and "H" in self.atoms.get_chemical_symbols():
            out.append(t("ss_note_md_dt_h"))
        return out


# ------------------------------------------------------------------- Elastic
class GCMCScreen(StepScreen):
    """Gas mixtures: the share of the last gas follows from the others, and what the program settles itself is not asked."""

    def switched_off(self) -> set[str]:
        if not hasattr(self, "_has_water"):                         # a setting for the waters of a structure that has some
            from services.calculators.mlip_worker import find_water

            try:
                self._has_water = self.atoms is None or bool(find_water(self.atoms))
            except Exception:
                self._has_water = True
        return set() if self._has_water else {"existing"}

    def hints(self, v: dict) -> dict[str, tuple[str, str]]:
        out = super().hints(v)
        gases = gas_phase(v)
        if len(gases) > 1:
            from core.workflow.preflight import gcmc_rest

            rest = gcmc_rest(v)
            if rest is None or rest <= 0:
                out["ss_sec_gcmc_guest"] = (t("pf_gcmc_share"), "warn")
            else:
                out["ss_sec_gcmc_guest"] = (t("ss_gcmc_gas_hint", gas=" · ".join(gases), last=gases[-1].rsplit(" ", 2)[0]), "info")
            if str(v.get("pressure_kind")) == "pr" and not str(v.get("pr_kij", "")).strip():
                out["ss_sec_gcmc_reservoir"] = (t("ss_gcmc_kij_zero"), "info")
        return out


class ElasticScreen(StepScreen):
    def extra_left(self) -> None:
        o, b = card(self.left)
        o.pack(fill="x", pady=(0, 8))
        section(b, str(len([s for s in SECTIONS["elastic"]]) + 1), t("ss_sec_outputs")).pack(fill="x", pady=(0, 4))
        items = ("ss_el_out_2d",) if self.kind == "slab" else ("ss_el_out_cij", "ss_el_out_moduli", "ss_el_out_born", "ss_el_out_eng")
        for k in items:
            label(b, "• " + t(k), 9, wrap=600).pack(fill="x")
        if self.kind == "slab":
            hint(self.left, t("ss_el_2d_note"), C["warn_fg"], C["warn_bg"], wrap=600).pack(fill="x")

    def _count(self, v: dict) -> int:
        comps = 3 if self.kind == "slab" else 6
        return comps * int(str(v.get("points", "4")) or 4)

    def hints(self, v: dict) -> dict:
        out = super().hints(v)
        comps = 3 if self.kind == "slab" else 6
        npts = int(str(v.get("points", "4")) or 4)
        s = _f(v.get("strain_pct"), 1.0)
        levels = {2: [s], 4: [s / 2, s], 6: [s / 3, 2 * s / 3, s]}.get(npts, [s])
        lv = ", ".join(f"±{x:.2g} %" for x in levels)
        out["ss_sec_strain"] = (t("ss_el_count_hint", c=comps, p=npts, n=comps * npts, levels=lv), "info")
        return out

    def summary(self, v: dict) -> list[tuple[str, str]]:
        rows = [self.structure_row(), (t("ss_calc_count"), str(self._count(v)))]
        if self.step is not None:
            rows.append((t("sw_input"), t(self.step.input_key, **self.step.input_kw)))
        rows.append((t("ss_el_relax"), t("c_bool_True") if v.get("relax_ions") in (True, "True") else t("c_bool_False")))
        return rows


SCREENS: dict[str, type[StepScreen]] = {"neb": NEBScreen, "ads": AdsScreen, "phon": PhononScreen, "qha": QHAScreen, "bte": BTEScreen, "nve": MDScreen, "nvt": MDScreen,
                                        "npt": MDScreen, "elastic": ElasticScreen, "gcmc": GCMCScreen}
