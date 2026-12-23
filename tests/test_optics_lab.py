"""Optics & Laser Lab: the physics against closed formulas, published values and independent calculations; the commands; every
experiment of the window (needs a display)."""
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

from optics_lab import beams as B
from optics_lab import diffraction as D
from optics_lab import laser as L
from optics_lab import materials as M
from optics_lab import nonlinear as N
from optics_lab import photonics as F
from optics_lab import polarization as P
from optics_lab import thinfilm as T
from optics_lab.commands import PAGE_OF, parse
from optics_lab.constants import C

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
results = []


def check(name, ok, info=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  [{info}]"))


def near(name, got, want, rel=0.0, tol=0.0):
    check(f"{name} = {want:.6g}", abs(got - want) <= max(rel * abs(want), tol), f"{got:.8g}")


def refused(name, fn, kind=ValueError):
    try:
        fn()
        check(name, False, "accepted")
    except kind:
        check(name, True)


deg = np.degrees

# ---- no window in the physics ----------------------------------------------------------------------------------------
for f in ("beams", "polarization", "thinfilm", "diffraction", "laser", "nonlinear", "photonics", "materials", "constants", "commands"):
    check(f"optics_lab/{f}.py needs no tkinter", "tkinter" not in (ROOT / "optics_lab" / f"{f}.py").read_text(encoding="utf-8"))

# ---- materials: published indices ------------------------------------------------------------------------------------
near("BK7 at 587.6 nm (Schott)", float(M.index("BK7", 0.5875618)), 1.5168, tol=1e-5)
near("sapphire, ordinary, 589 nm", float(M.index("Al2O3", 0.5893)), 1.768, tol=5e-4)
near("rutile, ordinary, 632.8 nm", float(M.index("TiO2", 0.6328)), 2.584, tol=1e-3)
for key, lam, want in (("BBO", 1.0642, (1.6551, 1.5425)), ("BBO", 0.5321, (1.6749, 1.5555)), ("LiNbO3", 1.064, (2.232, 2.156)), ("LiNbO3", 0.6328, (2.286, 2.203)), ("KD*P", 1.064, (1.4931, 1.4582)), ("KDP", 1.064, (1.4938, 1.4599))):
    p = M.principal(key, lam)
    check(f"{key} at {lam} um: no, ne of the data sheet {want}", abs(p[0] - want[0]) < 1.1e-3 and abs(p[2] - want[1]) < 3.5e-3, p)
near("GVD of fused silica at 800 nm, fs2/mm (arXiv:1405.4171)", M.gvd("SiO2", 0.8), 36.2, tol=0.1)
check("fused silica: the dispersion changes sign near 1.27 um", M.gvd("SiO2", 1.26) > 0 > M.gvd("SiO2", 1.285))
near("group index of fused silica at 800 nm", M.group_index("SiO2", 0.8), 1.4671, tol=2e-4)
refused("a wavelength outside of the data is refused", lambda: M.index("BBO", 2.0), M.OutOfRange)
refused("the same for a metal", lambda: M.complex_index("Au", np.array([3.0])), M.OutOfRange)
near("gold at 632.8 nm: k", float(M.complex_index("Au", np.array([0.6328]))[0].imag), 3.43, tol=0.02)
near("TGG at 1064 nm, rad/(T m)", M.verdet_tgg(1.064), -40, tol=1e-9)
check("every material has a source and a sensible range", all(m.source and 0.1 < m.lo < m.hi for m in M.MATERIALS.values()))
for text, lam, n in (("Energy (eV);n;k\n1,0;2,5;0\n2,0;2,6;0,1\n", (0.6199, 1.2398), (2.6 + 0.1j, 2.5)), ("wavelength_nm,n,k\n400,2.5,0.1\n500,2.4,0.05\n", (0.4, 0.5), (2.5 + 0.1j, 2.4 + 0.05j)),
                     ("400 2.5 0.1\n500 2.4 0.05", (0.4, 0.5), (2.5 + 0.1j, 2.4 + 0.05j)), ("lambda (um)\tn\n0.4\t2.5\n0.5\t2.4", (0.4, 0.5), (2.5, 2.4)), ("eV eps1 eps2\n1 6.25 0\n2 5.25 5", (0.6199, 1.2398), (2.5 + 1j, 2.5))):
    t = M.parse_table(text, "x")
    check(f"own data: {text.splitlines()[0]!r} is read", np.allclose(t.lam, lam, rtol=1e-3) and np.allclose(t.n, n, atol=1e-9), (t.lam, t.n))
refused("own data: a text without numbers is refused", lambda: M.parse_table("hello\nworld", "x"))

# ---- beams -----------------------------------------------------------------------------------------------------------
lam = 632.8e-9
near("Rayleigh length of a 1 mm He-Ne beam, m", B.rayleigh(1e-3, lam), np.pi * 1e-6 / lam, rel=1e-12)
tr = B.trace(B.parse_system("0; f50; 80"), 1e-3, lam)
z, w0 = B.focus(0.05, 1e-3, lam)
check("lens: waist and place of the formula", abs(tr.waists[-1][0] - z) < 1e-9 and abs(tr.waists[-1][1] - w0) < 1e-12, (tr.waists, z, w0))
near("lens: diffraction limit lambda f/(pi w), um", 1e6 * w0, 1e6 * lam * 0.05 / (np.pi * 1e-3), rel=1e-3)
near("Gouy phase through a focus, degrees", float(deg(tr.gouy[-1] - tr.gouy[0])), 180, tol=2)
t3 = B.trace(B.parse_system("0; f50; 80"), 1e-3, lam, 3.0)
near("M2 = 3 makes the focus three times wider", t3.waists[-1][1] / tr.waists[-1][1], 3.0, rel=1e-3)
near("beam expander f = -50, 200 at 150 mm: four times wider", float(B.trace(B.parse_system("0; f-50; 150; f200; 1"), 1e-3, lam).w[-1]) / 1e-3, 4.0, rel=0.02)
m = B.matrix(B.thick_lens(1.5, 0.1, -0.1, 0.01))
near("thick lens: power of the lensmaker's formula, 1/m", -m[1, 0], 0.5 * (10 + 10 - 0.5 * 0.01 * 100 / 1.5), rel=1e-9)
near("plate: apparent thickness d/n, mm", 1e3 * B.matrix(B.slab(1.5, 0.03))[0, 1], 20.0, rel=1e-12)
g = B.grin(1.6, 50.0, np.pi / 100)
near("GRIN rod of a quarter pitch focuses: A", B.matrix(g)[0, 0], 0.0, tol=1e-9)
check("every matrix keeps the determinant n1/n2", all(abs(np.linalg.det(e.m) - e.n1 / e.n2) < 1e-12 for e in B.parse_system("10; f50; R200; n1.5x10; g1.6x0.05x60")))
for text in ("abc", "f0", "n0.5x10", "", "100; x5"):
    refused(f"elements: {text!r} is refused", lambda s=text: B.parse_system(s))
L0, l0 = 0.3, 1.064e-6
for r1, r2 in ((0.5, 0.4), (np.inf, 0.4), (-1.0, 0.6)):
    r = B.Resonator(L0, r1, r2, l0)
    g1, g2 = r.g
    q = r.mode()
    want = np.sqrt(l0 * L0 / np.pi * np.sqrt(g1 * g2 * (1 - g1 * g2)) / abs(g1 + g2 - 2 * g1 * g2))
    w1 = np.sqrt(l0 * L0 / np.pi * np.sqrt(g2 / (g1 * (1 - g1 * g2))))
    check(f"resonator R = {r1}, {r2}: the q that repeats gives the formulas of waist and spot", abs(q["w0"] / want - 1) < 1e-9 and abs(q["w1"] / w1 - 1) < 1e-9, (q, want, w1))
c = B.Resonator(L0, L0, L0, l0)
near("confocal resonator: spot on the mirrors, um", 1e6 * c.mode()["w1"], 1e6 * np.sqrt(l0 * L0 / np.pi), rel=1e-9)
near("confocal resonator: transverse modes half a spacing apart", c.transverse_spacing() / c.fsr(), 0.5, rel=1e-9)
check("resonator with g1 g2 > 1 has no mode", B.Resonator(L0, -1, -1, l0).mode() is None and not B.Resonator(L0, 0.1, 1, l0).stable())

# ---- polarisation ---------------------------------------------------------------------------------------------------
near("Malus: 30 degrees", float(np.sum(abs(P.polarizer(np.radians(30)) @ P.X) ** 2)), 0.75, rel=1e-12)
s = P.stokes(P.waveplate(np.pi / 2, 0) @ P.linear(np.pi / 4))
check("quarter-wave plate, fast axis 0, light at +45: left circular, S3 = +1", np.allclose(s, (1, 0, 0, 1)), s)
f = np.linspace(0, 0.3, 4)
e = np.real(P.LEFT[None, :] * np.exp(-1j * f)[:, None])
check("(1, i) turns counter-clockwise seen towards the source", np.all(np.diff(np.unwrap(np.arctan2(e[:, 1], e[:, 0]))) > 0))
check("half-wave plate turns linear light by twice the angle", np.allclose(P.stokes(P.waveplate(np.pi, np.radians(20)) @ P.X), P.stokes(P.linear(np.radians(40)))))
j = P.waveplate(1.1, 0.4) @ P.polarizer(0.2) @ P.rotator(0.3) @ P.waveplate(0.3, -0.7)
e = P.elliptic(0.3, 0.2)
check("Jones and Mueller matrices give the same Stokes vector", np.allclose(P.stokes(j @ e), P.mueller(j) @ P.stokes(e)))
check("ellipse angles come back", np.allclose(P.ellipse(P.elliptic(0.5, -0.3)), (0.5, -0.3)))
near("KDP: longitudinal V_pi at 632.8 nm from the measured r63, kV", P.half_wave_voltage("KDP", 0.6328) / 1000, 9.02, tol=0.02)
near("KD*P: V_pi at 1064 nm against the 6.6 kV of a commercial cell", P.half_wave_voltage("KD*P", 1.064) / 1000, 6.6, tol=0.3)
v = P.half_wave_voltage("KD*P", 1.064)
near("at V_pi a cell between crossed polarisers is open", float(abs(P.Y @ P.waveplate(np.pi * v / v, np.pi / 4) @ P.X) ** 2), 1.0, rel=1e-12)
near("TGG, 1 T, 1064 nm: 45 degrees need, mm", 1e3 * np.pi / 4 / 40, 1e3 * np.pi / 4 / abs(M.verdet_tgg(1.064)), rel=1e-9)
near("Faraday rotation adds up on the way back, degrees", float(deg(2 * P.faraday_angle(1.064, 1.0, 0.0196))), -89.8, tol=0.1)
near("Kerr: phase pi at the half-wave voltage", P.kerr_retardance(2.4e-12, 0.05, 0.005, P.kerr_half_wave(2.4e-12, 0.05, 0.005)), np.pi, rel=1e-12)
x = np.linspace(-3, 3, 61)
check("MZM: cos^2(pi V/2 Vpi), dark at Vpi, no phase change with both arms", np.allclose(abs(P.mzm(x, 1.5)) ** 2, np.cos(np.pi * x / 3) ** 2) and np.allclose(P.mzm(x, 1.5).imag, 0))
near("MZM with 40:60 arms: smallest output", float(abs(P.mzm(1.5, 1.5, split=0.4)) ** 2), 0.04, rel=1e-9)
near("one arm driven: phase at the half point, degrees", float(deg(np.angle(P.mzm(0.75, 1.5, push_pull=False)))), 45, rel=1e-9)
near("side bands of a phase modulation keep the power", float(P.sidebands(2.0, 20)[0] + 2 * P.sidebands(2.0, 20)[1:].sum()), 1.0, rel=1e-9)
near("the carrier vanishes at a depth of 2.405", float(P.sidebands(2.404826)[0]), 0.0, tol=1e-10)
near("Brewster angle of BK7, degrees", float(deg(P.brewster(1, 1.5168))), 56.60, tol=0.01)
near("no p reflection there", P.fresnel(1, 1.5168, P.brewster(1, 1.5168))["Rp"], 0.0, tol=1e-15)
q = P.fresnel(1.5, 1.0, np.radians(50))
check("total reflection beyond the critical angle", abs(q["Rs"] - 1) < 1e-12 and abs(q["Rp"] - 1) < 1e-12 and abs(q["Ts"]) < 1e-12)

# ---- diffraction ----------------------------------------------------------------------------------------------------
lam = 633e-9
hole = D.opening("circle", 1e-3)
near("limit between the two methods for 5 mm and 512 points, m", D.limit(hole, lam), 0.0771, tol=1e-4)
for z in (0.05, 0.1, 0.15, 0.3, 0.8):
    u = D.propagate(hole, lam, z)
    near(f"round hole, {z} m ({u.method}): intensity on the axis, 4 sin^2(pi N/2)", float(u.intensity[256, 256]), 4 * np.sin(np.pi * D.fresnel_number(1e-3, lam, z) / 2) ** 2, tol=0.02)
    check(f"  and the power is kept ({z} m)", abs(u.power() / hole.power() - 1) < 1e-9)
a, b = D.propagate(hole, lam, 0.9999 * D.limit(hole, lam)), D.propagate(hole, lam, 1.0001 * D.limit(hole, lam))
check("both methods agree where they meet", np.abs(np.interp(b.x, a.x, a.cut()) - b.cut())[abs(b.x) < 1.2e-3].max() < 0.12, np.abs(np.interp(b.x, a.x, a.cut()) - b.cut())[abs(b.x) < 1.2e-3].max())
gb = D.opening("gauss", 0.4e-3)
for z in (0.05, 0.1, 2.0):
    u = D.propagate(gb, lam, z)
    w = 2 * np.sqrt((u.intensity * u.x[None, :] ** 2).sum() / u.intensity.sum())
    near(f"Gaussian beam after {z} m: radius of the Beam tab, mm", 1e3 * w, 1e3 * float(B.spot(B.q_start(0.4e-3, lam, z), lam)), rel=1e-6)
for shape, size, gap, count, tol in (("circle", 1e-3, 0, 5, 0.002), ("slit", 0.4e-3, 0, 5, 0.01), ("double", 0.15e-3, 0.6e-3, 5, 0.03), ("grating", 0.1e-3, 0.3e-3, 6, 0.05)):
    u = D.fraunhofer(D.opening(shape, size, gap, count), lam, 1.0)
    d = np.abs(u.cut() / u.cut().max() - D.far_formula(shape, u.x, size, lam, 1.0, gap, count)).max()
    check(f"far field of the {shape} follows the textbook formula", d < tol, d)
near("Airy: first dark ring, 1.22 lambda z/D, mm", 1e3 * D.airy_radius(1e-3, lam, 1.0), 1.2197 * 0.633, rel=1e-4)
near("the formula is dark there", float(D.far_formula("circle", D.airy_radius(1e-3, lam, 1.0), 1e-3, lam, 1.0)), 0.0, tol=1e-9)
fp = D.FabryPerot(0.95, 1e-3)
nu = (2000.5 + np.linspace(0, 1, 200001)) * fp.fsr()
near("Fabry-Perot: peak distance over measured width = finesse", fp.fsr() / L.fwhm(nu, fp.transmission(nu)), fp.finesse(), rel=5e-4)
near("Fabry-Perot: width = 1/(2 pi photon lifetime)", fp.fsr() / fp.finesse() * 2 * np.pi * fp.photon_lifetime(), 1.0, rel=2e-3)
near("a lossless Fabry-Perot is open at the peak", float(fp.transmission(2000 * fp.fsr())), 1.0, tol=1e-6)
x, y = D.two_beam(np.linspace(0, 5e-6, 100), lam)
check("two-beam interference: both outputs add up to the input", np.allclose(x + y, 1) and x.max() > 0.99 and x.min() < 0.01)
lc = D.coherence_length(lam, 1e-9)
f = np.linspace(-6, 6, 4001)
line = np.exp(-4 * np.log(2) * f ** 2)                              # Gaussian line, width 1 in units of c dl/l^2
vis = abs((line * np.exp(2j * np.pi * f * lc * 1e-9 / lam ** 2)).sum() / line.sum())
near("coherence length: the Fourier transform of the line falls to 1/e", vis, np.exp(-1), rel=1e-3)

# ---- thin films -----------------------------------------------------------------------------------------------------


def by_hand(n, d, lam, th, pol):
    """Characteristic matrix of the stack, written independently of optics_lab.thinfilm."""
    c = [np.sqrt(1 - (n[0] * np.sin(th) / v) ** 2 + 0j) for v in n]
    y = [v * q if pol == "s" else v / q for v, q in zip(n, c)]
    m = np.eye(2, dtype=complex)
    for v, q, w, a in zip(n[1:-1], c[1:-1], d, y[1:-1]):
        b = 2 * np.pi * v * q * w / lam
        m = m @ np.array([[np.cos(b), -1j * np.sin(b) / a], [-1j * a * np.sin(b), np.cos(b)]])
    b, c_ = m @ np.array([1, y[-1]])
    return abs((y[0] * b - c_) / (y[0] * b + c_)) ** 2, 4 * y[0].real * y[-1].real / abs(y[0] * b + c_) ** 2


n, d = [1.0, 2.3 + 0.05j, 1.45, 0.06 + 4.2j, 1.5], [0.07, 0.12, 0.03]
for pol in "sp":
    for th in (0.0, 0.6, 1.3):
        r = T.solve(n, d, 0.55, th, pol)
        R_, T_ = by_hand(n, d, 0.55, th, pol)
        check(f"film with a metal, {pol}, {deg(th):.0f} degrees: R and T of the matrix method", abs(r["R"][0] - R_) < 1e-12 and abs(r["T"][0] - T_) < 1e-12, (r["R"], R_, r["T"], T_))
        check("  the layers absorb what is missing", abs(r["layers"].sum() - r["A"][0]) < 1e-12 and r["layers"].min() > -1e-13, r["layers"].ravel())
    r, f = T.solve([1, 1.5 + 0.2j], [], 0.55, 0.6, pol), P.fresnel(1, 1.5 + 0.2j, 0.6)
    check(f"one surface, {pol}: Fresnel's amplitudes", abs(r["r"][0] - f["r" + pol]) < 1e-12 and abs(r["t"][0] - f["t" + pol]) < 1e-12)
near("quarter wave with n = sqrt(ns): no reflection", float(T.solve([1, np.sqrt(1.5168), 1.5168], [0.55 / 4 / np.sqrt(1.5168)], 0.55)["R"][0]), 0.0, tol=1e-15)
near("MgF2 quarter wave on BK7, %", 100 * float(T.spectrum("air", T.parse_stack("MgF2 q", 0.55), "BK7", 0.55)["R"][0]), 100 * ((1.3785 ** 2 - 1.5185) / (1.3785 ** 2 + 1.5185)) ** 2, rel=1e-3)
nh, nl, ns = (float(M.index(k, 0.633)) for k in ("TiO2", "SiO2", "BK7"))
y = nh ** 2 / ns * (nh / nl) ** 16
near("quarter-wave mirror (HL)^8 H: closed formula", float(T.spectrum("air", T.parse_stack("(TiO2 q; SiO2 q)x8; TiO2 q", 0.633), "BK7", 0.633)["R"][0]), ((1 - y) / (1 + y)) ** 2, rel=1e-9)
near("a half-wave layer changes nothing at its wavelength", float(T.spectrum("air", T.parse_stack("TiO2 h", 0.633), "BK7", 0.633)["R"][0]), ((ns - 1) / (ns + 1)) ** 2, rel=1e-9)
r = T.spectrum("air", [("Au", 5.0)], "BK7", 0.6328, 0.0, "s")
check("5 um of gold: no overflow, nothing comes through", np.isfinite(r["R"][0]) and 0.9 < r["R"][0] < 0.98 and r["T"][0] < 1e-30, r)
z, e2 = T.field("air", T.parse_stack("MgF2 q", 0.55), "BK7", 0.55)
near("field in the substrate carries the transmitted power", e2[-1] * float(M.index("BK7", 0.55)), float(T.spectrum("air", T.parse_stack("MgF2 q", 0.55), "BK7", 0.55)["T"][0]), rel=1e-9)
check("stack: numbers, repeats, complex index", T.parse_stack("(2.1 q; SiO2 94)x2; 2.1+0.01i 50", 0.55) == [("2.1", 0.55 / 8.4), ("SiO2", 0.094), ("2.1", 0.55 / 8.4), ("SiO2", 0.094), ("2.1+0.01i", 0.05)])
for text in ("TiO2", "Xx 50", "TiO2 -5", "-2 50"):
    refused(f"stack: {text!r} is refused", lambda s=text: T.parse_stack(s, 0.55))

# ---- laser ----------------------------------------------------------------------------------------------------------
las = L.Laser(pump=0.3)
near("threshold inversion: gain of a round trip = loss", 2 * las.data["sigma"] * las.inversion_threshold() / las.area, las.gamma(), rel=1e-12)
near("four levels: threshold pump, mW", 1e3 * las.threshold(), 1e3 * las.gamma() * las.area * las.hvp / (2 * las.data["sigma"] * las.data["tau"] * las.eff), rel=1e-12)
r = las.switch_on(10 * las.data["tau"])
near("steady state of the time course = output formula, mW", 1e3 * float(r["power"][-1]), 1e3 * las.output(), rel=1e-3)
near("  and the inversion clamps at threshold", float(r["n"][-1]), 1.0, tol=1e-4)
weak = replace(las, pump=1.15 * las.threshold())
r = weak.switch_on(12 * las.data["tau"], 20000)
p, t = r["power"], r["t"]
k = [i for i in range(1, len(p) - 1) if p[i] > p[i - 1] and p[i] >= p[i + 1] and p[i] > 1.01 * weak.output()]
near("relaxation oscillation: the last periods against the formula, kHz", 1e-3 / float(np.mean(np.diff(t[k][-6:]))), 1e-3 * weak.relaxation(), rel=0.04)
r = replace(las, pump=0.8 * las.threshold()).switch_on()
check("below threshold only a few photons", r["photons"].max() < 100 and replace(las, pump=0.8 * las.threshold()).output() == 0, r["photons"].max())
for pump, hold in ((0.5, 3e-4), (1.0, 2e-4)):
    z = replace(las, pump=pump)
    q = z.q_switch(hold)
    near(f"giant pulse x0 = {q['x0']:.2f}: inversion left, x0 - xf = ln(x0/xf)", q["xf"], L.residual(q["x0"]), tol=1e-6)
    near("  peak photon number x0 - 1 - ln x0", q["peak"] / float(z.power_of(z.inversion_threshold())), L.giant_peak(q["x0"]), rel=2e-3)
    near("  photons made = inversion used", q["inside"] / (z.inversion_threshold() * (q["x0"] - q["xf"])), 1.0, rel=1e-5)
    check("  photon number never negative", q["photons"].min() > 0)
q = replace(las, pump=1.0).passive(0.85, 15, 0.2)
near("passive: starts when the gain covers mirror, loss and absorber", q["x0"], 1.001 * (1 - 2 * np.log(0.85) / las.gamma()), rel=1e-9)
check("passive: a pulse with less energy than its inversion (the absorber takes a part)", 0 < q["energy"] < replace(las, pump=1.0).pulse_energy(q["x0"], q["xf"]) and 1e-9 < q["width"] < 1e-7, q["energy"])
r3 = L.Laser("Ruby", 0.05, 1e-3, 0.3, 0.3, 0.05, 1500, 0.5)
near("three levels: steady state = output formula, W", float(r3.switch_on(6e-3)["power"][-1]), r3.output(), rel=2e-3)
check("three levels need half of the ions for the threshold", r3.threshold() > 0.5 * r3.atoms() / r3.data["tau"] * r3.hvp / r3.eff)
z = replace(las, pump=2.0)
best = L.best_coupling(z)
check("best output mirror: no other one gives more", all(replace(z, out=best).output() >= replace(z, out=o).output() for o in np.linspace(0.01, 0.6, 60)))
t, y = L.train(21, periods=2.9)
near("21 equal modes: peak 21 times the mean", float(y.max()), 21, rel=1e-3)
near("  width 0.886/N of a round trip", L.fwhm(t, y) * 21, 0.886, tol=0.005)
near("  one pulse per round trip: mean of the train", float(y[:-1][(t[:-1] >= -1) & (t[:-1] < 1)].mean()), 1.0, tol=0.01)
t, y = L.train(401, "gauss", periods=0.1, points=20001)
near("Gaussian spectrum: width times bandwidth", L.fwhm(t, y) * 401 / 4, 2 * np.log(2) / np.pi, rel=0.01)
near("time-bandwidth product of a sech2 pulse", L.PRODUCT["sech"], 0.3148, tol=1e-4)
check("modes with random phases give no clean pulse", L.train(21, locked=0.0)[1].max() < 12)

# ---- second harmonic: angles of crystals on sale ----------------------------------------------------------------------
for key, kind, want, tol in (("KDP", 1, 41.2, 0.1), ("KDP", 2, 59.1, 0.1), ("KD*P", 1, 36.6, 0.1), ("KD*P", 2, 53.7, 0.1), ("BBO", 1, 22.8, 0.1)):
    near(f"{key} type {kind}, 1064 nm: theta, degrees", float(deg(N.cut(key, 1.064, kind)[0])), want, tol=tol)
a = N.cut("KTP", 1.064, 2)
check("KTP type II, 1064 nm: theta 90, phi 23.5 degrees", abs(a[0] - np.pi / 2) < 1e-12 and abs(deg(a[1]) - 23.5) < 0.15, deg(a))
near("BBO type I: shortest wavelength that can be doubled, nm (data sheets: 409.6)", 1000 * next(x for x in np.arange(0.408, 0.43, 0.0002) if N.match("BBO", x, 1) is not None), 409.6, tol=2)
check("LiNbO3 does not match 1064 nm at room temperature, 1300 nm it does", N.cut("LiNbO3", 1.064) is None and N.cut("LiNbO3", 1.3) is not None)
no, ne = 1.6545, 1.5392
for th in (0.3, 1.0):
    near(f"uniaxial index at {deg(th):.0f} degrees: the ellipse", N.indices(np.array([no, no, ne]), th, 0.7)[0], 1 / np.sqrt(np.cos(th) ** 2 / no ** 2 + np.sin(th) ** 2 / ne ** 2), rel=1e-12)
s, p3 = N.direction(0.8, 0.5), M.principal("KTP", 1.0)
for n1 in N.indices(p3, 0.8, 0.5):
    near("biaxial index solves Fresnel's equation", float(np.sum(s ** 2 / (n1 ** -2 - p3 ** -2.0))), 0.0, tol=1e-6)
near("walk-off in BBO, mrad (55.9)", 1000 * N.walk_off("BBO", 0.532, *N.cut("BBO", 1.064)), 55.9, tol=0.5)
near("acceptance of KDP type I, 1 cm, mrad (1.1)", 1000 * N.acceptance("KDP", 1.064, 1, *N.cut("KDP", 1.064), 0.01), 1.1, tol=0.05)
near("matched conversion with depletion: tanh^2", float(N.convert(150, 0, 0.01)[1][-1]), np.tanh(1.5) ** 2, rel=1e-6)
near("weak and mismatched: sinc^2", float(N.convert(1, 700, 0.01)[1][-1]), 1e-4 * np.sinc(3.5 / np.pi) ** 2, rel=1e-3)
near("drive: 1 GW/cm2 on 1 mm of BBO, d = 2 pm/V", (N.drive(2e-12, 1e13, 1.064, 1.6545, 1.6545) * 1e-3) ** 2, 8 * np.pi ** 2 * 4e-24 * 1e-6 * 1e13 / (8.8541878e-12 * C * 1.6545 ** 3 * (1.064e-6) ** 2), rel=1e-6)

# ---- photonics --------------------------------------------------------------------------------------------------------
smf = F.Fiber(8.2e-6, 0.0036)                                       # Corning SMF-28: core 8.2 um, index difference 0.36 %
near("SMF-28: numerical aperture (data sheet 0.12)", smf.na(1.31e-6), 0.12, tol=0.005)
near("SMF-28: mode field diameter at 1310 nm, um (9.2 +- 0.4)", 1e6 * smf.mode_field_diameter(1.31e-6), 9.2, tol=0.4)
near("SMF-28: mode field diameter at 1550 nm, um (10.4 +- 0.5)", 1e6 * smf.mode_field_diameter(1.55e-6), 10.4, tol=0.5)
near("SMF-28: group index at 1550 nm (1.4677)", smf.group_index(1.55e-6), 1.4677, tol=1e-3)
check("SMF-28: dispersion at 1550 nm, 16 ... 18 ps/(nm km) (limit 18)", 16 < smf.dispersion(1.55e-6) < 18, smf.dispersion(1.55e-6))
from scipy.optimize import brentq

near("SMF-28: no dispersion near 1310 nm (1304 ... 1324; a pure step index gives a little less)", 1e9 * brentq(smf.dispersion, 1.2e-6, 1.4e-6), 1314, tol=20)
check("SMF-28: one mode at 1550 nm, two at 1310 nm in theory", len(smf.modes(1.55e-6)) == 1 and len(smf.modes(1.31e-6)) == 2)
mm = F.Fiber(50e-6, 0.01)
near("multimode fibre: number of modes V^2/2", sum(2 if q[0] == 0 else 4 for q in mm.modes(0.85e-6)), mm.v(0.85e-6) ** 2 / 2, rel=0.03)
r = np.linspace(1e-8, 9e-6, 200001)
for order, k, u in F.Fiber(8.2e-6, 0.01).modes(0.85e-6)[:4]:
    y = F.Fiber(8.2e-6, 0.01).field(0.85e-6, order, u, r)
    d = np.gradient(y, r)
    i = np.argmin(abs(r - 4.1e-6))
    check(f"LP{order}{k}: field and slope are continuous at the core", abs(y[i + 2] - y[i - 2]) < 1e-3 and abs(d[i + 3] - d[i - 3]) < 2e-3 * np.abs(d).max(), (d[i - 3], d[i + 3]))
near("joint with 1 um offset: exp(-(d/w)^2)", F.gaussian_coupling(5.2e-6, 5.2e-6, 1e-6), np.exp(-(1 / 5.2) ** 2), rel=1e-9)
near("joint of two spot sizes: (2 w1 w2/(w1^2 + w2^2))^2", F.gaussian_coupling(4e-6, 5.2e-6), (2 * 4 * 5.2 / (16 + 5.2 ** 2)) ** 2, rel=1e-9)
near("joint with a gap of 50 um", F.gaussian_coupling(5.2e-6, 5.2e-6, gap=50e-6), 1 / (1 + (50e-6 * 1.55e-6 / (2 * np.pi * 5.2e-6 ** 2)) ** 2), rel=1e-9)


def by_grid(edges, index, lam, count=2, lo=-4e-6, hi=4.8e-6, m=22001):
    """Effective indices from a finite-difference eigenvalue problem (TE), independent of optics_lab.photonics."""
    from scipy.linalg import eigh_tridiagonal
    x = np.linspace(lo, hi, m)
    h, k0, e, eps = x[1] - x[0], 2 * np.pi / lam, [lo - 1e-5, *edges, hi + 1e-5], np.zeros(m)
    for left, right, n in zip(e[:-1], e[1:], index):               # mean of n^2 over each cell
        eps += n * n * np.clip(np.minimum(x + h / 2, right) - np.maximum(x - h / 2, left), 0, None) / h
    w = eigh_tridiagonal(-2 / h ** 2 + k0 ** 2 * eps, np.full(m - 1, 1 / h ** 2), eigvals_only=True, select="i", select_range=(m - count, m - 1))
    return np.sqrt(w[::-1]) / k0


a, b = F.slab_modes(2.0, 1.444, 1.0, 0.8e-6, 1.55e-6), by_grid([0, 0.8e-6], [1.444, 2.0, 1.0], 1.55e-6)
check("waveguide: effective indices of a finite-difference solution", len(a) == 2 and np.abs(np.array(a) - b).max() < 1e-6, (a, b))
check("waveguide, TM: lower index than TE", F.slab_modes(2.0, 1.444, 1.0, 0.8e-6, 1.55e-6, "TM")[0] < a[0])
near("symmetric waveguide: a second mode at d = lambda/(2 sqrt(n1^2 - n2^2)): count just above", len(F.slab_modes(2.0, 1.5, 1.5, 1.0001 * 1.55e-6 / (2 * np.sqrt(4 - 2.25)), 1.55e-6)), 2)
near("  and just below", len(F.slab_modes(2.0, 1.5, 1.5, 0.9999 * 1.55e-6 / (2 * np.sqrt(4 - 2.25)), 1.55e-6)), 1)
ne, no = F.pair_modes(2.0, 1.444, 0.5e-6, 0.3e-6, 1.55e-6)
b = by_grid([-0.25e-6, 0.25e-6, 0.55e-6, 1.05e-6], [1.444, 2.0, 1.444, 2.0, 1.444], 1.55e-6)
check("coupler: even and odd mode of a finite-difference solution", abs(ne - b[0]) < 1e-6 and abs(no - b[1]) < 1e-6, (ne, no, b))
one = F.slab_modes(2.0, 1.444, 1.444, 0.5e-6, 1.55e-6)[0]
f1, f2 = F.pair_modes(2.0, 1.444, 0.5e-6, 3e-6, 1.55e-6)
check("coupler: far apart both modes become that of the single guide", abs(f1 - one) < 1e-5 and abs(f2 - one) < 1e-5 and f1 > one > f2, (f1, one, f2))
kap = np.pi * (ne - no) / 1.55e-6
near("coupler: everything over after pi/(2 kappa)", float(F.coupled_power(kap, np.pi / (2 * kap))), 1.0, rel=1e-12)
near("coupler: a mismatch equal to kappa leaves one half", float(F.coupled_power(kap, np.pi / (2 * np.sqrt(2) * kap), kap)), 0.5, rel=1e-12)
ring = F.Ring()
wl = ring.lam + np.linspace(-0.45, 0.45, 900001) * ring.fsr()
near("ring: finesse = peak distance over measured width", ring.fsr() / L.fwhm(wl, ring.inside(wl)), ring.finesse(), rel=1e-4)
near("ring: critical coupling lets nothing through", float(replace(ring, k1=ring.critical()).through(ring.lam)), 0.0, tol=1e-20)
free = replace(ring, k2=0.05, loss_db_cm=0.0)
check("ring without loss: through + drop = 1", np.allclose(free.through(wl[::500]) + free.drop(wl[::500]), 1))
near("ring without loss, equal couplers: all goes to the drop", float(free.drop(ring.lam)), 1.0, rel=1e-12)
near("GaAs: 1.424 eV in nm", 1e9 * F.gap_wavelength(1.424), 870.7, tol=0.1)
near("LED line width, kT", F.led_width(300) / (300 * 8.617333e-5), 1.795, tol=0.001)
ld = F.LaserDiode(k_factor=1e-14)
near("laser diode, weak damping: bandwidth sqrt(1 + sqrt 2) times the resonance", ld.bandwidth(0.05) / ld.resonance(0.05), np.sqrt(1 + np.sqrt(2)), rel=2e-3)
near("laser diode: threshold rises e-fold in T0", ld.threshold(360) / ld.threshold(300), np.e, rel=1e-12)
pd = F.Detector()
near("photodiode: 1.55 um, 80 %: A/W", pd.responsivity(), 0.8 * 1.55 / 1.239842, rel=1e-6)
near("photodiode: thermal noise of 1 kohm, pA/sqrt(Hz)", 1e12 * float(pd.noise(0.0)[1]) / np.sqrt(pd.bandwidth), 4.07, tol=0.01)
near("bit errors at Q = 6", float(F.bit_errors(6)), 9.87e-10, rel=1e-3)
near("quantum limit for 1e-9: photons per bit", F.quantum_limit(1e-9), 10.0, tol=0.05)
near("sensitivity really gives 1e-9", float(np.log10(F.bit_errors(pd.q(pd.sensitivity())))), -9, tol=1e-6)
p0 = pd.sensitivity(0.02)
_t, cur, bits = F.eye(pd, p0, 40000, per_bit=16)
s0, s1 = float(np.hypot(*pd.noise(0.0))), float(np.hypot(*pd.noise(2 * p0)))
mid = float(pd.current(2 * p0)) * s0 / (s0 + s1)
near("eye diagram: counted bit errors against the formula", float(np.mean((cur.reshape(-1, 16)[:, 8] > mid) != bits)), 0.02, rel=0.12)
n1, n2 = 2.5, 1.5
w = np.linspace(0.6, 1.4, 200001) * 2 * np.pi * C / 1e-6
bad = w[abs(F.stack_bloch(n1, n2, 0.25e-6 / n1, 0.25e-6 / n2, w)) > 1]
near("1D crystal: gap of a quarter-wave stack, 4/pi asin", (bad[-1] - bad[0]) / (2 * np.pi * C / 1e-6), F.quarter_gap(n1, n2), rel=1e-4)
rr = T.solve([1.0] + [n1, n2] * 40 + [1.0], [0.25 / n1, 0.25 / n2] * 40, 2e6 * np.pi * C / np.array([0.99 * bad[-1], 1.01 * bad[0], 1.03 * bad[-1]]))["R"]
check("1D crystal: 40 pairs reflect inside the gap (thin-film code), not beside it", rr[0] > 0.99 and rr[1] > 0.99 and rr[2] < 0.9, rr)
mid = 4 * np.pi * C / (bad[-1] + bad[0])                           # wavelength in the middle of the gap
xs = np.linspace(-1e-6, 4e-6, 20001)
per = 0.25e-6 / n1 + 0.25e-6 / n2
ef = abs(F.stack_field(n1, n2, 0.25e-6 / n1, 0.25e-6 / n2, 40, mid, xs))
near("1D crystal: field falls by exp(-arccosh|cos K|) per period", np.interp(5.1 * per, xs, ef) / np.interp(4.1 * per, xs, ef), float(np.exp(-np.arccosh(abs(F.stack_bloch(n1, n2, 0.25e-6 / n1, 0.25e-6 / n2, 2 * np.pi * C / mid))))), rel=2e-3)
check("  and is continuous at every surface", abs(np.diff(ef)).max() < 0.01, abs(np.diff(ef)).max())
tri = F.Crystal("triangular", 0.2, 12.0)
tm = F.gaps(tri.bands("TM"))
near("2D crystal, triangular rods (MIT MPB: 0.27507): lower edge", tm[0][1], 0.275066, rel=0.004)
near("  upper edge (0.44629)", tm[0][2], 0.446290, rel=0.004)
near("  second gap, bands 3-4 (0.56358)", tm[1][1], 0.563583, rel=0.01)
near("  (0.59306)", tm[1][2], 0.593059, rel=0.004)
check("  no TE gap below band 4, as MPB finds", all(q[0] >= 4 for q in F.gaps(tri.bands("TE"), 0.02)), F.gaps(tri.bands("TE"), 0.02))
sq = F.gaps(F.Crystal("square", 0.2, 8.9).bands("TM"))[0]
near("square rods, eps 8.9, r = 0.2 a (textbook 31.4 %): size of the gap, %", 200 * (sq[2] - sq[1]) / (sq[2] + sq[1]), 31.4, tol=0.5)
same = F.Crystal("square", 0.3, 2.25, 2.25)
near("no contrast: light of a uniform medium", float(same.solve([0.5, 0.2], "TE", 1)[0]), np.hypot(0.5, 0.2) / 1.5 / (2 * np.pi), rel=1e-9)

# ---- commands and texts -----------------------------------------------------------------------------------------------
for s, want in (("çift yarık başlat", [("kind", "double"), ("run", None)]), ("beş yüz otuz iki nanometre", [("lam", 532.0)]), ("Pockels 3 kV", [("kind", "pockels"), ("volts", 3000.0)]), ("KD*P başlat", [("kind", "KD*P"), ("run", None)]),
                ("double slit start", [("kind", "double"), ("run", None)]), ("Q switch start", [("kind", "active"), ("run", None)]), ("mod kilitleme", [("kind", "locked")]), ("yansıma önleyici", [("kind", "ar")]), ("kırınım ağı", [("kind", "grating")]),
                ("ikinci harmonik 1064 nm", [("page", "shg"), ("lam", 1064.0)]), ("ekran 2 m", [("z", 2.0)]), ("fotonik kristal başlat", [("kind", "crystal"), ("run", None)]), ("ring resonator", [("kind", "ring")]), ("rezonatör", [("kind", "cavity")]), ("LED", [("kind", "source")]), ("fiber 1310 nm", [("kind", "fiber"), ("lam", 1310.0)]), ("Ti:safir lazer", [("page", "laser"), ("medium", "Ti:Al2O3")]), ("durdur", [("stop", None)]), ("bla bla", [])):
    check(f"command: {s}", parse(s) == want, parse(s))
import re

from optics_lab.texts import HELP
from optics_lab.texts import T as TEXTS

field = lambda s: sorted(re.findall(r"\{(\w+)", s))  # noqa: E731
check("texts: Turkish and English with the same fields", all(len(v) == 2 and v[0] and v[1] and field(v[0]) == field(v[1]) for v in TEXTS.values()), [k for k, v in TEXTS.items() if field(v[0]) != field(v[1])])
check("help says that no laser safety class is given", "güvenlik sınıfı" in HELP[0] and "safety class" in HELP[1])
src = "".join((ROOT / "optics_lab" / "pages" / f).read_text(encoding="utf-8") for f in ("beam.py", "polar.py", "waves.py", "film.py", "laser.py", "shg.py", "photon.py", "base.py"))
used = set(re.findall(r'\bt\("([\w*:]+)"', src))
check("texts: every key in the pages exists", all(k in TEXTS for k in used if not k.endswith("_")), [k for k in used if k not in TEXTS and not k.endswith("_")])

# ---- window -----------------------------------------------------------------------------------------------------------
try:
    import tkinter as tk
    root = tk.Tk()
except Exception as exc:
    root = None
    print(f"SKIP window ({exc})")
if root is not None:
    from optics_lab.gui import App
    errors = []
    root.report_callback_exception = lambda *e: errors.append(repr(e[1]))
    app = App(root)

    def pump(sec, until=None):
        end = time.time() + sec
        while time.time() < end and not (until and until()):
            root.update()
            time.sleep(0.004)

    tmp = Path(tempfile.mkdtemp())
    for key, page in app.pages.items():
        app.show_page(key)
        for kind in page.kinds:
            check(f"{key}: a command leads to {kind}", PAGE_OF[kind] == key)
            app.page.set_kind(kind)
            app.start()
            pump(40, lambda: app.page.ready and app.worker is None or app.failed or errors)
            pump(0.15)
            app.page.seek(0.5)
            t = app.page.table()
            check(f"window: {key}, {kind} runs", app.page.ready and t is not None and len(t[1]) > 10 and app.page.info_lines and not errors and app.failed is None, (errors, app.failed, app.status.cget("text")))
            if errors or app.failed:
                errors.clear()
                app.failed = None
        f = tmp / f"{key}.csv"
        app.save_data(str(f))
        check(f"window: {key}, data saved", len(f.read_text(encoding="utf-8").splitlines()) > 10)
    app.save_picture(str(tmp / "a.png"))
    app.save_animation(str(tmp / "a.gif"), frames=4)
    check("picture and animation can be saved", (tmp / "a.png").stat().st_size > 5000 and (tmp / "a.gif").stat().st_size > 5000)
    # own data in a stack
    app.show_page("film")
    (tmp / "anatas film.csv").write_text("Energy (eV);n;k\n" + "\n".join(f"{e:.1f};{2.4 + 0.05 * e:.3f};{max(0, e - 3.2) * 0.3:.3f}".replace(".", ",") for e in np.arange(1.0, 4.1, 0.1)), encoding="utf-8")
    app.page.load(str(tmp / "anatas film.csv"))
    app.page.set_kind("own")
    app.page.put("stack", "anatas_film 60")
    app.page.put("from", 350)
    app.start()
    check("own n, k file: usable by its name, absorbs below 390 nm", app.page.ready and app.page.table()[1][0][3] > 0.02 and app.page.table()[1][-1][3] < 1e-9, app.status.cget("text"))
    for page, kind, name, value, word in (("film", "own", "stack", "Unobtanium 50", "Unobtanium"), ("film", "own", "back", "wood", "wood"), ("beam", "path", "system", "100; q7", "q7"), ("shg", "BBO", "lam", 3000, "BBO"), ("waves", "circle", "size", 20, "20"),
                                          ("laser", "passive", "pump", 0.2, ""), ("photon", "fiber", "mode", 9, ""), ("photon", "guide", "ncore", 1.2, ""), ("photon", "coupler", "thick", 60, ""), ("beam", "path", "lam", "abc", app.t("lam"))):
        app.show_page(page)
        app.page.set_kind(kind)
        app.page.put(name, value)
        app.start()
        check(f"window: {page}, {name} = {value}: explained in the status line, nothing runs", word in app.status.cget("text") and not app.page.playing and not errors and app.failed is None and str(app.status.cget("fg")) == app.pal["err"], (app.status.cget("text"), app.failed))
    app.show_page("shg")
    app.page.set_kind("LiNbO3")
    app.page.put("lam", 1064)
    app.start()
    root.update()
    check("no phase matching: said in words, no error", "1064" in "".join(app.page.info_lines) and app.failed is None and not errors)
    app.command("çift yarık 532 nm")
    pump(20, lambda: app.page.ready)
    check("command: changes tab, experiment and wavelength", app.page.key == "waves" and app.page.kind == "double" and app.page.get("lam") == "532" and app.page.ready)
    root.geometry("1366x728+0+0")
    for lang in ("tr", "en"):
        app.set_language(lang)
        for key, page in app.pages.items():
            app.show_page(key)
            for kind in page.kinds:
                app.page.set_kind(kind)
                root.update()
                low = app.left.winfo_y() + app.left.winfo_height()
                check(f"1366 x 768, {lang}: {key}, {kind}: form leaves room for the results", app.side.winfo_height() - low >= 120, app.side.winfo_height() - low) if app.side.winfo_height() - low < 120 or kind == page.kinds[0] else results.append(True)
    check("language switch rebuilds the window", app.tabs["laser"].cget("text") == "Laser" and not errors, errors)
    pump(30, lambda: app.worker is None)
    app.close()

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
