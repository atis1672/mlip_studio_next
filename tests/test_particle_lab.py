"""Particle Lab: the physics against published numbers, the commands, and every page of the window (needs a display)."""
import os
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
os.environ["MLIP_STUDIO_LANG"] = "tr"
import numpy as np

from particle_lab import accelerator as A
from particle_lab import crystal as X
from particle_lab import events as V
from particle_lab import matter as M
from particle_lab import nuclear as N
from particle_lab import transport as TR
from particle_lab.commands import parse
from particle_lab.particles import max_transfer

if hasattr(sys.stdout, "reconfigure"):                             # output sent to a file or a pipe on Windows
    sys.stdout.reconfigure(errors="replace")
results = []


def check(name, cond, extra=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra != "" and not cond else ""))


def near(name, got, want, rel=0.0, tol=0.0):
    check(f"{name} = {want:g}", abs(got - want) <= max(rel * abs(want), tol), f"{got:.6g}")


rng = np.random.default_rng(3)

# ---- matter -----------------------------------------------------------------------------------------------------
for e, r in ((10, 0.123), (100, 7.718), (150, 15.77)):
    near(f"proton range in water at {e} MeV (PSTAR, g/cm2)", M.csda_range(e, "p", "water"), r, rel=0.015)
near("alpha range in air at 5.486 MeV, cm", M.csda_range(5.486, "alpha", "air") / 1.205e-3, 4.1, rel=0.05)
for k, dmin, ec in (("water", 1.992, 78.3), ("al", 1.615, 42.7), ("fe", 1.451, 21.7), ("pb", 1.122, 7.43)):
    near(f"{k}: minimum ionisation (PDG)", float(M.heavy_loss(np.geomspace(100, 1000, 300), "mu-", k).min()), dmin, rel=0.005)
    t = np.geomspace(3, 200, 3000)
    near(f"{k}: critical energy of electrons (PDG, MeV)", float(t[np.argmin(np.abs(M.electron_loss(t, k) * M.MATERIALS[k].x0 - t))]), ec, rel=0.02)
near("1 MeV electron in water, MeV cm2/g (ESTAR)", float(M.electron_loss(1.0, "water")), 1.849, rel=0.01)
near("lead, 0.6 MeV photons, cm2/g (NIST)", float(sum(M.photon_mu(0.6, "pb"))[0]), 0.1248, rel=0.001)
near("water, 10 MeV photons, cm2/g (NIST)", float(sum(M.photon_mu(10.0, "water"))[0]), 0.02219, rel=0.001)
near("Cherenkov angle of a fast electron in water, degrees", M.cherenkov(1000.0, "e-", "water")[1], 41.4, tol=0.1)
near("largest energy a 1 MeV electron gives a copper atom, eV", X.knock_on("e-", 1.0, "Cu"), 68.3, rel=0.01)
near("a neutron can give a proton all its energy", max_transfer("n", 1.0, 938.272), 1.0, rel=0.001)

for key in TR.PRESETS:
    s = TR.PRESETS[key]
    T, tr = TR.simulate(s, 6 if key != "shower" else 1, rng)
    check(f"ready experiment {key}: energy balance closes", abs(T.balance()) < 1e-6 * T.e_in, T.balance())
    check(f"ready experiment {key}: tracks run forward in time and stay inside", len(tr) > 0 and (tr.t1 >= tr.t0).all()
          and np.abs(tr.b).max() <= 1.01 * max(s.length, s.halfsize))
T, _ = TR.simulate(TR.Setup([("water", 20.0)], "p", 150.0, nuclear=False), 800, rng, keep_tracks=False)
near("simulated proton stop in water, cm (PSTAR projected range 15.77)", float(np.median(T.stops)), 15.77, tol=0.08)
near("range straggling of 150 MeV protons, cm", float(np.std(T.stops)), 0.17, tol=0.03)
T, tr = TR.simulate(TR.Setup([("pb", 0.1)], "gamma", 0.1), 20000, rng, keep_tracks=False)
near("photons of 0.1 MeV through 1 mm lead", T.through / 20000, float(np.exp(-5.549 * 1.135)), tol=0.0012)
T, _ = TR.simulate(TR.Setup([("pb", 14.0)], "e-", 5000.0, half=30.0, cut=0.5, knock=2.0), 25, rng, keep_tracks=False)
near("shower maximum of 5 GeV electrons in lead, radiation lengths", (np.argmax(T.depth) + 0.5) * 14 / TR.NBINS / 0.5612, np.log(5000 / 7.43) - 0.5, tol=1.0)
T, tr = TR.simulate(TR.Setup([("vacuum", 100.0)], "p", 100.0, field_t=1.0, half=90.0, decays=False), 1, rng)
c = np.array([0.0, -444.58 / 2.99792458])
near("100 MeV proton in 1 T: radius of the circle, cm", float(np.std(np.hypot(tr.b[:, 0] - c[0], tr.b[:, 1] - c[1]))), 0.0, tol=0.05)

# ---- collisions and decays --------------------------------------------------------------------------------------
for k, p in V.PROCESSES.items():
    r = V.Run(p, seed=5)
    p4, vert, m, sig = r.more(20000)
    f = r.fit()
    check(f"{k}: fitted mass agrees with the PDG value", f is not None and abs(f["mass"] - p.mass) < max(5 * f["mass_err"], 2e-3 * p.mass), f)
