"""Gas mixtures in grand-canonical Monte Carlo (Workbench step "gcmc", stage 61). No model package is needed.

Checks against results known exactly: an ideal mixture gives <N_i> = beta f_i V for every gas with a Poisson spread and no
preference (S = 1); cages that hold one molecule give the Langmuir isotherm of a mixture, S = b_1 / b_2 and the heats
q_i = kT + epsilon_i. The isolated molecules have an energy of their own there: it must drop out of the heats."""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import csv, os, sys, tempfile
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "calculators"))
import mlip_worker as w
from ase import Atoms
from ase.calculators.calculator import Calculator, all_changes
from ase.calculators.lj import LennardJones
from ase.io import read

results = []
KJ = 96.485332
w.LANG = "en"


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (not cond and str(extra)) else ""))


def raises(fun, *a):
    try:
        fun(*a)
    except ValueError:
        return True
    return False


class Zero(Calculator):
    implemented_properties = ["energy", "forces"]

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        self.results = {"energy": 0.0, "forces": np.zeros((len(atoms), 3))}


def errs(n):
    """Mean of each column and its error, with the correlation of the chain."""
    n = np.asarray(n, float)
    tau = [w.mc_autocorr_time(n[:, i])[0] for i in range(n.shape[1])]
    return n.mean(0), np.sqrt(n.var(0) * tau / len(n)), max(tau)


T = 300.0
kT = T * w.units.kB
atom1 = np.zeros((1, 3))
CO2 = np.array([[0, 0, 0], [0, 0, 1.16], [0, 0, -1.16]], float)

# ---- ideal mixture: <N_i> = beta f_i V, Poisson, S = 1; with and without identity changes, also in a region -------------
host = Atoms("Ar", positions=[[0.5, 0.5, 0.5]], cell=[25.0] * 3, pbc=True)
f = (6000e3, 2000e3, 1000e3)
gas3 = [{"rel": atom1, "symbols": ["Ar"], "e_mol": 0.0, "fugacity_pa": f[0]}, {"rel": CO2, "symbols": ["C", "O", "O"], "e_mol": 0.0, "fugacity_pa": f[1]},
        {"rel": np.array([[0, 0, -0.55], [0, 0, 0.55]]), "symbols": ["N", "N"], "e_mol": 0.0, "fugacity_pa": f[2]}]
bfv = np.array(f) * w.EV_A3_PER_PA * 25.0 ** 3 / kT
for label, ps, zr in (("with identity changes", 0.25, (0.0, 1.0)), ("exchanges only", 0.0, (0.0, 1.0)), ("in half of the cell", 0.25, (0.25, 0.75))):
    r = w.gcmc_mixture_chain(host.copy(), Zero(), 1, gas3, 0.0, T, 1500, 20000, zrange=zr, d_min=0.0, p_exchange=0.6, p_swap=ps, step_mol=3.0,
                             adapt=False, rng=np.random.default_rng(3), max_guests=1000)
    m, e, tau = errs(r["n"])
    b = bfv * (zr[1] - zr[0])
    check(f"ideal mixture, {label}: <N_i> = beta f_i V for each gas", np.all(np.abs(m - b) < 4 * e + 0.02 * b) and np.allclose(r["beta_f_v"], b), (m, b, e))
    v = np.array(r["n"], float).var(0)
    check(f"ideal mixture, {label}: Poisson spread for each gas", np.all(np.abs(v / m - 1) < 0.25), v / m)
    y = np.array(f) / sum(f)
    s = w.selectivity(r["n"], y, 0, 1, tau)
    check(f"ideal mixture, {label}: no preference, S = 1 within its error", s["err"] and abs(s["value"] - 1) < 4 * s["err"] and s["err"] < 0.2, s)
    check(f"ideal mixture, {label}: identity changes are made only when asked for", (r["moves"]["identity"][1] > 1000) == (ps > 0), r["moves"])
    at = r["atoms"]
    want = ["Ar"] + [x for k in r["kinds"] for x in gas3[k]["symbols"]]
    check(f"ideal mixture, {label}: the atoms are the guests listed, block by block", at.get_chemical_symbols() == want)
    i0, ok = 1, True
    for k in r["kinds"]:
        n_ = len(gas3[k]["symbols"])
        d_ = np.linalg.norm(at.positions[i0:i0 + n_][:, None] - at.positions[i0:i0 + n_][None], axis=2)
        ok &= np.allclose(d_, np.linalg.norm(gas3[k]["rel"][:, None] - gas3[k]["rel"][None], axis=2), atol=1e-6)
        i0 += n_
    check(f"ideal mixture, {label}: every molecule keeps its shape through moves and identity changes", ok)

