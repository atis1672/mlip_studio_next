"""Tests for active_learning/physics.py with invented 'models' (no ML packages)."""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import sys
from pathlib import Path
PROJ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJ))
import numpy as np
from ase import Atoms
from ase.build import bulk
from ase.calculators.lj import LennardJones

from active_learning.physics import build_frames, evaluate

results = []
def check(name, cond, extra=""):
    results.append((name, bool(cond))); print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))

def lj_answers(frames):
    es, fs = [], []
    for a in frames:
        a = a.copy(); a.calc = LennardJones(sigma=2.5, epsilon=0.01, rc=7.0)
        es.append(a.get_potential_energy()); fs.append(a.get_forces())
    return es, fs

cell = bulk("Cu", "fcc", a=3.6, cubic=True).repeat((2, 2, 2))
cell.rattle(0.05, seed=1)
mol = Atoms("OH2", positions=[[0, 0, 0], [0.96, 0, 0], [-0.24, 0.93, 0]])
structures = [cell, mol]

frames, layout = build_frames(structures, seed=4)
check("four frames per structure", len(frames) == 8 and [l["kind"] for l in layout[:4]] == ["original", "translation", "rotation", "permutation"])
check("originals are untouched copies", np.allclose(frames[0].positions, cell.positions) and frames[0] is not cell)
check("rotation keeps the cell consistent", abs(abs(np.linalg.det(frames[2].cell.array)) - abs(np.linalg.det(cell.cell.array))) < 1e-8)

# a Lennard-Jones model respects every symmetry (periodic and isolated)
e, f = lj_answers(frames)
rows = evaluate(e, f, layout)
check("an invariant model passes all three checks", len(rows) == 3 and all(r["ok"] for r in rows), rows)
check("deviations of an invariant model are tiny", all(r["max_dE_per_atom"] < 1e-9 and r["max_dF"] < 1e-9 for r in rows), rows)

# faulty models are caught
def tilted(frames):                  # energy depends on the absolute position: breaks translation
    e, f = lj_answers(frames)
    return [x + 0.05 * a.positions[:, 0].mean() for x, a in zip(e, frames)], f
e2, f2 = tilted(frames)
r2 = {r["kind"]: r for r in evaluate(e2, f2, layout)}
check("a model that depends on absolute position fails translation", not r2["translation"]["ok"] and r2["permutation"]["ok"], r2)

def not_rotating(frames):            # forces do not rotate with the structure: breaks rotation
    e, f = lj_answers(frames)
    return e, [np.asarray(x) * 0 + np.array([0.1, 0.0, 0.0]) for x in f]
e3, f3 = not_rotating(frames)
r3 = {r["kind"]: r for r in evaluate(e3, f3, layout)}
check("forces that do not rotate fail the rotation check", not r3["rotation"]["ok"] and r3["translation"]["ok"], r3)

def order_dependent(frames):         # energy depends on atom order: breaks permutation
    e, f = lj_answers(frames)
    return [x + 0.02 * float(np.dot(np.arange(len(a)), a.numbers)) / max(1, len(a)) for x, a in zip(e, frames)], f
e4, f4 = order_dependent(frames)
r4 = {r["kind"]: r for r in evaluate(e4, f4, layout)}
check("an energy that depends on the atom order fails the permutation check", not r4["permutation"]["ok"], r4)

check("same seed, same frames", np.allclose(build_frames(structures, seed=4)[0][2].positions, frames[2].positions))
check("different seed, different frames", not np.allclose(build_frames(structures, seed=5)[0][2].positions, frames[2].positions))
try:
    evaluate([np.nan] * 8, f, layout); check("a missing answer is an error", False)
except ValueError:
    check("a missing answer is an error", True)
check("tighter limits can fail a model that is only slightly off", not all(r["ok"] for r in evaluate(e2, f2, layout, tol_energy=1e-9)))

from active_learning.physics import judge_conservation, TOL_DRIFT
_good = [{"index": 0, "steps": 200, "dt_fs": 0.5, "drift_ev_atom_ps": 1e-5, "fluct_ev_atom": 1e-4}]
_bad = [{"index": 0, "steps": 200, "dt_fs": 0.5, "drift_ev_atom_ps": -0.5, "fluct_ev_atom": 0.3}]
check("a conserved total energy passes", judge_conservation(_good)[0]["ok"])
check("a drifting total energy fails, in either direction", not judge_conservation(_bad)[0]["ok"] and not judge_conservation([{**_bad[0], "drift_ev_atom_ps": 0.5}])[0]["ok"])
check("a NaN drift fails", not judge_conservation([{**_good[0], "drift_ev_atom_ps": float("nan")}])[0]["ok"])
check("an error in the run is carried as a failure", judge_conservation([{"index": 2, "error": "MD failed"}])[0] == {"index": 2, "ok": False, "error": "MD failed"})
check("the limit can be tightened", not judge_conservation(_good, tol_drift=1e-9)[0]["ok"] and TOL_DRIFT > 0)

failed = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} passed")
if failed:
    print("FAILED:", failed)
    sys.exit(1)