raw, _v, s_ = V.generate(V.PROCESSES["h_gg"], 500, rng, signal=True)
near("H -> two photons: invariant mass before the detector, GeV", float(V._mass(raw.sum(1)).mean()), 125.2, tol=0.01)
ev = V.display(V.PROCESSES["kshort"], *(lambda q: (q[0][0], q[1][0]))(V.Run(V.PROCESSES["kshort"], seed=1).more(200)), V.Detector(), rng)
check("event picture: decay products start at the decay point", np.allclose(ev[1]["pts"][0], ev[0]["pts"][1]))

# ---- accelerator ------------------------------------------------------------------------------------------------
g = A.Ring()
mu = 2 * np.arcsin(g.cell_m / (4 * g.focal_m))
near("FODO phase advance, thin-lens formula", g.twiss()[1], mu, rel=1e-9)
near("FODO largest beta, thin-lens formula, m", g.twiss()[0], g.cell_m * (1 + np.sin(mu / 2)) / np.sin(mu), rel=1e-9)
near("natural chromaticity, thin-lens formula", g.chromaticity()[0], -g.cells / np.pi * np.tan(mu / 2), rel=1e-3)
b = A.Beam(A.Ring(dp=0), 200, offset_mm=3)
b.turns(512)
near("tune measured from the tracked beam", b.measured_tune(), g.tunes()[0] % 1, tol=2e-3)
near("emittance is kept, mm mrad", b.emittance(), 1.0, rel=0.2)
check("a cell with f < L/4 is unstable", not A.Ring(focal_m=2.4).stable() and g.stable())
for d, held in ((0.9, True), (1.1, False)):
    b = A.Beam(g, 1)
    for v in (b.x, b.xp, b.y, b.yp, b.phi):
        v[:] = 0
    b.dp[:] = d * g.bucket_height()
    b.x[:] = 1e3 * g.optics()["d_f"] * b.dp                         # on the orbit of its momentum
    far = 0.0
    for _ in range(1500):
        b.turns()
        far = max(far, abs(float(b.phi[0])))
    check(f"RF bucket: a particle at {d} of its height is {'held' if held else 'lost'}", (far < np.pi) == held, far)

# dispersion, chromaticity and sextupoles: formulas against each other and against single tracked particles
o, s2, th = g.optics(), np.sin(mu / 2), np.pi / g.cells
near("FODO dispersion at QF, textbook formula, m", o["d_f"], g.cell_m / 2 * th * (1 + s2 / 2) / s2 ** 2, rel=1e-9)
near("FODO dispersion at QD, textbook formula, m", o["d_d"], g.cell_m / 2 * th * (1 - s2 / 2) / s2 ** 2, rel=1e-9)
near("dispersion drawn along the cell passes both quadrupoles", float(np.abs(g.dispersion_along()[1][[0, 59]] - [o["d_f"], o["d_d"]]).max()), 0.0, tol=1e-9)


def one(ring, dp, turns=2048):
    """Mean x (mm) and both tunes of one particle with a fixed momentum deviation."""
    b = A.Beam(replace(ring, dp=0, emit_um=0, volt_mv=0), 1)
    b.dp[:], b.y[:] = dp, 0.05
    b.x[:] = 1e3 * ring.optics()["d_f"] * dp + 0.05
    x, y = [], []
    for _ in range(turns):
        b.turns()
        x.append(b.x[0])
        y.append(b.y[0])
    q = []
    for c in (np.array(x), np.array(y)):
        f = np.abs(np.fft.rfft((c - c.mean()) * np.hanning(turns), 64 * turns))
        q.append(np.argmax(f) / (64 * turns))
    return float(np.mean(x)), q[0], q[1]


for name, ring in (("natural", g), ("one sextupole family", replace(g, sext=0.05)), ("both families, corrected", g.corrected())):
    lo, hi, want = one(ring, -1e-3), one(ring, 1e-3), ring.chromaticity(True)
    for i, plane in ((1, "x"), (2, "y")):
        near(f"chromaticity in {plane}, tracked, {name}", (hi[i] - lo[i]) / 2e-3, want[i - 1], tol=0.03)
near("an off-momentum particle circles at D dp/p, mm", hi[0], 1e3 * o["d_f"] * 1e-3, rel=0.01)
check("one sextupole family helps x and harms y", abs(replace(g, sext=0.05).chromaticity(True)[0]) < abs(g.chromaticity()[0]) < abs(replace(g, sext=0.05).chromaticity(True)[1]))
check("no chromaticity just beyond the edge of stability", A.Ring(focal_m=2.5 - 1e-7).chromaticity() is None)
b = A.Beam(A.Ring(sext=2.0, dp=0), 300)
b.turns(50)
near("a strong sextupole keeps the beam and nearly its emittance, mm mrad", b.emittance() if b.alive.all() else 0.0, 1.0, rel=0.35)
bad = A.Ring(focal_m=2.4)
check("an unstable ring gives no chromaticity, tune or dispersion instead of an error", bad.chromaticity() is None and bad.tunes() is None and len(bad.dispersion_along()[0]) == 0 and bad.corrected() is bad)
q3 = A.Ring(focal_m=3.0, dp=0)
b = A.Beam(q3, 200, offset_mm=3)
b.turns(256)
near("a tune fraction above one half is recognised", b.measured_tune(), q3.tunes()[0] % 1, tol=3e-3)
ld = g.fill * g.cell_m / 2
near("momentum compaction, integral of D/rho done by hand", g.compaction(), (th * o["d_f"] * (1 - g.cell_m / (8 * g.focal_m)) + th ** 2 * ld / 6) / (g.cell_m / 2), rel=1e-4)
near("quantum excitation of a filled FODO cell, S.Y. Lee's formula", (lambda q: q["h_mean"] / q["rho"] / th ** 3)(replace(g, fill=1.0).optics()), (1 - 0.75 * s2 ** 2 + s2 ** 4 / 60) / (s2 ** 3 * np.cos(mu / 2)), rel=1e-3)
check("transition: the slip changes its sign at gamma_t", replace(g, p_gev=4.5).slip() < 0 < replace(g, p_gev=4.7).slip(), g.gamma_transition())

