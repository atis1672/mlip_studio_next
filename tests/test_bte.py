"""Lattice thermal conductivity (stage 69): the settings screen's count of displaced cells, the step on a Lennard-Jones crystal, and phono3py's
linewidths and conductivity against a separate solution of the Boltzmann equation whose force constants come from the analytic derivatives of the
potential (no phono3py in it). Resume, time limit, BORN file, plan and texts. Needs ase, numpy, scipy, spglib and phono3py 4.13.0;
without phono3py (it belongs to the model environments) the parts that run the step are skipped and said so."""
import os, sys, tempfile, time
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "calculators"))
import mlip_worker as w
from ase import Atoms, units
from ase.build import bulk
from ase.calculators.lj import LennardJones

logs = []
w.log = lambda *a, **k: logs.append(" ".join(map(str, a)))
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (str(extra) and not cond) else ""), flush=True)


EPS, SIG = 0.0104, 3.40                                              # argon: eV, Å
A0 = 2 ** (1 / 6) * SIG * np.sqrt(2)                                 # nearest neighbours at the minimum: no force, no pressure
lj = lambda: LennardJones(sigma=SIG, epsilon=EPS, rc=4.6)  # noqa: E731   (nearest neighbours only)
ctx = lambda: w.Ctx({"model_family": "TEST"}, lj())  # noqa: E731
tmp = lambda: Path(tempfile.mkdtemp())  # noqa: E731

# ---- an own solution: force constants by hand, golden rule with Gaussians, relaxation time and full solution -----------------------------
hbar, kB, amu, eV, ANG = 1.054571817e-34, 1.380649e-23, 1.66053906660e-27, 1.602176634e-19, 1e-10