# a molecule that came in by an identity change points in every direction alike
ax = []
r = w.gcmc_mixture_chain(host.copy(), Zero(), 1, gas3[:2], 0.0, T, 200, 12000, thin=10, d_min=0.0, p_exchange=0.3, p_swap=0.7, rng=np.random.default_rng(4),
                         on_snapshot=lambda k, a, kinds, keep: ax.extend(
                             a.positions[1 + sum((1, 3)[x] for x in kinds[:j]) + 1] - a.positions[1 + sum((1, 3)[x] for x in kinds[:j])]
                             for j, kk in enumerate(kinds) if kk == 1) if keep else None)
ax = np.array(ax) / 1.16
check("identity change: the new molecule has a uniform random orientation", len(ax) > 2000 and np.abs((ax ** 2).mean(0) - 1 / 3).max() < 0.03, (ax ** 2).mean(0))

# ---- one gas in the mixture code = the chain of one gas, and the same gas under two names ---------------------------------
lat = Atoms("Ar8", scaled_positions=[[i / 2, j / 2, k / 2] for i in (0, 1) for j in (0, 1) for k in (0, 1)], cell=[16.0] * 3, pbc=True)
lj = LennardJones(sigma=3.4, epsilon=0.0104, rc=8.0)
h = lat.copy()
h.calc = lj
e_h = float(h.get_potential_energy())
one = w.gcmc_chain(lat.copy(), lj, 8, atom1, ["Ar"], 0.0, e_h, 150.0, 1.5e6, 200, 800, d_min=2.7, step_mol=1.0, rng=np.random.default_rng(5))
mx = w.gcmc_mixture_chain(lat.copy(), lj, 8, [{"rel": atom1, "symbols": ["Ar"], "e_mol": 0.0, "fugacity_pa": 1.5e6}], e_h, 150.0, 200, 800, d_min=2.7,
                          step_mol=1.0, rng=np.random.default_rng(5))
check("one gas: the same chain, number by number", one["n"] == [x[0] for x in mx["n"]] and one["u_int"] == mx["u_int"] and "identity" not in one["moves"])
two = w.gcmc_mixture_chain(lat.copy(), lj, 8, [{"rel": atom1, "symbols": ["Ar"], "e_mol": 0.0, "fugacity_pa": 1.0e6},
                                               {"rel": atom1, "symbols": ["Ar"], "e_mol": 0.0, "fugacity_pa": 0.5e6}], e_h, 150.0, 500, 6000, d_min=2.7,
                           step_mol=1.0, p_swap=0.3, rng=np.random.default_rng(6))
long1 = w.gcmc_chain(lat.copy(), lj, 8, atom1, ["Ar"], 0.0, e_h, 150.0, 1.5e6, 500, 6000, d_min=2.7, step_mol=1.0, rng=np.random.default_rng(7))
tot, m1 = np.array(two["n"], float).sum(1), np.array(long1["n"], float)
et, e1 = (np.sqrt(x.var() * w.mc_autocorr_time(x)[0] / len(x)) for x in (tot, m1))
check("the same gas under two names: together as many as the one gas at the total fugacity", abs(tot.mean() - m1.mean()) < 4 * np.hypot(et, e1), (tot.mean(), m1.mean(), et, e1))
s = w.selectivity(two["n"], [2 / 3, 1 / 3], 0, 1, errs(two["n"])[2])
check("the same gas under two names: shared like the fugacities, S = 1", abs(s["value"] - 1) < 4 * s["err"], s)


# ---- cages for one molecule each: the exact Langmuir isotherm of a mixture ----------------------------------------------
class Cages(Calculator):
    """M spheres of radius R. A guest inside gets -eps of its kind, a second guest in the same sphere or one outside is refused.
    Every molecule also has an energy of its own (e_own), as with a machine-learned potential."""
    implemented_properties = ["energy", "forces"]

    def __init__(self, centres, radius, cell, n_host, eps, e_own):
        super().__init__()
        self.c, self.r, self.L, self.n0, self.eps, self.own = centres, radius, cell, n_host, eps, e_own

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        e, used = 1.7, set()                                       # 1.7: the host alone
        for z_, x in zip(atoms.numbers[self.n0:], atoms.positions[self.n0:]):
            d_ = x - self.c
            d_ -= self.L * np.round(d_ / self.L)
            k = int(np.argmin((d_ ** 2).sum(1)))
            if (d_[k] ** 2).sum() > self.r ** 2 or k in used:
                e = 1e6
                break
            used.add(k)
            e += self.own[int(z_)] - self.eps[int(z_)]
        self.results = {"energy": e, "forces": np.zeros((len(atoms), 3))}


