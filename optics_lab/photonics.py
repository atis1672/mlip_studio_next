"""Guided and confined light, sources and detectors: step-index fibre, slab waveguide, directional coupler, ring resonator,
light-emitting and laser diodes, photodiode with noise and bit errors, photonic crystals in one and two dimensions. SI units."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import brentq

from optics_lab import materials as M
from optics_lab.constants import C, E, H, KB


# ----------------------------------------------------------------------- fibre
@dataclass(frozen=True)
class Fiber:
    """Step-index fibre with a fused-silica cladding. delta: relative index difference (n1^2 - n2^2)/(2 n1^2), the same at all
    wavelengths. Weakly guiding: LP modes."""
    core: float = 8.2e-6                       # diameter, m
    delta: float = 0.0036

    def indices(self, lam: float) -> tuple[float, float]:
        n2 = float(M.index("SiO2", lam * 1e6))
        return n2 / np.sqrt(1 - 2 * self.delta), n2

    def na(self, lam: float) -> float:
        n1, n2 = self.indices(lam)
        return float(np.sqrt(n1 ** 2 - n2 ** 2))

    def v(self, lam: float) -> float:
        return np.pi * self.core * self.na(lam) / lam

    def cutoff(self) -> float:
        """Wavelength above which only LP01 is guided (V = 2.4048), m; nan when it lies outside of the silica data."""
        try:
            return brentq(lambda x: self.v(x) - 2.404825557695773, 0.25e-6, 3.6e-6)
        except ValueError:
            return float("nan")

    def modes(self, lam: float) -> list[tuple[int, int, float]]:
        """(l, m, u) of the guided LP_lm modes, strongest guided first."""
        v, out = self.v(lam), []
        for order in range(int(v) + 2):
            f = _lp(order, v)
            u = np.linspace(1e-6, v * (1 - 1e-9), max(200, int(80 * v)))
            y = np.array([f(q) for q in u])
            k = 1
            for a, b, p, q in zip(u, u[1:], y, y[1:]):
                if p * q < 0:
                    out.append((order, k, brentq(f, a, b, xtol=1e-14)))
                    k += 1
            if k == 1 and order > 0:
                break
        return sorted(out, key=lambda m: m[2])

    def n_eff(self, lam: float, u: float) -> float:
        n1, _n2 = self.indices(lam)
        return float(np.sqrt(n1 ** 2 - (u * lam / (np.pi * self.core)) ** 2))

    def field(self, lam: float, order: int, u: float, r) -> np.ndarray:
        """Radial part of an LP mode; 1 at its largest."""
        from scipy.special import jv, kve
        x, w = 2 * np.abs(np.asarray(r, float)) / self.core, np.sqrt(self.v(lam) ** 2 - u ** 2)
        with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
            y = np.where(x <= 1, jv(order, u * x), jv(order, u) / kve(order, w) * kve(order, w * np.maximum(x, 1)) * np.exp(-w * (np.maximum(x, 1) - 1)))
        return y / np.abs(jv(order, u * np.linspace(0, 1, 400))).max()

    def core_power(self, lam: float, order: int, u: float) -> float:
        """Part of the power inside the core."""
        r = np.linspace(0, 12 * self.core, 24001)
        p = self.field(lam, order, u, r) ** 2 * r
        return float(p[r <= self.core / 2].sum() / p.sum())

    def mode_field_diameter(self, lam: float) -> float:
        """Petermann II, as in the data sheets, m."""
        u = self.modes(lam)[0][2]
        r = np.linspace(0, 15 * self.core, 60001)
        f = self.field(lam, 0, u, r)
        d = np.gradient(f, r)
        return float(2 * np.sqrt(2 * np.sum(f ** 2 * r) / np.sum(d ** 2 * r)))

    def marcuse(self, lam: float) -> float:
        """Marcuse's fit of the Gaussian that couples best: diameter, m."""
        v = self.v(lam)
        return self.core * (0.65 + 1.619 / v ** 1.5 + 2.879 / v ** 6)

    def _n01(self, lam: float) -> float:
        v = self.v(lam)
        f = _lp(0, v)
        top = min(v * (1 - 1e-12), 2.404825557695773 - 1e-12)
        return self.n_eff(lam, brentq(f, 1e-6, top, xtol=1e-15, rtol=1e-15))

    def group_index(self, lam: float) -> float:
        h = 2e-9
        return self._n01(lam) - lam * (self._n01(lam + h) - self._n01(lam - h)) / (2 * h)

    def dispersion(self, lam: float) -> float:
        """Chromatic dispersion of LP01, glass and waveguide together, ps/(nm km)."""
        h = 10e-9
        n = [self._n01(lam + k * h) for k in (-2, -1, 0, 1, 2)]
        d2 = (-n[0] + 16 * n[1] - 30 * n[2] + 16 * n[3] - n[4]) / (12 * h * h)
        return float(-lam / C * d2 * 1e6)


