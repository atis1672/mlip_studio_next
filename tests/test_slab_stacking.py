"""The stacking of slabs (stage 70). Every atom of a slab must have only neighbour distances that the crystal has, and an atom away from the two
faces all of them. Two errors are guarded: the Slab and Defect Builder (2.3.0, 2.4.0) repeated a unit whose stacking vector had been put upright,
and ASE 3.30's surface(periodic=True), used by the adsorption and surface-energy steps (2.0.0 to 2.4.0), now and then folded an atom of the bottom
layer to a wrong place on top. Needs only ase and numpy."""
import sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "calculators"))
import mlip_worker as w
from ase import Atoms
from ase.build import bulk
from ase.neighborlist import neighbor_list
from ase.spacegroup import crystal
from core.structure import builders as bd

results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (str(extra) and not cond) else ""), flush=True)


REACH = 4.5


def shells(a):
    """For every atom the sorted (neighbour element, distance) list within REACH."""
    i, j, d = neighbor_list("ijd", a, REACH)
    z = a.numbers
    out = [[] for _ in range(len(a))]
    for p, q, r in zip(i, j, d):
        out[p].append((int(z[q]), round(float(r), 6)))
    return [sorted(x) for x in out]


def same(p, q):
    return len(p) == len(q) and all(a[0] == b[0] and abs(a[1] - b[1]) < 2e-3 for a, b in zip(p, q))


def faults(slab, crystal_, whole=True):
    """(atoms with a neighbour distance the crystal does not have, atoms away from the faces whose neighbours are not those of a site of the crystal)."""
    ref = {}
    for z, s in zip(crystal_.numbers, shells(crystal_)):
        ref.setdefault(int(z), []).append(s)
    known = {z: sorted({x for s in v for x in s}) for z, v in ref.items()}
    tab = {z: {n: np.array([d for m, d in v if m == n]) for n in {m for m, _d in v}} for z, v in known.items()}
    zc = slab.positions[:, 2]
    far = np.minimum(zc - zc.min(), zc.max() - zc) > REACH + 0.05
    strange = inside = 0
    for k, s in enumerate(shells(slab)):
        z = int(slab.numbers[k])
        strange += any(n not in tab[z] or np.abs(tab[z][n] - d).min() > 2e-3 for n, d in s)
        inside += bool(far[k] and not any(same(s, q) for q in ref[z]))
    return strange, inside


anatase = crystal(["Ti", "O"], [(0, 0, 0), (0, 0, 0.208)], spacegroup=141, cellpar=[3.785, 3.785, 9.514, 90, 90, 90])
rutile = crystal(["Ti", "O"], [(0, 0, 0), (0.305, 0.305, 0)], spacegroup=136, cellpar=[4.594, 4.594, 2.959, 90, 90, 90])
zirconia = crystal(["Zr", "O", "O"], [(0.2754, 0.0395, 0.2083), (0.0700, 0.3317, 0.3447), (0.4496, 0.7569, 0.4792)], spacegroup=14, cellpar=[5.150, 5.212, 5.317, 90, 99.23, 90])
triclinic = Atoms("SiOAl", scaled_positions=[(0.02, 0.05, 0.1), (0.4, 0.55, 0.3), (0.7, 0.2, 0.75)], cell=[[4.3, 0.2, 0.1], [0.9, 5.1, 0.3], [-0.7, 0.8, 5.9]], pbc=True)
CASES = [("anatase", anatase, [(1, 0, 1), (0, 0, 1), (1, 0, 0), (1, 1, 2)]), ("rutile", rutile, [(1, 1, 0), (1, 0, 1), (1, 0, 0)]),
         ("copper", bulk("Cu", cubic=True), [(1, 1, 1), (2, 1, 1), (1, 0, 0)]), ("copper, primitive cell", bulk("Cu"), [(1, 1, 1), (1, 0, 1)]),
         ("silicon", bulk("Si", cubic=True), [(1, 1, 1), (1, 1, 0), (2, 1, 0)]), ("magnesium", bulk("Mg"), [(1, 0, 0), (0, 0, 1), (1, 0, 1)]),
         ("MgO", bulk("MgO", "rocksalt", a=4.21, cubic=True), [(1, 1, 1), (1, 0, 0)]), ("monoclinic ZrO2", zirconia, [(1, 1, 1), (-1, 1, 1), (0, 0, 1)]),
         ("a triclinic crystal", triclinic, [(0, 0, 1), (1, 1, 0), (1, -1, 2)])]
for name, a, planes in CASES:
    bad, n, thick = [], 0, 0
    for hkl in planes:
        for term in bd.terminations(a, hkl):
            for k in range(1, 7):
                s = bd.build_slab(a, hkl, k, 12.0, termination=term["index"])
                f = faults(s, a)
                n += 1
                thick += np.ptp(s.positions[:, 2]) > 2 * REACH + 0.2
                if any(f) or len(s) != k * len(a) or bd.slab_report(s, a)["top"] != term["label"]:
                    bad.append((hkl, term["label"], k, f, len(s)))
    check(f"builder, {name}: {n} slabs (each termination, 1 to 6 units) are pieces of the crystal, the chosen layer on top", not bad and thick > 0, bad[:4])

u = bd.oriented_unit(anatase, (1, 0, 1))
check("the oriented unit repeats as the crystal itself, in all three directions", faults(u.repeat((1, 1, 1)), anatase)[0] == 0 and abs(u.get_volume() / anatase.get_volume() - 1) < 1e-9)
check("the plane holds the first two vectors and the normal is that of (hkl)", all(abs(np.linalg.det(m) * np.sign(np.linalg.det(np.array(a.cell))) - 1) < 1e-9 and not (m[:2] @ np.array(h)).any()
      for _n, a, hs in CASES for h in hs for m in [bd.plane_vectors(a.cell, h)]))
s = bd.build_slab(anatase, (1, 0, 1), 3, 15.0, repeat=(1, 2))
check("vacuum and an upright c as before", abs(s.cell[2, 0]) < 1e-9 and abs(s.cell[2, 1]) < 1e-9 and abs(bd.slab_report(s, anatase)["vacuum_a"] - 15.0) < 1e-6 and s.positions[:, 2].min() > 7.0, bd.slab_report(s, anatase))

# ---- the slabs that the calculation steps make: the fault of ASE came with the last digits of the cell, so several lattice constants --------
bad, n = [], 0
for name, a, planes in CASES[:7]:
    for hkl in planes:
        for k in range(1, 7):
            for scale in (1.0, 1.0013, 0.9971, 1.0059):
                x = a.copy()
                x.set_cell(np.array(a.cell) * scale, scale_atoms=True)
                s = w.build_slab(x, hkl, k, 14.0)
                n += 1
                f = faults(s, x)
                if any(f) or not all(s.pbc):
                    bad.append((name, hkl, k, scale, f))
check(f"adsorption and surface-energy steps: {n} slabs are pieces of the crystal", not bad, bad[:5])
s = w.build_slab(bulk("Cu", cubic=True), (1, 1, 1), 3, 14.0)
check("steps: vacuum as asked, half of it on each side", abs(s.positions[:, 2].min() - 7.0) < 1e-6 and abs(s.cell[2, 2] - s.positions[:, 2].max() - 7.0) < 1e-6, s.cell)

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
