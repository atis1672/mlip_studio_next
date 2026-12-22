"""Nuclear physics: the measured nuclides, decay chains, reaction energies, fusion, fission, Rutherford scattering, shell model.

Masses, half-lives, spins and decay branches are the evaluated values of NUBASE2020 (nubase.py), with newer measurements in NEWER.
Models and where they come from: liquid drop (Bethe-Weizsacker, fitted here to the measured masses), Royer's alpha formula,
Bosch & Hale (1992) fusion reactivities, Bohr-Mottelson Woods-Saxon potential, Viola fission energies, Keepin delayed neutrons.
Fission is shown for one nucleus at a time and reactor kinetics for a given reactivity; critical masses are not calculated."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np

SYMBOLS = ("n H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba "
           "La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf Db Sg Bh Hs Mt Ds Rg Cn "
           "Nh Fl Mc Lv Ts Og").split()
ZOF = {s: z for z, s in enumerate(SYMBOLS)}
MAGIC = (2, 8, 20, 28, 50, 82, 126)
YEAR = 365.25 * 86400
UNIT = {"ys": 1e-24, "zs": 1e-21, "as": 1e-18, "fs": 1e-15, "ps": 1e-12, "ns": 1e-9, "us": 1e-6, "ms": 1e-3, "s": 1.0, "m": 60.0, "h": 3600.0, "d": 86400.0, "y": YEAR,
        "ky": 1e3 * YEAR, "My": 1e6 * YEAR, "Gy": 1e9 * YEAR, "Ty": 1e12 * YEAR, "Py": 1e15 * YEAR, "Ey": 1e18 * YEAR, "Zy": 1e21 * YEAR, "Yy": 1e24 * YEAR}
E2 = 1.43996448            # e^2/(4 pi eps0), MeV fm
HBARC = 197.3269804
AMU = 931.49410242
M_N, M_H, M_ALPHA = 8.0713181, 7.28897106, 2.42491587      # mass excesses, MeV
# measured after NUBASE2020: (A, Z): (half-life in s, reference)
NEWER = {(104, 52): (7.2e-9, "I. Cox et al., Nature 654, 52 (2026)")}
# new isotopes of 2026. NUBASE2020 lists some as estimates; for six (Gd-136, Tb-138, Ho-143, Tm-144, Hf-153, Cs-152) it names an
# earlier year from reports that this list does not count: FRIB's "List of New Isotope Discoveries", read on 22 December 2026
FOUND_2026 = tuple((int(a), z) for z, s in {
    24: "72", 25: "74 75", 26: "77", 27: "79 80", 29: "85", 31: "90",                                        # RIKEN, March
    97: "235", 95: "231",                                                                                      # Lanzhou, March
    63: "132 133", 64: "133 134 136 173", 65: "136 137 138 175", 66: "138", 67: "143 179", 68: "142 181 182",   # RIKEN, January - June
    69: "144 184 185 186", 70: "147 148 188 189", 71: "191", 72: "152 153 193 194", 73: "154 195 196", 74: "198 199", 75: "200 201",
    55: "152", 56: "155 113", 57: "158", 58: "159 160 118 117", 59: "120", 60: "122"}.items() for a in s.split())     # RIKEN, January - September
# what a decay mode does: (change of Z, change of A)
STEP = {"B-": (1, 0), "B+": (-1, 0), "EC": (-1, 0), "e+": (-1, 0), "EC+B+": (-1, 0), "A": (-2, -4), "p": (-1, -1), "2p": (-2, -2), "n": (0, -1), "2n": (0, -2), "3n": (0, -3), "4n": (0, -4),
        "2B-": (2, 0), "2B+": (-2, 0), "2EC": (-2, 0), "B-n": (1, -1), "B-2n": (1, -2), "B-3n": (1, -3), "B-A": (-1, -4), "B+p": (-2, -1), "B+2p": (-3, -2), "B+A": (-3, -4), "IT": (0, 0),
        "14C": (-6, -14), "24Ne": (-10, -24), "28Mg": (-12, -28), "20O": (-8, -20), "23F": (-9, -23)}


@dataclass(frozen=True)
class Nuclide:
    a: int
    z: int
    iso: str
    excess: float | None       # mass excess, MeV
    err: float | None
    measured: bool             # mass from an experiment, not from systematics
    exc: float                 # excitation energy, MeV (isomers)
    half: float                # s; inf = stable, nan = unknown, 0 = does not hold together
    half_text: str
    spin: str
    year: str
    modes: tuple               # ((name, percent), ...)
    abundance: float           # percent on Earth

    @property
    def n(self):
        return self.a - self.z

    @property
    def name(self):
        if self.z == 0 and self.a == 1:
            return "n"
        return f"{SYMBOLS[self.z] if self.z < len(SYMBOLS) else self.z}-{self.a}{self.iso}"

    @property
    def binding(self):
        """Binding energy, MeV (from atomic masses)."""
        return None if self.excess is None else self.z * M_H + self.n * M_N - self.excess

    @property
    def main_mode(self):
        return "stable" if self.half == np.inf else self.modes[0][0] if self.modes else "?"


def _num(s):
    try:
        return float(re.sub(r"[#<>~*]", "", s))
    except ValueError:
        return None


def _modes(s):
    out, ab = [], 0.0
    for part in s.split(";"):
        m = re.match(r"\s*([A-Za-z0-9+\-]+)\s*([=~<>]=?|\?)?\s*([0-9.eE+\-]*)", part)
        if not m:
            continue
        k, rel, v = m.groups()
        if k == "IS":
            ab = float(v or 0)
        elif k in STEP or k == "SF" or k.endswith("SF"):
            known = rel in ("=", "~", ">") and v
            try:
                out.append((k, float(v) if known else 0.0))
            except ValueError:
                out.append((k, 0.0))
    if out and not any(p for _k, p in out):
        out[0] = (out[0][0], 100.0)                       # only a guess in the table: the first one is taken
    return tuple(out), ab


@lru_cache(maxsize=1)
def table() -> dict:
    """All nuclides: {(A, Z, isomer letter): Nuclide}."""
    from particle_lab.nubase import DATA
    out = {}
    for line in DATA.strip().splitlines():
        a, z, iso, me, dm, ex, half, spin, year, br = line.split("|")
        a, z = int(a), int(z)
        if "non-exist" in ex:
            continue
        w = half.split()
        t = np.inf if half.startswith("stbl") else 0.0 if half.startswith("p-unst") else np.nan
        if w and w[0] not in ("stbl", "p-unst") and _num(w[0]) is not None:
            u = w[1] if len(w) > 1 else re.sub(r"[^a-zA-Z]", "", w[0])
            try:
                t = _num(re.sub(r"[a-zA-Z]+$", "", w[0])) * UNIT.get(u, 1.0)
            except (TypeError, ValueError):
                t = np.nan
        modes, ab = _modes(br)
        if (a, z) in NEWER and not iso:
            t = NEWER[(a, z)][0]
            half = "7.2 ns (2026)"
        out[(a, z, iso)] = Nuclide(a, z, iso, None if not me else _num(me) / 1000, None if not dm else _num(dm) / 1000, bool(me) and "#" not in me, (_num(ex) or 0) / 1000 if ex else 0.0, t, half,
                                   spin, year, modes, ab)
    return out


def get(a, z, iso="") -> Nuclide | None:
    return table().get((a, z, iso))


def find(text: str) -> Nuclide | None:
    """'U-238', '238U', 'Tc-99m', 'alpha', 'd', 'n' -> Nuclide."""
    s = str(text).strip()
    light = {"n": (1, 0), "p": (1, 1), "d": (2, 1), "t": (3, 1), "a": (4, 2), "α": (4, 2), "alpha": (4, 2), "alfa": (4, 2), "he3": (3, 2), "h3": (3, 1)}
    if s.lower() in light:
        return get(*light[s.lower()])
    m = re.fullmatch(r"([A-Za-z]{1,2})[\s\-]*(\d{1,3})([mn]?)", s) or None
    if m:
        el, a, iso = m.groups()
    else:
        m = re.fullmatch(r"(\d{1,3})([mn]?)[\s\-]*([A-Za-z]{1,2})", s)
        if not m:
            return None
        a, iso, el = m.groups()
    z = ZOF.get(el.capitalize())
    return None if z is None else get(int(a), z, iso)


# ------------------------------------------------------------------------------------------------ energies
def separation(nuc: Nuclide, da: int, dz: int, eject: float) -> float | None:
    """Energy to remove a particle (MeV): S_n is (1, 0, M_N), S_p (1, 1, M_H), S_2n (2, 0, 2 M_N)."""
    d = get(nuc.a - da, nuc.z - dz)
    return None if d is None or d.excess is None or nuc.excess is None else d.excess + eject - nuc.excess


def q_decay(nuc: Nuclide, mode: str) -> float | None:
    """Energy released (MeV)."""
    if mode not in STEP:
        return None
    dz, da = STEP[mode]
    if mode == "IT":
        return nuc.exc
    d = get(nuc.a + da, nuc.z + dz)
    if d is None or d.excess is None or nuc.excess is None:
        return None
    out = {"A": M_ALPHA, "p": M_H, "2p": 2 * M_H, "n": M_N, "2n": 2 * M_N, "3n": 3 * M_N, "4n": 4 * M_N, "B-n": M_N, "B-2n": 2 * M_N, "B-3n": 3 * M_N, "B-A": M_ALPHA, "B+p": M_H, "B+2p": 2 * M_H,
           "B+A": M_ALPHA}.get(mode, 0.0)
    if mode[0].isdigit() and mode[-1].isalpha() and mode not in ("2p", "2n", "3n", "4n", "2EC"):
        c = find(mode)
        out = c.excess if c else 0.0
    return nuc.excess - d.excess - out


def daughters(nuc: Nuclide) -> list[tuple[str, float, Nuclide]]:
    """Decay branches: (mode, fraction, daughter). A branch such as B-n is part of the B- total in the tables."""
    m = dict(nuc.modes)
    out = []
    for k, p in nuc.modes:
        if k not in STEP or p <= 0:
            continue
        if k in ("B-", "B+"):
            p -= sum(v for q, v in m.items() if q != k and q.startswith(k) and q in STEP)
        if k in ("EC", "e+") and "B+" in m:
            continue
        dz, da = STEP[k]
        d = get(nuc.a + da, nuc.z + dz)
        if d is not None and p > 0:
            out.append((k, p / 100.0, d))
    tot = sum(f for _k, f, _d in out)
    return [(k, f / tot if tot > 1 else f, d) for k, f, d in out]


@lru_cache(maxsize=1)
def liquid_drop() -> tuple:
    """Bethe-Weizsacker coefficients (volume, surface, Coulomb, asymmetry, pairing) in MeV fitted to the measured masses with
    A >= 16, and the root-mean-square deviation."""
    nu = [x for (a, _z, i), x in table().items() if not i and x.measured and a >= 16]
    a, z, b = (np.array(v, float) for v in zip(*[(x.a, x.z, x.binding) for x in nu]))
    m = _ld_matrix(a, z)
    c, *_ = np.linalg.lstsq(m, b, rcond=None)
    return tuple(float(v) for v in c), float(np.sqrt(np.mean((m @ c - b) ** 2)))


def _ld_matrix(a, z):
    a, z = np.asarray(a, float), np.asarray(z, float)
    n = a - z
    pair = np.where((z % 2 == 0) & (n % 2 == 0), 1.0, np.where((z % 2 == 1) & (n % 2 == 1), -1.0, 0.0))
    return np.stack([a, -a ** (2 / 3), -z * (z - 1) / a ** (1 / 3), -(n - z) ** 2 / a, pair / np.sqrt(a)], -1)


def drop_binding(a, z):
    return _ld_matrix(a, z) @ np.array(liquid_drop()[0])


def alpha_halflife(nuc: Nuclide) -> float | None:
    """Royer's formula for even-even alpha emitters (s): the Gamow tunnelling law with a fitted size term."""
    q = q_decay(nuc, "A")
    if q is None or q <= 0 or nuc.z % 2 or nuc.n % 2 or nuc.z < 52:
        return None
    return float(10 ** (-25.31 - 1.1629 * nuc.a ** (1 / 6) * np.sqrt(nuc.z) + 1.5864 * nuc.z / np.sqrt(q)))


