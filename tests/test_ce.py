"""Cluster expansion + Monte Carlo with icet (Workbench step "ce", plan stage 10c).

The settings, the pre-run check and the message without icet are always checked. The fit and the Monte Carlo need icet:
either importable here or an icet Python in MLIP_ICET_PYTHON (or the program's icet environment); without it those
checks print SKIP. EMT stands in for an MLIP. Checks against known results for Au-Cu on a fixed fcc lattice:
* the cluster expansion reproduces the EMT energies (cross-validation error below 5 meV/site);
* canonical annealing at Cu3Au ends in L1_2: Warren-Cowley alpha_1 = -1/3 and the lowest-T energy equals the EMT energy
  of the L1_2 cell within a few meV/site; the heat capacity has its peak at the ordering temperature, not at the ends;
* semi-grand-canonical: a large negative / positive Delta mu empties / fills the lattice with Au;
* vacancies (X) are taken out before the model energy."""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import json, os, subprocess, sys, tempfile
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "calculators"))
import mlip_worker as w
from ase.build import bulk
from ase.calculators.emt import EMT

results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


# ---- always: parsing, settings, catalogue, pre-run check -----------------------------------------------------------------
check("substitutions: 'Cu: Cu, Au; O: O X' parsed", w._parse_species_map("Cu: Cu, Au; O: O X") == {"Cu": ["Cu", "Au"], "O": ["O", "X"]})
check("composition with a decimal comma", w._parse_value_map("Au: 0,25; Zr: 0.1") == {"Au": 0.25, "Zr": 0.1})
from core.workflow.step_params import validate_params, defaults_for
from core.workflow.calc_catalog import CALC_BY_ID, RUN_ORDER
from core.workflow.capability import PERIODIC_ONLY
d = dict(defaults_for("ce"))
check("settings: defaults validate (Cu: Cu, Au; canonical Au 0.25)", not validate_params("ce", d, "bulk") and d["mc_mode"] == "canonical", d)
check("settings: cutoff list '6; 4,5' -> two cutoffs", w.parse_numlist(d["cutoffs"]) == [6.0, 4.5])
check("catalogue: 'ce' in Dynamics, in the run order, periodic only",
      CALC_BY_ID["ce"].category == "dynamics" and "ce" in RUN_ORDER and "ce" in PERIODIC_ONLY)
from services.i18n.i18n import t
check("texts: calculation name and capability text in both languages",
      t("calc_ce", "tr") != "calc_ce" and t("cap_ce_ok", "en") != "cap_ce_ok" and t("p_train_relax", "tr") != t("p_relax", "tr"))

os.environ["MLIP_ICET_PYTHON"] = str(Path(tempfile.mkdtemp()) / "no_python_here")
import core.env_registry as er
check("env registry: icet Python follows MLIP_ICET_PYTHON", er.icet_python() == Path(os.environ["MLIP_ICET_PYTHON"]))
from core.models import model_registry as mr
from core.workflow.planner import build_plan
from core.workflow.preflight import run_preflight, StructureInfo, BLOCK, CONFIRM
mp = next(m for m in mr.MODELS if m.family == "MACE_MP")
plan = build_plan(["ce"], mp, "bulk")
info = StructureInfo("cu.cif", 1, "bulk", None, ("Cu",))


def keys(params, inf=info):
    return {(i.level, i.key) for i in run_preflight(plan, {"ce": params}, mp, {}, [inf]) if i.step == "ce"}


k0 = keys(dict(d))
check("pre-run: defaults pass; without icet a confirmation explains the optional install",
      not any(lv == BLOCK for lv, _k in k0) and ((CONFIRM, "pf_ce_icet") in k0 or er.icet_available()), k0)
check("pre-run: an element not in the structure blocks", (BLOCK, "pf_ce_subs_missing") in keys(dict(d, substitutions="Ti: Ti, Zr")))
check("pre-run: empty substitutions block", (BLOCK, "pf_ce_subs") in keys(dict(d, substitutions="Cu Au")))
check("pre-run: canonical MC without a composition blocks", (BLOCK, "pf_ce_composition") in keys(dict(d, mc_composition="")))
check("pre-run: semi-grand canonical needs no composition", (BLOCK, "pf_ce_composition") not in keys(dict(d, mc_mode="sgc", mc_composition="")))

# ---- without icet: a clear message, nothing else breaks ------------------------------------------------------------------
os.environ["MLIP_ICET_SUBPROCESS"] = "1"
spec = {"model_family": "EMT", "lang": "en"}
ctx = w.Ctx(spec, w.build_calculator(spec))
w.LANG = "en"
try:
    w.step_ce(ctx, bulk("Cu", "fcc", a=3.8), dict(d), "bulk", None, Path(tempfile.mkdtemp()))
    check("without icet: the step stops with an install message", False)
except RuntimeError as exc:
    check("without icet: the step stops with an install message", "icet is not installed" in str(exc) and "Install.bat" in str(exc), str(exc))
os.environ.pop("MLIP_ICET_SUBPROCESS", None)
os.environ.pop("MLIP_ICET_PYTHON", None)

# ---- with icet ---------------------------------------------------------------------------------------------------------------
icet_py = os.environ.get("MLIP_TEST_ICET_PYTHON") or str(er.icet_python())
have = w._icet_here() or Path(icet_py).exists()
if not have:
    print("SKIP icet is not installed here (set MLIP_TEST_ICET_PYTHON to an icet Python to run the fit and Monte Carlo checks)")
