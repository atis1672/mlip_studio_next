"""A ring of FODO cells: single-particle tracking with thin quadrupoles, dipoles, sextupoles and a radio-frequency cavity.

Transverse motion: exact linear maps of thin lenses and drifts (Courant-Snyder), quadrupole strength divided by the particle's momentum
(chromatic error), the bending error of an off-momentum particle (dispersion), one sextupole at each quadrupole. Longitudinal motion:
one cavity per turn, in a dispersion-free place, with or without acceleration. Synchrotron radiation (optional): mean loss, damping in
all three planes and quantum excitation, applied once per turn. Left out: space charge, wake fields, magnet errors, the weak focusing of
the dipoles, coupling of the two transverse planes."""
from __future__ import annotations

from dataclasses import dataclass, replace
from functools import lru_cache

import numpy as np

from particle_lab.particles import CHARGE, ID, MASS, ME

C_GAMMA = 0.0884627                        # MeV m / GeV^4: energy lost per turn by an electron, C E^4 / rho
C_Q = 3.8319e-13                           # m: quantum excitation, 55 hbar / (32 sqrt(3) m_e c)
SIN_MAX = 0.95                             # sine of the synchronous phase beyond which the cavity holds practically nothing


@lru_cache(maxsize=64)
def _optics(cells: int, cell_m: float, focal_m: float, fill: float) -> dict | None:
    """What does not depend on momentum: phase advance, beta and dispersion at both quadrupoles, averages over the dipoles."""
    s = cell_m / (4 * focal_m)                                         # sin(mu/2)
    if not 1e-9 < s < 1 - 1e-9:
        return None
    mu = 2 * np.arcsin(s)
    bf, bd = cell_m * (1 + s) / np.sin(mu), cell_m * (1 - s) / np.sin(mu)
    h, th = cell_m / 2, np.pi / cells                                  # half cell: length, bending angle

    def lens(k):
        return np.array([[1, 0, 0], [-k, 1, 0], [0, 0, 1.0]])
    drift = np.array([[1, h, th * h / 2], [0, 1, th], [0, 0, 1.0]])    # the dipole sits in the middle of the half cell
    to_d = lens(-1 / (2 * focal_m)) @ drift @ lens(1 / (2 * focal_m))  # middle of QF -> middle of QD
    cell = lens(1 / (2 * focal_m)) @ drift @ lens(-1 / (2 * focal_m)) @ to_d
    d = np.linalg.solve(np.eye(2) - cell[:2, :2], cell[:2, 2])         # periodic (D, D')
    df, dd = float(d[0]), float((to_d @ np.array([d[0], d[1], 1]))[0])
    # through the first half cell (the second is its mirror image)
    ld = max(fill, 1e-9) * h
    rho = ld / th
    u = np.linspace(0, ld, 201)
    v = (h - ld) / 2 + u
    a0 = bf / (2 * focal_m)                                            # just behind the first half lens
    beta = bf - 2 * a0 * v + (1 + a0 * a0) / bf * v * v
    alpha = a0 - (1 + a0 * a0) / bf * v
    dp0 = -df / (2 * focal_m)
    dx, dxp = df + dp0 * v + u * u / (2 * rho), dp0 + u / rho
    mean = lambda y: float(np.sum((y[1:] + y[:-1]) / 2) / (len(y) - 1))  # noqa: E731
    return {"mu": float(mu), "beta_f": float(bf), "beta_d": float(bd), "d_f": df, "d_d": dd, "rho": float(rho), "d_mean": mean(dx),
            "h_mean": mean((1 + alpha ** 2) / beta * dx ** 2 + 2 * alpha * dx * dxp + beta * dxp ** 2)}


