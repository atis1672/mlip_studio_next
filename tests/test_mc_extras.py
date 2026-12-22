"""Monte Carlo extras (plan stage 10a): parallel tempering, block error bars, heat capacity, g(r) from MC frames.

No model package is needed. Analytic test potentials of the worker stand in for an MLIP, and the checks compare with
exact results:
* Einstein crystal (HARMONIC): <E> = 3/2 N kT and configurational heat capacity 3/2 kB per atom at every T, for a single
  chain and for every replica of a parallel-tempering run (a wrong swap rule would pull hot energies into cold
  replicas);
* symmetric double well (DOUBLEWELL, barrier 0.5 eV): at 300 K a single chain never leaves the well it started in,
  parallel tempering visits both wells half of the time each;
* blocking: on a correlated AR(1) series the error of the mean equals the exact one, sigma sqrt((1+phi)/(1-phi)/n)."""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import os, sys, tempfile
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "calculators"))
import mlip_worker as w
from ase import Atoms, units
from ase.build import bulk

results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


# ---- settings ------------------------------------------------------------------------------------------------------------
from core.workflow.step_params import validate_params, defaults_for
from ui.workbench.step_screens import mc_cost
d = dict(defaults_for("mc"))
check("settings: Monte Carlo defaults validate, tempering off by default", not validate_params("mc", d, "bulk") and d["tempering"] == "off")
d.update(method="metropolis")
n_off, _, _ = mc_cost("mc", d)
d.update(tempering="on", n_replicas=5)
n_on, _, _ = mc_cost("mc", d)
check("settings: with tempering the energy-evaluation estimate is multiplied by the number of replicas", n_on == 5 * n_off, (n_off, n_on))
check("settings: fewer than 2 replicas is refused", validate_params("mc", {"method": "metropolis", "tempering": "on", "n_replicas": 1}, "bulk") == [("n_replicas", "v_min")])

# ---- temperature ladder --------------------------------------------------------------------------------------------------
tt = w.tempering_temperatures(300, 1200, 3)
check("ladder: geometric, ends at the lowest and highest temperature", np.allclose(tt, [300, 600, 1200]))
try:
    w.tempering_temperatures(500, 400, 3)
    check("ladder: a top temperature below the lowest is refused", False)
except ValueError:
    check("ladder: a top temperature below the lowest is refused", True)

# ---- blocking on a series with a known answer ----------------------------------------------------------------------------
rng = np.random.default_rng(5)
phi, n, sig = 0.9, 2 ** 17, 1.0
x = np.empty(n)
x[0] = 0.0
eps = rng.normal(scale=sig * np.sqrt(1 - phi ** 2), size=n)
for i in range(1, n):
    x[i] = phi * x[i - 1] + eps[i]
ba = w.block_average(x)
exact = sig * np.sqrt((1 + phi) / (1 - phi) / n)
naive = x.std() / np.sqrt(n)
check(f"blocking: AR(1) phi=0.9 error of the mean = exact {exact:.5f} within 20% (got {ba['error']:.5f}, naive {naive:.5f})",
      abs(ba["error"] - exact) < 0.2 * exact and ba["plateau"])
ba2 = w.block_average(x[:200])
check("blocking: a series too short for its correlation time reports no plateau or a larger error than naive",
      (not ba2["plateau"]) or ba2["error"] > x[:200].std() / np.sqrt(200))

# ---- Einstein crystal: single chain ---------------------------------------------------------------------------------------
def harmonic_atoms(nat=4, seed=0):
    return Atoms(f"Ar{nat}", positions=np.random.default_rng(seed).random((nat, 3)) * 5)


calc = w.build_calculator({"model_family": "HARMONIC", "model_options": {"k": 2.0}})
a = harmonic_atoms()
T = 300.0
r = w.mc_chain(a, calc, T, 2000, 40000, 10, 0.05, 0.0, True, 1)
e = np.asarray(r["energies"])
kT = T * units.kB
ba = w.block_average(e)
tau, _ = w.mc_autocorr_time(e)
cv = w.heat_capacity(e, T, 4, tau=tau)
check(f"harmonic, one chain: <E> = 3/2 N kT ({e.mean() / (6 * kT):.3f} x, +- {ba['error'] / (6 * kT):.3f})",
      abs(e.mean() - 6 * kT) < 3 * ba["error"] + 0.01 * 6 * kT)
check(f"harmonic, one chain: heat capacity 1.5 kB/atom ({cv['cv_kb_atom']:.3f} +- {cv['error']:.3f})",
      abs(cv["cv_kb_atom"] - 1.5) < 3 * cv["error"] + 0.03 and cv["blocks_long_enough"])

# ---- Einstein crystal: parallel tempering, every replica exact --------------------------------------------------------------
calc = w.build_calculator({"model_family": "HARMONIC", "model_options": {"k": 2.0}})
a = harmonic_atoms()
temps = w.tempering_temperatures(300, 1200, 4)
pt = w.pt_chains(a, calc, temps, 2000, 40000, 10, 10, 0.05, 0.0, True, 2)
ok_e, ok_c, txt = True, True, []
for Tk, Ek in zip(temps, pt["energies"]):
    Ek = np.asarray(Ek)
    kTk = Tk * units.kB
    bk = w.block_average(Ek)
    ck = w.heat_capacity(Ek, Tk, 4, tau=w.mc_autocorr_time(Ek)[0])
    ok_e &= abs(Ek.mean() - 6 * kTk) < 3.5 * bk["error"] + 0.01 * 6 * kTk
    ok_c &= abs(ck["cv_kb_atom"] - 1.5) < 3.5 * ck["error"] + 0.05
    txt.append(f"{Tk:.0f}K {Ek.mean() / (6 * kTk):.3f}/{ck['cv_kb_atom']:.2f}")
