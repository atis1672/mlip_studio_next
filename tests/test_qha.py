"""Thermal expansion, quasi-harmonic approximation (stage 68): the solver against an independent minimisation of a model crystal, the step
against phonopy's numbers for copper (ASE's EMT), the shape of a hexagonal cell at fixed volume, the warnings, the plan and the texts.
Needs only ase, numpy, scipy (and spglib)."""
import os, sys, tempfile
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "calculators"))
import mlip_worker as w
from ase import units
from ase.build import bulk
from ase.calculators.emt import EMT
from ase.filters import FrechetCellFilter
from ase.optimize import BFGS
from scipy.optimize import minimize_scalar

w.log = lambda *a, **k: None
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (str(extra) and not cond) else ""), flush=True)


ctx = lambda: w.Ctx({"model_family": "TEST"}, EMT())  # noqa: E731
tmp = lambda: Path(tempfile.mkdtemp())  # noqa: E731

# ---- the solver: a crystal of Einstein oscillators whose frequencies follow a constant Grüneisen parameter --------------------------------
V0, B0, G0, W0 = 20.0, 100 * units.GPa, 1.8, 0.030                  # Å³, eV/Å³, -, eV
e_v = lambda v: 0.5 * B0 * V0 * np.log(v / V0) ** 2  # noqa: E731
w_v = lambda v: W0 * (v / V0) ** (-G0)  # noqa: E731


def model(v, T):
    x = w_v(v) / (units.kB * T)
    n = 1 / (np.exp(x) - 1)
    return 3 * (w_v(v) / 2 + units.kB * T * np.log(1 - np.exp(-x))), 3 * units.kB * (x * n - np.log(1 - np.exp(-x))), 3 * units.kB * x ** 2 * np.exp(x) * n ** 2


temps = np.arange(0.0, 1001.0, 10.0)
Vs = V0 * np.linspace(0.97, 1.06, 9)
F, S, C = (np.array([[(1.5 * w_v(v), 0.0, 0.0)[k] if T == 0 else model(v, T)[k] for T in temps] for v in Vs]) for k in range(3))
for press in (0.0, 5.0):
    P = press * units.GPa
    grid = V0 * np.linspace(0.90, 1.0, 9) if press else Vs
    if press:
        F, S, C = (np.array([[(1.5 * w_v(v), 0.0, 0.0)[k] if T == 0 else model(v, T)[k] for T in temps] for v in grid]) for k in range(3))
    sol = w.qha_solve(grid, e_v(grid), temps, F, S, C, P)
    vmin = lambda T: minimize_scalar(lambda v: e_v(v) + model(v, T)[0] + P * v, bounds=(0.85 * V0, 1.1 * V0), method="bounded", options={"xatol": 1e-11}).x  # noqa: E731
    dv = da = db = dc = 0.0
    for T in (100.0, 300.0, 600.0, 900.0):
        j = int(round(T / 10))
        v = vmin(T)
        a = (vmin(T + 1) - vmin(T - 1)) / 2 / v
        f = lambda y, T=T: e_v(y) + model(y, T)[0]  # noqa: E731
        b = v * (f(v + 0.02) - 2 * f(v) + f(v - 0.02)) / 0.02 ** 2
        cp = model(v, T)[2] + a * a * b * v * T
        dv, da, db, dc = max(dv, abs(sol["v"][j] / v - 1)), max(da, abs(sol["alpha"][j] / a - 1)), max(db, abs(sol["b"][j] / b - 1)), max(dc, abs(sol["cp"][j] / cp - 1))
    check(f"model crystal at {press:g} GPa: V, alpha, B and C_p as from a direct minimisation of the free energy", dv < 3e-5 and da < 5e-3 and db < 5e-3 and dc < 1e-3, (dv, da, db, dc))
    check(f"model crystal at {press:g} GPa: the Grüneisen parameter put in comes back", abs(sol["gamma"][60] - G0) < 0.01, sol["gamma"][60])
    ds = np.gradient(sol["s"], sol["t"])
    check(f"model crystal at {press:g} GPa: C_p = T dS/dT along the equilibrium volume", np.max(abs(sol["t"][20:-1] * ds[20:-1] / sol["cp"][20:-1] - 1)) < 5e-3, np.max(abs(sol["t"][20:-1] * ds[20:-1] / sol["cp"][20:-1] - 1)))