def charge_radius(a):
    return 1.2 * np.asarray(a, float) ** (1 / 3)


# ------------------------------------------------------------------------------------------------ decay chains
@dataclass
class Chain:
    nuclides: list
    lam: np.ndarray            # decay constants, 1/s
    feed: np.ndarray           # feed[i, j]: fraction of decays of j that make i
    modes: dict                # (j, i): mode

    def amounts(self, t):
        """Atoms of each nuclide at times t for one starting atom of the first (Bateman's solution)."""
        n = len(self.lam)
        lam = self.lam.copy()
        for i in range(n):                                  # equal constants are told apart by a hair
            while np.any(np.abs(lam[:i] - lam[i]) < 1e-9 * max(lam[i], 1e-300)) and lam[i] > 0:
                lam[i] *= 1 + 1e-7
        c = np.eye(n)
        for j in range(n):
            for i in range(j + 1, n):
                s = float((self.feed[i, j:i] * lam[j:i] * c[j:i, j]).sum())
                d = lam[i] - lam[j]
                c[i, j] = s / d if d != 0 else 0.0
        w = np.zeros(n)                                     # c w = first unit vector
        w[0] = 1.0
        for i in range(1, n):
            w[i] = -float((c[i, :i] * w[:i]).sum())
        with np.errstate(under="ignore"):
            e = np.exp(-np.outer(np.atleast_1d(t), lam))
        return np.clip((e * w) @ c.T, 0, None)

    def activities(self, t):
        return self.amounts(t) * self.lam

    def sample(self, count: int, rng):
        """Histories of count atoms: (times, states): for each atom the nuclide indices it goes through and when it arrives."""
        hist = []
        for _ in range(count):
            i, t, h = 0, 0.0, [(0.0, 0)]
            while self.lam[i] > 0:
                t += rng.exponential(1 / self.lam[i])
                f = self.feed[:, i]
                u, k = rng.random(), int(np.searchsorted(np.cumsum(f), 0.0))
                k = int(np.searchsorted(np.cumsum(f), u))
                if k >= len(f):                             # a branch that is not followed (fission)
                    h.append((t, -1))
                    break
                i = k
                h.append((t, i))
            hist.append(h)
        return hist


