"""Tests for Monte Carlo sampling (active_learning/mcstats.py, mc.py, the 'mc' worker task, ALSession.monte_carlo).
Invented data only (argon-like Lennard-Jones demo model)."""
import sys
import tempfile
from pathlib import Path
PROJ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJ))
import numpy as np
from ase.build import bulk

from active_learning.backends import ModelBackend
from active_learning.engine import ALSession
from active_learning.finetune import DemoFineTuner
from active_learning.mc import MCParams, run_mc, mc_lines
from active_learning.mcstats import integrated_autocorr_time, effective_samples, chain_summary
from active_learning.project import ALProject

results = []
def check(name, cond, extra=""):
    results.append((name, bool(cond))); print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))

# ---- statistics ----------------------------------------------------------------------------------------------
rng = np.random.default_rng(0)
white = rng.normal(size=20000)
t = integrated_autocorr_time(white)
check("white noise: tau close to 1 and reliable", t["reliable"] and 1.0 <= t["tau"] < 1.3, t)
taus = []
for seed in range(6):                         # AR(1) with phi=0.9 has tau = (1+phi)/(1-phi) = 19
    r = np.random.default_rng(seed); e = r.normal(size=60000); y = np.zeros_like(e)
    for i in range(1, len(y)):
        y[i] = 0.9 * y[i - 1] + e[i]
    taus.append(integrated_autocorr_time(y)["tau"])
check("correlated series: tau close to the exact value 19", abs(np.mean(taus) - 19.0) < 2.5, taus)
c = integrated_autocorr_time(np.ones(100))
check("constant series: worst case, not reliable", (not c["reliable"]) and c["tau"] == 100.0, c)
check("too short series: not reliable", not integrated_autocorr_time([1.0, 2.0, 1.5])["reliable"])
check("effective samples never exceed n and never fall below 1", effective_samples(100, 0.5) == 100 and effective_samples(100, 1e9) == 1.0)
cs = chain_summary(y, 10)
check("chain summary: saved count and effective count", cs["n_saved"] == 6000 and cs["ess_saved"] < cs["n_saved"] and cs["thin_needed"] >= 15, cs)

# ---- parameters ----------------------------------------------------------------------------------------------
for bad in (dict(temperature_k=0), dict(n_prod=0), dict(thin=0), dict(thin=5000), dict(step=-1), dict(p_all=1.5), dict(n_equil=-1)):
    try:
        MCParams(**bad).validate(); check(f"bad parameter refused: {bad}", False)
    except ValueError:
        check(f"bad parameter refused: {bad}", True)

# ---- worker run (Demo model) ---------------------------------------------------------------------------------
atoms = bulk("Ar", "fcc", a=5.3, cubic=True).repeat((2, 2, 2))
atoms.info["source"] = "ar.cif"
member = {"family": "Demo", "label": "demo", "options": {"epsilon": 0.0104, "sigma": 3.4, "rc": 6.0}}
backend = ModelBackend(python_override=sys.executable)
P = MCParams(temperature_k=100.0, n_equil=100, n_prod=300, thin=10, step=0.05, seed=3)
res = run_mc(backend, member, [atoms, atoms], P)
ch = res["chains"]
check("two chains, no error", len(ch) == 2 and all("error" not in c for c in ch), ch)
check("30 snapshots per chain", res["summary"]["n_saved"] == 60 and len(res["samples"]) == 60, res["summary"])
check("acceptance is a fraction and the step was tuned", all(0 < c["acceptance_prod"] <= 1 and c["step_final"] != 0.05 for c in ch), ch)
check("snapshots keep the cell and atom count but moved", all(len(a) == len(atoms) and np.allclose(a.cell, atoms.cell) for a in res["samples"]) and
      any(np.abs(a.positions - atoms.positions).max() > 1e-4 for a in res["samples"]))