else:
    if not w._icet_here():
        os.environ["MLIP_ICET_PYTHON"] = icet_py
    tmp = Path(tempfile.mkdtemp())
    p = {"substitutions": "Cu: Cu, Au", "cutoffs": "6; 4,5", "n_train": 60, "enum_max_size": 4, "train_relax": "none",
         "fit_method": "ardr", "mc_mode": "canonical", "mc_composition": "Au: 0,25",
         "mc_temperatures": "1500; 1000; 800; 600; 500; 400; 300; 200", "mc_supercell": "6x6x6", "mc_sweeps": 150, "seed": 1}
    out = w.step_ce(ctx, bulk("Cu", "fcc", a=3.8, cubic=True), p, "bulk", None, tmp / "c")
    r = out["results"]
    f = r["fit"]
    check(f"fit: cross-validation error below 5 meV/site ({f['rmse_cv_mev']:.2f})", f["rmse_cv_mev"] < 5.0)
    check("fit: parent reduced to the 1-site fcc primitive cell; enumerated and random structures", r["n_primitive_sites"] == 1
          and r["n_enumerated"] > 0 and r["n_random"] > 0 and f["n_train"] == 60, r)
    rows = r["mc"]["rows"]
    a1 = rows[-1]["sro_first_shell"].get("Au_Cu")
    check(f"MC Cu3Au: Warren-Cowley alpha_1 at 200 K = -1/3 (L1_2) ({a1})", a1 is not None and abs(a1 + 1 / 3) < 0.02)
    def emt_site(a):
        a = a.copy()
        a.calc = EMT()
        return a.get_potential_energy() / len(a)
    l12 = bulk("Cu", "fcc", a=3.8, cubic=True)
    l12.symbols[0] = "Au"
    e_cu, e_au = emt_site(bulk("Cu", "fcc", a=3.8)), emt_site(bulk("Au", "fcc", a=3.8))
    e_l12 = emt_site(l12) - 0.75 * e_cu - 0.25 * e_au          # mixing energy, the quantity the expansion is fitted to
    ref = f.get("reference_ev_site") or {}
    check("fit: mixing energy relative to the pure end members (EMT pure Cu and Au)", f.get("mixing_energy")
          and abs(ref.get("Cu", 9) - e_cu) < 1e-6 and abs(ref.get("Au", 9) - e_au) < 1e-6, ref)
    e_low = r["mc"]["lowest_t_energy_ev_site"]
    check(f"MC Cu3Au: lowest-T mixing energy = EMT mixing energy of L1_2 within 3 meV/site ({e_low:.5f} vs {e_l12:.5f})", abs(e_low - e_l12) < 0.003)
    cv = [q["cv_kb_site"] for q in rows]
    k = int(np.argmax(cv))
    check(f"MC Cu3Au: heat capacity peaks between the ends ({rows[k]['temperature_k']:g} K)", 0 < k < len(rows) - 1, cv)
    check("MC: energy falls as the temperature falls", rows[0]["mean_energy_ev_site"] > rows[-1]["mean_energy_ev_site"])
    check("outputs: training set, model file, frames and the lowest-T structure",
          all(Path(x).exists() for x in out["files"]) and any(x.endswith("model.ce") for x in out["files"])
          and any(x.endswith("ce_mc_lowest_T.cif") for x in out["files"]))
    check("headline mentions the CV error", "CV error" in w.headline("ce", r))
    for dmu, lo, hi in ((-3.0, 0.0, 0.01), (3.0, 0.99, 1.0)):
        p2 = dict(p, mc_mode="sgc", mc_dmu=f"Au: {dmu}", mc_composition="", mc_temperatures="600", mc_sweeps=40, mc_supercell="2x2x2")
        o2 = w.step_ce(ctx, bulk("Cu", "fcc", a=3.8), p2, "bulk", None, tmp / f"sgc{dmu}")
        c = o2["results"]["mc"]["rows"][-1]["concentration"].get("Au")
        check(f"SGC: Delta mu(Au) = {dmu:+g} eV -> c(Au) in [{lo}, {hi}] ({c})", c is not None and lo <= c <= hi)
        check("SGC: a supercell narrower than twice the cutoff is enlarged and the user is told",
              o2["results"]["mc"]["supercell"][0] >= 6 and any("enlarged" in x for x in o2["warnings"]), o2["results"]["mc"]["supercell"])
    p3 = dict(p, substitutions="Cu: Cu, X", mc_mode="off", n_train=20, enum_max_size=3, cutoffs="5")
    o3 = w.step_ce(ctx, bulk("Cu", "fcc", a=3.6), p3, "bulk", None, tmp / "vac")
    from ase.io import read
    tr = read(str(tmp / "vac" / "ce_training.extxyz"), index=":")
    with_x = [a for a in tr if "X" in a.get_chemical_symbols() and a.get_chemical_symbols().count("X") < len(a)]
    check("vacancies: structures with X get a finite model energy per site (X removed for the model); no MC when off",
          with_x and all(np.isfinite(a.info["ce_energy_per_site"]) for a in with_x) and "mc" not in o3["results"])

print(f"\n{sum(ok for _, ok in results)}/{len(results)} passed")
sys.exit(0 if all(ok for _, ok in results) else 1)
