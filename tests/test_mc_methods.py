"""Monte Carlo methods (stage 44) against exact results. No model package is needed.

* fixed atoms never move (Metropolis, tempering, hybrid MC, Active Learning's chain);
* hybrid MC: Einstein crystal <E> = 3/2 N kT, and a quartic well against numerical integration (a time-step error would show);
* constant pressure: ideal gas <V> = (N + 1) kT / P, isotropic and with separate cell vectors;
* a chain that has not equilibrated is reported (R-hat), a short one is not called reliable;
* basin hopping and annealing: Lennard-Jones clusters reach the known global minimum;
* GCMC: a stuck chain is not reported as "3.0 +- 0.0", an insertion region keeps its guests, Peng-Robinson fugacity,
  Widom insertion in a square well; KMC: diffusion with a rare deep trap;
"""
import math, os, sys, tempfile
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "calculators"))
os.environ.setdefault("MLIP_STUDIO_SETTINGS_DIR", tempfile.mkdtemp())
import mlip_worker as w
from ase import Atoms, units
from ase.build import bulk, fcc111, molecule
from ase.calculators.calculator import Calculator
from ase.calculators.emt import EMT
from ase.calculators.lj import LennardJones
from ase.constraints import FixAtoms

w.log = lambda *a, **k: None
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (str(extra) and not cond) else ""), flush=True)


def ctx(calc, **spec):
    return w.Ctx({"model_family": "TEST", "d3_dispersion": "d3", **spec}, calc)


def tmp():
    return Path(tempfile.mkdtemp())


class Zero(Calculator):
    implemented_properties = ["energy", "forces"]

    def calculate(self, atoms=None, properties=None, system_changes=None):
        super().calculate(atoms, properties, system_changes)
        self.results = {"energy": 0.0, "forces": np.zeros((len(atoms), 3))}


class Quartic(Calculator):
    """E = sum c x^4 over every coordinate."""
    implemented_properties = ["energy", "forces"]
    c = 1.0

    def calculate(self, atoms=None, properties=None, system_changes=None):
        super().calculate(atoms, properties, system_changes)
        x = atoms.positions
        self.results = {"energy": float(self.c * (x ** 4).sum()), "forces": -4 * self.c * x ** 3}


kB = units.kB
T = 300.0
kT = T * kB

# ---- fixed atoms ----------------------------------------------------------------------------------------------------
slab = fcc111("Cu", (2, 2, 3), vacuum=8)
p0 = slab.positions.copy()
fx = [i for i in range(len(slab)) if slab[i].tag == 3]
for m, kw in (("metropolis", {}), ("hmc", {"n_leap": 5})):
    a = slab.copy()
    r = w.mc_chain(a, EMT(), T, 60, 100, fixed=fx, method=m, **kw)
    d = np.abs(a.positions - p0).max(1)
    check(f"fixed atoms do not move, the others do ({m})", d[fx].max() == 0 and np.delete(d, fx).min() > 0, d)
a = slab.copy()
w.pt_chains(a, EMT(), [300, 500], 50, 60, fixed=fx)
check("fixed atoms do not move (parallel tempering)", np.abs(a.positions - p0)[fx].max() == 0)
a = slab.copy()
r = w.step_mc(ctx(EMT()), a, {"method": "hmc", "n_equil": 5, "n_prod": 20, "thin": 5, "uncertainty_model": "none"}, "slab", 2, tmp())
check("step: a slab keeps its bottom two layers fixed by default and says so",
      r["results"]["n_fixed"] == 8 and np.abs(a.positions - p0)[fx].max() == 0 and any("8 " in x for x in r["warnings"]))

