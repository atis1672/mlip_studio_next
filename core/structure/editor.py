"""Hand editing of a structure: delete, cut, copy and paste atoms, change their element, add an atom or a water molecule,
undo / redo.

Works on a copy of an ASE ``Atoms``; the original file is never changed (the Workbench saves the result as a new
structure). The cell and periodicity are kept, new positions are wrapped into the cell along periodic axes, and
``close_contacts`` lists atoms that came too close (minimum-image distances). No tkinter here.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

try:
    from ase import Atoms
    from ase.data import atomic_numbers, chemical_symbols, covalent_radii
except Exception:          # pragma: no cover - ASE is installed with the program
    Atoms = None
    atomic_numbers, chemical_symbols, covalent_radii = {}, [], []

WATER_OH = 0.9572           # Å, TIP3P geometry
WATER_HOH = 104.52          # degrees
CONTACT_FACTOR = 0.6        # "too close": below 0.6 × the sum of covalent radii
CONTACT_MIN = 0.5           # ... and never closer than 0.5 Å
ROOM_BACK = 0.8             # a pasted piece goes back to its old place while nothing is nearer than this x the covalent radii
ROOM_FREE = 1.3             # ... and otherwise to the nearest place where it is not bonded to anything


class EditError(ValueError):
    """An edit that cannot be done (bad index or element); the structure is unchanged."""


def rcov(sym: str) -> float:
    z = atomic_numbers.get(sym)
    return float(covalent_radii[z]) if z else 1.0


def is_element(sym: str) -> bool:
    return sym in atomic_numbers and sym != "X"


class StructureEditor:
    def __init__(self, atoms) -> None:
        self.atoms = atoms.copy()
        self._undo: list[tuple[str, object]] = []
        self._redo: list[tuple[str, object]] = []
        self.last_added: list[int] = []

    # ------------------------------------------------------------------ history
    def _push(self, label: str) -> None:
        self._undo.append((label, self.atoms.copy()))
        self._redo.clear()
        if len(self._undo) > 100:
            self._undo.pop(0)

    def can_undo(self) -> bool:
        return bool(self._undo)

    def can_redo(self) -> bool:
        return bool(self._redo)

    def undo(self) -> str:
        if not self._undo:
            return ""
        label, prev = self._undo.pop()
        self._redo.append((label, self.atoms.copy()))
        self.atoms = prev
        self.last_added = []
        return label

    def redo(self) -> str:
        if not self._redo:
            return ""
        label, nxt = self._redo.pop()
        self._undo.append((label, self.atoms.copy()))
        self.atoms = nxt
        self.last_added = []
        return label

    @property
    def changed(self) -> bool:
        return bool(self._undo)

    def history(self) -> list[str]:
        return [lab for lab, _a in self._undo]

    # ------------------------------------------------------------------ helpers
    def _check(self, indices) -> list[int]:
        idx = sorted({int(i) for i in indices})
        if not idx:
            raise EditError("no atom selected")
        n = len(self.atoms)
        if any(i < 0 or i >= n for i in idx):
            raise EditError("atom index out of range")
        return idx

    def _wrap(self, pos: np.ndarray) -> np.ndarray:
        pbc = self.atoms.get_pbc()
        if self.atoms.cell.volume <= 1e-9 or not any(pbc):
            return np.asarray(pos, dtype=float)
        frac = np.linalg.solve(self.atoms.cell.array.T, np.asarray(pos, dtype=float).reshape(-1, 3).T).T
        for ax in range(3):
            if pbc[ax]:
                frac[:, ax] -= np.floor(frac[:, ax])
        return (frac @ self.atoms.cell.array).reshape(np.shape(pos))

    def _vectors_from(self, i: int, cutoff: float = 3.2) -> list[np.ndarray]:
        """Minimum-image vectors from atom i to its neighbours within ``cutoff``."""
        p = self.atoms.get_positions()
        out = []
        for j in range(len(self.atoms)):
            if j == i:
                continue
            d = self.mic(p[j] - p[i])
            if np.linalg.norm(d) <= cutoff:
                out.append(d)
        return out

    def mic(self, d: np.ndarray) -> np.ndarray:
        d = np.asarray(d, dtype=float)
        pbc = self.atoms.get_pbc()
        if self.atoms.cell.volume <= 1e-9 or not any(pbc):
            return d
        cell = self.atoms.cell.array
        f = np.linalg.solve(cell.T, d)
        for ax in range(3):
            if pbc[ax]:
                f[ax] -= round(f[ax])
        return f @ cell

    def free_direction(self, i: int) -> np.ndarray:
        """A unit vector from atom i pointing away from its neighbours (+z when it has none or they cancel)."""
        vecs = self._vectors_from(i)
        if vecs:
            s = -sum(v / max(np.linalg.norm(v), 1e-9) for v in vecs)
            if np.linalg.norm(s) > 0.2:
                return s / np.linalg.norm(s)
            # neighbours all round: the direction furthest from every neighbour among a few trial directions
            trials = [np.array(t, dtype=float) for t in ((0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0),
                                                       (1, 1, 1), (-1, -1, 1), (1, -1, -1), (-1, 1, -1))]
            units = [v / np.linalg.norm(v) for v in vecs]
            best = max(trials, key=lambda t: min(np.linalg.norm(t / np.linalg.norm(t) - u) for u in units))
            return best / np.linalg.norm(best)
        return np.array([0.0, 0.0, 1.0])

    # ------------------------------------------------------------------ edits
    def delete(self, indices) -> list[int]:
        idx = self._check(indices)
        self._push(f"delete {len(idx)}")
        del self.atoms[idx]
        self.last_added = []
        return idx

    def change_element(self, indices, sym: str) -> list[int]:
        sym = str(sym).strip().capitalize() if len(str(sym).strip()) <= 2 else str(sym).strip()
        if not is_element(sym):
            raise EditError(f"unknown element: {sym}")
        idx = self._check(indices)
        self._push(f"element {sym}")
        syms = self.atoms.get_chemical_symbols()
        for i in idx:
            syms[i] = sym
        self.atoms.set_chemical_symbols(syms)
        self.last_added = []
        return idx

    def add_atom(self, sym: str, position) -> int:
        sym = str(sym).strip()
        if not is_element(sym):
            raise EditError(f"unknown element: {sym}")
        pos = self._wrap(np.asarray(position, dtype=float))
        self._push(f"add {sym}")
        self.atoms.append(Atoms(sym, positions=[pos])[0])
        self.last_added = [len(self.atoms) - 1]
        return len(self.atoms) - 1

    def position_near(self, i: int, sym: str, distance: float | None = None) -> np.ndarray:
        """Where a new atom goes next to atom i: at the bond length (sum of covalent radii) away from i's
        neighbours."""
        self._check([i])
        d = distance if distance else rcov(self.atoms[i].symbol) + rcov(sym)
        return self.atoms.get_positions()[i] + self.free_direction(i) * d

    def add_near(self, i: int, sym: str, distance: float | None = None) -> int:
        return self.add_atom(sym, self.position_near(i, sym, distance))

    def add_between(self, i: int, j: int, sym: str) -> int:
        """A new atom halfway between atoms i and j (shortest, minimum-image path)."""
        self._check([i, j])
        p = self.atoms.get_positions()
        return self.add_atom(sym, p[i] + 0.5 * self.mic(p[j] - p[i]))

    def add_water(self, anchor: int | None = None, position=None, distance: float = 2.6) -> list[int]:
        """A rigid water molecule (O–H 0.9572 Å, H–O–H 104.52°). With ``anchor``: the O ``distance`` Å from that
        atom, away from its neighbours, the H atoms pointing further away; with ``position``: the O there."""
        if position is None:
            if anchor is None:
                raise EditError("no atom selected")
            self._check([anchor])
            direction = self.free_direction(anchor)
            o = self.atoms.get_positions()[anchor] + direction * distance
        else:
            o = np.asarray(position, dtype=float)
            direction = np.array([0.0, 0.0, 1.0])
        # the molecule's plane contains ``direction``; the bisector points along it, away from the anchor
        perp = np.cross(direction, [1.0, 0.0, 0.0])
        if np.linalg.norm(perp) < 1e-3:
            perp = np.cross(direction, [0.0, 1.0, 0.0])
        perp /= np.linalg.norm(perp)
        half = math.radians(WATER_HOH / 2)
        h1 = o + WATER_OH * (math.cos(half) * direction + math.sin(half) * perp)
        h2 = o + WATER_OH * (math.cos(half) * direction - math.sin(half) * perp)
        pos = self._wrap(np.array([o, h1, h2]))
        self._push("add H2O")
        self.atoms.extend(Atoms("OH2", positions=pos))
        n = len(self.atoms)
        self.last_added = [n - 3, n - 2, n - 1]
        return self.last_added

    # ------------------------------------------------------------------ cut, copy, paste
    def fragment(self, indices):
        """A copy of these atoms as an ``Atoms`` without a cell. A piece that lies across the cell's edge is put together.
        The order stays: the first one makes the bond when the piece is pasted beside an atom."""
        self._check(indices)
        idx = list(dict.fromkeys(int(i) for i in indices))
        p = self.atoms.get_positions()
        pos, left, done = {idx[0]: p[idx[0]]}, idx[1:], [idx[0]]
        while left:                                        # each atom beside its nearest one that has a place already
            best = min(((float(np.linalg.norm(d)), i, j, d) for i in left for j in done for d in (self.mic(p[i] - p[j]),)), key=lambda x: x[:3]) \
                if len(idx) <= 60 else (0.0, left[0], idx[0], self.mic(p[left[0]] - p[idx[0]]))
            _d, i, j, vec = best
            pos[i] = pos[j] + vec
            done.append(i)
            left.remove(i)
        piece = self.atoms[idx]
        piece.set_constraint()
        piece.set_positions([pos[i] for i in idx])
        piece.set_cell(None)
        piece.set_pbc(False)
        piece.calc = None
        piece.info = {}
        return piece

    def cut(self, indices):
        """Take these atoms out (one step of the history); returns them for ``paste``."""
        piece = self.fragment(indices)
        self._push(f"cut {len(piece)}")
        del self.atoms[self._check(indices)]
        self.last_added = []
        return piece

    def _room(self, symbols, places: np.ndarray) -> np.ndarray:
        """For each trial placing (k x atoms x 3) the smallest distance to the structure over the sum of covalent radii."""
        n = len(self.atoms)
        if not n:
            return np.full(len(places), np.inf)
        from scipy.spatial import cKDTree
        host, cell, pbc = self.atoms.get_positions(), self.atoms.cell.array, self.atoms.get_pbc()
        flat = places.reshape(-1, 3)
        if self.atoms.cell.volume > 1e-9 and any(pbc):
            host, flat = self._wrap(host), self._wrap(flat)
            steps = [(-1, 0, 1) if per else (0,) for per in pbc]
            host = np.concatenate([host + np.array([a, b, c]) @ cell for a in steps[0] for b in steps[1] for c in steps[2]])
        r_host = np.resize([rcov(s) for s in self.atoms.get_chemical_symbols()], len(host))
        k = min(6, len(host))
        d, j = cKDTree(host).query(flat, k=k)
        r = np.tile([rcov(s) for s in symbols], len(places))
        ratio = np.asarray(d).reshape(len(flat), k) / (r[:, None] + r_host[np.asarray(j).reshape(len(flat), k)])
        return ratio.min(axis=1).reshape(places.shape[:2]).min(axis=1)

    def place(self, piece, anchor: int | None = None) -> tuple[np.ndarray, str]:
        """(positions, where) for a piece: "beside" the atom ``anchor`` at bond length, its first atom towards it; "back" where
        it came from when that place is free; "free": the nearest place where it touches nothing (or the roomiest one)."""
        pos, syms = piece.get_positions(), piece.get_chemical_symbols()
        if anchor is not None:
            self._check([anchor])
            way = self.free_direction(anchor)
            at = self.position_near(anchor, syms[0])
            out = pos - pos[0] + at
            if len(pos) > 1 and self._room(syms[1:], out[None, 1:])[0] < ROOM_BACK:      # it would point into the structure: turn it away
                v = pos.mean(axis=0) - pos[0]
                if np.linalg.norm(v) > 1e-6:
                    out = (pos - pos[0]) @ _turn(v / np.linalg.norm(v), way).T + at
            return out, "beside"
        if self._room(syms, pos[None])[0] >= ROOM_BACK:
            return pos, "back"
        ways = np.array([(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1) if (x, y, z) != (0, 0, 0)], dtype=float)
        ways /= np.linalg.norm(ways, axis=1)[:, None]
        reach = np.arange(1.0, 10.01, 0.5) if len(pos) <= 200 else np.arange(2.0, 10.01, 2.0)
        shifts = (reach[:, None, None] * ways).reshape(-1, 3)
        room = self._room(syms, pos[None] + shifts[:, None, :])
        good = np.flatnonzero(room >= ROOM_FREE)
        return pos + shifts[good[0] if len(good) else int(np.argmax(room))], "free"

    def paste(self, piece, anchor: int | None = None) -> str:
        """Add a piece taken with ``cut`` or ``fragment`` (one step of the history); returns where it went (see ``place``)."""
        if piece is None or not len(piece):
            raise EditError("nothing to paste")
        pos, where = self.place(piece, anchor)
        self._push(f"paste {len(piece)}")
        n = len(self.atoms)
        new = Atoms(piece.get_chemical_symbols(), positions=self._wrap(pos))
        for name in ("tags", "initial_magmoms", "initial_charges"):       # only what this structure has too
            if name in self.atoms.arrays and name in piece.arrays:
                new.set_array(name, piece.arrays[name])
        self.atoms.extend(new)
        self.last_added = list(range(n, len(self.atoms)))
        return where

    # ------------------------------------------------------------------ checks and saving
    def close_contacts(self, only: list[int] | None = None) -> list[tuple[int, int, float]]:
        """Pairs closer than 0.6 × the sum of covalent radii (at least 0.5 Å), minimum-image distances.
        ``only``: pairs that involve these atoms (e.g. the ones just added)."""
        p = self.atoms.get_positions()
        syms = self.atoms.get_chemical_symbols()
        n = len(p)
        rows = range(n) if only is None else sorted({i for i in only if 0 <= i < n})
        out = []
        seen = set()
        for i in rows:
            for j in range(n):
                if j == i or (min(i, j), max(i, j)) in seen:
                    continue
                d = float(np.linalg.norm(self.mic(p[j] - p[i])))
                lim = max(CONTACT_MIN, CONTACT_FACTOR * (rcov(syms[i]) + rcov(syms[j])))
                if d < lim:
                    seen.add((min(i, j), max(i, j)))
                    out.append((min(i, j), max(i, j), d))
        return sorted(out)


def _turn(u: np.ndarray, v: np.ndarray) -> np.ndarray:
    """The rotation that takes the unit vector u to v."""
    w, c = np.cross(u, v), float(np.dot(u, v))
    if c < -1 + 1e-9:                                       # opposite: half a turn about any axis across
        a = np.cross(u, [1.0, 0.0, 0.0] if abs(u[0]) < 0.9 else [0.0, 1.0, 0.0])
        a /= np.linalg.norm(a)
        return 2 * np.outer(a, a) - np.eye(3)
    k = np.array([[0, -w[2], w[1]], [w[2], 0, -w[0]], [-w[1], w[0], 0]])
    return np.eye(3) + k + k @ k / (1 + c)


def new_structure_path(folder, stem: str, ext: str = ".cif") -> Path:
    """``<stem>_edit1.cif``, ``_edit2`` ... : the first name not yet used in ``folder`` (nothing is overwritten)."""
    folder = Path(folder)
    base = stem
    for suffix in ("_edit",):
        k = base.rfind(suffix)
        if k > 0 and base[k + len(suffix):].isdigit():
            base = base[:k]
    n = 1
    while True:
        p = folder / f"{base}_edit{n}{ext}"
        if not p.exists():
            return p
        n += 1


def save_new(atoms, folder, stem: str) -> Path:
    """Write ``atoms`` as a new CIF (or XYZ for a structure without a cell) and return its path."""
    from ase.io import write
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    ext = ".cif" if atoms.cell.volume > 1e-9 else ".xyz"
    p = new_structure_path(folder, stem, ext)
    write(str(p), atoms)
    return p
