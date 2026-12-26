"""Diffusion from MD (stage 59): molecules and framework, removal of the drift, D of made-up paths whose D is known, the pairs of g(r),
the thermostat that comes with the MSD. No model and no window needed; the settings screen is checked when there is a display."""
import os
import sys
import tempfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
os.environ.setdefault("MLIP_STUDIO_ROOT", tempfile.mkdtemp())

import numpy as np
from ase import Atoms
from ase.build import bulk, molecule
from ase.geometry.rdf import get_rdf

from services.calculators import mlip_worker as w

w.log = lambda *a, **k: None
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra != "" and not cond) else ""))


# ---------------------------------------------------------------- a small frame with guests: MgO with a cavity, 8 CO2 and 4 water
L = 25.26
host = bulk("MgO", "rocksalt", a=4.21, cubic=True).repeat(6)
mid = np.linalg.norm(host.positions - L / 2, axis=1) > 10.8
host = host[mid]
rng = np.random.default_rng(3)
guests, at = [], [np.array([x, y, z]) for x in (-2.6, 2.6) for y in (-2.6, 2.6) for z in (-5.2, 0.0, 5.2)]
for k, c in enumerate(at):
    g = molecule("CO2" if k < 8 else "H2O")
    g.rotate(90 * rng.random(), rng.normal(size=3))
    g.positions += L / 2 + c - g.get_center_of_mass()
    guests.append(g)
mof = host.copy()
for g in guests:
    mof += g
sp, frame = w.find_species(mof)
check("molecules and framework are told apart", sorted(sp) == ["CO2", "H2O"] and len(sp["CO2"]) == 8 and len(sp["H2O"]) == 4 and len(frame) == len(host),
      {k: len(v) for k, v in sp.items()} | {"frame": len(frame)})
near = host.copy()
mg = near[[a.index for a in near if a.symbol == "Mg"]]
m0 = mg.positions[np.argmin(np.linalg.norm(mg.positions - L / 2, axis=1))]
u = (L / 2 - m0) / np.linalg.norm(L / 2 - m0)
near += Atoms("OCO", positions=[m0 + 2.3 * u, m0 + 3.46 * u, m0 + 4.62 * u])
sp, frame = w.find_species(near)
check("a CO2 that sits on a metal atom (Mg-O 2.3 Å) is still a guest", list(sp) == ["CO2"] and len(frame) == len(host), list(sp))
check("a crystal without guests is all framework", w.find_species(bulk("MgO", "rocksalt", a=4.21))[0] == {} and len(w.find_species(bulk("Cu"))[1]) == 1)
bao2 = Atoms("Ba2O4", scaled_positions=[[0, 0, 0], [0.5, 0.5, 0.5], [0, 0, 0.391], [0, 0, 0.609], [0.5, 0.5, 0.891], [0.5, 0.5, 0.109]], cell=[3.81, 3.81, 6.84], pbc=True)
check("a peroxide ion is part of its crystal, not a guest O2", w.find_species(bao2)[0] == {}, w.find_species(bao2))
gas = Atoms(cell=[30] * 3, pbc=True)
for k in range(5):
    m = molecule("CH3OH")
    m.positions += [4 + 5 * k, 15, 15]
    gas += m
gas.wrap()
sp, frame = w.find_species(gas)
check("a fluid has molecules and no framework, also across the cell boundary", list(sp) == ["CH3OH"] and len(sp["CH3OH"]) == 5 and not len(frame), list(sp))

# ---------------------------------------------------------------- D of paths that are made with a known D
P, D0, dt, nf = {"msd_fit_start_pct": 5, "msd_fit_end_pct": 30}, 3.0e-5, 100.0, 4000                   # cm2/s, fs between frames


def path(atoms, D, drift=np.zeros(3), spin=0.0, shake=0.05, seed=1):
    """Every molecule walks at random with D, turns about its centre of mass at random, the frame only shakes; everything drifts by ``drift`` per frame."""
    q = np.random.default_rng(seed)
    species, fr = w.find_species(atoms)
    out = np.repeat(atoms.positions[None], nf, 0) + 0.0
    out[:, fr] += q.normal(0, shake, (nf, len(fr), 3))
    m = atoms.get_masses()
    for mols in species.values():
        g = np.array(mols)                                                                                        # molecules x atoms
        mass = m[g][:, :, None]
        com = (atoms.positions[g] * mass).sum(1, keepdims=True) / mass.sum(1, keepdims=True)
        rel = atoms.positions[g] - com
        walk = np.cumsum(q.normal(0, np.sqrt(2 * D * 10 * dt), (nf, len(g), 1, 3)), 0)                          # 1 cm2/s = 10 Å2/fs
        for f in range(nf):
            if spin:                                                                                              # a random turn about a random axis (Rodrigues)
                v = q.normal(0, spin, (len(g), 1, 3))
                a = np.linalg.norm(v, axis=2, keepdims=True)
                k = v / a
                rel = rel * np.cos(a) + np.cross(np.broadcast_to(k, rel.shape), rel) * np.sin(a) + k * (rel * k).sum(2, keepdims=True) * (1 - np.cos(a))
            out[f, g] = com + walk[f] + rel
    return out + np.arange(nf)[:, None, None] * drift