def _lp(order: int, v: float):
    """Characteristic function of the LP modes; zero at a guided mode. Free of poles."""
    from scipy.special import jv, kve

    def f(u):
        w = np.sqrt(max(v * v - u * u, 1e-24))
        return u * jv(order + 1, u) * kve(order, w) - w * kve(order + 1, w) * jv(order, u)
    return f


def gaussian_coupling(w1: float, w2: float, offset: float = 0.0, tilt: float = 0.0, gap: float = 0.0, lam: float = 1.55e-6) -> float:
    """Power that passes between two Gaussian modes (1/e2 radii w1, w2): offset and tilt (rad) across, gap along the axis."""
    x = np.linspace(-1, 1, 6001) * 6 * max(w1, w2, offset + w2)
    zr = np.pi * w1 ** 2 / lam
    w, inv = w1 * np.sqrt(1 + (gap / zr) ** 2), gap / (gap ** 2 + zr ** 2)
    a = np.exp(-(x / w) ** 2 + 1j * np.pi / lam * inv * x ** 2)
    b = np.exp(-((x - offset) / w2) ** 2 + 2j * np.pi / lam * tilt * x)
    c = np.exp(-(x / w2) ** 2)
    one = lambda p, q: abs(np.sum(p * np.conj(q))) ** 2 / (np.sum(abs(p) ** 2) * np.sum(abs(q) ** 2))  # noqa: E731
    return float(one(a, b) * one(a, c))


# ------------------------------------------------------------------- waveguides
def slab_modes(core: float, below: float, above: float, d: float, lam: float, pol: str = "TE") -> list[float]:
    """Effective indices of a slab of thickness d between two media, highest first."""
    lo, k0 = max(below, above), 2 * np.pi / lam
    if core <= lo:
        return []
    c1, c2 = ((core / below) ** 2, (core / above) ** 2) if pol == "TM" else (1.0, 1.0)

    def f(n, m):
        k = k0 * np.sqrt(max(core ** 2 - n ** 2, 1e-300))
        return k * d - m * np.pi - np.arctan(c1 * k0 * np.sqrt(max(n ** 2 - below ** 2, 0)) / k) - np.arctan(c2 * k0 * np.sqrt(max(n ** 2 - above ** 2, 0)) / k)
    out, a, b = [], lo * (1 + 1e-13), core * (1 - 1e-13)
    m = 0
    while f(a, m) > 0:
        out.append(brentq(f, a, b, args=(m,), xtol=1e-15, rtol=1e-15))
        m += 1
        if m > 500:
            break
    return out