def own_kappa(mass, mesh, sigma_thz, temps):
    """Linewidths (THz), relaxation-time and full conductivity (W/(m K)) of an fcc crystal with nearest-neighbour Lennard-Jones bonds."""
    prim = A0 / 2 * np.array([[0, 1, 1], [1, 0, 1], [1, 1, 0.0]])
    V0, m, one = abs(np.linalg.det(prim)) * ANG ** 3, mass * amu, np.eye(3)
    H = A0 / 2 * np.array([[0, 1, 1], [1, 0, 1], [1, 1, 0], [0, 1, -1], [1, 0, -1], [1, -1, 0.0]])
    r = np.linalg.norm(H[0])
    s6 = (SIG / r) ** 6
    f1, f2, f3 = (4 * EPS * eV * x for x in ((-12 * s6 ** 2 + 6 * s6) / r, (156 * s6 ** 2 - 42 * s6) / r ** 2, (-2184 * s6 ** 2 + 336 * s6) / r ** 3))
    n = H / r
    K2 = np.array([f2 * np.outer(u, u) + f1 / r * (one - np.outer(u, u)) for u in n]) / ANG ** 2
    aa, bb = f3 - 3 * f2 / r + 3 * f1 / r ** 2, f2 / r - f1 / r ** 2
    K3 = np.array([aa * np.einsum("a,b,c", u, u, u) + bb * (np.einsum("ab,c", one, u) + np.einsum("ac,b", one, u) + np.einsum("bc,a", one, u)) for u in n]) / ANG ** 3
    g = np.stack(np.meshgrid(*[np.arange(mesh)] * 3, indexing="ij"), -1).reshape(-1, 3)
    N = len(g)
    ph = (g / mesh) @ (np.linalg.inv(prim).T * 2 * np.pi) @ H.T
    w2, e = np.linalg.eigh(2 * np.einsum("qh,hab->qab", 1 - np.cos(ph), K2) / m)
    om = np.sqrt(np.maximum(w2, 0))
    ok = om > 1e-3 * om.max()
    dD = 2 * np.einsum("qh,hx,hab->xqab", np.sin(ph), H * ANG, K2) / m
    v = np.einsum("qas,xqab,qbs->xqs", e, dD, e) / (2 * np.maximum(om, 1e-30)) * ok
    E, s = np.exp(1j * ph) - 1, 2 * np.pi * sigma_thz * 1e12
    gauss = lambda x: np.exp(-x * x / 2 / s ** 2) / s / np.sqrt(2 * np.pi)  # noqa: E731
    nT = len(temps)
    occ = [np.where(ok, 1 / (np.exp(np.minimum(hbar * np.maximum(om, 1e-30) / kB / T, 500)) - 1), 0) for T in temps]
    G, M = np.zeros((nT, N, 3)), np.zeros((nT, 3 * N, 3 * N))
    j = np.arange(N)
    for i in range(N):
        k = np.ravel_multi_index(tuple(((-g[i] - g) % mesh).T), (mesh,) * 3)
        amp = np.einsum("h,qh,qh,habc,as,qbt,qcu->qstu", E[i], E[j], E[k], K3, e[i], e[j], e[k], optimize=True)
        W1, W2, W3 = om[i][None, :, None, None], om[j][:, None, :, None], om[k][:, None, None, :]
        P = np.where(ok[i][None, :, None, None] & ok[j][:, None, :, None] & ok[k][:, None, None, :], abs(amp) ** 2 / np.maximum(W1 * W2 * W3, 1e-300), 0)
        d1, d23 = gauss(W1 - W2 - W3), gauss(W1 + W2 - W3) - gauss(W1 - W2 + W3)
        for t in range(nT):
            n2, n3 = occ[t][j][:, None, :, None], occ[t][k][:, None, None, :]
            x = np.pi * hbar / (16 * m ** 3 * N) * P * ((n2 + n3 + 1) * d1 + (n2 - n3) * d23)
            G[t, i] = x.sum(axis=(0, 2, 3))
            for b in range(3):                                       # omega v = sum 2 gamma (omega F + omega' F' + omega'' F'')
                M[t, 3 * i + b] = 4 * (x[:, b].sum(axis=2) * om).ravel()
    rta, full = [], []
    keep = ok.ravel()
    for t, T in enumerate(temps):
        x = hbar * om / kB / T
        C = np.where(ok, kB * x ** 2 * np.exp(np.minimum(x, 500)) * occ[t] ** 2, 0)
        rta.append((C * v[0] ** 2 / np.maximum(2 * G[t], 1e-30) * ok).sum() / N / V0)
        B = M[t].copy()
        B[np.arange(3 * N), np.arange(3 * N)] += 2 * (G[t] * om).ravel()
        F = np.linalg.solve(B[np.ix_(keep, keep)], (om * v[0]).ravel()[keep])
        full.append(((C * v[0]).ravel()[keep] * F).sum() / N / V0)
    return om / 2 / np.pi / 1e12, G / 2 / np.pi / 1e12, np.array(rta), np.array(full), g


# ---- how many displaced cells: numbers of phono3py 4.13.0 (its own generator), supercell and cutoff as written ----------------------------
si = bulk("Si", cubic=True)
mgo = bulk("MgO", "rocksalt", a=4.21, cubic=True)
hcp = bulk("Mg", "hcp", a=3.2, c=5.2)
got = [w.fc3_displacement_count(a, sc, c) for a, sc, c in ((si, (2, 2, 2), 0), (mgo, (2, 2, 2), 0), (hcp, (3, 3, 2), 0), (bulk("Si"), (3, 3, 3), 0), (bulk("Si"), (3, 3, 3), 4.0))]
check("number of displaced supercells (Si, MgO, Mg, primitive Si with and without a cutoff) as phono3py's list", got == [111, 146, 176, 181, 57], got)

# ---- plan, settings, texts ---------------------------------------------------------------------------------------------------------------
from core.results.result_models import INTERNAL
from core.models.model_registry import get_model
from core.reports.methods_text import build
from core.workflow.capability import NO, OK, WARN, capability
from core.workflow.planner import build_plan
from core.workflow.step_params import defaults_for, validate_params
from services.i18n.strings import STRINGS

mp = get_model("MACE_MP:medium")
check("offered for a crystal, not for a slab or a molecule; a warning for a model with direct forces",
      capability("bte", mp).status == OK and capability("bte", mp, "slab").status == NO and capability("bte", mp, "molecule").status == NO and capability("bte", get_model("ORB:orb-v2")).status == WARN)