# ---- hybrid MC ------------------------------------------------------------------------------------------------------
calc = w.build_calculator({"model_family": "HARMONIC", "model_options": {"k": 2.0}})
a = Atoms("ArOHTi", positions=np.random.default_rng(0).random((4, 3)) * 5)
r = w.mc_chain(a, calc, T, 200, 8000, method="hmc", seed=1)
e = np.array(r["energies"])
b = w.block_average(e)
check(f"hybrid MC, Einstein crystal: <E> = 3/2 N kT ({e.mean() / (6 * kT):.3f} x)", abs(e.mean() - 6 * kT) < 3.5 * b["error"], b)
cv = w.heat_capacity(e, T, 4)
check(f"hybrid MC: heat capacity 1.5 kB/atom ({cv['cv_kb_atom']:.3f} +- {cv['error']:.3f})", abs(cv["cv_kb_atom"] - 1.5) < 3.5 * cv["error"])
a = Atoms("Ar3", positions=np.zeros((3, 3)))
r = w.mc_chain(a, Quartic(), T, 300, 12000, method="hmc", seed=2)
e = np.array(r["energies"])
b = w.block_average(e)
check(f"hybrid MC, quartic well: <E> = 9 kT / 4 ({e.mean() / (2.25 * kT):.3f} x)", abs(e.mean() - 2.25 * kT) < 3.5 * b["error"], (b, r["timestep_fs"]))

# ---- constant pressure ----------------------------------------------------------------------------------------------
P = 0.05 * units.GPa
for shape in ("iso", "aniso"):
    n = 8
    a = Atoms(f"Ar{n}", scaled_positions=np.random.default_rng(1).random((n, 3)), cell=[11.0, 12.0, 13.0], pbc=True)
    r = w.mc_chain(a, Zero(), T, 2000, 40000, pressure_ev_a3=P, p_vol=0.9, vol_step=0.2, cell_shape=shape, seed=3)
    v = np.array(r["volumes"])
    ex = (n + 1) * kT / P
    b = w.block_average(v)
    check(f"NPT ideal gas ({shape}): <V> = (N + 1) kT / P ({v.mean() / ex:.3f} x, +- {b['error'] / ex:.3f})", abs(v.mean() - ex) < 3.5 * b["error"])
    check(f"NPT ideal gas ({shape}): var V = (N + 1) (kT / P)^2", abs(v.var() / ((n + 1) * (kT / P) ** 2) - 1) < 0.15, v.var() / ((n + 1) * (kT / P) ** 2))
cu = bulk("Cu", cubic=True, a=3.60).repeat(2)
r = w.mc_chain(cu.copy(), EMT(), T, 80, 60, method="hmc", seed=0)
check("hybrid MC: the time step was tuned to an acceptance of 0.5-0.98", 0.5 < r["acceptance_prod"] < 0.98 and r["timestep_fs"] > 3, (r["acceptance_prod"], r["timestep_fs"]))
v0 = min((lambda c: (c.set_cell([a0] * 3, scale_atoms=True), setattr(c, "calc", EMT()), c.get_potential_energy(), a0 ** 3))(bulk("Cu", cubic=True))[2:]
         for a0 in np.arange(3.55, 3.65, 0.005))[1] * 8        # EMT's own volume at 0 K
r = w.step_mc(ctx(EMT()), cu, {"method": "hmc", "n_equil": 60, "n_prod": 200, "thin": 20, "ensemble": "npt", "uncertainty_model": "none"}, "bulk", 2, tmp())["results"]
check("step, NPT copper at 300 K: expands by 0.5-4 % from the 0 K volume, no Cv reported", 1.005 < r["volume"]["mean_a3"] / v0 < 1.04 and r["cv_kb_atom"] is None, r["volume"]["mean_a3"] / v0)
check("step, NPT: g(r) also when the cell shrinks and grows", bool((r.get("rdf") or {}).get("g_total")), r.get("rdf"))
try:
    w.step_mc(ctx(EMT()), slab.copy(), {"ensemble": "npt"}, "slab", 2, tmp())
    check("NPT is refused for a slab", False)
except ValueError:
    check("NPT is refused for a slab", True)