many = host.copy()
for k in range(60):
    g = guests[k % 8].copy()                                                                                  # only the paths matter here, the molecules may overlap in space
    many += g
real_find, table = w.find_species, {}
n0 = len(host)
table["CO2"] = [np.arange(n0 + 3 * k, n0 + 3 * k + 3) for k in range(60)]
w.find_species = lambda a, extra=(): (table, np.arange(n0)) if len(a) == len(many) else real_find(a, extra)
times = np.arange(nf) * dt
run = lambda x, a=many, **k: w._msd(x, times, a.get_chemical_symbols(), {**P, **k}, "bulk", None, a)          # noqa: E731
still = run(path(many, D0))
d = still["per_molecule"]["CO2"]["D_cm2_s"]
check("random walk of 60 molecules: D = 3.0e-5 cm²/s comes back within 10 %", abs(d / D0 - 1) < 0.10, d)
turn = run(path(many, D0, spin=0.6))
check("molecules that also turn: the centre of mass gives the same D", abs(turn["per_molecule"]["CO2"]["D_cm2_s"] / D0 - 1) < 0.10, turn["per_molecule"]["CO2"]["D_cm2_s"])
only = run(path(many, 0.0, spin=0.6))
check("molecules that only turn: D of the molecule is 0, though the oxygens move",
      abs(only["per_molecule"]["CO2"]["D_cm2_s"]) < 1e-3 * D0 and max(only["per_molecule"]["CO2"]["msd_a2"]) < 0.02 and only["per_element"]["O"]["msd_a2"][-1] > 0.05,
      (only["per_molecule"]["CO2"]["D_cm2_s"], only["per_element"]["O"]["msd_a2"][-1]))
x = path(many, D0, spin=0.6)
drift = np.array([0.016, -0.008, 0.012])
moved = run(x + np.arange(nf)[:, None, None] * drift)
check("a steady drift of everything (86 Å over the run) changes nothing, and the size of the drift is given",
      abs(moved["per_molecule"]["CO2"]["D_cm2_s"] / turn["per_molecule"]["CO2"]["D_cm2_s"] - 1) < 1e-3 and moved["reference"] == "framework"
      and abs(moved["drift_removed_a"] - np.linalg.norm(drift) * (nf - 1)) < 0.05, (moved["per_molecule"]["CO2"]["D_cm2_s"], moved["drift_removed_a"]))
raw = w._msd(x + np.arange(nf)[:, None, None] * drift, times, many.get_chemical_symbols(), P, "bulk", None)
check("without the removal the same path gives a wrong value (the check is not empty)", raw["D_cm2_s"] > 2 * moved["D_cm2_s"], (raw["D_cm2_s"], moved["D_cm2_s"]))
fixed = many.copy()
from ase.constraints import FixAtoms
fixed.set_constraint(FixAtoms(range(n0)))
y = path(many, D0, shake=0.0)
r_fix, r_free = run(y, fixed), run(y)
check("a frame held fixed: nothing is subtracted, same D", r_fix["reference"] == "fixed" and "drift_removed_a" not in r_fix
      and abs(r_fix["per_molecule"]["CO2"]["D_cm2_s"] / r_free["per_molecule"]["CO2"]["D_cm2_s"] - 1) < 1e-6, r_fix["reference"])