def slab_field(core: float, below: float, above: float, d: float, lam: float, n: float, x, pol: str = "TE") -> np.ndarray:
    """E_y (TE) or H_y (TM) across the slab, which lies from 0 to d; 1 at its largest."""
    k0, x = 2 * np.pi / lam, np.asarray(x, float)
    k, g1, g2 = k0 * np.sqrt(core ** 2 - n ** 2), k0 * np.sqrt(n ** 2 - below ** 2), k0 * np.sqrt(n ** 2 - above ** 2)
    c = (core / below) ** 2 if pol == "TM" else 1.0
    inside = lambda q: np.cos(k * q) + c * g1 / k * np.sin(k * q)  # noqa: E731
    y = np.where(x < 0, np.exp(g1 * np.minimum(x, 0)), np.where(x <= d, inside(np.clip(x, 0, d)), inside(d) * np.exp(-g2 * np.maximum(x - d, 0))))
    return y / np.abs(inside(np.linspace(0, d, 600))).max()


def pair_modes(core: float, clad: float, d: float, gap: float, lam: float) -> tuple[float, float]:
    """Effective indices of the even and the odd TE mode of two equal slabs side by side."""
    k0 = 2 * np.pi / lam
    if core <= clad:
        raise ValueError("the core needs the higher index")

    def f(n, odd):
        k, g = k0 * np.sqrt(core ** 2 - n ** 2), k0 * np.sqrt(n ** 2 - clad ** 2)
        t = np.tanh(g * gap / 2)
        s = g / t if odd else g * t                                          # slope over value at the inner wall
        return -k * np.sin(k * d) + s * np.cos(k * d) + g * (np.cos(k * d) + s / k * np.sin(k * d))
    out = []
    for odd in (False, True):
        n = np.linspace(core * (1 - 1e-12), clad * (1 + 1e-12), 4000)
        y = np.array([f(q, odd) for q in n])
        i = np.nonzero(y[:-1] * y[1:] < 0)[0]
        if not len(i):
            raise ValueError("no guided odd mode: the guides are too thin or too close")
        out.append(brentq(f, n[i[0] + 1], n[i[0]], args=(odd,), xtol=1e-16, rtol=1e-15))
    return out[0], out[1]


def pair_field(core: float, clad: float, d: float, gap: float, lam: float, n: float, odd: bool, x) -> np.ndarray:
    """Field of the even or odd mode; the gap is centred at 0."""
    k0, a = 2 * np.pi / lam, np.abs(np.asarray(x, float))
    k, g = k0 * np.sqrt(core ** 2 - n ** 2), k0 * np.sqrt(n ** 2 - clad ** 2)
    h, t = gap / 2, np.tanh(g * gap / 2)
    s = g / t if odd else g * t
    inner = (np.exp(g * (np.minimum(a, h) - h)) + (-1 if odd else 1) * np.exp(-g * (np.minimum(a, h) + h))) / (1 + (-1 if odd else 1) * np.exp(-2 * g * h))
    mid = lambda q: np.cos(k * q) + s / k * np.sin(k * q)  # noqa: E731
    y = np.where(a < h, inner, np.where(a <= h + d, mid(np.clip(a - h, 0, d)), mid(d) * np.exp(-g * np.maximum(a - h - d, 0))))
    return (np.where(np.asarray(x) < 0, -y, y) if odd else y) / np.abs(mid(np.linspace(0, d, 400))).max()


def coupled_power(kappa: float, z, detuning: float = 0.0):
    """Power in the second guide; kappa and detuning (half the difference of the two propagation constants) in 1/m."""
    s = np.hypot(kappa, detuning)
    return (kappa / s) ** 2 * np.sin(s * np.asarray(z)) ** 2