# ---- convergence ----------------------------------------------------------------------------------------------------
cu = bulk("Cu", cubic=True).repeat(3)
r = w.step_mc(ctx(EMT()), cu, {"n_equil": 100, "n_prod": 400, "uncertainty_model": "none", "rdf": False}, "bulk", 2, tmp())
check("a chain that is still heating up is reported as not converged", r["results"]["rhat"] > 1.05 and any("R̂" in x or "R-hat" in x for x in r["warnings"]), r["results"]["rhat"])
rng = np.random.default_rng(0)
rho, x = 0.96, [0.0]
for g in rng.normal(size=400):
    x.append(rho * x[-1] + g)
check("autocorrelation time of a series of ~8 tau is not called reliable", not w.mc_autocorr_time(x)[1])
check("R-hat: equal chains near 1, shifted chains far above", w.split_rhat(rng.normal(size=(4, 500))) < 1.02
      and w.split_rhat([rng.normal(size=500), rng.normal(size=500) + 2]) > 1.3)
drift = np.r_[np.linspace(-20, 0, 200), np.zeros(800)] + rng.normal(size=1000)
check("equilibration: the drifting start is found", 150 <= w.mc_equilibration(drift) <= 420, w.mc_equilibration(drift))
ar = bulk("Ar", cubic=True, a=5.3).repeat(2)
r = w.step_mc(ctx(w.build_calculator({"model_family": "HARMONIC", "model_options": {"k": 1.0}})), ar,
              {"method": "hmc", "n_equil": 100, "n_prod": 600, "n_chains": 3, "thin": 100, "uncertainty_model": "none", "rdf": False}, "bulk", 2, tmp())["results"]
check("three independent chains: means, R-hat < 1.05, right energy", len(r["chain_means_ev_atom"]) == 3 and r["rhat"] < 1.05
      and abs(r["mean_energy_ev_atom"] - 1.5 * kT) < 4 * r["energy_error_ev_atom"], r)
big = bulk("Cu", cubic=True).repeat(4)
r = w.mc_chain(big, EMT(), T, 1500, 200, seed=0)
check("large cell: the all-atom shake tunes its own width and is accepted", r["moves"]["all"][1] > 10 and r["widths"]["all"] < 0.5 * r["widths"]["atom"], (r["moves"], r["widths"]))

# ---- searches -------------------------------------------------------------------------------------------------------
lj = lambda: LennardJones(sigma=1.0, epsilon=1.0, rc=20.0, smooth=False)  # noqa: E731
a = Atoms("Ar7", positions=np.random.default_rng(4).random((7, 3)) * 2.2 + np.arange(7)[:, None] * 0.25)
r = w.basin_hopping(a, lj(), 0.8 / kB, 60, 0.4, 0.01, 300, 0)
check(f"basin hopping: LJ7 global minimum -16.505384 ({r['minima'][0]['energy']:.4f})", abs(r["minima"][0]["energy"] + 16.505384) < 2e-3)
alloy = bulk("Cu", cubic=True).repeat((2, 2, 1))
alloy.symbols[[0, 5, 10, 15]] = "Au"
a = alloy.copy()
d = tmp()
r = w.step_mc(ctx(EMT()), a, {"method": "anneal", "search_steps": 40, "anneal_t_max_k": 1200, "temperature_k": 300, "n_chains": 2, "swap_pairs": "Cu-Au", "swap_prob": 0.5}, "bulk", 2, d)
q = r["results"]
check("annealing step: relaxed structures in order of energy, never above the start, files written",
      q["gain_ev"] <= 1e-6 and [m["energy_ev"] for m in q["minima"]] == sorted(m["energy_ev"] for m in q["minima"]) and (d / "mc_minima.extxyz").exists(), q)
r = w.step_mc(ctx(EMT()), slab.copy(), {"method": "basin", "search_steps": 3, "n_chains": 1}, "slab", 2, tmp())
check("basin step on a slab: runs with fixed layers and says one search proves nothing", r["results"]["n_fixed"] == 8 and len(r["warnings"]) >= 2)


