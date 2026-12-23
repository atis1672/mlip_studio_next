"""Lasers: rate equations of three- and four-level media, threshold and output, relaxation oscillations, active and passive
Q-switching, mode locking. SI units; numbers of atoms and photons in the whole mode volume.

The photon number is followed through its logarithm: it spans some fifteen powers of ten and can never become negative."""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

from optics_lab.constants import C, H
from optics_lab.materials import LASERS


@dataclass(frozen=True)
class Laser:
    medium: str = "Nd:YAG"
    crystal: float = 0.01                      # length, m
    spot: float = 200e-6                       # 1/e2 radius of mode and pump in the crystal, m
    cavity: float = 0.15                       # optical length between the mirrors, m
    out: float = 0.05                          # transmission of the output mirror
    loss: float = 0.02                         # other losses per round trip
    pump: float = 5.0                          # pump power, W
    eff: float = 0.8                           # part of the pump photons that reach the upper level

    @property
    def data(self) -> dict:
        return LASERS[self.medium]

    @property
    def levels(self) -> int:
        return self.data["levels"]

    @property
    def area(self) -> float:
        return np.pi * self.spot ** 2 / 2

    @property
    def hv(self) -> float:
        return H * C / (self.data["lam"] * 1e-6)

    @property
    def hvp(self) -> float:
        return H * C / (self.data["pump"] * 1e-6)

    @property
    def round_trip(self) -> float:
        return 2 * self.cavity / C

    def mirror_loss(self) -> float:
        return -np.log(1 - self.out)

    def gamma(self) -> float:
        """Logarithmic loss of the light per round trip."""
        return self.mirror_loss() + self.loss

    def photon_life(self) -> float:
        return self.round_trip / self.gamma()

    def kappa(self) -> float:
        """Rate of stimulated emission per inverted atom and photon."""
        return 2 * self.data["sigma"] / (self.area * self.round_trip)

    def inversion_threshold(self) -> float:
        return self.gamma() * self.area / (2 * self.data["sigma"])

    def atoms(self) -> float:
        """Active ions in the mode volume (they matter in a three-level medium)."""
        return self.data["density"] * self.area * self.crystal

    def rate(self, power: float | None = None) -> float:
        """Atoms lifted per second."""
        return self.eff * (self.pump if power is None else power) / self.hvp

    def threshold(self) -> float:
        """Pump power at threshold, W."""
        up = self.inversion_threshold() if self.levels == 4 else (self.atoms() + self.inversion_threshold()) / 2
        return up / self.data["tau"] * self.hvp / self.eff

    def ratio(self) -> float:
        return self.pump / self.threshold()

    def slope(self) -> float:
        return self.eff * self.hv / self.hvp * self.mirror_loss() / self.gamma()

    def output(self, power: float | None = None) -> float:
        """Steady output power, W; zero below threshold."""
        return max(0.0, self.slope() * ((self.pump if power is None else power) - self.threshold()))

    def relaxation(self) -> float:
        """Frequency of the relaxation oscillation (four levels), Hz; 0 when it is overdamped."""
        r, t, tc = self.ratio(), self.data["tau"], self.photon_life()
        w2 = (r - 1) / (t * tc) - (r / (2 * t)) ** 2
        return float(np.sqrt(w2) / (2 * np.pi)) if r > 1 and w2 > 0 else 0.0

    def power_of(self, photons):
        """Power through the output mirror for a photon number inside."""
        return self.hv * np.asarray(photons) / self.photon_life() * self.mirror_loss() / self.gamma()

    # ------------------------------------------------------------- time
    def switch_on(self, t_end: float | None = None, points: int = 1500) -> dict:
        """The pump starts at t = 0: spikes, relaxation oscillation, steady state. n in units of the threshold inversion."""
        nth, tc, tau, k = self.inversion_threshold(), self.photon_life(), self.data["tau"], self.kappa()
        t_end = t_end or 5 * tau
        rp = self.rate()
        if self.levels == 4:
            def dn(n, ph):
                return rp - n / tau - k * n * ph

            def upper(n):
                return n
            n0 = 0.0
        else:
            nt = self.atoms()

            def dn(n, ph):
                return 2 * rp * min(1.0, max(0.0, (nt - n) / (0.01 * nt))) - (nt + n) / tau - 2 * k * n * ph

            def upper(n):
                return (nt + n) / 2
            n0 = -nt

        def rhs(_t, y):
            ph = np.exp(np.clip(y[1], -30.0, 200.0))                       # below: no light at all
            n = y[0] * nth
            return [dn(n, ph) / nth, (y[0] - 1) / tc + k * max(upper(n), 0.0) / ph if y[1] > -30 else k * max(upper(n), 0.0) / ph]
        s = solve_ivp(rhs, (0, t_end), [n0 / nth, 0.0], method="Radau", rtol=1e-6, atol=1e-8, dense_output=True)
        if not s.success:
            raise RuntimeError(s.message)
        t = np.union1d(np.linspace(0, t_end, points), s.t)
        y = s.sol(t)
        ph = np.exp(y[1])
        return {"t": t, "n": y[0], "photons": ph, "power": self.power_of(ph)}

    def stored(self, hold: float) -> float:
        """Inversion over threshold after pumping for the time hold with the cavity blocked."""
        x = self.ratio() * (1 - np.exp(-hold / self.data["tau"]))
        if self.levels == 3:                                               # starts from -N
            nt, nth = self.atoms() / self.inversion_threshold(), 1.0
            end = 2 * self.rate() * self.data["tau"] / self.inversion_threshold() - nt
            x = min(end + (-nt - end) * np.exp(-hold / self.data["tau"]), nt) / nth
        return float(x)

    def _pulse(self, x0: float, closed, points: int, extra: float) -> dict:
        """Integrates photons against the remaining inversion; closed(x): loss of an absorber in units of gamma."""
        g, tc, nth = (1 if self.levels == 4 else 2), self.photon_life(), self.inversion_threshold()
        u0 = np.log(1 / nth)                                               # one photon

        def rhs(_t, y):
            ph = np.exp(min(y[1], 50.0))
            return [-g * ph * y[0], y[0] - 1 - closed(y[0])]

        def over(_t, y):
            return y[1] - u0 + 1e-9 if y[0] < 1 else 1.0
        over.terminal, over.direction = True, -1
        net = x0 - 1 - closed(x0)
        s = solve_ivp(rhs, (0, 40 + 80 / max(net, 1e-3) + extra), [x0, u0], method="Radau", rtol=1e-8, atol=1e-10, dense_output=True, events=over)
        if not s.success:
            raise RuntimeError(s.message)
        top = s.t[int(np.argmax(s.y[1]))]
        fine = np.linspace(max(0, top - 25 / max(net, 0.2)), min(s.t[-1], top + 25), 4 * points)
        ph = np.exp(s.sol(fine)[1])
        k = int(np.argmax(ph))
        half = ph[k] / 2
        i, j = np.nonzero(ph[:k + 1] < half)[0], np.nonzero(ph[k:] < half)[0]
        lo = np.interp(half, ph[i[-1]:i[-1] + 2], fine[i[-1]:i[-1] + 2]) if len(i) else fine[0]
        hi = np.interp(-half, -ph[k + j[0] - 1:k + j[0] + 1], fine[k + j[0] - 1:k + j[0] + 1]) if len(j) else fine[-1]
        a, b = max(0.0, fine[k] - 8 * (hi - lo)), min(s.t[-1], fine[k] + 10 * (hi - lo))
        t = np.linspace(a, b, points)
        y = s.sol(t)
        photons = nth * np.exp(y[1])
        xf = max(0.0, float(s.y[0][-1]))
        return {"t": (t - fine[k]) * tc, "n": y[0], "photons": photons, "power": self.power_of(photons), "x0": x0, "xf": xf, "peak": float(self.power_of(nth * ph[k])),
                "width": float((hi - lo) * tc), "delay": float(fine[k] * tc), "inside": float(np.trapezoid(np.exp(s.sol(fine)[1]), fine) * nth)}

    def q_switch(self, hold: float, points: int = 900) -> dict:
        """Active Q-switching: pump for the time hold with high loss, then open the cavity at once."""
        x0 = self.stored(hold)
        if x0 <= 1:
            raise ValueError("below threshold")
        p = self._pulse(x0, lambda x: 0.0, points, 0.0)
        p["energy"] = self.pulse_energy(p["x0"], p["xf"])
        return p

    def pulse_energy(self, x0: float, xf: float) -> float:
        """Energy through the output mirror, J: one photon for each step down of the inversion."""
        g = 1 if self.levels == 4 else 2
        return self.hv * (x0 - xf) / g * self.inversion_threshold() * self.mirror_loss() / self.gamma()

    def passive(self, t0: float, cross: float, excited: float = 0.0, points: int = 900) -> dict:
        """Passive Q-switching with a saturable absorber of small-signal transmission t0. cross: its cross section times the
        area ratio, over that of the medium; excited: part of the absorption that stays when it is bleached."""
        q0 = -2 * np.log(t0) / self.gamma()                                # round trip, in units of gamma
        x0, g = 1 + q0, (1 if self.levels == 4 else 2)

        start = 1.001 * x0                                                 # the pump lifts it slightly above

        def loss(x):
            return q0 * ((1 - excited) * (max(x, 1e-300) / start) ** (cross / g) + excited)
        p = self._pulse(start, loss, points, 2e4)
        p["energy"] = self.hv * p["inside"] * self.mirror_loss() / self.gamma()
        need = p["x0"] * self.inversion_threshold()
        p["period"] = float(-self.data["tau"] * np.log(1 - (p["x0"] - p["xf"]) / (self.ratio() - p["xf"]))) if self.levels == 4 and self.ratio() > p["x0"] else None
        p["need"] = need
        return p


