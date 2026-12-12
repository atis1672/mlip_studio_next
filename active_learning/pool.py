"""The candidate pool: loading, generating and checking structures."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from ase import Atoms
from ase.data import covalent_radii
from ase.io import read as ase_read, write as ase_write

from ase.neighborlist import neighbor_list

from active_learning.fileio import atomic_save

STRUCTURE_SUFFIXES = {".cif", ".xyz", ".extxyz", ".traj", ".vasp", ".poscar", ".contcar", ".json"}


def load_structures(path, max_frames: int | None = None, every: int = 1) -> list[Atoms]:
    """Read one structure file; trajectories and multi-frame xyz give several structures."""
    p = Path(path)
    if p.suffix.lower() not in STRUCTURE_SUFFIXES and p.name.upper() not in ("POSCAR", "CONTCAR"):
        raise ValueError(f"unsupported file type: {p.name}")
    frames = ase_read(str(p), index=":")
    frames = list(frames) if isinstance(frames, list) else [frames]
    frames = frames[::max(1, every)]
    if max_frames:
        frames = frames[:max_frames]
    out = []
    for k, a in enumerate(frames):
        a = a.copy()
        a.calc = None
        a.info["source"] = f"{p.name}" + (f"#{k}" if len(frames) > 1 else "")
        out.append(a)
    return out


def rattle_variants(atoms: Atoms, n: int, stdev: float = 0.05, seed: int = 0) -> list[Atoms]:
    out = []
    for k in range(n):
        a = atoms.copy()
        a.calc = None
        a.rattle(stdev=stdev, seed=seed + k)
        a.info["source"] = f"{atoms.info.get('source', 'structure')}|rattle{stdev:g}#{k}"
        out.append(a)
    return out


def strain_variants(atoms: Atoms, n: int, max_strain: float = 0.04, seed: int = 0) -> list[Atoms]:
    rng = np.random.default_rng(seed)
    out = []
    for k in range(n):
        eps = rng.uniform(-max_strain, max_strain, size=(3, 3))
        eps = 0.5 * (eps + eps.T)
        a = atoms.copy()
        a.calc = None
        a.set_cell(a.cell.array @ (np.eye(3) + eps), scale_atoms=True)
        a.info["source"] = f"{atoms.info.get('source', 'structure')}|strain{max_strain:g}#{k}"
        out.append(a)
    return out


def check_structure(atoms: Atoms, min_dist_factor: float = 0.55, max_atoms: int | None = 300) -> list[str]:
    """Problems that make a structure unsuitable for DFT; empty list = fine."""
    problems = []
    if len(atoms) == 0:
        return ["no atoms"]
    if atoms.cell.volume < 1e-6:
        problems.append("no unit cell (periodic cell required for CASTEP)")
    if max_atoms and len(atoms) > max_atoms:
        problems.append(f"{len(atoms)} atoms: DFT cost will be very high (limit {max_atoms})")
    if len(atoms) > 1:
        radii = covalent_radii[atoms.numbers]
        i, j, d = neighbor_list("ijd", atoms, 3.0)
        if len(d):
            lim = min_dist_factor * (radii[i] + radii[j])
            bad = d < lim
            if bad.any():
                k = int(np.argmin(d - lim))
                problems.append(f"atoms too close: {atoms[i[k]].symbol}{i[k] + 1}-{atoms[j[k]].symbol}{j[k] + 1} at {d[k]:.2f} A")
    return problems


def drop_duplicates(fps: np.ndarray, tol: float = 1e-6) -> list[int]:
    """Indices of structures whose fingerprint is (almost) identical to an earlier one."""
    dup = []
    seen: list[np.ndarray] = []
    for k, f in enumerate(fps):
        if any(np.linalg.norm(f - g) <= tol for g in seen):
            dup.append(k)
        else:
            seen.append(f)
    return dup


def save_pool(structures, path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    clean = []
    for a in structures:
        b = a.copy()
        b.calc = None
        clean.append(b)
    atomic_save(path, lambda tmp: ase_write(tmp, clean, format="extxyz"))


def load_pool(path) -> list[Atoms]:
    p = Path(path)
    if not p.exists():
        return []
    frames = ase_read(str(p), index=":", format="extxyz")
    return list(frames) if isinstance(frames, list) else [frames]
