"""Kinetic Monte Carlo from NEB barriers (plan stage 10b). No model package needed (EMT for the NEB step).

Checks against exact results:
* simple cubic lattice, one site, six hops of length a with rate k: D = k a^2 in every direction;
* the same with one isotropic event of multiplicity 6;
* two sites A <-> B: time fractions pi_B / pi_A = k_AB / k_BA (detailed balance), and equal to the rate-matrix solution;
* Arrhenius fit over four temperatures recovers the barrier entered and D0 = nu a^2;
* a correlated path (A always hops right, B always left) gives D ~ 0 although the uncorrelated formula is not zero;
* events are taken from a real NEB step of a Workbench run (O on Cu(111), fcc -> hcp, EMT)."""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import json, math, subprocess, sys, tempfile
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.reports import kmc as K

results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


a, Ea, nu, T = 2.0, 0.5, 10.0, 600.0
k = nu * 1e12 * math.exp(-Ea / (K.KB_EV * T))
exact = k * (a * 1e-10) ** 2
cubic = [K.Event("S", "S", Ea, nu, v) for v in ((a, 0, 0), (-a, 0, 0), (0, a, 0), (0, -a, 0), (0, 0, a), (0, 0, -a))]
r = K.simulate(cubic, T, 400, 2000, 1)
check(f"simple cubic: D = k a^2 ({r['d_m2_s']:.3e} vs {exact:.3e} +- {r['d_err_m2_s']:.1e} m2/s)", abs(r["d_m2_s"] - exact) < 3 * r["d_err_m2_s"])
check("simple cubic: every diagonal element of the tensor = k a^2",
      all(abs(dx - exact) < 3.5 * e for dx, e in zip(r["d_tensor_diag_m2_s"], r["d_tensor_err_m2_s"])), r["d_tensor_diag_m2_s"])
check("simple cubic: the uncorrelated formula is exact here and equal to k a^2",
      r["uncorrelated_exact"] and abs(r["d_uncorrelated_m2_s"] - exact) < 1e-6 * exact)
check("mean waiting time = 1 / (6 k)", abs(r["mean_wait_s"] - 1 / (6 * k)) < 0.03 / (6 * k), (r["mean_wait_s"], 1 / (6 * k)))
r = K.simulate([K.Event("S", "S", Ea, nu, None, a, 6)], T, 400, 2000, 2)
check(f"isotropic, multiplicity 6: D = k a^2 ({r['d_m2_s']:.3e} +- {r['d_err_m2_s']:.1e})", abs(r["d_m2_s"] - exact) < 3 * r["d_err_m2_s"])

two = [K.Event("A", "B", 0.40, 10, None, 1.5), K.Event("B", "A", 0.30, 10, None, 1.5)]
r = K.simulate(two, 500, 200, 2000, 3)
ratio = math.exp(-0.1 / (K.KB_EV * 500))
fr = r["time_fraction"]
check(f"two sites: pi_B/pi_A = exp(-dE/kT) ({fr['B'] / fr['A']:.4f} vs {ratio:.4f})", abs(fr["B"] / fr["A"] - ratio) < 0.05 * ratio)
pe = r["time_fraction_exact"]
check("two sites: rate-matrix solution equals detailed balance", abs(pe["B"] / pe["A"] - ratio) < 1e-9)

res = K.run(cubic, [400, 500, 600, 800], 200, 1000, 5)
fit = res["arrhenius"]
check(f"Arrhenius: Ea = 0.5 eV ({fit['ea_ev']:.4f} +- {fit['ea_err_ev']:.4f})", abs(fit["ea_ev"] - Ea) < 3 * fit["ea_err_ev"] + 0.005)
check(f"Arrhenius: D0 = nu a^2 = 4e-7 m2/s ({fit['d0_m2_s']:.3e})", abs(math.log(fit["d0_m2_s"] / (nu * 1e12 * (a * 1e-10) ** 2))) < 3 * fit["d0_rel_err"] + 0.05)

corr = [K.Event("A", "B", 0.3, 10, (1.0, 0, 0)), K.Event("B", "A", 0.3, 10, (-1.0, 0, 0))]
r = K.simulate(corr, 500, 100, 1000, 4)
check("correlated path (A always right, B always left): D ~ 0, the uncorrelated formula is flagged as not exact",
      not r["uncorrelated_exact"] and r["d_m2_s"] < 1e-3 * r["d_uncorrelated_m2_s"], (r["d_m2_s"], r["d_uncorrelated_m2_s"]))