# charge
c12 = A.Ring(particle="C12", p_gev=42.0)
near("a carbon ion of 42 GeV/c is bent by the field of a 7 GeV/c proton, T", c12.bend()[1], g.bend()[1], rel=1e-9)
near("cavity acts on the charge: synchrotron tune of Z = 6", c12.synchrotron_tune(), replace(c12, volt_mv=6.0).synchrotron_tune() / np.sqrt(6), rel=1e-9)

# radiation: machines with published losses, then damping of a tracked beam to the calculated equilibrium
lep = A.Ring(cells=280, cell_m=26659 / 280, focal_m=40, fill=2 * np.pi * 3026.4 / 26659, particle="e-", p_gev=45.6)
lhc = A.Ring(cells=184, cell_m=26659 / 184, focal_m=60, fill=2 * np.pi * 2804 / 26659, p_gev=7000)
near("LEP, 45.6 GeV: loss per turn, MeV", lep.synchrotron_loss_mev(), 126, rel=0.01)
near("LHC, 7 TeV: loss per turn, keV", 1e3 * lhc.synchrotron_loss_mev(), 6.7, rel=0.01)
near("LHC, 7 TeV: dipole field, T", lhc.bend()[1], 8.33, rel=0.002)
near("a 10 GeV electron: loss per turn, MeV", A.Ring(particle="e-", p_gev=10.0).synchrotron_loss_mev(), 0.0884627 * 1e4 / g.bend()[0], rel=1e-6)
near("the loss falls with the fourth power of the mass", A.Ring(p_gev=100.0).synchrotron_loss_mev() / A.Ring(particle="e-", p_gev=100.0).synchrotron_loss_mev(), (A.ME / A.MASS[A.ID["p"]]) ** 4, rel=1e-3)
e = A.Ring(particle="e-", p_gev=7, volt_mv=40, radiate=True, harmonic=40, emit_um=0.5, dp=2e-3)
d = e.damping()
near("damping partition numbers add up to 4", d["jx"] + 1 + d["je"], 4.0, rel=1e-12)
b = A.Beam(e, 1500, 1)
b.turns(int(d["turns_y"] / 2))
near("vertical emittance after half a damping time", b.emittance("y"), 0.5 * np.exp(-1), rel=0.06)
b.turns(int(3 * d["turns_x"]))
ex, sd = [], []
for _ in range(20):
    b.turns(100)
    ex.append(b.emittance())
    sd.append(b.dp[b.alive].std())
near("equilibrium emittance of the tracked electrons, mm mrad", float(np.mean(ex)), d["emit_um"], rel=0.06)
near("equilibrium momentum spread of the tracked electrons, %", 100 * float(np.mean(sd)), 100 * d["dp"], rel=0.06)
check("no electron is lost", b.alive.all())
check("the cavity must cover the loss", A.Ring(particle="e-", radiate=True).sin_phase() > 1 > A.Ring(particle="e-", p_gev=5, volt_mv=6, radiate=True).sin_phase())
check("radiation does nothing to 7 GeV protons", not A.Ring(radiate=True).radiates and A.Ring(radiate=True, volt_mv=0).sin_phase() == 0)

# acceleration through transition: energy, adiabatic damping, stable phase on both sides
up = A.Ring(p_gev=3.0, volt_mv=4.0, accel_mev=2.0, dp=5e-4)
b = A.Beam(up, 1000, 2)
e0, e1 = up.energy_gev, b.emittance("y")
b.turns(2000)
near("energy after 2000 turns of 2 MeV, GeV", b.ring.energy_gev, e0 + 4.0, rel=1e-9)
near("emittance shrinks like 1/p", b.emittance("y"), e1 * 3.0 / b.ring.p_gev, rel=0.02)
check("the beam survives transition in the bucket", b.alive.mean() > 0.99 and np.abs(b.phi[b.alive]).max() < np.pi and up.slip() < 0 < b.ring.slip(), (b.alive.mean(), np.abs(b.phi).max()))
check("the ring of the form is left as it was", up.p_gev == 3.0)
hold = A.Ring(p_gev=7.0, volt_mv=1.0, accel_mev=0.5)
f = np.linspace(-np.pi, np.pi, 4001)
edge = hold.separatrix(f)
near("moving bucket: it ends at the unstable phase, rad", float(-f[edge > 0].min()), np.pi - 2 * np.arcsin(0.5), tol=2e-3)
near("moving bucket at 30 degrees: height against the standing one", hold.bucket_height() / replace(hold, accel_mev=0).bucket_height(), np.sqrt(np.cos(np.pi / 6) - np.pi / 6), rel=1e-6)
for d, held in ((0.9, True), (1.1, False)):
    b = A.Beam(replace(hold, emit_um=0, dp=0), 1)
    b.dp[:] = d * hold.bucket_height()
    b.x[:] = 1e3 * o["d_f"] * b.dp
    far = 0.0
    for _ in range(800):
        b.turns()
        far = max(far, abs(float(b.phi[0])))
    check(f"moving bucket: a particle at {d} of its height is {'held' if held else 'lost'}", (far < np.pi) == held, far)

