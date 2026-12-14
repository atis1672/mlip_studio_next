"""Physical consistency checks for a model (plan item M3): does it respect the symmetries every interatomic
potential must have?

* translation: shifting all atoms must not change the energy, the forces stay the same;
* rotation: rotating the atoms and the cell together must not change the energy, the forces rotate with them;
* permutation: renumbering atoms must not change the energy, the forces are renumbered the same way.

Only numbers go in and out (no ML packages). The model is asked for energies and forces of the original and
the transformed structures in one go (``build_frames`` makes the list, ``evaluate`` compares the answers).
The default limits are deliberately loose guesses to catch real faults, not tuned values: they are meant to
be adjusted once they have been measured on real models.
"""
from __future__ import annotations

import numpy as np
from ase import Atoms

KINDS = ("translation", "rotation", "permutation")
TOL_ENERGY_PER_ATOM = 1e-3     # eV/atom (default guess)
TOL_FORCE = 1e-2               # eV/A (default guess)
TOL_DRIFT = 1e-3               # eV/atom/ps drift of the total energy in a short NVE run (default guess)


def _plain(a: Atoms) -> Atoms:
    return Atoms(numbers=a.numbers.copy(), positions=a.positions.copy(), cell=a.cell.array.copy(), pbc=a.pbc.copy())


def _random_rotation(rng) -> np.ndarray:
    q, r = np.linalg.qr(rng.normal(size=(3, 3)))
    q = q @ np.diag(np.sign(np.diag(r)))
    if np.linalg.det(q) < 0:
        q[:, 0] *= -1
    return q


def build_frames(structures, seed: int = 0):
    """Original plus three transformed copies per structure.

    Returns ``(frames, layout)``: ``frames`` goes to the model; ``layout[i]`` says what frame i is:
    ``{"base": frame index of the original, "kind": "original"|KINDS, "R": matrix or None, "perm": array or None}``."""
    rng = np.random.default_rng(seed)
    frames, layout = [], []
    for a in structures:
        base = len(frames)
        o = _plain(a)
        frames.append(o); layout.append({"base": base, "kind": "original", "R": None, "perm": None})
        t = _plain(a); t.positions += rng.uniform(-3.0, 3.0, size=3)
        frames.append(t); layout.append({"base": base, "kind": "translation", "R": None, "perm": None})
        R = _random_rotation(rng)
        r = _plain(a); r.positions = r.positions @ R.T; r.set_cell(r.cell.array @ R.T, scale_atoms=False)
        frames.append(r); layout.append({"base": base, "kind": "rotation", "R": R, "perm": None})
        perm = rng.permutation(len(a))
        p = Atoms(numbers=o.numbers[perm], positions=o.positions[perm], cell=o.cell.array.copy(), pbc=o.pbc.copy())
        frames.append(p); layout.append({"base": base, "kind": "permutation", "R": None, "perm": perm})
    return frames, layout


def evaluate(energies, forces, layout, tol_energy: float = TOL_ENERGY_PER_ATOM, tol_force: float = TOL_FORCE) -> list:
    """Compare the model's answers on the transformed frames with its answers on the originals.

    ``energies``: one value per frame; ``forces``: one (atoms, 3) array per frame. Returns one row per kind with the
    largest deviations seen over all structures and whether they stay within the limits."""
    worst = {k: {"dE": 0.0, "dF": 0.0, "n": 0} for k in KINDS}
    for i, lay in enumerate(layout):
        k = lay["kind"]
        if k == "original":
            continue
        b = lay["base"]
        e0, f0, e1, f1 = float(energies[b]), np.asarray(forces[b], float), float(energies[i]), np.asarray(forces[i], float)
        if not (np.isfinite(e0) and np.isfinite(e1)) or f0.shape != f1.shape:
            raise ValueError("the model gave no usable answer for a frame")
        if k == "rotation":
            f0 = f0 @ lay["R"].T
        elif k == "permutation":
            f0 = f0[lay["perm"]]
        n = len(f0)
        w = worst[k]
        w["dE"] = max(w["dE"], abs(e1 - e0) / max(1, n))
        w["dF"] = max(w["dF"], float(np.max(np.abs(f1 - f0))) if f0.size else 0.0)
        w["n"] += 1
    return [{"kind": k, "n": w["n"], "max_dE_per_atom": w["dE"], "max_dF": w["dF"],
             "ok": bool(w["dE"] <= tol_energy and w["dF"] <= tol_force)} for k, w in worst.items() if w["n"]]


def judge_conservation(results, tol_drift: float = TOL_DRIFT) -> list:
    """Energy conservation (plan item M3): the worker ran a short NVE run per structure and returns, for each, the slope of
    the total energy per atom (eV/atom/ps) and its scatter. A force field that is not the gradient of its energy drifts.
    The limit is a default guess to be tuned on real models; the scatter is reported but not judged."""
    rows = []
    for r in results:
        if r.get("error"):
            rows.append({"index": r.get("index", -1), "ok": False, "error": str(r["error"])})
            continue
        d, s = float(r["drift_ev_atom_ps"]), float(r["fluct_ev_atom"])
        rows.append({"index": r["index"], "drift_ev_atom_ps": d, "fluct_ev_atom": s, "steps": int(r["steps"]),
                     "dt_fs": float(r["dt_fs"]), "ok": bool(np.isfinite(d) and abs(d) <= tol_drift)})
    return rows