dead = [K.Event("A", "B", 0.3, 10, None, 1.0)]
r = K.simulate(dead, 500, 10, 50, 1)
check("a site with no way out is reported", r["dead_ends"] == ["B"] and r["n_trapped"] == 10)
for bad, why in ((K.Event("A", "B", -0.1, 10, None, 1.0), "negative barrier"),
                 (K.Event("A", "B", 0.3, 10, (1, 0, 0), 0, 2), "vector with multiplicity 2"),
                 (K.Event("A", "B", 0.3, 0.0, None, 1.0), "zero attempt frequency")):
    try:
        bad.validate()
        check(f"refused: {why}", False)
    except ValueError:
        check(f"refused: {why}", True)
lines = K.report_lines(K.run(cubic, [500, 600], 50, 200, 1), True)
check("report: per-temperature lines, Arrhenius line and the limits (Turkish)",
      any(l.startswith("T = 500 K") for l in lines) and any("Arrhenius" in l for l in lines) and "Sınırlar" in lines[-1])

# ---- events from a Workbench NEB step ------------------------------------------------------------------------------------
from ase.build import fcc111, add_adsorbate
from ase.io import write
tmp = Path(tempfile.mkdtemp())
slab = fcc111("Cu", (2, 2, 3), vacuum=7.0, a=3.59)
IS = slab.copy(); add_adsorbate(IS, "O", 1.2, "fcc")
FS = slab.copy(); add_adsorbate(FS, "O", 1.2, "hcp")
write(tmp / "IS.extxyz", IS); write(tmp / "FS.extxyz", FS)
spec = {"structure_path": str(tmp / "IS.extxyz"), "output_dir": str(tmp / "run"), "model_family": "EMT", "model_variant": "",
        "device": "cpu", "lang": "en", "chain": True, "on_fail": "stop",
        "steps": [{"id": "neb", "params": {"final_file": str(tmp / "FS.extxyz"), "n_images": 3, "method": "neb", "fmax": 0.1,
                                           "steps": 150, "optimizer": "FIRE", "ts_freq_check": False}}]}
(tmp / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
p = subprocess.run([sys.executable, "-u", str(ROOT / "services/calculators/mlip_worker.py"), str(tmp / "spec.json"), str(tmp / "out.json")],
                   capture_output=True, text=True, timeout=900, encoding="utf-8", errors="replace")
rj = tmp / "run" / "results.json"
check("worker: NEB step ran and wrote results.json", rj.exists(), p.stdout[-400:] + p.stderr[-400:])
if rj.exists():
    neb = json.loads(rj.read_text(encoding="utf-8"))["structures"][0]["steps"][0]["results"]
    rows = K.events_from_results(rj, "fcc", "hcp", 10.0, isotropic=False)
    check("import: forward and backward events with the NEB barriers", len(rows) == 2 and rows[0]["barrier_ev"] == neb["barrier_forward_ev"]
          and rows[1]["barrier_ev"] == neb["barrier_backward_ev"] and rows[0]["from_site"] == "fcc" and rows[1]["from_site"] == "hcp", rows)
    v = np.asarray(rows[0]["vector"])
    check(f"import: hop vector of the O atom, fcc-hcp distance a/sqrt(6) = {3.59 / math.sqrt(2) / math.sqrt(3):.3f} A in plane "
          f"({np.linalg.norm(v[:2]):.3f})", abs(np.linalg.norm(v[:2]) - 3.59 / math.sqrt(2) / math.sqrt(3)) < 0.15
          and np.allclose(rows[1]["vector"], -v) and "O" in rows[0]["label"], rows[0])
    iso = K.events_from_results(rj, "fcc", "hcp", 10.0, isotropic=True)
    check("import: isotropic keeps the length, no vector", iso[0]["vector"] is None and abs(iso[0]["length_a"] - np.linalg.norm(v)) < 1e-3)
    out = K.run(K.events_from_dicts(iso), [300, 400], 50, 200, 1)
    check("import: the imported events run", all(q["d_m2_s"] and q["d_m2_s"] > 0 for q in out["points"]))
    empty = tmp / "empty_results.json"
    empty.write_text(json.dumps({"structures": [{"structure_path": "x.cif", "steps": [{"id": "sp", "status": "ok", "results": {}}]}]}), encoding="utf-8")
    check("import: a file with no NEB step gives no events", K.events_from_results(empty) == [])

print(f"\n{sum(ok for _, ok in results)}/{len(results)} passed")
sys.exit(0 if all(ok for _, ok in results) else 1)