def chain(start: Nuclide, limit: int = 60, smallest: float = 1e-6) -> Chain:
    """Everything the start nuclide decays to, in an order in which feeders come first."""
    seen, order, todo = {}, [], [(start, 1.0)]
    links = {}
    while todo and len(seen) < limit:
        nuc, w = todo.pop(0)
        k = (nuc.a, nuc.z, nuc.iso)
        if k in seen:
            continue
        seen[k] = nuc
        for mode, f, d in daughters(nuc) if np.isfinite(nuc.half) else []:
            if w * f < smallest:
                continue
            links.setdefault(k, []).append((mode, f, (d.a, d.z, d.iso)))
            todo.append((d, w * f))
    keys = set(seen)
    mark = {}

    def visit(k):
        if mark.get(k) or k not in keys:
            return
        mark[k] = 1
        for _m, _f, d in links.get(k, []):
            visit(d)
        order.append(k)
    visit((start.a, start.z, start.iso))
    order.reverse()
    pos = {k: i for i, k in enumerate(order)}
    n = len(order)
    lam = np.array([0.0 if not np.isfinite(seen[k].half) else np.log(2) / max(seen[k].half, 1e-24) for k in order])
    feed, modes = np.zeros((n, n)), {}
    for k in order:
        for m, f, d in links.get(k, []):
            if d in pos and pos[d] > pos[k]:
                feed[pos[d], pos[k]] += f
                modes[(pos[k], pos[d])] = m
    return Chain([seen[k] for k in order], lam, feed, modes)