# ---- GCMC -----------------------------------------------------------------------------------------------------------
class Bound(Calculator):
    """Three waters are bound by 3 eV each, a fourth is repelled: no exchange is ever accepted."""
    implemented_properties = ["energy", "forces"]

    def calculate(self, atoms=None, properties=None, system_changes=None):
        super().calculate(atoms, properties, system_changes)
        n = int((atoms.numbers == 8).sum())
        host = bool((atoms.numbers == 29).any())
        self.results = {"energy": (-3.0 * min(n, 3) + 3.0 * max(0, n - 3)) if host else 0.0, "forces": np.zeros((len(atoms), 3))}


h = Atoms("Cu", positions=[[0, 0, 0]], cell=[15] * 3, pbc=True)
for q in ((4, 4, 4), (8, 8, 8), (12, 4, 8)):
    m = molecule("H2O")
    m.translate(np.array(q) - m.get_center_of_mass())
    h += m
r = w.step_gcmc(ctx(Bound()), h, {"n_equil": 100, "n_prod": 400, "pressures_kpa": "1", "uncertainty_model": "none", "relax_template": False}, "bulk", 2, tmp())
q = r["results"]["points"][0]
check("GCMC without any exchange: no error bar, not reliable, warning", q["mean_n"] == 3 and q["err_n"] is None and not q["tau_reliable"]
      and any("başlangıç değeridir" in x or "starting value" in x for x in r["warnings"]), q)


class Well(Calculator):
    """An Ar atom has -d eV while its fractional z is below h."""
    implemented_properties = ["energy", "forces"]

    def __init__(self, d, h):
        super().__init__()
        self.d, self.h = d, h

    def calculate(self, atoms=None, properties=None, system_changes=None):
        super().calculate(atoms, properties, system_changes)
        z = atoms.get_scaled_positions()[:, 2]
        self.results = {"energy": -self.d * float(((z < self.h) & (atoms.numbers == 18)).sum()), "forces": np.zeros((len(atoms), 3))}


host = Atoms("Cu", positions=[[0, 0, 0]], cell=[20] * 3, pbc=True)
f = 900e3
r = w.gcmc_chain(host.copy(), Well(0.05, 0.3), 1, np.zeros((1, 3)), ["Ar"], 0.0, 0.0, T, f, 2000, 30000, zrange=(0.0, 0.6), d_min=0.0, rng=np.random.default_rng(1), step_mol=2.0)
nn = np.array(r["n"], float)
ex = 8000 * f * w.EV_A3_PER_PA / kT * (0.3 * math.exp(0.05 / kT) + 0.3)
er = nn.std() * math.sqrt(w.mc_autocorr_time(nn)[0] / len(nn))
check(f"GCMC with a region: the count is that of the region ({nn.mean():.3f}, exact {ex:.3f})", abs(nn.mean() - ex) < 3.5 * er, er)
q0, qe = w.jackknife_qst(r["u_int"], nn, kT, w.mc_autocorr_time(nn)[0])
u_ex = -0.05 * math.exp(0.05 / kT) * 0.3 / (0.3 * math.exp(0.05 / kT) + 0.3)
check("GCMC: isosteric heat with an error bar, right for independent guests", qe and abs(q0 - (kT - u_ex) * 96.485332) < 4 * qe, (q0, qe, (kT - u_ex) * 96.485332))
wi = w.widom_insertion(host, Well(0.05, 0.3), np.zeros((1, 3)), ["Ar"], 0.0, 0.0, T, 20000, 0.0, rng=np.random.default_rng(2))
ex = 0.3 * math.exp(0.05 / kT) + 0.7
check(f"Widom: mean Boltzmann factor of a square well ({wi['w'].mean():.3f}, exact {ex:.3f})", abs(wi["w"].mean() - ex) < 4 * wi["w"].std() / math.sqrt(20000))
r = w.step_gcmc(ctx(Well(0.05, 0.3)), host.copy(), {"gcmc_mode": "widom", "n_insertions": 4000, "molecule": "ar", "min_distance_a": 0.0, "temperature_k": T}, "bulk", 2, tmp())["results"]
kh = ex * 8000 * w.EV_A3_PER_PA / kT * 1000 / 63.546
check("Widom step: Henry constant in mol/(kg Pa) and q_st at zero loading", abs(r["henry_mol_kg_pa"] - kh) < 4 * r["henry_err_mol_kg_pa"]
      and abs(r["q_st0_kj_mol"] - (kT + 0.05 * 0.3 * math.exp(0.05 / kT) / ex) * 96.485332) < 4 * r["q_st0_err_kj_mol"], (r, kh))