@dataclass
class Ring:
    cells: int = 24
    cell_m: float = 10.0               # length of a FODO cell, m
    focal_m: float = 4.0               # focal length of the quadrupoles, m
    p_gev: float = 7.0                 # design momentum of one particle, GeV/c
    particle: str = "p"
    fill: float = 0.6                  # part of the ring filled with dipoles
    emit_um: float = 1.0               # emittance (rms, geometric), mm mrad
    dp: float = 1e-3                   # rms momentum spread
    sext: float = 0.0                  # sextupole strength k2 l at the focusing quadrupole (x), 1/m2
    volt_mv: float = 1.0               # cavity voltage per turn, MV
    harmonic: int = 40
    aperture_mm: float = 40.0
    sext_d: float = 0.0                # the same at the defocusing quadrupole
    accel_mev: float = 0.0             # energy gained per turn by the design particle, MeV
    radiate: bool = False              # synchrotron radiation acts on the beam

    # ------------------------------------------------------------------ optics
    def cell_matrix(self, plane: str = "x", dp: float = 0.0):
        """Transfer matrix of one cell, from the middle of the focusing quadrupole (x) to the next one."""
        s = 1.0 if plane == "x" else -1.0
        f = self.focal_m * (1 + dp)
        half = np.array([[1, 0], [-s / (2 * f), 1]])
        full = np.array([[1, 0], [s / f, 1]])
        d = np.array([[1, self.cell_m / 2], [0, 1]])
        return half @ d @ full @ d @ half

    def optics(self) -> dict | None:
        return _optics(self.cells, self.cell_m, self.focal_m, self.fill)

    def stable(self) -> bool:
        return self.optics() is not None

    def twiss(self, plane: str = "x"):
        """(beta in m, phase advance per cell in rad) at the focusing quadrupole; None when the motion is unstable."""
        o = self.optics()
        return None if o is None else (o["beta_f"] if plane == "x" else o["beta_d"], o["mu"])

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

    def dispersion_along(self, points: int = 120):
        """Dispersion along one cell: (s, D) in m; an off-momentum particle circulates at x = D dp/p."""
        o = self.optics()
        if o is None:
            return np.zeros(0), np.zeros(0)
        h = self.cell_m / 2
        ld, s = self.fill * h, np.linspace(0, h, points // 2)
        u = np.clip(s - (h - ld) / 2, 0, None)
        bent = np.where(u < ld, u * u / 2, ld * (u - ld / 2)) / o["rho"]
        d = o["d_f"] * (1 - s / (2 * self.focal_m)) + bent
        return np.concatenate([s, s + h]), np.concatenate([d, d[::-1]])

    def chromaticity(self, sextupoles: bool = False):
        """dQ/d(dp/p) in both planes: natural (quadrupoles only), or with the sextupoles; None when the motion is unstable."""
        o = self.optics()
        if o is None:
            return None
        n = -self.cells / np.pi * np.tan(o["mu"] / 2)
        if not sextupoles:
            return float(n), float(n)
        c, f, d = self.cells / (4 * np.pi), self.sext * o["d_f"], self.sext_d * o["d_d"]
        return float(n + c * (o["beta_f"] * f + o["beta_d"] * d)), float(n - c * (o["beta_d"] * f + o["beta_f"] * d))

    def corrected(self) -> "Ring":
        """The same ring with the two sextupole families that bring the chromaticity of both planes to zero."""
        o = self.optics()
        if o is None:
            return self
        c = self.cells / (4 * np.pi)
        n = self.chromaticity()[0]
        f, d = np.linalg.solve(c * np.array([[o["beta_f"], o["beta_d"]], [o["beta_d"], o["beta_f"]]]), [-n, n])
        return replace(self, sext=float(f / o["d_f"]), sext_d=float(d / o["d_d"]))

    # ------------------------------------------------------------------ ring as a whole
    @property
    def circumference(self) -> float:
        return self.cells * self.cell_m

    @property
    def mass_gev(self) -> float:
        return float(MASS[ID[self.particle]]) * 1e-3

    @property
    def z(self) -> float:
        """Charge number: magnets see p/z, the cavity gives z times its voltage."""
        return abs(float(CHARGE[ID[self.particle]]))

    @property
    def energy_gev(self) -> float:
        return float(np.hypot(self.p_gev, self.mass_gev))

    def bend(self):
        """(bending radius in m, dipole field in T)."""
        rho = self.circumference * self.fill / (2 * np.pi)
        return rho, self.p_gev / (0.299792458 * self.z * rho)

    def gamma(self) -> float:
        return self.energy_gev / self.mass_gev

    def compaction(self) -> float:
        """Momentum compaction: the dispersion averaged over the dipoles, (1/C) integral of D/rho."""
        o = self.optics()
        return 2 * np.pi * o["d_mean"] / self.circumference if o else 0.0

    def gamma_transition(self) -> float:
        return float(1 / np.sqrt(self.compaction())) if self.stable() else 0.0

    def slip(self) -> float:
        return self.compaction() - 1 / self.gamma() ** 2

    # ------------------------------------------------------------------ radiation
    def synchrotron_loss_mev(self) -> float:
        """Energy radiated per turn, MeV: C_gamma E^4 / rho for an electron, times z^2 (m_e/m)^4 otherwise."""
        beta = self.p_gev / self.energy_gev
        k = self.gamma() * ME * 1e-3                                   # energy of an electron with the same gamma, GeV
        return float(C_GAMMA * k ** 4 * beta ** 3 / self.bend()[0] * self.z ** 2)

    def damping(self) -> dict:
        """Damping partition numbers, damping times in turns, equilibrium emittance (mm mrad) and momentum spread."""
        o, rho = self.optics(), self.bend()[0]
        d = o["d_mean"] / rho
        jx, je = 1 - d, 2 + d
        q = C_Q * ME * 1e-3 / self.mass_gev * self.gamma() ** 2
        turns = 2 * self.energy_gev * 1e3 / max(self.synchrotron_loss_mev(), 1e-300)
        return {"jx": jx, "je": je, "turns_x": turns / jx, "turns_y": turns, "turns_e": turns / je,
                "emit_um": 1e6 * q * o["h_mean"] / (jx * rho), "dp": float(np.sqrt(q / (je * rho)))}

    @property
    def radiates(self) -> bool:
        """Radiation is switched on and large enough to matter (for a proton of a few GeV it is not)."""
        return self.radiate and self.synchrotron_loss_mev() > 1e-12 * self.energy_gev * 1e3

    # ------------------------------------------------------------------ cavity
    def needed_mev(self) -> float:
        """Energy that the cavity gives the design particle each turn, MeV."""
        return self.accel_mev + (self.synchrotron_loss_mev() if self.radiates else 0.0)

    def sin_phase(self) -> float:
        """Sine of the synchronous phase; 1 or more: the cavity is too weak."""
        v = self.volt_mv * self.z
        return self.needed_mev() / v if v > 0 else (np.inf if self.needed_mev() > 0 else 0.0)

    def _phase(self) -> float:
        return float(np.arcsin(min(self.sin_phase(), 1.0)))

    def synchrotron_tune(self) -> float:
        beta2 = (self.p_gev / self.energy_gev) ** 2
        return float(np.sqrt(self.harmonic * abs(self.slip()) * self.volt_mv * self.z * 1e-3 * np.cos(self._phase()) / (2 * np.pi * beta2 * self.energy_gev)))

    def bucket_height(self) -> float:
        """Largest momentum deviation that the cavity holds."""
        return float(self.separatrix(np.zeros(1))[0])

    def separatrix(self, phi) -> np.ndarray:
        """Edge of the stable region: dp/p at the phase phi (0: the design particle), 0 outside of it."""
        s, a = np.sign(self.slip()) or 1.0, self._phase()
        th = a - s * np.asarray(phi, float)
        beta2 = (self.p_gev / self.energy_gev) ** 2
        k = self.volt_mv * self.z * 1e-3 / (np.pi * beta2 * self.harmonic * max(abs(self.slip()), 1e-12) * self.energy_gev)
        w = np.cos(th) + np.cos(a) - (np.pi - a - th) * np.sin(a)
        return np.sqrt(np.where(th <= np.pi - a + 1e-12, np.maximum(k * w, 0), 0.0))


class Beam:
    """Particles going round: positions in mm, angles in mrad, phase in rad, dp/p. x includes the dispersion part D dp/p."""

    def __init__(self, ring: Ring, n: int = 1000, seed: int | None = 0, offset_mm: float = 0.0):
        self.ring, rng = replace(ring), np.random.default_rng(seed)    # a copy: acceleration changes its momentum
        ring, self.rng = self.ring, rng
        self.n0, self.turn, self.cell = n, 0, 0
        o = ring.optics()
        self.bx, self.by, self.d_f = (o["beta_f"], o["beta_d"], o["d_f"]) if o else (ring.cell_m, ring.cell_m, 0.0)
        self.kick = 1e3 * np.pi / ring.cells                           # bending angle of half a cell, mrad
        r = rng.standard_normal((6, n))
        e = max(ring.emit_um, 0.0)
        h = ring.slip()
        ratio = ring.harmonic * abs(h) / max(ring.synchrotron_tune(), 1e-12) if ring.volt_mv > 0 else 1.0      # matched bunch
        self.dp = ring.dp * r[4]
        self.phi = ring.dp * ratio * r[5]
        self.x, self.xp = np.sqrt(e * self.bx) * r[0] + offset_mm + 1e3 * self.d_f * self.dp, np.sqrt(e / self.bx) * r[1]
        self.y, self.yp = np.sqrt(e * self.by) * r[2], np.sqrt(e / self.by) * r[3]
        self.alive = np.ones(n, bool)
        self.centroid, self._cp = [float(self.x.mean())], [float(self.xp.mean())]

    def _sextupole(self, k2l, weight):
        k = 1e-3 * k2l * weight                                        # mm and mrad: 1 mm^2 = 1e-3 mm m
        self.xp -= 0.5 * k * (self.x ** 2 - self.y ** 2)
        self.yp += k * self.x * self.y

    def _transverse(self):
        g, half = self.ring, self.ring.cell_m / 2
        if self.cell == 0:                                             # dp changes once per turn only
            w = 1 / (1 + self.dp)
            self._w = w, w / g.focal_m, self.kick * self.dp * w        # a particle with more momentum is bent and focused less
        w, k_of, bend = self._w
        self.xp -= self.x * k_of / 2
        self.yp += self.y * k_of / 2
        for k, k2l in ((-1.0, g.sext_d), (0.5, g.sext)):
            self.x += half * (self.xp + bend / 2)
            self.y += half * self.yp
            self.xp += bend
            self.xp -= k * self.x * k_of
            self.yp += k * self.y * k_of
            if k2l:
                self._sextupole(k2l, w)

    def step_cell(self):
        """One FODO cell; the cavity acts at the end of the last one."""
        g = self.ring
        self._transverse()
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
        self._longitudinal()
        self.turn += 1
        a = self.alive
        self.centroid.append(float(self.x[a].mean()) if a.any() else 0.0)
        self._cp.append(float(self.xp[a].mean()) if a.any() else 0.0)

    def _longitudinal(self):
        """Cavity, radiation and acceleration, once per turn. The shift of x keeps the oscillation around the new orbit unchanged."""
        g = self.ring
        slip, e0, p0 = g.slip(), g.energy_gev, g.p_gev
        if g.volt_mv > 0:
            old = self.dp
            if g.accel_mev and g.sin_phase() > SIN_MAX:                # the losses have caught up with the cavity: the ramp ends here
                g.accel_mev = 0.0
            loss = g.synchrotron_loss_mev() * 1e-3 if g.radiates else 0.0
            v, s, a = g.volt_mv * g.z * 1e-3, np.sign(slip), g._phase()
            # energy above that of the design particle; below transition the stable phase is a, above it pi - a: phi = 0 is always stable
            de = v * np.sin(a - s * self.phi) - (g.accel_mev * 1e-3 + loss)
            if loss:
                d = g.damping()
                lam = d["je"] * loss / e0
                de = de - lam * e0 * self.dp + e0 * np.sqrt(2 * lam) * d["dp"] * self.rng.standard_normal(len(self.dp))
            gain = g.accel_mev * 1e-3
            if gain:
                g.p_gev = float(np.sqrt(max((e0 + gain) ** 2 - g.mass_gev ** 2, 1e-12)))
            r = p0 / g.p_gev
            self.dp = np.maximum((self.dp + de * e0 / p0 ** 2) * r, -0.9)
            self.dp[~self.alive] = 0.0
            self.x += 1e3 * self.d_f * (self.dp - old) * self.alive
            if gain:
                self.xp *= r
                self.yp *= r
            if loss:
                self._damp(d)
        self.phi += 2 * np.pi * g.harmonic * slip * self.dp

    def _damp(self, d):
        for q, qp, b, turns, eq in ((self.x, self.xp, self.bx, d["turns_x"], d["emit_um"]), (self.y, self.yp, self.by, d["turns_y"], 0.0)):
            f = np.exp(-1 / turns)
            orbit = 1e3 * self.d_f * self.dp if q is self.x else 0.0
            n = np.sqrt(eq * (1 - f * f)) * self.rng.standard_normal((2, len(q)))
            q[:] = np.where(self.alive, orbit + (q - orbit) * f + np.sqrt(b) * n[0], 0.0)
            qp[:] = np.where(self.alive, qp * f + n[1] / np.sqrt(b), 0.0)

    def turns(self, n: int = 1):
        for _ in range(n * self.ring.cells):
            self.step_cell()

    def emittance(self, plane: str = "x") -> float:
        """rms emittance of the betatron motion (the dispersion part of x is taken out), at the middle of QF."""
        a, b = ((self.x - 1e3 * self.d_f * self.dp, self.xp) if plane == "x" else (self.y, self.yp))
        a, b = a[self.alive], b[self.alive]
        return float(np.sqrt(max(np.linalg.det(np.cov(a, b)), 0))) if len(a) > 2 else 0.0

    def measured_tune(self) -> float | None:
        """Fractional tune, 0 to 1, from the Fourier transform of the beam centre in the first turns (needs an offset beam and some 100
        turns). Position and angle together tell q from 1 - q."""
        if len(self.centroid) < 64:
            return None
        c = np.array(self.centroid[:4096]) - 1j * self.bx * np.array(self._cp[:4096])
        c = (c - c.mean()) * np.hanning(len(c))
        f = np.abs(np.fft.fft(c, 16 * len(c)))
        return float(np.argmax(f) / (16 * len(c)))
