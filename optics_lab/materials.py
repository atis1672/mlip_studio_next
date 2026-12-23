"""Optical data of materials: refractive index with its source and range, electro-optic, magneto-optic and laser constants.

A wavelength outside the measured range is refused (OutOfRange) instead of extrapolated. Own data: load_table reads a text or
CSV file with wavelength (or photon energy) and n, k, or the dielectric function."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

from optics_lab.constants import C, HC_EV_UM


class OutOfRange(ValueError):
    def __init__(self, name, lam, lo, hi):
        super().__init__(f"{name}: {lam:.4g} um is outside of {lo:g} ... {hi:g} um")
        self.name, self.lam, self.lo, self.hi = name, lam, lo, hi


def _sell(b, c):                                   # n^2 = 1 + sum B L^2 / (L^2 - C)
    return lambda x: 1 + sum(p * x / (x - q) for p, q in zip(b, c))


def _pole(a, b, c, d=0.0, e=None):                 # n^2 = A + B/(L^2 - C) - D L^2, or + D/(L^2 - E)
    return (lambda x: a + b / (x - c) - d * x) if e is None else (lambda x: a + b / (x - c) + d / (x - e))


def _mix(a, b, c, d, e):                           # n^2 = A + B L^2/(L^2 - C) + D/(L^2 - E)
    return lambda x: a + b * x / (x - c) + d / (x - e)


@dataclass(frozen=True)
class Material:
    name: tuple                                    # Turkish, English
    lo: float                                      # range of the index formula, micrometres
    hi: float
    n2: tuple                                      # squares of the principal indices: (n,), (no, ne) or (nx, ny, nz); functions of L^2
    source: str
    more: dict = field(default_factory=dict)


MATERIALS = {
    "BK7": Material(("BK7 cam", "BK7 glass"), 0.31, 2.5, (_sell((1.03961212, 0.231792344, 1.01046945), (0.00600069867, 0.0200179144, 103.560653)),), "Schott"),
    "SiO2": Material(("SiO₂ (kuvars cam)", "SiO₂ (fused silica)"), 0.21, 3.71, (_sell((0.6961663, 0.4079426, 0.8974794), (0.0684043 ** 2, 0.1162414 ** 2, 9.896161 ** 2)),),
                     "I.H. Malitson, J. Opt. Soc. Am. 55, 1205 (1965)"),
    "MgF2": Material(("MgF₂", "MgF₂"), 0.2, 7.0, (_sell((0.48755108, 0.39875031, 2.3120353), (0.001882178, 0.008951888, 566.13559)),), "M.J. Dodge, Appl. Opt. 23, 1980 (1984), ordinary ray"),
    "Al2O3": Material(("Safir (Al₂O₃)", "Sapphire (Al₂O₃)"), 0.2, 5.0, (_sell((1.4313493, 0.65054713, 5.3414021), (0.0052799261, 0.0142382647, 325.017834)),
                                                                       _sell((1.5039759, 0.55069141, 6.5927379), (0.00548041129, 0.0147994281, 402.89514))), "I.H. Malitson, M.J. Dodge (1972)"),
    "TiO2": Material(("TiO₂ (rutil, olağan ışın)", "TiO₂ (rutile, ordinary ray)"), 0.43, 1.53, (_pole(5.913, 0.2441, 0.0803),), "J.R. DeVore, J. Opt. Soc. Am. 41, 416 (1951)"),
    "BBO": Material(("BBO (β-BaB₂O₄)", "BBO (β-BaB₂O₄)"), 0.204, 1.1, (_pole(2.7359, 0.01878, 0.01822, 0.01354), _pole(2.3753, 0.01224, 0.01667, 0.01516)),
                    "K. Kato, IEEE J. Quantum Electron. 22, 1013 (1986)", {"deff": 2.0}),
    "KTP": Material(("KTP (KTiOPO₄)", "KTP (KTiOPO₄)"), 0.43, 3.54, (_pole(3.291, 0.0414, 0.03978, 9.35522, 31.45571), _pole(3.45018, 0.04341, 0.04597, 16.98825, 39.43799),
                                                                     _pole(4.59423, 0.06206, 0.04763, 110.80672, 86.12171)), "K. Kato, E. Takaoka, Appl. Opt. 41, 5040 (2002)", {"deff": 3.4}),
    "LiNbO3": Material(("LiNbO₃ (konguran)", "LiNbO₃ (congruent)"), 0.4, 5.0, (_sell((2.6734, 1.2290, 12.614), (0.01764, 0.05914, 474.6)), _sell((2.9804, 0.5981, 8.9543), (0.02047, 0.0666, 416.08))),
                       "D.E. Zelmon et al., J. Opt. Soc. Am. B 14, 3319 (1997), 21 C", {"deff": 4.7, "r13": 9.6e-12, "r22": 6.8e-12, "r33": 30.9e-12}),
    "KDP": Material(("KDP (KH₂PO₄)", "KDP (KH₂PO₄)"), 0.214, 1.53, (_mix(2.259276, 13.00522, 400.0, 0.01008956, 0.012942625), _mix(2.132668, 3.2279924, 400.0, 0.008637494, 0.012281043)),
                    "F. Zernike, J. Opt. Soc. Am. 54, 1215 (1964)", {"deff": 0.28, "r63": 10.24e-12}),
    "KD*P": Material(("KD*P (KD₂PO₄)", "KD*P (KD₂PO₄)"), 0.4, 1.07, (_mix(2.2409, 2.2470, 126.9205, 0.0097, 0.0156), _mix(2.1260, 0.7844, 123.4032, 0.0086, 0.0120)),
                     "K.W. Kirby, L.G. DeShazer, J. Opt. Soc. Am. B 4, 1072 (1987)", {"deff": 0.24, "r63": 25e-12}),
}
CRYSTALS = ("BBO", "KTP", "LiNbO3", "KDP", "KD*P")

# n, k of evaporated films: P.B. Johnson, R.W. Christy, Phys. Rev. B 6, 4370 (1972); photon energy in eV
_EV = (0.64, 0.77, 0.89, 1.02, 1.14, 1.26, 1.39, 1.51, 1.64, 1.76, 1.88, 2.01, 2.14, 2.26, 2.38, 2.50, 2.63, 2.75, 2.88, 3.00, 3.12, 3.25, 3.37, 3.50)
_METALS = {
    "Ag": ((0.24, 0.15, 0.13, 0.09, 0.04, 0.04, 0.04, 0.04, 0.03, 0.04, 0.05, 0.06, 0.05, 0.06, 0.05, 0.05, 0.05, 0.04, 0.04, 0.05, 0.05, 0.05, 0.07, 0.10),
           (14.08, 11.85, 10.10, 8.828, 7.795, 6.992, 6.312, 5.727, 5.242, 4.838, 4.483, 4.152, 3.858, 3.586, 3.324, 3.093, 2.869, 2.657, 2.462, 2.275, 2.070, 1.864, 1.657, 1.419)),
    "Au": ((0.92, 0.56, 0.43, 0.35, 0.27, 0.22, 0.17, 0.16, 0.14, 0.13, 0.14, 0.21, 0.29, 0.43, 0.62, 1.04, 1.31, 1.38, 1.45, 1.46, 1.47, 1.46, 1.48, 1.50),
           (13.78, 11.21, 9.519, 8.145, 7.150, 6.350, 5.663, 5.083, 4.542, 4.103, 3.697, 3.272, 2.863, 2.455, 2.081, 1.833, 1.849, 1.914, 1.948, 1.958, 1.952, 1.933, 1.895, 1.866)),
}


@dataclass(frozen=True)
class Table:
    """Measured or calculated n + i k on a grid of wavelengths (micrometres, rising)."""
    name: str
    lam: np.ndarray
    n: np.ndarray
    source: str = ""

    def __call__(self, lam):
        x = np.asarray(lam, float)
        if x.size and (x.min() < self.lam[0] * (1 - 1e-9) or x.max() > self.lam[-1] * (1 + 1e-9)):
            raise OutOfRange(self.name, float(x.min() if x.min() < self.lam[0] else x.max()), self.lam[0], self.lam[-1])
        return np.interp(x, self.lam, self.n.real) + 1j * np.interp(x, self.lam, self.n.imag)


TABLES: dict[str, Table] = {k: Table(k, HC_EV_UM / np.array(_EV[::-1]), np.array(n[::-1]) + 1j * np.array(q[::-1]), "P.B. Johnson, R.W. Christy (1972)") for k, (n, q) in _METALS.items()}


def index(key: str, lam_um, axis: int = 0):
    """Refractive index of a material of the list along one principal axis."""
    m = MATERIALS[key]
    x = np.asarray(lam_um, float)
    if x.size and (x.min() < m.lo * (1 - 1e-9) or x.max() > m.hi * (1 + 1e-9)):
        raise OutOfRange(key, float(x.min() if x.min() < m.lo else x.max()), m.lo, m.hi)
    return np.sqrt(m.n2[min(axis, len(m.n2) - 1)](x * x))


def principal(key: str, lam_um) -> np.ndarray:
    """(nx, ny, nz); a uniaxial crystal has nx = ny = no, nz = ne."""
    k = len(MATERIALS[key].n2)
    ax = (0, 0, 0) if k == 1 else (0, 0, 1) if k == 2 else (0, 1, 2)
    return np.array([index(key, lam_um, a) for a in ax])


def group_index(key: str, lam_um: float, axis: int = 0) -> float:
    m, h = MATERIALS[key], 1e-4 * lam_um
    f = lambda x: np.sqrt(m.n2[axis](x * x))  # noqa: E731
    index(key, lam_um, axis)
    return float(f(lam_um) - lam_um * (f(lam_um + h) - f(lam_um - h)) / (2 * h))


def gvd(key: str, lam_um: float, axis: int = 0) -> float:
    """Group velocity dispersion k'' = L^3/(2 pi c^2) n'', in fs^2/mm."""
    m, h = MATERIALS[key], 2e-3 * lam_um
    index(key, lam_um, axis)
    f = lambda x: np.sqrt(m.n2[axis](x * x))  # noqa: E731
    d2 = (-f(lam_um + 2 * h) + 16 * f(lam_um + h) - 30 * f(lam_um) + 16 * f(lam_um - h) - f(lam_um - 2 * h)) / (12 * h * h)
    return float((lam_um * 1e-6) ** 3 / (2 * np.pi * C ** 2) * d2 * 1e12 * 1e30 * 1e-3)


def verdet_tgg(lam_um: float) -> float:
    """Verdet constant of TGG, rad/(T m): one-resonance curve through the values -134 at 632.8 nm and -40 at 1064 nm."""
    a, b = 0.6328 ** 2, 1.064 ** 2
    x0 = (134 * a - 40 * b) / 94
    if not 0.5 <= lam_um <= 1.1:
        raise OutOfRange("TGG", lam_um, 0.5, 1.1)
    return -134 * (a - x0) / (lam_um ** 2 - x0)


def complex_index(token: str, lam_um) -> np.ndarray:
    """Index of a layer given as a material key, the name of a loaded table, or a number such as 2.1 or 2.1+0.01i."""
    lam = np.asarray(lam_um, float)
    s = token.strip()
    if s in TABLES:
        return TABLES[s](lam)
    key = next((k for k in MATERIALS if k.lower() == s.lower()), None) or next((k for k in TABLES if k.lower() == s.lower()), None)
    if key in TABLES:
        return TABLES[key](lam)
    if key:
        return index(key, lam) + 0j
    if s.lower() in ("air", "hava", "vacuum", "boşluk", "bosluk"):
        return np.ones_like(lam) + 0j
    try:
        v = complex(s.replace(",", ".").replace(" ", "").replace("i", "j"))
    except ValueError:
        raise KeyError(token) from None
    if v.real <= 0 or v.imag < 0:
        raise ValueError(f"{token}: n > 0, k >= 0")
    return np.full(lam.shape, v)


def parse_table(text: str, name: str, source: str = "") -> Table:
    """n, k from text columns. The heading names them: wavelength in nm or um, or energy in eV; n and k, or eps1 and eps2.
    Without a heading: wavelength (nm when above 30, else um), n, k."""
    rows, head = [], ""
    for line in text.replace("\ufeff", "").splitlines():
        s = line.strip().strip('"')
        if not s:
            continue
        if ";" in s or "\t" in s:
            parts = [p.strip().strip('"').replace(",", ".") for p in re.split(r"[;\t]", s)]
        elif s.count(",") and not re.search(r"\d,\d+\s+-?\d", s):
            parts = [p.strip().strip('"') for p in s.split(",")]
        else:
            parts = s.replace(",", ".").split()
        try:
            rows.append([float(p) for p in parts if p != ""][:3])
        except ValueError:
            if not rows:
                head += " " + s.lower()
    rows = [r for r in rows if len(r) >= 2]
    if len(rows) < 2:
        raise ValueError("no columns of numbers found")
    a = np.array([r + [0.0] * (3 - len(r)) for r in rows])
    x, n = a[:, 0], a[:, 1] + 1j * a[:, 2]
    if re.search(r"eps|ε|dielectric|dielektrik", head):
        n = np.sqrt(n)
    if re.search(r"\bev\b|energy|enerji|\(ev\)", head):
        keep = x > 0
        x, n = HC_EV_UM / x[keep], n[keep]
    elif re.search(r"\bnm\b|\(nm\)|nano", head) or not re.search(r"µm|μm|\bum\b|micro|mikro", head) and x.max() > 30:
        x = x / 1000
    o = np.argsort(x)
    x, n = x[o], n[o]
    keep = np.concatenate([[True], np.diff(x) > 0]) & np.isfinite(x) & np.isfinite(n)
    x, n = x[keep], np.where(n.imag < 0, n.conj(), n)[keep]
    if len(x) < 2 or n.real.min() < 0 or x[0] <= 0:
        raise ValueError("wavelengths and n must be positive")
    return Table(name, x, n, source)


def load_table(path, name: str | None = None) -> Table:
    from pathlib import Path
    p = Path(path)
    raw = p.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1254", errors="replace")
    name = name or re.sub(r"[^\w\-]+", "_", p.stem) or "data"
    if name in MATERIALS or name in _METALS or re.fullmatch(r"[\d.+\-ij]+", name):
        name += "_file"
    t = parse_table(text, name, str(p))
    TABLES[name] = t
    return t


# laser media at room temperature: wavelength (um), emission cross section (m2), lifetime (s), pump wavelength (um), levels, linewidth (Hz)
# National Academies, Laser Sources (2014), table C-3; ruby: W. Koechner, Solid-State Laser Engineering
LASERS = {
    "Nd:YAG": dict(lam=1.064, sigma=2.8e-23, tau=240e-6, pump=0.808, levels=4, width=1.6e11, density=1.38e26),
    "Nd:YVO4": dict(lam=1.064, sigma=1.1e-22, tau=90e-6, pump=0.808, levels=4, width=2.6e11, density=1.26e26),
    "Ti:Al2O3": dict(lam=0.800, sigma=3.0e-23, tau=3.2e-6, pump=0.532, levels=4, width=1.0e14, density=4.5e25),
    "Ruby": dict(lam=0.6943, sigma=2.5e-24, tau=3.0e-3, pump=0.550, levels=3, width=3.3e11, density=1.58e25),
}


def rgb(lam_um: float) -> tuple:
    """A colour for a wavelength (ultraviolet is drawn violet, infrared dark red)."""
    x = float(np.clip(lam_um * 1000, 400, 690))
    pts = ((400, (150, 60, 255)), (440, (70, 60, 255)), (490, (0, 220, 255)), (510, (0, 255, 90)), (580, (255, 240, 0)), (645, (255, 40, 0)), (690, (225, 0, 30)))
    for (a, ca), (b, cb) in zip(pts, pts[1:]):
        if a <= x <= b:
            u = (x - a) / (b - a)
            return tuple(int(p + (q - p) * u) for p, q in zip(ca, cb))
    return pts[-1][1]