# ------------------------------------------------------------------------------------------------ reactions
@dataclass
class Reaction:
    left: tuple                # projectile, target
    right: list                # products (light first)
    q: float                   # MeV
    threshold: float           # MeV, projectile energy in the laboratory
    barrier: float             # Coulomb barrier, MeV
    gamow: float               # Gamow energy E_G = 2 mu c^2 (pi alpha Z1 Z2)^2, MeV

    def text(self):
        return " + ".join(x.name for x in self.left) + " → " + " + ".join(x.name for x in self.right)

    def peak(self, t_kev):
        """Most effective energy (Gamow peak) at a temperature, keV."""
        return float((self.gamow * 1000 * t_kev ** 2 / 4) ** (1 / 3))


def reaction(text: str) -> Reaction:
    """'t(d,n)4He', '7Li(p,a)4He', 'd + t', 'He-3 + d -> He-4 + p'. Without products all nucleons fuse, or the best two-body
    split is taken. Raises ValueError with a readable reason."""
    s = text.replace("→", ">").replace("->", ">").replace("=", ">").strip()
    m = re.fullmatch(r"\s*([^\s(]+)\s*\(\s*([^,]+?)\s*,\s*([^)]+?)\s*\)\s*(\S*)\s*", s)
    if m:
        target, proj, out, rest = m.groups()
        left, right = [proj, target], [w for w in re.split(r"[+\s]+", out) if w]
        if rest:
            right.append(rest)
    else:
        l, _sep, r = s.partition(">")
        left = [w for w in re.split(r"\s*\+\s*", l.strip()) if w]
        right = [w for w in re.split(r"\s*\+\s*", r.strip()) if w]
    ln = [find(w) for w in left]
    if len(ln) != 2 or None in ln:
        raise ValueError(text)
    rn, gamma = [], False
    for w in right:
        if w.lower() in ("g", "γ", "gamma", "gama"):
            gamma = True
            continue
        x = find(re.sub(r"^\d(?=[npdta]$)", "", w))
        if x is None:
            raise ValueError(w)
        rn += [x] * (int(w[0]) if re.fullmatch(r"\d[npdta]", w) else 1)
    a, z = sum(x.a for x in ln) - sum(x.a for x in rn), sum(x.z for x in ln) - sum(x.z for x in rn)
    if a < 0 or z < 0 or (a == 0 and z != 0):
        raise ValueError(text)
    if a > 0 and (right or gamma):
        x = get(a, z)
        if x is None:
            raise ValueError(f"A={a} Z={z}")
        rn.append(x)
    elif a > 0:                                             # not said: the two-body split that frees most energy
        best = None
        for e in ("n", "p", "d", "t", "He-3", "a"):
            y = find(e)
            x = get(a - y.a, z - y.z)
            if x is None or x.excess is None or (x.a, x.z) in [(q.a, q.z) for q in ln]:
                continue
            en = -y.excess - x.excess
            if best is None or en > best[0]:
                best = (en, y, x)
        if best is None:
            x = get(a, z)
            if x is None:
                raise ValueError(text)
            rn = [x]
        else:
            rn = [best[1], best[2]]
    if any(x.excess is None for x in ln + rn):
        raise ValueError(text)
    q = sum(x.excess for x in ln) - sum(x.excess for x in rn)
    p, t = ln
    mp, mt = p.a * AMU + p.excess, t.a * AMU + t.excess
    thr = -q * (mp + mt + sum(x.a * AMU + x.excess for x in rn)) / (2 * mt) if q < 0 else 0.0
    r = 1.2 * (p.a ** (1 / 3) + t.a ** (1 / 3)) + 0.5
    mu = mp * mt / (mp + mt)
    return Reaction((p, t), sorted(rn, key=lambda x: x.a), q, thr, E2 * p.z * t.z / r, 2 * mu * (np.pi * p.z * t.z / 137.035999) ** 2)


