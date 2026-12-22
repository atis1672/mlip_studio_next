"""Cluster expansion with icet and Monte Carlo with mchammer (plan stage 10c).

A standalone helper, run with the Python of the optional "icet" environment (or imported where icet is installed):

    python ce_icet.py prepare job.json out.json
    python ce_icet.py fit_mc  job.json out.json

``prepare`` writes the training candidates: every inequivalent decoration of the parent lattice up to ``enum_max_size``
primitive cells (Hart & Forcade enumeration), plus random decorations of larger supercells, at most ``n_train`` in all.
The MLIP energies are computed by the Workbench worker in the model environment (this file never imports a model).
``fit_mc`` fits the cluster expansion to the energies per site (cross-validated; icet's CrossValidationEstimator) and
runs canonical or semi-grand-canonical Monte Carlo on a supercell at the temperatures given, high to low (each
temperature starts from the last configuration of the one before: simulated annealing).

icet: Angqvist et al., Adv. Theory Simul. 2, 1900015 (2019), https://icet.materialsmodeling.org (MPL-2.0).
Vacancies are the symbol X (ASE's dummy atom); the worker removes them before the MLIP energy.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

KB = 8.617333262e-5


def _log(msg: str) -> None:
    print(msg, flush=True)


def _read_job(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _primitive(atoms):
    """The primitive cell of the parent structure (spglib, no idealisation); the parent itself when spglib finds none
    smaller or the structure is not periodic in 3D."""
    if not atoms.pbc.all():
        return atoms.copy()
    try:
        import spglib
        from ase import Atoms

        cell = (atoms.cell.array, atoms.get_scaled_positions(), atoms.numbers)
        out = spglib.standardize_cell(cell, to_primitive=True, no_idealize=True, symprec=1e-3)
        if out is None:
            return atoms.copy()
        lat, pos, num = out
        if len(num) >= len(atoms):
            return atoms.copy()
        return Atoms(numbers=num, cell=lat, scaled_positions=pos, pbc=True)
    except Exception:
        return atoms.copy()


def _prim_and_symbols(job):
    """Parent cell and the allowed species per site. ``substitutions`` maps the element now on a site to the species
    that may sit there, for example {"Cu": ["Cu", "Au"], "O": ["O", "X"]}; other elements stay fixed."""
    from ase.io import read

    prim = read(job["primitive"])
    sub = {str(k): [str(x) for x in v] for k, v in (job.get("substitutions") or {}).items()}
    if not sub:
        raise ValueError("no substitutions given (for example Cu: Cu, Au)")
    missing = [k for k in sub if k not in prim.get_chemical_symbols()]
    if missing:
        raise ValueError(f"the parent structure has no {', '.join(missing)}")
    allowed = []
    for a in prim:
        al = sub.get(a.symbol, [a.symbol])
        if a.symbol not in al:
            al = [a.symbol] + al
        allowed.append(al)
    return prim, allowed


def _cluster_space(prim, allowed, cutoffs):
    from icet import ClusterSpace

    return ClusterSpace(prim, cutoffs=[float(c) for c in cutoffs], chemical_symbols=allowed)


def _random_decoration(base, allowed_rep, rng, conc=None):
    """Random occupation of ``base`` (a supercell); ``allowed_rep`` lists the allowed species per site. When ``conc`` is
    None each active sublattice gets a random composition."""
    a = base.copy()
    sym = a.get_chemical_symbols()
    groups = {}
    for i, al in enumerate(allowed_rep):
        if len(al) > 1:
            groups.setdefault(tuple(al), []).append(i)
    for al, idx in groups.items():
        idx = np.array(idx)
        rng.shuffle(idx)
        if conc is None:
            w = rng.dirichlet(np.ones(len(al)))
        else:
            w = np.array([float(conc.get(s, 0.0)) for s in al])
            host = 1.0 - w.sum()
            if host < -1e-9:
                raise ValueError(f"concentrations add up to more than 1 on the sublattice {al}")
            hidx = [k for k, s in enumerate(al) if s not in conc]
            if hidx:
                w[hidx[0]] += max(host, 0.0)
            w = w / w.sum()
        counts = np.floor(w * len(idx)).astype(int)
        rest = len(idx) - counts.sum()
        for k in np.argsort(-(w * len(idx) - counts))[:rest]:
            counts[k] += 1
        pos = 0
        for s, n in zip(al, counts):
            for j in idx[pos:pos + n]:
                sym[j] = s
            pos += n
    a.set_chemical_symbols(sym)
    return a


def _supercells(prim, max_sites, rng, n):
    """Diagonal and a few sheared supercells with at most ``max_sites`` sites."""
    out = []
    pbc = prim.pbc
    reps = []
    for i in range(1, 9):
        for j in range(1, 9):
            for k in range(1, 9):
                m = (i if pbc[0] else 1) * (j if pbc[1] else 1) * (k if pbc[2] else 1)
                if m * len(prim) <= max_sites and m >= 2:
                    reps.append(((i if pbc[0] else 1), (j if pbc[1] else 1), (k if pbc[2] else 1)))
    reps = sorted(set(reps))
    if not reps:
        reps = [(1, 1, 1)]
    for t in range(n):
        out.append(prim.repeat(reps[int(rng.integers(len(reps)))]))
    return out


def _is_corner(a, allowed):
    """Every group of equivalent active sites (same allowed species) holds one species only: a pure end member."""
    groups = {}
    for sym, al in zip(a.get_chemical_symbols(), [allowed[i % len(allowed)] for i in range(len(a))]):
        if len(al) > 1:
            groups.setdefault(tuple(al), set()).add(sym)
    return all(len(v) == 1 for v in groups.values())


def _reference(train, species):
    """Linear reference E_ref(x) = sum_s x_s mu_s through the end members (least squares; x_s = N_s / N_sites). The
    cluster expansion is fitted to the mixing energy E - E_ref, so Delta mu = 0 in semi-grand-canonical MC means the
    end members are on equal footing. Without end members the reference is zero (total energy per site)."""
    corners = [a for a in train if a.info.get("ce_corner") and a.info.get("ce_energy_per_site") is not None]
    if len(corners) < 2:
        return {s: 0.0 for s in species}, False
    X = np.array([[a.get_chemical_symbols().count(s) / len(a) for s in species] for a in corners])
    y = np.array([float(a.info["ce_energy_per_site"]) for a in corners])
    mu, *_ = np.linalg.lstsq(X, y, rcond=None)
    return {s: float(m) for s, m in zip(species, mu)}, True


def prepare(job: dict) -> dict:
    from ase.io import read, write
    from icet.tools import enumerate_structures

    parent = read(job["parent"])
    prim = _primitive(parent) if job.get("to_primitive", True) else parent.copy()
    prim.info = {}
    prim_path = Path(job["out_dir"]) / "ce_primitive.extxyz"
    write(str(prim_path), prim)
    job = dict(job, primitive=str(prim_path))
    prim, allowed = _prim_and_symbols(job)
    rng = np.random.default_rng(int(job.get("seed", 0)))
    n_train = int(job.get("n_train", 60))
    max_size = int(job.get("enum_max_size", 4))
    t0 = time.time()
    enum = []
    for s in enumerate_structures(prim, range(1, max_size + 1), allowed):
        enum.append(s)
        if len(enum) > 20000:
            break
    n_enum = len(enum)
    keep_enum = int(round(n_train * float(job.get("enum_fraction", 0.6))))
    if n_enum > keep_enum:
        # always keep the pure end members (the smallest cells), sample the rest
        small = [s for s in enum if len(s) == len(prim)]
        rest = [s for s in enum if len(s) != len(prim)]
        pick = rng.choice(len(rest), size=max(0, keep_enum - len(small)), replace=False) if keep_enum > len(small) else []
        enum = small + [rest[int(i)] for i in sorted(pick)]
    n_rand = max(0, n_train - len(enum))
    rand = []
    for base in _supercells(prim, int(job.get("random_max_sites", 64)), rng, n_rand):
        rand.append(_random_decoration(base, [allowed[i % len(prim)] for i in range(len(base))], rng))
    structs = enum + rand
    out = Path(job["out_dir"]) / "ce_candidates.extxyz"
    for k, s in enumerate(structs):
        s.info["ce_index"] = k
        s.info["ce_source"] = "enumerated" if k < len(enum) else "random"
        s.info["ce_corner"] = bool(k < len(enum) and len(s) == len(prim) and _is_corner(s, allowed))
        write(str(out), s, append=k > 0)
    _log(f"[CE] {len(enum)} enumerated (of {n_enum}) + {len(rand)} random training structures in {time.time() - t0:.1f} s")
    return {"candidates": str(out), "primitive": str(prim_path), "n_primitive_sites": len(prim), "n_parent_sites": len(parent),
            "n_enumerated_total": n_enum, "n_enumerated": len(enum), "n_random": len(rand),
            "allowed": [list(a) for a in allowed]}


def _block_error(x, min_blocks=8):
    x = np.asarray(x, float)
    n = len(x)
    if n < 4:
        return float("nan")
    errs, b = [], 1
    while n // b >= min_blocks:
        m = n // b
        y = x[: m * b].reshape(m, b).mean(1)
        errs.append(float(y.std(ddof=1) / np.sqrt(m)))
        b *= 2
    return max(errs) if errs else float(x.std(ddof=1) / np.sqrt(n))


def _tau(x, c=5.0):
    """Integrated autocorrelation time in samples (Sokal's window), at least 1."""
    x = np.asarray(x, float)
    n = len(x)
    x = x - x.mean()
    if n < 4 or not (x * x).sum() > 0:
        return 1.0
    f = np.fft.rfft(x, 2 * n)
    ac = np.fft.irfft(f * np.conjugate(f))[:n]
    t = np.concatenate([[1.0], 1.0 + 2.0 * np.cumsum(ac[1:] / ac[0])])
    ok = np.nonzero(np.arange(n) >= c * t)[0]
    return float(max(t[int(ok[0])] if len(ok) else t[-1], 1.0))


def _cv(e_total, T, nsites, nb=10):
    e = np.asarray(e_total, float)
    n = len(e)
    if n < 4:
        return None, None
    kT = KB * T
    cv = float(e.var() / (kT * kT) / nsites)
    nb = min(nb, n // 2)
    L = n // nb
    e = e[: nb * L]
    jk = np.array([np.concatenate([e[: i * L], e[(i + 1) * L:]]).var() / (kT * kT) / nsites for i in range(nb)])
    err = float(np.sqrt((nb - 1) / nb * ((jk - jk.mean()) ** 2).sum()))
    return cv, err


def fit_mc(job: dict) -> dict:
    from ase.io import read, write
    from icet import ClusterExpansion, StructureContainer
    from trainstation import CrossValidationEstimator

    prim, allowed = _prim_and_symbols(job)
    out_dir = Path(job["out_dir"])
    cs = _cluster_space(prim, allowed, job.get("cutoffs", [6.0, 4.5]))
    _log(f"[CE] cluster space: {len(cs)} parameters, cutoffs {job.get('cutoffs')}")
    train = read(job["training"], index=":")
    species = sorted({s for al in allowed for s in al})
    ref, has_ref = _reference(train, species)
    sc = StructureContainer(cs)
    used, skipped = [], 0
    for a in train:
        e = a.info.get("ce_energy_per_site")
        if e is None or not np.isfinite(float(e)):
            skipped += 1
            continue
        sy = a.get_chemical_symbols()
        e_mix = float(e) - sum(ref[s] * sy.count(s) / len(sy) for s in species)
        try:
            sc.add_structure(a, properties={"energy": e_mix}, sanity_check=True)
            used.append(a)
        except Exception:
            skipped += 1
    if len(used) < 5:
        raise ValueError(f"only {len(used)} usable training structures; at least 5 are needed")
    A, y = sc.get_fit_data(key="energy")
    method = str(job.get("fit_method", "ardr"))
    opt = CrossValidationEstimator((A, y), fit_method=method, validation_method="k-fold",
                                   n_splits=int(min(10, max(2, len(y) // 3))), seed=int(job.get("seed", 0)))
    opt.validate()
    opt.train()
    ce = ClusterExpansion(cs, opt.parameters, metadata=opt.summary)
    ce_path = out_dir / "model.ce"
    ce.write(str(ce_path))
    pred = A @ opt.parameters
    orbits = []
    params = np.asarray(opt.parameters, float)
    try:
        df = ce.to_dataframe()
        for k in range(len(df)):
            row = df.iloc[k]
            orbits.append({"order": int(row["order"]), "radius_a": round(float(row["radius"]), 4),
                           "multiplicity": int(row["multiplicity"]), "eci_mev": round(float(row["eci"]) * 1000.0, 4)})
    except Exception:
        orbits = [{"order": None, "radius_a": None, "multiplicity": None, "eci_mev": round(float(p) * 1000.0, 4)} for p in params]
    fit = {"n_parameters": int(len(params)), "n_nonzero": int(np.count_nonzero(np.abs(params) > 1e-12)), "n_train": int(len(y)),
           "n_skipped": int(skipped), "method": method,
           "rmse_cv_mev": round(float(opt.rmse_validation) * 1000.0, 4), "rmse_train_mev": round(float(opt.rmse_train) * 1000.0, 4),
           "y_mlip_ev": np.round(y, 6).tolist(), "y_ce_ev": np.round(pred, 6).tolist(),
           "concentration": [], "orbits": orbits, "model_file": str(ce_path),
           "reference_ev_site": {k: round(v, 6) for k, v in ref.items()}, "mixing_energy": bool(has_ref)}
    for a in used:
        sy = a.get_chemical_symbols()
        fit["concentration"].append({s: round(sy.count(s) / len(sy), 4) for s in sorted(set(sum(allowed, [])))})
    _log(f"[CE] fit ({method}): {fit['n_nonzero']}/{fit['n_parameters']} parameters, CV RMSE {fit['rmse_cv_mev']:.2f} meV/site, "
         f"train {fit['rmse_train_mev']:.2f}")
    res = {"fit": fit}
    mc = job.get("mc") or {}
    if mc.get("enabled", True):
        res["mc"] = _run_mc(ce, cs, prim, allowed, dict(mc, cutoffs=job.get("cutoffs", [6.0, 4.5])), out_dir, int(job.get("seed", 0)))
    return res


def _run_mc(ce, cs, prim, allowed, mc, out_dir, seed):
    from ase.io import write
    from mchammer.calculators import ClusterExpansionCalculator
    from mchammer.ensembles import CanonicalEnsemble, SemiGrandCanonicalEnsemble
    from mchammer.observers import ShortRangeOrderObserver

    rep = [int(x) for x in (mc.get("supercell") or [4, 4, 4])]
    # The supercell must be wider than twice the longest cutoff in every periodic direction, otherwise a cluster
    # meets its own periodic image (icet warns: "self-interacts") and the energies are wrong. Enlarge when needed.
    cmax = max([float(c) for c in (mc.get("cutoffs") or [0.0])] or [0.0])
    enlarged = False
    if cmax > 0:
        inv = np.linalg.inv(prim.cell.array)
        heights = 1.0 / np.linalg.norm(inv, axis=0)       # distance between opposite faces of the primitive cell
        for ax in range(3):
            if prim.pbc[ax]:
                need = int(np.ceil((2.0 * cmax + 1e-6) / heights[ax]))
                if rep[ax] < need:
                    rep[ax] = need
                    enlarged = True
    if enlarged:
        _log(f"[CE-MC] supercell enlarged to {rep} so that it is wider than twice the cutoff ({cmax:g} A)")
    sup = prim.repeat(tuple(rep))
    allowed_rep = [allowed[i % len(prim)] for i in range(len(sup))]
    rng = np.random.default_rng(seed)
    mode = str(mc.get("mode", "canonical"))
    conc = {str(k): float(v) for k, v in (mc.get("concentration") or {}).items()}
    if mode == "canonical":
        if not conc:
            raise ValueError("canonical Monte Carlo needs a composition (for example Au: 0.25)")
        sup = _random_decoration(sup, allowed_rep, rng, conc)
    else:
        sup = _random_decoration(sup, allowed_rep, rng, conc or None) if conc else sup
    active = [i for i, al in enumerate(allowed_rep) if len(al) > 1]
    n_sites = len(sup)
    n_active = len(active)
    calc = ClusterExpansionCalculator(sup, ce)
    temps = [float(t) for t in mc.get("temperatures", [1000, 600, 300])]
    sweeps = int(mc.get("sweeps", 200))
    dmu = {str(k): float(v) for k, v in (mc.get("dmu") or {}).items()}
    species = sorted({s for al in allowed for s in al if len(al) > 1})
    sro_radius = float(mc.get("sro_radius", 0.0))
    if sro_radius <= 0:
        from ase.neighborlist import neighbor_list

        d = neighbor_list("d", sup, 8.0)
        sro_radius = float(np.min(d)) * 1.05 if len(d) else 3.0
    rows = []
    frames = []
    t0 = time.time()
    for k, T in enumerate(temps):
        kw = dict(structure=sup, calculator=calc, temperature=T, random_seed=seed + 17 * k, dc_filename=None,
                  ensemble_data_write_interval=max(1, n_active))
        if mode == "canonical":
            ens = CanonicalEnsemble(**kw)
        else:
            mus = {s: dmu.get(s, 0.0) for s in species}
            ens = SemiGrandCanonicalEnsemble(chemical_potentials=mus, **kw)
        obs = None
        if len(species) >= 2:
            try:
                obs = ShortRangeOrderObserver(cs, sup, radius=sro_radius, interval=max(1, n_active))
                ens.attach_observer(obs)
            except Exception:
                obs = None
        ens.run(sweeps * max(1, n_active))
        dc = ens.data_container
        E = np.asarray(dc.get("potential"), float)        # total, eV
        half = len(E) // 2
        Ep = E[half:]
        row = {"temperature_k": T, "mean_energy_ev_site": round(float(Ep.mean()) / n_sites, 7),
               "energy_error_ev_site": round(_block_error(Ep) / n_sites, 7)}
        # at fixed chemical potentials the fluctuating quantity is E - sum mu N, not E (they agree only for all mu = 0)
        H = Ep.copy()
        if mode != "canonical":
            for s_, mu_ in mus.items():
                if mu_:
                    H = H - mu_ * np.asarray(dc.get(f"{s_}_count"), float)[half:]
        cv, cve = _cv(H, T, n_sites)
        tau = _tau(Ep)
        row["tau_sweeps"] = round(tau, 2)
        row["tau_reliable"] = bool(len(Ep) >= 50 * tau or Ep.std() <= 1e-12 * max(1.0, abs(Ep.mean())))
        row["cv_kb_site"] = round(cv, 4) if cv is not None else None
        row["cv_error_kb_site"] = round(cve, 4) if cve is not None else None
        try:
            acc = dc.get("acceptance_ratio")
            row["acceptance"] = round(float(np.mean(acc[half:])), 4)
        except Exception:
            row["acceptance"] = None
        conc_out = {}
        for s in species:
            try:
                cnt = np.asarray(dc.get(f"{s}_count"), float)[half:]
                conc_out[s] = round(float(cnt.mean()) / n_active, 5)
            except Exception:
                pass
        row["concentration"] = conc_out
        sro = {}
        for key in dc.observables:
            if key.startswith("sro_") and key.endswith("_1"):
                try:
                    v = np.asarray(dc.get(key), float)[half:]
                    if np.isfinite(v).any():
                        sro[key[4:-2]] = round(float(np.nanmean(v)), 4)
                except Exception:
                    pass
        row["sro_first_shell"] = sro
        sup = ens.structure
        calc = ClusterExpansionCalculator(sup, ce)
        f = sup.copy()
        f.info["temperature_k"] = T
        frames.append(f)
        rows.append(row)
        _log(f"[CE-MC] T={T:g} K: <E> {row['mean_energy_ev_site']:.5f} eV/site, Cv {row['cv_kb_site']} kB/site, SRO {sro}, conc {conc_out}")
    path = out_dir / "ce_mc_final_frames.extxyz"
    for i, f in enumerate(frames):
        write(str(path), f, append=i > 0)
    low = frames[-1].copy()
    del low[[a.index for a in low if a.symbol == "X"]]
    write(str(out_dir / "ce_mc_lowest_T.extxyz"), low)
    gs_e = float(ce.predict(frames[-1]))
    return {"mode": mode, "supercell": [int(x) for x in rep], "n_sites": n_sites, "n_active_sites": n_active, "temperatures_k": temps,
            "sweeps": sweeps, "dmu_ev": dmu, "enlarged": enlarged, "composition": conc, "rows": rows, "sro_radius_a": round(sro_radius, 3),
            "lowest_t_energy_ev_site": round(gs_e, 7), "frames_file": str(path),
            "lowest_t_file": str(out_dir / "ce_mc_lowest_T.extxyz"), "seconds": round(time.time() - t0, 1)}


def main(argv):
    if len(argv) != 4 or argv[1] not in ("prepare", "fit_mc"):
        print("usage: ce_icet.py prepare|fit_mc job.json out.json", file=sys.stderr)
        return 2
    job = _read_job(argv[2])
    try:
        res = prepare(job) if argv[1] == "prepare" else fit_mc(job)
        res["ok"] = True
    except Exception as exc:  # reported to the worker
        import traceback

        res = {"ok": False, "error": f"{type(exc).__name__}: {exc}", "traceback": traceback.format_exc()[-3000:]}
    Path(argv[3]).write_text(json.dumps(res, indent=1), encoding="utf-8")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):                                # a Windows console (cp1254) cannot show R̂ or ≈: "?" instead of a failed step
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(errors="replace") if _s.isatty() else _s.reconfigure(encoding="utf-8", errors="replace")     # a pipe or a log file: UTF-8, as the program reads it
    sys.exit(main(sys.argv))