L_, Rs = 12.0, 2.6
centres = np.array([[x, y_, z] for x in (3.0, 9.0) for y_ in (3.0, 9.0) for z in (3.0, 9.0)])
eps, own = {18: 0.10, 10: 0.04}, {18: -3.21, 10: 0.87}           # Ar and Ne, eV
cage = Cages(centres, Rs, L_, 1, eps, own)
frame = Atoms("Xe", positions=[[0.0, 0.0, 0.0]], cell=[L_] * 3, pbc=True)
v1 = 4 / 3 * np.pi * Rs ** 3
f2 = (300e3, 1500e3)
b_ = np.array([v1 * w.EV_A3_PER_PA / kT * np.exp(eps[z] / kT) for z in (18, 10)])
exact = 8 * b_ * f2 / (1 + (b_ * f2).sum())
S_ex = b_[0] / b_[1]
pair = [{"rel": atom1, "symbols": ["Ar"], "e_mol": own[18], "fugacity_pa": f2[0]}, {"rel": atom1, "symbols": ["Ne"], "e_mol": own[10], "fugacity_pa": f2[1]}]
for ps in (0.25, 0.0):
    r = w.gcmc_mixture_chain(frame.copy(), cage, 1, pair, 1.7, T, 1500, 35000, d_min=0.0, p_exchange=0.7, p_swap=ps, step_mol=1.0,
                             rng=np.random.default_rng(8))
    m, e, tau = errs(r["n"])
    lab = "with identity changes" if ps else "exchanges only"
    check(f"cages, {lab}: mixture Langmuir isotherm ({m[0]:.3f}, {m[1]:.3f}; exact {exact[0]:.3f}, {exact[1]:.3f})", np.all(np.abs(m - exact) < 4 * e + 0.01), (m, exact, e))
    s = w.selectivity(r["n"], np.array(f2) / sum(f2), 0, 1, tau)
    check(f"cages, {lab}: selectivity = b1/b2 = exp((eps1 - eps2)/kT) ({s['value']:.2f} +- {s['err']:.2f}, exact {S_ex:.2f})", abs(s["value"] - S_ex) < 4 * s["err"], s)
    q, qe = w.mixture_heats(r["u_int"], r["n"], kT, tau)
    q_ex = [(kT + eps[z]) * KJ for z in (18, 10)]
    check(f"cages, {lab}: isosteric heat of each gas = kT + eps_i ({q[0]:.2f}, {q[1]:.2f}; exact {q_ex[0]:.2f}, {q_ex[1]:.2f} kJ/mol)",
          all(abs(a_ - x) < 4 * (d_ or 0) + 0.05 for a_, x, d_ in zip(q, q_ex, qe)), (q, q_ex, qe))
n_ = np.array(r["n"], float)
u_tot = np.array(r["u_int"]) + 1.7 + n_ @ np.array([own[18], own[10]])
q_raw = w.mixture_heats(u_tot, n_, kT, tau)[0]
check("heats: with the energy of the whole cell the energies of the isolated molecules would be in them (why U - sum N_j e_j is used)",
      all(abs(a_ - (kT + eps[z] - own[z]) * KJ) < 0.1 for a_, z in zip(q_raw, (18, 10))), q_raw)
hr = np.array([-0.01, -0.002])
qr = w.mixture_heats(r["u_int"], r["n"], kT, tau, hr)[0]
check("heats: a residual enthalpy of the gas is added to each gas's own", np.allclose(np.array(qr) - np.array(q), hr * KJ))
q1, _ = w.mixture_heats(one["u_int"], np.array(one["n"], float)[:, None], 150 * w.units.kB, 5.0)
check("heats: one gas gives the known single-gas formula", abs(q1[0] - w.jackknife_qst(one["u_int"], one["n"], 150 * w.units.kB, 5.0)[0]) < 1e-6)