# ---- crystal ----------------------------------------------------------------------------------------------------
from ase import Atoms
from ase.build import bulk
from ase.calculators.emt import EMT

for m in ("Cu", "Pt"):
    a = bulk(m, cubic=True).repeat(4)
    a.rattle(0.08, seed=1)
    a.calc = EMT()
    e, f = X.Repulsive(m)(a)
    check(f"{m}: energy and forces equal ASE's EMT", abs(e - a.get_potential_energy()) < 1e-8 and np.abs(f - a.get_forces()).max() < 1e-8)
pot = X.Repulsive("Cu")


def pair(d):
    pot._ref = None
    return pot(Atoms("Cu2", positions=[[5, 5, 5], [5, 5, 5 + d]], cell=[20] * 3, pbc=True))[0]


pot._ref = None
apart = pot(Atoms("Cu2", positions=[[2, 5, 5], [5, 5, 14]], cell=[20] * 3, pbc=True))[0]
near("two copper atoms 0.8 Å apart feel ZBL, eV", pair(0.8) - apart, float(X.zbl(0.8, 29, 29)[0]), rel=1e-4)
r = X.run_hit(X.Hit(size=4, energy_ev=10, time_fs=250))
check("a 10 eV hit leaves no defect and keeps the energy", r.pairs == 0 and r.drift_ev < 0.1, (r.pairs, r.drift_ev))
near("NRT: a 10 keV copper atom makes about 100 pairs", X.nrt_defects(10000, 30, 29, 63.546)["pairs"], 100, rel=0.03)

# ---- nuclei -----------------------------------------------------------------------------------------------------
u = N.find("U-238")
near("U-238 alpha energy release, MeV", N.q_decay(u, "A"), 4.270, tol=0.001)
near("deuteron binding, MeV", N.find("d").binding, 2.2246, tol=0.0005)
near("U-238 half-life, years", u.half / N.YEAR, 4.463e9, rel=1e-3)
best = max((x for x in N.table().values() if x.measured and not x.iso and x.a > 1), key=lambda x: x.binding / x.a)
check("the most tightly bound nucleus is Ni-62", best.name == "Ni-62", best.name)
check("newer half-life of Te-104 is used", N.find("104Te").half == 7.2e-9)
check("liquid drop fits the masses within 4 MeV", N.liquid_drop()[1] < 4, N.liquid_drop())
_seen = [q for q in N.FOUND_2026 if N.get(*q) and N.get(*q).year]
check("the 56 isotopes found in 2026 are new to the 2020 table, six with an earlier claim", len(set(N.FOUND_2026)) == 56 and len(_seen) == 6, _seen)
c = N.chain(N.find("Ra-226"))
i = [x.name for x in c.nuclides].index("Rn-222")
near("radon grows in with its own half-life (30 days)", c.activities(30 * 86400.0)[0][i] / c.lam[0], 1 - 0.5 ** (30 / 3.8215), tol=1e-3)
for s, n in (("U-238", 206), ("Th-232", 208), ("U-235", 207)):
    c = N.chain(N.find(s))
    check(f"{s} chain ends at Pb-{n} and loses no atom", c.nuclides[-1].name == f"Pb-{n}" and abs(c.amounts(1e9 * N.YEAR).sum() - 1) < 1e-5)
c = N.chain(N.find("Rn-222"))
t = 5 * 86400.0
left = np.mean([sum(1 for q in h if q[0] <= t) == 1 for h in c.sample(4000, rng)])
near("atoms followed one by one: radon left after 5 days", left, 0.5 ** (5 / 3.8215), tol=0.03)
for s, q in (("t(d,n)4He", 17.589), ("7Li(p,a)4He", 17.347), ("14N(a,p)17O", -1.192), ("6Li(n,t)4He", 4.783), ("d + He-3", 18.353), ("11B(p,3a)", 8.682), ("p(n,g)", 2.2246)):
    near(f"Q of {s}, MeV", N.reaction(s).q, q, tol=0.003)
near("threshold of 14N(a,p)17O, MeV", N.reaction("14N(a,p)17O").threshold, 1.533, tol=0.003)
for bad in ("foo", "t(d,n)5He", "d + "):
    try:
        N.reaction(bad)
        check(f"reaction {bad!r} is refused", False)
    except ValueError:
        check(f"reaction {bad!r} is refused", True)
for k, v in (("D-T", 1.136e-16), ("D-D (n)", 6.023e-19), ("D-³He", 2.126e-19)):
    near(f"{k} reactivity at 10 keV (Bosch & Hale), cm3/s", float(N.reactivity(k, 10.0)), v, rel=1e-3)
r = N.Rutherford(2, 4, 79, 197, 5.0)
near("5 MeV alpha on gold: closest approach, fm", r.d, 2 * 79 * 1.43996 / 5 * 201 / 197, rel=1e-4)
for b_ in (5.0, 40.0):
    x, y, tt = r.orbit(b_, 4000.0, 2000)
    near(f"orbit for b = {b_} fm turns by the formula's angle", abs(np.arctan2(y[-1] - y[-2], x[-1] - x[-2])), float(r.angle(b_)), tol=0.01)
    check("  comes in along the beam at distance b, in time order", abs(y[0] - b_) < 0.5 and x[0] < 0 and (np.diff(tt) > 0).all(), y[0])
