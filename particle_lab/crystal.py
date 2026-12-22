"""A fast particle hits one atom of a metal crystal: molecular dynamics of the knocked atom and what it leaves behind.

Forces: ASE's EMT potential (fcc metals), joined below ~1.7 Å to the Ziegler-Biersack-Littmark (ZBL) nuclear repulsion, because
no equilibrium potential is right for atoms pressed that close. The time step shrinks with the fastest atom; atoms at the cell
border are cooled, as the crystal around would do. Defects are counted with Wigner-Seitz cells against the perfect lattice.
Left out: energy lost to electrons (small below some 100 eV, not in a keV cascade). EMT is a simple potential, so thresholds are
good to some 10 eV, not better."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from particle_lab.particles import AMU, max_transfer

METALS = ("Cu", "Ni", "Al", "Ag", "Au", "Pd", "Pt")
DIRECTIONS = ("110", "100", "111", "random")
# Threshold energies usually put into dpa numbers (average over directions, ASTM E521), eV
ED_DPA = {"Cu": 30, "Ni": 40, "Al": 25, "Ag": 25, "Au": 30, "Pd": 41, "Pt": 44}
MIN_CELLS = 4
KE = 14.399645             # e^2 / (4 pi eps0), eV Å


def zbl(r, z1, z2):
    """ZBL repulsion of two nuclei and its derivative: (eV, eV/Å)."""
    r = np.asarray(r, float)
    a = 0.46850 / (z1 ** 0.23 + z2 ** 0.23)
    x = r / a
    c, d = (0.18175, 0.50986, 0.28022, 0.028171), (3.1998, 0.94229, 0.4029, 0.20162)
    phi = sum(ci * np.exp(-di * x) for ci, di in zip(c, d))
    dphi = sum(-ci * di * np.exp(-di * x) for ci, di in zip(c, d)) / a
    k = KE * z1 * z2
    return k * phi / r, k * (dphi / r - phi / r ** 2)


def nrt_defects(t_ev: float, ed_ev: float, z: int, a: float) -> dict:
    """Frenkel pairs by the Norgett-Robinson-Torrens formula for a knocked atom of energy t_ev in its own metal; the energy
    that goes to electrons is taken off with Robinson's fit of Lindhard's theory."""
    eps = t_ev / (86.931 * z ** (7 / 3))
    k = 0.133745 * z ** (2 / 3) / np.sqrt(a)
    t_dam = t_ev / (1 + k * (3.4008 * eps ** (1 / 6) + 0.40244 * eps ** 0.75 + eps))
    n = 0.0 if t_dam < ed_ev else 1.0 if t_dam < 2.5 * ed_ev else 0.4 * t_dam / ed_ev
    return {"damage_ev": float(t_dam), "pairs": float(n)}


def knock_on(beam: str, t_mev: float, metal: str) -> float:
    """Largest energy (eV) the beam particle can give an atom of the metal."""
    from ase.data import atomic_masses, atomic_numbers
    return max_transfer(beam, t_mev, float(atomic_masses[atomic_numbers[metal]]) * AMU) * 1e6


class Repulsive:
    """EMT (the formulas and parameters of ase.calculators.emt for one metal, written for arrays) + (ZBL - EMT of an isolated
    pair) switched on below r_out: a close pair feels exactly ZBL. Orthorhombic periodic cells wider than 2 (cutoff + skin)."""

    SKIN = 0.7

    def __init__(self, metal: str, r_in: float = 1.1, r_out: float = 1.7):
        from ase.calculators.emt import EMT, beta, parameters
        from ase import Atoms
        from ase.data import atomic_numbers
        from ase.units import Bohr
        from scipy.interpolate import CubicSpline
        p = parameters[metal]
        probe = EMT()
        self.rc, self.r_list, self.acut = probe._calc_cutoff(Atoms(metal))
        self.b, self.e0, self.s0, self.v0 = beta, p[0], p[1] * Bohr, p[2]
        self.eta2, self.kappa, self.lam = p[3] / Bohr, p[4] / Bohr, p[5] / Bohr
        probe.rc, probe.acut = self.rc, self.acut
        g1, self.g2 = probe._calc_gammas(self.s0, self.eta2, self.kappa)
        self.i12g1 = 1 / (12 * g1)
        self.r_out = r_out
        self._ref = None
        z = atomic_numbers[metal]
        r = np.concatenate([np.geomspace(0.02, 0.3, 80), np.linspace(0.31, r_out, 160)])
        s1 = self._dens(r)[0]
        v = 2 * self._embed(s1)[0] - self.v0 / self.g2 * self._dens2(r)[0]          # an isolated pair (free atom = 0)
        x = np.clip((r - r_in) / (r_out - r_in), 0, 1)
        sw = 1 - x ** 3 * (10 - 15 * x + 6 * x * x)
        self.add = CubicSpline(r, (zbl(r, z, z)[0] - v) * sw)
        self.dadd = self.add.derivative()

    def _dens(self, r):
        w = 1 / (1 + np.exp(self.acut * (r - self.rc)))
        d = np.exp(-self.eta2 * (r - self.b * self.s0)) * w
        return d, d * (self.acut * (w - 1) - self.eta2)

    def _dens2(self, r):
        w = 1 / (1 + np.exp(self.acut * (r - self.rc)))
        d = np.exp(-self.kappa * (r / self.b - self.s0)) * w
        return d, d * (self.acut * (w - 1) - self.kappa / self.b)

    def _embed(self, s1):
        """Energy of an atom in the density s1 and its derivative (free atom = 0)."""
        s1 = np.maximum(s1, 1e-30)
        ds = -np.log(s1 * self.i12g1) / (self.b * self.eta2)
        x = self.lam * ds
        with np.errstate(over="ignore", invalid="ignore"):
            ex, r6 = np.exp(-x), 6 * self.v0 * np.exp(-self.kappa * ds)
            e = self.e0 * (1 + x) * ex + r6
            de = (-self.e0 * self.lam * x * ex - self.kappa * r6) / (-self.b * self.eta2 * s1)
        return e, de

    def pairs(self, pos, cell):
        """Neighbour pairs, renewed when an atom has moved half the skin."""
        from scipy.spatial import cKDTree
        if self._ref is None or len(self._ref) != len(pos) or ((pos - self._ref) ** 2).sum(1).max() > (self.SKIN / 2) ** 2:
            if cell.min() < 2 * (self.r_list + self.SKIN):
                raise ValueError("the crystal is too small for the range of the potential")
            q = cKDTree(np.mod(pos, cell) % cell, boxsize=cell).query_pairs(self.r_list + self.SKIN, output_type="ndarray")
            self._i, self._j, self._ref = q[:, 0], q[:, 1], pos.copy()
        return self._i, self._j

    def __call__(self, atoms):
        """(energy in eV, forces in eV/Å)."""
        pos, cell = atoms.positions, np.diag(atoms.cell.array)
        n = len(pos)
        i, j = self.pairs(pos, cell)
        v = pos[i] - pos[j]
        v -= cell * np.round(v / cell)
        r = np.sqrt((v ** 2).sum(1))
        k = r < self.r_list
        i, j, v, r = i[k], j[k], v[k], np.maximum(r[k], 0.021)
        d1, dd1 = self._dens(r)
        d2, dd2 = self._dens2(r)
        s1 = np.bincount(i, d1, n) + np.bincount(j, d1, n)
        lone = s1 <= 0
        e, de = self._embed(s1)
        e, de = np.where(lone, 0.0, e), np.where(lone, 0.0, de)
        h = -self.v0 / self.g2
        energy = float(e.sum() + h * d2.sum()) - self.e0 * n
        dr = (de[i] + de[j]) * dd1 + h * dd2
        c = r < self.r_out
        if c.any():
            energy += float(self.add(r[c]).sum())
            dr[c] += self.dadd(r[c])
        f = (-dr / r)[:, None] * v
        out = np.empty((n, 3))
        for a in range(3):
            out[:, a] = np.bincount(i, f[:, a], n) - np.bincount(j, f[:, a], n)
        return energy, out


@dataclass
class Hit:
    metal: str = "Cu"
    size: int = 6                          # cubic cells along each edge (4 size^3 atoms)
    energy_ev: float = 60.0
    direction: str = "110"
    temperature: float = 10.0
    time_fs: float = 1500.0
    seed: int = 1


@dataclass
class Frame:
    t_fs: float
    pos: np.ndarray
    kin_ev: np.ndarray                     # kinetic energy of each atom
    vacancies: np.ndarray                  # positions of empty lattice sites
    interstitials: np.ndarray              # indices of atoms that share a site
    total_ev: float                        # potential + kinetic + what the border took


@dataclass
class HitResult:
    hit: Hit
    frames: list = field(default_factory=list)
    pairs: int = 0
    replaced: int = 0                      # atoms that ended on another atom's site
    max_pairs: int = 0
    min_distance: float = 99.0
    drift_ev: float = 0.0


def direction_vector(name: str, rng) -> np.ndarray:
    if name == "random":
        v = rng.standard_normal(3)
    else:
        v = np.array([float(c) for c in name])
    return v / np.linalg.norm(v)


def wigner_seitz(pos, sites, cell, tree=None):
    """(empty site indices, atoms on shared sites, site of every atom)."""
    from scipy.spatial import cKDTree
    tree = tree or cKDTree(np.mod(sites, cell) % cell, boxsize=cell)
    _d, own = tree.query(np.mod(pos, cell) % cell)
    count = np.bincount(own, minlength=len(sites))
    return np.nonzero(count == 0)[0], np.nonzero(count[own] > 1)[0], own


def run_hit(hit: Hit, on_frame=None, cancelled=None, frame_fs: float = 6.0) -> HitResult:
    from ase import units
    from ase.build import bulk
    from ase.md.velocitydistribution import MaxwellBoltzmannDistribution, Stationary
    from scipy.spatial import cKDTree
    rng = np.random.default_rng(hit.seed)
    at = bulk(hit.metal, cubic=True).repeat(hit.size)
    pot = Repulsive(hit.metal)
    sites, cell = at.positions.copy(), np.diag(at.cell.array).copy()
    tree = cKDTree(np.mod(sites, cell) % cell, boxsize=cell)
    d0 = sites - cell / 2
    pka = int(np.argmin((d0 ** 2).sum(1)))
    if hit.temperature > 0:
        MaxwellBoltzmannDistribution(at, temperature_K=2 * hit.temperature, rng=np.random.RandomState(hit.seed))
        Stationary(at)
    m = at.get_masses()
    v = at.get_velocities()
    v[pka] = direction_vector(hit.direction, rng) * np.sqrt(2 * hit.energy_ev / m[pka])
    edge = (np.abs(sites - cell / 2) > cell / 2 - 0.55 * cell[0] / hit.size).any(1)              # one cell thick border in all
    res = HitResult(hit)
    e, f = pot(at)
    kin = 0.5 * m * (v ** 2).sum(1)
    e0, taken, t, t_next = e + kin.sum(), 0.0, 0.0, 0.0
    tau, target = 150.0 * units.fs, 1.5 * units.kB * hit.temperature
    while True:
        if t >= t_next or t >= hit.time_fs:
            vac, inter, own = wigner_seitz(at.positions, sites, cell, tree)
            tot = e + float(kin.sum()) + taken
            res.max_pairs = max(res.max_pairs, len(vac))
            res.drift_ev = max(res.drift_ev, abs(tot - e0))
            fr = Frame(t, at.positions.copy(), kin.copy(), sites[vac], inter, tot)
            res.frames.append(fr)
            if on_frame is not None:
                on_frame(fr)
            t_next = t + frame_fs
        if t >= hit.time_fs or (cancelled is not None and cancelled()):
            break
        vmax = np.sqrt((v ** 2).sum(1).max())
        amax = np.sqrt(((f / m[:, None]) ** 2).sum(1).max())
        dt = min(3.0 * units.fs, 0.03 / max(vmax, 1e-9), np.sqrt(0.012 / max(amax, 1e-9)))
        v += 0.5 * dt * f / m[:, None]
        at.positions += dt * v
        e, f = pot(at)
        v += 0.5 * dt * f / m[:, None]
        kin = 0.5 * m * (v ** 2).sum(1)
        k_edge = float(kin[edge].mean())
        if k_edge > target:                                             # the border hands its extra heat to the crystal outside
            s2 = max(1 - dt / tau * (1 - target / k_edge), 0.0)
            taken += float(kin[edge].sum()) * (1 - s2)
            v[edge] *= np.sqrt(s2)
            kin[edge] *= s2
        t += dt / units.fs
    vac, _i, own = wigner_seitz(at.positions, sites, cell, tree)
    res.pairs = len(vac)
    res.replaced = int((own != np.arange(len(own))).sum())
    return res


def threshold(metal: str, direction: str, start: float = 10.0, stop: float = 120.0, step: float = 5.0, on_try=None, cancelled=None, **kw):
    """Smallest tried energy (eV) that leaves a lasting Frenkel pair, or None."""
    e = start
    while e <= stop and not (cancelled is not None and cancelled()):
        r = run_hit(Hit(metal=metal, direction=direction, energy_ev=e, **kw), cancelled=cancelled, frame_fs=50)
        if on_try is not None:
            on_try(e, r.pairs)
        if r.pairs:
            return e
        e += step
    return None
