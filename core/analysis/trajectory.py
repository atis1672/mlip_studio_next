"""Reading a structure or a trajectory, the time between its frames, unwrapped positions, molecules."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from core.analysis.base import METALS, AnalysisError, L, bond_cutoffs, mic, neighbours

MD_NAMES = ("nvt", "npt", "nve")


def frame_time_from_job(path: Path) -> float | None:
    """fs between frames from the settings of the job that wrote the file (older files do not hold it)."""
    path = Path(path)
    for folder in list(path.parents)[:4]:
        f = folder / "job_spec.json"
        if not f.exists():
            continue
        try:
            spec = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        for s in spec.get("steps") or []:
            if isinstance(s, dict) and s.get("id") in MD_NAMES and path.name.startswith(s["id"]):
                p = s.get("params") or {}
                try:
                    return float(p.get("timestep_fs", 1.0)) * max(1, int(float(p.get("traj_interval", 10))))
                except (TypeError, ValueError):
                    return None
    return None


class Trajectory:
    """Frames with the same atoms in the same order."""

    def __init__(self, frames, dt_fs: float | None = None, name: str = "", time_known: bool | None = None):
        if not frames:
            raise AnalysisError(L("Dosyada yapı yok.", "There is no structure in the file."))
        n0 = frames[0].get_atomic_numbers()
        if any(len(f) != len(n0) or (f.get_atomic_numbers() != n0).any() for f in frames):
            raise AnalysisError(L("Karelerde atom sayısı ya da sırası değişiyor (örneğin GCMC); bu analizler sabit atomlar ister.",
                                  "The number or the order of the atoms changes between frames (GCMC, for example); these analyses need the same atoms."))
        self.frames, self.name = frames, name
        self.dt_fs = float(dt_fs) if dt_fs else 1.0
        self.time_known = bool(dt_fs) if time_known is None else time_known
        self.symbols = np.array(frames[0].get_chemical_symbols())
        self._unwrapped = self._species = None

    def __len__(self):
        return len(self.frames)

    @property
    def natoms(self):
        return len(self.symbols)

    @property
    def periodic(self) -> bool:
        return bool(self.frames[0].pbc.any()) and abs(np.linalg.det(self.frames[0].cell.array)) > 1e-6

    @property
    def elements(self) -> list[str]:
        return sorted(set(self.symbols.tolist()))

    def index(self, sym) -> np.ndarray:
        return np.nonzero(self.symbols == sym)[0]

    def sample(self, limit: int, equal_steps: bool = False):
        """At most limit frames, spread from the first to the last: (frame numbers, frames). equal_steps: the same number of frames between
        any two of them, as a time correlation needs (the last frame may then be missing)."""
        k = np.arange(0, len(self), -(-len(self) // max(1, limit))) if equal_steps else np.unique(np.linspace(0, len(self) - 1, min(limit, len(self))).astype(int))
        return k, [self.frames[i] for i in k]

    def unwrapped(self) -> np.ndarray:
        """Positions (frames x atoms x 3) without jumps at the cell faces and without drift: that of the framework's centre of mass when the
        structure has a framework with molecules in it, otherwise that of the whole system. A step longer than half the cell between two frames
        cannot be told from a jump."""
        if self._unwrapped is None:
            f0 = self.frames[0]
            out = np.empty((len(self), self.natoms, 3))
            out[0] = f0.positions
            for i in range(1, len(self)):
                a = self.frames[i]
                if self.periodic:
                    # in fractional coordinates, so that a changing cell does not look like motion through a face
                    p, q = self.frames[i - 1], a
                    df = q.positions @ np.linalg.inv(q.cell.array) - p.positions @ np.linalg.inv(p.cell.array)
                    df -= np.round(df) * a.pbc
                    out[i] = out[i - 1] + df @ q.cell.array
                else:
                    out[i] = a.positions
            m = f0.get_masses()[None, :, None]
            species, frame = self.species()
            still = frame if species and len(frame) else np.arange(self.natoms)
            com = (out[:, still] * m[:, still]).sum(1, keepdims=True) / m[:, still].sum()
            self._unwrapped = out - (com - com[:1])
        return self._unwrapped

    def species(self):
        """({formula: [atoms of each molecule]}, atoms of the framework) in the first frame; the rule of the MD step."""
        if self._species is None:
            from services.calculators.mlip_worker import find_species
            self._species = find_species(self.frames[0])
        return self._species

    def cut(self, first: int = 0, last: int | None = None, every: int = 1) -> "Trajectory":
        return Trajectory(self.frames[first:last:max(1, every)], self.dt_fs * max(1, every), self.name, self.time_known)


def load(path, max_frames: int = 20000) -> Trajectory:
    from ase.io import read
    path = Path(path)
    try:
        frames = read(str(path), index=":")
    except Exception as exc:
        raise AnalysisError(L(f"Dosya okunamadı: {path.name} ({exc})", f"The file could not be read: {path.name} ({exc})")) from None
    frames = [frames] if not isinstance(frames, list) else frames
    if len(frames) > max_frames:
        frames = frames[:: int(np.ceil(len(frames) / max_frames))]
    t = [f.info.get("time_fs") for f in frames[:3]]
    dt = float(t[1]) - float(t[0]) if len(t) > 1 and None not in t[:2] and float(t[1]) > float(t[0]) else None
    if dt is None and len(frames) > 1:
        dt = frame_time_from_job(path)
    return Trajectory(frames, dt, path.name)


def molecules(atoms, factor: float = 1.2, cut: dict | None = None):
    """Connected groups of bonded atoms: (group number of each atom, list of index arrays)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    i, j, _d, _v = neighbours(atoms, cut or bond_cutoffs(atoms.get_chemical_symbols(), factor))
    n = len(atoms)
    k, lab = connected_components(coo_matrix((np.ones(len(i)), (i, j)), shape=(n, n)), directed=False)
    order = np.argsort(lab, kind="stable")
    return lab, np.split(order, np.cumsum(np.bincount(lab, minlength=k))[:-1])


def formula(symbols) -> str:
    from ase.formula import Formula
    s = list(symbols)
    return Formula.from_list(s).format("metal" if any(q in METALS for q in s) else "hill")


def distance(a, b, atoms) -> np.ndarray:
    return np.linalg.norm(mic(np.atleast_2d(b) - np.atleast_2d(a), atoms.cell.array, atoms.pbc), axis=-1)