th = r.angle(100 * np.sqrt(rng.random(400000)))
lo, hi = np.radians(80), np.radians(100)
near("simulated cross section at 90 degrees, barn/sr", ((th > lo) & (th < hi)).mean() * np.pi * 1e4 / 100 / (2 * np.pi * (np.cos(lo) - np.cos(hi))), float(r.cross_section(np.pi / 2)), rel=0.08)
d = N.densities(208, 82)
near("Pb-208 proton radius, fm", d["p"]["rms"], 5.5, tol=0.06)
big = {g_ for g_, _e in sorted(d["n"]["gaps"], key=lambda q: -q[1])[:7]}
check("shell model: the magic numbers show up as the large gaps", {2, 8, 20, 50, 82, 126} <= big, big)
near("shell model holds all 126 neutrons", float((4 * np.pi * d["n"]["rho"] * d["n"]["r"] ** 2).sum() * (d["n"]["r"][1] - d["n"]["r"][0])), 126, rel=1e-6)
ev = N.fission_events("U-235", 1500, rng)
near("fission of U-235: mean kinetic energy, MeV", np.mean([e.tke for e in ev]), 169, tol=3)
near("fission of U-235: neutrons", np.mean([e.neutrons for e in ev]), 2.42, tol=0.12)
check("every fission keeps nucleons and charge", all(e.heavy.a + e.light.a + e.neutrons == 236 and e.heavy.z + e.light.z == 92 for e in ev))
p, w = N.point_kinetics(0, np.array([0.0, 100.0]))
near("reactor at zero reactivity stays level", float(p[1]), 1.0, rel=1e-6)
near("prompt jump after +100 pcm", float(N.point_kinetics(100, np.array([0.3]))[0][0]), 0.0065 / 0.0055, rel=0.02)
try:
    N.point_kinetics(700, np.array([1.0]))
    check("prompt-critical reactivity is refused", False)
except ValueError:
    check("prompt-critical reactivity is refused", True)

# ---- light sources ----------------------------------------------------------------------------------------------
from scipy.integrate import quad
from scipy.special import kv

from particle_lab import light as S

for y in (0.01, 0.5, 1.0, 5.0):
    near(f"synchrotron function G1({y:g}) by plain integration", float(S.g1(y)[0]), y * quad(lambda t: kv(5 / 3, t), y, np.inf, limit=400)[0], rel=1e-6)
near("G1(1) of the X-Ray Data Booklet", float(S.g1(1)[0]), 0.6514, tol=1e-4)
near("critical energy, 0.665 E^2 B keV", S.critical_kev(3, 1), 5.985, rel=1e-3)
ek = np.geomspace(1e-8, 40, 6000) * S.critical_kev(3, 1)
total = np.trapezoid(S.bend_flux(3, 1, 0.5, ek) * 1000, ek) * 2 * np.pi * 1000 * 1000 * 1.602176634e-19
near("bending magnet: the whole spectrum carries 88.46 E^4/rho of power, W", total, 88.46e3 * 81 / S.bend_radius(3, 1) * 0.5, rel=2e-3)
psi = np.linspace(-3, 3, 6001)
near("bending magnet: vertical angles add up to the flux", float(np.sum(S.bend_angle(3, 0.5, 0.5, 2.0, psi)) * (psi[1] - psi[0])), float(S.bend_flux(3, 0.5, 0.5, 2.0)[0]), rel=1e-4)

u = S.Undulator(periods=12, emit=(0, 0), spread=0)
near("undulator: 0.950 E^2 / (period (1 + K^2/2)) keV", u.energy(), 0.9498 * 9 / (1.8 * (1 + 1.62)), rel=1e-3)
near("undulator: power 0.633 E^2 B^2 L I kW", u.power() / 1000, 0.633 * 9 * u.field ** 2 * u.length * 0.5, rel=1e-3)


def direct(u, kev, steps=60000):
    """Photons on the axis from the electron's path itself (Lienard-Wiechert), independent of the Bessel formulas."""
    g, ku = u.gamma, 2 * np.pi / u.period
    z = np.linspace(0, u.length, steps)
    bx = u.k / g * np.cos(ku * z)
    slow = (1 + u.k ** 2 / 2) / (2 * g * g) * z + u.k ** 2 / (8 * g * g * ku) * np.sin(2 * ku * z)      # c t - z of the electron
    w = kev * 1000 * 1.602176634e-19 / S.HBAR
    amp = np.trapezoid(bx * np.exp(1j * w / S.C * slow), z) * w / S.C                                 # far field on the axis
    return S.ALPHA / (4 * np.pi ** 2) * abs(amp) ** 2 * 1e-3 * u.current / 1.602176634e-19 * 1e-6


for n in (1, 3, 5):
    near(f"undulator: harmonic {n} on the axis against the electron's path", float(u.density(n)), direct(u, u.energy(n)), rel=0.01)
u9 = replace(u, periods=90)
near("undulator: beside the line (0.3 of its width)", float(u9.spectrum(u9.energy() * (1 + 0.3 / 90))), direct(u9, u9.energy() * (1 + 0.3 / 90), 200000), rel=0.02)
check("undulator: nothing on the axis at the second harmonic", direct(u, u.energy(2)) < 1e-3 * direct(u, u.energy(1)))
t_ = np.linspace(-8, 8, 40001)
near("energy spread: lower peak of the line, 1/Q^2", 1 / S.spread_factor(2.0) ** 2, float(np.trapezoid(np.sinc(2 * t_ / np.pi) ** 2 * np.exp(-t_ ** 2 / 2), t_) / np.sqrt(2 * np.pi)), rel=1e-6)
r_, rp_ = u.cone(1)
near("one electron: size times divergence = lambda/4 pi", r_ * rp_ * 4 * np.pi / u.wavelength(), 1.0, rel=1e-12)
near("one electron's light is fully coherent", u.coherent(), 1.0, rel=1e-12)