check("tempering, harmonic: <E> = 3/2 N kT at every temperature", ok_e, txt)
check("tempering, harmonic: heat capacity 1.5 kB/atom at every temperature", ok_c, txt)
rates = [x / y for x, y in zip(pt["swap_accepted"], pt["swap_tried"])]
check("tempering: swaps tried between every neighbouring pair and some accepted; round trips happen",
      all(y > 0 for y in pt["swap_tried"]) and all(0.05 < q < 1.0 for q in rates) and pt["round_trips"] > 0, (rates, pt["round_trips"]))
check("tempering: the lowest replica stays the caller's Atoms object", abs(pt["energy"] - w._mc_energy(a)) < 1e-12)

# ---- symmetric double well: a single chain is stuck, tempering finds both wells ---------------------------------------------
def dw_run(pt_on, n_prod, seed):
    a = Atoms("Ar", positions=[[0.0, 0.0, 0.0]])
    c = w.build_calculator({"model_family": "DOUBLEWELL", "model_options": {"h": 0.5, "a": 0.5, "k": 5.0}})
    a.calc = c
    a.get_potential_energy()          # the well centre is taken from the first call
    a.positions[0, 0] = -0.5          # start in the left well
    xs = []
    snap = lambda k, e: xs.append(a.positions[0, 0])
    if pt_on:
        out = w.pt_chains(a, c, w.tempering_temperatures(300, 6000, 8), 1000, n_prod, 5, 5, 0.05, 0.0, True, seed, on_snapshot=snap)
    else:
        out = w.mc_chain(a, c, 300, 1000, n_prod, 5, 0.05, 0.0, True, seed, on_snapshot=snap)
    return (np.asarray(xs) > 0).astype(float), out


ind1, _ = dw_run(False, 20000, 3)
check("double well, one chain at 300 K: never crosses the 0.5 eV barrier", ind1.mean() == 0.0)
long_run = os.environ.get("MLIP_TEST_MC_LONG") == "1"
ind2, o2 = dw_run(True, 120000 if long_run else 40000, 11)
b2 = w.block_average(ind2)
check(f"double well, tempering: both wells half of the time ({ind2.mean():.3f} +- {b2['error']:.3f})",
      abs(ind2.mean() - 0.5) < 3 * b2["error"] + 0.02 and o2["round_trips"] > 10, (ind2.mean(), b2, o2["round_trips"]))

# ---- the Workbench step: results, warnings, g(r) -------------------------------------------------------------------------
spec = {"model_family": "EMT", "lang": "en"}
ctx = w.Ctx(spec, w.build_calculator(spec))
cu = bulk("Cu", "fcc", a=3.6, cubic=True).repeat((2, 2, 2))
dd = Path(tempfile.mkdtemp())
p = {"temperature_k": 300.0, "n_equil": 50, "n_prod": 200, "thin": 10, "seed": 1, "uncertainty_model": "none",
     "tempering": "on", "t_max_k": 900.0, "n_replicas": 3, "swap_every": 5, "rdf": True, "rdf_rmax": 3.5}
out = w.step_mc(ctx, cu.copy(), p, "bulk", None, dd)
res = out["results"]
tp = res.get("tempering") or {}
check("step: tempering block with three temperatures, energies and heat capacities per replica",
      len(tp.get("replicas", [])) == 3 and all(x["cv_kb_atom"] is not None for x in tp["replicas"])
      and abs(tp["temperatures_k"][-1] - 900.0) < 1e-6, tp)
check("step: mean energy rises with temperature", tp["replicas"][0]["mean_energy_ev_atom"] < tp["replicas"][-1]["mean_energy_ev_atom"])
check("step: swap table and the cost warning", len(tp.get("swaps", [])) == 2 and any(("3 energy evaluations per step" in x) or ("3 enerji hesab" in x) for x in out["warnings"]), out["warnings"])
check("step: energy error bar and heat capacity at the main temperature",
      res.get("energy_error_ev_atom") is not None and res.get("cv_kb_atom") is not None and res.get("cv_error_kb_atom") is not None)
rd = res.get("rdf") or {}
check("step: g(r) from the MC frames, first fcc peak near a/sqrt(2) = 2.55 A",
      rd.get("g_total") and abs(rd["r_a"][int(np.argmax(rd["g_total"]))] - 3.6 / np.sqrt(2)) < 0.15, rd.get("rmax_a"))
check("step: the frames and the last frame are saved; the main chain's numbers are filled",
      any(f.endswith("mc_trajectory.extxyz") for f in out["files"]) and res["n_saved"] == 20 and 0 <= res["acceptance_prod"] <= 1)
p2 = dict(p, tempering="off", rdf=False)
out2 = w.step_mc(ctx, cu.copy(), p2, "bulk", None, Path(tempfile.mkdtemp()))
check("step: without tempering there is no tempering block and no g(r) when switched off",
      "tempering" not in out2["results"] and "rdf" not in out2["results"] and out2["results"]["cv_kb_atom"] is not None)

print(f"\n{sum(ok for _, ok in results)}/{len(results)} passed")
sys.exit(0 if all(ok for _, ok in results) else 1)
