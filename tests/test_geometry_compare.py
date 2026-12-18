"""Tests for core/reports/geometry_compare.py (reference vs MLIP structure comparison)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
from ase.build import molecule
from ase.spacegroup import crystal

from core.reports.geometry_compare import GeometryCompareError, compare_structures, format_report

results = []
def check(name, cond, extra=""):
    results.append((name, bool(cond))); print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))

rutile = crystal(["Ti", "O"], [(0, 0, 0), (0.3053, 0.3053, 0)], spacegroup=136, cellpar=[4.594, 4.594, 2.959, 90, 90, 90])
sc = rutile.repeat((2, 2, 3))
rng = np.random.default_rng(1)

same = compare_structures(sc, sc)
check("identical: zero RMSD and zero bond differences",
      same["displacement"]["rmsd"] < 1e-9 and all(b["max_abs_diff"] < 1e-9 for b in same["bonds"].values()))
check("identical: Ti-O bonds found", "O-Ti" in same["bonds"] and same["bonds"]["O-Ti"]["n"] > 0)

t = sc.copy(); t.set_cell(sc.cell.array * 1.02, scale_atoms=True)
r = compare_structures(sc, t)
check("cell scaled 2 %: a, b, c and volume percentages", abs(r["cell"]["a"]["pct"] - 2.0) < 1e-6 and abs(r["cell"]["volume"]["pct"] - 6.1208) < 1e-3, r["cell"]["volume"]["pct"])
check("cell scaled 2 %: bonds grow by about 2 %", abs(r["bonds"]["O-Ti"]["mean_diff"] / r["bonds"]["O-Ti"]["ref_mean"] - 0.02) < 1e-6)

s = sc.copy(); s.positions += np.array([0.5, -0.2, 0.1])
check("rigid translation is not counted as displacement", compare_structures(sc, s)["displacement"]["rmsd"] < 1e-9)

n = sc.copy(); n.positions += rng.normal(0, 0.03, n.positions.shape)
rn = compare_structures(sc, n)
check("noise 0.03 A/axis gives RMSD about 0.052 A", 0.04 < rn["displacement"]["rmsd"] < 0.065, rn["displacement"]["rmsd"])

w = sc.copy(); w.positions[0] += sc.cell.array[0]          # one atom moved a whole cell vector: same place in a crystal
check("whole cell shift of an atom is the same position", compare_structures(sc, w)["displacement"]["rmsd"] < 1e-9)

# test file written with other periodic images (wrapped into 0..1): bonds must still be the same bonds
wr = sc.copy(); wr.set_scaled_positions(wr.get_scaled_positions(wrap=True))
rw = compare_structures(sc, wr)
check("wrapped copy: bond differences stay zero", max(b["max_abs_diff"] for b in rw["bonds"].values()) < 1e-9)
sh = sc.copy(); sh.positions += np.array([0.7, 0.0, 0.0]); sh.wrap()
rs = compare_structures(sc, sh)
check("shifted and wrapped copy: bonds and RMSD unchanged", max(b["max_abs_diff"] for b in rs["bonds"].values()) < 1e-9 and rs["displacement"]["rmsd"] < 1e-9)

perm = rng.permutation(len(sc)); p = sc[perm]
try:
    compare_structures(sc, p); check("different order is refused", False)
except GeometryCompareError:
    check("different order is refused", True)
rp = compare_structures(sc, p, match_order=True)
check("match_order pairs atoms back", rp["displacement"]["rmsd"] < 1e-9 and rp["notes"])

try:
    compare_structures(sc, sc.repeat((2, 1, 1))); check("different atom count is refused", False)
except GeometryCompareError:
    check("different atom count is refused", True)
try:
    compare_structures(molecule("H2O"), molecule("H2O")); check("non-periodic is refused", False)
except GeometryCompareError:
    check("non-periodic is refused", True)

txt_tr, txt_en = format_report(r, "ref", "mlip", "tr"), format_report(r, "ref", "mlip", "en")
check("report text TR/EN", "Geometri karşılaştırması" in txt_tr and "Geometry comparison" in txt_en and "O-Ti" in txt_en)

bad = sum(1 for _, ok in results if not ok)
print(f"\n{len(results) - bad}/{len(results)} checks passed")
sys.exit(1 if bad else 0)
