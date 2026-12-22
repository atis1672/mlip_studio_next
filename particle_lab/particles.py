"""Particle data and kinematics. Units: MeV, cm, ns, tesla. Masses, lifetimes and widths: Particle Data Group."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

ME = 0.51099895            # electron mass, MeV
C = 29.9792458             # speed of light, cm/ns
AMU = 931.49410


@dataclass(frozen=True)
class Particle:
    key: str
    symbol: str
    mass: float            # MeV
    charge: int            # in units of e
    tau: float = 0.0       # mean life, ns; 0 = stable here
    kind: str = "hadron"   # lepton | photon | hadron
    color: tuple = (255, 255, 255)


P = {p.key: p for p in (
    Particle("e-", "e⁻", ME, -1, kind="lepton", color=(90, 170, 255)),
    Particle("e+", "e⁺", ME, 1, kind="lepton", color=(255, 95, 95)),
    Particle("gamma", "γ", 0.0, 0, kind="photon", color=(255, 225, 90)),
    Particle("mu-", "μ⁻", 105.6583755, -1, 2196.98, "lepton", (110, 255, 150)),
    Particle("mu+", "μ⁺", 105.6583755, 1, 2196.98, "lepton", (170, 255, 110)),
    Particle("pi-", "π⁻", 139.57039, -1, 26.033, "hadron", (200, 130, 255)),
    Particle("pi+", "π⁺", 139.57039, 1, 26.033, "hadron", (255, 130, 230)),
    Particle("p", "p", 938.27209, 1, kind="hadron", color=(255, 165, 70)),
    Particle("alpha", "α", 3727.3794, 2, kind="hadron", color=(255, 120, 60)),
    Particle("C12", "¹²C", 11174.863, 6, kind="hadron", color=(120, 230, 230)),
    Particle("K-", "K⁻", 493.677, -1, 12.38, "hadron", (90, 220, 200)),
    Particle("K+", "K⁺", 493.677, 1, 12.38, "hadron", (90, 220, 200)),
    Particle("nu", "ν", 0.0, 0, kind="lepton", color=(120, 125, 140)),
    Particle("n", "n", 939.56542, 0, kind="hadron", color=(180, 180, 190)),
)}
KEYS = tuple(P)
ID = {k: i for i, k in enumerate(KEYS)}
MASS = np.array([P[k].mass for k in KEYS])
CHARGE = np.array([P[k].charge for k in KEYS], float)
TAU = np.array([P[k].tau for k in KEYS])
COLOR = np.array([P[k].color for k in KEYS])
BEAMS = ("p", "e-", "e+", "gamma", "mu-", "mu+", "pi+", "pi-", "alpha", "C12")       # what can be shot at a target


def nucleons(key: str) -> int:
    return {"alpha": 4, "C12": 12}.get(key, 1)


def beta_gamma(t, m):
    """(beta, gamma, momentum in MeV) of kinetic energy t and mass m > 0."""
    g = 1.0 + np.asarray(t, float) / m
    b2 = 1.0 - 1.0 / g ** 2
    return np.sqrt(np.maximum(b2, 0.0)), g, m * np.sqrt(np.maximum(g * g - 1.0, 0.0))


def max_transfer(key: str, t: float, target_mass: float) -> float:
    """Largest kinetic energy (MeV) the particle can give a free nucleus/atom at rest in one elastic collision."""
    m = P[key].mass
    if m == 0:                                                 # a photon scattered straight back
        return 2 * t * t / (target_mass + 2 * t)
    e, p2 = t + m, t * (t + 2 * m)
    return 2 * target_mass * p2 / (m * m + target_mass ** 2 + 2 * target_mass * e)


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-300)


def turn(d, cos_t, phi):
    """Unit vectors d turned by the polar angle (given as its cosine) at azimuth phi around their own direction."""
    d = np.asarray(d, float)
    ref = np.zeros_like(d)
    small = np.abs(d[..., 2]) < 0.9
    ref[..., 2], ref[..., 0] = np.where(small, 1.0, 0.0), np.where(small, 0.0, 1.0)
    u = unit(np.cross(ref, d))
    v = np.cross(d, u)
    s = np.sqrt(np.maximum(1 - cos_t ** 2, 0))
    return unit(cos_t[..., None] * d + s[..., None] * (np.cos(phi)[..., None] * u + np.sin(phi)[..., None] * v))


def isotropic(n, rng):
    z, f = rng.uniform(-1, 1, n), rng.uniform(0, 2 * np.pi, n)
    s = np.sqrt(1 - z * z)
    return np.column_stack([s * np.cos(f), s * np.sin(f), z])


def boost(p4, beta):
    """Four-vectors (E, px, py, pz) from a frame moving with velocity beta (n x 3) to the laboratory."""
    p4, beta = np.atleast_2d(p4).astype(float), np.atleast_2d(beta).astype(float)
    b2 = (beta ** 2).sum(1)
    g = 1 / np.sqrt(np.maximum(1 - b2, 1e-300))
    bp = (beta * p4[:, 1:]).sum(1)
    k = np.where(b2 > 0, (g - 1) / np.maximum(b2, 1e-300), 0.0)
    out = np.empty_like(p4)
    out[:, 0] = g * (p4[:, 0] + bp)
    out[:, 1:] = p4[:, 1:] + beta * (k * bp + g * p4[:, 0])[:, None]
    return out


def two_body(parent4, m1, m2, rng, directions=None):
    """Decay of n parents (four-vectors) into two bodies of masses m1, m2; returns their four-vectors in the laboratory."""
    parent4 = np.atleast_2d(parent4)
    m = np.sqrt(np.maximum(parent4[:, 0] ** 2 - (parent4[:, 1:] ** 2).sum(1), 0))
    q = np.sqrt(np.maximum((m ** 2 - (m1 + m2) ** 2) * (m ** 2 - (m1 - m2) ** 2), 0)) / (2 * m)
    d = isotropic(len(m), rng) if directions is None else directions
    a = np.column_stack([np.sqrt(q * q + m1 ** 2), d * q[:, None]])
    b = np.column_stack([np.sqrt(q * q + m2 ** 2), -d * q[:, None]])
    v = parent4[:, 1:] / parent4[:, :1]
    return boost(a, v), boost(b, v)