from scipy.optimize import minimize

th_ = 0.05


def dipole_only(v):
    """Emittance / (Cq gamma^2 theta^3) of a dipole for given beta and dispersion in its middle."""
    b, d = v
    s = np.linspace(-0.5, 0.5, 401)
    beta, alpha, disp, dp = b + s ** 2 / b, -s / b, d + th_ * s ** 2 / 2, th_ * s
    h = (disp ** 2 + (alpha * disp + beta * dp) ** 2) / beta
    return np.trapezoid(h, s) / th_ ** 2


near("smallest emittance of a dipole, 1/(12 sqrt 15)", minimize(dipole_only, (0.2, 0.002), method="Nelder-Mead", options={"xatol": 1e-9, "fatol": 1e-12}).fun, S.smallest_emittance(1, 1) / (S.C_Q / S.MC2 ** 2), rel=1e-3)
m4 = S.Achromat().solve()
near("MAX IV from its own cell, nothing fitted: emittance, pm (published 328)", 1e12 * m4["emit"], 328, rel=0.16)
near("  Jx (1.86)", m4["jx"], 1.86, rel=0.06)
near("  loss per turn, keV (360)", 1000 * m4["loss_mev"], 360, rel=0.05)
near("  momentum compaction (3.07e-4)", m4["alpha"], 3.07e-4, rel=0.02)
near("  energy spread, % (0.077)", 100 * m4["spread"], 0.077, rel=0.07)
near("twice as many dipoles, half the angle: an eighth of the emittance", m4["emit"] / replace(S.Achromat(), achromats=40, circumference=1100).solve()["emit"], 8, rel=0.25)
check("a cell that cannot have these phase advances says so", S.Achromat(tune_x=0.1, tune_y=0.45).solve() is None)
check("published rings: none is below the theoretical minimum", all(q[4] * 1e-12 * 2.3 > S.smallest_emittance(q[1], 2 * np.pi / (q[2] * q[3])) for q in S.PUBLISHED))

lc = S.Fel(13.6, 3400.0, 1.2e-6, 1e-4, 25.0)
near("LCLS design (Huang, Kim 2007): Pierce parameter", lc.rho, 4.5e-4, rel=0.01)
near("  gain length, m", lc.gain, 4.3, rel=0.02)
near("LCLS as built: wavelength, A", 1e10 * S.Fel().wavelength, 1.5, rel=0.002)
near("  gain length, m (shortest measured 2.85)", S.Fel().gain, 2.85, rel=0.08)
near("  saturation, m of undulator (seen after about 60)", S.Fel().saturation_length, 55, rel=0.15)
fr = S.fel_run(1e-7)
i_ = (fr["z"] > 5) & (fr["z"] < 9)
near("FEL equations: growth rate sqrt 3", np.polyfit(fr["z"][i_], np.log(fr["power"][i_]), 1)[0], np.sqrt(3), rel=0.01)
near("  power at the first maximum", fr["power"].max(), 1.37, tol=0.02)
check("  what the light gains the electrons lose", max(abs(np.mean(e) + p - 1e-7) for e, p in zip(fr["energy"], fr["power"])) < 1e-6)
fd = S.fel_run(1e-7, detune=1.0)
near("  off resonance: root of the cubic equation", np.polyfit(fd["z"][i_], np.log(fd["power"][i_]), 1)[0], 2 * np.roots([1, 2j, -1, -1j]).real.max(), rel=0.02)

pl_ = S.Plasma()
near("plasma wavelength at 1e18/cm3, um", 1e6 * pl_.wavelength, 33.4, rel=2e-3)
near("cold wave-breaking field, GV/m (96 sqrt n)", pl_.field0 / 1e9, 96, rel=5e-3)
weak = S.Plasma(a0=0.1)
wk = weak.wake()
sig = weak.pulse * S.C * weak.kp / (2 * np.sqrt(np.log(2)))
near("weak laser: wake of linear theory", float(np.abs(wk["field"]).max()), 0.1 ** 2 / 4 * np.sqrt(np.pi) * sig * np.exp(-sig ** 2 / 4), rel=0.01)
long_ = S.Plasma(a0=2.0).wake(a2=lambda x: np.where((np.asarray(x) < 0) & (np.asarray(x) > -7.0), 1.5, 0.0), points=20000)
behind = long_["x"] < -7.3
near("square pulse: potential reaches a^2", float(long_["phi"][~behind].max()), 1.5, tol=0.01)
wk = pl_.wake(points=8000)
e_ = float(np.abs(wk["field"]).max()) ** 2 / 2
near("strong wake: potential against field, upper end", float(wk["phi"].max()), e_ + np.sqrt((1 + e_) ** 2 - 1), rel=0.002)
near("  lower end", float(wk["phi"].min()), e_ - np.sqrt((1 + e_) ** 2 - 1), rel=0.004)
pk = [i for i in range(1, len(wk["x"]) - 1) if wk["density"][i] > 2 and wk["density"][i] >= wk["density"][i - 1] and wk["density"][i] > wk["density"][i + 1]]
s_ = slice(pk[-2], pk[-1])
near("  one wave holds as many electrons as ions", float(np.trapezoid(wk["density"][s_], wk["x"][s_]) / (wk["x"][pk[-1] - 1] - wk["x"][pk[-2]])), 1.0, rel=0.01)
tr_ = pl_.ride(wk, 0.05)
check("electron in the wake: its Hamiltonian stays constant", np.ptp(tr_["h"]) < 1e-3, np.ptp(tr_["h"]))
near("  energy after the ride, 2 gamma_p^2 times the change of the potential", tr_["energy"].max(), 2 * pl_.gamma ** 2 * S.MC2 * (np.interp(tr_["x"][-1], wk["x"], wk["phi"]) - np.interp(tr_["x"][0], wk["x"], wk["phi"])), rel=0.05)
check("  a slow electron is left behind", pl_.ride(wk, 0.002)["energy"].max() < 0.05)
near("3D scaling against 1.7 GeV (P/100 TW)^(1/3) of Lu et al.", pl_.gain_3d, 1.7 * (pl_.power / 1e14) ** (1 / 3), rel=0.06)
be = S.Plasma(0.27e24, 2.2, 0.815e-6, 35e-15)
check("BELLA 2019 (2.7e17/cm3, a0 = 2.2, 20 cm): 7.8 GeV lies between the 3D scaling and the 1D wave", be.gain_3d < 7.8 < be.ride(be.wake(), 0.1)["energy"].max(), (be.gain_3d, be.ride(be.wake(), 0.1)["energy"].max()))

