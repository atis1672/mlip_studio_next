"""Decide whether a structure is a bulk crystal, a surface/2D layer or a molecule."""
from __future__ import annotations

import numpy as np

KINDS = ("bulk", "slab", "molecule")
VACUUM_GAP_A = 6.0


def axis_heights(cell: np.ndarray) -> np.ndarray:
    """Perpendicular height of the cell along each lattice vector."""
    vol = abs(float(np.linalg.det(cell)))
    heights = []
    for i in range(3):
        j, k = (i + 1) % 3, (i + 2) % 3
        area = float(np.linalg.norm(np.cross(cell[j], cell[k])))
        heights.append(vol / area if area > 1e-12 else 0.0)
    return np.array(heights)


def vacuum_gaps(atoms) -> list[float]:
    """Largest empty gap (Å) along each lattice direction, periodic wrap included."""
    cell = np.asarray(atoms.cell.array, dtype=float)
    if abs(np.linalg.det(cell)) < 1e-9 or len(atoms) == 0:
        return [float("inf")] * 3
    frac = np.asarray(atoms.get_scaled_positions(wrap=True), dtype=float)
    heights = axis_heights(cell)
    gaps = []
    for ax in range(3):
        f = np.sort(frac[:, ax] % 1.0)
        if len(f) == 1:
            gaps.append(float(heights[ax]))
            continue
        diffs = np.diff(np.concatenate([f, [f[0] + 1.0]]))
        gaps.append(float(diffs.max() * heights[ax]))
    return gaps


def detect_structure_kind(atoms) -> tuple[str, int | None]:
    """Return (kind, vacuum_axis). vacuum_axis is set for slabs."""
    pbc = [bool(x) for x in atoms.pbc]
    if not any(pbc) or atoms.cell.rank < 3:
        return "molecule", None
    gaps = vacuum_gaps(atoms)
    empty = [ax for ax in range(3) if (not pbc[ax]) or gaps[ax] > VACUUM_GAP_A]
    if not empty:
        return "bulk", None
    if len(empty) == 1:
        return "slab", empty[0]
    return "molecule", None