check("snapshot source names the start file, temperature and step", res["samples"][0].info["source"].startswith("ar.cif|MC100K#"), res["samples"][0].info)
res_b = run_mc(backend, member, [atoms, atoms], P)
check("same seed, same chain (energies)", np.allclose([a.info["mc_energy"] for a in res["samples"]], [a.info["mc_energy"] for a in res_b["samples"]]))
res_c = run_mc(backend, member, [atoms], MCParams(temperature_k=100.0, n_equil=100, n_prod=300, thin=10, seed=4))
check("another seed, another chain", not np.allclose([a.info["mc_energy"] for a in res_c["samples"]], [a.info["mc_energy"] for a in res["samples"]][:30]))
# Metropolis must reproduce equipartition: in a harmonic crystal <E - E0> = (3N-3)/2 kT (the 3 translations cost nothing)
from ase import units
kT = 20.0 * units.kB
long_ = run_mc(backend, member, [atoms], MCParams(temperature_k=20.0, n_equil=800, n_prod=5000, thin=20, seed=7))
from ase.calculators.lj import LennardJones
a0 = atoms.copy(); a0.calc = LennardJones(epsilon=0.0104, sigma=3.4, rc=6.0, smooth=True)
e0 = a0.get_potential_energy()
expected = (3 * len(atoms) - 3) / 2 * kT
got = long_["chains"][0]["mean_energy"] - e0
check("equipartition at 20 K: mean energy above the minimum is (3N-3)/2 kT within 20 percent", abs(got - expected) < 0.20 * expected, (got, expected, long_["chains"][0]["tau"]))

# a frozen chain: a huge temperature drop and a tiny step make nearly everything accepted; a huge step nearly nothing
hot = run_mc(backend, member, [atoms], MCParams(temperature_k=100.0, n_equil=0, n_prod=200, thin=10, step=1.5, adapt=False, seed=1))
check("a far too large step is flagged (low acceptance)", any(w["code"] == "acc_low" for w in hot["warnings"]) and hot["chains"][0]["acceptance_prod"] < 0.1, hot["warnings"])
tiny = run_mc(backend, member, [atoms], MCParams(temperature_k=100.0, n_equil=0, n_prod=200, thin=10, step=0.001, adapt=False, seed=1))
check("a far too small step is flagged (high acceptance)", any(w["code"] == "acc_high" for w in tiny["warnings"]), tiny["warnings"])
check("correlated snapshots are flagged", any(w["code"] == "ess_low" for w in tiny["warnings"]), tiny["warnings"])

# ---- report lines ---------------------------------------------------------------------------------------------
en, tr = mc_lines(res, False), mc_lines(res, True)
check("report lines: counts and the limit note, in both languages", "effective independent samples" in en[0] and "trusts the model" in en[-1] and "etkin bağımsız" in tr[0] and "modele güvenir" in tr[-1], en)
check("warnings become words", any("acceptance very low" in l for l in mc_lines(hot, False)) and any("kabul oranı çok düşük" in l for l in mc_lines(hot, True)))
check("no result, no lines", mc_lines(None, True) == [])

# ---- session: snapshots join the pool ---------------------------------------------------------------------------
root = Path(tempfile.mkdtemp(prefix="al_mc_")) / "p"
S = ALSession(ALProject.create(root, "mc"), backend, DemoFineTuner(), lang="en")
small = bulk("Ar", "fcc", a=5.3, cubic=True)
small.info["source"] = "small.cif"
S.add_structures([small])
n0 = len(S.pool())
out = S.monte_carlo(member, params=MCParams(temperature_k=100.0, n_equil=50, n_prod=200, thin=10, seed=5))
check("snapshots were added to the pool as candidates", len(out["added"]) == len(S.pool()) - n0 and len(out["added"]) >= 15, (len(out["added"]), out["duplicates"]))
check("the run is recorded in the project", S.project.data["mc_runs"][-1]["added"] == len(out["added"]) and S.project.data["mc_runs"][-1]["member"] == "demo")
S2 = ALSession(ALProject.open(root), backend, DemoFineTuner(), lang="en")
check("pool and record survive reopening", len(S2.pool()) == len(S.pool()) and len(S2.project.data["mc_runs"]) == 1)
try:
    S.monte_carlo(member, ids=["nope"]); check("unknown start ids refused", False)
except Exception as exc:
    check("unknown start ids refused", "no start structures" in str(exc), exc)
S.set_committee([member, dict(member, label="demo2", options={"epsilon": 0.012, "sigma": 3.4, "rc": 6.0})])
S.run_committee()
try:
    S.monte_carlo(member); check("Monte Carlo refused while a round is running", False)
except Exception as exc:
    check("Monte Carlo refused while a round is running", "before a round starts" in str(exc), exc)

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