p = build_plan(["bte", "qha"], mp, "bulk")
check("plan: the cell is relaxed first, then the expansion, then the conductivity", p.step_ids == ["cell", "qha", "bte"] and p.steps[0].auto, p.step_ids)
check("settings: the defaults are valid", not validate_params("bte", defaults_for("bte"), "bulk"))
note = [w.polar_note(s) for s in ("phon", "qha", "bte")]
check("polar crystals: the missing LO-TO splitting is said for phonons, expansion and conductivity; not for an element or an alloy",
      all("LO" in x for x in note) and len(set(note)) == 3 and w.is_polar(mgo) and not w.is_polar(si) and not w.is_polar(bulk("NiAl", "cesiumchloride", a=2.89)))
x = np.array([1.0, 10.0, 100.0, 1000.0])
gx, gy, fx, fy = w.bte_accumulation(x[::-1] * 10, np.array([4.0, 3.0, 2.0, 1.0]))
check("mean free paths: the shares add up in the order of the path", np.allclose(fy, [0.1, 0.3, 0.6, 1.0]) and np.allclose(fx, x) and abs(gy[-1] - 1) < 1e-9, (fx, fy))

try:
    import phono3py
    have = True
except ImportError:
    have = False
    print("SKIP the step itself: phono3py is not in this Python (it is in the model environments)")

if not have:
    try:
        w.step_bte(ctx(), bulk("Ar", a=A0), {}, "bulk", None, tmp())
        msg = ""
    except RuntimeError as exc:
        msg = str(exc)
    check("without phono3py the step says what to do", "Install.bat" in msg, msg)