# ---- a gas that is never adsorbed: a bound, not infinity and not a crash ----------------------------------------------
n0 = np.zeros((1000, 2))
n0[:, 0] = np.random.default_rng(0).integers(1, 4, 1000)
s = w.selectivity(n0, [0.5, 0.5], 0, 1, 10.0)
check("a gas with no molecule in the run: no value, a lower bound from 3 / effective samples", s["value"] is None and s["err"] is None
      and abs(s["above"] - n0[:, 0].mean() / 0.03) < 1e-9 and s["below"] is None, s)
s = w.selectivity(n0, [0.5, 0.5], 1, 0, 10.0)
check("... seen from the other side it is an upper bound", s["value"] is None and s["above"] is None and abs(s["below"] - 0.03 / n0[:, 0].mean()) < 1e-9, s)
s = w.selectivity(np.zeros((100, 2)), [0.5, 0.5], 0, 1, 1.0)
check("no molecule of either gas: neither value nor bound", all(s[k] is None for k in ("value", "err", "above", "below")))
q, qe = w.mixture_heats(np.random.default_rng(1).normal(size=1000), n0, kT, 1.0)
check("... and no isosteric heat for the missing gas, a number for the other", q[1] is None and qe[1] is None and np.isfinite(q[0]) and np.isfinite(qe[0]), (q, qe))

# ---- Peng-Robinson for a mixture ----------------------------------------------------------------------------------------
g = ["co2", "n2"]
ln1 = [w.peng_robinson_mixture([x], [1.0], 300.0, 3e6)[0][0] for x in g]
check("Peng-Robinson: one gas in the mixture formula is the single-gas formula",
      all(abs(3e6 * np.exp(a_) - w.peng_robinson_fugacity(x, 300.0, 3e6)[0]) < 1e-3 for a_, x in zip(ln1, g)))
check("Peng-Robinson: the same gas split in two keeps its fugacity coefficient",
      np.allclose(w.peng_robinson_mixture(["co2", "co2"], [0.3, 0.7], 300.0, 3e6)[0], ln1[0]))
check("Peng-Robinson: ideal at low pressure", np.allclose(np.exp(w.peng_robinson_mixture(g, [0.15, 0.85], 300.0, 10.0)[0]), 1.0, atol=1e-6))


def g_res(n, T_, P_, k=None):                                       # n G_res / RT from the compressibility: ln phi_i is its derivative by n_i
    n = np.asarray(n, float)
    x = n / n.sum()
    return n.sum() * float(x @ w.peng_robinson_mixture(g, x, T_, P_, k)[0])


for k in (None, {(0, 1): -0.017}):
    lp = w.peng_robinson_mixture(g, [0.15, 0.85], 300.0, 5e6, k)[0]
    num = [(g_res([0.15 + (i == 0) * 1e-5, 0.85 + (i == 1) * 1e-5], 300.0, 5e6, k) - g_res([0.15 - (i == 0) * 1e-5, 0.85 - (i == 1) * 1e-5], 300.0, 5e6, k)) / 2e-5
           for i in range(2)]
    check(f"Peng-Robinson: ln phi_i is the derivative of the residual Gibbs energy by n_i (k_ij {'0' if k is None else 'given'})", np.allclose(lp, num, atol=1e-6), (lp, num))
lp = w.peng_robinson_mixture(g, [0.15, 0.85], 300.0, 5e6)[0]
P_ = np.linspace(1.0, 5e6, 4001)
tc, pc, om = w.PR_GASES["co2"]
# volume route, independent of the ln phi formula: sum y_i ln phi_i = integral of (Z - 1)/P dP
def z_mix(y_, T_, p_):
    a_, b2 = [], []
    for x in g:
        tc_, pc_, om_ = w.PR_GASES[x]
        ka = 0.37464 + 1.54226 * om_ - 0.26992 * om_ ** 2
        a_.append(0.45724 * (8.314462618 * tc_) ** 2 / pc_ * (1 + ka * (1 - np.sqrt(T_ / tc_))) ** 2)
        b2.append(0.07780 * 8.314462618 * tc_ / pc_)
    am = sum(y_[i] * y_[j] * np.sqrt(a_[i] * a_[j]) for i in range(2) for j in range(2))
    bm = float(np.dot(y_, b2))
    A, B = am * p_ / (8.314462618 * T_) ** 2, bm * p_ / (8.314462618 * T_)
    z = np.roots([1, B - 1, A - 3 * B * B - 2 * B, -(A * B - B * B - B ** 3)])
    return max(x.real for x in z if abs(x.imag) < 1e-9)