@dataclass(frozen=True)
class Ring:
    """Ring resonator beside one guide, or between two (drop). k1, k2: part of the power that couples over."""
    radius: float = 10e-6
    group: float = 4.2                         # group index
    lam: float = 1.55e-6                       # a resonance lies here
    k1: float = 0.05
    k2: float = 0.0
    loss_db_cm: float = 3.0

    @property
    def length(self) -> float:
        return 2 * np.pi * self.radius

    def round_trip(self) -> float:
        """Amplitude left after one turn, without the couplers."""
        return 10 ** (-self.loss_db_cm * 100 * self.length / 20)

    def _p(self):
        return np.sqrt(1 - self.k1), np.sqrt(1 - self.k2), self.round_trip()

    def phase(self, lam):
        return 2 * np.pi * self.length * self.group * (1 / np.asarray(lam, float) - 1 / self.lam)

    def through(self, lam):
        r1, r2, a = self._p()
        e = r2 * a * np.exp(1j * self.phase(lam))
        return abs((r1 - e) / (1 - r1 * e)) ** 2

    def drop(self, lam):
        r1, r2, a = self._p()
        return (1 - r1 ** 2) * (1 - r2 ** 2) * a / abs(1 - r1 * r2 * a * np.exp(1j * self.phase(lam))) ** 2

    def inside(self, lam):
        """Power in the ring just behind the coupler, over the power in the guide."""
        r1, r2, a = self._p()
        return (1 - r1 ** 2) / abs(1 - r1 * r2 * a * np.exp(1j * self.phase(lam))) ** 2

    def fsr(self) -> float:
        """m (wavelength)."""
        return self.lam ** 2 / (self.group * self.length)

    def finesse(self) -> float:
        r1, r2, a = self._p()
        x = r1 * r2 * a
        return float(np.pi / (2 * np.arcsin(min((1 - x) / (2 * np.sqrt(x)), 1.0))))

    def q(self) -> float:
        return self.finesse() * self.lam / self.fsr()

    def critical(self) -> float:
        """Coupling k1 at which nothing is left behind the ring on resonance."""
        return 1 - (np.sqrt(1 - self.k2) * self.round_trip()) ** 2


# ---------------------------------------------------------------------- sources
GAPS = {"GaN": 3.42, "InGaN": 2.70, "AlGaInP": 1.95, "GaAs": 1.424, "InGaAsP13": 0.946, "InGaAsP15": 0.80}      # eV at 300 K


def gap_wavelength(ev: float) -> float:
    return H * C / (ev * E)


def led_spectrum(energy, gap: float, temperature: float = 300.0):
    """Spontaneous emission of a bulk semiconductor against the photon energy (eV), 1 at the peak."""
    kt = KB * temperature / E
    x = np.maximum(np.asarray(energy, float) - gap, 0) / kt
    return np.sqrt(2 * np.e * x) * np.exp(-x)


def led_width(temperature: float = 300.0) -> float:
    """Full width at half maximum of that spectrum, eV (1.795 kT)."""
    f = lambda x: np.sqrt(2 * np.e * x) * np.exp(-x) - 0.5  # noqa: E731
    return (brentq(f, 0.5, 5) - brentq(f, 1e-9, 0.5)) * KB * temperature / E


@dataclass(frozen=True)
class LaserDiode:
    lam: float = 1.31e-6
    threshold300: float = 10e-3                # A at 300 K
    t0: float = 60.0                           # K, characteristic temperature
    slope_eff: float = 0.35                    # external differential quantum efficiency
    d_factor: float = 2.5                      # GHz/sqrt(mA)
    k_factor: float = 0.3e-9                   # s

    def threshold(self, temperature: float = 300.0) -> float:
        return self.threshold300 * np.exp((temperature - 300) / self.t0)

    def power(self, current, temperature: float = 300.0):
        return np.maximum(np.asarray(current, float) - self.threshold(temperature), 0) * self.slope_eff * H * C / (self.lam * E)

    def resonance(self, current: float, temperature: float = 300.0) -> float:
        """Relaxation frequency, Hz."""
        return self.d_factor * 1e9 * np.sqrt(max(current - self.threshold(temperature), 0) * 1e3)

    def response(self, f, current: float, temperature: float = 300.0):
        """|H(f)|^2 of the direct modulation."""
        fr = self.resonance(current, temperature)
        g = self.k_factor * fr ** 2 + 2e9
        f = np.asarray(f, float)
        return fr ** 4 / ((fr ** 2 - f ** 2) ** 2 + (g * f / (2 * np.pi)) ** 2)

    def bandwidth(self, current: float, temperature: float = 300.0) -> float:
        """Frequency at which the response has fallen to one half, Hz."""
        fr = self.resonance(current, temperature)
        return brentq(lambda f: float(self.response(f, current, temperature)) - 0.5, 0.2 * fr, 6 * fr) if fr > 0 else 0.0


