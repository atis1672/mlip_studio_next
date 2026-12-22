"""Structure and trajectory analysis (stage 48): every analysis against a case whose answer is known.

Crystals (fcc, hcp, bcc, SrTiO3, L1_2, B2, wurtzite cell shapes), a random walk with a set D, harmonic oscillators with a set
frequency, bonds that break at a set rate, one water dimer, point defects made on purpose, a glass fragment; then the ready
sets, the report files and (with a display) the window.
"""
import json, os, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
if hasattr(sys.stdout, "reconfigure"):                             # output sent to a file or a pipe on Windows
    sys.stdout.reconfigure(errors="replace")
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (not cond and str(extra)) else ""))


tmp = Path(tempfile.mkdtemp(prefix="analysis_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"

import numpy as np
from ase import Atoms
from ase.build import bulk, fcc111, molecule
from ase.io import read, write
from ase.spacegroup import crystal

from core.analysis import REGISTRY, runner, templates
from core.analysis.base import AnalysisError, Cancelled, bond_cutoffs, neighbours, set_lang
from core.analysis.dynamics import msd_fft
from core.analysis.local import KINDS, crystal_types, steinhardt
from core.analysis.trajectory import Trajectory, load, molecules

set_lang("en")


def go(key, tr, **p):
    a = REGISTRY[key]
    return a.run(tr if isinstance(tr, Trajectory) else Trajectory([tr]), {**a.defaults(), **p}, lambda f: None)


def near(a, b, tol):
    return abs(a - b) <= tol


# ---------------------------------------------------------------- crystals
cu = bulk("Cu", cubic=True).repeat(3)
mg = bulk("Mg").repeat((4, 4, 3))
fe = bulk("Fe", cubic=True).repeat(3)
r = go("coordination", cu)
check("fcc: 12 neighbours", near(r.values["Cu"]["total"], 12, 1e-9) if "total" in r.values.get("Cu", {}) else "12.00" in r.lines[0], r.lines)
for name, a in (("fcc", cu), ("hcp", mg), ("bcc", fe)):
    b = a.copy()
    b.rattle(0.05, seed=1)
    c = np.bincount(crystal_types(b), minlength=5)
    check(f"crystal type: every atom of shaken {name} is {name}", c[KINDS.index(name)] == len(b), c)
liq = Atoms("Cu108", positions=np.random.default_rng(0).random((108, 3)) * 11, cell=[11] * 3, pbc=True)
check("crystal type: random points are not a crystal", (crystal_types(liq) == 4).mean() > 0.95)
sl = fcc111("Cu", (4, 4, 6), vacuum=8, periodic=True)
c = np.bincount(crystal_types(sl), minlength=5)
check("crystal type: a slab with two surfaces: inside fcc, the outer layers not", c[0] == 64 and c[4] == 32, c)
check("Steinhardt of perfect fcc: q4 0.1909, q6 0.5745; hcp 0.097, 0.485", near(steinhardt(cu, 4)[0], 0.1909, 1e-3) and near(steinhardt(cu, 6)[0], 0.5745, 1e-3)
      and near(steinhardt(bulk("Mg", a=3.2, c=3.2 * np.sqrt(8 / 3)).repeat((4, 4, 3)), 4)[0], 0.0972, 1e-3)
      and near(steinhardt(bulk("Mg", a=3.2, c=3.2 * np.sqrt(8 / 3)).repeat((4, 4, 3)), 6)[0], 0.4848, 1e-3))

r = go("rdf", bulk("Al", a=4.05).repeat(4), rmax=6)
v = r.values["Al-Al"]
check("g(r) of fcc in a slanted cell: first peak at a/sqrt2, 12 neighbours", near(v["first_peak_a"], 4.05 / 2 ** .5, 0.03) and near(v["coordination"], 12, 1e-6), v)
gas = Trajectory([Atoms("Ar400", positions=np.random.default_rng(k).random((400, 3)) * 25, cell=[25] * 3, pbc=True) for k in range(10)])
r = go("rdf", gas, rmax=10, bins=40)
g = r.plots[0].series[0][2]
check("g(r) of random points is 1", np.abs(g[10:] - 1).max() < 0.08, np.abs(g[10:] - 1).max())

sto = crystal(["Sr", "Ti", "O"], [(0, 0, 0), (.5, .5, .5), (.5, .5, 0)], spacegroup=221, cellpar=[3.905] * 3 + [90] * 3)
r = go("polyhedra", sto)
o = r.values["octahedron"]
check("SrTiO3: one perfect octahedron per cell, no tilt, tolerance factor 1", near(o["quadratic_elongation"], 1, 1e-9) and near(o["angle_variance_deg2"], 0, 1e-9)
      and near(o["volume_a3"], 4 / 3 * 1.9525 ** 3, 1e-6) and near(r.values["bridge_angle_deg"], 180, 1e-6) and near(r.values["observed_tolerance"], 1, 1e-9), r.values)
off = sto.copy()
off.positions[[s == "Ti" for s in off.symbols], 2] += 0.12
r = go("polyhedra", off)
check("Ti moved 0.12 Å off centre is measured as 0.12 Å", near(r.values["octahedron"]["off_centre_a"], 0.12, 1e-6), r.values)


def tilted(deg):
    """a0a0c+-like cell: corner-sharing octahedra of a sqrt2 x sqrt2 x 1 cell turned about c."""
    d, th = 1.95, np.radians(deg)
    a = 2 * d * np.cos(th) * np.sqrt(2)
    pos, sym = [], []
    for k, (x, y) in enumerate(((0, 0), (.5, .5))):
        ce = np.array([x * a, y * a, 0])
        s = 1 if k == 0 else -1
        sym.append("Ti"); pos.append(ce)
        sym.append("O"); pos.append(ce + [0, 0, d])
        if k == 0:
            for q in range(4):
                ph = np.pi / 4 + q * np.pi / 2 + s * th
                sym.append("O"); pos.append(ce + [d * np.cos(ph), d * np.sin(ph), 0])
    return Atoms(sym, positions=pos, cell=[a, a, 2 * d], pbc=True)


r = go("polyhedra", tilted(10).repeat((2, 2, 2)), centre="Ti", ligand="O")
b = r.values["bridge_angle_deg"]
check("octahedra turned by 10°: in-plane Ti-O-Ti 160°, along c 180° (mean 166.7°); octahedra still perfect", near(b, (2 * 160 + 180) / 3, 0.01) and near(r.values["octahedron"]["quadratic_elongation"], 1, 1e-9), r.values)
r = go("angles", sto)
check("SrTiO3 angles: O-Ti-O at 90 and 180", [round(x) for x in r.values["O-Ti-O"]["peaks_deg"]] == [90, 180], r.values["O-Ti-O"])
r = go("bonds", sto)
check("bond lengths of SrTiO3", "1.9525" in " ".join(r.lines) and "2.7613" in " ".join(r.lines), r.lines)
r = go("summary", sto)
try:
    import spglib  # noqa: F401
    want_sg = "221"
except ImportError:                                                    # an interface environment from before 2.3.0
    want_sg = "spglib"
check("summary: density and space group (or why there is none)", any("5.117" in x for x in r.lines) and any(want_sg in x for x in r.lines), r.lines)

# ---------------------------------------------------------------- alloys
l12 = bulk("Cu", cubic=True).repeat(3)
s = np.array(l12.get_chemical_symbols()); s[::4] = "Au"; l12.set_chemical_symbols(s)
al = go("order", l12).values["alpha"]
check("Warren-Cowley: L1_2 Cu3Au gives -1/3 for Au-Cu and +1 for Au-Au", near(al["Au-Cu"], -1 / 3, 1e-9) and near(al["Au-Au"], 1, 1e-9), al)
b2 = bulk("Fe", cubic=True).repeat(4)
s = np.array(b2.get_chemical_symbols()); s[::2] = "Al"; b2.set_chemical_symbols(s)
al = go("order", b2).values
check("Warren-Cowley: B2 FeAl gives -1, first shell of 8", near(al["alpha"]["Al-Fe"], -1, 1e-9) and near(al["neighbours"], 8, 1e-9), al)
rnd = bulk("Cu", cubic=True).repeat(6)
s = np.array(rnd.get_chemical_symbols()); s[:432] = "Au"; rnd.set_chemical_symbols(np.random.default_rng(1).permutation(s))
check("Warren-Cowley: a random alloy is close to 0", abs(go("order", rnd).values["alpha"]["Au-Cu"]) < 0.03)

# ---------------------------------------------------------------- defects (cubic and slanted cells, atoms in another order, a shift)
ref = bulk("NaCl", "rocksalt", a=5.64, cubic=True).repeat(3)
for name, base in (("cubic", ref), ("slanted", bulk("NaCl", "rocksalt", a=5.64).repeat(5))):
    write(tmp / "ref.extxyz", base)
    d = base.copy()
    sy = np.array(d.get_chemical_symbols())
    na, cl = np.nonzero(sy == "Na")[0], np.nonzero(sy == "Cl")[0]
    d.symbols[cl[7]] = "Na"                                             # antisite
    d.rattle(0.05, seed=3)
    d.positions += [0.4, -0.3, 0.2]                                     # a common shift is not damage
    d += Atoms("Na", positions=[d.positions[na[3]] + [1.41] * 3])       # interstitial
    del d[na[20]]                                                       # vacancy
    d = d[np.random.default_rng(2).permutation(len(d))]
    d.wrap()
    v = go("defects", d, reference=str(tmp / "ref.extxyz")).values
    check(f"point defects ({name} cell): one Na vacancy, one Na interstitial, one Na on a Cl site", v["vacancies"] == {"Na": 1} and v["interstitials"] == {"Na": 1} and v["antisites"] == {"Na@Cl": 1}, v)
v = go("defects", Trajectory([ref, ref.copy()])).values
check("no defect in the perfect crystal", not v["vacancies"] and not v["interstitials"] and not v["antisites"] and v["displaced"] == 0, v)

# ---------------------------------------------------------------- motion
rng = np.random.default_rng(5)
D, dt = 2.0e-5, 50.0                                                    # cm2/s, fs
step = np.sqrt(2 * D * 10 * dt)                                        # 1 cm2/s = 10 A2/fs
L = 12.0
walk = np.cumsum(rng.normal(0, step, (3000, 200, 3)), 0) + rng.random((200, 3)) * L
frames = [Atoms("Li200", positions=p % L, cell=[L] * 3, pbc=True) for p in walk]
r = go("diffusion", Trajectory(frames, dt))
vals = json.dumps(r.values)
v = r.values["Li"]
check("random walk wrapped into the cell: D = 2.0e-5 cm²/s comes back within 10 %, and says that it diffuses", near(v["D_cm2_s"] / D, 1, 0.10) and near(v["alpha"], 1, 0.1) and v["state"] == "diffuses", vals)
spread = []
for k in range(12):
    q = np.random.default_rng(100 + k)
    w1 = Trajectory([Atoms("Li60", positions=p) for p in np.cumsum(q.normal(0, step, (600, 60, 3)), 0)], dt)
    v = go("diffusion", w1).values["Li"]
    spread.append((v["D_cm2_s"], v["error"]))
sd, er = np.std([a for a, _b in spread], ddof=1), np.mean([b for _a, b in spread])
check("the error bar of D is as large as the scatter between independent runs (within a factor 1.7)", 1 / 1.7 < er / sd < 1.7, (sd, er))
x = rng.normal(size=(300, 4, 3)).cumsum(0)
direct = np.array([((x[m:] - x[:300 - m]) ** 2).sum(-1).mean(0) for m in range(300)])
got = np.asarray(msd_fft(x))
check("MSD by Fourier transform equals the direct sum", np.allclose(got.sum(-1), direct, atol=1e-8), (got.shape, direct.shape))
sk = np.array([[6., 0, 0], [-3, 5.2, 0], [0, 0, 6]])
w2 = np.cumsum(rng.normal(0, 0.3, (200, 30, 3)), 0)
w2 -= w2.mean(1, keepdims=True)
f2 = [Atoms("He30", positions=p, cell=sk, pbc=True) for p in w2]
[f.wrap() for f in f2]
u = Trajectory(f2, 1.0).unwrapped()
check("unwrapping in a slanted cell gives the real path back", np.allclose(u - u[0], w2 - w2[0], atol=1e-6))

tt = np.arange(4000) * 1.0
wn = 1000.0
om = 2 * np.pi * wn * 2.99792458e-5
osc = [Atoms("H2O", positions=[[0, 0, 0], [0.96 + 0.05 * np.cos(om * q), 0, 0], [0, 0.96 + 0.05 * np.sin(om * q), 0]]) for q in tt]
r = go("vdos", Trajectory(osc, 1.0))
p = r.plots[0]
top = max(p.series, key=lambda z: np.max(z[2]))
pk = np.asarray(top[1])[np.argmax(top[2])]
check("vibrations: an oscillator of 1000 cm⁻¹ gives its peak there (±10)", near(pk, wn, 10), pk)

t4 = np.arange(3000) * 4.0
o1, o2 = (2 * np.pi * q * 2.99792458e-5 for q in (1000.0, 3600.0))
two_ = [Atoms("OH", positions=[[0, 0, 0], [2 + 0.05 * np.cos(o1 * q), 0.05 / 3.6 * np.cos(o2 * q), 0]]) for q in t4]
r = go("vdos", Trajectory(two_, 4.0), elements="H")
x_, y_ = max(r.plots[0].series, key=lambda z: np.max(z[2]))[1:]
h = [y_[np.abs(x_ - q) < 40].max() for q in (1000, 3600)]
check("vibrations: with a frame every 4 fs an O-H stretch of 3600 cm⁻¹ is as strong as a 1000 cm⁻¹ motion of the same energy", 0.85 < h[1] / h[0] < 1.15 and any(near(q, 3600, 15) for q in r.values["peaks_cm1"]), (h, r.values))

tau, dtr = 500.0, 20.0                                                 # fs: a neighbour leaves with rate 1/tau
n, nf = 400, 600
fr = []
grid = np.stack(np.meshgrid(*[np.arange(8)] * 3, indexing="ij"), -1).reshape(-1, 3)[:n] * 8.0
life = -tau * np.log((np.arange(n) + 0.5) / n)                          # exponential lifetimes, evenly spread instead of drawn
for k in range(nf):
    state = life > k * dtr
    pos = np.concatenate([grid, grid + np.where(state, 2.0, 3.9)[:, None] * [1, 0, 0]])
    fr.append(Atoms("Zn400O400", positions=pos, cell=[64] * 3, pbc=True))
r = go("residence", Trajectory(fr, dtr), centre="Zn", neighbour="O", cutoff=3.0)
tr_v = [v for k, v in r.values.items() if isinstance(v, (int, float)) and "ps" in k]
check("residence: bonds broken at a rate of 1/0.5 ps live 0.5 ps (±10 %)", any(near(v, tau / 1000, 0.05) for v in tr_v), r.values)
r = go("drift", Trajectory([cu, cu.copy()], 1.0))
check("drift: identical frames do not move", r.values["Cu"]["rmsd_end_a"] < 1e-9 and r.values["lindemann"] < 1e-9, r.values)

# ---------------------------------------------------------------- water, molecules, layers, glass
w = molecule("H2O")
th = np.radians(104.5 / 2)
oh = 0.957
one = np.array([[0, 0, 0], [oh, 0, 0], [oh * np.cos(2 * th), oh * np.sin(2 * th), 0]])
two = np.array([[2.9, 0, 0], [2.9 + oh * np.cos(th), 0, oh * np.sin(th)], [2.9 + oh * np.cos(th), 0, -oh * np.sin(th)]])
dim = Atoms("OH2OH2", positions=np.vstack([one, two]) + 5, cell=[15] * 3, pbc=True)
r = go("hbonds", dim)
check("a linear water dimer (O-O 2.9 Å) has one hydrogen bond", near(r.values["per_frame"], 1, 1e-9) and near(r.values["distance_a"], 2.9, 1e-9) and near(r.values["angle_deg"], 0, 0.01), r.values)
far = dim.copy(); far.positions[3:] += [1.0, 0, 0]
r2 = go("hbonds", far)
check("the same pair at 3.9 Å has none", r2.values.get("per_frame", 0) == 0, r2.values)
r2 = go("hbonds", Trajectory([dim] * 73 + [far] * 657, 10.0))
check("hydrogen-bond lifetime comes out also when the number of frames is not a multiple of the limit", 0.2 < r2.values.get("lifetime_ps", 0) < 0.6, r2.values)      # one bond of 0.73 ps: 0.37
_l, g = molecules(dim)
check("two molecules are found, also through the cell face", len(g) == 2 and len(molecules(Atoms("OH2", positions=(one + [14.8, 5, 5]) % 15, cell=[15] * 3, pbc=True))[1]) == 1)
gone = dim.copy(); gone.positions[1] += [0, -4, 0]
r = go("species", Trajectory([dim, gone], 1.0))
check("species: a proton that leaves turns one H2O into HO + H", any("H2O" in x for x in r.lines) and any("HO" in x.replace("H2O", "") for x in r.lines + [str(q) for tb in r.tables for q in tb.rows]), r.lines)
r = go("layers", fcc111("Cu", (2, 2, 5), vacuum=8, periodic=True))
check("layers: a 5-layer slab, spacing 2.084 Å", "5 layers" in r.lines[0] and any("2.08" in str(q) for tb in r.tables for q in tb.rows), r.lines)
r = go("profile", fcc111("Cu", (2, 2, 5), vacuum=8, periodic=True), cube="yes")
check("profile writes a cube file on request", any(k.endswith(".cube") for k in r.files))
qz = crystal(["Si", "O"], [(0.4697, 0, 1 / 3), (0.4135, 0.2669, 0.2144)], spacegroup=152, cellpar=[4.916, 4.916, 5.4054, 90, 90, 120]).repeat(2)
r = go("network", qz)
check("quartz: every Si is Q4, every O bridges", near(r.values["Si"]["Q4"], 100, 1e-9) and near(r.values["oxygen_percent"]["2"], 100, 1e-9), r.values)
r = go("network", Atoms("SiO4", positions=np.vstack([[0, 0, 0], 1.62 / 3 ** .5 * np.array([[1, 1, 1], [1, -1, -1], [-1, 1, -1], [-1, -1, 1]])]) + 5, cell=[10] * 3, pbc=True))
check("a lone SiO4 is Q0", near(r.values["Si"]["Q0"], 100, 1e-9), r.values)
i, j, _d, _v = neighbours(sto, bond_cutoffs(sto.symbols), half=True)
check("each bond is counted once, also between images of a small cell", len(i) == 18, len(i))      # 3 O, each with 2 Ti and 4 Sr

# ---------------------------------------------------------------- files and time
write(tmp / "a.extxyz", [Atoms("H", positions=[[k, 0, 0]], info={"time_fs": 25.0 * k}) for k in range(4)])
q = load(tmp / "a.extxyz")
check("the time between frames is read from the file", q.time_known and q.dt_fs == 25)
job = tmp / "proj" / "Runs" / "JOB1" / "x"
job.mkdir(parents=True)
write(job / "nvt_trajectory.extxyz", [Atoms("H", positions=[[k, 0, 0]]) for k in range(4)])
(job.parent / "job_spec.json").write_text(json.dumps({"steps": [{"id": "nvt", "params": {"timestep_fs": 0.5, "traj_interval": 20}}]}), encoding="utf-8")
q = load(job / "nvt_trajectory.extxyz")
check("older trajectories: the time comes from the job settings", q.time_known and q.dt_fs == 10)
write(tmp / "b.extxyz", [Atoms("H"), Atoms("H")])
check("without either the time is marked unknown", not load(tmp / "b.extxyz").time_known)
try:
    Trajectory([Atoms("H"), Atoms("H2")])
    check("a changing number of atoms is refused with a reason", False)
except AnalysisError as exc:
    check("a changing number of atoms is refused with a reason", "atoms" in str(exc))
src = (ROOT / "services/calculators/mlip_worker.py").read_text(encoding="utf-8")
check("the worker writes the time into both kinds of MD trajectory", src.count('.info["time_fs"] = ') == 2)

# ---------------------------------------------------------------- sets
want = {"alloy": cu, "perovskite": sto, "surface": sl, "molecule": molecule("CH3CH2OH"), "glass": qz.repeat(2)}
for k, a in want.items():
    check(f"suggested set: {k}", templates.suggest(Trajectory([a])) == k, templates.suggest(Trajectory([a])))
grid2 = Atoms(cell=[12.4] * 3, pbc=True)
for x in np.ndindex(4, 4, 4):
    m = Atoms("OH2", positions=one + np.array(x) * 3.1 + 0.5)
    grid2 += m
check("suggested set: liquid", templates.suggest(Trajectory([grid2])) == "liquid")
lco = crystal(["Li", "Co", "O"], [(0, 0, .5), (0, 0, 0), (0, 0, .24)], spacegroup=166, cellpar=[2.816, 2.816, 14.05, 90, 90, 120]).repeat((3, 3, 1))
bat = next(x for x in templates.TEMPLATES if x.key == "battery")
check("suggested set: battery, with Li as the centre", templates.suggest(Trajectory([lco])) == "battery" and templates.fitted(bat, Trajectory([lco] * 60))["residence"]["centre"] == "Li")
check("a single structure: a ready set leaves out what needs a trajectory", set(templates.fitted(bat, Trajectory([lco]))) == {"summary", "rdf", "coordination"}, set(templates.fitted(bat, Trajectory([lco]))))
bad = [(x.key, k, p) for x in templates.TEMPLATES for k, v in x.steps.items() for p in ([None] if k not in REGISTRY else [q for q in v if q not in REGISTRY[k].defaults()])]
check("every set names only existing analyses and settings", not bad, bad)
check("every analysis is in at least one set", not set(REGISTRY) - {k for x in templates.TEMPLATES for k in x.steps}, set(REGISTRY) - {k for x in templates.TEMPLATES for k in x.steps})
f = templates.save_own("Benim takım: MOF/su", {"rdf": {"rmax": 6}})
(templates.folder() / "bozuk.json").write_text("{", encoding="utf-8")
own = templates.own_templates()
check("own set: saved, read back; a damaged file does not hide the others", len(own) == 1 and own[0].steps == {"rdf": {"rmax": 6}} and own[0].own)
check("own set: deleted; a ready set or a path outside cannot be", templates.delete_own(own[0].key) and not templates.own_templates() and not templates.delete_own("general") and not templates.delete_own("own:../x"))
missing = [a.key for a in REGISTRY.values() if not (a.tr and a.en and a.about_tr and a.about_en and all(p.tr and p.en for p in a.params))]
check("every analysis and setting has a Turkish and an English name", not missing, missing)

# ---------------------------------------------------------------- the whole run, every set on a structure that does not fit it too
for lang in ("tr", "en"):
    tr = Trajectory([dim] * 60, 1.0, "su.extxyz")
    st = {k: {} for k in REGISTRY}
    out = runner.run(tr, st, lang)
    odd = [(k, w_) for k, _t, r_, w_ in out if r_ is None and ("Error" in w_ or "hata" in w_)]
    check(f"all analyses on a water dimer ({lang}): each works or says why not", len(out) == len(REGISTRY) and not odd, odd)
for name, a in (("SrTiO3", sto), ("one atom", Atoms("H")), ("slab", sl), ("quartz", qz), ("LiCoO2", lco)):
    out = runner.run(Trajectory([a] * 60, 1.0), {k: {} for k in REGISTRY}, "en")
    odd = [(k, w_) for k, _t, r_, w_ in out if r_ is None and "Unexpected" in w_]
    check(f"all analyses on {name}: no unexpected error", not odd, odd)
d = runner.report_dir(tmp / "proj")
tr = Trajectory([dim, gone] * 30, 1.0, "su.extxyz")
steps = {"summary": {}, "rdf": {}, "hbonds": {}, "order": {}}
out = runner.run(tr, steps, "tr")
sv = runner.save(d, tr, out, steps, "tr", "su.extxyz")
md = sv["md"].read_text(encoding="utf-8")
check("report: Turkish text, pictures, CSV files, values, and the reason for what was not done", "Yapı ve yörünge analizi" in md and "Yapılmadı" in md and list(d.glob("*.png")) and list(d.glob("*.csv"))
      and "rdf" in json.loads(sv["values"].read_text(encoding="utf-8")))
check("report: every picture it names exists", all((d / x.split(")")[0]).exists() for x in md.split("](")[1:]))
check("a second report in the same second gets its own folder", runner.report_dir(tmp / "proj") != d)
try:
    runner.run(tr, steps, "en", None, lambda: True)
    check("stop ends the run", False)
except Cancelled:
    check("stop ends the run", True)

# ---------------------------------------------------------------- window
if os.environ.get("DISPLAY") or sys.platform in ("win32", "darwin"):
    import tkinter as tk
    from ui.workbench.analysis_window import AnalysisWindow
    try:
        root = tk.Tk()
    except tk.TclError:
        root = None
    if root is not None:
        write(tmp / "dimer.extxyz", [Atoms(a, info={"time_fs": 5.0 * k}) for k, a in enumerate([dim, gone] * 30)])
        win = AnalysisWindow(root, tmp / "proj")
        check("window: the job's trajectory is offered", any("nvt_trajectory" in p for _n, p in win.choices), win.choices)
        win.set_file(str(tmp / "dimer.extxyz"), wait=True)
        root.update()
        check("window: time, frames and a set are filled in from the file", win.dt_var.get() == "5" and win.last_var.get() == "60" and any(win.on.values()), (win.dt_var.get(), win.last_var.get()))
        for k in win.on:
            win.on[k] = k in ("summary", "rdf", "species")
        win.run(wait=True)
        root.update()
        check("window: run, report saved, states shown", bool(win.saved) and win.saved["md"].exists() and win.tree.set("rdf", "state") and not win.tree.set("vdos", "state"), win.status.get())
        win.tree.selection_set("rdf")
        root.update()
        check("window: the chosen analysis shows its lines and its plot", win.figure is not None and "O" in win.text.get("1.0", "end"))
        settle_end = time.time() + 0.3
        while time.time() < settle_end:
            root.update()
        win.text.update_idletasks()
        check("window: the last line of the result text is in view", win.text.dlineinfo("end-1c") is not None)
        win.params["rdf"]["rmax"] = "abc"
        win.run(wait=True, only="rdf")
        root.update()
        check("window: a wrong setting is explained and not a crash", win.results["rdf"][0] is None and "rmax" in win.results["rdf"][1], win.results["rdf"])
        win.save_set("deneme")
        check("window: own set saved and chosen", win.sets[win.set_cb.current()].own and str(win.b_delete.cget("state")) == "normal")
        win.delete_set(ask=False)
        check("window: own set deleted", not any(x.own for x in win.sets))
        win.first_var.set("50"); win.last_var.set("10")
        win.run(wait=True)
        check("window: frames the wrong way round are refused", not win.busy)
        win.destroy()

        # inside the Workbench: the loaded structure, the results window's button, the spoken command
        from services.i18n import i18n
        from ui.workbench.results_window import WorkflowResultsWindow
        from ui.workbench.workbench_window import MaterialsWorkbenchApp
        i18n.set_language("en", persist=False)

        def settle(sec=0.5):
            end = time.time() + sec
            while time.time() < end:
                root.update()
                time.sleep(0.02)
        app = MaterialsWorkbenchApp(tk.Toplevel(root))
        settle()
        write(tmp / "sto.cif", sto)
        app.load_structure(str(tmp / "sto.cif"))
        win = app.open_analysis()
        settle(1.5)
        check("Workbench: the window opens on the loaded structure with the perovskite set", win.path() == str(tmp / "sto.cif") and win.traj is not None
              and win.sets[win.set_cb.current()].key == "perovskite", (win.path(), win.set_var.get()))
        traj = str(job / "nvt_trajectory.extxyz")
        data = {"structures": [{"name": "H", "final_structure": str(tmp / "sto.cif"), "results": [{"id": "nvt", "status": "ok", "files": [traj]}]}]}
        rw = WorkflowResultsWindow(root, data, on_analyse=app.open_analysis)
        settle(0.3)
        rw._trajectory_file = lambda: traj
        rw.btn_analyse.invoke()
        settle(1.0)
        check("results window: Analyse shows the step's trajectory in the same window, with its time", win.path() == traj and win.traj is not None and win.traj.dt_fs == 10, (win.path(),))
        win.destroy()
        settle(0.2)
        from core.voice.commands import BY_ID
        check("spoken command: analysis", "analysis" in BY_ID and callable(app.open_analysis))
        root.destroy()

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
