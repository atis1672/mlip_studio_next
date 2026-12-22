"""A ring of FODO cells: single-particle tracking with thin quadrupoles, chromaticity, sextupoles and a radio-frequency cavity.

Transverse motion: exact linear maps of thin lenses and drifts (Courant-Snyder), quadrupole strength divided by the particle's
momentum (chromatic error), optional sextupole kicks. Longitudinal motion: one cavity per turn. Left out: space charge,
wake fields, magnet errors, synchrotron radiation damping (the energy lost per turn is only shown)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from particle_lab.particles import MASS, ME, ID


@dataclass
class Ring:
    cells: int = 24
    cell_m: float = 10.0               # length of a FODO cell, m
    focal_m: float = 4.0               # focal length of the quadrupoles, m
    p_gev: float = 7.0                 # design momentum, GeV/c
    particle: str = "p"
    fill: float = 0.6                  # part of the ring filled with dipoles
    emit_um: float = 1.0               # emittance (rms, geometric), mm mrad
    dp: float = 1e-3                   # rms momentum spread
    sext: float = 0.0                  # sextupole strength k2 l, 1/m2 (at the focusing quadrupole)
    volt_mv: float = 1.0               # cavity voltage per turn, MV
    harmonic: int = 40
    aperture_mm: float = 40.0

    # ------------------------------------------------------------------ optics
    def cell_matrix(self, plane: str = "x", dp: float = 0.0):
        """Transfer matrix of one cell, from the middle of the focusing quadrupole (x) to the next one."""
        s = 1.0 if plane == "x" else -1.0
        f = self.focal_m * (1 + dp)
        half = np.array([[1, 0], [-s / (2 * f), 1]])
        full = np.array([[1, 0], [s / f, 1]])
        d = np.array([[1, self.cell_m / 2], [0, 1]])
        return half @ d @ full @ d @ half

    def stable(self) -> bool:
        return abs(np.trace(self.cell_matrix())) < 2 - 1e-9

    def twiss(self, plane: str = "x"):
        """(beta in m, phase advance per cell in rad) at the focusing quadrupole; None when the motion is unstable."""
        m = self.cell_matrix(plane)
        c = np.trace(m) / 2
        if abs(c) >= 1:
            return None
        mu = float(np.arccos(c))
        return float(m[0, 1] / np.sin(mu)), mu

    def tunes(self):
        if not self.stable():
            return None
        return tuple(self.cells * self.twiss(p)[1] / (2 * np.pi) for p in "xy")

    def beta_along(self, plane: str = "x", points: int = 120):
        """Beta function along one cell: (s, beta) in m."""
        tw = self.twiss(plane)
        if tw is None:
            return np.zeros(0), np.zeros(0)
        b, a = tw[0], 0.0
        s_ = 1.0 if plane == "x" else -1.0
        ks = [s_ / (2 * self.focal_m), -s_ / self.focal_m, s_ / (2 * self.focal_m)]
        ss, bb = [], []
        a += b * ks[0]
        for i in range(2):
            g = (1 + a * a) / b
            s = np.linspace(0, self.cell_m / 2, points // 2)
            v = b - 2 * a * s + g * s * s
            ss.append(s + i * self.cell_m / 2)
            bb.append(v)
            a, b = a - g * s[-1], v[-1]
            a += b * ks[i + 1]
        return np.concatenate(ss), np.concatenate(bb)

    def chromaticity(self):
        """Natural chromaticity dQ/d(dp/p) in both planes, from the tunes at slightly different momentum."""
        out = []
        for pl in "xy":
            q = [self.cells * np.arccos(np.trace(self.cell_matrix(pl, d)) / 2) / (2 * np.pi) for d in (1e-5, -1e-5)]
            out.append(float((q[0] - q[1]) / 2e-5))
        return tuple(out)

    # ------------------------------------------------------------------ ring as a whole
    @property
    def circumference(self) -> float:
        return self.cells * self.cell_m

    def bend(self):
        """(bending radius in m, dipole field in T)."""
        rho = self.circumference * self.fill / (2 * np.pi)
        return rho, self.p_gev / (0.299792458 * rho)

    def gamma(self) -> float:
        m = MASS[ID[self.particle]] * 1e-3
        return float(np.sqrt(1 + (self.p_gev / m) ** 2))

    def compaction(self) -> float:
        """Momentum compaction of a FODO ring, thin lenses: about 1 / Qx^2 (smooth approximation)."""
        t = self.tunes()
        return 1 / t[0] ** 2 if t else 0.0

    def slip(self) -> float:
        return self.compaction() - 1 / self.gamma() ** 2

    def synchrotron_loss_mev(self) -> float:
        """Energy radiated per turn, MeV: C_gamma E^4 / rho, scaled with (m_e/m)^3 for heavier particles."""
        m = MASS[ID[self.particle]] * 1e-3
        e = np.hypot(self.p_gev, m)
        beta = self.p_gev / e
        return float(0.0884627 * e ** 4 * beta ** 3 / self.bend()[0] * (ME * 1e-3 / m) ** 3)

    def synchrotron_tune(self) -> float:
        m = MASS[ID[self.particle]] * 1e-3
        e = np.hypot(self.p_gev, m)
        beta2 = (self.p_gev / e) ** 2
        return float(np.sqrt(self.harmonic * abs(self.slip()) * self.volt_mv * 1e-3 / (2 * np.pi * beta2 * e)))

    def bucket_height(self) -> float:
        """Largest momentum deviation that the cavity holds (stationary bucket)."""
        m = MASS[ID[self.particle]] * 1e-3
        e = np.hypot(self.p_gev, m)
        beta2 = (self.p_gev / e) ** 2
        return float(np.sqrt(2 * self.volt_mv * 1e-3 / (np.pi * beta2 * self.harmonic * max(abs(self.slip()), 1e-12) * e)))


class Beam:
    """Particles going round: positions in mm, angles in mrad, phase in rad, dp/p."""

    def __init__(self, ring: Ring, n: int = 1000, seed: int | None = 0, offset_mm: float = 0.0):
        self.ring, rng = ring, np.random.default_rng(seed)
        self.n0, self.turn, self.cell = n, 0, 0
        r = rng.standard_normal((6, n))
        bx, by = (ring.twiss(p)[0] if ring.twiss(p) else ring.cell_m for p in "xy")
        e = max(ring.emit_um, 0.0)
        self.x, self.xp = np.sqrt(e * bx) * r[0] + offset_mm, np.sqrt(e / bx) * r[1]
        self.y, self.yp = np.sqrt(e * by) * r[2], np.sqrt(e / by) * r[3]
        h = ring.slip()
        ratio = ring.harmonic * abs(h) / max(ring.synchrotron_tune(), 1e-12) if ring.volt_mv > 0 else 1.0      # matched bunch
        self.dp = ring.dp * r[4]
        self.phi = ring.dp * ratio * r[5]
        self.alive = np.ones(n, bool)
        self.centroid = [float(self.x.mean())]

    def _transverse(self, k_of):
        g, half = self.ring, self.ring.cell_m / 2
        self.xp -= self.x * k_of / 2
        self.yp += self.y * k_of / 2
        for k in (-1.0, 0.5):
            self.x += half * self.xp
            self.y += half * self.yp
            self.xp -= k * self.x * k_of
            self.yp += k * self.y * k_of
        if g.sext:                                                     # mm and mrad: 1 mm^2 = 1e-3 mm m
            self.xp -= 0.5e-3 * g.sext * (self.x ** 2 - self.y ** 2)
            self.yp += 1e-3 * g.sext * self.x * self.y

    def step_cell(self):
        """One FODO cell; the cavity acts at the end of the last one."""
        g = self.ring
        self._transverse(1 / (g.focal_m * (1 + self.dp)))
        lost = self.alive & ~((self.x ** 2 + self.y ** 2) <= g.aperture_mm ** 2)
        if lost.any():
            self.alive &= ~lost
        if not self.alive.all():
            for v in (self.x, self.xp, self.y, self.yp):
                v[~self.alive] = 0.0
        self.cell += 1
        if self.cell < g.cells:
            return
        self.cell = 0
        m = MASS[ID[g.particle]] * 1e-3
        e = np.hypot(g.p_gev, m)
        slip = g.slip()
        if g.volt_mv > 0:
            # below transition the stable phase is 0, above it pi: written so that phi = 0 is always the stable point
            self.dp -= np.sign(slip) * g.volt_mv * 1e-3 / ((g.p_gev / e) ** 2 * e) * np.sin(self.phi)
        self.phi += 2 * np.pi * g.harmonic * slip * self.dp
        self.turn += 1
        self.centroid.append(float(self.x[self.alive].mean()) if self.alive.any() else 0.0)

    def turns(self, n: int = 1):
        for _ in range(n * self.ring.cells):
            self.step_cell()

    def emittance(self, plane: str = "x") -> float:
        a, b = ((self.x, self.xp) if plane == "x" else (self.y, self.yp))
        a, b = a[self.alive], b[self.alive]
        return float(np.sqrt(max(np.linalg.det(np.cov(a, b)), 0))) if len(a) > 2 else 0.0

    def measured_tune(self) -> float | None:
        """Fractional tune from the Fourier transform of the beam centre (needs an offset beam and some 100 turns)."""
        c = np.array(self.centroid)
        if len(c) < 64:
            return None
        c = (c - c.mean()) * np.hanning(len(c))
        f = np.abs(np.fft.rfft(c, 16 * len(c)))
        return float(np.argmax(f) / (16 * len(c)))