sel = run(y, msd_molecules="H2O")
check("a molecule that is not there is reported, the rest is computed", sel["per_molecule"] == {} and "H2O" in sel["molecule_error"] and sel["D_cm2_s"] is not None, sel.get("molecule_error"))
w.find_species = real_find
fl = Atoms("Li150", positions=rng.random((150, 3)) * 200, cell=[200] * 3, pbc=True)
z = path(fl, D0) + np.arange(nf)[:, None, None] * drift
r = w._msd(z, times, fl.get_chemical_symbols(), P, "bulk", None, fl)
check("a fluid without a framework: the drift of the whole system is removed", r["reference"] == "all" and abs(r["per_element"]["Li"]["D_cm2_s"] / D0 - 1) < 0.08, r["per_element"]["Li"]["D_cm2_s"])
one = molecule("H2O")
one.set_cell([20] * 3)
one.center()
r = w._msd(path(one, D0), times, one.get_chemical_symbols(), P, "molecule", None, one)
check("one molecule alone keeps its own motion", r["reference"] == "none" and r["per_molecule"]["H2O"]["msd_a2"][-1] > 1.0, r["reference"])
q = rng.normal(size=(120, 7, 3)).cumsum(0) + 1e4
direct = np.array([((q[m:] - q[:120 - m]) ** 2).mean(1).mean(0) for m in range(60)])
check("MSD by Fourier transform equals the direct sum", np.allclose(w.msd_curve(q, 60), direct, atol=1e-6), np.abs(w.msd_curve(q, 60) - direct).max())
check("a long curve is stored with fewer points, the fit uses all", len(turn["lag_fs"]) == len(turn["msd_a2"]) <= w.MSD_POINTS + 1 and turn["lag_fs"][1] == 2 * dt, len(turn["lag_fs"]))
try:
    from core.analysis import REGISTRY
    from core.analysis.trajectory import Trajectory
    fr = [Atoms(mof.numbers, positions=p_, cell=mof.cell, pbc=True) for p_ in (path(mof, D0, spin=0.6)[:1500] + np.arange(1500)[:, None, None] * drift)]
    [f.wrap() for f in fr]
    v = REGISTRY["diffusion"].run(Trajectory(fr, dt), {**REGISTRY["diffusion"].defaults(), "fit_from": 5, "fit_to": 30, "skip": 0}, lambda _x: None)
    b_ = w._msd(Trajectory(fr, dt).unwrapped(), times[:1500], mof.get_chemical_symbols(), P, "bulk", None, mof)
    check("the analysis window gives the same D for the molecules of a saved trajectory", {"CO2", "H2O"} <= set(v.values)
          and abs(v.values["CO2"]["D_cm2_s"] / b_["per_molecule"]["CO2"]["D_cm2_s"] - 1) < 0.02, (v.values.get("CO2"), b_["per_molecule"]["CO2"]["D_cm2_s"]))
except ImportError as exc:
    check("analysis package", False, exc)

# ---------------------------------------------------------------- warnings
m_ = {"lag_fs": [float(k) for k in range(50)], "msd_a2": [0.05] * 50, "per_element": {}, "per_molecule": {"CO2": {"msd_a2": [0.2 * k for k in range(50)]}}}
check("a guest that moves in a still frame gives no false warning", not w.msd_check(m_, {}, "Bussi"), w.msd_check(m_, {}, "Bussi"))
m_["per_molecule"]["CO2"]["msd_a2"] = [0.3] * 50
check("a guest that stays where it is: told by name", any("CO2" in s for s in w.msd_check(m_, {}, "Bussi")))
check("MSD from NPT: warned, from NVT not", any("NPT" in s for s in w.msd_check(m_, {}, "MTK", [100.0, 101.0, 99.0])) and not any("NPT" in s for s in w.msd_check(m_, {}, "Bussi")))
f0 = mof.positions.copy()
f1 = f0.copy()
c_ = w.find_species(mof)[0]["CO2"][0]
f1[c_[1]] += 3.0
who = {"per_molecule": {"CO2": {}, "H2O": {}}}
check("a molecule that broke up is noticed", w.molecules_intact(mof, [f0, f1], who) == ["CO2"] and w.molecules_intact(mof, [f0, f0], who) == [], w.molecules_intact(mof, [f0, f1], who))

# ---------------------------------------------------------------- pairs of g(r)
g = w.rdf_groups(mof, "Mg-O(H2O); mg - o; O(çerçeve)-O(CO2)")
check("pairs: an element, the element of a molecule, of the framework", [q_[0] for q_ in g] == ["Mg-O(H2O)", "Mg-O", "O(framework)-O(CO2)"] and len(g[0][2]) == 4 and len(g[2][2]) == 16,
      [(q_[0], len(q_[1]), len(q_[2])) for q_ in g])