zz = np.array([(z_mix([0.15, 0.85], 300.0, p_) - 1) / p_ for p_ in P_])
integ = float(((zz[1:] + zz[:-1]) / 2 * np.diff(P_)).sum())
check("Peng-Robinson: the fugacity coefficients agree with the integral of (Z - 1)/P", abs(float(np.dot([0.15, 0.85], lp)) - integ) < 1e-4, (np.dot([0.15, 0.85], lp), integ))
# at low pressure H_res = P (B - T dB/dT) with the second virial coefficient of the equation, B = b - a(T)/(R T)
Rg = 8.314462618
ka = 0.37464 + 1.54226 * om - 0.26992 * om * om
a_t = lambda T_: 0.45724 * (Rg * tc) ** 2 / pc * (1 + ka * (1 - np.sqrt(T_ / tc))) ** 2      # noqa: E731
B_t = lambda T_: 0.07780 * Rg * tc / pc - a_t(T_) / (Rg * T_)                               # noqa: E731
h_vir = 1e3 * (B_t(300.0) - 300.0 * (B_t(300.1) - B_t(299.9)) / 0.2) / 1000.0                # 1 kPa, kJ/mol
hres = w.pr_residual_enthalpy(["co2"], [1.0], 300.0, 1e3)[0] * KJ
check("residual enthalpy: at low pressure P (B - T dB/dT)", abs(hres / h_vir - 1) < 2e-3 and hres < 0, (hres, h_vir))
check("residual enthalpy: zero for a dilute gas", abs(w.pr_residual_enthalpy(g, [0.5, 0.5], 300.0, 1.0)[0]) < 1e-6)
check("k_ij text: names, formulas, decimal comma, any order", w.parse_kij("CO2-N2: -0,017; ch4-co2: 0.09", ["n2", "co2", "ch4"]) == {(0, 1): -0.017, (1, 2): 0.09}
      and w.parse_kij("H2O - CO2: 0.1", ["water", "co2"]) == {(0, 1): 0.1} and w.parse_kij("", ["co2", "n2"]) == {})
check("k_ij text: a gas that is not in the mixture, or no number, is refused", raises(w.parse_kij, "co2-h2: 0.1", ["co2", "n2"]) and raises(w.parse_kij, "co2-n2", ["co2", "n2"])
      and raises(w.parse_kij, "co2-co2: 0.1", ["co2", "n2"]))

# ---- the gases from the settings ------------------------------------------------------------------------------------------
gs = w.gcmc_gases({"n_gases": "3", "molecule": "co2", "molecule_2": "n2", "molecule_3": "ch4", "y_1": "15", "y_2": "80,5"})
check("settings: the last gas is the rest of the mixture", [x["name"] for x in gs] == ["co2", "n2", "ch4"] and np.allclose([x["y"] for x in gs], [0.15, 0.805, 0.045]))
check("settings: one gas has y = 1, whatever the other fields say", w.gcmc_gases({"molecule": "co2", "molecule_2": "co2", "y_1": "0"}) == [{"name": "co2", "file": "", "y": 1.0}])
check("settings: the Henry constant is for the first gas only", len(w.gcmc_gases({"n_gases": 2, "gcmc_mode": "widom", "molecule": "co2"})) == 1)
check("settings: shares of 100 % or zero, and the same gas twice, are refused",
      raises(w.gcmc_gases, {"n_gases": 2, "molecule": "co2", "molecule_2": "n2", "y_1": 100}) and raises(w.gcmc_gases, {"n_gases": 2, "molecule": "co2", "molecule_2": "n2", "y_1": 0})
      and raises(w.gcmc_gases, {"n_gases": 2, "molecule": "co2", "molecule_2": "co2", "y_1": 50}))

from core.workflow.preflight import _gcmc_mixture_problem
from core.workflow.step_params import PARAMS, defaults_for, params_for, validate_params
d = dict(defaults_for("gcmc"))
check("settings: the defaults of a mixture are valid", not validate_params("gcmc", {"n_gases": "2", "molecule": "co2"}, "bulk") and _gcmc_mixture_problem(dict(d, n_gases="2", molecule="co2")) is None)
probs = [_gcmc_mixture_problem(dict(d, **x)) for x in (
    {"n_gases": "2", "molecule": "co2", "molecule_2": "co2"}, {"n_gases": "3", "molecule": "co2", "y_1": "60", "y_2": "50"},
    {"n_gases": "2", "molecule": "co2", "molecule_2": "file", "pressure_kind": "pr"}, {"n_gases": "2", "molecule": "co2", "pressure_kind": "pr", "pr_kij": "co2-h2: 1"},
    {"n_gases": "2", "molecule": "co2", "exchange_prob": "0.9"}, {"molecule": "file", "pressure_kind": "pr"})]
