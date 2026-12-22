"""Collisions and decays in a simple collider detector: tracks in a solenoid field, smeared measurements, invariant mass.

The kinematics is exact (relativistic Breit-Wigner mass, two- and three-step decays, boosts, helices); the production is a
toy: transverse momentum, rapidity and the soft tracks around it are drawn from simple shapes, and rates are not cross
sections. The detector is a barrel tracker with resolution s(pT)/pT = a pT + b (in quadrature), an electromagnetic
calorimeter, and muons that are seen outside. Lengths in metres, energies in GeV here."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from particle_lab.particles import ID, KEYS, MASS, P, two_body, unit

GEV = 1e-3


@dataclass(frozen=True)
class Process:
    key: str
    label: str
    mass: float                # GeV
    width: float               # GeV
    daughters: tuple
    window: tuple              # mass range of the histogram, GeV
    pt: float                  # typical transverse momentum, GeV
    background: float          # background events per signal event inside the window
    ctau: float = 0.0          # m (flight before the decay)
    chain: float = 0.0         # mass of the pair of intermediate particles (H -> Z Z*)


PROCESSES = {p.key: p for p in (
    Process("z_mumu", "Z → μ⁺μ⁻", 91.1876, 2.4952, ("mu+", "mu-"), (60, 120), 12, 0.1),
    Process("z_ee", "Z → e⁺e⁻", 91.1876, 2.4952, ("e+", "e-"), (60, 120), 12, 0.1),
    Process("h_gg", "H → γγ", 125.2, 0.0041, ("gamma", "gamma"), (105, 145), 25, 3.0),
    Process("h_4mu", "H → ZZ* → 4μ", 125.2, 0.0041, ("mu+", "mu-", "mu+", "mu-"), (80, 170), 25, 0.5, 0.0, 91.1876),
    Process("jpsi", "J/ψ → μ⁺μ⁻", 3.0969, 9.26e-5, ("mu+", "mu-"), (2.6, 3.6), 9, 0.8),
    Process("upsilon", "Υ → μ⁺μ⁻", 9.4604, 5.4e-5, ("mu+", "mu-"), (8.5, 10.5), 8, 1.0),
    Process("phi", "φ → K⁺K⁻", 1.01946, 4.249e-3, ("K+", "K-"), (0.99, 1.06), 4, 1.5),
    Process("kshort", "K⁰ₛ → π⁺π⁻", 0.497611, 0.0, ("pi+", "pi-"), (0.42, 0.58), 3, 0.8, 0.026844),
    Process("lambda", "Λ → p π⁻", 1.115683, 0.0, ("p", "pi-"), (1.08, 1.18), 4, 0.8, 0.0789),
)}


@dataclass
class Detector:
    b: float = 2.0             # tesla, along the beam (z)
    r_in: float = 0.05         # first tracking layer, m
    r_track: float = 1.1       # outer radius of the tracker
    r_cal: float = 1.5         # outer radius of the calorimeter
    half_z: float = 2.6
    res_a: float = 3e-4        # pT resolution: a * pT (GeV) ...
    res_b: float = 0.008       # ... and b (scattering)
    ecal_s: float = 0.05       # s(E)/E = s/sqrt(E) + c in quadrature
    ecal_c: float = 0.007
    eta_max: float = 1.6


def breit_wigner(m0, w, n, rng, lo, hi):
    """Masses from a relativistic Breit-Wigner in m^2 between lo and hi."""
    if w <= 0:
        return np.full(n, m0)
    a, b = (np.arctan((x * x - m0 * m0) / (m0 * w)) for x in (lo, hi))
    return np.sqrt(np.maximum(m0 * m0 + m0 * w * np.tan(rng.uniform(a, b, n)), 0))


def p4_from(pt, eta, phi, m):
    px, py, pz = pt * np.cos(phi), pt * np.sin(phi), pt * np.sinh(eta)
    return np.column_stack([np.sqrt(px ** 2 + py ** 2 + pz ** 2 + m * m), px, py, pz])


def _mass(p4sum):
    return np.sqrt(np.maximum(p4sum[..., 0] ** 2 - (p4sum[..., 1:] ** 2).sum(-1), 0))


def generate(proc: Process, n: int, rng, signal=None):
    """Four-vectors of the daughters (n x k x 4, GeV), decay points (n x 3, m), and which events are signal."""
    lo, hi = proc.window
    md = [MASS[ID[d]] * GEV for d in proc.daughters]
    sig = rng.random(n) < 1 / (1 + proc.background) if signal is None else np.full(n, bool(signal))
    flat = lo * (hi / lo) ** rng.random(n) if proc.key not in ("h_gg", "jpsi", "upsilon") else None
    if flat is None:                                                    # falling spectrum of random pairs
        k = 3.0 / (hi - lo) * (1.0 if proc.key == "h_gg" else 0.4)
        flat = lo - np.log(1 - rng.random(n) * (1 - np.exp(-k * (hi - lo)))) / k
    m = np.where(sig, breit_wigner(proc.mass, proc.width, n, rng, max(lo, sum(md) * 1.001), hi), np.maximum(flat, sum(md) * 1.001))
    pt = rng.gamma(2.0, proc.pt / 2, n)
    y = np.clip(rng.normal(0, 0.8, n), -2, 2)
    phi = rng.uniform(0, 2 * np.pi, n)
    mt = np.sqrt(m * m + pt * pt)
    par = np.column_stack([mt * np.cosh(y), pt * np.cos(phi), pt * np.sin(phi), mt * np.sinh(y)])
    vert = np.zeros((n, 3))
    if proc.ctau:
        p3 = par[:, 1:]
        vert = p3 / m[:, None] * rng.exponential(proc.ctau, n)[:, None]
        vert[~sig] = 0
    if len(md) == 4:
        m1 = np.minimum(breit_wigner(proc.chain, 2.4952, n, rng, 40.0, 110.0), m - 14)
        m2 = 12 + rng.random(n) ** 0.7 * np.maximum(m - m1 - 12.5, 0.1)
        a, b = two_body(par, m1, m2, rng)
        out = [*two_body(a, md[0], md[1], rng), *two_body(b, md[2], md[3], rng)]
    else:
        out = list(two_body(par, md[0], md[1], rng))
    return np.stack(out, 1), vert, sig


def measure(p4, proc: Process, det: Detector, rng):
    """What the detector gives back: smeared four-vectors, and whether every daughter was inside the acceptance."""
    n, k, _ = p4.shape
    out = p4.copy()
    pt = np.hypot(p4[..., 1], p4[..., 2])
    ptot = np.linalg.norm(p4[..., 1:], axis=-1)
    eta = np.arcsinh(p4[..., 3] / np.maximum(pt, 1e-9))
    ok = (np.abs(eta) < det.eta_max) & (pt > np.where(np.array([P[d].charge == 0 for d in proc.daughters]), 1.0, 0.3 * abs(det.b) * det.r_track / 2))
    for i, d in enumerate(proc.daughters):
        m = MASS[ID[d]] * GEV
        if P[d].charge == 0:
            s = np.hypot(det.ecal_s / np.sqrt(np.maximum(p4[:, i, 0], 1e-3)), det.ecal_c)
        else:
            s = np.hypot(det.res_a * pt[:, i] * 2.0 / max(abs(det.b), 0.05), det.res_b * 2.0 / max(abs(det.b), 0.05))
            if d in ("e-", "e+"):
                s = np.minimum(s, np.hypot(det.ecal_s / np.sqrt(np.maximum(p4[:, i, 0], 1e-3)), det.ecal_c))
        f = np.maximum(1 + s * rng.standard_normal(n), 0.05)
        out[:, i, 1:] = p4[:, i, 1:] * f[:, None]
        out[:, i, 0] = np.sqrt((ptot[:, i] * f) ** 2 + m * m)
    return out, ok.all(1)


@dataclass
class Run:
    """Collects events: the measured mass histogram and the last events for the picture."""
    proc: Process
    det: Detector = field(default_factory=Detector)
    bins: int = 60
    seed: int | None = None

    def __post_init__(self):
        self.rng = np.random.default_rng(self.seed)
        self.counts = np.zeros(self.bins)
        self.n = self.accepted = self.signal = 0
        self.edges = np.linspace(*self.proc.window, self.bins + 1)

    def more(self, n: int):
        """n more collisions; returns the four-vectors, decay points and masses of the accepted ones."""
        p4, vert, sig = generate(self.proc, n, self.rng)
        got, ok = measure(p4, self.proc, self.det, self.rng)
        m = _mass(got.sum(1))
        self.n += n
        self.accepted += int(ok.sum())
        self.signal += int((ok & sig).sum())
        self.counts += np.histogram(m[ok], self.edges)[0]
        return p4[ok], vert[ok], m[ok], sig[ok]

    def fit(self):
        """Peak position, its error, width (sigma or, for a broad state, half width) and signal count from a chi-square fit of
        a peak on an exponential background; None with too few events."""
        from scipy.optimize import curve_fit
        x, y = 0.5 * (self.edges[1:] + self.edges[:-1]), self.counts
        if y.sum() < 100:
            return None
        lo, hi = self.proc.window
        broad = self.proc.width > 0.5
        g = self.proc.width / 2

        def shape(v, a, m, s, b, k):
            if broad:                                                 # Voigt profile: natural width and resolution
                from scipy.special import voigt_profile
                pk = voigt_profile(v - m, abs(s) + 1e-9, g)
            else:
                pk = np.exp(-0.5 * ((v - m) / s) ** 2) / (abs(s) * np.sqrt(2 * np.pi))
            return a * pk * (hi - lo) / self.bins + b * np.exp(-k * (v - lo) / (hi - lo))
        top = float(x[np.argmax(y - np.median(y))])
        try:
            par, cov = curve_fit(shape, x, y, p0=[y.sum() / 3, top, (hi - lo) / 40, max(np.median(y), 1), 0.5], sigma=np.sqrt(np.maximum(y, 1)),
                                 absolute_sigma=True, maxfev=8000)
        except Exception:
            return None
        err = np.sqrt(np.maximum(np.diag(cov), 0))
        if not (lo < par[1] < hi and np.isfinite(err).all() and par[0] > 3 * err[0] and err[1] < (hi - lo) / 10):
            return None
        return {"mass": float(par[1]), "mass_err": float(err[1]), "sigma": abs(float(par[2])), "signal": float(par[0]), "signal_err": float(err[0]),
                "curve": (x, shape(x, *par))}


def soft_tracks(n: int, rng):
    """Charged pions from the rest of the collision."""
    pt = 0.15 + rng.exponential(0.45, n)
    p4 = p4_from(pt, rng.uniform(-2, 2, n), rng.uniform(0, 2 * np.pi, n), MASS[ID["pi+"]] * GEV)
    return p4, np.where(rng.random(n) < 0.5, ID["pi+"], ID["pi-"])


def helix(p4, charge, start, det: Detector, r_stop: float, points: int = 60):
    """Points of a track (m) in the solenoid field until radius r_stop or the end of the detector; time in ns."""
    pt = float(np.hypot(p4[1], p4[2]))
    ptot = float(np.linalg.norm(p4[1:]))
    beta = ptot / float(p4[0])
    x0, y0, z0 = start
    phi, tan_l = float(np.arctan2(p4[2], p4[1])), float(p4[3]) / max(pt, 1e-9)
    smax = min(4.0 * r_stop, abs((det.half_z * 1.05 - np.sign(tan_l) * z0) / tan_l) if abs(tan_l) > 1e-6 else np.inf)
    s = np.linspace(0, smax, 8 * points)                                # path length across the beam
    k = -0.299792458 * charge * det.b / max(pt, 1e-9)                   # rad per m
    if abs(k) < 1e-9:
        x, y = x0 + s * np.cos(phi), y0 + s * np.sin(phi)
    else:
        x, y = x0 + (np.sin(phi + k * s) - np.sin(phi)) / k, y0 - (np.cos(phi + k * s) - np.cos(phi)) / k
    out = np.nonzero(np.hypot(x, y) > r_stop)[0]
    end = int(out[0]) + 1 if len(out) else len(s)
    pick = np.unique(np.linspace(0, end - 1, points).astype(int))
    t = s * np.sqrt(1 + tan_l ** 2) / (beta * 0.299792458)
    return np.column_stack([x, y, z0 + s * tan_l])[pick], t[pick], bool(len(out))


def display(proc: Process, p4, vert, det: Detector, rng, n_soft: int = 22):
    """One event as lines for the 3D view: list of dicts (points in m, times, particle id, main track?, energy, end inside)."""
    lines = []

    def add(q4, code, start, main, t0=0.0):
        key = KEYS[code]
        r = det.r_cal * 1.75 if key in ("mu+", "mu-") else (det.r_track if key in ("e-", "e+", "gamma") else det.r_cal * 0.93)
        pts, t, hit = helix(q4, P[key].charge, start, det, r)
        lines.append({"pts": pts, "t": t + t0, "pid": code, "main": main, "e": float(q4[0]), "hit": hit})
    parent = p4.sum(0)
    fly = float(np.linalg.norm(vert))
    t0 = fly / (float(np.linalg.norm(parent[1:])) / float(parent[0]) * 0.299792458) if fly > 0 else 0.0
    if fly > 0:
        lines.append({"pts": np.array([[0, 0, 0], vert]), "t": np.array([0, t0]), "pid": ID["n"], "main": True, "e": float(parent[0]), "hit": False})
    for i, d in enumerate(proc.daughters):
        add(p4[i], ID[d], vert, True, t0)
    q4, code = soft_tracks(n_soft, rng)
    for a, c in zip(q4, code):
        add(a, int(c), np.zeros(3), False)
    return lines
