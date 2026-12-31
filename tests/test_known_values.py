"""The Workbench's calculations against independent values (stage 45), with ASE's EMT standing in for an MLIP: two routes to
the same number, a published example (Au on Al(100), ASE's NEB tutorial) or a direct calculation without the program."""
import os, sys, tempfile
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "calculators"))
os.environ.setdefault("MLIP_STUDIO_SETTINGS_DIR", tempfile.mkdtemp())
import mlip_worker as w
from ase import units
from ase.build import add_adsorbate, bulk, fcc100, fcc111
from ase.calculators.emt import EMT
from ase.io import write
from ase.optimize import BFGS

w.log = lambda *a, **k: None
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (str(extra) and not cond) else ""), flush=True)


ctx = lambda **k: w.Ctx({"model_family": "TEST", **k}, EMT())  # noqa: E731
tmp = lambda: Path(tempfile.mkdtemp())  # noqa: E731

r = w.step_cell(ctx(), bulk("Cu", cubic=True), {"fmax": 1e-4}, "bulk", 2, tmp())
cu, v = r["out_atoms"], r["results"]["volume_a3"]
a0 = float(cu.cell.lengths()[0])
eos = w.step_eos(ctx(), cu.copy(), {"strain_pct": 2, "relax_ions": False}, "bulk", 2, tmp())["results"]
c = np.array(w.step_elastic(ctx(), cu.copy(), {"points": "4", "relax_ions": False}, "bulk", 2, tmp())["results"]["c_gpa"])
b_el = (c[0, 0] + 2 * c[0, 1]) / 3
check(f"cell relaxation and EOS give the same volume ({v:.4f}, {eos['v0_a3']:.4f} Å³)", abs(eos["v0_a3"] / v - 1) < 1e-4)
check(f"EOS and elastic constants give the same bulk modulus ({eos['bulk_modulus_gpa']:.1f}, {b_el:.1f} GPa)", abs(eos["bulk_modulus_gpa"] / b_el - 1) < 0.01)
p = w.step_cell(ctx(), cu.copy(), {"fmax": 1e-4, "pressure_gpa": 10}, "bulk", 2, tmp())["out_atoms"]
p.calc = EMT()
check("relaxation at 10 GPa ends at 10 GPa", abs(-p.get_stress()[:3].mean() / units.GPa - 10) < 0.01)

r = w.step_surf(ctx(), cu.copy(), {"hkl": "1,1,1", "layers": 6, "fmax": 1e-3}, "bulk", 2, tmp())["results"]
s = fcc111("Cu", (1, 1, 6), a=a0, vacuum=10)
s.calc = EMT()
BFGS(s, logfile=None).run(fmax=1e-3)
one = bulk("Cu", a=a0)
one.calc = EMT()
g = (s.get_potential_energy() - 6 * one.get_potential_energy()) / 2 / np.linalg.norm(np.cross(s.cell[0], s.cell[1])) * 16.0217663
check(f"surface energy of Cu(111) equals a direct calculation ({r['gamma_j_m2']:.4f} J/m²)", abs(r["gamma_j_m2"] - g) < 1e-3, g)
r = w.step_vac(ctx(), cu.copy(), {"index": 1, "supercell": "3x3x3", "fmax": 1e-3}, "bulk", 2, tmp())["results"]
h = cu.repeat(3)
h.calc = EMT()
e = h.get_potential_energy()
del h[0]
BFGS(h, logfile=None).run(fmax=1e-3)
check(f"vacancy energy of copper equals a direct calculation ({r['e_vacancy_ev']:.4f} eV)", abs(r["e_vacancy_ev"] - (h.get_potential_energy() - e * 107 / 108)) < 1e-3)

s = fcc100("Al", (2, 2, 3), vacuum=10)
add_adsorbate(s, "Au", 1.7, "hollow")
s.center(axis=2, vacuum=4)
f = s.copy()
f[-1].x += f.cell[0, 0] / 2
d = tmp()
write(d / "f.traj", f)
r = w.step_neb(ctx(), s, {"final_file": str(d / "f.traj"), "n_images": 5}, "slab", 2, tmp())
q = r["results"]
check(f"NEB: Au hops on Al(100) over 0.35-0.39 eV, the same both ways ({q['barrier_forward_ev']:.3f} eV)",
      0.35 < q["barrier_forward_ev"] < 0.39 and abs(q["barrier_forward_ev"] - q["barrier_backward_ev"]) < 2e-3 and q["converged"], q["barrier_forward_ev"])
ts = w.step_ts(ctx(), r["out_atoms"].copy(), {}, "slab", 2, tmp())["results"]
i = s.copy()
i.calc = EMT()
i.set_constraint(r["out_atoms"].constraints)
BFGS(i, logfile=None).run(fmax=0.01)
check("TS search finds the saddle point of the NEB", ts["converged"] and ts["curvature"] < 0 and abs(ts["energy_ev"] - i.get_potential_energy() - q["barrier_forward_ev"]) < 0.01, ts["energy_ev"])

big = cu.repeat(2)
np.random.seed(1)
r = w.step_md(ctx(), big.copy(), {"steps": 1000, "timestep_fs": 4, "temperature_k": 600, "traj_interval": 10}, "bulk", 2, tmp(), "nve")["results"]
check("NVE conserves the energy", abs(r["energy_drift_ev_atom_ps"]) < 2e-5, r["energy_drift_ev_atom_ps"])
np.random.seed(2)
md = w.step_md(ctx(), big.copy(), {"steps": 6000, "timestep_fs": 4, "temperature_k": 300, "traj_interval": 10}, "bulk", 2, tmp(), "npt")["results"]
mc = w.mc_chain(big.copy(), EMT(), 300, 100, 500, method="hmc", pressure_ev_a3=0.0, p_vol=0.5, seed=3)
vm = np.array(mc["volumes"])
check(f"molecular dynamics and Monte Carlo give the same volume at 300 K ({md['avg_volume_a3'] / big.get_volume():.4f}, {vm.mean() / big.get_volume():.4f} V0)",
      abs(md["avg_volume_a3"] / vm.mean() - 1) < 0.005)

# ---- texts ----------------------------------------------------------------------------------------------------------
from core.results.result_models import INTERNAL
from core.results.result_models import INTERNAL
from services.i18n.i18n import STRINGS
seen = {}
for sid, res in (("mc", w.step_mc(ctx(), cu.copy(), {"method": "hmc", "n_equil": 5, "n_prod": 30, "uncertainty_model": "none"}, "bulk", 2, tmp())["results"]),
                 ("nve", r), ("npt", md), ("ts", ts), ("neb", q), ("eos", eos)):
    seen.update({k: sid for k, x in res.items() if not isinstance(x, (list, dict)) and x is not None})
check("Inspector: every quantity of these steps has a Turkish and an English name", not [k for k in seen if "ins_q_" + k not in STRINGS and k not in INTERNAL], [k for k in seen if "ins_q_" + k not in STRINGS])
orb = ctx(model_family="ORB", model_variant="orb-v3-conservative-inf-mpa")
n1 = w._check_model_note(orb, ModuleNotFoundError("No module named 'mace'"))
check("missing check model: says that the result is not affected and names a model of the same environment", "No module" not in n1 and "ORB/orb-v3-conservative-20-mpa" in n1, n1)
check("another fault of the check model is still shown", "boom" in w._check_model_note(orb, RuntimeError("boom")))

bad = [n for n, k in results if not k]
print(f"{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
