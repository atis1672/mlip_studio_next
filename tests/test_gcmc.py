"""Grand-canonical Monte Carlo (Workbench step "gcmc", plan stage 8). No model package is needed: ASE's zero-interaction,
Lennard-Jones and EMT calculators stand in for an MLIP.

Checks against known results: an ideal gas must give <N> = beta f V with a Poisson spread (var N = <N>), also when
insertions are limited to half of the cell; with MLIP_TEST_GCMC_LONG=1 a Lennard-Jones gas is compared with the
second-virial prediction ln(beta f) = ln(rho) + 2 B2 rho (a few minutes)."""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import json, os, sys, tempfile
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "calculators"))
import mlip_worker as w
from ase import Atoms
from ase.build import bulk, molecule
from ase.calculators.calculator import Calculator, all_changes
from ase.io import read

results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


class Zero(Calculator):
    implemented_properties = ["energy", "forces"]

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        self.results = {"energy": 0.0, "forces": np.zeros((len(atoms), 3))}


# ---- list parsing (worker and settings window use the same rule) ------------------------------------------------------
from core.workflow.step_params import parse_numlist, validate_params, defaults_for
check("pressure list: ';' separates, comma is a decimal point", w.parse_numlist("0,1; 1; 3") == [0.1, 1.0, 3.0]
      and parse_numlist("0,1; 1; 3") == [0.1, 1.0, 3.0])
check("pressure list: spaces and '0.1, 1, 3' also work", w.parse_numlist("0.1 1 3") == [0.1, 1.0, 3.0] and parse_numlist("0.1, 1, 3") == [0.1, 1.0, 3.0])
check("pressure list: '0.1,1,3' (ambiguous) is refused", parse_numlist("0.1,1,3") is None)
check("settings: GCMC defaults validate", not validate_params("gcmc", {}, "bulk"))
check("settings: an empty or negative pressure list is refused",
      validate_params("gcmc", {"pressures_kpa": ""}, "bulk") == [("pressures_kpa", "v_numlist")]
      and validate_params("gcmc", {"pressures_kpa": "1; -2"}, "bulk") == [("pressures_kpa", "v_min")])
check("settings: molecule file needed only when 'from a file' is chosen",
      validate_params("gcmc", {"molecule": "file"}, "bulk") == [("molecule_file", "v_file_missing")])