short = w.qha_solve(V0 * np.linspace(0.97, 1.01, 7), e_v(V0 * np.linspace(0.97, 1.01, 7)), temps,
                    *(np.array([[(1.5 * w_v(v), 0.0, 0.0)[k] if T == 0 else model(v, T)[k] for T in temps] for v in V0 * np.linspace(0.97, 1.01, 7)]) for k in range(3)))
check("the results end where the minimum leaves the volumes computed (no extrapolation without limit)", len(short["t"]) < len(temps) and short["v"].max() <= 1.01 * V0 * 1.021, (len(short["t"]), short["v"].max()))

# ---- the step: copper with EMT. phonopy 4.16.0 with the same settings (own displacements, own force constants, its PhonopyQHA) gives, at
# 300 K, V = 11.798052 Å³, alpha_V = 62.4252e-6 1/K, B_T = 121.302 GPa, C_p = 24.510 J/(mol K), gamma = 2.2895
cu = bulk("Cu")
cu.calc = EMT()
BFGS(FrechetCellFilter(cu), logfile=None).run(fmax=1e-6)
d = tmp()
r = w.step_qha(ctx(), cu.copy(), {"supercell": "5x5x5", "dos_mesh": 21}, "bulk", None, d)
R = r["results"]
check("copper (EMT): V, alpha, B_T, C_p and gamma equal phonopy's QHA", abs(R["v_ref_a3"] - 11.798052) < 2e-4 and abs(R["alpha_v_ref_1e6_k"] - 62.4252) < 0.05
      and abs(R["b_t_ref_gpa"] - 121.302) < 0.1 and abs(R["cp_ref_j_mol_k"] - 24.510) < 0.02 and abs(R["gruneisen_ref"] - 2.2895) < 0.005, {k: R[k] for k in R if k.endswith("_ref") or "_ref_" in k})
check("cubic: the cell is scaled, alpha of each axis is a third of alpha_V", R["cell_shape"] == "scaled" and all(abs(3 * x - R["alpha_v_ref_1e6_k"]) < 0.02 for x in R["alpha_axes_ref_1e6_k"]), R["alpha_axes_ref_1e6_k"])
check("the volume range too small for 1000 K is reported with the temperature", any(("büyük hacmin" in x or "largest volume" in x) and " K" in x for x in r["warnings"]), r["warnings"])
check("metal: the missing electronic heat capacity is said", any("Metalde" in x or "of a metal" in x for x in r["warnings"]))
from ase.io import read
hot = read([f for f in r["files"] if f.endswith(".cif")][0])
check("the cell at the reference temperature is saved", abs(hot.get_volume() / len(hot) - R["v_ref_a3"]) < 1e-3, (hot.get_volume(), len(hot)))
files = [Path(f).name for f in w.write_step_data("qha", R, d)]
check("data files: temperatures, volumes, picture", files[:2] == ["qha.csv", "qha_volumes.csv"] and len((d / "qha.csv").read_text(encoding="utf-8").splitlines()) == len(R["temperatures_k"]) + 1, files)
check("one line for the summary", "α_V = 62.4" in w.headline("qha", R) and "300 K" in w.headline("qha", R), w.headline("qha", R))

# ---- a cell that is not cubic: at each volume the shape (c/a) with the lowest energy --------------------------------------------------
hcp = bulk("Cu", "hcp", a=2.55, c=4.17)
hcp.calc = EMT()
BFGS(FrechetCellFilter(hcp), logfile=None).run(fmax=1e-5)
rh = w.step_qha(ctx(), hcp.copy(), {"supercell": "3x3x2", "dos_mesh": 9, "points": 6, "t_max": 500, "fmax": 1e-4}, "bulk", None, tmp())
H = rh["results"]
k = -1
v_k = H["volumes_a3"][k]


