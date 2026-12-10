"""Committee uncertainty from force predictions.

``forces`` has shape (members, atoms, 3). The per-atom score is the standard
deviation of the force *vector* over the members, sqrt(sum_xyz Var), in eV/A (the
same definition DP-GEN uses for its "model deviation"). The structure score is the
largest per-atom value.
"""
from __future__ import annotations

import numpy as np


def per_atom_force_std(forces) -> np.ndarray:
    f = np.asarray(forces, dtype=float)
    if f.ndim != 3 or f.shape[2] != 3:
        raise ValueError("forces must have shape (members, atoms, 3)")
    if f.shape[0] < 2:
        raise ValueError("a committee needs at least two members")
    return np.sqrt(f.var(axis=0, ddof=0).sum(axis=1))


def structure_uncertainty(forces) -> dict:
    s = per_atom_force_std(forces)
    k = int(np.argmax(s)) if len(s) else 0
    return {"max": float(s[k]) if len(s) else 0.0, "mean": float(s.mean()) if len(s) else 0.0, "atom": k, "per_atom": s}


def energy_spread_per_atom(energies, n_atoms: int) -> float:
    e = np.asarray(energies, dtype=float)
    return float(e.std(ddof=0) / max(1, n_atoms))