f1, _ = w.peng_robinson_fugacity("co2", 298.15, 1000.0)
f2, _ = w.peng_robinson_fugacity("co2", 298.15, 5e6)
check("Peng-Robinson: f = P at low pressure, about 0.74 P for CO2 at 298 K and 50 bar", abs(f1 / 1000 - 1) < 1e-3 and 0.70 < f2 / 5e6 < 0.78, f2 / 5e6)
lo, hi = 2e6, 5e6
for _ in range(40):
    mid = 0.5 * (lo + hi)
    lo, hi = (lo, mid) if w.peng_robinson_fugacity("co2", 273.15, mid)[1] else (mid, hi)
check(f"Peng-Robinson: CO2 condenses at 0 °C near the measured 3.49 MPa ({lo / 1e6:.2f} MPa)", abs(lo / 3.485e6 - 1) < 0.03)

# ---- KMC -----------------------------------------------------------------------------------------------------------
from core.reports.kmc import Event, simulate, report_lines, run
ev = [Event("A", "A", 0.30, 10, None, 3.0), Event("A", "T", 0.45, 10, None, 3.0), Event("T", "A", 0.70, 10, None, 3.0)]
q = simulate(ev, 300, 200, 2000, seed=0)
check(f"KMC with a rare deep trap: D equals the exact one ({q['d_m2_s'] / q['d_uncorrelated_m2_s']:.3f} x)",
      abs(q["d_m2_s"] - q["d_uncorrelated_m2_s"]) < 3.5 * q["d_err_m2_s"] and q["d_err_m2_s"] < 0.15 * q["d_uncorrelated_m2_s"])
one_way = run([Event("A", "A", 0.3, 10, (1.0, 0, 0))], [300], 10, 100)
both = run([Event("A", "A", 0.3, 10, (1.0, 0, 0)), Event("A", "A", 0.3, 10, (-1.0, 0, 0))], [300], 10, 100)
check("KMC: a hop without its reverse is reported as a drift", "WARNING" in "\n".join(report_lines(one_way, False)) and "drifts" not in "\n".join(report_lines(both, False)))

# ---- settings ------------------------------------------------------------------------------------------------------
from core.workflow.step_params import defaults_for, params_for, validate_params
from services.i18n.i18n import STRINGS
from ui.workbench.step_screens import SECTIONS, mc_cost
shared = lambda n: n[:-2] if n[-2:] in ("_2", "_3", "_4") else n       # the gases of a mixture share the names of the first
d = defaults_for("mc")
check("settings: defaults validate for bulk, slab and molecule", all(not validate_params("mc", dict(d, method=m), k) for k in ("bulk", "slab", "molecule") for m in ("hmc", "metropolis", "anneal", "basin")))
for cid in ("mc", "gcmc"):
    names = {p.name for p in params_for(cid)}
    in_sec = [n for _s, ns in SECTIONS[cid] for n in ns]
    miss = [f"p_{n}" for n in names if f"p_{n}" not in STRINGS] + [f"c_{p.name}_{c}" for p in params_for(cid) if p.kind == "choice" for c in p.choices if not {f"c_{p.name}_{c}", f"c_{shared(p.name)}_{c}"} & set(STRINGS)]
    check(f"settings: every {cid} setting is on the screen once and has its texts", sorted(in_sec) == sorted(names) and not miss, (set(names) ^ set(in_sec), miss))