_BH = {"D-T": (34.3827, 1124656, (1.17302e-9, 1.51361e-2, 7.51886e-2, 4.60643e-3, 1.35e-2, -1.0675e-4, 1.366e-5), 17.59, 3.52),
       "D-³He": (68.7508, 1124572, (5.51036e-10, 6.41918e-3, -2.02896e-3, -1.9108e-5, 1.35776e-4, 0, 0), 18.35, 18.35),
       "D-D (n)": (31.3970, 937814, (5.4336e-12, 5.85778e-3, 7.68222e-3, 0, -2.964e-6, 0, 0), 3.27, 0.82),
       "D-D (p)": (31.3970, 937814, (5.65718e-12, 3.41267e-3, 1.99167e-3, 0, 1.05060e-5, 0, 0), 4.03, 4.03)}


def reactivity(which: str, t_kev):
    """<sigma v> in cm3/s for a plasma temperature of 0.2 - 100 keV (Bosch & Hale 1992)."""
    bg, mc, c, _q, _qc = _BH[which]
    t = np.asarray(t_kev, float)
    th = t / (1 - t * (c[1] + t * (c[3] + t * c[5])) / (1 + t * (c[2] + t * (c[4] + t * c[6]))))
    xi = (bg ** 2 / (4 * th)) ** (1 / 3)
    return c[0] * th * np.sqrt(xi / (mc * t ** 3)) * np.exp(-3 * xi)