# -------------------------------------------------------------------- detectors
@dataclass(frozen=True)
class Detector:
    """Photodiode with a load or an amplifier of the given resistance. gain and excess: avalanche diode (F = gain^excess)."""
    lam: float = 1.55e-6
    eta: float = 0.8
    dark: float = 5e-9                         # A
    resistance: float = 1000.0                 # ohm
    bandwidth: float = 7e9                     # Hz
    temperature: float = 300.0
    gain: float = 1.0
    excess: float = 0.0

    def responsivity(self) -> float:
        """A/W at gain 1."""
        return self.eta * E * self.lam / (H * C)

    def current(self, power):
        return self.gain * self.responsivity() * np.asarray(power, float)

    def noise(self, power) -> np.ndarray:
        """(shot, thermal) rms noise current, A."""
        i = self.responsivity() * np.asarray(power, float) + self.dark
        return np.sqrt(2 * E * i * self.gain ** (2 + self.excess) * self.bandwidth), np.sqrt(4 * KB * self.temperature * self.bandwidth / self.resistance) * np.ones_like(i)

    def snr(self, power):
        """Signal over noise, in power."""
        s, t = self.noise(power)
        return self.current(power) ** 2 / (s ** 2 + t ** 2)

    def nep(self) -> float:
        """Noise equivalent power in the dark, W/sqrt(Hz)."""
        s, t = self.noise(0.0)
        return float(np.hypot(s, t) / np.sqrt(self.bandwidth) / (self.gain * self.responsivity()))

    def q(self, mean_power, extinction: float = np.inf):
        """Q factor of on-off keying with the mean power; extinction: ratio of the powers of one and zero."""
        p1 = 2 * np.asarray(mean_power, float) / (1 + 1 / extinction)
        p0 = p1 / extinction
        n1, n0 = np.hypot(*self.noise(p1)), np.hypot(*self.noise(p0))
        return (self.current(p1) - self.current(p0)) / (n1 + n0)

    def sensitivity(self, ber: float = 1e-9, extinction: float = np.inf) -> float:
        """Mean power that gives the bit error rate, W."""
        return 10 ** brentq(lambda x: np.log(max(bit_errors(float(self.q(10 ** x, extinction))), 1e-300)) - np.log(ber), -12, 1)


def bit_errors(q):
    from scipy.special import erfc
    return 0.5 * erfc(np.asarray(q, float) / np.sqrt(2))


def quantum_limit(ber: float) -> float:
    """Mean number of photons per bit that an ideal counter needs: 1/2 exp(-2 n) = ber."""
    return -np.log(2 * ber) / 2


