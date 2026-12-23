"""Second harmonic generation: phase matching in uniaxial and biaxial crystals, conversion with depletion, walk-off, acceptance.

One rule covers both kinds of crystal: a direction has a fast wave (small index) and a slow one. Type I: n_fast(2w) = n_slow(w);
type II: 2 n_fast(2w) = n_slow(w) + n_fast(w). In a negative uniaxial crystal these are ooe and eoe."""
from __future__ import annotations

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

from optics_lab import materials as M
from optics_lab.constants import C, EPS0


def direction(theta: float, phi: float) -> np.ndarray:
    return np.array([np.sin(theta) * np.cos(phi), np.sin(theta) * np.sin(phi), np.cos(theta)])


def indices(n: np.ndarray, theta: float, phi: float = 0.0) -> tuple[float, float]:
    """(fast, slow) index of the two waves in a direction, from the principal indices n = (nx, ny, nz)."""
    s = direction(theta, phi)
    e = 1 / np.asarray(n, float) ** 2
    # the two waves are the axes of the section of the index ellipsoid across s
    a = np.array([np.cos(theta) * np.cos(phi), np.cos(theta) * np.sin(phi), -np.sin(theta)])
    b = np.cross(s, a)
    m = np.array([[a @ (e * a), a @ (e * b)], [a @ (e * b), b @ (e * b)]])
    lo, hi = np.linalg.eigvalsh(m)
    return float(1 / np.sqrt(hi)), float(1 / np.sqrt(lo))


def mismatch(crystal: str, lam_um: float, kind: int, theta: float, phi: float = 0.0) -> float:
    """Index mismatch: n_fast(2w) - n_slow(w), or n_fast(2w) - (n_slow(w) + n_fast(w))/2; zero when matched."""
    f1, s1 = indices(M.principal(crystal, lam_um), theta, phi)
    f2, _s2 = indices(M.principal(crystal, lam_um / 2), theta, phi)
    return f2 - (s1 if kind == 1 else (s1 + f1) / 2)


def match(crystal: str, lam_um: float, kind: int = 1, plane: str = "theta", fixed: float = 0.0) -> float | None:
    """Angle of exact phase matching, rad: theta at a fixed phi, or (plane = 'phi') phi at a fixed theta. None: not possible."""
    def f(a):
        return mismatch(crystal, lam_um, kind, a, fixed) if plane == "theta" else mismatch(crystal, lam_um, kind, fixed, a)
    a = np.linspace(1e-4, np.pi / 2, 181)
    y = [f(v) for v in a]
    for p, q, u, v in zip(a, a[1:], y, y[1:]):
        if u == 0 or u * v < 0:
            return float(brentq(f, p, q, xtol=1e-12))
    return None


def cut(crystal: str, lam_um: float, kind: int = 1) -> tuple[float, float] | None:
    """(theta, phi) of a usual cut: KTP in the xy plane (theta = 90 degrees) or, if that fails, the xz plane; the others theta."""
    if len(M.MATERIALS[crystal].n2) == 3:
        p = match(crystal, lam_um, kind, "phi", np.pi / 2)
        if p is not None:
            return np.pi / 2, p
    t = match(crystal, lam_um, kind)
    return None if t is None else (t, 0.0)


def delta_k(crystal: str, lam_um: float, kind: int, theta: float, phi: float = 0.0) -> float:
    """k(2w) - k1 - k2, 1/m."""
    return 4 * np.pi / (lam_um * 1e-6) * mismatch(crystal, lam_um, kind, theta, phi)


def walk_off(crystal: str, lam_um: float, theta: float, phi: float = 0.0, slow: bool = False) -> float:
    """Angle between ray and wave normal of one wave in the plane of theta, rad."""
    n, h = M.principal(crystal, lam_um), 1e-5
    i = 1 if slow else 0
    a, b = indices(n, theta - h, phi)[i], indices(n, theta + h, phi)[i]
    return float(abs(np.arctan((b - a) / (2 * h) / indices(n, theta, phi)[i])))


def coherence_length(dk: float) -> float:
    return np.inf if dk == 0 else np.pi / abs(dk)


def drive(deff: float, intensity: float, lam_um: float, n1: float, n2: float) -> float:
    """1/m: the conversion is tanh^2(drive * length) when matched; intensity in W/m2, deff in m/V."""
    w = 2 * np.pi * C / (lam_um * 1e-6)
    return float(np.sqrt(2 * w ** 2 * deff ** 2 * intensity / (n1 ** 2 * n2 * C ** 3 * EPS0)))


def convert(gain: float, dk: float, length: float, points: int = 300) -> tuple[np.ndarray, np.ndarray]:
    """Part of the power in the second harmonic along the crystal, with depletion of the pump and any mismatch."""
    z = np.linspace(0, length, points)
    if gain * length < 1e-12:
        return z, np.zeros(points)

    def rhs(x, y):
        a, b = y[0] + 1j * y[1], y[2] + 1j * y[3]
        p = np.exp(1j * dk * length * x)
        da, db = 1j * gain * length * b * np.conj(a) * p, 1j * gain * length * a * a / p
        return [da.real, da.imag, db.real, db.imag]
    s = solve_ivp(rhs, (0, 1), [1, 0, 0, 0], method="DOP853", rtol=1e-9, atol=1e-12, t_eval=z / length)
    return z, s.y[2] ** 2 + s.y[3] ** 2


def acceptance(crystal: str, lam_um: float, kind: int, theta: float, phi: float, length: float, of: str = "theta") -> float:
    """Full width of the angle range (rad) in which the low-power conversion stays above one half."""
    def y(d):
        t, p = (theta + d, phi) if of == "theta" else (theta, phi + d)
        return np.sinc(delta_k(crystal, lam_um, kind, t, p) * length / (2 * np.pi)) ** 2 - 0.5
    out = []
    for s in (1, -1):
        d = 1e-6
        while y(s * d) > 0 and d < 0.5:
            d *= 1.15
        out.append(brentq(lambda v: y(s * v), d / 1.15, d) if y(s * d) <= 0 else d)
    return float(sum(out))