def ignition_triple(t_kev):
    """n T tau (keV s / m3) at which alpha heating alone carries a D-T plasma: 12 T^2 / (<sv> E_alpha), no radiation loss."""
    t = np.asarray(t_kev, float)
    return 12 * t ** 2 / (reactivity("D-T", t) * 1e-6 * 3520.0)


# ------------------------------------------------------------------------------------------------ Rutherford scattering
@dataclass
class Rutherford:
    z1: int
    a1: int
    z2: int
    a2: int
    e: float                   # laboratory kinetic energy, MeV

    @property
    def d(self):
        """Distance of closest approach head-on, fm (centre-of-mass energy)."""
        return self.z1 * self.z2 * E2 / (self.e * self.a2 / (self.a1 + self.a2))

    @property
    def contact(self):
        """Distance at which the nuclear force sets in, fm."""
        return 1.2 * (self.a1 ** (1 / 3) + self.a2 ** (1 / 3)) + 2.0

    def angle(self, b):
        """Centre-of-mass scattering angle for impact parameter b (fm)."""
        return 2 * np.arctan2(self.d, 2 * np.asarray(b, float))

    def closest(self, b):
        return self.d / 2 + np.sqrt((self.d / 2) ** 2 + np.asarray(b, float) ** 2)

    def cross_section(self, theta):
        """d sigma / d Omega in barn/sr."""
        return (self.d / 4) ** 2 / np.sin(np.asarray(theta, float) / 2) ** 4 / 100

    def orbit(self, b, r_max, n=160):
        """Hyperbola in the scattering plane: x (beam direction), y, and time in units of fm/c."""
        d2, eps = self.d / 2, np.sqrt(1 + (2 * b / self.d) ** 2)
        if b < 1e-9:
            s = np.linspace(-1, 1, n)
            r = self.d + (r_max - self.d) * s ** 2
            return -r, np.zeros(n), self._time(r, np.sign(s), b)
        umax = np.arccosh(max((r_max / d2 - 1) / eps, 1.0 + 1e-9))
        u = np.linspace(-umax, umax, n)
        r = d2 * (eps * np.cosh(u) + 1)
        x0, y0 = -d2 * (np.cosh(u) + eps), d2 * np.sqrt(eps ** 2 - 1) * np.sinh(u)
        w = np.sqrt(eps ** 2 - 1)                              # the particle comes in along (1, w): turn that onto +x
        c, q = 1 / np.hypot(1, w), w / np.hypot(1, w)
        x, y = c * x0 + q * y0, c * y0 - q * x0                # turned, so that y = +b far away
        v = np.sqrt(2 * self.e / (self.a1 * AMU))
        return x, y, d2 / v * (eps * np.sinh(u) + u)

    def _time(self, r, sign, b):
        v = np.sqrt(2 * self.e / (self.a1 * AMU))
        u = np.arccosh(np.maximum(2 * r / self.d - 1, 1))
        return sign * self.d / 2 / v * (np.sinh(u) + u)