check("cost: hybrid MC = chains x steps x MD length; a sweep = one move per free atom",
      mc_cost("mc", dict(d, n_equil=10, n_prod=40, hmc_steps=10, n_chains=2))[0] == 1000 and mc_cost("mc", dict(d, method="metropolis", n_equil=10, n_prod=40), 100)[0] == 5000)

# ---- sentences for the methods text (stage 51: _g was missing, so every Monte Carlo job failed there) -------------------
from core.reports import methods_text as mt


def sentence(sid, params, r_):
    return mt.step_sentence({"id": sid, "params": params, "results": r_, "kind": "bulk"})


cu8 = bulk("Cu", cubic=True).repeat((2, 1, 1))
base = {"uncertainty_model": "none", "n_equil": 10, "n_prod": 40, "temperature_k": 400}
for what, extra, words in (
        ("hybrid MC", {"method": "hmc"}, ("canonical ensemble at 400 K", "hybrid (Hamiltonian)", "10 equilibration and 40 production")),
        ("Metropolis", {"method": "metropolis"}, ("Metropolis Monte Carlo", "400 K")),
        ("constant pressure", {"method": "hmc", "ensemble": "npt", "mc_pressure_gpa": 1.5}, ("isothermal-isobaric ensemble at 1.5 GPa and 400 K",)),
        ("annealing", {"method": "anneal", "search_steps": 6, "anneal_t_max_k": 900}, ("simulated annealing", "from 900 to 400 K", "6 hybrid Monte Carlo steps")),
        ("basin hopping", {"method": "basin", "search_steps": 2}, ("basin hopping", "2 steps, 400 K"))):
    q = dict(base, **extra)
    s_ = sentence("mc", q, w.step_mc(ctx(EMT()), cu8.copy(), q, "bulk", None, tmp())["results"])
    check(f"methods text, {what}: a sentence with the numbers of the run", all(x in s_ for x in words) and "not recorded" not in s_ and "None" not in s_, s_)
host = Atoms("Ar", positions=[[0, 0, 0]], cell=[12.0] * 3, pbc=True)
arlj = {"model_family": "LJ", "model_options": {"sigma": 3.35, "epsilon": 0.0123, "rc": 12.0}}
for what, extra, words in (
        ("isotherm", {"pressures_kpa": "10; 0,5", "pressure_kind": "pr"}, ("Adsorption of Ar", "298.15 K and pressures of 10, 0.5 kPa", "Peng-Robinson", "kept rigid",
                                                                         "-1.19 kJ/mol from ab initio", "Patkowski")),
        ("isotherm at a fugacity, free host", {"pressures_kpa": "10", "pressure_kind": "fugacity", "framework": "free", "pair_check": False},
         ("fugacities of 10 kPa", "also allowed to move.")),
        ("Henry constant", {"gcmc_mode": "widom", "n_insertions": 30}, ("30 insertions", "at 298.15 K"))):
    q = dict({"molecule": "ar", "min_distance_a": 2.7, "n_equil": 5, "n_prod": 10, "uncertainty_model": "none"}, **extra)
    s_ = sentence("gcmc", q, w.step_gcmc(ctx(w.build_calculator(arlj)), host.copy(), q, "bulk", None, tmp())["results"])
    check(f"methods text, GCMC {what}: a sentence with the numbers of the run", all(x in s_ for x in words) and "not recorded" not in s_ and "None" not in s_, s_)
check("methods text: a large step count is written in full", "1500000 equilibration" in sentence("mc", {}, {"method": "hmc", "temperature_k": 300, "n_equil": 1500000, "n_prod": 2000000}))

bad = [n for n, k in results if not k]
print(f"{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
