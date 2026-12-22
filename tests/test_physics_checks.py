"""Physics checks of the other steps (stage 44): vibrations without rigid motions, warnings where a number cannot be trusted.
ASE's EMT and simple models stand in for an MLIP."""
import os, sys, tempfile
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "calculators"))
import mlip_worker as w
from ase import Atoms, units
from ase.build import bulk, molecule
from ase.calculators.emt import EMT
from ase.optimize import BFGS

w.log = lambda *a, **k: None
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (str(extra) and not cond) else ""), flush=True)


ctx = lambda: w.Ctx({"model_family": "TEST"}, EMT())  # noqa: E731
tmp = lambda: Path(tempfile.mkdtemp())  # noqa: E731
says = lambda r, *k: any(any(x in y for x in k) for y in r["warnings"])  # noqa: E731

for name, rigid in (("H2O", 6), ("CO2", 5), ("N2", 5), ("CH4", 6)):
    a = molecule(name)
    a.calc = EMT()
    BFGS(a, logfile=None).run(fmax=1e-4, steps=500)
    r = w.step_freq(ctx(), a, {"indices": "all"}, "molecule", None, tmp())["results"]
    f = np.array(r["frequencies_cm1"])
    vib = np.delete(f, np.argsort(abs(f))[:rigid])
    zpe = 0.5 * vib[vib > 0].sum() * units.invcm
    check(f"{name}: {rigid} rigid modes left out, ZPE and thermal energy from the {len(f) - rigid} vibrations",
          r["n_rigid"] == rigid and abs(r["zpe_ev"] - zpe) < 2e-5 and r["n_imag"] == int((vib < 0).sum()) and r["u_vib_ev"] < zpe + 0.02, r)
cu = bulk("Cu", cubic=True)
r = w.step_freq(ctx(), cu.copy(), {"indices": "all"}, "bulk", None, tmp())["results"]
check("crystal at Γ: the three acoustic modes are not imaginary frequencies", r["n_rigid"] == 3 and r["n_imag"] == 0, r["imag_cm1"])
r = w.step_freq(ctx(), cu.copy(), {"indices": "list", "index_list": "1"}, "bulk", None, tmp())["results"]
check("one atom of a crystal: nothing is left out", r["n_rigid"] == 0)

try:
    r = w.step_eos(ctx(), bulk("Cu", cubic=True, a=3.75), {"strain_pct": 1.0, "relax_ions": False}, "bulk", None, tmp())
except ValueError as exc:
    r = {"warnings": [str(exc)]}
check("EOS far from the minimum: V0 outside the range is reported", says(r, "dışında", "outside"), r["warnings"])
r = w.step_eos(ctx(), bulk("Cu", cubic=True, a=3.6), {"strain_pct": 2.0, "relax_ions": False}, "bulk", None, tmp())
check("EOS around the minimum: no warning", not r["warnings"], r["warnings"])
r = w.step_elastic(ctx(), bulk("Cu", cubic=True, a=3.7), {"points": "2", "relax_ions": False}, "bulk", None, tmp())
check("elastic constants of a strained cell: the residual stress is reported", says(r, "gerilme", "stress of"), r["warnings"])
r = w.step_elastic(ctx(), bulk("Cu", cubic=True, a=3.59), {"points": "2", "relax_ions": False}, "bulk", None, tmp())
c = np.array(r["results"]["c_gpa"])
check("elastic constants of relaxed copper: no warning, cubic, C11 > C12", not r["warnings"] and abs(c[0, 0] - c[2, 2]) < 0.1 and c[0, 0] > c[0, 1] > 0, (r["warnings"], c))

np.random.seed(0)
sc = bulk("Cu", cubic=True).repeat(2)
r = w.step_md(ctx(), sc.copy(), {"steps": 300, "timestep_fs": 2.0, "traj_interval": 5}, "bulk", None, tmp(), "nvt", ("msd",))
check("MSD of a solid: only vibrations, D has no meaning; Langevin slows diffusion", says(r, "titreşiyor", "vibrate") and says(r, "Langevin"), r["warnings"])
r = w.step_md(ctx(), sc.copy(), {"steps": 300, "timestep_fs": 2.0, "traj_interval": 5}, "bulk", None, tmp(), "nve")
check("NVE from a relaxed crystal: the halved temperature is explained", says(r, "NVE"), (r["results"]["avg_temperature_k"], r["warnings"]))
t = np.arange(200)
walk = {"msd_a2": (0.05 * t).tolist(), "lag_fs": (10.0 * t).tolist()}
check("MSD of a random walk: no warning, exponent 1", not w.msd_check(walk, {}, "Bussi") and walk["exponent"] == 1.0, walk.get("exponent"))
r = w.step_vac(ctx(), bulk("Cu", cubic=True), {"index": 1}, "bulk", None, tmp())
check("vacancy in a small cell: the interaction with its images is reported", says(r, "görüntü", "image"), r["warnings"])
r = w.step_phon(ctx(), bulk("Cu"), {"supercell": "3x3x3", "npoints": 40, "dos_mesh": 6}, "bulk", None, tmp())
check("phonons of copper: stable, no LO-TO note for an element", r["results"]["dynamically_stable"] and not r["warnings"], r["warnings"])

bad = [n for n, k in results if not k]
print(f"{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