check("before the start: the same gas twice, shares over 100 %, no equation of state, wrong k_ij and too many moves are each named",
      probs == ["pf_gcmc_same", "pf_gcmc_share", "pf_gcmc_pr", "pf_gcmc_kij", "pf_gcmc_prob", "pf_gcmc_pr"], probs)
vis = {k: {p_.name for p_ in params_for("gcmc") if p_.visible({a_: str(b2) for a_, b2 in dict(d, **v).items()}, kind)}
       for k, v, kind in (("one", {}, "bulk"), ("mix", {"n_gases": "3", "pressure_kind": "pr"}, "bulk"), ("slab", {}, "slab"), ("widom", {"gcmc_mode": "widom", "n_gases": "3"}, "bulk"))}
check("settings: one gas shows none of the mixture's fields", not vis["one"] & {"molecule_2", "y_1", "pr_kij", "identity_prob"})
check("settings: three gases show three molecules and two shares", {"molecule", "molecule_2", "molecule_3", "y_1", "y_2", "pr_kij", "identity_prob"} <= vis["mix"] and not vis["mix"] & {"molecule_4", "y_3"})
check("settings: the insertion region is shown for a surface only", {"region_z_min", "region_z_max"} <= vis["slab"] and not (vis["one"] | vis["mix"]) & {"region_z_min", "region_z_max"})
check("settings: the largest number of molecules and the pair check are the program's own", not {"max_molecules", "pair_check"} & {p_.name for p_ in PARAMS["gcmc"]})
check("settings: the Henry constant takes one gas", not vis["widom"] & {"n_gases", "molecule_2", "y_1"})

# ---- the whole step ---------------------------------------------------------------------------------------------------------
spec = {"model_family": "LJ", "model_options": {"sigma": 3.3, "epsilon": 0.012, "rc": 8.0}, "lang": "en"}
ctx = w.Ctx(spec, w.build_calculator(spec))
mf = Path(tempfile.mkdtemp()) / "ne.xyz"
mf.write_text("1\n\nNe 0 0 0\n", encoding="utf-8")
base = {"temperature_k": 150.0, "pressures_kpa": "100; 600", "n_equil": 200, "n_prod": 2500, "thin": 50, "n_gases": 2, "molecule": "ar", "molecule_2": "file",
        "molecule_file_2": str(mf), "y_1": 25, "min_distance_a": 2.7, "uncertainty_model": "none", "seed": 3, "step": 1.0}
dd = Path(tempfile.mkdtemp())
out = w.step_gcmc(ctx, lat.copy(), base, "bulk", None, dd)
res = out["results"]
q0 = res["points"][-1]
check("step: each gas has its own loading, share, fugacity and heat", [x["label"] for x in q0["gases"]] == ["Ar", "ne"] and [x["y"] for x in q0["gases"]] == [0.25, 0.75]
      and [x["fugacity_kpa"] for x in q0["gases"]] == [150.0, 450.0] and all(x["q_st_kj_mol"] is not None for x in q0["gases"]), q0["gases"])
check("step: the gases add up to the total", all(abs(sum(x["mean_n"] for x in q_["gases"]) - q_["mean_n"]) < 2e-4 and abs(sum(x["x"] for x in q_["gases"]) - 1) < 1e-4 for q_ in res["points"]))
c = q0["selectivity"][0]
r1, r2 = (next(x for x in q0["gases"] if x["label"] == n_) for n_ in (c["of"], c["over"]))
check("step: S = (x1/x2)/(y1/y2) from the loadings shown, with an error", abs(c["value"] - r1["mean_n"] / r2["mean_n"] * r2["y"] / r1["y"]) < 0.02 * c["value"] and c["err"] > 0, c)
check("step: here both guests are the same Lennard-Jones atom, so S = 1", abs(c["value"] - 1) < 4 * c["err"], c)
rows = list(csv.DictReader((dd / "gcmc_isotherm.csv").open(encoding="utf-8")))
check("step: the CSV has the columns of each gas and the selectivity", len(rows) == 2 and abs(float(rows[1]["mean_N_Ar"]) - q0["gases"][0]["mean_n"]) < 1e-9
      and float(rows[1][f"S_{c['of']}/{c['over']}"]) == c["value"] and rows[1]["y_ne"] == "0.75", list(rows[1]))