# ------------------------------------------------------------------------------------------------ shell model
def woods_saxon(a: int, z: int, proton: bool, lmax: int = 8, rmax: float = 20.0, n: int = 500, extra: int = 4):
    """Bound and nearly bound single-particle levels: list of dicts (label, energy, places, l, 2j, radial density u^2) lowest first.
    Bohr-Mottelson potential V = -51 + 33 t (N-Z)/A MeV, r0 = 1.27 fm, a = 0.67 fm, spin-orbit 0.44 V, Coulomb of a uniform sphere."""
    from scipy.linalg import eigh_tridiagonal
    h = rmax / (n + 1)
    r = h * np.arange(1, n + 1)
    asym = (a - 2 * z) / a
    v0 = -51.0 - 33.0 * asym if proton else -51.0 + 33.0 * asym
    big = 1.27 * a ** (1 / 3)
    x = np.exp((r - big) / 0.67)
    f, df = 1 / (1 + x), -x / (1 + x) ** 2 / 0.67
    vso = -0.44 * v0 * 1.27 ** 2 * df / r
    vc = np.zeros(n)
    if proton:
        rc = 1.24 * a ** (1 / 3)
        vc = np.where(r < rc, (z - 1) * E2 / (2 * rc) * (3 - (r / rc) ** 2), (z - 1) * E2 / r)
    k = HBARC ** 2 / (2 * 938.92 * (a - 1) / a)
    out = []
    for l in range(lmax + 1):
        for j2 in ((2 * l + 1, 2 * l - 1) if l else (1,)):
            ls = 0.5 * (j2 / 2 * (j2 / 2 + 1) - l * (l + 1) - 0.75)
            v = v0 * f + vso * ls * (-1.0) * -1.0 + vc + k * l * (l + 1) / r ** 2
            e, u = eigh_tridiagonal(2 * k / h ** 2 + v, np.full(n - 1, -k / h ** 2), select="v", select_range=(-90.0, 12.0 if proton else 3.0))
            for i in range(len(e)):
                if e[i] > 0 and not proton:
                    continue
                if e[i] > 0 and (u[r > 0.75 * rmax, i] ** 2).sum() > 0.05:
                    continue                                    # a wave outside the Coulomb wall, not a level
                out.append({"label": f"{i + 1}{'spdfghijk'[l]}{j2}/2", "e": float(e[i]), "places": j2 + 1, "l": l, "j2": j2, "u2": u[:, i] ** 2 / h})
    out.sort(key=lambda q: q["e"])
    return r, out


def fill(levels, count: int):
    """Puts count nucleons into the levels; returns occupations and the shell gaps [(number of nucleons below, gap in MeV)]."""
    occ, left, below, gaps = [], count, 0, []
    for i, q in enumerate(levels):
        k = min(q["places"], left)
        occ.append(k)
        left -= k
        below += q["places"]
        if i + 1 < len(levels):
            gaps.append((below, levels[i + 1]["e"] - q["e"]))
    return occ, gaps


def densities(a: int, z: int):
    """Radii and proton/neutron densities (1/fm3) from the filled levels, with root-mean-square radii."""
    res = {}
    for name, pr, cnt in (("p", True, z), ("n", False, a - z)):
        r, lev = woods_saxon(a, z, pr)
        occ, gaps = fill(lev, cnt)
        rho = sum((k * q["u2"] for k, q in zip(occ, lev)), np.zeros(len(r))) / (4 * np.pi * r ** 2)
        w = rho * r ** 2
        res[name] = {"r": r, "levels": lev, "occ": occ, "gaps": gaps, "rho": rho, "rms": float(np.sqrt((w * r ** 2).sum() / max(w.sum(), 1e-300)))}
    return res


