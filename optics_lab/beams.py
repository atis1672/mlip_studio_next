"""Rays and Gaussian beams: ABCD matrices, propagation of q, beam quality M2, Gouy phase, two-mirror resonators. SI units."""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

from optics_lab.constants import C


@dataclass(frozen=True)
class Element:
    """One element: ABCD matrix from a medium of index n1 to one of index n2; length > 0 for a stretch of space."""
    kind: str                                   # space, lens, mirror, slab, surface, grin
    m: np.ndarray
    length: float = 0.0
    n1: float = 1.0
    n2: float = 1.0
    value: float = 0.0                          # focal length, radius ..., for the picture


def space(d: float, n: float = 1.0) -> Element:
    return Element("space", np.array([[1.0, d], [0.0, 1.0]]), d, n, n)


def lens(f: float) -> Element:
    return Element("lens", np.array([[1.0, 0.0], [-1 / f, 1.0]]), value=f)


def mirror(r: float) -> Element:
    """A curved mirror, unfolded: concave for r > 0 (a lens of f = r/2)."""
    return Element("mirror", np.array([[1.0, 0.0], [-2 / r, 1.0]]), value=r)


def surface(n1: float, n2: float, r: float = np.inf) -> Element:
    """Surface between two media; r > 0 when its centre lies behind it."""
    return Element("surface", np.array([[1.0, 0.0], [(n1 - n2) / (n2 * r) if np.isfinite(r) else 0.0, n1 / n2]]), 0.0, n1, n2, r)


def slab(n: float, d: float) -> list[Element]:
    return [surface(1.0, n), space(d, n), surface(n, 1.0)]


def thick_lens(n: float, r1: float, r2: float, d: float) -> list[Element]:
    return [surface(1.0, n, r1), space(d, n), surface(n, 1.0, r2)]


def grin(n0: float, g: float, d: float) -> list[Element]:
    """Rod with n(r) = n0 (1 - g^2 r^2/2), in steps short enough for the picture; its matrix is exact."""
    k = max(2, int(np.ceil(g * d / 0.1)))
    h = d / k
    step = Element("space", np.array([[np.cos(g * h), np.sin(g * h) / g], [-g * np.sin(g * h), np.cos(g * h)]]), h, n0, n0)
    return [surface(1.0, n0)] + [step] * k + [surface(n0, 1.0)]


def matrix(system) -> np.ndarray:
    m = np.eye(2)
    for e in system:
        m = e.m @ m
    return m


# ---------------------------------------------------------------------- beams
def rayleigh(w0: float, lam: float, m2: float = 1.0, n: float = 1.0) -> float:
    return np.pi * n * w0 ** 2 / (lam * m2)


def q_start(w0: float, lam: float, z: float = 0.0, m2: float = 1.0) -> complex:
    """q at the distance z behind a waist w0 (in air)."""
    return z - 1j * rayleigh(w0, lam, m2)


def step(q: complex, m: np.ndarray) -> complex:
    return (m[0, 0] * q + m[0, 1]) / (m[1, 0] * q + m[1, 1])


def spot(q, lam: float, m2: float = 1.0, n: float = 1.0):
    """1/e2 radius of the intensity."""
    return np.sqrt(lam * m2 / (np.pi * n * np.imag(1 / np.asarray(q))))


def curvature(q) -> float:
    k = np.real(1 / q)
    return float(1 / k) if abs(k) > 1e-15 else np.inf


@dataclass
class Trace:
    z: np.ndarray                               # along the axis, m
    w: np.ndarray                               # beam radius, m
    gouy: np.ndarray                            # accumulated Gouy phase, rad
    marks: list                                 # (z, element) of everything that is not empty space
    waists: list                                # (z, w0, zR) of the waists that lie inside a stretch of space
    q: complex                                  # behind the last element


def trace(system, w0: float, lam: float, m2: float = 1.0, z0: float = 0.0, points: int = 60) -> Trace:
    """Follows a beam that has its waist w0 at the distance z0 before the first element."""
    q, z, psi = q_start(w0, lam, z0, m2), 0.0, np.arctan(z0 / rayleigh(w0, lam, m2))
    zs, ws, gs, marks, waists = [0.0], [float(spot(q, lam, m2))], [psi], [], []
    for e in system:
        if e.length == 0:
            marks.append((z, e))
            q = step(q, e.m)
            continue
        if e.m[1, 0] == 0:                      # homogeneous medium
            s = np.linspace(0, e.length, points)
            qq = q + s
            zr = -q.imag
            if q.real < 0 < q.real + e.length:
                waists.append((z - q.real, float(np.sqrt(lam * m2 * zr / (np.pi * e.n1))), zr))
            zs += list(z + s[1:])
            ws += list(spot(qq[1:], lam, m2, e.n1))
            gs += list(psi + np.arctan(qq.real[1:] / zr) - np.arctan(q.real / zr))
            psi = gs[-1]
            q = q + e.length
        else:                                   # graded-index step: phase from the matrix
            psi += float(np.angle(e.m[0, 0] + e.m[0, 1] / q))
            q = step(q, e.m)
            zs.append(z + e.length)
            ws.append(float(spot(q, lam, m2, e.n1)))
            gs.append(psi)
        z += e.length
    return Trace(np.array(zs), np.array(ws), np.array(gs), marks, waists, q)


