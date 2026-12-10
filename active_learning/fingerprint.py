"""Structure fingerprints for the diversity term.

For every atom a species-resolved radial density histogram is built; a structure is
described, per centre species, by the mean and the standard deviation of these
histograms over its atoms. The mean describes the bulk environment, the standard
deviation makes a defect (or any heterogeneity) visible even in a large supercell.
Density normalisation makes cells of different size comparable.
"""
from __future__ import annotations

import math

import numpy as np
from ase.neighborlist import neighbor_list

RMAX = 6.0
NBINS = 48
OUTLIER_WEIGHT = 2.0


def species_universe(structures) -> list[str]:
    out: set[str] = set()
    for a in structures:
        out.update(a.get_chemical_symbols())
    return sorted(out)


def local_histograms(atoms, species, rmax: float = RMAX, nbins: int = NBINS) -> np.ndarray:
    """(atoms, species, bins) neighbour density around every atom."""
    n = len(atoms)
    hist = np.zeros((n, len(species), nbins))
    if n == 0:
        return hist
    pbc = atoms.pbc.any() and atoms.cell.volume > 1e-8
    work = atoms if pbc else atoms
    i, j, d = neighbor_list("ijd", work, rmax)
    if len(d):
        index = {s: k for k, s in enumerate(species)}
        sym = atoms.get_chemical_symbols()
        nb = np.array([index[s] for s in sym])
        bins = np.minimum((d / rmax * nbins).astype(int), nbins - 1)
        np.add.at(hist, (i, nb[j], bins), 1.0)
    edges = np.linspace(0.0, rmax, nbins + 1)
    shell = 4.0 / 3.0 * math.pi * (edges[1:] ** 3 - edges[:-1] ** 3)
    hist /= shell
    # light smoothing along r so that small thermal displacements do not dominate
    kernel = np.exp(-0.5 * (np.arange(-6, 7) / 2.0) ** 2)
    kernel /= kernel.sum()
    flat = hist.reshape(-1, nbins)
    padded = np.pad(flat, ((0, 0), (6, 6)), mode="edge")
    sm = np.stack([np.convolve(row, kernel, mode="valid") for row in padded])
    return sm.reshape(hist.shape)


def fingerprint(atoms, species, rmax: float = RMAX, nbins: int = NBINS) -> np.ndarray:
    h = local_histograms(atoms, species, rmax, nbins)
    sym = np.array(atoms.get_chemical_symbols())
    parts = []
    for s in species:
        m = sym == s
        if m.any():
            hs = h[m]
            mu = hs.mean(axis=0)
            parts.append(mu.ravel())
            parts.append(hs.std(axis=0).ravel())
            # the most atypical atom of this species: makes a single defect visible in a large cell
            dev = hs - mu
            worst = int(np.argmax(np.linalg.norm(dev.reshape(len(hs), -1), axis=1)))
            parts.append(OUTLIER_WEIGHT * dev[worst].ravel())
        else:
            z = np.zeros(len(species) * nbins)
            parts += [z, z, z]
    return np.concatenate(parts)


def fingerprints(structures, species=None, **kw) -> np.ndarray:
    species = species or species_universe(structures)
    if not len(structures):
        return np.zeros((0, 0))
    return np.stack([fingerprint(a, species, **kw) for a in structures])


def pairwise_distances(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    a = np.atleast_2d(np.asarray(a, dtype=float))
    b = np.atleast_2d(np.asarray(b, dtype=float))
    d2 = (a ** 2).sum(1)[:, None] + (b ** 2).sum(1)[None, :] - 2.0 * a @ b.T
    return np.sqrt(np.maximum(d2, 0.0))


def nearest_distance(a: np.ndarray, ref: np.ndarray) -> np.ndarray:
    """Distance of every row of ``a`` to its nearest row in ``ref`` (inf when ref is empty)."""
    if ref is None or len(ref) == 0:
        return np.full(len(a), np.inf)
    return pairwise_distances(a, ref).min(axis=1)