def residual(x0: float) -> float:
    """Inversion left after a giant pulse: x0 - xf = ln(x0/xf), in units of the threshold."""
    return brentq(lambda x: x0 - x - np.log(x0 / x), 1e-300, 1 - 1e-12) if x0 > 1 else x0


def giant_peak(x0: float) -> float:
    """Largest photon number in units of the threshold inversion: x0 - 1 - ln x0 (four levels)."""
    return x0 - 1 - np.log(x0)


def best_coupling(laser: Laser) -> float:
    """Transmission of the output mirror that gives the most power (four levels)."""
    g0 = laser.rate() * laser.data["tau"] * 2 * laser.data["sigma"] / laser.area      # round-trip gain without light
    if laser.levels != 4 or g0 <= laser.loss:
        return 0.0
    return float(1 - np.exp(-(np.sqrt(g0 * laser.loss) - laser.loss)))


# ---------------------------------------------------------------- mode locking
def modes(count: int, shape: str = "flat") -> tuple[np.ndarray, np.ndarray]:
    """(numbers, amplitudes) of the modes; gauss: half of the largest intensity over a quarter of the modes."""
    m = np.arange(count) - (count - 1) / 2
    return m, np.ones(count) if shape == "flat" else np.exp(-2 * np.log(2) * (m / (count / 4)) ** 2)


