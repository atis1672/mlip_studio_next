"""Light from electrons, by generation: bending magnet, undulator, multi-bend achromat ring, free-electron laser, plasma accelerator.

SI units inside; energies of electrons in GeV, of photons in keV, fields in T. Methods:
bending magnet: Schwinger's formulas; undulator: planar, on the axis, far field (Bessel factors), Gaussian beams for the brilliance, energy
spread after Tanaka and Kitamura (2009); ring: exact linear optics of one unit cell (thick gradient dipole, two quadrupoles), radiation
integrals, idealised end dipoles; free-electron laser: Pierce parameter, Ming Xie's fit for the 3D gain length, one-frequency 1D equations for
growth and saturation; plasma: 1D nonlinear quasi-static wake of a laser pulse, one electron in it, and the 3D scaling of Lu et al. (2007).
Left out: near field and undulator errors, intrabeam scattering, SASE spikes and tapering, 3D wakes and beam loading."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

C = 299792458.0
QE = 1.602176634e-19
ME = 9.1093837015e-31
EPS0 = 8.8541878128e-12
HBAR = 1.054571817e-34
MC2 = 0.51099895e-3                        # GeV
RE = 2.8179403262e-15                      # classical electron radius, m
ALPHA = 7.2973525693e-3
IA = 4 * np.pi * EPS0 * ME * C ** 3 / QE   # Alfven current, 17.045 kA
C_Q = 55 / (32 * np.sqrt(3)) * HBAR / (ME * C)
KEV_NM = 1.239841984                       # photon energy (keV) times wavelength (nm)


# ------------------------------------------------------------------------------------------------ bending magnet
def bend_radius(e_gev: float, b_t: float) -> float:
    return e_gev * 1e9 / (C * b_t)


def critical_kev(e_gev: float, b_t: float) -> float:
    return 1.5 * HBAR * (e_gev / MC2) ** 2 * b_t / ME / 1000


def g1(y) -> np.ndarray:
    """Universal function y * integral of K5/3 from y to infinity."""
    from scipy.special import kv
    y = np.atleast_1d(np.asarray(y, float))
    u, w = np.polynomial.laguerre.laggauss(40)
    # K5/3(x) = -2 K2/3'(x) - K1/3(x): the integral is 2 K2/3(y) - integral of K1/3, which is smooth enough for t^3 spacing near 0
    s, v = np.polynomial.legendre.leggauss(60)
    a = (s + 1) / 2
    near = np.where(y < 1, 1.0, 0.0)
    low = near * np.sum(v / 2 * 3 * a ** 2 * (1 - np.minimum(y, 1))[:, None] * kv(1 / 3, y[:, None] + (1 - np.minimum(y, 1))[:, None] * a ** 3), axis=1)
    top = np.maximum(y, 1)[:, None] + u
    high = np.sum(w * np.exp(u) * kv(1 / 3, top), axis=1)
    return y * (2 * kv(2 / 3, y) - low - high)


def bend_flux(e_gev: float, b_t: float, current: float, photon_kev) -> np.ndarray:
    """Photons / (s mrad 0.1 % bandwidth), all vertical angles."""
    y = np.asarray(photon_kev, float) / critical_kev(e_gev, b_t)
    return np.sqrt(3) / (2 * np.pi) * ALPHA * e_gev / MC2 * 1e-3 * current / QE * g1(y) * 1e-3


def bend_angle(e_gev: float, b_t: float, current: float, photon_kev: float, psi_mrad) -> tuple[np.ndarray, np.ndarray]:
    """Photons / (s mrad^2 0.1 % bandwidth) against the vertical angle: polarised in the plane of the ring, and across it."""
    from scipy.special import kv
    g = e_gev / MC2
    x2 = (g * np.asarray(psi_mrad, float) * 1e-3) ** 2
    y = photon_kev / critical_kev(e_gev, b_t)
    xi = y / 2 * (1 + x2) ** 1.5
    f = 3 * ALPHA / (4 * np.pi ** 2) * g * g * 1e-3 * current / QE * 1e-6 * y * y * (1 + x2) ** 2
    return f * kv(2 / 3, xi) ** 2, f * x2 / (1 + x2) * kv(1 / 3, xi) ** 2


def bend_pulse(e_gev: float, b_t: float, tau) -> np.ndarray:
    """Field of one electron on the axis (peak 1) against the angle tau = gamma * phi of the electron at emission."""
    q = np.asarray(tau, float) ** 2
    return (1 - q) / (1 + q) ** 3


def bend_time(e_gev: float, b_t: float, tau) -> np.ndarray:
    """Time (s) at which the observer sees what was sent out at tau."""
    g, tau = e_gev / MC2, np.asarray(tau, float)
    return bend_radius(e_gev, b_t) / (2 * C * g ** 3) * (tau + tau ** 3 / 3)


def ring_loss_mev(e_gev: float, rho: float) -> float:
    """Energy lost by one electron per turn in dipoles of radius rho (isomagnetic)."""
    return 4 * np.pi / 3 * RE / MC2 ** 3 * e_gev ** 4 / rho * 1000


# ----------------------------------------------------------------------------------------------------- undulator
def spread_factor(x) -> float:
    """Widening of the central cone by the energy spread, x = 2 pi n N sigma (Tanaka, Kitamura 2009); 1 without spread."""
    from scipy.special import erf
    x = float(x)
    if x < 1e-3:
        return 1.0
    return float(np.sqrt(2 * x * x / (-1 + np.exp(-2 * x * x) + np.sqrt(2 * np.pi) * x * erf(np.sqrt(2) * x))))


@dataclass
class Undulator:
    e_gev: float = 3.0
    period: float = 0.018                  # m
    k: float = 1.8                         # deflection parameter
    periods: int = 200
    current: float = 0.5                   # A
    emit: tuple = (328e-12, 8e-12)         # m rad: horizontal, vertical
    beta: tuple = (9.0, 2.0)               # m
    spread: float = 7.7e-4

    @property
    def gamma(self) -> float:
        return self.e_gev / MC2

    @property
    def length(self) -> float:
        return self.periods * self.period

    @property
    def field(self) -> float:
        return 2 * np.pi * ME * C * self.k / (QE * self.period)

    def gap(self) -> float:
        """Gap (m) of a hybrid NdFeB undulator that gives this field (Elleaume et al. 2000), nan outside 0.1 ... 1 periods."""
        d = 5.068 ** 2 - 4 * 1.52 * np.log(3.694 / self.field)
        g = (5.068 - np.sqrt(d)) / (2 * 1.52) if d >= 0 else np.nan
        return g * self.period if 0.1 <= g <= 1 else np.nan

    def wavelength(self, n: int = 1, theta: float = 0.0) -> float:
        return self.period / (2 * n * self.gamma ** 2) * (1 + self.k ** 2 / 2 + (self.gamma * theta) ** 2)

    def energy(self, n: int = 1, theta: float = 0.0) -> float:
        """Photon energy, keV."""
        return KEV_NM / (1e9 * self.wavelength(n, theta))

    def bessel(self, n: int) -> float:
        """F_n(K): strength of an odd harmonic on the axis."""
        from scipy.special import jv
        q = self.k ** 2 / 2
        x = n * self.k ** 2 / (4 + 2 * self.k ** 2)
        return float(n ** 2 * self.k ** 2 / (1 + q) ** 2 * (jv((n - 1) / 2, x) - jv((n + 1) / 2, x)) ** 2)

    def density(self, n: int = 1) -> float:
        """Photons / (s mrad^2 0.1 % bandwidth) on the axis, at the harmonic, for a beam without emittance and spread."""
        return ALPHA * self.periods ** 2 * self.gamma ** 2 * 1e-3 * self.current / QE * self.bessel(n) * 1e-6

    def spectrum(self, kev, harmonics=range(1, 12, 2)) -> np.ndarray:
        """The same against the photon energy: every harmonic with its (sin x / x)^2 line."""
        x = np.asarray(kev, float) / self.energy(1)
        return sum(self.density(n) * np.sinc(self.periods * (x - n)) ** 2 for n in harmonics)

    def cone(self, n: int = 1) -> tuple[float, float]:
        """Size (m) and divergence (rad) of the light of one electron, with the energy spread; their product is lambda / 4 pi without it."""
        lam, x = self.wavelength(n), 2 * np.pi * n * self.periods * self.spread
        return np.sqrt(2 * lam * self.length) / (4 * np.pi) * spread_factor(x / 4) ** (2 / 3), np.sqrt(lam / (2 * self.length)) * spread_factor(x)

    def flux(self, n: int = 1) -> float:
        """Photons / (s 0.1 % bandwidth) in the central cone at the harmonic."""
        return self.density(n) * 1e6 * 2 * np.pi * self.wavelength(n) / (2 * self.length)

    def source(self, n: int = 1) -> tuple[float, float, float, float]:
        """Size and divergence of electrons and light together: x, x', y, y' (m, rad)."""
        r, rp = self.cone(n)
        ex, ey = self.emit
        return tuple(float(np.hypot(a, b)) for a, b in ((np.sqrt(ex * self.beta[0]), r), (np.sqrt(ex / self.beta[0]), rp), (np.sqrt(ey * self.beta[1]), r), (np.sqrt(ey / self.beta[1]), rp)))

    def brilliance(self, n: int = 1) -> float:
        """Photons / (s mm^2 mrad^2 0.1 % bandwidth)."""
        return self.flux(n) / (4 * np.pi ** 2 * np.prod(self.source(n))) * 1e-12

    def coherent(self, n: int = 1) -> float:
        """Part of the light that is coherent across the beam."""
        return float((self.wavelength(n) / (4 * np.pi)) ** 2 / np.prod(self.source(n)))

    def power(self) -> float:
        """Radiated power, W."""
        return 2 * RE * MC2 * 1e9 / 3 * self.gamma ** 2 * (2 * np.pi * self.k / self.period) ** 2 / 2 * self.length * self.current


# ------------------------------------------------------------------------------------ ring of multi-bend achromats
# published natural emittances (pm): name, energy (GeV), achromats, dipoles in each, emittance, circumference (m), hybrid lattice?
PUBLISHED = [("ESRF 1994", 6.0, 32, 2, 3985, 844.4, False), ("MAX IV", 3.0, 20, 7, 328, 528, False), ("Sirius", 3.0, 20, 5, 250, 518.4, False),
             ("ESRF-EBS", 6.0, 32, 7, 133, 844.0, True), ("APS-U", 6.0, 40, 7, 41.5, 1103.6, True)]


def smallest_emittance(e_gev: float, theta: float, achromat: bool = False) -> float:
    """Theoretical minimum (m rad, Jx = 1) with dipoles of angle theta: free dispersion, or none in the straights (double bend)."""
    return C_Q * (e_gev / MC2) ** 2 * theta ** 3 / ((4 if achromat else 12) * np.sqrt(15))


def _slice(length, k, h):
    """Maps (x, x', delta) and (y, y') of a piece with quadrupole strength k (1/m^2, > 0 focuses in x) and curvature h."""
    def two(q):
        if abs(q) < 1e-12:
            return 1.0, length, 0.0, 1.0
        w = np.sqrt(abs(q))
        c, s = (np.cos(w * length), np.sin(w * length)) if q > 0 else (np.cosh(w * length), np.sinh(w * length))
        return c, s / w, (-w if q > 0 else w) * s, c
    q = k + h * h
    c, s, cp, sp = two(q)
    x = np.array([[c, s, h * (1 - c) / q if abs(q) > 1e-12 else h * length ** 2 / 2], [cp, sp, h * s], [0, 0, 1.0]])
    c, s, cp, sp = two(-k)
    return x, np.array([[c, s], [cp, sp]])


def _cell(parts, slices: int):
    """Periodic optics of a cell: tunes, s, beta x, beta y, dispersion along it and the radiation integrals I1 ... I5; None if unstable."""
    x, y = np.eye(3), np.eye(2)
    for p in parts:
        a, b = _slice(*p)
        x, y = a @ x, b @ y
    tunes, start = [], []
    for m in (x[:2, :2], y):
        c = np.trace(m) / 2
        if abs(c) >= 1:
            return None
        mu = np.arccos(c) if m[0, 1] > 0 else 2 * np.pi - np.arccos(c)
        a, b = (m[0, 0] - m[1, 1]) / (2 * np.sin(mu)), m[0, 1] / np.sin(mu)
        tunes.append(mu / (2 * np.pi))
        start.append(np.array([[b, -a], [-a, (1 + a * a) / b]]))
    d = np.append(np.linalg.solve(np.eye(2) - x[:2, :2], x[:2, 2]), 1.0)
    bx, by = start

    def curly(b, d):
        return b[1, 1] * d[0] ** 2 - 2 * b[0, 1] * d[0] * d[1] + b[0, 0] * d[1] ** 2
    s, rows, i = 0.0, [(0.0, bx[0, 0], by[0, 0], d[0])], np.zeros(5)
    for length, k, h in parts:
        n = slices if h else max(1, slices // 8)
        mx, my = _slice(length / n, k, h)
        for _ in range(n):
            h0, d0 = curly(bx, d), d[0]
            d = mx @ d
            bx, by, s = mx[:2, :2] @ bx @ mx[:2, :2].T, my @ by @ my.T, s + length / n
            if h:
                dm, hm = (d0 + d[0]) / 2, (h0 + curly(bx, d)) / 2
                i += length / n * np.array([h * dm, h * h, abs(h) ** 3, h * (h * h + 2 * k) * dm, abs(h) ** 3 * hm])
            rows.append((s, bx[0, 0], by[0, 0], d[0]))
    return tunes[0], tunes[1], np.array(rows).T, i


@dataclass(frozen=True)
class Achromat:
    """A ring of achromats with `bends` dipoles each; the two outer dipoles are half as long and strong as the others."""
    e_gev: float = 3.0
    achromats: int = 20
    bends: int = 7
    cell_m: float = 2.442                  # length of a unit cell
    dipole_m: float = 1.0
    tune_x: float = 0.265                  # phase advance of a unit cell / 2 pi
    tune_y: float = 0.0816
    circumference: float = 528.0
    quad_m: float = 0.15

    @property
    def angle(self) -> float:
        return 2 * np.pi / (self.achromats * (self.bends - 1))

    def parts(self, kq: float, kd: float) -> list:
        gap, end = (self.cell_m - self.dipole_m - 2 * self.quad_m) / 2, 0.05
        a = [(end, 0, 0), (self.quad_m, kq, 0), (gap - end, 0, 0)]
        return a + [(self.dipole_m, kd, self.angle / self.dipole_m)] + a[::-1]

    def strengths(self) -> tuple[float, float] | None:
        """Gradients (1/m^2) of quadrupole and dipole for the wanted phase advances."""
        return _strengths(self)

    def solve(self) -> dict | None:
        return _solve(self)


@lru_cache(maxsize=256)
def _strengths(a: Achromat):
    from scipy.optimize import fsolve

    def miss(v):
        r = _cell(a.parts(*v), 1)
        return (r[0] - a.tune_x, r[1] - a.tune_y) if r else (1.0, 1.0)
    scale = 1 / (a.quad_m * a.cell_m)
    for q in np.linspace(0.3, 8, 40) * scale:
        for d in np.linspace(0, 0.6, 9) * q * a.quad_m / a.dipole_m * 2:
            if a.parts(q, -d) and _cell(a.parts(q, -d), 1):
                v, _i, ok, _m = fsolve(miss, (q, -d), full_output=True)
                if ok == 1 and max(np.abs(miss(v))) < 1e-8:
                    return float(v[0]), float(v[1])
    return None


@lru_cache(maxsize=256)
def _solve(a: Achromat):
    v = _strengths(a)
    if v is None:
        return None
    nx, ny, rows, unit = _cell(a.parts(*v), 120)
    th, h = a.angle / 2, a.angle / a.dipole_m                               # outer dipoles: no dispersion on one side, best possible beta
    u = np.linspace(0, a.dipole_m / 2, 200)
    disp = h * u * u / 2
    mean = lambda y: float(np.sum((y[1:] + y[:-1]) / 2) * (u[1] - u[0]))  # noqa: E731
    outer = np.array([mean(h * disp), th * h, th * h * h, mean(h * (h * h + 2 * v[1]) * disp), th ** 4 * h / (4 * np.sqrt(15))])
    i = a.achromats * ((a.bends - 2) * unit + 2 * outer)
    g2 = (a.e_gev / MC2) ** 2
    if i[1] <= i[3] or 2 * i[1] + i[3] <= 0:
        return None
    return {"kq": v[0], "kd": v[1], "s": rows[0], "beta_x": rows[1], "beta_y": rows[2], "disp": rows[3], "emit": float(C_Q * g2 * i[4] / (i[1] - i[3])), "jx": float(1 - i[3] / i[1]),
            "loss_mev": float(2 / 3 * RE / MC2 ** 3 * a.e_gev ** 4 * i[1] * 1000), "alpha": float(i[0] / a.circumference), "spread": float(np.sqrt(C_Q * g2 * i[2] / (2 * i[1] + i[3]))),
            "field": a.e_gev * 1e9 / C * h, "gradient": v[1] * a.e_gev * 1e9 / C, "quad_gradient": v[0] * a.e_gev * 1e9 / C}


def coherent_part(photon_kev, emit_x: float, emit_y: float) -> np.ndarray:
    """Coherent part of the light for matched beams: (lambda/4pi)^2 / ((ex + lambda/4pi)(ey + lambda/4pi))."""
    e = KEV_NM * 1e-9 / np.asarray(photon_kev, float) / (4 * np.pi)
    return e * e / ((emit_x + e) * (emit_y + e))


# -------------------------------------------------------------------------------------------- free-electron laser
XIE = (0.45, 0.57, 0.55, 1.6, 3.0, 2.0, 0.35, 2.9, 2.4, 51.0, 0.95, 3.0, 5.4, 0.7, 1.9, 1140.0, 2.2, 2.9, 3.2)


@dataclass
class Fel:
    e_gev: float = 13.64
    current: float = 3000.0                # peak, A
    emit_n: float = 0.4e-6                 # normalised emittance, m rad
    spread: float = 1e-4
    beta: float = 28.0                     # m
    period: float = 0.03                   # m
    k: float = 3.5

    @property
    def gamma(self) -> float:
        return self.e_gev / MC2

    @property
    def wavelength(self) -> float:
        return self.period / (2 * self.gamma ** 2) * (1 + self.k ** 2 / 2)

    @property
    def size(self) -> float:
        return float(np.sqrt(self.emit_n / self.gamma * self.beta))

    @property
    def beam_power(self) -> float:
        return self.e_gev * 1e9 * self.current

    @property
    def rho(self) -> float:
        """Pierce parameter."""
        from scipy.special import jv
        x = self.k ** 2 / (4 + 2 * self.k ** 2)
        kjj = self.k * (jv(0, x) - jv(1, x))
        return float((self.current / (16 * IA) * kjj ** 2 / (self.gamma ** 3 * self.size ** 2 * (2 * np.pi / self.period) ** 2)) ** (1 / 3))

    @property
    def gain_1d(self) -> float:
        """Gain length of the power in one dimension, m."""
        return self.period / (4 * np.pi * np.sqrt(3) * self.rho)

    def losses(self) -> tuple[float, float, float]:
        """Diffraction, emittance and energy spread in Ming Xie's units."""
        g, lam = self.gain_1d, self.wavelength
        return g * lam / (4 * np.pi * self.size ** 2), g / self.beta * 4 * np.pi * self.emit_n / self.gamma / lam, 4 * np.pi * g / self.period * self.spread

    @property
    def gain(self) -> float:
        """Gain length of the power with the three effects above, m."""
        a, (d, e, g) = XIE, self.losses()
        return float(self.gain_1d * (1 + a[0] * d ** a[1] + a[2] * e ** a[3] + a[4] * g ** a[5] + a[6] * e ** a[7] * g ** a[8] + a[9] * d ** a[10] * g ** a[11] + a[12] * d ** a[13] * e ** a[14]
                                     + a[15] * d ** a[16] * e ** a[17] * g ** a[18]))

    @property
    def saturation(self) -> float:
        """Power at saturation, W."""
        return 1.6 * self.rho * (self.gain_1d / self.gain) ** 2 * self.beam_power

    @property
    def noise(self) -> float:
        """Power from which the shot noise starts, W: rho^2 c E / lambda."""
        return self.rho ** 2 * C * self.e_gev * 1e9 * QE / self.wavelength

    @property
    def saturation_length(self) -> float:
        return self.gain * float(np.log(9 * self.saturation / self.noise))


