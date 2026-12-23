"""Polarised light: Jones and Mueller matrices, Stokes vectors, Fresnel reflection, and electro-optic and magneto-optic devices."""
from __future__ import annotations

import numpy as np

from optics_lab import materials as M

X, Y = np.array([1, 0], complex), np.array([0, 1], complex)
LEFT, RIGHT = np.array([1, 1j]) / np.sqrt(2), np.array([1, -1j]) / np.sqrt(2)


def linear(angle: float) -> np.ndarray:
    return np.array([np.cos(angle), np.sin(angle)], complex)


def elliptic(psi: float, chi: float) -> np.ndarray:
    """Orientation psi of the long axis, ellipticity chi (-pi/4 right circular ... +pi/4 left circular)."""
    c, s = np.cos(psi), np.sin(psi)
    return np.array([[c, -s], [s, c]]) @ np.array([np.cos(chi), 1j * np.sin(chi)])


def rotation(a: float) -> np.ndarray:
    return np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]], complex)


def polarizer(angle: float) -> np.ndarray:
    v = linear(angle)
    return np.outer(v, v.conj())


def waveplate(delta: float, angle: float) -> np.ndarray:
    """Retarder: the fast axis at the angle; the slow component leaves with the phase +delta."""
    return rotation(angle) @ np.diag([1, np.exp(1j * delta)]) @ rotation(-angle)


def rotator(angle: float) -> np.ndarray:
    """Optical or Faraday rotation, counter-clockwise for angle > 0 (seen towards the source)."""
    return rotation(angle)


def stokes(e: np.ndarray) -> np.ndarray:
    a, b = e[..., 0], e[..., 1]
    k = np.conj(a) * b
    return np.stack([abs(a) ** 2 + abs(b) ** 2, abs(a) ** 2 - abs(b) ** 2, 2 * k.real, 2 * k.imag], -1)


_PAULI = np.array([[[1, 0], [0, 1]], [[1, 0], [0, -1]], [[0, 1], [1, 0]], [[0, -1j], [1j, 0]]])


def mueller(j: np.ndarray) -> np.ndarray:
    """Mueller matrix of a Jones matrix."""
    return np.array([[0.5 * np.trace(_PAULI[a] @ j @ _PAULI[b] @ j.conj().T).real for b in range(4)] for a in range(4)])


def ellipse(e: np.ndarray) -> tuple[float, float]:
    """(psi, chi) of the polarisation ellipse."""
    s0, s1, s2, s3 = stokes(e)
    return float(0.5 * np.arctan2(s2, s1)), float(0.5 * np.arcsin(np.clip(s3 / max(s0, 1e-300), -1, 1)))


def fresnel(n1: complex, n2: complex, angle: float) -> dict:
    """Amplitudes rs, rp, ts, tp and powers Rs, Rp, Ts, Tp at one surface; rp = (n2 cos1 - n1 cos2)/(...)."""
    c1 = np.cos(angle)
    c2 = np.sqrt(1 - (n1 * np.sin(angle) / n2) ** 2 + 0j)
    if (n2 * c2).imag < 0:
        c2 = -c2
    rs, rp = (n1 * c1 - n2 * c2) / (n1 * c1 + n2 * c2), (n2 * c1 - n1 * c2) / (n2 * c1 + n1 * c2)
    ts, tp = 2 * n1 * c1 / (n1 * c1 + n2 * c2), 2 * n1 * c1 / (n2 * c1 + n1 * c2)
    k = np.real(n1 * c1)
    return {"rs": rs, "rp": rp, "ts": ts, "tp": tp, "Rs": abs(rs) ** 2, "Rp": abs(rp) ** 2,
            "Ts": float(np.real(n2 * c2) / k * abs(ts) ** 2), "Tp": float(np.real(n2 * np.conj(c2)) / k * abs(tp) ** 2)}


def brewster(n1: float, n2: float) -> float:
    return float(np.arctan(n2 / n1))


# --------------------------------------------------------------------- devices
def half_wave_voltage(crystal: str, lam_um: float, ratio: float = 1.0) -> float:
    """V_pi of an intensity modulator (retardance pi). KDP, KD*P: longitudinal cell, field and light along z.
    LiNbO3: transverse cell, field along z, light across it; ratio = length / electrode distance."""
    lam = lam_um * 1e-6
    more = M.MATERIALS[crystal].more
    if "r63" in more:
        return lam / (2 * float(M.index(crystal, lam_um, 0)) ** 3 * more["r63"])
    no, ne = float(M.index(crystal, lam_um, 0)), float(M.index(crystal, lam_um, 1))
    return lam / (ratio * (ne ** 3 * more["r33"] - no ** 3 * more["r13"]))


def phase_voltage(lam_um: float, ratio: float) -> float:
    """V_pi of a LiNbO3 phase modulator (light polarised along z): the voltage that shifts the phase by pi."""
    return lam_um * 1e-6 / (ratio * float(M.index("LiNbO3", lam_um, 1)) ** 3 * M.MATERIALS["LiNbO3"].more["r33"])


def kerr_retardance(k: float, length: float, gap: float, volts: float) -> float:
    """2 pi K l E^2, with the Kerr constant K in m/V^2."""
    return 2 * np.pi * k * length * (volts / gap) ** 2


def kerr_half_wave(k: float, length: float, gap: float) -> float:
    return gap / np.sqrt(2 * k * length)


def faraday_angle(lam_um: float, field: float, length: float) -> float:
    return M.verdet_tgg(lam_um) * field * length


def mzm(volts, vpi: float, bias: float = 0.0, split: float = 0.5, push_pull: bool = True):
    """Field transmission of a Mach-Zehnder modulator. vpi takes the output from its maximum to its minimum; split: part of the
    power guided through arm 1 (0.5 gives full extinction); driven in one arm only, the output phase changes too (chirp)."""
    d = np.pi * np.asarray(volts, float) / vpi + bias
    a, b = (d / 2, -d / 2) if push_pull else (d, 0 * d)
    return split * np.exp(1j * a) + (1 - split) * np.exp(1j * b)


def sidebands(depth: float, orders: int = 6) -> np.ndarray:
    """Powers of the carrier and the side bands of a sinusoidal phase modulation: J_n(m)^2 for n = 0 ... orders."""
    from scipy.special import jv
    return jv(np.arange(orders + 1), depth) ** 2
