"""What every analysis shares: results (sentences, plots, tables), settings, the registry, neighbour search."""
from __future__ import annotations

import contextvars
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

_LANG = contextvars.ContextVar("analysis_lang", default="en")


def set_lang(lang: str) -> None:
    _LANG.set("tr" if lang == "tr" else "en")


def L(tr: str, en: str) -> str:
    return tr if _LANG.get() == "tr" else en


class AnalysisError(ValueError):
    """The analysis does not apply to this structure; the message says why."""


class Cancelled(Exception):
    pass


@dataclass
class Plot:
    title: str
    xlabel: str
    ylabel: str
    series: list                       # (name, x, y) for lines and bars
    kind: str = "line"                 # line | bars | map
    marks: list = field(default_factory=list)      # vertical lines: (x, text)
    image: tuple | None = None         # map: (2D array, (x0, x1, y0, y1))


@dataclass
class Table:
    title: str
    columns: list
    rows: list


@dataclass
class Result:
    key: str
    lines: list = field(default_factory=list)
    plots: list = field(default_factory=list)
    tables: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    values: dict = field(default_factory=dict)     # the main numbers by name (JSON)
    files: dict = field(default_factory=dict)      # extra files: name -> text


@dataclass(frozen=True)
class Param:
    name: str
    tr: str
    en: str
    default: object
    hint_tr: str = ""
    hint_en: str = ""

    def label(self) -> str:
        return L(self.tr, self.en)

    def hint(self) -> str:
        return L(self.hint_tr, self.hint_en)


@dataclass(frozen=True)
class Analysis:
    key: str
    tr: str
    en: str
    about_tr: str
    about_en: str
    run: Callable                      # run(traj, params, tick) -> Result
    params: tuple = ()
    needs_frames: int = 1              # frames without which it makes no sense

    def title(self) -> str:
        return L(self.tr, self.en)

    def about(self) -> str:
        return L(self.about_tr, self.about_en)

    def defaults(self) -> dict:
        return {p.name: p.default for p in self.params}


REGISTRY: dict[str, Analysis] = {}


def analysis(key, tr, en, about_tr, about_en, params=(), needs_frames=1):
    def wrap(fn):
        REGISTRY[key] = Analysis(key, tr, en, about_tr, about_en, fn, tuple(params), needs_frames)
        return fn
    return wrap


# ------------------------------------------------------------------------------------------------ settings
def number(params: dict, name: str, lo: float, hi: float) -> float:
    raw = str(params.get(name, "")).strip().replace(",", ".")
    try:
        v = float(raw)
    except ValueError:
        raise AnalysisError(L(f"Ayar sayı değil: {name} = {raw!r}", f"Setting is not a number: {name} = {raw!r}")) from None
    if not lo <= v <= hi:
        raise AnalysisError(L(f"{name} {lo:g} ile {hi:g} arasında olmalı.", f"{name} must be between {lo:g} and {hi:g}."))
    return v


def elements(text, symbols) -> list[str]:
    """'O, H' -> ['O', 'H']; only elements that are in the structure. '' or 'auto' -> []."""
    s = str(text or "").strip()
    if not s or s.lower() in ("auto", "hepsi", "all"):
        return []
    want = [w.strip().capitalize() for w in s.replace(";", ",").replace(" ", ",").split(",") if w.strip()]
    missing = [w for w in want if w not in set(symbols)]
    if missing:
        raise AnalysisError(L(f"Yapıda bu element yok: {', '.join(missing)}", f"Not in the structure: {', '.join(missing)}"))
    return want


def pairs(text, symbols) -> list[tuple[str, str]]:
    """'Ti-O, O-H' -> [('Ti', 'O'), ('O', 'H')]; '' -> []."""
    out = []
    for w in str(text or "").replace(";", ",").split(","):
        if not w.strip() or w.strip().lower() == "auto":
            continue
        ab = [q.strip().capitalize() for q in w.split("-")]
        if len(ab) != 2:
            raise AnalysisError(L(f"Çift böyle yazılır: Ti-O (yazılan: {w.strip()})", f"Write a pair like Ti-O (got: {w.strip()})"))
        elements(",".join(ab), symbols)
        out.append((ab[0], ab[1]))
    return out


# ------------------------------------------------------------------------------------------------ geometry
def heights(cell: np.ndarray) -> np.ndarray:
    """Distances between opposite faces of the cell."""
    v = abs(np.linalg.det(cell))
    return np.array([v / np.linalg.norm(np.cross(cell[(i + 1) % 3], cell[(i + 2) % 3])) for i in range(3)])


def mic(d: np.ndarray, cell: np.ndarray, pbc) -> np.ndarray:
    """Shortest periodic image, exact for distances below half the smallest cell height."""
    if not np.any(pbc):
        return d
    f = d @ np.linalg.inv(cell)
    f -= np.round(f) * np.asarray(pbc, float)
    return f @ cell


def neighbours(atoms, cutoff, half: bool = False):
    """(i, j, distance, vector from i to j) of all pairs within the cutoff, periodic images included. cutoff: a number or a
    dictionary {(symbol, symbol): distance}."""
    from ase.neighborlist import neighbor_list
    if isinstance(cutoff, dict):
        cutoff = {k: v for k, v in cutoff.items() if v > 0}
        if not cutoff:
            z = np.zeros(0, int)
            return z, z, np.zeros(0), np.zeros((0, 3))
    i, j, d, v = neighbor_list("ijdD", atoms, cutoff)
    if half:
        k = (i < j) | ((i == j) & ((v @ np.array([1.0, 1e-3, 1e-6])) > 0))
        return i[k], j[k], d[k], v[k]
    return i, j, d, v


def bond_cutoffs(symbols, factor: float = 1.2) -> dict:
    """Bond lengths up to factor x the sum of covalent radii. Two metal atoms count as bonded only when there is no non-metal in the
    structure; hydrogen bonds to itself only as H2."""
    from ase.data import atomic_numbers, covalent_radii
    s = sorted(set(symbols))
    only_metals = all(q in METALS for q in s)
    out = {}
    for a in s:
        for b in s:
            if a > b:
                continue
            if a in METALS and b in METALS and not only_metals:
                continue
            r = factor * (covalent_radii[atomic_numbers[a]] + covalent_radii[atomic_numbers[b]])
            out[(a, b)] = min(r, 0.9) if a == b == "H" else r
    return out


METALS = set("Li Be Na Mg Al K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi "
             "Po Fr Ra Ac Th Pa U Np Pu Am Cm".split())


def block_error(values, blocks: int = 5) -> float:
    """Standard error of a mean from block averages (frames of a run are not independent)."""
    v = np.asarray(values, float)
    if len(v) < 2 * blocks:
        return float("nan")
    m = np.array([b.mean() for b in np.array_split(v, blocks)])
    return float(m.std(ddof=1) / np.sqrt(blocks))


def pm(mean: float, err: float, unit: str = "", digits: int = 3) -> str:
    u = f" {unit}" if unit else ""
    return f"{mean:.{digits}g}{u}" if not np.isfinite(err) else f"{mean:.{digits + 1}g} ± {err:.2g}{u}"