def focus(f: float, w: float, lam: float, m2: float = 1.0) -> tuple[float, float]:
    """(distance, waist) behind a lens hit by a collimated beam of radius w (its waist is at the lens)."""
    zr = rayleigh(w, lam, m2)
    return f / (1 + (f / zr) ** 2), w * f / np.hypot(f, zr)


def irradiance(power: float, w: float) -> float:
    """Peak intensity of a Gaussian beam, W/m2."""
    return 2 * power / (np.pi * w ** 2)


# ----------------------------------------------------------------- resonators
@dataclass(frozen=True)
class Resonator:
    """Two mirrors (concave: r > 0, flat: inf) at the distance length."""
    length: float
    r1: float
    r2: float
    lam: float

    @property
    def g(self) -> tuple[float, float]:
        return 1 - self.length / self.r1, 1 - self.length / self.r2

    def stable(self) -> bool:
        p = self.g[0] * self.g[1]
        return 0 < p < 1 or self.confocal()

    def round_trip(self) -> np.ndarray:
        """From mirror 1 (just after the reflection) back to the same place."""
        return matrix([space(self.length), mirror(self.r2), space(self.length), mirror(self.r1)])

    def mode(self) -> dict | None:
        """Waist, its distance from mirror 1, spots on both mirrors: from the q that repeats itself; None when unstable."""
        a, b, c, d = self.round_trip().ravel()
        if abs(a + d) >= 2 or abs(b) < 1e-15 * self.length:
            return self._confocal() if self.confocal() else None
        inv = (d - a) / (2 * b) + 1j * np.sqrt(4 - (a + d) ** 2) / (2 * abs(b))
        q = 1 / inv
        w0 = float(np.sqrt(self.lam * -q.imag / np.pi))
        return {"w0": w0, "z0": abs(float(q.real)) if abs(q.real) < 1e-12 else float(-q.real), "w1": float(spot(q, self.lam)), "w2": float(spot(q + self.length, self.lam)), "zr": float(-q.imag)}

    def confocal(self) -> bool:
        return abs(self.g[0]) < 1e-9 and abs(self.g[1]) < 1e-9

    def _confocal(self) -> dict:
        w = float(np.sqrt(self.lam * self.length / np.pi))
        return {"w0": w / np.sqrt(2), "z0": self.length / 2, "w1": w, "w2": w, "zr": self.length / 2}

    def fsr(self) -> float:
        return C / (2 * self.length)

    def transverse_spacing(self) -> float:
        """Distance in frequency between neighbouring transverse modes, Hz."""
        g1, g2 = self.g
        return self.fsr() * float(np.arccos(np.clip(np.sign(g1 or g2 or 1) * np.sqrt(max(g1 * g2, 0)), -1, 1))) / np.pi


# ------------------------------------------------------------- typed systems
def parse_system(text: str) -> list[Element]:
    """'100; f50; 200' = 100 mm of air, a lens of 50 mm, 200 mm. Also: R200 a mirror (radius 200 mm), n1.52x10 a plate of index
    1.52 and 10 mm, g1.6x0.05x30 a graded-index rod (index, g in 1/mm, length)."""
    out: list[Element] = []
    for part in re.split(r"[;\n|]+", text.replace(",", ".")):
        s = part.strip().lower().replace(" ", "").replace("mm", "")
        if not s:
            continue
        m = re.fullmatch(r"([a-z]*)=?([-+\d.e]+)(?:[x*]([\d.e+-]+))?(?:[x*]([\d.e+-]+))?", s)
        try:
            kind, a, b, c = m[1], float(m[2]), m[3] and float(m[3]), m[4] and float(m[4])
            if kind == "" and a >= 0 and b is None:
                out.append(space(a * 1e-3))
            elif kind == "f" and a and b is None:
                out.append(lens(a * 1e-3))
            elif kind == "r" and a and b is None:
                out.append(mirror(a * 1e-3))
            elif kind == "n" and a >= 1 and b and c is None:
                out += slab(a, b * 1e-3)
            elif kind == "g" and a >= 1 and b and c:
                out += grin(a, b * 1e3, c * 1e-3)
            else:
                raise ValueError(part)
        except (TypeError, ValueError):
            raise ValueError(part.strip()) from None
    if not out:
        raise ValueError(text)
    return out