else:
    import warnings
    warnings.filterwarnings("ignore")
    # ---- the step on argon ---------------------------------------------------------------------------------------------------------------
    ar = bulk("Ar", cubic=True, a=A0)
    d = tmp()
    P = dict(supercell="2x2x2", fc2_length_a=15.0, q_length_a=30.0, t_min=20, t_max=80, t_step=30, temperature_k=50, isotopes=False, bte_solution="lbte")
    t0 = time.time()
    r = w.step_bte(ctx(), ar.copy(), P, "bulk", None, d)
    R = r["results"]
    K = np.array(R["kappa_w_mk"])
    print(f"     argon: {time.time() - t0:.0f} s, kappa(50 K) = {R['kappa_ref_w_mk']} (full), {R['kappa_rta_ref_w_mk']} (RTA) W/(m K)")
    check("a cubic crystal: xx = yy = zz, no off-diagonal part, falling with the temperature", np.allclose(K[:, 0], K[:, 1], rtol=1e-3) and np.allclose(K[:, 0], K[:, 2], rtol=1e-3)
          and np.all(abs(K[:, 3:]) < 1e-3 * K[:, :1]) and np.all(np.diff(K[:, 0]) < 0), K.tolist())
    check("the full solution is above the relaxation-time one (normal processes keep the current)", R["solution"] == "lbte" and R["kappa_ref_w_mk"] > R["kappa_rta_ref_w_mk"] > 0)
    check("three meshes and the cut force constants are reported", len(R["mesh_convergence"]) == 3 and R["cutoff_convergence"][-1]["cutoff_a"] is None and len(R["cutoff_convergence"]) >= 2, (R["mesh_convergence"], R["cutoff_convergence"]))
    check("nearest-neighbour bonds: cutting the third order beyond them changes nothing", abs(R["cutoff_change_pct"]) < 1.0, R["cutoff_convergence"])
    check("the number of cells is the one of the settings screen", R["n_displaced"] == w.fc3_displacement_count(ar, (2, 2, 2)), (R["n_displaced"], w.fc3_displacement_count(ar, (2, 2, 2))))
    sp = R["spectral"]
    check("the spectrum adds up to the conductivity of the relaxation-time solution", abs(sum(sp["kappa"]) * (sp["freq_thz"][1] - sp["freq_thz"][0]) / R["kappa_rta_ref_w_mk"] - 1) < 5e-3)

    # ---- the same crystal, solved apart -------------------------------------------------------------------------------------------------
    ph3 = phono3py.load(str(d / "phono3py_params.yaml"), log_level=0)
    T, mesh, sg = [20.0, 50.0, 80.0], 7, 0.15
    ph3.sigmas = [sg]
    ph3.mesh_numbers = [mesh] * 3
    ph3.init_phph_interaction()
    ph3.run_thermal_conductivity(temperatures=T, is_LBTE=True)
    c = ph3.thermal_conductivity
    f_own, g_own, k_rta, k_full, grid = own_kappa(39.948, mesh, sg, T)
    fr, gm = np.array(c.frequencies), np.array(c.gamma)[0]
    dw = dg = 0.0
    for i in range(1, len(fr)):                                      # every irreducible point but Γ: the own point with the same three frequencies and linewidths
        near = np.flatnonzero(np.abs(f_own - fr[i]).max(axis=1) < 1e-3 * fr.max())
        if not len(near):
            dw = 1.0
            continue
        dw = max(dw, np.abs(f_own[near[0]] - fr[i]).max() / fr.max())
        dg = max(dg, min(np.abs(np.sort(g_own[1, q]) / np.sort(gm[1, i]) - 1).max() for q in near))
    check("frequencies as from the hand-derived force constants (0.2 %: finite displacements of 0.03 Å against derivatives)", dw < 2e-3, dw)
    check("linewidths of every q-point as from the own golden rule (0.5 %)", dg < 5e-3, dg)
    kr, kl = np.array(c.kappa_RTA)[0, :, 0], np.array(c.kappa)[0, :, 0]
    check("conductivity, relaxation time: within 3 % of the own solution", np.all(abs(k_rta / kr - 1) < 0.03), (k_rta, kr))
    check("conductivity, full solution: within 5 % of the own solution", np.all(abs(k_full / kl - 1) < 0.05), (k_full, kl))

    # ---- data, one line, methods text ---------------------------------------------------------------------------------------------------
    files = {Path(f).name for f in w.write_step_data("bte", R, d)}
    check("data files", {"kappa.csv", "kappa_mean_free_path.csv", "kappa_spectrum.csv", "phonon_lifetimes.csv", "kappa_convergence.csv"} <= files, files)
    check("one line for the summary", "κ" in w.headline("bte", R) and "50 K" in w.headline("bte", R), w.headline("bte", R))
    scal = [k for k, v in R.items() if not isinstance(v, (list, dict)) and v is not None and k not in INTERNAL]
    check("every quantity has a Turkish and an English name in the Inspector", not [k for k in scal if "ins_q_" + k not in STRINGS], [k for k in scal if "ins_q_" + k not in STRINGS])
    txt = " ".join(build({"model_family": "MACE_MP", "model_variant": "medium-mpa-0", "structures": [{"name": "Ar", "formula": "Ar", "natoms": 4, "kind": "bulk", "steps": [
        {"id": "bte", "name": "BTE", "status": "ok", "params": dict(defaults_for("bte"), **P), "results": R}]}]}).split())
    check("methods text: Boltzmann equation, third order, supercell, mesh, both references", all(s in txt for s in ("Boltzmann", "Third-order", "2x2x2", R["mesh_final"], "10.1103/PhysRevB.91.094306", "10.1103/PhysRevLett.110.265506")), txt[:1800])

    # ---- stop and go on, time limit ------------------------------------------------------------------------------------------------------
    d2 = tmp()
    Q = dict(P, q_length_a=15.0, check_cutoff=False, bte_solution="rta")
    try:
        w.step_bte(ctx(), ar.copy(), dict(Q, max_hours=1e-7), "bulk", None, d2)
        msg = ""
    except RuntimeError as exc:
        msg = str(exc)
    check("a job that would pass the time limit stops after the first cells and says how long it would take", ("saat" in msg or "hours" in msg) and (d2 / "bte_forces.npz").exists(), msg)
    logs.clear()
    r2 = w.step_bte(ctx(), ar.copy(), Q, "bulk", None, d2)
    check("the forces already computed are used again", any("[RESUME]" in x for x in logs), logs[:4])
    check("the relaxation-time choice gives no full solution", r2["results"]["solution"] == "rta")

    # ---- a layered order of two elements: another tensor per axis, and Born charges from a file ------------------------------------------
    a = A0 / np.sqrt(2)
    lay = Atoms("ArNe", scaled_positions=[(0, 0, 0), (0.5, 0.5, 0.5)], cell=[a, a, A0], pbc=True)
    S = dict(supercell="3x3x2", fc2_length_a=0.0, q_length_a=24.0, t_min=50, t_max=50, t_step=10, temperature_k=50, check_cutoff=False, isotopes=False)
    d3 = tmp()
    r3 = w.step_bte(ctx(), lay.copy(), S, "bulk", None, d3)
    L3 = r3["results"]
    check("tetragonal crystal: xx = yy, zz differs", abs(L3["kappa_xx_ref_w_mk"] / L3["kappa_yy_ref_w_mk"] - 1) < 1e-3 and abs(L3["kappa_zz_ref_w_mk"] / L3["kappa_xx_ref_w_mk"] - 1) > 0.02, L3["kappa_w_mk"])
    turn = lay[[0, 1]]
    turn.set_cell(lay.cell.array[[2, 0, 1]] @ np.array([[0.36, 0.48, -0.8], [-0.8, 0.6, 0.0], [0.48, 0.64, 0.6]]), scale_atoms=False)
    turn.set_scaled_positions(lay.get_scaled_positions()[:, [2, 0, 1]])
    T3 = w.step_bte(ctx(), turn, dict(S, supercell="2x3x3"), "bulk", None, tmp())["results"]
    k3, kt, kc = (np.array(x) for x in (L3["kappa_w_mk"], T3["kappa_w_mk"], T3["kappa_cell_w_mk"]))
    check("the same crystal with c first and turned in space: the same tensor along the crystal's axes, another along the cell's", np.abs(kt - k3).max() < 5e-3 * k3.max() and np.abs(kc - k3).max() > 0.01 * k3.max()
          and T3["c_axes"] == "crystal" and abs(T3["c_axes_cell"][2] - A0) < 1e-3, (k3.tolist(), kt.tolist(), kc.tolist()))
    check("the mean of the three does not depend on the axes", abs(kc[0, :3].mean() - T3["kappa_ref_w_mk"]) < 1e-3)
    head, line = next(Path(f) for f in w.write_step_data("bte", T3, tmp()) if f.endswith("kappa.csv")).read_text(encoding="utf-8").splitlines()[:2]
    check("kappa.csv: both tensors and the axes", "kappa_loaded_cell_xx_W_mK" in head and head.endswith("axes") and "x || a; y || b; z || c" in line and len(line.split(",")) == len(head.split(",")), (head, line))
    check("without Born charges the result warns about the LO-TO splitting", not L3["nac"] and any("LO" in x and "BORN" in x for x in r3["warnings"]), r3["warnings"])
    (d3 / "BORN").write_text("14.399652\n2.0 0 0 0 2.0 0 0 0 2.0\n0.3 0 0 0 0.3 0 0 0 0.3\n-0.3 0 0 0 -0.3 0 0 0 -0.3\n", encoding="utf-8")
    r4 = w.step_bte(ctx(), lay.copy(), dict(S, born_file=str(d3 / "BORN")), "bulk", None, d3)
    N4 = r4["results"]
    check("with a BORN file the correction is used, κ changes and the warning goes", N4["nac"] and N4["kappa_ref_w_mk"] != L3["kappa_ref_w_mk"] and not any("BORN" in x for x in r4["warnings"]), (N4["kappa_ref_w_mk"], L3["kappa_ref_w_mk"]))

    # ---- no answer for an unstable lattice -----------------------------------------------------------------------------------------------
    try:
        w.step_bte(ctx(), bulk("Ar", "bcc", a=A0 / 1.26, cubic=True), dict(S, supercell="3x3x3"), "bulk", None, tmp())
        msg = ""
    except ValueError as exc:
        msg = str(exc)
    check("a structure with imaginary phonons (bcc argon) gives a reason, no numbers", "Sanal fonon" in msg or "Imaginary phonons" in msg, msg)

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed" + ("" if have else " (the step itself was skipped: no phono3py)"))
sys.exit(1 if bad else 0)