def e_ca(ca):
    a = (v_k / (np.sqrt(3) / 2 * ca)) ** (1 / 3)
    x = bulk("Cu", "hcp", a=a, c=ca * a)
    x.calc = EMT()
    return x.get_potential_energy()


best = minimize_scalar(e_ca, bounds=(1.5, 1.75), method="bounded", options={"xatol": 1e-7})
check("hexagonal: the shape is relaxed at fixed volume (energy as from a search over c/a)", H["cell_shape"] == "relaxed" and abs(H["energies_ev"][k] - best.fun) < 2e-6, (H["energies_ev"][k], best.fun))
ax = H["alpha_axes_ref_1e6_k"]
check("hexagonal: alpha_a = alpha_b, and the three add up to alpha_V", abs(ax[0] - ax[1]) < 0.02 and abs(sum(ax) - H["alpha_v_ref_1e6_k"]) < 0.05, (ax, H["alpha_v_ref_1e6_k"]))

# ---- where there is no answer -------------------------------------------------------------------------------------------------------
try:
    bcc = bulk("Cu", "bcc", a=2.86)
    w.step_qha(ctx(), bcc, {"supercell": "4x4x4", "dos_mesh": 9, "points": 5}, "bulk", None, tmp())
    msg = ""
except ValueError as exc:
    msg = str(exc)
check("a structure with imaginary phonons (bcc copper) gives a reason, no numbers", "sanal fonon" in msg or "imaginary phonons" in msg, msg)
try:
    w.step_qha(ctx(), cu.copy(), {"vol_min_pct": 2, "vol_max_pct": 2.5}, "bulk", None, tmp())
    msg = ""
except ValueError as exc:
    msg = str(exc)
check("a range without width is refused before any calculation", "Hacim aralığı" in msg or "volume range" in msg, msg)

# ---- plan, settings, texts --------------------------------------------------------------------------------------------------------------
from core.results.result_models import INTERNAL
from core.models.model_registry import get_model
from core.reports.methods_text import build
from core.workflow.capability import NO, OK, capability
from core.workflow.planner import build_plan
from core.workflow.step_params import defaults_for, validate_params
from services.i18n.strings import STRINGS

mp = get_model("MACE_MP:medium")
check("offered for a crystal, not for a slab or a molecule", capability("qha", mp).status == OK and capability("qha", mp, "slab").status == NO and capability("qha", mp, "molecule").status == NO)
p = build_plan(["qha", "phon"], mp, "bulk")
check("plan: the cell is relaxed first, then phonons, then the expansion", p.step_ids == ["cell", "phon", "qha"] and p.steps[0].auto, p.step_ids)
check("settings: the defaults are valid", not validate_params("qha", defaults_for("qha"), "bulk"))
scal = [k for k, v in R.items() if not isinstance(v, (list, dict)) and v is not None and k not in INTERNAL]
check("every quantity has a Turkish and an English name in the Inspector", not [k for k in scal if "ins_q_" + k not in STRINGS], [k for k in scal if "ins_q_" + k not in STRINGS])
txt = build({"model_family": "MACE_MP", "model_variant": "medium-mpa-0", "structures": [{"name": "Cu", "formula": "Cu", "natoms": 1, "kind": "bulk", "steps": [
    {"id": "qha", "name": "QHA", "status": "ok", "params": defaults_for("qha"), "results": R}]}]})
one = " ".join(txt.split())
check("methods text: volumes, supercell, equation of state, the reference and what is left out",
      all(s in one for s in ("quasi-harmonic approximation [", "5x5x5 supercell", "7 volumes between -3 % and 6 %", "Birch-Murnaghan", "10.1103/PhysRevB.81.174301", "were not included")), one[:1500])

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
