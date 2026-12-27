"""Interfaces of two crystals (stage 71): the common cells of two surfaces, listed with their strain, twist and number of atoms, and the
structure built from one of them: a film on a substrate with vacuum, or a periodic stack with two interfaces. Pure numpy, ASE and spglib.

The search is that of Zur and McGill, J. Appl. Phys. 55, 378 (1984): every superlattice of the two in-plane lattices up to a chosen area, compared
as reduced cells, so that a rotation of the film against the substrate is found by itself. The strain is the one that is left after the best
rotation (polar decomposition); its two principal values are given.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from core.structure import builders as bd


@dataclass
class Surface:
    """One side of the interface: the primitive crystal seen along (hkl)."""
    bulk: object                                   # the crystal the indices refer to (conventional cell)
    hkl: tuple
    converted: bool                                # True: the file held a primitive cell and the indices refer to the conventional one
    prim: object                                   # primitive crystal
    basis: np.ndarray                              # whole numbers of the primitive vectors: two in the plane (reduced), one to the next plane
    unit: object                                   # one repeat unit, a along x, plane = xy, c the crystal's own stacking vector
    plane: np.ndarray                              # 2x2, the primitive in-plane lattice
    order: int                                     # rotations of the surface about its normal (1, 2, 3, 4, 6)
    mirror: float | None                           # angle of a mirror line of the surface from x, degrees; None: no mirror
    directions: list = field(default_factory=list)  # [([u v w], angle from x)]


@dataclass
class Match:
    sub: np.ndarray                                # 2x2 whole numbers: the common cell in the substrate's in-plane vectors
    film: np.ndarray                               # the same for the film
    n_sub: int
    n_film: int
    strain: tuple                                  # the two principal strains the film needs, largest size first
    twist: float                                   # degrees, x of the film's surface cell against x of the substrate's
    area: float                                    # Å², on the unstrained substrate
    atoms: int = 0
    relation: str = ""

    @property
    def worst(self) -> float:
        return max(abs(x) for x in self.strain)


# -------------------------------------------------------------------------------------------------- one surface
def conventional(atoms, symprec: float = 1e-3):
    """(crystal, changed): the conventional cell when the file holds a smaller (primitive) one, otherwise the crystal as it is."""
    import spglib
    from ase import Atoms
    a = atoms.copy()
    a.set_constraint()
    got = spglib.standardize_cell((a.cell.array, a.get_scaled_positions(), a.numbers), to_primitive=False, no_idealize=True, symprec=symprec)
    if got is None or len(got[2]) <= len(a):
        return a, False
    return Atoms(numbers=got[2], cell=got[0], scaled_positions=got[1], pbc=True), True


def primitive(atoms, symprec: float = 1e-3):
    import spglib
    from ase import Atoms
    got = spglib.standardize_cell((atoms.cell.array, atoms.get_scaled_positions(), atoms.numbers), to_primitive=True, no_idealize=True, symprec=symprec)
    if got is None or len(got[2]) >= len(atoms):
        a = atoms.copy()
        a.set_constraint()
        return a
    return Atoms(numbers=got[2], cell=got[0], scaled_positions=got[1], pbc=True)


def _whole(v, limit: int = 60) -> np.ndarray:
    """The smallest whole numbers in the ratio of v."""
    v = np.asarray(v, float)
    for k in range(1, limit + 1):
        w = v * k
        if np.abs(w - np.rint(w)).max() < 1e-4 * k:
            w = np.rint(w).astype(int)
            g = int(np.gcd.reduce(np.abs(w)))
            return w // g if g else w
    raise ValueError("no whole numbers")


def reduce2(m: np.ndarray, lat: np.ndarray) -> np.ndarray:
    """The Gauss-reduced basis of the 2D lattice m @ lat (rows): |a| <= |b|, a·b >= 0, right-handed; m holds whole numbers."""
    m = np.array(m, int)
    for _ in range(200):
        a, b = m @ lat
        if b @ b < a @ a - 1e-9:
            m = m[::-1].copy()
            continue
        k = int(np.rint(a @ b / (a @ a)))
        if k == 0:
            break
        m[1] -= k * m[0]
    a, b = m @ lat
    if a[0] * b[1] - a[1] * b[0] < 0:
        m[1] *= -1
    return m


def surface(atoms, hkl) -> Surface:
    """The surface (hkl) of a crystal, ready for the search."""
    hkl = tuple(int(x) for x in hkl)
    conv, changed = conventional(atoms)
    prim = primitive(conv)
    P = prim.cell.array @ np.linalg.inv(conv.cell.array)                                # primitive vectors in the conventional ones
    h = _whole(P @ np.array(hkl, float))
    m = bd.plane_vectors(prim.cell, h)
    vec = m[:2] @ prim.cell.array
    x = vec[0] / np.linalg.norm(vec[0])
    z = np.cross(vec[0], vec[1])
    z /= np.linalg.norm(z)
    m[:2] = reduce2(np.eye(2, dtype=int), vec @ np.array([x, np.cross(z, x)]).T) @ m[:2]
    unit = bd.oriented_unit(prim, h, m)
    a = m[0] @ prim.cell.array
    x = a / np.linalg.norm(a)
    y = np.cross(z, x)
    order, mirror = _symmetry(prim, x, y, z, unit.cell[2, 2])
    s = Surface(conv, hkl, changed, prim, m, unit, unit.cell.array[:2, :2].copy(), order, mirror)
    lim = range(-2, 3)
    for i in lim:
        for j in lim:
            if (i, j) != (0, 0) and math.gcd(i, j) == 1:
                v = (i * m[0] + j * m[1]) @ prim.cell.array
                try:
                    uvw = _whole(v @ np.linalg.inv(conv.cell.array))
                except ValueError:
                    continue
                s.directions.append((uvw, math.degrees(math.atan2(v @ y, v @ x))))
    s.directions.sort(key=lambda t: (int((t[0] ** 2).sum()), -int(t[0].sum())))
    return s


def _symmetry(prim, x, y, z, height):
    """Rotations about the normal and one mirror line that the surface itself has (operations that also move the crystal along the normal
    lead to another cut and do not count)."""
    import spglib
    ds = spglib.get_symmetry((prim.cell.array, prim.get_scaled_positions(), prim.numbers), symprec=1e-3)
    if ds is None:
        return 1, None
    C = prim.cell.array.T
    turns, mirror = set(), None
    for r, t in zip(ds["rotations"], ds["translations"]):
        W = C @ r @ np.linalg.inv(C)
        if np.linalg.norm(W @ z - z) > 1e-3:
            continue
        up = (C @ t) @ z / height
        if abs(up - round(up)) > 1e-3:
            continue
        ang = math.degrees(math.atan2((W @ x) @ y, (W @ x) @ x))
        if np.linalg.det(W) > 0:
            turns.add(int(round(ang)) % 360)
        elif mirror is None:
            mirror = ang / 2
    return max(1, len(turns)), mirror


# ---------------------------------------------------------------------------------------------------- the search
def _superlattices(lat: np.ndarray, nmax: int):
    """Every superlattice with up to nmax cells: (n, whole numbers 2x2) as reduced bases."""
    ns, ms = [], []
    for n in range(1, nmax + 1):
        for a in range(1, n + 1):
            if n % a == 0:
                d = n // a
                for b in range(a):
                    ns.append(n)
                    ms.append([[d, b], [0, a]])
    m = np.array(ms, dtype=np.int64)
    for _ in range(200):                                                                # Gauss reduction of all of them at once
        v = m @ lat
        l2 = (v ** 2).sum(axis=2)
        swap = l2[:, 1] < l2[:, 0] - 1e-9
        m[swap] = m[swap][:, ::-1]
        v = m @ lat
        k = np.rint((v[:, 0] * v[:, 1]).sum(axis=1) / (v[:, 0] ** 2).sum(axis=1)).astype(np.int64)
        m[:, 1] -= k[:, None] * m[:, 0]
        if not swap.any() and not k.any():
            break
    v = m @ lat
    left = v[:, 0, 0] * v[:, 1, 1] - v[:, 0, 1] * v[:, 1, 0] < 0
    m[left, 1] *= -1
    return np.array(ns), m


_TURNS = [np.array([[a, b], [c, d]]) for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1) for d in (-1, 0, 1) if a * d - b * c == 1]


def polar(F: np.ndarray):
    """F = R·U for row vectors (cell_film @ F = cell_substrate): (angle of R in degrees, U)."""
    u, s, vt = np.linalg.svd(F)
    R, U = u @ vt, vt.T @ np.diag(s) @ vt                                               # row vectors: first turned, then stretched
    return math.degrees(math.atan2(R[0, 1], R[0, 0])), U


def equivalent_twists(t: float, a: Surface, b: Surface) -> list[float]:
    """The angles at which the symmetry of the two surfaces gives the same interface again."""
    k = a.order * b.order // math.gcd(a.order, b.order)
    step = 360.0 / k
    base = [t % step] + ([(2 * (a.mirror - b.mirror) - t) % step] if a.mirror is not None and b.mirror is not None else [])
    return [u + i * step for u in base for i in range(-k, k)]


def canonical_twist(t: float, a: Surface, b: Surface) -> float:
    """One angle for the same interface: the smallest one."""
    return min(equivalent_twists(t, a, b), key=lambda q: (round(abs(q), 4), -q))


def search(sub: Surface, film: Surface, max_strain: float = 0.03, max_area: float = 200.0, limit: int = 60) -> list[Match]:
    """Common cells up to max_area (Å², on the substrate) whose principal strains stay below max_strain; the smallest cells first. Of cells with
    the same numbers, strain and twist one is kept, and a cell that is only a multiple of a smaller one with the same strain and twist is left out."""
    A, B = sub.plane, film.plane
    sa, sb = abs(np.linalg.det(A)), abs(np.linalg.det(B))
    na, ma = _superlattices(A, max(1, int(max_area / sa + 1e-6)))
    nb, mb = _superlattices(B, max(1, int(max_area * (1 + max_strain) ** 2 / sb / (1 - max_strain) ** 2 + 1e-6)))
    # the film's bases that can be close to a reduced one after a small strain: every turn of each reduced basis, kept when short enough
    tb = np.concatenate([t @ mb for t in _TURNS])
    kb = np.concatenate([nb] * len(_TURNS))
    vb = tb @ B
    lb = np.linalg.norm(vb, axis=2)
    slack = (1 + max_strain) / (1 - max_strain) + 1e-6
    dot = (vb[:, 0] * vb[:, 1]).sum(axis=1)
    keep = (lb[:, 0] <= lb[:, 1] * slack) & (np.abs(dot) <= 0.5 * lb[:, 0] ** 2 + 3 * max_strain * lb[:, 0] * lb[:, 1] + 1e-6)
    tb, kb, vb, lb = tb[keep], kb[keep], vb[keep], lb[keep]
    o = np.argsort(lb[:, 0], kind="stable")
    tb, kb, vb, lb = tb[o], kb[o], vb[o], lb[o]
    inv = np.linalg.inv(vb)
    va = ma @ A
    la = np.linalg.norm(va, axis=2)
    found: dict = {}
    for i in range(len(ma)):
        lo, hi = np.searchsorted(lb[:, 0], (la[i, 0] / (1 + max_strain) - 1e-9, la[i, 0] / (1 - max_strain) + 1e-9))
        if lo == hi:
            continue
        c = np.arange(lo, hi)
        c = c[np.abs(la[i, 1] / lb[c, 1] - 1) <= max_strain + 1e-9]
        if not len(c):
            continue
        F = inv[c] @ va[i]
        s = np.linalg.svd(F, compute_uv=False) - 1
        for k in np.flatnonzero(np.abs(s).max(axis=1) <= max_strain + 1e-9):
            ang, _U = polar(F[k])
            t = canonical_twist(ang, sub, film)
            e = tuple(sorted((float(s[k, 0]), float(s[k, 1])), key=lambda q: -abs(q)))
            key = (round(e[0], 5), round(e[1], 5), round(t, 2))
            n1, n2 = int(na[i]), int(kb[c[k]])
            old = found.get(key)
            if old is None or n1 < old.n_sub:
                found[key] = Match(ma[i].copy(), tb[c[k]].copy(), n1, n2, e, round(t, 4), n1 * sa)
    out = sorted(found.values(), key=lambda m: (m.n_sub, round(m.worst, 6), abs(m.twist)))
    return out[:limit]


def relation(sub: Surface, film: Surface, twist: float, tol: float = 1.5) -> tuple[str, float]:
    """('[u v w] || [u v w]', misfit angle): the pair of low-index directions of the two crystals that lie closest to parallel (one of the
    pairs that are the same by symmetry)."""
    best = None
    turns = np.array(equivalent_twists(twist, sub, film))
    for a, x in sub.directions[:16]:
        for b, y in film.directions[:16]:
            off = float(np.abs((y + turns - x + 180) % 360 - 180).min())
            score = (off > tol, 0.0 if off <= tol else round(off, 1), int(np.abs(a).sum() + np.abs(b).sum()), round(off, 3), int(-a.sum() - b.sum()))
            if best is None or score < best[0]:
                best = (score, a, b, off)
    if best is None:
        return "", 0.0
    lab = lambda v: "[" + " ".join(str(int(q)) for q in v) + "]"  # noqa: E731
    return f"{lab(best[1])} ∥ {lab(best[2])}", float(best[3])


def units_for(s: Surface, thickness: float) -> int:
    """Repeat units for at least this thickness (Å)."""
    return max(1, int(math.ceil(float(thickness) / s.unit.cell[2, 2] - 1e-6)))


def count_atoms(m: Match, sub: Surface, film: Surface, k_sub: int, k_film: int) -> int:
    return m.n_sub * len(sub.unit) * k_sub + m.n_film * len(film.unit) * k_film


def terminations(s: Surface, side: str = "top", tol: float = 0.3) -> list[dict]:
    """The distinct cuts: [{label, shift}]; side 'top': the label is the layer that ends the crystal upward, 'bottom': downward."""
    from collections import Counter
    c = s.unit.cell[2, 2]
    v = s.unit.repeat((1, 1, 3))
    z = v.positions[:, 2]
    while True:
        groups = bd._layers(z, tol)
        if len(groups) >= 3 or tol < 1e-3:
            break
        tol /= 2                                                                        # high-index planes lie closer than the tolerance
    sym = np.array(v.get_chemical_symbols())
    step = 1 if side == "bottom" else -1
    seen, out = set(), []
    for i, g in enumerate(groups):
        if not (c - 1e-6 <= float(np.mean(z[g])) < 2 * c - 1e-6) or not 0 <= i + step < len(groups):
            continue
        here, there = Counter(sym[g]), Counter(sym[groups[i + step]])
        gap = float(np.min(z[groups[i + step]]) - np.max(z[g])) if step > 0 else float(np.min(z[g]) - np.max(z[groups[i + step]]))
        key = (tuple(sorted(here.items())), tuple(sorted(there.items())), round(gap, 2))
        if key in seen:
            continue
        seen.add(key)
        if side == "bottom":
            before = z[groups[i - 1]].max() if i else z[g].min() - 2 * tol
            cut = 0.5 * (float(z[g].min()) + float(before))
        else:
            after = z[groups[i + 1]].min() if i + 1 < len(groups) else z[g].max() + 2 * tol
            cut = 0.5 * (float(z[g].max()) + float(after))
        out.append({"index": len(out), "label": "".join(f"{e}{n if n > 1 else ''}" for e, n in sorted(here.items())), "shift": (cut / c) % 1.0})
    return out


def polar_cut(s: Surface, shift: float) -> bool | None:
    """True: the dipole of the formal charges grows with every unit added (Tasker III); None: a charge is not known."""
    d = []
    for k in (2, 3):
        num, _f, z, _l = _side(s, np.eye(2, dtype=int), k, shift)
        from ase.data import chemical_symbols
        q = [bd.FORMAL.get(chemical_symbols[n]) for n in num]
        if any(x is None for x in q):
            return None
        q = np.array(q, float)
        if abs(q.sum()) > 1e-6:                                                         # not neutral with these charges (a metal, an alloy): no statement
            return None
        d.append(float((q * z).sum()) / abs(np.linalg.det(s.plane)))
    return bool(abs(d[1] - d[0]) > 0.02)


def _side(s: Surface, m: np.ndarray, k: int, shift: float):
    """k units of the crystal on the common cell m, cut at ``shift``: (numbers, in-plane fractions of the common cell, heights from 0, 2x2 cell)."""
    f = s.unit.get_scaled_positions(wrap=False)
    f[:, 2] = (f[:, 2] - shift) % 1.0
    lat = np.asarray(m) @ s.plane
    n = abs(int(round(np.linalg.det(m))))
    span = int(np.abs(m).sum()) + 1
    ij = np.array([(i, j) for i in range(-span, span + 1) for j in range(-span, span + 1)])
    inside = ij @ np.linalg.inv(np.asarray(m, float))
    ij = ij[((inside > -1e-9) & (inside < 1 - 1e-9)).all(axis=1)]                       # the primitive cells that make up the common one
    if len(ij) != n:
        raise RuntimeError("the common cell was not filled")
    cell = s.unit.cell.array
    base = f @ cell
    xy, z, num = [], [], []
    for q in range(k):
        for i, j in ij:
            p = base + i * cell[0] + j * cell[1] + q * cell[2]
            xy.append(p[:, :2])
            z.append(p[:, 2])
            num.append(s.unit.numbers)
    z = np.concatenate(z)
    fr = np.concatenate(xy) @ np.linalg.inv(lat)
    return np.concatenate(num), fr, z - z.min(), lat


def contact_gap(num_a, xy_a, dz_a, num_b, xy_b, dz_b, cell2, scale: float = 1.0) -> float:
    """The smallest distance between the two facing planes at which no pair of atoms is closer than the sum of its covalent radii.
    dz_a: depth below the top plane of A, dz_b: height above the bottom plane of B."""
    from ase.data import covalent_radii
    ra, rb = covalent_radii[num_a] * scale, covalent_radii[num_b] * scale
    reach = float(ra.max() + rb.max())
    a, b = dz_a < reach, dz_b < reach
    inv = np.linalg.inv(cell2)
    h = 0.0
    sh = np.array([(i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)]) @ cell2
    for pa, da, r1 in zip(xy_a[a], dz_a[a], ra[a]):
        d = xy_b[b] - pa
        d -= np.rint(d @ inv) @ cell2
        rho2 = ((d[:, None] + sh[None]) ** 2).sum(axis=2).min(axis=1)
        room = (r1 + rb[b]) ** 2 - rho2
        ok = room > 0
        if ok.any():
            h = max(h, float((np.sqrt(room[ok]) - da - dz_b[b][ok]).max()))
    return h


def build(sub: Surface, film: Surface, m: Match, k_sub: int, k_film: int, term_sub: float = 0.0, term_film: float = 0.0, gap: float | None = None,
          vacuum: float = 15.0, shift=(0.0, 0.0), share: str = "film"):
    """The interface as (atoms, substrate alone, film alone, report). term_*: the ``shift`` of a cut from ``terminations`` (substrate: side 'top',
    film: side 'bottom'). gap: distance of the facing planes in Å, None: touching by the covalent radii. vacuum 0: a periodic stack with two
    interfaces. share: 'film' (the film takes the whole strain) or 'both' (each takes half)."""
    from ase import Atoms
    na, fa, za, A = _side(sub, m.sub, k_sub, term_sub)
    nb, fb, zb, B = _side(film, m.film, k_film, term_film)
    _ang, U = polar(np.linalg.inv(B) @ A)                                               # B (turned) · U = A
    if share == "both":
        w, q = np.linalg.eigh(U)
        cell2 = A @ (q @ np.diag(w ** -0.5) @ q.T)
    else:
        cell2 = A.copy()
    x = cell2[0] / np.linalg.norm(cell2[0])
    cell2 = cell2 @ np.array([[x[0], -x[1]], [x[1], x[0]]])                             # a along x
    fb = fb + np.asarray(shift, float)
    xa, xb = (fa % 1.0) @ cell2, (fb % 1.0) @ cell2
    ha, hb = float(za.max()), float(zb.max())
    auto = contact_gap(na, xa, ha - za, nb, xb, zb, cell2)
    g = auto if gap is None else float(gap)
    g2 = None
    if vacuum <= 0:
        g2 = contact_gap(nb, xb, hb - zb, na, xa, za, cell2) if gap is None else float(gap)
        height, z0 = ha + g + hb + g2, 0.5 * g2
    else:
        height, z0 = ha + g + hb + float(vacuum), 0.5 * float(vacuum)
    cell = np.zeros((3, 3))
    cell[:2, :2], cell[2, 2] = cell2, height
    pa, pb = np.column_stack([xa, za + z0]), np.column_stack([xb, zb + z0 + ha + g])
    both = Atoms(numbers=np.concatenate([na, nb]), positions=np.concatenate([pa, pb]), cell=cell, pbc=True)
    both.set_tags([1] * len(na) + [2] * len(nb))
    a, b = Atoms(numbers=na, positions=pa, cell=cell, pbc=True), Atoms(numbers=nb, positions=pb, cell=cell, pbc=True)
    from ase.geometry import get_distances
    ia, ib = np.flatnonzero(ha - za < 4.0), np.flatnonzero(zb < 4.0)
    D = get_distances(pa[ia], pb[ib], cell=cell, pbc=(True, True, False))[1]
    p = np.unravel_index(int(D.argmin()), D.shape)
    st = lambda lat: tuple(float(q) for q in sorted(np.linalg.svd(np.linalg.inv(lat) @ cell2, compute_uv=False) - 1, key=lambda q: -abs(q)))  # noqa: E731
    rel, off = relation(sub, film, m.twist)
    len_a, len_b = np.linalg.norm(cell2, axis=1)
    rep = dict(natoms=len(both), cells_sub=m.n_sub, cells_film=m.n_film, n_sub=len(na), n_film=len(nb), formula=both.get_chemical_formula(), a=float(len_a), b=float(len_b),
               gamma=float(math.degrees(math.acos(np.clip(cell2[0] @ cell2[1] / len_a / len_b, -1, 1)))), c=height, area=float(abs(np.linalg.det(cell2))),
               strain_sub=st(A), strain_film=st(B), twist=m.twist, relation=rel, relation_off=off, thick_sub=ha, thick_film=hb, gap=g, gap2=g2, gap_auto=auto,
               closest=float(D[p]), closest_pair=(both[int(ia[p[0]])].symbol, b[int(ib[p[1]])].symbol), vacuum=float(vacuum) if vacuum > 0 else 0.0)
    return both, a, b, rep


def methods(sub: Surface, film: Surface, rep: dict, names=("substrate", "film")) -> str:
    """A paragraph for the methods section of a paper (English)."""
    pl = lambda s: "(" + " ".join(str(x) for x in s.hkl) + ")"  # noqa: E731
    pc = lambda e: " and ".join(f"{100 * x:+.2f} %" for x in e)  # noqa: E731
    half = max(abs(x) for x in rep["strain_sub"]) > 1e-6
    return (f"The interface between {names[0]} {pl(sub)} and {names[1]} {pl(film)} was modelled in a common cell found with the lattice-matching scheme of Zur and McGill [1]: "
            f"{rep['cells_sub']} surface cells of {names[0]} and {rep['cells_film']} of {names[1]} (interface area {rep['area']:.1f} Å², twist angle {abs(rep['twist']):.2f}°, "
            f"{names[0]} {rep['relation']} {names[1]}). The residual misfit was taken up by {'both sides equally' if half else 'the film'} (principal in-plane strains of the film {pc(rep['strain_film'])}"
            f"{'; of the substrate ' + pc(rep['strain_sub']) if half else ''}). The slabs were {rep['thick_sub']:.1f} and {rep['thick_film']:.1f} Å thick, the model held {rep['natoms']} atoms and "
            + (f"was separated from its periodic images by {rep['vacuum']:.0f} Å of vacuum" if rep["gap2"] is None else "was periodic along the normal, with two interfaces per cell")
            + f"; the initial separation of the facing atomic planes was {rep['gap']:.2f} Å.\n\n"
            "[1] Zur, A. & McGill, T. C. Lattice match: an application to heteroepitaxy. J. Appl. Phys. 55, 378 (1984). https://doi.org/10.1063/1.333084\n")
