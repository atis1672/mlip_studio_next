"""Materials and the energy loss, scattering and attenuation of particles in them (MeV, cm).

Sources: density, Z/A, radiation and nuclear interaction lengths: PDG "Atomic and nuclear properties of materials"; density
effect: Sternheimer, Berger & Seltzer (1984); photon attenuation: NIST X-Ray Mass Attenuation Coefficients (Hubbell & Seltzer).
Charged particles: Bethe formula with density effect and a restricted loss (harder knocks make their own electrons), below
about 1 MeV per nucleon bent towards the measured maximum; electrons: Berger-Seltzer / Moller."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from particle_lab.particles import CHARGE, ID, MASS, ME, P, beta_gamma, nucleons

K2 = 0.1535375             # 2 pi N_A r_e^2 m_e c^2, MeV cm2/g


@dataclass(frozen=True)
class Material:
    key: str
    rho: float             # g/cm3
    za: float              # Z/A
    z: float               # effective Z (for bremsstrahlung screening)
    i_ev: float            # mean excitation energy
    x0: float              # radiation length, g/cm2
    lam: float             # nuclear interaction length, g/cm2
    dens: tuple            # Sternheimer C, x0, x1, a, m
    n: float = 1.0         # refractive index (Cherenkov light), 1 = not transparent
    color: tuple = (90, 110, 140)
    low: float = 1.0       # height of the stopping-power maximum relative to water


_E = "0.01 0.015 0.02 0.03 0.04 0.05 0.06 0.08 0.1 0.15 0.2 0.3 0.4 0.5 0.6 0.8 1 1.25 1.5 2 3 4 5 6 8 10 15 20"
_MU = {
    "water": "5.329 1.673 .8096 .3756 .2683 .2269 .2059 .1837 .1707 .1505 .1370 .1186 .1061 .09687 .08956 .07865 .07072 .06323 .05754 .04942 .03969 .03403 .03031 .02770 .02429 .02219 .01941 .01813",
    "air": "5.120 1.614 .7779 .3538 .2485 .2080 .1875 .1662 .1541 .1356 .1233 .1067 .09549 .08712 .08055 .07074 .06358 .05687 .05175 .04447 .03581 .03079 .02751 .02522 .02225 .02045 .01810 .01705",
    "plastic": "2.219 .7738 .4363 .2640 .2183 .1986 .1870 .1725 .1624 .1448 .1322 .1147 .1027 .09379 .08672 .07615 .06847 .06123 .05573 .04777 .03822 .03261 .02889 .02626 .02278 .02060 .01763 .01620",
    "al": "26.23 7.955 3.441 1.128 .5685 .3681 .2778 .2018 .1704 .1378 .1223 .1042 .09276 .08445 .07802 .06841 .06146 .05496 .05006 .04324 .03541 .03106 .02836 .02655 .02437 .02318 .02195 .02168",
    "si": "33.89 10.34 4.464 1.436 .7012 .4385 .3207 .2228 .1835 .1448 .1275 .1082 .09614 .08748 .08077 .07082 .06361 .05688 .05183 .04480 .03678 .03240 .02967 .02788 .02574 .02462 .02352 .02338",
    "fe": "170.6 57.08 25.68 8.176 3.629 1.958 1.205 .5952 .3717 .1964 .1460 .1099 .09400 .08414 .07704 .06699 .05995 .05350 .04883 .04265 .03621 .03312 .03146 .03057 .02991 .02994 .03092 .03224",
}
_PB_E = "0.01 .0130352 .01303521 .015 .0152 .01520001 .0158608 .01586081 .02 .03 .04 .05 .06 .08 .0880045 .08800451 .1 .15 .2 .3 .4 .5 .6 .8 1 1.25 1.5 2 3 4 5 6 8 10 15 20"
_PB = "130.6 67.01 162.1 111.6 107.8 148.5 134.4 154.8 86.36 30.32 14.36 8.041 5.021 2.419 1.910 7.683 5.549 2.014 .9985 .4031 .2323 .1614 .1248 .0887 .07102 .05876 .05222 .04606 .04234 .04197 .04272 .04391 .04675 .04972 .05658 .06206"

MATERIALS = {m.key: m for m in (
    Material("vacuum", 1e-20, 0.5, 7, 85.7, 36.62, 90.1, (10.5961, 1.7418, 4.2759, .10914, 3.3994), 1.0, (18, 20, 30)),
    Material("air", 1.205e-3, 0.49919, 7.4, 85.7, 36.62, 90.1, (10.5961, 1.7418, 4.2759, .10914, 3.3994), 1.000273, (40, 60, 90), .90),
    Material("water", 1.0, 0.55509, 7.4, 75.0, 36.08, 83.3, (3.5017, .2400, 2.8004, .09116, 3.4773), 1.333, (40, 90, 170), 1.0),
    Material("plastic", 1.06, 0.53768, 5.7, 68.7, 43.79, 81.7, (3.2999, .1647, 2.5031, .16454, 3.2224), 1.59, (60, 130, 130), 1.05),
    Material("al", 2.699, 0.48181, 13, 166.0, 24.01, 107.2, (4.2395, .1708, 3.0127, .08024, 3.6345), 1.0, (120, 130, 145), .63),
    Material("si", 2.329, 0.49848, 14, 173.0, 21.82, 108.4, (4.4351, .2014, 2.8715, .14921, 3.2546), 1.0, (100, 100, 150), .73),
    Material("fe", 7.874, 0.46557, 26, 286.0, 13.84, 132.1, (4.2911, -.0012, 3.1531, .14680, 2.9632), 1.0, (150, 100, 80), .41),
    Material("pb", 11.35, 0.39575, 82, 823.0, 6.37, 199.6, (6.2018, .3776, 3.8073, .09359, 3.1608), 1.0, (105, 105, 118), .20),
)}
MKEYS = tuple(MATERIALS)
MID = {k: i for i, k in enumerate(MKEYS)}


def _mu_table(key):
    if key == "pb":
        return np.array(_PB_E.split(), float), np.array(_PB.split(), float)
    return np.array(_E.split(), float), np.array(_MU["air" if key == "vacuum" else key].split(), float)


_TAB = {k: _mu_table(k) for k in MKEYS}


def klein_nishina(e, za):
    """Compton mass attenuation coefficient, cm2/g."""
    a = np.maximum(np.asarray(e, float), 1e-4) / ME
    l2 = np.log1p(2 * a)
    s = (1 + a) / a ** 2 * (2 * (1 + a) / (1 + 2 * a) - l2 / a) + l2 / (2 * a) - (1 + 3 * a) / (1 + 2 * a) ** 2
    small = a < 0.02
    return 0.6022141 * 2 * np.pi * 0.07940788 * za * np.where(small, 4 / 3 * (1 - 2 * a), s)


def photon_mu(e, key):
    """(photoelectric, Compton, pair) mass attenuation coefficients, cm2/g. Their sum is the NIST total up to 20 MeV; Compton
    is Klein-Nishina, coherent scattering is counted with the photoelectric part, and above 20 MeV pair production goes to
    its high-energy limit 7/9 per radiation length."""
    e = np.atleast_1d(np.asarray(e, float))
    m = MATERIALS[key]
    te, tm = _TAB[key]
    tot = np.exp(np.interp(np.log(np.clip(e, te[0], 20.0)), np.log(te), np.log(tm)))
    tot = np.where(e < te[0], tm[0] * (te[0] / np.maximum(e, 1e-6)) ** 3, tot)
    kn = klein_nishina(e, m.za)
    rest1 = max(float(np.interp(1.0, te, tm) - klein_nishina(1.0, m.za)), 0.0)
    pe = np.where(e <= 1.022, np.maximum(tot - kn, 0.0), rest1 / np.maximum(e, 1.0))
    comp = np.where(e <= 1.022, np.minimum(kn, tot), kn)
    at20 = float(tm[-1] - klein_nishina(20.0, m.za) - rest1 / 20)
    top = 7 / 9 / m.x0
    pair = np.where(e <= 1.022, 0.0, np.where(e <= 20, np.maximum(tot - kn - pe, 0.0), top - (top - at20) * np.sqrt(20 / np.maximum(e, 20.0))))
    return pe, comp, pair


def density_effect(bg, m: Material):
    c, x0, x1, a, k = m.dens
    x = np.log10(np.maximum(bg, 1e-9))
    d = 2 * np.log(10) * x - c
    d = np.where(x < x1, d + a * np.maximum(x1 - x, 0) ** k, d)
    return np.where(x < x0, 0.0, d)


def heavy_tmax(t, mass):
    _b, g, _p = beta_gamma(t, mass)
    return 2 * ME * (g * g - 1) / (1 + 2 * g * ME / mass + (ME / mass) ** 2)


def charge2(t, key):
    """Square of the effective charge: a slow ion carries some of its electrons (helium: Ziegler; others: Barkas)."""
    z = abs(P[key].charge)
    if z <= 1:
        return np.ones_like(np.asarray(t, float))
    if key == "alpha":                                                 # Ziegler's fit for helium, energy in keV per nucleon
        x = np.log(np.clip(np.asarray(t, float) * 1000 / 4.0026, 1.0, 1e5))
        w = 0.2865 + 0.1266 * x - 0.001429 * x ** 2 + 0.02402 * x ** 3 - 0.01135 * x ** 4 + 0.001475 * x ** 5
        return 4 * (1 - np.exp(-np.clip(w, 0, 30))) * (1 + 0.0074 * np.exp(-(7.6 - x) ** 2)) ** 2
    b, _g, _p = beta_gamma(t, P[key].mass)
    return (z * (1 - np.exp(-125 * b * z ** (-2 / 3)))) ** 2


def heavy_loss(t, key, mat, tcut=np.inf):
    """Mean ionisation loss (MeV cm2/g) of a muon, pion, proton or ion through knocks below tcut."""
    m, mass = MATERIALS[mat], P[key].mass
    t = np.maximum(np.asarray(t, float), 1e-6)
    tp = t * MASS[ID["p"]] / mass                                      # proton of the same speed
    b, g, _p = beta_gamma(np.maximum(t, 0.6 * mass / 938.272), mass)   # Bethe is used down to 0.6 MeV per nucleon
    tm = heavy_tmax(np.maximum(t, 0.6 * mass / 938.272), mass)
    up = np.minimum(tcut, tm)
    i = m.i_ev * 1e-6
    s = 2 * K2 * m.za / b ** 2 * (0.5 * np.log(2 * ME * b * b * g * g * up / i ** 2) - b * b / 2 * (1 + up / tm) - density_effect(b * g, m) / 2)
    # below 0.6 MeV: through the maximum (water: about 820 MeV cm2/g near 0.08 MeV) down to the velocity-proportional part
    peak = 820.0 * m.low
    x = np.log(np.maximum(tp, 1e-5) / 0.08) / np.log(0.6 / 0.08)
    low = np.where(tp >= 0.08, peak * (np.maximum(s, 1.0) / peak) ** np.clip(x, 0, 1) ** 1.5, peak * np.sqrt(tp / 0.08))
    return charge2(t, key) * np.where(tp >= 0.6, np.maximum(s, 0.0), low)


def electron_loss(t, mat, tcut=np.inf):
    """Mean ionisation loss of an electron through knocks below tcut (at most half its energy), MeV cm2/g."""
    m = MATERIALS[mat]
    t = np.maximum(np.asarray(t, float), 1e-3)
    tau = t / ME
    b, g, _p = beta_gamma(t, ME)
    d = np.minimum(tcut, t / 2) / ME
    f = (-1 - b * b + np.log(np.maximum((tau - d) * d, 1e-30)) + tau / (tau - d)
         + (d * d / 2 + (2 * tau + 1) * np.log(1 - d / tau)) / g ** 2)
    return np.maximum(K2 * m.za / b ** 2 * (np.log(2 * (g + 1) / (m.i_ev * 1e-6 / ME) ** 2) + f - density_effect(b * g, m)), 0.05)


def brems_factor(t, z):
    """Radiation loss relative to the complete-screening value E/X0; below some tens of MeV screening is incomplete."""
    g = 1 + np.asarray(t, float) / ME
    return np.clip((np.log(2 * g) - 1 / 3) / (np.log(183 * z ** (-1 / 3)) + 1 / 18), 0.05, 1.0)


def radiation_loss(t, mat):
    m = MATERIALS[mat]
    return np.asarray(t, float) / m.x0 * brems_factor(t, m.z)


def mean_loss(t, key, mat):
    """Full mean energy loss dE/dx in MeV cm2/g."""
    if key in ("e-", "e+"):
        return electron_loss(t, mat) + radiation_loss(t, mat)
    return heavy_loss(t, key, mat)


def csda_range(t, key, mat):
    """Range in g/cm2 from the mean loss (continuous slowing down)."""
    e = np.geomspace(1e-3 * nucleons(key), t, 4000)
    f = 1 / mean_loss(e, key, mat)
    return float((0.5 * (f[1:] + f[:-1]) * np.diff(e)).sum())


def cherenkov(t, key, mat):
    """(threshold kinetic energy in MeV, angle in degrees or None, photons per cm between 300 and 600 nm); None if opaque."""
    m, mass, z = MATERIALS[mat], P[key].mass, abs(P[key].charge)
    if m.n <= 1.0 or mass == 0 or z == 0:
        return None
    thr = mass * (1 / np.sqrt(1 - 1 / m.n ** 2) - 1)
    b = float(beta_gamma(t, mass)[0])
    if b * m.n <= 1:
        return float(thr), None, 0.0
    c = 1 / (b * m.n)
    return float(thr), float(np.degrees(np.arccos(c))), float(2 * np.pi / 137.036 * z * z * (1 - c * c) * (1 / 300e-7 - 1 / 600e-7))


def charge_of(key):
    return CHARGE[ID[key]]