def fel_run(start: float, particles: int = 1024, zend: float = 16.0, step: float = 0.04, spread: float = 0.0, detune: float = 0.0, every: int = 2, seed: int = 1) -> dict:
    """The 1D equations of one frequency in Bonifacio's units: z in 1/(2 k_u rho), power in rho times the beam power, energy in rho gamma.

    start: power at z = 0 in these units. Returns z, power, bunching and the electrons (phase, energy) of every second step."""
    n = particles // 2
    th = (np.arange(n) + 0.5) / n * 2 * np.pi - np.pi
    th = np.concatenate([th, th])                                              # a quiet start: no bunching of its own
    p = np.zeros(2 * n)
    if spread:
        q = np.random.default_rng(seed).normal(0, spread, n)
        p = np.concatenate([q, -q])
    p = p + detune
    a = complex(np.sqrt(start))

    def rate(th, p, a):
        e = np.exp(1j * th)
        return p, -2 * np.real(a * e), np.mean(np.conj(e))
    out, z = [], 0.0
    steps = int(round(zend / step))
    for i in range(steps + 1):
        if i % every == 0:
            out.append((z, abs(a) ** 2, abs(np.mean(np.exp(-1j * th))), th.astype(np.float32), p.astype(np.float32), a))
        k1 = rate(th, p, a)
        k2 = rate(th + step / 2 * k1[0], p + step / 2 * k1[1], a + step / 2 * k1[2])
        k3 = rate(th + step / 2 * k2[0], p + step / 2 * k2[1], a + step / 2 * k2[2])
        k4 = rate(th + step * k3[0], p + step * k3[1], a + step * k3[2])
        th, p, a = (v + step / 6 * (x1 + 2 * x2 + 2 * x3 + x4) for v, x1, x2, x3, x4 in zip((th, p, a), k1, k2, k3, k4))
        z += step
    z, power, bunch, ths, ps, amp = zip(*out)
    return {"z": np.array(z), "power": np.array(power), "bunching": np.array(bunch), "theta": ths, "energy": ps, "field": np.array(amp)}