mine, r_ = w.pair_rdf(mof, 8.0, 80, g[1][1], g[1][2])
ase_, r2 = get_rdf(mof, 8.0, 80, elements=(12, 8))
check("g(r) of an element pair equals ASE's", np.allclose(mine, ase_, atol=1e-9) and np.allclose(r_, r2), np.abs(mine - ase_).max())
nw, nc, nh = (len(g_) for g_ in (g[0][2], g[2][2], np.nonzero(np.array(host.get_chemical_symbols()) == "O")[0]))
parts = [w.pair_rdf(mof, 8.0, 80, g[0][1], idx)[0] * len(idx) for idx in (g[0][2], w.rdf_groups(mof, "Mg-O(CO2)")[0][2], w.rdf_groups(mof, "Mg-O(framework)")[0][2])]
check("the parts (water, CO2, frame) add up to Mg-O", np.allclose(sum(parts) / (nw + nc + nh), mine, atol=1e-9))
errs = []
for text in ("Mg", "Mg-Xe", "Mg-O(CH4)", "Mg-O(", "Mg-C(H2O)"):
    try:
        w.rdf_groups(mof, text)
        errs.append(None)
    except w.SelectionError as exc:
        errs.append(exc.kind)
check("wrong pairs are explained", errs == ["syntax", "element", "molecule", "syntax", "element"], errs)
out = w._rdf([mof], {"rdf_rmax": 6, "rdf_pair_list": "Mg-O(su)"})
check("only the pairs asked for are computed", list(out["partials"]) == ["Mg-O(H2O)"], list(out.get("partials", {})))
check("more than 10 element pairs: those left out are named", len(w._rdf([Atoms("HCNOTi", positions=np.eye(5, 3) * 3, cell=[12] * 3, pbc=True)], {})["left_out"]) == 5)

# ---------------------------------------------------------------- a real MD step
from ase.calculators.emt import EMT
ctx = w.Ctx({"model_family": "T"}, EMT())
cu = bulk("Cu", cubic=True).repeat(2)
np.random.seed(0)
r = w.step_md(ctx, cu.copy(), {"steps": 60, "traj_interval": 2, "thermostat": "bussi"}, "bulk", None, Path(tempfile.mkdtemp()), "nvt", ("msd", "rdf"))
check("MD of a crystal: no molecules, the whole system is the reference, no thermostat warning", r["results"]["msd"]["reference"] == "all" and not r["results"]["msd"]["per_molecule"]
      and not any("Langevin" in s for s in r["warnings"]), r["warnings"])
c2 = cu.copy()
c2.set_constraint(FixAtoms([0]))
real_md = w._md_dynamics


def refuses(atoms, ens, p_, *a):                                         # older ASE versions: this thermostat does not take fixed atoms
    if p_.get("thermostat") == "nose_hoover":
        raise NotImplementedError
    return real_md(atoms, ens, p_, *a)


w._md_dynamics = refuses
r = w.step_md(ctx, c2, {"steps": 20, "traj_interval": 2, "thermostat": "nose_hoover"}, "bulk", None, Path(tempfile.mkdtemp()), "nvt", ("msd",))
check("a thermostat that refuses fixed atoms, with an MSD: Bussi takes over, not Langevin", r["results"]["thermostat"] == "Bussi", r["results"]["thermostat"])

# ---------------------------------------------------------------- the plan and the settings
from core.models.model_registry import get_model
from core.workflow.calc_catalog import CALC_BY_ID, CATEGORIES
from core.workflow.planner import build_plan
from core.workflow.preflight import BLOCK, CONFIRM, StructureInfo, run_preflight
from core.workflow.step_params import defaults_for

mp = get_model("MACE_MP:medium-mpa-0")
check("the MD that comes with an MSD uses Bussi; without an MSD the default stays Langevin", defaults_for("nvt", ["msd"])["thermostat"] == "bussi" and defaults_for("nvt", ["rdf"])["thermostat"] == "langevin")
check("groups: MD, sampling, trajectory analysis", [CALC_BY_ID[c].category for c in ("nvt", "gcmc", "ce", "mc", "msd", "rdf")] == ["dynamics", "sampling", "sampling", "sampling", "trajectory", "trajectory"]
      and {"dynamics", "sampling", "trajectory"} <= set(CATEGORIES))
p = build_plan(["gcmc", "msd"], mp, "bulk")
check("MSD next to GCMC: an MD is added and says why; the GCMC step gets no MSD", [s.id for s in p.steps] == ["nvt", "gcmc"] and p.steps[0].analyses == ["msd"] and not p.steps[1].analyses
      and p.steps[0].why_key == "why_md_no_time", [(s.id, s.why_key) for s in p.steps])
f = Path(tempfile.mkdtemp()) / "mof.extxyz"
mof.write(f)
info = [StructureInfo(str(f), len(mof), "bulk", None, tuple(mof.get_chemical_symbols()))]