def sample_nucleons(r, rho, count: int, rng, others=None, core: float = 0.9):
    """Positions of nucleons drawn from a density, kept at least core fm apart (for the picture)."""
    c = np.cumsum(rho * r ** 2)
    c /= c[-1]
    out = [] if others is None else [np.asarray(q) for q in others]
    k0 = len(out)
    while len(out) - k0 < count:
        best, far = None, -1.0
        for _ in range(30):
            v = rng.standard_normal(3)
            p = v / np.linalg.norm(v) * float(np.interp(rng.random(), c, r))
            d = min((float(np.linalg.norm(p - q)) for q in out), default=9.0)
            if d > far:
                best, far = p, d
            if d > core:
                break
        out.append(best)
    return np.array(out[k0:]).reshape(-1, 3)


# ------------------------------------------------------------------------------------------------ fission
FISSION = {"U-235": (236, 92, 2.42, 6.545), "Pu-239": (240, 94, 2.88, 6.534), "U-233": (234, 92, 2.48, 6.845), "Cf-252": (252, 98, 3.76, 0.0)}    # compound nucleus, neutrons, excitation in


@dataclass
class Split:
    heavy: Nuclide
    light: Nuclide
    neutrons: int
    q: float                   # MeV
    tke: float                 # kinetic energy of the fragments, MeV
    n_energy: np.ndarray       # neutron energies, MeV


def fission_events(which: str, count: int, rng) -> list[Split]:
    """Fissions one by one: fragment masses from five Gaussians (asymmetric standard I/II and a small symmetric part), charges
    near the mean charge density, kinetic energy after Viola, neutron energies from a Maxwell spectrum of 1.33 MeV."""
    ac, zc, nu, ein = FISSION[which]
    t = table()
    out = []
    mean_tke = 0.1189 * zc ** 2 / ac ** (1 / 3) + 7.3
    parent = get(ac, zc)
    while len(out) < count:
        u = rng.random()
        ah = rng.normal(134.5, 2.6) if u < 0.2 else rng.normal(140.6, 5.0) if u < 0.9985 else rng.normal(ac / 2, 7.0)
        k = int(np.clip(round(rng.normal(nu, 1.1)), 0, 8))
        first = int(round(ah))
        low = int(rng.binomial(k, 0.5))
        a1, a2 = first - low, ac - first - (k - low)
        z1 = int(round(first * zc / ac - 0.45 + rng.normal(0, 0.55))) if first > ac / 2 else int(round(first * zc / ac + 0.45 + rng.normal(0, 0.55)))
        x, y = t.get((a1, z1, "")), t.get((a2, zc - z1, ""))
        if x is None or y is None or x.excess is None or y.excess is None:
            continue
        q = parent.excess + ein - x.excess - y.excess - k * M_N
        tke = float(np.clip(rng.normal(mean_tke, 9.0), 90, max(q - 1, 91)))
        en = rng.gamma(1.5, 1.33, k)
        out.append(Split(*((x, y) if x.a >= y.a else (y, x)), k, q, tke, en))
    return out


KEEPIN_L = np.array([0.0124, 0.0305, 0.111, 0.301, 1.14, 3.01])                 # 1/s
KEEPIN_B = np.array([0.000215, 0.001424, 0.001274, 0.002568, 0.000748, 0.000273])


def point_kinetics(pcm: float, t, generation: float = 5e-5):
    """Relative reactor power after a step of reactivity (pcm = 1e-5) from steady operation, six delayed-neutron groups of U-235,
    no feedback. Only below prompt critical."""
    from scipy.linalg import eig
    rho, beta = pcm * 1e-5, KEEPIN_B.sum()
    if rho >= 0.9 * beta:
        raise ValueError("prompt")
    m = np.zeros((7, 7))
    m[0, 0], m[0, 1:] = (rho - beta) / generation, KEEPIN_L
    m[1:, 0] = KEEPIN_B / generation
    m[1:, 1:] = -np.diag(KEEPIN_L)
    y0 = np.concatenate([[1.0], KEEPIN_B / (generation * KEEPIN_L)])
    w, v = eig(m)
    c = np.linalg.solve(v, y0.astype(complex))
    return np.real((np.exp(np.outer(np.atleast_1d(t), w)) * c) @ v.T)[:, 0], float(np.real(w).max())