# -------------------------------------------------------------------------------------------------------- plasma
@dataclass
class Plasma:
    density: float = 1e24                  # electrons / m^3
    a0: float = 2.0                        # strength of the laser field
    laser: float = 0.8e-6                  # wavelength, m
    pulse: float = 30e-15                  # length of the pulse (FWHM of the intensity), s

    @property
    def kp(self) -> float:
        return float(np.sqrt(self.density * QE ** 2 / (EPS0 * ME)) / C)

    @property
    def wavelength(self) -> float:
        return 2 * np.pi / self.kp

    @property
    def critical(self) -> float:
        """Density above which the laser cannot enter, 1/m^3."""
        return EPS0 * ME / QE ** 2 * (2 * np.pi * C / self.laser) ** 2

    @property
    def gamma(self) -> float:
        """Lorentz factor of the wake: that of the laser pulse in the plasma."""
        return float(np.sqrt(self.critical / self.density))

    @property
    def field0(self) -> float:
        """Cold wave-breaking field m c omega_p / e, V/m."""
        return ME * C ** 2 * self.kp / QE

    @property
    def intensity(self) -> float:
        """Peak intensity of a linearly polarised pulse, W/m^2."""
        return EPS0 * C / 2 * (self.a0 * ME * C * 2 * np.pi * C / (self.laser * QE)) ** 2

    def envelope(self, x: np.ndarray) -> np.ndarray:
        """Mean of a^2 at the places x = kp (z - c t)."""
        t = np.asarray(x) / (self.kp * C)
        return self.a0 ** 2 / 2 * np.exp(-4 * np.log(2) * (t / self.pulse) ** 2)

    def wake(self, periods: float = 3.0, points: int = 4000, a2=None) -> dict:
        """1D wake behind the pulse: x = kp (z - c t), a2, potential, field / field0, density / density0."""
        front = 3 * self.pulse * C * self.kp
        shape = self.envelope if a2 is None else a2
        x = np.linspace(front, front - 2 * np.pi * periods * (1 + 0.3 * self.a0) - 2 * front, points)
        h = x[1] - x[0]

        def rate(x, phi, d):
            return d, 0.5 * ((1 + shape(x)) / (1 + phi) ** 2 - 1)
        phi, d, out = 0.0, 0.0, np.empty((points, 2))
        for i, q in enumerate(x):
            out[i] = phi, d
            k1 = rate(q, phi, d)
            k2 = rate(q + h / 2, phi + h / 2 * k1[0], d + h / 2 * k1[1])
            k3 = rate(q + h / 2, phi + h / 2 * k2[0], d + h / 2 * k2[1])
            k4 = rate(q + h, phi + h * k3[0], d + h * k3[1])
            phi, d = phi + h / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0]), d + h / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1])
        a = shape(x)
        return {"x": x[::-1], "a2": a[::-1], "phi": out[::-1, 0], "field": -out[::-1, 1], "density": (0.5 * ((1 + a) / (1 + out[:, 0]) ** 2 + 1))[::-1]}

    def ride(self, wake: dict, energy_gev: float = 0.05, steps: int = 4000, where: float | None = None) -> dict:
        """An electron put into the first wave behind the pulse: way (m), place x, energy (GeV), until it leaves the accelerating part."""
        x, f = wake["x"], wake["field"]
        g, gp = energy_gev / MC2 + 1, self.gamma
        bp = np.sqrt(1 - 1 / gp ** 2)
        behind = np.nonzero(x < -1.5 * self.pulse * C * self.kp)[0]
        phi = wake["phi"]
        low = next((i for i in behind[::-1] if 0 < i < len(x) - 1 and phi[i] <= phi[i - 1] and phi[i] <= phi[i + 1]), behind[0])     # back of the first wave
        pos = float(x[low]) + 0.05 if where is None else where
        out, tau, t, end = [], 0.0, 2 * gp ** 2 * 40 / steps, float(x[-1])
        h0 = None

        def rate(pos, g):
            a = float(np.interp(pos, x, wake["a2"]))
            b = np.sqrt(max(1 - (1 + a) / g ** 2, 0.0))
            return b - bp, -float(np.interp(pos, x, f)) * b
        for _ in range(steps * 20):
            a = float(np.interp(pos, x, wake["a2"]))
            h = g * (1 - bp * np.sqrt(max(1 - (1 + a) / g ** 2, 0.0))) - float(np.interp(pos, x, phi))
            h0 = h if h0 is None else h0
            out.append((tau / self.kp, pos, (g - 1) * MC2, h))
            if len(out) > 5 and rate(pos, g)[1] <= 0 or pos > end or pos < x[0]:
                break
            k1 = rate(pos, g)
            dt = min(t, 0.02 / max(abs(k1[0]), 1e-12), 0.05 * g / max(abs(k1[1]), 1e-9))
            k2 = rate(pos + dt / 2 * k1[0], g + dt / 2 * k1[1])
            k3 = rate(pos + dt / 2 * k2[0], g + dt / 2 * k2[1])
            k4 = rate(pos + dt * k3[0], g + dt * k3[1])
            pos += dt / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0])
            g = max(1.0, g + dt / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1]))
            tau += dt
        way, places, energy, h = np.array(out).T
        return {"way": way, "x": places, "energy": energy, "h": h}

    # three dimensions, a pulse that guides itself (Lu et al. 2007)
    @property
    def spot(self) -> float:
        return 2 * np.sqrt(self.a0) / self.kp

    @property
    def power(self) -> float:
        """Peak power (W) of a pulse with this a0 and spot."""
        return self.intensity * np.pi * self.spot ** 2 / 2

    @property
    def dephasing(self) -> float:
        return 4 / 3 * self.gamma ** 2 * np.sqrt(self.a0) / self.kp

    @property
    def depletion(self) -> float:
        return self.gamma ** 2 * C * self.pulse

    @property
    def gain_3d(self) -> float:
        """Energy gain (GeV) over the dephasing length: 2/3 a0 (omega/omega_p)^2 m c^2."""
        return 2 / 3 * self.a0 * self.gamma ** 2 * MC2
