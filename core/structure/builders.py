"""Slab and point-defect builders (plan stage 34). Pure ASE/numpy, runs in the program itself.

Slabs: every distinct termination of an (hkl) surface, a thickness in layers or Å, vacuum, in-plane repeat, and the
checks that matter before a surface calculation: stoichiometric or not, same top and bottom, the out-of-plane dipole
of formal charges (a polar surface warns), the thickness.
Defects: vacancy, substitution, interstitial (the largest empty sphere, from the pore code) and antisite in a supercell
of at least a chosen size, saved with its host supercell so the "defect formation energy" step can use both.
"""
from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path

import numpy as np

# Formal oxidation states for the polarity estimate (the most common one); others count as 0 (no estimate).
FORMAL = {"O": -2, "S": -2, "Se": -2, "F": -1, "Cl": -1, "Br": -1, "I": -1, "N": -3, "H": 1, "Li": 1, "Na": 1, "K": 1,
          "Rb": 1, "Cs": 1, "Be": 2, "Mg": 2, "Ca": 2, "Sr": 2, "Ba": 2, "Zn": 2, "Cd": 2, "Al": 3, "Ga": 3, "In": 3,
          "Sc": 3, "Y": 3, "La": 3, "Ti": 4, "Zr": 4, "Hf": 4, "Si": 4, "Ge": 4, "Sn": 4, "Ce": 4, "V": 5, "Nb": 5,
          "Ta": 5, "Cr": 3, "Mo": 6, "W": 6, "Mn": 2, "Fe": 3, "Co": 2, "Ni": 2, "Cu": 2, "Ag": 1, "Pb": 2, "Bi": 3}


def _layers(z: np.ndarray, tol: float) -> list[np.ndarray]:
    """Indices grouped into layers along z (sorted), atoms closer than tol in z share a layer."""
    order = np.argsort(z)
    groups, cur = [], [order[0]]
    for a, b in zip(order[:-1], order[1:]):
        if z[b] - z[a] > tol:
            groups.append(np.array(cur))
            cur = [b]
        else:
            cur.append(b)
    groups.append(np.array(cur))
    return groups


