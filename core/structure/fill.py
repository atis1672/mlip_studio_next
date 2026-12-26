"""Fill the pores of a periodic structure (or the vacuum of a slab) with molecules: a start structure for a relaxation or an MD
(stage 63). Geometry only, no model and no energies.

A molecule fits where none of its atoms is closer to another atom than ``CONTACT`` times the sum of the van der Waals radii.
Molecules are put in one after the other: of the random places and orientations that fit, the one with the most neighbours in
contact is taken, so they pack instead of leaving gaps no other molecule can use. When no place is found any more in
``MAX_TRIES`` trials the structure is full; that number is the capacity (100 %). A smaller percentage keeps a random part of
the molecules of the full structure. The capacity is geometric: how many molecules a given pressure holds there is what a GCMC
isotherm calculates.

Pockets no molecule can reach from outside are left empty (the regions of a small probe that do not run through the crystal,
core.reports.pores), unless the structure has only such pockets.
"""
from __future__ import annotations

import numpy as np

CONTACT = 0.85               # of the van der Waals sum: hydrogen bonds and touching molecules are allowed, overlaps are not
POCKET_PROBE = 1.2           # Å: what a sphere of this radius cannot reach through the windows is a closed pocket
MAX_TRIES = 6000             # trials without a place before the structure counts as full
BATCH = 300
CROWD = 1.25                 # atoms closer than this many van der Waals sums count as neighbours of a new molecule
MOLECULES = ("water", "co2", "ch4", "n2", "h2", "ar", "file")
AVOGADRO_A3 = 0.602214076    # g/cm3 -> amu/A3


def template(name: str, path: str = ""):
    """(molecule without a cell, its label): the same molecules as in the GCMC step."""
    from services.calculators.mlip_worker import gcmc_template

    mol, label = gcmc_template({"molecule": name, "molecule_file": path})
    w = mol.get_masses()
    mol.positions -= (w[:, None] * mol.positions).sum(0) / w.sum()
    return mol, label


def _rotations(rng, n: int) -> np.ndarray:
    """n uniform random rotation matrices (from random unit quaternions)."""
    q = rng.normal(size=(n, 4))
    a, b, c, d = (q / np.linalg.norm(q, axis=1)[:, None]).T
    return np.stack([np.stack([1 - 2 * (c * c + d * d), 2 * (b * c - a * d), 2 * (b * d + a * c)], -1),
                     np.stack([2 * (b * c + a * d), 1 - 2 * (b * b + d * d), 2 * (c * d - a * b)], -1),
                     np.stack([2 * (b * d - a * c), 2 * (c * d + a * b), 1 - 2 * (b * b + c * c)], -1)], -2)


class _Crowd:
    """Atoms already there, with their periodic copies around the cell."""

    def __init__(self, atoms, margin: float) -> None:
        from core.reports import pores

        self.pores, self.cell, self.margin = pores, np.array(atoms.cell), margin
        self.inv = np.linalg.inv(self.cell)
        self.pos, self.rad = np.zeros((0, 3)), np.zeros(0)
        self.add(atoms.positions, pores.radii_for(atoms.numbers))

    def add(self, pos, rad) -> None:
        from scipy.spatial import cKDTree

        p, idx = self.pores._images(np.asarray(pos) @ self.inv, self.cell, self.margin)
        self.pos, self.rad = np.vstack([self.pos, p]), np.concatenate([self.rad, np.asarray(rad)[idx]])
        self.tree = cKDTree(self.pos)
        self.r_max = float(self.rad.max())

    def judge(self, trials: np.ndarray, rad: np.ndarray):
        """For trial molecules (n, m, 3): (fits, number of neighbours). ``rad``: radii of the m atoms."""
        n, m, _ = trials.shape
        k = min(16, len(self.pos))
        d, i = self.tree.query(trials.reshape(-1, 3), k=k, distance_upper_bound=CROWD * (float(rad.max()) + self.r_max))
        d, i = d.reshape(n, m, k), i.reshape(n, m, k)
        r = np.append(self.rad, 0.0)[i] + rad[None, :, None]      # index len(pos) means "no neighbour": distance inf
        return ~((d < CONTACT * r).any((1, 2))), (d < CROWD * r).sum((1, 2))