# ---- commands ---------------------------------------------------------------------------------------------------
for s, want in (("kurşuna 5 GeV elektron gönder", [("beam", "e-"), ("material", "pb"), ("energy", 5000.0), ("run", None)]),
                ("suya yüz elli mega elektronvolt proton gönder", [("beam", "p"), ("material", "water"), ("energy", 150.0), ("run", None)]),
                ("150 MeV protons into water, start", [("beam", "p"), ("material", "water"), ("energy", 150.0), ("run", None)]),
                ("iki buçuk tesla", [("field", 2.5)]), ("manyetik alan 0,5 tesla", [("field", 0.5)]), ("on bin parçacık", [("count", 10000.0)]),
                ("uranyum 238 zinciri başlat", [("topic", "chain"), ("nuclide", "U-238"), ("run", None)]), ("Th-232", [("nuclide", "Th-232")]),
                ("lead 10 cm", [("material", "pb"), ("thickness", 10.0)]), ("bakıra 110 yönünde 60 eV çalıştır", [("metal", "Cu"), ("direction", "110"), ("energy", 6e-05), ("run", None)]),
                ("Higgs çarpışması başlat", [("page", "events"), ("process", "h_gg"), ("run", None)]), ("son gelişmeler", [("news", None)]), ("ondülatör başlat", [("kind", "undulator"), ("run", None)]), ("serbest elektron lazeri", [("kind", "fel")]), ("FEL start", [("kind", "fel"), ("run", None)]),
                ("plasma accelerator start", [("kind", "plasma"), ("run", None)]), ("MBA halkası 6 GeV", [("kind", "mba"), ("energy", 6000.0)]), ("light sources", [("page", "light")]), ("depolama halkası", [("kind", "mba")]), ("saçma sapan", []), ("düşük", [])):
    check(f"command: {s}", parse(s) == want, parse(s))

# ---- texts ------------------------------------------------------------------------------------------------------
from particle_lab.news import NEWS
from particle_lab.texts import T as TEXTS

check("texts: Turkish and English for every key, same placeholders",
      all(a and b and sorted(__import__("re").findall(r"\{(\w+)", a)) == sorted(__import__("re").findall(r"\{(\w+)", b)) for a, b in TEXTS.values()))
_src = (Path(__file__).resolve().parents[1] / "particle_lab" / "gui_light.py").read_text(encoding="utf-8")
_used = set(__import__("re").findall(r'\bt\("([a-zA-Z_0-9]+)"', _src)) | {k for q in __import__("re").findall(r'\b[fpn]\("\w+", "(\w+)"', _src) for k in [q]}
check("texts of the light sources page: every key exists", _used and all(k in TEXTS for k in _used), sorted(k for k in _used if k not in TEXTS))
check("news: two languages and a source for every item", all(all(t) and all(x) and links and all(q.startswith("https://") for q in links) for t, x, links in NEWS))

# ---- window -----------------------------------------------------------------------------------------------------
try:
    import tkinter as tk
    root = tk.Tk()
except Exception as exc:
    root = None
    print(f"SKIP window ({exc})")