check("step: a density map for each gas and one for all", {"gcmc_density_02.cube", "gcmc_density_02_Ar.cube", "gcmc_density_02_ne.cube"} <= {x.name for x in dd.iterdir()})
fr = read(dd / "gcmc_frames.extxyz", ":")
check("step: the frames say how many of each gas they hold", all(x.info["n_Ar"] + x.info["n_ne"] == x.info["n_guests"] == len(x) - 8 for x in fr)
      and all(x.get_chemical_symbols()[8:].count("Ne") == x.info["n_ne"] for x in fr))
check("step: identity changes are counted, the pair checks are kept for each gas", res["moves"]["identity"]["accepted"] > 0 and [x["molecules"] for x in res["pair_checks"]] == ["Ar", "ne"])
check("step: one line for the summary names the gases and S", " Ar + " in w.headline("gcmc", res) and "S(" in w.headline("gcmc", res), w.headline("gcmc", res))
f_ = w.write_step_data("gcmc", res, Path(tempfile.mkdtemp()))
check("step: the count of each gas is in the exported series", len(res["series"]["n_Ar"]) == len(res["series"]["step"]) == len(res["series"]["n_ne"]))
again = w.step_gcmc(w.Ctx(spec, w.build_calculator(spec)), lat.copy(), base, "bulk", None, Path(tempfile.mkdtemp()))["results"]
for x in (res, again):
    for c in x["pair_checks"]:
        c.pop("seconds", None)
check("step: the same seed gives the same result", again == res)

same = w.step_gcmc(ctx, lat.copy(), dict(base, n_gases=1, max_molecules=0), "bulk", None, Path(tempfile.mkdtemp()))["results"]
one_ = w.step_gcmc(ctx, lat.copy(), dict(base, n_gases=1, max_molecules=500, molecule_2="co2"), "bulk", None, Path(tempfile.mkdtemp()))["results"]
check("one gas: no mixture fields in the result, the automatic limit changes nothing", "gases" not in same and "gases" not in same["points"][0] and same["points"] == one_["points"])
slab_on_bulk = w.step_gcmc(ctx, lat.copy(), dict(base, n_gases=1, region_z_max=0.3), "bulk", None, Path(tempfile.mkdtemp()))["results"]
check("bulk: a region left over from a surface is not used (the window does not show it)", slab_on_bulk["region_z"] == [0.0, 1.0] and slab_on_bulk["points"] == same["points"])


class NoNe(Zero):                                                   # Ne is never let in
    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        self.results["energy"] = 50.0 * (atoms.numbers == 10).sum() if len(atoms) > 1 else 0.0


out = w.step_gcmc(w.Ctx(spec, NoNe()), lat.copy(), dict(base, pressures_kpa="3000"), "bulk", None, Path(tempfile.mkdtemp()))
q0 = out["results"]["points"][0]
c = q0["selectivity"][0]
check("step: a gas that never gets in gives 'S above ...', no value, no error, and a note", c["of"] == "Ar" and c["value"] is None and c["above"] > 1 and c["below"] is None
      and any("as a bound only" in x for x in out["warnings"]) and q0["gases"][1]["q_st_kj_mol"] is None and "inf" not in str(out["results"]).lower().replace("info", ""), c)

pr = w.step_gcmc(w.Ctx(spec, Zero()), lat.copy(), dict(base, molecule="co2", molecule_2="n2", pressure_kind="pr", temperature_k=300, relax_template=False), "bulk", None, Path(tempfile.mkdtemp()))
fx = [x["fugacity_kpa"] for x in pr["results"]["points"][1]["gases"]]
want = 600 * np.array([0.25, 0.75]) * np.exp(w.peng_robinson_mixture(["co2", "n2"], [0.25, 0.75], 300.0, 6e5)[0])
note = " ".join(pr["warnings"])
check("step: Peng-Robinson fugacities of the mixture are used", np.allclose(fx, want, rtol=1e-5), (fx, want))
check("step: k_ij = 0 is said when none was given", "k_ij): CO2–N2 0; all 0, because none were given" in note and pr["results"]["pr_kij"] == [{"pair": "CO2-N2", "k": 0.0}], note)
kj = w.step_gcmc(w.Ctx(spec, Zero()), lat.copy(), dict(base, molecule="co2", molecule_2="n2", pressure_kind="pr", temperature_k=300, relax_template=False,
                                                       pr_kij="co2-n2: -0,017", n_prod=20), "bulk", None, Path(tempfile.mkdtemp()))