def plane_vectors(cell, hkl) -> np.ndarray:
    """Three vectors of the lattice in whole numbers (rows, determinant 1): two short ones in the (hkl) plane and one to the next plane.
    The same choice as ASE's ``surface``, so the in-plane cells are the usual ones."""
    from ase.build.general_surface import ext_gcd
    h, k, l = (int(x) for x in hkl)
    if (h, k, l) == (0, 0, 0):
        raise ValueError("(0 0 0) is not a plane")
    g = math.gcd(h, k, l)
    h, k, l = h // g, k // g, l // g
    if k == l == 0:
        m = [(0, 1, 0), (0, 0, 1), (1, 0, 0)]
    elif h == l == 0:
        m = [(0, 0, 1), (1, 0, 0), (0, 1, 0)]
    elif h == k == 0:
        m = [(1, 0, 0), (0, 1, 0), (0, 0, 1)]
    else:
        p, q = ext_gcd(k, l)
        a1, a2, a3 = np.asarray(cell, float)
        k1 = np.dot(p * (k * a1 - h * a2) + q * (l * a1 - h * a3), l * a2 - k * a3)
        k2 = np.dot(l * (k * a1 - h * a2) - k * (l * a1 - h * a3), l * a2 - k * a3)
        if abs(k2) > 1e-10:
            i = -int(round(k1 / k2))
            p, q = p + i * l, q - i * k
        a, b = ext_gcd(p * k + q * l, h)
        d = abs(math.gcd(l, k))
        m = [(p * k + q * l, -p * h, -q * h), (0, l // d, -k // d), (b, a * p, a * q)]
    m = np.array(m, int)
    if np.linalg.det(m) * np.linalg.det(np.asarray(cell, float)) < 0:    # right-handed, so that the normal points up
        m[2] *= -1
    return m


def oriented_unit(bulk, hkl, basis=None) -> "Atoms":
    """One repeat unit of the bulk with (hkl) as its bottom plane: a and b lie in the plane (z = 0), c is the crystal's own vector to the next
    unit. c is as a rule not perpendicular to the plane (fcc (111), anatase (101)), so the height of the unit is ``cell[2, 2]``, not the
    length of c. A cell with c put upright would stack every unit straight above the one below, which is another crystal.
    ``basis``: own whole-number vectors (rows as in ``plane_vectors``) in place of the usual ones."""
    from ase import Atoms
    m = plane_vectors(bulk.cell, hkl) if basis is None else np.asarray(basis, int)
    f = np.linalg.solve(m.T.astype(float), bulk.get_scaled_positions(wrap=False).T).T
    f -= np.floor(f + 1e-9)                                          # an atom on the lower face stays there
    a, b, c = m @ np.array(bulk.cell)
    x = a / np.linalg.norm(a)
    z = np.cross(a, b) / np.linalg.norm(np.cross(a, b))
    turn = np.array([x, np.cross(z, x), z]).T
    cell = np.array([a, b, c]) @ turn
    cell[np.abs(cell) < 1e-12] = 0.0
    return Atoms(numbers=bulk.numbers, cell=cell, scaled_positions=f, pbc=True)


def terminations(bulk, hkl, tol: float = 0.3) -> list[dict]:
    """Distinct terminations: the shift (fraction of the repeat unit along z) that puts each layer on top, and what the
    top layer holds. Layers are found in the middle of three stacked units, so a layer cut by the cell edge stays whole.
    Layers with the same composition and the same layer below count once."""
    u = oriented_unit(bulk, hkl)
    c = u.cell[2, 2]
    v = u.repeat((1, 1, 3))
    z = v.get_positions()[:, 2]
    groups = _layers(z, tol)
    sym = np.array(v.get_chemical_symbols())
    seen, out = set(), []
    for i, g in enumerate(groups):
        if not (c - 1e-6 <= float(np.mean(z[g])) < 2 * c - 1e-6) or i == 0:
            continue
        top = Counter(sym[g])
        below = Counter(sym[groups[i - 1]])
        key = (tuple(sorted(top.items())), tuple(sorted(below.items())))
        if key in seen:
            continue
        seen.add(key)
        zt = float(np.max(z[g])) + tol / 2          # just above the layer's highest atom (layers can be rumpled)
        label = "".join(f"{e}{n if n > 1 else ''}" for e, n in sorted(top.items()))
        out.append({"index": len(out), "label": label, "shift": (zt / c) % 1.0})
    if not out and tol > 1e-3:                       # a high-index plane: its layers lie closer together than the tolerance
        return terminations(bulk, hkl, tol / 2)
    return out


def _dipole(atoms) -> float | None:
    sym = atoms.get_chemical_symbols()
    if not all(e in FORMAL for e in sym):
        return None
    z = atoms.get_positions()[:, 2]
    q = np.array([FORMAL[e] for e in sym], float)
    area = float(np.linalg.norm(np.cross(atoms.cell[0], atoms.cell[1])))
    return float(np.sum(q * (z - z.mean())) / area)


def build_slab(bulk, hkl, layers: int = 4, vacuum: float = 15.0, repeat=(1, 1), termination: int = 0,
               min_thickness: float = 0.0, tol: float = 0.3):
    """Slab with the chosen termination on top. ``layers`` repeat units, or enough of them for ``min_thickness`` Å."""
    u = oriented_unit(bulk, hkl)
    terms = terminations(bulk, hkl, tol)
    t = terms[min(max(int(termination), 0), len(terms) - 1)]
    f = u.get_scaled_positions(wrap=False)
    f[:, 2] = (f[:, 2] - t["shift"]) % 1.0      # chosen top layer now sits just below 1.0
    u.set_scaled_positions(f)
    c = u.cell[2, 2]
    n = max(int(layers), 1)
    if min_thickness > 0:
        n = max(n, int(math.ceil(min_thickness / c)))
    slab = u.repeat((int(repeat[0]), int(repeat[1]), n))
    slab.set_cell([slab.cell[0], slab.cell[1], (0.0, 0.0, n * c)], scale_atoms=False)      # the stack is complete: c may now stand upright
    slab.center(vacuum=float(vacuum) / 2.0, axis=2)
    slab.pbc = (True, True, True)
    slab.wrap()
    # Tasker type III (polar): the formal-charge dipole grows with every repeat unit added
    d1, d2 = _dipole(u.repeat((1, 1, n))), _dipole(u.repeat((1, 1, n + 1)))
    polar = None if d1 is None else bool(abs(d2 - d1) > 0.02)
    slab.info["slab"] = {"hkl": list(map(int, hkl)), "repeat_units": n, "termination": t["label"], "polar": polar}
    return slab


def slab_report(slab, bulk, tol: float = 0.3) -> dict:
    """Thickness, vacuum, stoichiometry, top and bottom layers and the formal-charge dipole per area."""
    pos = slab.get_positions()
    z = pos[:, 2]
    groups = _layers(z, tol)
    sym = np.array(slab.get_chemical_symbols())
    top, bottom = Counter(sym[groups[-1]]), Counter(sym[groups[0]])
    cb, cs = Counter(bulk.get_chemical_symbols()), Counter(slab.get_chemical_symbols())
    ratios = {e: cs.get(e, 0) / cb[e] for e in cb}
    stoich = len(set(round(r, 6) for r in ratios.values())) == 1 and set(cs) == set(cb)
    known = all(e in FORMAL for e in cs)
    dip = _dipole(slab)                                       # formal-charge dipole per area (e/Å)
    info = slab.info.get("slab") or {}
    thick = float(z.max() - z.min())
    lab = lambda c: "".join(f"{e}{n if n > 1 else ''}" for e, n in sorted(c.items()))
    return {"natoms": len(slab), "formula": slab.get_chemical_formula(), "thickness_a": thick,
            "vacuum_a": float(slab.cell.lengths()[2] - thick), "layers": len(groups), "top": lab(top), "bottom": lab(bottom),
            "symmetric": top == bottom, "stoichiometric": stoich, "dipole_e_per_a": dip,
            "polar": info["polar"] if info.get("polar") is not None else (dip is not None and abs(dip) > 0.02),
            "dipole_nonzero": dip is not None and abs(dip) > 0.02, "charges_known": known,
            "area_a2": float(np.linalg.norm(np.cross(slab.cell[0], slab.cell[1])))}


def bottom_fixed_layers(slab, n_layers: int, tol: float = 0.3):
    """Fix the bottom n layers (FixAtoms), as usual for a one-sided slab."""
    from ase.constraints import FixAtoms
    groups = _layers(slab.get_positions()[:, 2], tol)
    idx = sorted(int(i) for g in groups[:max(0, int(n_layers))] for i in g)
    if idx:
        slab.set_constraint(FixAtoms(indices=idx))
    return idx


# --------------------------------------------------------------------------------------------- defects
def auto_supercell(atoms, min_length: float = 10.0) -> tuple[int, int, int]:
    """Smallest repeat whose plane spacings are all at least min_length Å (images of the defect stay apart)."""
    cell = np.array(atoms.cell)
    vol = abs(np.linalg.det(cell))
    h = [vol / np.linalg.norm(np.cross(cell[(i + 1) % 3], cell[(i + 2) % 3])) for i in range(3)]
    return tuple(max(1, int(math.ceil(min_length / x - 1e-9))) for x in h)


def site_classes(atoms, tol: float = 0.05) -> list[dict]:
    """Groups of equivalent sites: same element and the same sorted neighbour distances within 4 Å (a cheap test that
    agrees with symmetry for ordinary crystals). Returns [{label, element, indices}]."""
    from ase.neighborlist import neighbor_list
    i, j, d = neighbor_list("ijd", atoms, 4.0)
    sig = {}
    sym = atoms.get_chemical_symbols()
    for a in range(len(atoms)):
        ds = np.sort(d[i == a])[:12]
        nb = tuple(sorted(sym[b] for b in j[i == a][np.argsort(d[i == a])[:6]]))
        sig[a] = (sym[a], tuple(np.round(ds / tol).astype(int)), nb)
    groups: dict = {}
    for a, s in sig.items():
        groups.setdefault(s, []).append(a)
    out = []
    count: Counter = Counter()
    for s, idx in sorted(groups.items(), key=lambda kv: kv[1][0]):
        count[s[0]] += 1
        out.append({"label": f"{s[0]}{count[s[0]]}", "element": s[0], "indices": idx})
    return out


def interstitial_site(atoms, spacing: float = 0.3):
    """Cartesian position of the largest empty sphere (centre of the biggest void) and its radius."""
    from core.reports import pores
    shape = pores.grid_shape(np.array(atoms.cell), spacing)
    d = pores.distance_field(atoms, shape, reach=6.0)
    k = int(np.argmax(d))
    frac = pores.grid_frac(shape)[k]
    return frac @ np.array(atoms.cell), float(d.ravel()[k])


def make_defect(host, kind: str, index: int = 0, element: str = "", other: int = 1):
    """A copy of ``host`` with one defect. kind: vacancy | substitution (index -> element) | interstitial (element at
    the largest void) | antisite (swap index and other). Returns (defect atoms, description)."""
    from ase import Atom
    a = host.copy()
    a.set_constraint()
    if kind == "vacancy":
        s = a[index].symbol
        del a[index]
        return a, f"V_{s}"
    if kind == "substitution":
        s = a[index].symbol
        a[index].symbol = element
        return a, f"{element}_{s}"
    if kind == "interstitial":
        p, _r = interstitial_site(a)
        a.append(Atom(element, p))
        return a, f"{element}_i"
    if kind == "antisite":
        s1, s2 = a[index].symbol, a[other].symbol
        if s1 == s2:
            raise ValueError("antisite needs two different elements")
        a[index].symbol, a[other].symbol = s2, s1
        return a, f"{s2}_{s1}+{s1}_{s2}"
    raise ValueError(f"unknown defect kind {kind}")


def nearest_other(host, index: int) -> int:
    """Nearest atom of another element to ``index`` (the partner for an antisite pair)."""
    d = host.get_distances(index, range(len(host)), mic=True)
    s = host[index].symbol
    cand = [(d[j], j) for j in range(len(host)) if host[j].symbol != s]
    if not cand:
        raise ValueError("antisite needs two different elements")
    return min(cand)[1]


def save_defect(folder, stem: str, host_sc, defect, desc: str) -> dict:
    """Writes <stem>_<desc>.cif, the host supercell and a small JSON beside the defect that names the host (the defect
    formation step picks it up by itself)."""
    from ase.io import write
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    tag = "".join(ch if ch.isalnum() or ch in "_+-" else "_" for ch in desc)
    sc = host_sc.info.get("supercell", "")
    hp = folder / f"{stem}_host{('_' + sc) if sc else ''}.cif"
    dp = folder / f"{stem}_{tag}.cif"
    write(hp, host_sc)
    write(dp, defect)
    side = dp.with_suffix(".defect.json")
    side.write_text(json.dumps({"host": hp.name, "defect": desc, "supercell": sc}, indent=2), encoding="utf-8")
    return {"host": hp, "defect": dp, "json": side}