from core.workflow.capability import capability, PERIODIC_ONLY
check("capability: GCMC needs a periodic cell", "gcmc" in PERIODIC_ONLY)
from ui.workbench.step_screens import mc_cost
d = dict(defaults_for("gcmc"))
n, m, pts = mc_cost("gcmc", d)
check("settings: energy-evaluation estimate = points x (equilibration + production) + host, start and molecule relaxation",
      pts == 3 and n == 3 * (500 + 2000) + 2 + 300 and m == 2 * (-(-(3 * 2000 // 20) // 5)), (n, m, pts))
n2, _m, _p = mc_cost("mc", dict(defaults_for("mc")))
check("settings: the Monte Carlo estimate counts every step of the short MD", n2 == (50 + 200) * 10)

# ---- uniform random orientation --------------------------------------------------------------------------------------
rng = np.random.default_rng(0)
Rs = [w._random_rotation(rng) for _ in range(4000)]
ez = np.array([R @ [0, 0, 1] for R in Rs])
check("rotation: proper orthogonal matrices", all(abs(np.linalg.det(R) - 1) < 1e-9 and np.allclose(R @ R.T, np.eye(3)) for R in Rs[:50]))
check("rotation: directions uniform on the sphere (<z> = 0, <z^2> = 1/3)", abs(ez.mean(0)).max() < 0.05 and abs((ez[:, 2] ** 2).mean() - 1 / 3) < 0.02,
      (ez.mean(0), (ez[:, 2] ** 2).mean()))

# ---- ideal gas: <N> = beta f V, Poisson spread ------------------------------------------------------------------------
T = 300.0
kT = T * w.units.kB
host = Atoms("Ar", positions=[[0.5, 0.5, 0.5]], cell=[25.0] * 3, pbc=True)
for f_kpa, steps in ((8000.0, 60000),):
    bfv = f_kpa * 1000 * w.EV_A3_PER_PA * 25.0 ** 3 / kT
    r = w.gcmc_chain(host.copy(), Zero(), 1, np.zeros((1, 3)), ["Ar"], 0.0, 0.0, T, f_kpa * 1000, 2000, steps, d_min=0.0,
                     p_exchange=1.0, rng=np.random.default_rng(11))
    nn = np.array(r["n"], float)
    tau, _ = w.mc_autocorr_time(nn)
    err = np.sqrt(nn.var() * tau / len(nn))
    check(f"ideal gas {f_kpa:g} kPa: <N> = beta f V within 4 sigma ({nn.mean():.2f} vs {bfv:.2f} +- {err:.2f})", abs(nn.mean() - bfv) < 4 * err + 0.02 * bfv)
    check("ideal gas: var N = <N> (Poisson) within 10 %", abs(nn.var() / nn.mean() - 1) < 0.1, nn.var() / nn.mean())
    # with a region no guest crosses its border (stage 44; before, guests leaked into the rest of the cell): <N> = beta f V_region
    r2 = w.gcmc_chain(host.copy(), Zero(), 1, np.zeros((1, 3)), ["Ar"], 0.0, 0.0, T, f_kpa * 1000, 2000, steps, zrange=(0.0, 0.5),
                      d_min=0.0, p_exchange=0.5, step_mol=6.0, adapt=False, rng=np.random.default_rng(12))
    n2_ = np.array(r2["n"], float)
    tau2, _ = w.mc_autocorr_time(n2_)
    err2 = np.sqrt(n2_.var() * tau2 / len(n2_))
    check(f"ideal gas, insertion region z 0-0.5: <N> = beta f V_region ({n2_.mean():.2f} vs {bfv / 2:.2f} +- {err2:.2f})",
          abs(n2_.mean() - bfv / 2) < 4 * err2 + 0.03 * bfv and abs(r2["volume_a3"] - 0.5 * 25.0 ** 3) < 1e-6)

# ---- isotherm with the full step: porous Lennard-Jones host, Ar guests ----------------------------------------------
spec = {"model_family": "LJ", "model_options": {"sigma": 3.4, "epsilon": 0.0104}, "lang": "en"}
calc = w.build_calculator(spec)
ctx = w.Ctx(spec, calc)
lat = Atoms("Ar8", scaled_positions=[[i / 2, j / 2, k / 2] for i in (0, 1) for j in (0, 1) for k in (0, 1)], cell=[16.0] * 3, pbc=True)
dd = Path(tempfile.mkdtemp())
p = {"temperature_k": 150.0, "pressures_kpa": "50; 500; 3000", "n_equil": 300, "n_prod": 1500, "thin": 50, "molecule": "ar",
     "min_distance_a": 2.7, "uncertainty_model": "none", "seed": 3, "step": 1.0}
r = w.step_gcmc(ctx, lat.copy(), p, "bulk", None, dd)
res = r["results"]
pts = res["points"]
check("isotherm: three points, mean count rises with pressure", len(pts) == 3 and pts[0]["mean_n"] < pts[1]["mean_n"] < pts[2]["mean_n"],
      [q["mean_n"] for q in pts])
check("isotherm: loading in mmol/g from the host mass", abs(pts[2]["mmol_g"] - 1000 * pts[2]["mean_n"] / res["host_mass_g_mol"]) < 1e-3)
check("isotherm: adsorbed Ar is bound (negative interaction energy per molecule) and q_st is positive",
      pts[2]["u_int_per_molecule_ev"] < 0 and (pts[2]["q_st_kj_mol"] or 0) > 0, (pts[2]["u_int_per_molecule_ev"], pts[2]["q_st_kj_mol"]))
check("isotherm: loading per nm² of the ab plane (for surfaces)", abs(pts[2]["per_nm2"] - 100 * pts[2]["mean_n"] / 256.0) < 1e-3)
csv = (dd / "gcmc_isotherm.csv").read_text(encoding="utf-8").splitlines()
check("outputs: isotherm CSV with a header and one row per pressure", csv[0].startswith("pressure_kPa,mean_N") and len(csv) == 4)
check("outputs: isotherm PNG and SVG", (dd / "gcmc_isotherm.png").exists() and (dd / "gcmc_isotherm.svg").exists())
cube = read(dd / "gcmc_density_03.cube", format="cube", read_data=True, full_output=True)
dens = cube["data"]
vol = abs(np.linalg.det(lat.cell.array))
check("outputs: density cube integrates to the mean molecule count", abs(dens.sum() * vol / dens.size - pts[2]["mean_n"]) < 0.02 * max(1, pts[2]["mean_n"]),
      (dens.sum() * vol / dens.size, pts[2]["mean_n"]))
frames = read(dd / "gcmc_frames.extxyz", ":")
check("outputs: frames carry the pressure and the guest count", len(frames) == 3 * 1500 // 50
      and all(len(f) == 8 + f.info["n_guests"] for f in frames) and frames[-1].info["pressure_kpa"] == 3000)
def min_guest_distance(f, n_host):
    D = f.get_all_distances(mic=True)
    idx = np.arange(n_host, len(f))
    D[idx, idx] = np.inf
    return float(D[n_host:, :].min())


mind = min((min_guest_distance(f, 8) for f in frames if f.info["n_guests"]), default=9.9)
check("hard core: no guest atom ever closer than the shortest distance", mind >= 2.7 - 1e-6, mind)
check("results: energy-call count and moves reported", res["energy_calls"] > 3 * 1800 * 0.3 and set(res["moves"]) >= {"insert", "delete", "move"})
check("headline lists the points", "3000 kPa: <N> =" in w.headline("gcmc", res), w.headline("gcmc", res))

# ---- water: template from the model, molecules already in the structure, rigid moves ---------------------------------
spec_e = {"model_family": "EMT", "lang": "tr"}
ctx_e = w.Ctx(spec_e, w.build_calculator(spec_e))
slit = bulk("Cu", "fcc", a=3.62, cubic=True) * (2, 2, 1)
slit.cell[2, 2] = 3.62 + 6.0
h2o = molecule("H2O")
h2o.translate([3.6, 3.6, 1.81 + 3.62])
s = slit + h2o
de = Path(tempfile.mkdtemp())
r = w.step_gcmc(ctx_e, s, {"temperature_k": 300, "pressures_kpa": "100", "n_equil": 30, "n_prod": 150, "thin": 10, "molecule": "water",
                          "uncertainty_model": "custom", "uncertainty_custom": "EMT/check", "uncertainty_every": 2, "uncertainty_threshold": 1e-6,
                          "seed": 2}, "bulk", None, de)
res = r["results"]
check("water: the molecule already in the structure is a guest, Turkish note", res["guests_at_start"] == 1 and any("su molekülü değiştirilebilir" in x for x in r["warnings"]))
check("water: reference energy from the same model, template relaxed", res["template_relaxed"] and res["molecule"] == "H2O" and res["e_mol_ev"] != 0)
fr = read(de / "gcmc_frames.extxyz", ":")
rel, _e, tm = w.gcmc_reference(ctx_e, ctx_e.calc, molecule("H2O"), True)
t_oh = sorted([tm.get_distance(0, 1), tm.get_distance(0, 2)])
t_ang = tm.get_angle(1, 0, 2)
o_oh = sorted([s.get_distance(16, 17), s.get_distance(16, 18)])
o_ang = s.get_angle(17, 16, 18)
ok = bool(fr)
for f in fr:
    for k in range(f.info["n_guests"]):
        i0 = 16 + 3 * k
        dOH = sorted([f.get_distance(i0, i0 + 1, mic=True), f.get_distance(i0, i0 + 2, mic=True)])
        ang = f.get_angle(i0 + 1, i0, i0 + 2, mic=True)
        ok &= f.get_chemical_symbols()[i0:i0 + 3] == ["O", "H", "H"]
        ok &= (np.allclose(dOH, t_oh, atol=1e-6) and abs(ang - t_ang) < 1e-4) or (np.allclose(dOH, o_oh, atol=1e-6) and abs(ang - o_ang) < 1e-4)
check("water: guests stay O,H,H blocks after the host and keep their geometry (template or the original water: rigid)",
      ok and max(f.info["n_guests"] for f in fr) >= 2)
u = res["uncertainty"]
check("water: second model watched, frames above the threshold written", u["model"] == "EMT/check" and len(u["step"]) == 8
      and (de / "gcmc_flagged_frames.extxyz").exists() == (u["n_flagged"] > 0))
check("water: D3-off and absolute-loading notes", any("D3" in x for x in r["warnings"]) and any("mutlak" in x for x in r["warnings"]))
check("step is skipped for a molecule (needs a cell)", w.incompatible("gcmc", "molecule") is not None)

# ---- energies without forces (stage 50): same numbers, forces only where they are needed ------------------------------
import contextlib
from ase.calculators.lj import LennardJones
from ase.calculators.mixing import SumCalculator


class FakeModel(Calculator):
    """Stands in for a model whose calculator works out forces at every call: Lennard-Jones, with a count of the force passes."""
    implemented_properties = ["energy", "free_energy", "forces"]

    def __init__(self):
        super().__init__()
        self.lj, self.with_forces, self.n_energy, self.n_forces, self.shift, self.fail_after = LennardJones(sigma=3.4, epsilon=0.0104, rc=8.0), True, 0, 0, 0.0, None

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        self.n_energy += 1
        b = atoms.copy()
        b.calc = self.lj
        e, f = float(b.get_potential_energy()), b.get_forces()
        if self.with_forces:
            self.n_forces += 1
        else:
            e += self.shift
            if self.fail_after is not None and self.n_energy > self.fail_after:
                raise RuntimeError("no energy-only call")
        self.results = {"energy": e, "free_energy": e, "forces": f if self.with_forces else np.zeros_like(f)}


@contextlib.contextmanager
def _forces_off_fake(c):
    with w._set_for_now(c, "with_forces", False):
        yield


w.FORCES_OFF["FakeModel"] = _forces_off_fake
host50 = lat.copy()
trial50 = host50 + Atoms("Ar", positions=[[4.0, 4.0, 3.0]])


def on_trial(c):
    t = trial50.copy()
    t.calc = c
    return t


fm = FakeModel()
e50 = float(on_trial(fm).get_potential_energy())
f50 = on_trial(fm).get_forces().copy()
hh = host50.copy()
hh.calc = fm
eo = w.energy_only(fm, hh, float(hh.get_potential_energy()))
nf = fm.n_forces
t = on_trial(eo)
check("energy only: same energy, no force pass", isinstance(eo, w.EnergyOnly) and t.get_potential_energy() == e50 and fm.n_forces == nf)
check("energy only: the forces asked for afterwards are the model's, not the zeros in their place",
      np.allclose(t.get_forces(), f50) and np.abs(f50).max() > 1e-4 and fm.n_forces == nf + 1)
check("energy only: the model's own calculator is left as it was", fm.with_forces and np.allclose(on_trial(fm).get_forces(), f50))
fs = FakeModel()
sm = SumCalculator([fs, LennardJones(sigma=3.0, epsilon=0.002, rc=8.0)])
es = float(on_trial(sm).get_potential_energy())
hh.calc = sm
eo2 = w.energy_only(sm, hh, float(hh.get_potential_energy()))
nf = fs.n_forces
check("energy only: a model plus D3 (sum of two calculators) gives the same energy", isinstance(eo2, w.EnergyOnly)
      and on_trial(eo2).get_potential_energy() == es and fs.n_forces == nf)
fb = FakeModel()
fb.shift = 0.01
hh.calc = fb
check("energy only: a model whose energy would change keeps the full calculation", w.energy_only(fb, hh, float(hh.get_potential_energy())) is fb)
fb = FakeModel()
hh.calc = fb
eb = w.energy_only(fb, hh, float(hh.get_potential_energy()))
fb.fail_after = fb.n_energy
check("energy only: an error on the way goes back to the full calculation, with the right energy",
      on_trial(eb).get_potential_energy() == e50 and not eb.on and on_trial(eb).get_potential_energy() == e50)
hh.calc = calc
check("energy only: an unknown calculator is used as it is", w.energy_only(calc, hh, 0.0) is calc)

p50 = {"temperature_k": 150.0, "pressures_kpa": "500; 3000", "n_equil": 60, "n_prod": 240, "thin": 20, "molecule": "ar", "min_distance_a": 2.7, "seed": 4,
       "step": 1.0, "uncertainty_model": "custom", "uncertainty_custom": "LJ/lj", "uncertainty_every": 2}
for label, extra in (("isotherm", {}), ("isotherm with a free host", {"framework": "free", "framework_move_prob": 0.3}),
                     ("Henry constant", {"gcmc_mode": "widom", "n_insertions": 200})):
    both = {}
    for full in ("1", "0"):
        os.environ["MLIP_GCMC_FULL"] = full
        fk = FakeModel()
        sp = {"model_family": "FAKE", "model_options": {"rc": 8.0}, "lang": "en"}
        both[full] = (w.step_gcmc(w.Ctx(sp, fk), lat.copy(), dict(p50, **extra), "bulk", None, Path(tempfile.mkdtemp()))["results"], fk.n_forces, fk.n_energy)
    os.environ.pop("MLIP_GCMC_FULL")
    a_, b_ = dict(both["1"][0]), dict(both["0"][0])
    flags = (a_.pop("energy_only"), b_.pop("energy_only"))
    for q_ in (a_, b_):
        q_.get("pair_check", {}).pop("seconds", None)
    check(f"energy only, {label}: every result is the same as with forces at each step (same seed)", a_ == b_ and flags == (False, True))
    check(f"energy only, {label}: forces for the check model only", both["0"][1] < 0.1 * both["1"][1] and both["1"][1] == both["1"][2],
          (both["0"][1:], both["1"][1:]))
    if "uncertainty" in b_:
        check(f"energy only, {label}: the check model is compared with real forces (nearly the same potential: nearly no difference)",
              len(b_["uncertainty"]["step"]) > 3 and max(b_["uncertainty"]["max_force_diff_ev_a"]) < 1e-3, b_["uncertainty"]["max_force_diff_ev_a"][:5])


# ---- notes of the step: dispersion and reservoir (stage 50) -----------------------------------------------------------
def notes(spec, **over):
    w.LANG = spec.get("lang", "en")
    q = dict({"temperature_k": 298.0, "pressures_kpa": "100", "n_equil": 2, "n_prod": 6, "molecule": "co2", "min_distance_a": 2.7, "uncertainty_model": "none",
              "relax_template": False, "n_insertions": 20}, **over)
    try:
        return w.step_gcmc(w.Ctx(dict(spec), Zero()), lat.copy(), q, "bulk", None, Path(tempfile.mkdtemp()))["warnings"]
    finally:
        w.LANG = "tr"


omni = {"model_family": "SevenNet", "model_variant": "7net-omni"}
for mode in ("isotherm", "widom"):
    d3 = {m: any("D3" in x for x in notes(dict(omni, model_options={"modal": m}), gcmc_mode=mode)) for m in ("odac23", "mpa")}
    check(f"D3 note ({mode}): not for the odac23 data (PBE-D3), still there for mpa", d3 == {"odac23": False, "mpa": True}, d3)
pr, ide, fug = (" ".join(notes(omni, pressure_kind=k)) for k in ("pr", "ideal", "fugacity"))
check("reservoir note: Peng-Robinson is not called an ideal gas", "Peng-Robinson equation" in pr and "ideal gas" not in pr)
check("reservoir note: ideal gas and an entered fugacity are named as such", "ideal gas (f = P)" in ide and "fugacity entered" in fug and "ideal gas" not in fug)
tr = " ".join(notes(dict(omni, lang="tr"), pressure_kind="pr"))
check("reservoir note: Turkish text", "Peng–Robinson denklemiyle" in tr and "ideal" not in tr)

from core.models.model_registry import MH_HEADS, MODELS, dispersion_in_data
bad = []
for m in MODELS:
    if m.custom:
        continue
    for o in ([{"modal": x} for x in m.modals] or ([{"head": x} for x in MH_HEADS] if m.head else [{}])):
        in_worker = bool(w.data_dispersion({"model_family": m.family, "model_variant": m.variant, "model_options": o}))
        if in_worker != dispersion_in_data(m, o):
            bad.append((m.key, o))
        if in_worker and m.family in w.D3_FAMILIES and not w.d3_blocker({"model_family": m.family, "model_variant": m.variant, "model_options": o}):
            bad.append((m.key, o, "D3 would be added"))
check("dispersion in the training data: worker and window use the same rule, and D3 is never added there", not bad, bad[:5])

# ---- attraction of two guests, checked before the isotherm (stage 51) --------------------------------------------------
KJ = 96.485332


def lj_pair(n_mol):
    """Energy and forces between two rigid molecules of n_mol Lennard-Jones sites (no energy inside a molecule)."""
    def ef(pos):
        A, B = pos[:n_mol], pos[n_mol:]
        dv = B[None] - A[:, None]
        r2 = (dv ** 2).sum(-1)
        s6 = (9.0 / r2) ** 3
        g = (-24 * 0.01 * (2 * s6 ** 2 - s6) / r2)[..., None] * dv    # dE/dr_B
        return float((4 * 0.01 * (s6 ** 2 - s6)).sum()), np.vstack([g.sum(1), -g.sum(0)])
    return (lambda pos: ef(pos)[0]), ef


m1 = w.guest_pair_minimum(*lj_pair(1), np.zeros((1, 3)))
check("pair minimum: two Lennard-Jones atoms give -epsilon at 2^(1/6) sigma", abs(m1["e_kj_mol"] + 0.01 * KJ) < 1e-4 and abs(m1["distance_a"] - 2 ** (1 / 6) * 3) < 0.01, m1)
m2 = w.guest_pair_minimum(*lj_pair(2), np.array([[0, 0, -0.6], [0, 0, 0.6]]))
check("pair minimum: two rigid diatomics cross each other with all four contacts at the optimum (-4 epsilon, exact)",
      abs(m2["e_kj_mol"] + 0.04 * KJ) < 1e-3 and abs(m2["distance_a"] - np.sqrt(2 ** (1 / 3) * 9 - 0.72)) < 0.02, m2)
check("pair minimum: the curve along the line between the molecules has its lowest point there", min(m2["curve_kj_mol"]) == round(m2["e_kj_mol"], 4), m2["curve_kj_mol"])


def hole(pos):                                                      # a false deep well at a contact GCMC never makes
    e, f = lj_pair(1)[1](pos)
    r_ = np.linalg.norm(pos[1] - pos[0])
    return (e, f) if r_ > 2.9 else (-5.0, f * 0.0)


m3 = w.guest_pair_minimum(lambda q_: hole(q_)[0], hole, np.zeros((1, 3)), d_min=2.95)
check("pair minimum: contacts closer than the shortest distance of the step do not count", abs(m3["e_kj_mol"] + 0.01 * KJ) < 1e-3, m3)


def skew(pos):                                                      # forces that are not the derivative of the energy (direct-force models)
    e, f = lj_pair(1)[1](pos)
    return e, f + np.array([[-0.02], [0.02]]) * (pos[1] - pos[0])


m4 = w.guest_pair_minimum(lambda q_: skew(q_)[0], skew, np.zeros((1, 3)))
check("pair minimum: with forces that do not fit the energy, the lowest energy seen is reported", m4["e_kj_mol"] <= min(m4["curve_kj_mol"]) + 1e-4
      and m4["e_kj_mol"] < -0.8 * 0.01 * KJ, m4)
m5 = w.guest_pair_minimum(lambda q_: 1.0 / np.linalg.norm(q_[1] - q_[0]), lambda q_: (1.0 / np.linalg.norm(q_[1] - q_[0]), np.array([[-1], [1]]) * (q_[1] - q_[0])
                          / np.linalg.norm(q_[1] - q_[0]) ** 3), np.zeros((1, 3)))
check("pair minimum: molecules that only repel each other stay inside the box", 5.0 < m5["distance_a"] < 17.0, m5["distance_a"])


def pair_run(eps, calc_=None, lang="en", **over):
    sp = {"model_family": "LJ", "model_options": {"sigma": 3.35, "epsilon": eps, "rc": 12.0}, "lang": lang}
    q = dict({"temperature_k": 298.0, "pressures_kpa": "3000", "n_equil": 20, "n_prod": 60, "molecule": "ar", "min_distance_a": 2.7,
              "uncertainty_model": "none", "seed": 8}, **over)
    w.LANG = lang
    try:
        return w.step_gcmc(w.Ctx(sp, calc_ or w.build_calculator(sp)), lat.copy(), q, "bulk", None, Path(tempfile.mkdtemp()))
    finally:
        w.LANG = "en"


def pre(r_):
    return [x for x in r_["warnings"] if x.startswith(("Pre-check", "Ön sınama"))]


e_ar = -w.PAIR_REFERENCES["ar"][0] / KJ
good, strong, off = pair_run(e_ar), pair_run(4 * e_ar), pair_run(4 * e_ar, pair_check=False)
gp, sp_ = good["results"]["pair_check"], strong["results"]["pair_check"]
check("pair check: a potential with the right well depth passes without a warning", gp["status"] == "ok" and abs(gp["difference_kj_mol"]) < 0.02 and not pre(good), gp)
check("pair check: four times too deep a well is reported, and the isotherm still runs", sp_["status"] == "too_strong" and len(pre(strong)) == 1
      and "too strongly" in pre(strong)[0] and "Patkowski" in pre(strong)[0] and len(strong["results"]["points"]) == 1, (sp_, pre(strong)))
check("pair check: the limit is RT at the temperature of the step", abs(sp_["limit_kj_mol"] - 8.314462618e-3 * 298.0) < 1e-3)
check("pair check: switched off, nothing is calculated or said", "pair_check" not in off["results"] and not pre(off))
s_on, s_off = dict(strong["results"]), dict(off["results"])
s_on.pop("pair_check")
check("pair check: the isotherm is the same with and without it (same seed)", s_on == s_off)
zero80 = pair_run(e_ar, Zero(), temperature_k=80.0)
check("pair check: a model without attraction is called too weak at low temperature, and not at 298 K, where RT is larger",
      zero80["results"]["pair_check"]["status"] == "too_weak" and "too weakly" in pre(zero80)[0] and pair_run(e_ar, Zero())["results"]["pair_check"]["status"] == "ok")
check("pair check: Turkish text with decimal commas", "fazla çekiyor" in pre(pair_run(4 * e_ar, lang="tr"))[0] and "-1,2 kJ/mol" in pre(pair_run(4 * e_ar, lang="tr"))[0])
mf = Path(tempfile.mkdtemp()) / "krypton.xyz"
mf.write_text("1\n\nKr 0 0 0\n", encoding="utf-8")
own = pair_run(e_ar, molecule="file", molecule_file=str(mf))["results"]["pair_check"]
check("pair check: a molecule from a file gets its energy and 'no reference', no verdict", own["status"] == "no_reference" and own["reference_kj_mol"] is None
      and own["e_min_kj_mol"] < -1, own)
sd = Path(tempfile.mkdtemp())
w.write_step_data("gcmc", pair_run(e_ar, pressures_kpa="10; 3000")["results"], sd)
check("outputs: the count trace of several pressures is drawn (the list of point starts is not a curve)", (sd / "gcmc_series.png").exists() and (sd / "gcmc_series.csv").exists())
check("pair check: not part of the Henry constant", "pair_check" not in pair_run(e_ar, gcmc_mode="widom", n_insertions=20)["results"])


class NoPair(Zero):
    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        if len(atoms) == 2:
            raise RuntimeError("two atoms are too few")
        super().calculate(atoms, properties, system_changes)


npr = pair_run(e_ar, NoPair())
check("pair check: when it fails the isotherm goes on, with a note", "pair_check" not in npr["results"] and len(npr["results"]["points"]) == 1
      and any("could not be done" in x for x in npr["warnings"]))
check("pair check: every molecule of the list has a reference with its source, and the check is no longer a setting (always done)",
      set(w.PAIR_REFERENCES) == set(w.GCMC_MOLECULES) and all(e_ < 0 and "(" in s_ for e_, s_ in w.PAIR_REFERENCES.values()) and "pair_check" not in defaults_for("gcmc"))

# ---- optional: Lennard-Jones gas against the second virial coefficient ------------------------------------------------
if os.environ.get("MLIP_TEST_GCMC_LONG"):
    from scipy.integrate import quad
    from scipy.optimize import brentq
    sig, eps, rc, Lb = 3.4, 0.0104, 10.2, 25.0

    def u_lj(x):
        e0 = 4 * eps * ((sig / rc) ** 12 - (sig / rc) ** 6)
        return 4 * eps * ((sig / x) ** 12 - (sig / x) ** 6) - e0 if x < rc else 0.0
    B2 = -2 * np.pi * quad(lambda x: (np.exp(-u_lj(x) / kT) - 1) * x * x, 1e-3, rc, limit=200)[0]
    hostg = Atoms("Ar", positions=[[0.5, 0.5, 0.5]], cell=[Lb] * 3, pbc=True)
    f_pa = 8000e3
    bf = f_pa * w.EV_A3_PER_PA / kT
    rho = brentq(lambda x: np.log(x) + 2 * B2 * x - np.log(bf), 1e-8, 0.02)
    r = w.gcmc_chain(hostg, calc, 1, np.zeros((1, 3)), ["Ar"], 0.0, 0.0, T, f_pa, 3000, 60000, d_min=2.7, p_exchange=0.6,
                     step_mol=1.0, rng=np.random.default_rng(7))
    nn = np.array(r["n"], float)
    tau, _ = w.mc_autocorr_time(nn)
    err = np.sqrt(nn.var() * tau / len(nn))
    pred = rho * Lb ** 3
    check(f"LJ gas: <N> matches the second-virial prediction ({nn.mean():.2f} +- {err:.2f} vs {pred:.2f}; ideal {bf * Lb ** 3:.2f})",
          abs(nn.mean() - pred) < 3 * err + 0.01 * pred and nn.mean() > bf * Lb ** 3 + err)

print(f"\n{sum(ok for _, ok in results)}/{len(results)} passed")
sys.exit(0 if all(ok for _, ok in results) else 1)