def fill(atoms, mol, percent: float = 100.0, count: int | None = None, spacing: float = 0.4, seed: int = 0, z_range=None, progress=None,
         cancelled=None) -> dict:
    """``atoms`` with molecules ``mol`` (positions about the centre of mass) in its free space.

    ``percent`` of the capacity, or ``count`` molecules. ``z_range``: fractional limits along c for the centres (a slab's vacuum).
    Returns {"atoms", "n", "capacity" (None when ``count`` was reached before the structure was full), "full", "mmol_g",
    "density_g_cm3" (of the molecules in the room a small probe can reach), "closed_pockets"}. The original atoms come first, in their order."""
    from core.reports import pores

    if not all(atoms.pbc) or abs(atoms.cell.volume) < 1e-6:
        raise ValueError("fill: the structure needs a periodic cell in all three directions")
    if count is None and not 0 < percent <= 100:
        raise ValueError("fill: the percentage must be above 0 and at most 100")
    if count is not None and count < 1:
        raise ValueError("fill: at least one molecule")
    rng = np.random.default_rng(seed)
    cell = np.array(atoms.cell)
    rel, m_rad = np.asarray(mol.positions, float), pores.radii_for(mol.numbers)
    ext = float(np.linalg.norm(rel, axis=1).max())
    crowd = _Crowd(atoms, ext + CROWD * 6.5)

    # where a centre can be: on a grid, far enough from the atoms for the molecule's atom nearest to its centre
    k = int(np.argmin(np.linalg.norm(rel, axis=1)))
    shape = pores.grid_shape(cell, max(spacing, (abs(atoms.cell.volume) / 2.0e6) ** (1 / 3)))
    host_rad = pores.radii_for(atoms.numbers)
    d = pores.distance_field(atoms, shape, host_rad)
    free = pores.distance_field(atoms, shape, CONTACT * host_rad) >= CONTACT * m_rad[k] - float(np.linalg.norm(rel[k])) - 0.87 * spacing
    open_, pocket, _dim = pores.accessible_mask(d, POCKET_PROBE)
    closed = bool(pocket.any())
    frac = pores.grid_frac(shape)
    if open_.any():
        # everything a molecule in an open region may use lies within its own size of that region
        i = np.nonzero(free.ravel())[0]
        near = pores._dilate(frac[open_.ravel()], frac[i] @ cell, cell, POCKET_PROBE + 0.8)
        free.ravel()[i[~near]] = False
    if z_range is not None:
        free &= ((frac[:, 2] >= z_range[0]) & (frac[:, 2] <= z_range[1])).reshape(shape)
    spots = frac[free.ravel()]
    # the room the molecules have: every point such a probe can touch
    volume = float(pores.occupiable(open_ if open_.any() else pocket, d, cell, POCKET_PROBE).mean()) * abs(float(atoms.cell.volume)) if (open_ | pocket).any() else 0.0
    step = 1.0 / np.array(shape)

    tight = 2 * ext + 2 * CONTACT * float(m_rad.max()) > float(pores._plane_spacing(cell).min())

    def alone(x) -> bool:
        """In a small cell: the molecule does not run into its own copies."""
        shifts = np.array([(a, b, c_) for a in (-1, 0, 1) for b in (-1, 0, 1) for c_ in (-1, 0, 1) if (a, b, c_) != (0, 0, 0)]) @ cell
        gap = np.linalg.norm(x[None, :, None] + shifts[:, None, None] - x[None, None], axis=3)
        return not (gap < CONTACT * (m_rad[:, None] + m_rad[None])).any()

    placed: list[np.ndarray] = []
    idle = 0
    while len(spots) and idle < MAX_TRIES and (count is None or len(placed) < count):
        if cancelled is not None and cancelled():
            raise RuntimeError("cancelled")
        c = (spots[rng.integers(len(spots), size=BATCH)] + (rng.random((BATCH, 3)) - 0.5) * step) @ cell
        trials = c[:, None] + np.einsum("nij,kj->nki", _rotations(rng, BATCH) if len(rel) > 1 else np.repeat(np.eye(3)[None], BATCH, 0), rel)
        ok, crowded = crowd.judge(trials, m_rad)
        if not ok.any():
            idle += BATCH
            continue
        best = next((int(i) for i in np.argsort(-np.where(ok, crowded, -1), kind="stable")[: int(ok.sum())] if not tight or alone(trials[i])), None)
        if best is None:
            idle += BATCH
            continue
        idle = 0
        placed.append(trials[best])
        crowd.add(trials[best], m_rad)
        keep = crowd.tree.query(spots @ cell, k=1)[0] > CONTACT * m_rad[k] * 2 - float(np.linalg.norm(rel[k])) - 0.87 * spacing if len(rel) == 1 else None
        if keep is not None:
            spots = spots[keep]
        if progress is not None:
            progress(len(placed))
    full = count is None or len(placed) < count
    capacity = len(placed) if full else None
    if count is None:
        n = int(round(capacity * percent / 100.0))
        if capacity and n == 0:
            n = 1
        placed = [placed[i] for i in sorted(rng.choice(capacity, size=n, replace=False))] if capacity else []
    out = atoms.copy()
    out.calc = None
    from ase import Atoms

    for p in placed:
        out += Atoms(mol.get_chemical_symbols(), positions=p)
    mass = float(mol.get_masses().sum())
    return {"atoms": out, "n": len(placed), "capacity": capacity, "full": full, "mmol_g": 1000.0 * len(placed) / float(atoms.get_masses().sum()),
            "density_g_cm3": len(placed) * mass / volume / AVOGADRO_A3 if volume > 0 else None, "closed_pockets": closed, "free_volume_a3": volume}


def closest(atoms, n_host: int, n_mol: int) -> float:
    """Shortest distance between an added molecule and any other atom, as a share of the van der Waals sum (a check)."""
    from ase.neighborlist import neighbor_list
    from core.reports import pores

    rad = pores.radii_for(atoms.numbers)
    i, j, d = neighbor_list("ijd", atoms, 4.5)
    mol = np.where(np.arange(len(atoms)) < n_host, -1, (np.arange(len(atoms)) - n_host) // max(1, n_mol))
    keep = ((mol[i] >= 0) | (mol[j] >= 0)) & ((mol[i] != mol[j]) | (d > 2.6))
    return float((d[keep] / (rad[i[keep]] + rad[j[keep]])).min()) if keep.any() else float("inf")