def eye(detector: Detector, mean_power: float, bits: int = 400, extinction: float = np.inf, seed: int = 1, per_bit: int = 32) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Received current (A) of a random bit pattern, filtered to the detector's bandwidth at 1/0.7 times that bit rate.
    Returns (time in bits, current with noise, bits)."""
    g = np.random.default_rng(seed)
    b = g.integers(0, 2, bits)
    p1 = 2 * mean_power / (1 + 1 / extinction)
    p = np.repeat(np.where(b == 1, p1, p1 / extinction), per_bit).astype(float)
    t = (np.arange(len(p)) + 0.5) / per_bit
    f = np.fft.rfftfreq(len(p), 1 / per_bit)
    h = np.exp(-np.log(2) / 2 * (f / 0.7) ** 2)                               # Gaussian receiver filter, bandwidth 0.7 of the bit rate
    s = np.fft.irfft(np.fft.rfft(p) * h, len(p))
    shot, therm = detector.noise(np.maximum(s, 0))
    w = np.fft.irfft(np.fft.rfft(g.standard_normal(len(p))) * h, len(p))
    w /= np.sqrt(np.sum(h ** 2 * np.where((f == 0) | (f == f[-1]), 1, 2)) / len(p))      # unit variance behind the filter
    return t, detector.current(s) + np.hypot(shot, therm) * w, b


# ------------------------------------------------------------- photonic crystals
def stack_bloch(n1: float, n2: float, d1: float, d2: float, w) -> np.ndarray:
    """cos(K d) of an endless stack of two layers against the frequency w (rad/s); a gap where its size exceeds 1."""
    a, b = np.asarray(w, float) * n1 * d1 / C, np.asarray(w, float) * n2 * d2 / C
    return np.cos(a) * np.cos(b) - 0.5 * (n1 / n2 + n2 / n1) * np.sin(a) * np.sin(b)


def stack_field(n1: float, n2: float, d1: float, d2: float, pairs: int, lam: float, x: np.ndarray) -> np.ndarray:
    """Complex field at the places x (m, 0 = surface, sorted) when a wave of amplitude 1 falls from vacuum on a stack of n1, n2 pairs."""
    from optics_lab import thinfilm
    n = [1.0] + [n1, n2] * pairs + [1.0]
    edges = np.concatenate([[0.0], np.cumsum([d1, d2] * pairs)])
    k0 = 2 * np.pi / lam
    up, dn = 1.0 + 0j, complex(thinfilm.solve(n, [1e6 * d1, 1e6 * d2] * pairs, np.array([1e6 * lam]))["r"][0])
    place, out = np.searchsorted(edges, x, side="right"), np.empty(len(x), complex)
    for i, m in enumerate(n):
        z0 = edges[max(i - 1, 0)]
        here = place == i
        out[here] = up * np.exp(1j * k0 * m * (x[here] - z0)) + dn * np.exp(-1j * k0 * m * (x[here] - z0))
        if i < len(n) - 1:
            w = edges[i] - z0
            up, dn = up * np.exp(1j * k0 * m * w), dn * np.exp(-1j * k0 * m * w)
            e, h = up + dn, m * (up - dn)
            up, dn = (e + h / n[i + 1]) / 2, (e - h / n[i + 1]) / 2
    return out


def quarter_gap(n1: float, n2: float) -> float:
    """Width of the first gap of a quarter-wave stack over its middle frequency."""
    return 4 / np.pi * np.arcsin(abs(n1 - n2) / (n1 + n2))


@dataclass(frozen=True)
class Crystal:
    """Round rods (eps) in a background (back), square or triangular lattice of period 1; r: radius over period."""
    lattice: str = "triangular"
    r: float = 0.2
    eps: float = 12.0
    back: float = 1.0

    def vectors(self) -> tuple[np.ndarray, np.ndarray]:
        """Rows: lattice vectors, reciprocal vectors."""
        a = np.eye(2) if self.lattice == "square" else np.array([[np.sqrt(3) / 2, 0.5], [np.sqrt(3) / 2, -0.5]])
        return a, 2 * np.pi * np.linalg.inv(a).T

    def waves(self, cut: float = 7.2) -> np.ndarray:
        _a, b = self.vectors()
        k = np.arange(-12, 13)
        g = np.array([i * b[0] + j * b[1] for i in k for j in k])
        s = np.hypot(*g.T)
        return g[s <= cut * 2 * np.pi * (1 + 1e-9)]

    def fill(self) -> float:
        a, _b = self.vectors()
        return np.pi * self.r ** 2 / abs(np.linalg.det(a))

    def matrix(self, g: np.ndarray) -> np.ndarray:
        """Fourier coefficients eps(G - G') of the structure."""
        from scipy.special import j1
        d = np.hypot(g[:, None, 0] - g[None, :, 0], g[:, None, 1] - g[None, :, 1])
        x = np.where(d < 1e-9, 1.0, d * self.r)
        return np.where(d < 1e-9, self.fill() * self.eps + (1 - self.fill()) * self.back, 2 * self.fill() * (self.eps - self.back) * j1(x) / x)

    def corners(self) -> list[tuple[str, np.ndarray]]:
        _a, b = self.vectors()
        if self.lattice == "square":
            return [("Γ", np.zeros(2)), ("X", b[0] / 2), ("M", (b[0] + b[1]) / 2), ("Γ", np.zeros(2))]
        return [("Γ", np.zeros(2)), ("M", (b[0] + b[1]) / 2 if np.hypot(*(b[0] + b[1])) < 1.2 * np.hypot(*b[0]) else b[0] / 2), ("K", (b[0] - b[1]) / 3 if np.hypot(*(b[0] - b[1])) > 1.2 * np.hypot(*b[0]) else (2 * b[0] + b[1]) / 3), ("Γ", np.zeros(2))]

    def path(self, steps: int = 12) -> tuple[np.ndarray, np.ndarray, list[tuple[float, str]]]:
        """(k vectors, distance along the path, names of the corners with their distance)."""
        c = self.corners()
        ks, s, marks, at = [], [], [(0.0, c[0][0])], 0.0
        for (_n, p), (name, q) in zip(c, c[1:]):
            u = np.linspace(0, 1, steps, endpoint=False)
            ks += [p + (q - p) * v for v in u]
            s += list(at + u * np.hypot(*(q - p)))
            at += float(np.hypot(*(q - p)))
            marks.append((at, name))
        return np.array(ks + [c[-1][1]]), np.array(s + [at]), marks

    def solve(self, k, pol: str = "TM", bands: int = 8, vectors: bool = False, cut: float = 7.2):
        """Frequencies a/lambda of the lowest bands at a wave vector; TM: E along the rods, TE: H along the rods."""
        from scipy.linalg import eigh
        g = self.waves(cut)
        q = np.asarray(k, float) + g
        e = self.matrix(g)
        n = min(bands, len(g))
        if pol == "TM":
            a, b = np.diag(np.sum(q ** 2, 1)), e
        else:
            a, b = (q @ q.T) * np.linalg.inv(e), None
        r = eigh(a, b, subset_by_index=(0, n - 1), eigvals_only=not vectors)
        w = np.sqrt(np.maximum(r[0] if vectors else r, 0)) / (2 * np.pi)
        return (w, r[1], g) if vectors else w

    def bands(self, pol: str = "TM", bands: int = 8, steps: int = 12, cut: float = 7.2) -> np.ndarray:
        return np.array([self.solve(k, pol, bands, cut=cut) for k in self.path(steps)[0]])

    def field(self, k, band: int, x, y, pol: str = "TM") -> np.ndarray:
        """Complex field along the rods at the points (x, y)."""
        _w, v, g = self.solve(k, pol, band + 1, vectors=True)
        q = np.asarray(k, float) + g
        return np.tensordot(np.exp(1j * (np.multiply.outer(np.asarray(x), q[:, 0]) + np.multiply.outer(np.asarray(y), q[:, 1]))), v[:, band], axes=1)

    def inside(self, x, y) -> np.ndarray:
        """True inside a rod."""
        a, _b = self.vectors()
        p = np.stack([np.asarray(x), np.asarray(y)], -1) @ np.linalg.inv(a)
        out = np.zeros(p.shape[:-1], bool)
        for i in (0, 1):
            for j in (0, 1):
                d = (p - np.floor(p) - np.array([i, j])) @ a
                out |= np.hypot(d[..., 0], d[..., 1]) <= self.r
        return out


def gaps(w: np.ndarray, least: float = 0.005) -> list[tuple[int, float, float]]:
    """(band below, lower edge, upper edge) of the full gaps of a set of bands [k, band]."""
    return [(i + 1, float(w[:, i].max()), float(w[:, i + 1].min())) for i in range(w.shape[1] - 1) if w[:, i + 1].min() - w[:, i].max() > least * w[:, i].max()]