def issues(calcs, **kw):
    pl = build_plan(calcs, mp, "bulk")
    return {(i.level, i.key) for i in run_preflight(pl, {s.id: {**defaults_for(s.id, s.analyses), **kw} for s in pl.steps}, mp, {}, info)}


check("before the run: MSD from NPT only and a hand-picked Langevin are pointed out",
      (CONFIRM, "pf_msd_npt") in issues(["npt", "msd"]) and (CONFIRM, "pf_msd_thermostat") in issues(["nvt", "msd"], thermostat="langevin")
      and not {k for _l, k in issues(["nvt", "msd"])} & {"pf_msd_npt", "pf_msd_thermostat"})
check("before the run: a pair or a molecule that is not there stops the start", (BLOCK, "pf_sel_element") in issues(["nvt", "rdf"], rdf_pair_list="Mg-Xe")
      and (BLOCK, "pf_sel_molecule") in issues(["nvt", "msd"], msd_molecules="CH4") and not [k for lv, k in issues(["nvt", "msd", "rdf"], rdf_pair_list="Mg-O(H2O)", msd_molecules="CO2") if lv == BLOCK])

# ---------------------------------------------------------------- the settings screen
try:
    import tkinter as tk
    root = tk.Tk()
except Exception as exc:
    root = None
    print("SKIP window:", exc)
if root is not None:
    from services.i18n import i18n
    from ui.workbench.compute_panel import ComputeSetupPanel
    from ui.workbench.step_screens import StepScreen

    for lang in ("tr", "en"):
        i18n.set_language(lang, persist=False)
        panel = ComputeSetupPanel(root)
        panel.pack()
        panel.set_structure("mof", str(f))
        panel.set_selection(["nvt"])
        opened = []
        panel.on_open_analysis = lambda: opened.append(1)
        scr = StepScreen.create(root, panel, "nvt", panel.plan.steps[0])
        root.update()
        check(f"[{lang}] MD settings without analyses: Langevin, analysis settings hidden", scr.raw()["thermostat"] == "langevin" and not scr.boxes["msd_fit_start_pct"].winfo_ismapped())
        scr.an_vars["msd"].set(True)
        scr.an_vars["rdf"].set(True)
        scr.on_analyses()
        root.update()
        text = " ".join(h.cget("text") for h in scr.section_hints.values())
        check(f"[{lang}] ticking MSD and RDF there shows their settings, takes Bussi and names the molecules found", scr.raw()["thermostat"] == "bussi" and scr.boxes["msd_fit_start_pct"].winfo_ismapped()
              and scr.boxes["rdf_pair_list"].winfo_ismapped() and "8 CO2" in text and "4 H2O" in text, text)
        scr.btn_analysis.invoke()
        check(f"[{lang}] the saved-trajectory button leads to the analysis window", opened == [1])
        check(f"[{lang}] and the settings stay open", scr.winfo_exists())
        scr._ok()
        panel.apply_editor_result("nvt", scr)
        check(f"[{lang}] OK keeps the choice in the setup; the thermostat stays the program's choice", set(panel.selected) == {"nvt", "msd", "rdf"} and "thermostat" not in panel.step_params["nvt"], (panel.selected, panel.step_params))
        panel.set_selection(["msd"])
        panel.step_params.clear()
        step = panel.plan.steps[0]
        scr = StepScreen.create(root, panel, step.id, step)
        scr.set_value("thermostat", "langevin")
        root.update()
        scr._ok()
        panel.apply_editor_result(step.id, scr)
        check(f"[{lang}] a thermostat picked by hand stays", panel.get_job_spec()["steps"][0]["params"]["thermostat"] == "langevin")
        scr = StepScreen.create(root, panel, step.id, step)
        scr.an_vars["msd"].set(False)
        scr.on_analyses()
        scr._ok()
        panel.apply_editor_result(step.id, scr)
        check(f"[{lang}] unticking the last analysis keeps the MD step", panel.plan.step_ids == ["nvt"] and not panel.plan.steps[0].analyses, panel.plan.step_ids)
        panel.set_selection(["npt", "nvt", "msd"])
        first = next(s for s in panel.plan.steps if s.id == "npt")
        scr = StepScreen.create(root, panel, "npt", first)
        check(f"[{lang}] an MD step that is not the last one has no boxes, only a note", not scr.an_vars)
        scr.destroy()
        panel.destroy()
    root.destroy()

bad = [n for n, k in results if not k]
print(f"{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
