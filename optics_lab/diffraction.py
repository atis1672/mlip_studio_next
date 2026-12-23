"""Wave optics: diffraction of a plane wave at an opening (Fresnel and Fraunhofer), and two- and many-beam interference. SI units.

The method follows the distance: the angular spectrum up to z = L^2/(N lambda) (L: window, N: points), one Fourier transform with
quadratic phases beyond it. Each of them would show false fringes on the other side of that limit."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.fft import fft2, fftshift, ifft2, ifftshift

from optics_lab.constants import C

SHAPES = ("circle", "slit", "double", "grating", "square", "gauss")


@dataclass
class Field:
    u: np.ndarray                              # complex amplitude, N x N, [y, x]
    side: float                                # width of the window, m
    method: str = "opening"

    @property
    def x(self) -> np.ndarray:
        n = self.u.shape[0]
        return (np.arange(n) - n // 2) * self.side / n

    @property
    def intensity(self) -> np.ndarray:
        return abs(self.u) ** 2

    def power(self) -> float:
        return float(self.intensity.sum() * (self.side / self.u.shape[0]) ** 2)

    def cut(self) -> np.ndarray:
        """Intensity along x through the centre."""
        return self.intensity[self.u.shape[0] // 2]


def opening(shape: str, size: float, gap: float = 0.0, count: int = 5, side: float = 5e-3, n: int = 512) -> Field:
    """Lit opening. size: diameter, slit width, side of the square or 1/e2 radius; gap: distance between slit centres.
    Pixels at the edge are lit in part (this keeps the size exact on a coarse grid)."""
    dx = side / n
    x = (np.arange(n) - n // 2) * dx
    if shape == "gauss":
        g = np.exp(-(x / size) ** 2)
        return Field(np.outer(g, g).astype(complex), side)

    def bar(c, w):
        return np.clip((w / 2 - abs(x - c)) / dx + 0.5, 0, 1)
    if shape == "circle":
        k = 8
        s = (np.arange(k) + 0.5) / k - 0.5
        a = np.zeros((n, n))
        for p in s:
            for q in s:
                a += (x[None, :] + p * dx) ** 2 + (x[:, None] + q * dx) ** 2 <= (size / 2) ** 2
        return Field((a / k ** 2).astype(complex), side)
    if shape == "square":
        return Field(np.outer(bar(0, size), bar(0, size)).astype(complex), side)
    m = {"slit": 1, "double": 2, "grating": max(2, count)}[shape]
    row = sum(bar((i - (m - 1) / 2) * gap, size) for i in range(m))
    tall = bar(0, 0.6 * side)
    return Field(np.outer(tall, row).astype(complex), side)


def fresnel_number(size: float, lam: float, z: float) -> float:
    """(size/2)^2/(lambda z)."""
    return (size / 2) ** 2 / (lam * z)


def limit(f: Field, lam: float) -> float:
    return f.side ** 2 / (f.u.shape[0] * lam)


def propagate(f: Field, lam: float, z: float) -> Field:
    """Field at the distance z in air."""
    n, dx = f.u.shape[0], f.side / f.u.shape[0]
    if z <= limit(f, lam):
        k = np.fft.fftfreq(n, dx)
        kz = np.sqrt(np.maximum(1 / lam ** 2 - k[None, :] ** 2 - k[:, None] ** 2, 0))
        return Field(ifft2(fft2(f.u) * np.exp(2j * np.pi * z * kz)), f.side, "spectrum")
    x, side = f.x, n * lam * z / f.side
    q = np.exp(1j * np.pi / (lam * z) * x ** 2)
    u = fftshift(fft2(ifftshift(f.u * q[None, :] * q[:, None]))) * dx * dx / (1j * lam * z)
    x2 = (np.arange(n) - n // 2) * side / n
    p = np.exp(1j * np.pi / (lam * z) * x2 ** 2)
    return Field(u * p[None, :] * p[:, None], side, "transform")


def fraunhofer(f: Field, lam: float, focal: float) -> Field:
    """Far field, in the focal plane of a lens."""
    n, dx = f.u.shape[0], f.side / f.u.shape[0]
    return Field(fftshift(fft2(ifftshift(f.u))) * dx * dx / (1j * lam * focal), n * lam * focal / f.side, "far")


def far_formula(shape: str, x, size: float, lam: float, z: float, gap: float = 0.0, count: int = 5) -> np.ndarray:
    """The textbook far-field pattern along x, 1 at the centre."""
    s = np.asarray(x, float) / (lam * z)
    if shape == "circle":
        from scipy.special import j1
        v = np.pi * size * s
        return np.where(abs(v) < 1e-9, 1.0, (2 * j1(np.where(v == 0, 1, v)) / np.where(v == 0, 1, v)) ** 2)
    if shape == "gauss":
        return np.exp(-2 * (np.pi * size * s) ** 2)
    one = np.sinc(size * s) ** 2
    m = {"double": 2, "grating": max(2, count)}.get(shape, 1)
    if m == 1:
        return one
    a = np.pi * gap * s
    many = np.where(abs(np.sin(a)) < 1e-9, 1.0, np.sin(m * a) / (m * np.where(np.sin(a) == 0, 1, np.sin(a))))
    return one * many ** 2


def airy_radius(size: float, lam: float, z: float) -> float:
    """First dark ring of a circular opening: 1.2197 lambda z/D."""
    return 1.2196698912665045 * lam * z / size


# --------------------------------------------------------------- interference
def two_beam(path, lam: float, coherence: float = np.inf, split: float = 0.5):
    """Outputs of a two-beam interferometer against the path difference; coherence: length at which the contrast is 1/e."""
    d = np.asarray(path, float)
    v = np.exp(-(d / coherence) ** 2) if np.isfinite(coherence) else 1.0
    k = 2 * split * (1 - split)
    bright = k * (1 + v * np.cos(2 * np.pi * d / lam))
    return bright, 1 - bright


def coherence_length(lam: float, width: float) -> float:
    """1/e coherence length of a Gaussian line with the full width (m) at half maximum."""
    return 2 * np.sqrt(np.log(2)) / np.pi * lam ** 2 / width


def rings(lam: float, distance: float, screen: float, n: int = 360, gap: float = 0.0, far: float = 1.0) -> np.ndarray:
    """Michelson rings of equal inclination: mirror gap, screen half-width seen from the distance far."""
    x = np.linspace(-screen, screen, n)
    r = np.hypot(x[None, :], x[:, None])
    return np.cos(2 * np.pi * (gap + distance) * np.cos(np.arctan(r / far)) / lam) ** 2


@dataclass(frozen=True)
class FabryPerot:
    """Two equal mirrors of reflectivity refl at the distance gap, index n between them; loss: part lost at each mirror."""
    refl: float
    gap: float
    n: float = 1.0
    loss: float = 0.0

    def coefficient(self) -> float:
        """4R/(1-R)^2: how fast the transmission falls beside a peak. Not the finesse."""
        return 4 * self.refl / (1 - self.refl) ** 2

    def finesse(self) -> float:
        """Distance of the peaks over their width: pi sqrt(R)/(1-R)."""
        return np.pi * np.sqrt(self.refl) / (1 - self.refl)

    def fsr(self, angle: float = 0.0) -> float:
        return C / (2 * self.n * self.gap * np.cos(angle))

    def peak(self) -> float:
        return ((1 - self.refl - self.loss) / (1 - self.refl)) ** 2

    def transmission(self, nu, angle: float = 0.0):
        return self.peak() / (1 + self.coefficient() * np.sin(2 * np.pi * np.asarray(nu) * self.n * self.gap * np.cos(angle) / C) ** 2)

    def photon_lifetime(self) -> float:
        return self.n * self.gap / (C * -np.log(self.refl))


def talbot(gap: float, lam: float) -> float:
    """A grating repeats its own picture after 2 d^2/lambda."""
    return 2 * gap ** 2 / lam
