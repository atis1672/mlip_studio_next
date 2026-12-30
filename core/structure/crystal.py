"""Build a crystal from its description: space group, cell and the atoms of the asymmetric unit (Structure > Crystal Builder).

The symmetry operations of all 230 space groups in their 530 tabulated settings (origin choice, unique axis, hexagonal or
rhombohedral axes) come from spglib; nothing is typed in by hand here. An atom typed almost on a special position (0.3333
for 1/3) is moved onto it, otherwise its symmetry copies would lie on top of each other. No tkinter here.

Partial occupancy is not offered: the models and the DFT codes used by the program need whole atoms.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np

from core.structure.editor import CONTACT_FACTOR, CONTACT_MIN, is_element

SNAP = 0.05            # Å: an atom this close to one of its own symmetry copies belongs on the special position
SAME = 0.05            # Å: two different sites this close are one place typed twice
MAX_ATOMS = 20000
ANGLE = {"alpha": 3, "beta": 4, "gamma": 5}
NAMES = ("a", "b", "c", "alpha", "beta", "gamma")


class CrystalError(ValueError):
    """Input that gives no crystal: ``key`` is a text key, ``kw`` its values."""

    def __init__(self, key: str, **kw) -> None:
        super().__init__(f"{key} {kw}" if kw else key)
        self.key, self.kw = key, kw


# ------------------------------------------------------------------------------------------------ space groups
@dataclass(frozen=True)
class Setting:
    hall: int            # spglib's Hall number, 1-530
    number: int          # International Tables number, 1-230
    symbol: str          # symbol in this setting: I4_1/amd, Pbnm, P2_1/n
    choice: str          # '1' / '2' origin, 'H' / 'R' axes, 'b1', 'cab', ... ('' when there is only one)
    full: str
    hall_symbol: str

    @property
    def system(self) -> str:
        return system_of(self.number)

    @property
    def centring(self) -> str:
        c = self.full.strip()[0]
        return "P" if c == "R" and self.choice == "R" else c


def system_of(n: int) -> str:
    for last, name in ((2, "triclinic"), (15, "monoclinic"), (74, "orthorhombic"), (142, "tetragonal"), (167, "trigonal"), (194, "hexagonal"), (230, "cubic")):
        if n <= last:
            return name
    raise CrystalError("cb_e_sg", s=n)


def _spglib():
    try:
        import spglib
    except ImportError:
        raise CrystalError("cb_e_spglib") from None
    return spglib


def _short(x) -> str:
    """Symbol of this very setting. spglib gives the standard one (P2_1/c) for every monoclinic cell, so it is read off the
    full symbol there: 'P 1 2_1/n 1' is P2_1/n."""
    if 3 <= x.number <= 15:
        p = x.international_full.split()
        return p[0] + "".join(q for q in p[1:] if q != "1")
    return x.international_short


@lru_cache(maxsize=1)
def settings() -> tuple[Setting, ...]:
    sp = _spglib()
    out = []
    for h in range(1, 531):
        x = sp.get_spacegroup_type(h)
        out.append(Setting(h, int(x.number), _short(x), x.choice, x.international_full, x.hall_symbol))
    return tuple(out)


def default_setting(number: int) -> Setting:
    """The usual one: origin at the inversion centre (choice 2) where there are two origins, hexagonal axes for R groups,
    otherwise the first in the tables (unique axis b, standard axes)."""
    s = [x for x in settings() if x.number == number]
    if not s:
        raise CrystalError("cb_e_sg", s=number)
    return next((x for x in s if x.choice == "2"), s[0])


def _norm(s: str) -> str:
    return re.sub(r"[\s_]+", "", s).lower().replace("−", "-").replace("–", "-")


OLD_NAMES = {39: "Abm2", 41: "Aba2", 64: "Cmca", 67: "Cmma", 68: "Ccca"}       # before the letter e came in; still on many files


def _forms(x: Setting) -> set[str]:
    out = {_norm(x.symbol), _norm(x.full)}
    if x.number in OLD_NAMES and x.choice in ("", "1", "2"):
        out.add(_norm(OLD_NAMES[x.number]))
    if 195 <= x.number <= 230:                       # older symbols without the bar: Fm3m, Pa3, Ia3d
        out |= {f.replace("-3", "3") for f in out}
    return out


def find_settings(text: str) -> list[Setting]:
    """Every tabulated setting that the typed number or symbol means, the usual one first. '141', 'I41/amd', 'I 41/a m d',
    'P21/n', 'Pbnm', 'Fm3m' and 'R-3c' are all understood; ':1', ':2', ':H', ':R' after the symbol choose the setting, as in
    CIF files."""
    s = _norm(text)
    m = re.fullmatch(r"(.+):([12hr])", s)
    if m:
        out = find_settings(m.group(1))
        want = [x for x in out if x.choice.lower() == m.group(2)]
        if not want:
            raise CrystalError("cb_e_sg", s=text.strip())
        return want + [x for x in out if x not in want]
    if not s:
        raise CrystalError("cb_e_sg_empty")
    if s.isdigit():
        n = int(s)
        if not 1 <= n <= 230:
            raise CrystalError("cb_e_sg", s=text.strip())
        first, hit = default_setting(n), None
    else:
        hit = [x for x in settings() if s in _forms(x)]
        if not hit:
            raise CrystalError("cb_e_sg", s=text.strip())
        first = default_setting(hit[0].number)
        if first not in hit:
            first = hit[0]
        n = first.number
    return [first] + [x for x in settings() if x.number == n and x != first]


@lru_cache(maxsize=64)
def operations(hall: int) -> tuple[np.ndarray, np.ndarray]:
    """Rotations (n, 3, 3) and translations (n, 3) of the group, centring included."""
    d = _spglib().get_symmetry_from_database(hall)
    return np.array(d["rotations"], int), np.array(d["translations"], float)


# ------------------------------------------------------------------------------------------------ cell
def unique_axis(s: Setting) -> str:
    """Monoclinic: the axis of the 2-fold rotation (a, b or c)."""
    return s.choice.lstrip("-")[:1] or "b"


def free_parameters(s: Setting) -> tuple[str, ...]:
    """The lattice parameters the crystal system leaves free; the others follow from them."""
    k = s.system
    if k == "triclinic":
        return NAMES
    if k == "monoclinic":
        return ("a", "b", "c", {"a": "alpha", "b": "beta", "c": "gamma"}[unique_axis(s)])
    if k == "orthorhombic":
        return ("a", "b", "c")
    if k == "cubic":
        return ("a",)
    if s.choice == "R":
        return ("a", "alpha")
    return ("a", "c")


def cell_parameters(s: Setting, values: dict) -> list[float]:
    """All six from the free ones: a, b, c in Å, angles in degrees."""
    free = free_parameters(s)
    v = {}
    for n in free:
        try:
            v[n] = number(values.get(n))
        except CrystalError:
            raise CrystalError("cb_e_param", p=n) from None
        if n in ANGLE and not 5.0 < v[n] < 175.0:
            raise CrystalError("cb_e_angle", p=n)
        if n not in ANGLE and not 0.5 <= v[n] <= 500.0:
            raise CrystalError("cb_e_length", p=n)
    a = v["a"]
    out = [a, v.get("b", a), v.get("c", a), 90.0, 90.0, 90.0]
    for n, i in ANGLE.items():
        if n in v:
            out[i] = v[n]
    if s.choice == "R":
        out[3:] = [v["alpha"]] * 3
        if v["alpha"] >= 119.99:
            raise CrystalError("cb_e_angle", p="alpha")
    elif s.system in ("trigonal", "hexagonal"):
        out[5] = 120.0
    ca, cb, cg = (math.cos(math.radians(x)) for x in out[3:])
    if 1 - ca * ca - cb * cb - cg * cg + 2 * ca * cb * cg <= 1e-6:
        raise CrystalError("cb_e_cell")
    return out


def number(text) -> float:
    """A number as people write it: 0.208, 0,208 (decimal comma), 1/3, -1/4."""
    s = str(text if text is not None else "").strip().replace("−", "-").replace(",", ".")
    m = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)", s)
    try:
        v = float(m.group(1)) / float(m.group(2)) if m else float(s)
    except (ValueError, ZeroDivisionError):
        raise CrystalError("cb_e_number", s=s or "–") from None
    if not math.isfinite(v):
        raise CrystalError("cb_e_number", s=s)
    return v


def parse_sites(text: str) -> list[tuple[str, str, str, str]]:
    """(element, x, y, z) from pasted lines: 'Ti 0 0 0', 'O1 O 0 0 0.208 1.0', 'O;0,25;0;1/3'. Labels, occupancies and lines that
    are no atom are left out."""
    out = []
    for line in text.replace("\u00a0", " ").splitlines():
        w = [q for q in re.split(r"[\s;]+", line.strip()) if q]
        el, nums = "", []
        for q in w:
            if nums or el:
                try:
                    number(re.sub(r"\(\d+\)$", "", q))
                    nums.append(re.sub(r"\(\d+\)$", "", q).replace(",", "."))
                    continue
                except CrystalError:
                    if nums:
                        break
            m = re.match(r"[A-Z][a-z]?", q)
            if m and is_element(m.group(0)):
                el = m.group(0)
            elif m and is_element(m.group(0)[0]):
                el = m.group(0)[0]
        if el and len(nums) >= 3:
            out.append((el, *nums[:3]))
    return out


# ------------------------------------------------------------------------------------------------ building
@dataclass
class Site:
    element: str
    x: float
    y: float
    z: float

    @property
    def frac(self) -> np.ndarray:
        return np.array([self.x, self.y, self.z], float)


@dataclass
class Crystal:
    atoms: object                                                     # ASE Atoms: the cell that was asked for, repeated
    unit: object                                                      # the same cell, not repeated
    setting: Setting
    cellpar: list[float]                                              # of the conventional cell
    multiplicity: list[int]                                           # of every site, in the conventional cell
    moved: list[tuple[int, float]] = field(default_factory=list)      # (site, Å): put onto its special position
    contacts: list[tuple[str, str, float]] = field(default_factory=list)
    n_conventional: int = 0
    other_origin: tuple[str, int] | None = None                       # (choice, atoms) when the other origin gives fewer atoms


def _snap_and_copy(p, rot, tr, cell) -> tuple[np.ndarray, float]:
    """All copies of the fractional position p in one cell, after moving p onto the special position it nearly sits on."""
    def dist(d):
        return np.linalg.norm((d - np.round(d)) @ cell, axis=-1)
    p = p - np.floor(p)
    start = p
    for _ in range(3):                                # moving onto one symmetry element can reveal the next
        im = rot @ p + tr
        near = dist(im - p) < SNAP
        q = p + np.mean([(d - np.round(d)) for d in im[near] - p], axis=0)
        done = float(dist(q - p)) < 1e-9
        p = q
        if done:
            break
    im = rot @ p + tr
    im = im - np.floor(im + 1e-9)
    keep: list[np.ndarray] = []
    for q in im:
        if not keep or dist(np.array(keep) - q).min() > SNAP / 2:
            keep.append(q)
    return np.array(keep), float(dist(p - start))


PRIMITIVE = {                                                          # rows: primitive vectors in the conventional ones
    "A": [[1, 0, 0], [0, .5, -.5], [0, .5, .5]], "B": [[.5, 0, -.5], [0, 1, 0], [.5, 0, .5]], "C": [[.5, .5, 0], [-.5, .5, 0], [0, 0, 1]],
    "I": [[-.5, .5, .5], [.5, -.5, .5], [.5, .5, -.5]], "F": [[0, .5, .5], [.5, 0, .5], [.5, .5, 0]],
    "R": [[2 / 3, 1 / 3, 1 / 3], [-1 / 3, 1 / 3, 1 / 3], [-1 / 3, -2 / 3, 1 / 3]]}


def primitive(atoms, centring: str):
    """The primitive cell that the centring letter gives (P cells are returned as they are)."""
    m = PRIMITIVE.get(centring)
    if m is None:
        return atoms.copy()
    from ase import Atoms
    cell = np.array(m) @ atoms.cell.array
    f = np.linalg.solve(cell.T, atoms.positions.T).T
    f -= np.floor(f + 1e-6)
    pos, sym, keep = f, atoms.get_chemical_symbols(), []
    for i in range(len(f)):
        d = pos[keep] - pos[i] if keep else np.zeros((0, 3))
        if not any(sym[k] == sym[i] and np.linalg.norm((v - np.round(v)) @ cell) < SNAP / 2 for k, v in zip(keep, d)):
            keep.append(i)
    return Atoms([sym[i] for i in keep], cell=cell, scaled_positions=f[keep], pbc=True)


def close_contacts(atoms, limit: int = 4) -> list[tuple[str, str, float]]:
    """Closest pairs under 0.6 × the sum of the covalent radii (the same limit as the 3D editor), one line per element pair."""
    from ase.data import covalent_radii
    from ase.neighborlist import neighbor_list
    r = covalent_radii[atoms.numbers]
    i, j, d = neighbor_list("ijd", atoms, max(CONTACT_MIN, 2 * CONTACT_FACTOR * float(r.max())))
    bad = d < np.maximum(CONTACT_MIN, CONTACT_FACTOR * (r[i] + r[j]))
    best: dict = {}
    s = atoms.get_chemical_symbols()
    for a, b, x in zip(i[bad], j[bad], d[bad]):
        k = tuple(sorted((s[a], s[b])))
        best[k] = min(best.get(k, 99.0), float(x))
    return [(a, b, x) for (a, b), x in sorted(best.items(), key=lambda q: q[1])[:limit]]


def _orbit_count(sites, s: Setting, cell) -> int:
    rot, tr = operations(s.hall)
    return sum(len(_snap_and_copy(x.frac, rot, tr, cell)[0]) for x in sites)


def build(s: Setting, values: dict, sites: list[Site], cell_kind: str = "conventional", repeat=(1, 1, 1)) -> Crystal:
    """The crystal. ``values``: the free lattice parameters; ``cell_kind``: 'conventional' or 'primitive'; ``repeat``: supercell
    of the chosen cell. Raises CrystalError for input that gives no crystal."""
    from ase import Atoms
    from ase.geometry import cellpar_to_cell
    if not sites:
        raise CrystalError("cb_e_no_atoms")
    par = cell_parameters(s, values)
    cell = cellpar_to_cell(par)
    rot, tr = operations(s.hall)
    sym, pos, mult, moved, groups = [], [], [], [], []
    for k, x in enumerate(sites):
        if not is_element(x.element):
            raise CrystalError("cb_e_element", e=x.element or "–", n=k + 1)
        f, shift = _snap_and_copy(x.frac, rot, tr, cell)
        for g, (old, name) in enumerate(groups):
            d = old - f[0]
            if np.linalg.norm((d - np.round(d)) @ cell, axis=1).min() < SAME:
                raise CrystalError("cb_e_same", a=f"{name}", i=g + 1, b=x.element, j=k + 1)
        groups.append((f, x.element))
        if shift > 1e-4:
            moved.append((k, shift))
        mult.append(len(f))
        sym += [x.element] * len(f)
        pos.append(f)
    rep = tuple(int(v) for v in repeat)
    if len(rep) != 3 or min(rep) < 1:
        raise CrystalError("cb_e_repeat")
    conv = Atoms(sym, cell=cell, scaled_positions=np.vstack(pos), pbc=True)
    a = primitive(conv, s.centring) if cell_kind == "primitive" else conv
    if len(a) * rep[0] * rep[1] * rep[2] > MAX_ATOMS:
        raise CrystalError("cb_e_many", n=len(a) * rep[0] * rep[1] * rep[2], m=MAX_ATOMS)
    contacts = close_contacts(a)
    unit = a
    if rep != (1, 1, 1):
        a = a.repeat(rep)
    a.info = {}
    out = Crystal(a, unit, s, par, mult, moved, contacts, len(conv))
    if s.choice in ("1", "2"):
        twin = next((x for x in settings() if x.number == s.number and x != s and x.choice in ("1", "2")), None)
        if twin is not None:
            n = _orbit_count(sites, twin, cell)
            if n < len(conv):
                out.other_origin = (twin.choice, n)
    return out


def found_group(atoms, symprec: float = 0.01) -> tuple[str, int]:
    """(symbol, number) that spglib finds in the atoms themselves."""
    d = _spglib().get_symmetry_dataset((atoms.cell.array, atoms.get_scaled_positions(), atoms.numbers), symprec=symprec)
    return (str(d.international), int(d.number)) if d is not None else ("?", 0)


def density(atoms) -> float:
    """g/cm³"""
    return float(atoms.get_masses().sum()) * 1.66053906660 / float(atoms.get_volume())


# ------------------------------------------------------------------------------------------------ published examples
@dataclass(frozen=True)
class Example:
    key: str
    group: int
    choice: str
    cell: dict
    sites: tuple
    source: str


EXAMPLES = (
    Example("anatase", 141, "1", {"a": 3.7845, "c": 9.5143}, (("Ti", "0", "0", "0"), ("O", "0", "0", "0.20806")),
            "Howard, Sabine, Dickson, Acta Cryst. B47 (1991) 462"),
    Example("rutile", 136, "", {"a": 4.5937, "c": 2.9587}, (("Ti", "0", "0", "0"), ("O", "0.30478", "0.30478", "0")),
            "Howard, Sabine, Dickson, Acta Cryst. B47 (1991) 462"),
    Example("srtio3", 221, "", {"a": 3.90528}, (("Sr", "1/2", "1/2", "1/2"), ("Ti", "0", "0", "0"), ("O", "1/2", "0", "0")),
            "Mitchell, Chakhmouradian, Woodward, Phys. Chem. Miner. 27 (2000) 583"),
    Example("catio3", 62, "cab", {"a": 5.4760, "b": 5.4840, "c": 7.7480},
            (("Ca", "0", "0.0128", "1/4"), ("Ti", "0", "1/2", "0"), ("O", "0.0493", "0.4949", "1/4"), ("O", "0.7220", "0.2807", "0.0254")),
            "Liu, Liebermann, Phys. Chem. Miner. 20 (1993) 171"),
    Example("nacl", 225, "", {"a": 5.6401}, (("Na", "0", "0", "0"), ("Cl", "1/2", "1/2", "1/2")),
            "Walker et al., Am. Mineral. 89 (2004) 204"),
    Example("zno", 186, "", {"a": 3.2494, "c": 5.2068}, (("Zn", "1/3", "2/3", "0"), ("O", "1/3", "2/3", "0.3821")),
            "Kihara, Donnay, Can. Mineral. 23 (1985) 647"),
    Example("al2o3", 167, "H", {"a": 4.7602, "c": 12.9933}, (("Al", "0", "0", "0.35216"), ("O", "0.30624", "0", "1/4")),
            "Lewis, Schwarzenbach, Flack, Acta Cryst. A38 (1982) 733"),
)


def example_setting(e: Example) -> Setting:
    return next(x for x in settings() if x.number == e.group and x.choice == e.choice)


# ------------------------------------------------------------------------------------------------ saving
def new_path(folder, stem: str) -> Path:
    """<stem>.cif, <stem>_2.cif, ...: a name no structure file of the folder has yet, with any extension (the Workbench
    lists structures by their name without it)."""
    folder = Path(folder)
    stem = re.sub(r"[^\w.+-]+", "_", stem.strip(), flags=re.UNICODE).strip("._") or "crystal"
    taken = {f.stem.lower() for f in folder.iterdir()} if folder.is_dir() else set()
    name, n = stem, 1
    while name.lower() in taken:
        n += 1
        name = f"{stem}_{n}"
    return folder / f"{name}.cif"


def save(c: Crystal, folder, stem: str) -> Path:
    from ase.io import write
    p = new_path(folder, stem)
    p.parent.mkdir(parents=True, exist_ok=True)
    write(str(p), c.atoms)
    return p