def train(count: int, shape: str = "flat", locked: float = 1.0, periods: float = 2.0, points: int = 4000, seed: int = 1) -> tuple[np.ndarray, np.ndarray]:
    """Intensity of the sum of the modes against time in round trips; locked: 1 all in phase, 0 random phases."""
    m, a = modes(count, shape)
    ph = np.random.default_rng(seed).uniform(-np.pi, np.pi, count) * (1 - locked)
    t = np.linspace(-periods / 2, periods / 2, points)
    return t, abs(np.exp(2j * np.pi * np.outer(t, m)) @ (a * np.exp(1j * ph))) ** 2 / (a ** 2).sum()


def fwhm(x, y) -> float:
    """Full width at half maximum of the highest peak (of equal ones the most central)."""
    top = np.nonzero(y >= (1 - 1e-9) * np.max(y))[0]
    k = int(top[np.argmin(abs(top - len(y) / 2))])
    h = y[k] / 2
    i, j = k, k
    while i > 0 and y[i] > h:
        i -= 1
    while j < len(y) - 1 and y[j] > h:
        j += 1
    lo = x[i] + (h - y[i]) / (y[i + 1] - y[i]) * (x[i + 1] - x[i]) if y[i] < h else x[i]
    hi = x[j - 1] + (h - y[j - 1]) / (y[j] - y[j - 1]) * (x[j] - x[j - 1]) if y[j] < h else x[j]
    return float(hi - lo)


PRODUCT = {"gauss": 2 * np.log(2) / np.pi, "sech": (2 * np.arccosh(np.sqrt(2)) / np.pi) ** 2}      # 0.4413, 0.3148


__all__ = ["Laser", "best_coupling", "fwhm", "giant_peak", "modes", "replace", "residual", "train", "PRODUCT"]