if root is not None:
    from particle_lab.gui import App
    errors = []
    root.report_callback_exception = lambda *e: errors.append(repr(e[1]))
    app = App(root)

    def pump(sec, until=None):
        end = time.time() + sec
        while time.time() < end and not (until and until()):
            root.update()
            time.sleep(0.005)
    tmp = Path(tempfile.mkdtemp())
    for s, page in (("U-235", "nuclear"), ("Ra-226 zinciri başlat", "nuclear"), ("füzyon başlat", "nuclear"), ("fisyon başlat", "nuclear"), ("rutherford başlat", "nuclear"), ("kabuk modeli kurşun 208", "nuclear"),
                    ("Bragg", "matter"), ("başlat", "matter"), ("Z bozonu başlat", "events"), ("hızlandırıcı başlat", "ring"), ("kristal 5 eV başlat", "crystal")):
        app.command(s)
        pump(1.2)
        check(f"window: {s} -> {page}", app.page.key == page and not errors and app.failed is None, (errors, app.failed, app.status.cget("text")))
        if s in ("U-235", "Bragg"):
            continue
        pump(20, lambda: app.page.table() is not None)
        f = tmp / f"{len(list(tmp.iterdir()))}.csv"
        app.save_data(str(f))
        check("  data can be saved", f.exists() and len(f.read_text(encoding="utf-8").splitlines()) > 5)
    pump(30, lambda: app.worker is None)
    app.save_animation(str(tmp / "a.gif"), frames=5)
    app.save_picture(str(tmp / "a.png"))
    check("picture and animation can be saved", (tmp / "a.gif").stat().st_size > 5000 and (tmp / "a.png").stat().st_size > 5000)
    app.page.put("energy_ev", "abc")
    app.start()
    check("a wrong value is named, nothing runs", app.worker is None and app.t("energy_ev") in app.status.cget("text"), app.status.cget("text"))
    app.show_page("matter")
    app.start()
    app.show_page("ring")
    pump(1.0)
    check("changing the page stops the running calculation", app.page.key == "ring" and not app.page.running and not errors)
    pg = app.page
    app.guard(pg.correct)
    check("ring: the button corrects the chromaticity of both planes", max(abs(c) for c in pg.read().chromaticity(True)) < 0.01 and pg.read().sext_d < 0 < pg.read().sext, (pg.get("sext"), pg.get("sext_d")))
    pg.put("beam", "e-")
    check("ring: electrons get a momentum and a voltage that suit them", (pg.get("p_gev"), pg.get("volt")) == ("5", "6") and pg.read().sin_phase() < A.SIN_MAX)
    pg.put("accel", 1)
    app.start()
    pump(20, lambda: pg.beam.turn > 0)                   # one cell per picture: a busy computer needs longer for the first turn
    check("ring: runs with radiation and acceleration, results are listed", pg.running and pg.beam.turn > 0 and pg.beam.ring.p_gev > 5 and len(pg.info_lines) == 8 and not errors, (errors, pg.info_lines))
    check("the results can be read in full (scrolled) and copied", app.info_box.get("1.0", "end-1c") == "\n".join(pg.info_lines))
    app.stop()
    pg.put("volt", 2)
    app.start()
    check("ring: a cavity that is too weak is explained", not pg.running and app.t("r_weak", a=1, v=2)[:12] in app.status.cget("text"), app.status.cget("text"))
    pg.put("volt", "6")
    pg.put("accel", 0)
    pg.put("beam", "p")
    check("ring: back to the proton example", (pg.get("p_gev"), pg.get("volt")) == ("7", "1"))
    for ion in ("alpha", "C12"):
        pg.put("beam", ion)
        app.start()
        pump(0.5)
        check(f"ring: {ion} circulates", pg.running and pg.beam.alive.all() and not errors, errors)
        app.stop()
    app.start()
    for speed in (4.0, 10.0, 50.0):                      # whole turns alone drew the beam at the same place in every picture: it looked frozen
        app.set_speed(speed)
        turn, seen = pg.beam.turn, set()
        for _ in range(30):
            pg.tick(0.03)
            seen.add(pg.beam.cell)
        check(f"ring: at {speed:g}x the beam moves on from picture to picture and the turns run faster", len(seen) >= 6 and pg.beam.turn - turn >= 30 * 4 * 0.9, (len(seen), pg.beam.turn - turn))
    app.set_speed(1.0)
    app.stop()
    app.show_page("light")
    pg = app.page
    check("light sources: the page opens with its example", pg.ready and pg.kind == "bend" and pg.info_lines and not errors and not app.failed, (errors, app.failed))
    for kind in pg.kinds:
        pg.set_kind(kind)
        app.start()
        first = np.array(app.view.dots[0])
        pump(0.7)
        for q in (0.0, 0.33, 0.66, 0.999):
            pg.seek(q)
        head, rows, note = pg.table()
        same = first.shape == app.view.dots[0].shape and np.allclose(first, app.view.dots[0])
        check(f"light sources: {kind} runs, moves, lists results and a table", pg.ready and not same and len(pg.info_lines) >= 5 and len(rows) > 20 and len(rows[0]) == len(head) and note and not errors and not app.failed, (errors, app.failed))
        app.stop()
    for kind, name, val in (("undulator", "harmonic", 2), ("mba", "tune_y", 0.45), ("mba", "dipole_m", 2.4), ("fel", "emit_n", 50), ("plasma", "density", 500), ("plasma", "pulse", 3000), ("bend", "kev", 5000)):
        pg.set_kind(kind)
        app.failed = None
        pg.put(name, val)
        app.start()
        said = app.status.cget("text")
        check(f"light sources: {kind} with {name} = {val} is explained, not a crash", said and "Error" not in said and "{" not in said and not isinstance(app.failed, (TypeError, KeyError, IndexError)) and not errors, (said, app.failed, errors))
    app.failed = None
    app.command("undulator 6 GeV start")
    check("light sources: a command sets the source and the energy", pg.kind == "undulator" and pg.get("e_gev") == "6" and pg.playing and not errors, (pg.kind, errors))
    app.stop()
    v = app.view
    app.show_page("nuclear")
    app.page.set_topic("chart")
    root.update()
    k = next(i for i, x in enumerate(app.page.shown) if x.name == "Pb-208")
    px, py, _d = v.project(app.page.pts[k], v.winfo_width(), v.winfo_height())
    app.page.pick(float(px), float(py))
    check("chart: a click picks a nuclide next to the pointer", app.page.nuc.a > 195, app.page.nuc.name)
    w = app.page.news()
    root.update()
    w.destroy()
    app.set_language("en")
    root.update()
    check("language switch rebuilds the window", app.tabs["nuclear"].cget("text") == "Nucleus" and not errors, errors)
    check("voice: switched off by default, and it says where to turn it on", (app.listen(), app.t("voice_off") == app.status.cget("text"))[1])
    check("a heard sentence runs as a command", app.heard("copper crystal")[:1] == [("page", "crystal")] and app.page.key == "crystal")
    app.close()

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