check("step: a given k_ij is used and shown", kj["results"]["points"][1]["gases"][0]["fugacity_kpa"] != fx[0] and "CO2–N2 -0.017." in " ".join(kj["warnings"]))
ide = " ".join(w.step_gcmc(w.Ctx(spec, Zero()), lat.copy(), dict(base, n_prod=20), "bulk", None, Path(tempfile.mkdtemp()))["warnings"])
check("step: an ideal gas phase is said to be ideal, in the heat too", "ideal gas (f = P * y_i), in the isosteric heat too" in ide, ide)
zz_ = dict(base, n_gases=1, molecule="co2", temperature_k=300, relax_template=False)
qs = [w.step_gcmc(w.Ctx(spec, Zero()), lat.copy(), dict(zz_, pressure_kind=k), "bulk", None, Path(tempfile.mkdtemp()))["results"]["points"][1]["q_st_kj_mol"] for k in ("ideal", "pr")]
hr = w.pr_residual_enthalpy(["co2"], [1.0], 300.0, 6e5)[0] * KJ
check("one real gas: without any attraction q = kT, and with Peng-Robinson kT + the residual enthalpy", abs(qs[0] - 300 * w.units.kB * KJ) < 1e-3 and abs(qs[1] - qs[0] - hr) < 2e-3, (qs, hr))

# water already in the structure is a guest of the mixture, whatever its place in the list
from ase.build import molecule
wet = lat.copy() + (lambda m_: (m_.translate([4.0, 4.0, 4.0]), m_)[1])(molecule("H2O"))
mw = w.step_gcmc(w.Ctx(spec, Zero()), wet, dict(base, molecule="co2", molecule_2="water", relax_template=False, pressures_kpa="0.001", n_equil=0, n_prod=3, exchange_prob=0.05, identity_prob=0),
                 "bulk", None, Path(tempfile.mkdtemp()))["results"]
check("step: a water already in the structure starts as a water of the mixture", mw["guests_at_start"] == 1 and mw["points"][0]["gases"][1]["mean_n"] > 0, mw["points"][0]["gases"])

from core.reports.methods_text import step_sentence
txt = [step_sentence({"id": "gcmc", "params": base, "results": x["results"]}) for x in (pr, kj)]
check("methods text: the mixture, S, the heats and k_ij are named", all(k in txt[0] for k in ("CO2 25 mol%, N2 75 mol%", "identity changes", "S = (x1/x2)/(y1/y2)", "interaction energy", "all binary interaction parameters set to zero",
                                                                                              "residual enthalpy")) and "CO2-N2 -0.017" in txt[1], txt[0])

# ---- pairs of two different molecules ------------------------------------------------------------------------------------
def lj_two(pos):
    d_ = pos[1:] - pos[0]
    r2 = (d_ ** 2).sum(1)
    s6 = (9.0 / r2) ** 3
    g_ = (-24 * 0.01 * (2 * s6 ** 2 - s6) / r2)[:, None] * d_
    return float((4 * 0.01 * (s6 ** 2 - s6)).sum()), np.vstack([g_.sum(0)[None], -g_])


m2 = w.guest_pair_minimum(lambda q_: lj_two(q_)[0], lj_two, atom1, rel2=np.array([[0, 0, -0.6], [0, 0, 0.6]]))
check("pair of different molecules: an atom beside a two-site molecule, both contacts at the optimum (-2 epsilon, exact)",
      abs(m2["e_kj_mol"] + 0.02 * KJ) < 1e-3 and abs(m2["distance_a"] - np.sqrt(2 ** (1 / 3) * 9 - 0.36)) < 0.02, m2)
check("pair of different molecules: published values with their source", all(e_ < 0 and "(20" in s_ and list(k) == sorted(k) for k, (e_, s_) in w.CROSS_REFERENCES.items()))

print(f"\n{sum(ok for _, ok in results)}/{len(results)} passed")
sys.exit(0 if all(ok for _, ok in results) else 1)
