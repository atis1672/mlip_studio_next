"""Standalone worker run inside a model environment (mace / sevenn / orb / mattersim).

    python al_worker.py spec.json out.npz

It needs only ASE and NumPy plus the model package; it imports nothing from this program.
Tasks:
  predict    energies, forces and (where offered) stress of every member on every structure
  stability  short Langevin MD with the first member; reports whether the run stayed sane
  conservation  short NVE MD with the first member; reports the drift of the total energy
  mc        Metropolis sampling of atom positions with the first member (one chain per start structure)
"""
import importlib.util
import json
import sys
import traceback
from pathlib import Path

import numpy as np
from ase.io import read


def log(msg):
    print(msg, flush=True)


def demo_calculator(options):
    from ase.calculators.lj import LennardJones
    return LennardJones(epsilon=float(options["epsilon"]), sigma=float(options["sigma"]), rc=float(options.get("rc", 6.0)), smooth=True)


def load_mlip_worker(path):
    spec = importlib.util.spec_from_file_location("mlip_worker_for_al", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build_member_calculator(member, spec):
    family = member.get("family", "")
    device = spec.get("device", "cpu")
    dtype = spec.get("precision", "float64")
    if family == "Demo":
        return demo_calculator(member.get("options") or {})
    path = member.get("model_path")
    if path and family == "SevenNet":                   # a fine-tuned SevenNet checkpoint (.pth): SevenNetCalculator(model=path)
        mw = load_mlip_worker(spec["mlip_worker_path"])
        return mw.build_calculator({"model_family": "SevenNet", "model_variant": str(path), "model_options": {},
                                    "device": device, "precision": dtype})
    if path:
        from mace.calculators import MACECalculator
        return MACECalculator(model_paths=str(path), device=device, default_dtype=dtype)
    mw = load_mlip_worker(spec["mlip_worker_path"])
    return mw.build_calculator({"model_family": family, "model_variant": member.get("variant", ""),
                                "model_options": member.get("options") or {}, "device": device, "precision": dtype})


def task_predict(spec, out_path):
    frames = read(spec["structures"], index=":", format="extxyz")
    members = spec["members"]
    S, M = len(frames), len(members)
    natoms = np.array([len(a) for a in frames])
    total = int(natoms.sum())
    energies = np.full((M, S), np.nan)
    forces = np.full((M, total, 3), np.nan)
    stress = np.full((M, S, 6), np.nan)   # eV/A^3, Voigt; stays NaN for models without stress
    errors = {}
    offsets = np.concatenate([[0], np.cumsum(natoms)])
    for m, member in enumerate(members):
        label = member.get("label", f"member{m}")
        log(f"[INFO] loading {label}")
        try:
            calc = build_member_calculator(member, spec)
        except Exception as exc:
            traceback.print_exc()
            errors[label] = f"model could not be loaded: {exc}"
            continue
        for s, atoms in enumerate(frames):
            a = atoms.copy()
            a.calc = calc
            try:
                energies[m, s] = a.get_potential_energy()
                forces[m, offsets[s]:offsets[s + 1]] = a.get_forces()
            except Exception as exc:
                errors[f"{label}:{s}"] = str(exc)
            try:
                stress[m, s] = a.get_stress()
            except Exception:
                pass  # not every model offers stress; the metric is then left out
            if (s + 1) % 5 == 0 or s + 1 == S:
                log(f"[PROGRESS] {label} {s + 1}/{S}")
    np.savez(out_path, energies=energies, forces=forces, stress=stress, natoms=natoms)
    Path(str(out_path) + ".errors.json").write_text(json.dumps(errors), encoding="utf-8")
    log("[DONE] predict")


def task_stability(spec, out_path):
    from ase import units
    from ase.md.langevin import Langevin
    from ase.md.velocitydistribution import MaxwellBoltzmannDistribution
    from ase.neighborlist import neighbor_list

    frames = read(spec["structures"], index=":", format="extxyz")
    member = spec["members"][0]
    calc = build_member_calculator(member, spec)
    steps = int(spec.get("steps", 200))
    temp = float(spec.get("temperature_k", 300.0))
    results = []
    for k, atoms in enumerate(frames):
        a = atoms.copy()
        a.calc = calc
        d0 = neighbor_list("d", a, 3.0)
        dmin0 = float(d0.min()) if len(d0) else 1.0
        MaxwellBoltzmannDistribution(a, temperature_K=temp, rng=np.random.default_rng(1))
        dyn = Langevin(a, 1.0 * units.fs, temperature_K=temp, friction=0.02, rng=np.random.default_rng(2))
        ok, why = True, ""
        try:
            dyn.run(steps)
            d = neighbor_list("d", a, 3.0)
            dmin = float(d.min()) if len(d) else dmin0
            t_end = float(a.get_temperature())
            if not np.isfinite(a.get_potential_energy()):
                ok, why = False, "energy became NaN"
            elif dmin < 0.5 * dmin0:
                ok, why = False, f"atoms collapsed (closest pair {dmin:.2f} A, started {dmin0:.2f} A)"
            elif t_end > 4.0 * max(temp, 50.0):
                ok, why = False, f"temperature ran away ({t_end:.0f} K)"
        except Exception as exc:
            ok, why = False, f"MD failed: {exc}"
        results.append({"index": k, "ok": ok, "reason": why})
        log(f"[PROGRESS] stability {k + 1}/{len(frames)}")
    Path(out_path).write_text(json.dumps({"results": results}), encoding="utf-8")
    log("[DONE] stability")


def task_conservation(spec, out_path):
    from ase import units
    from ase.md.velocitydistribution import MaxwellBoltzmannDistribution
    from ase.md.verlet import VelocityVerlet

    frames = read(spec["structures"], index=":", format="extxyz")
    member = spec["members"][0]
    calc = build_member_calculator(member, spec)
    steps = int(spec.get("steps", 200))
    dt_fs = float(spec.get("dt_fs", 0.5))
    temp = float(spec.get("temperature_k", 300.0))
    results = []
    for k, atoms in enumerate(frames):
        a = atoms.copy()
        a.calc = calc
        try:
            MaxwellBoltzmannDistribution(a, temperature_K=temp, rng=np.random.default_rng(1))
            dyn = VelocityVerlet(a, dt_fs * units.fs)
            n = len(a)
            etot = [(a.get_potential_energy() + a.get_kinetic_energy()) / n]
            dyn.attach(lambda: etot.append((a.get_potential_energy() + a.get_kinetic_energy()) / n), interval=1)
            dyn.run(steps)
            t_ps = np.arange(len(etot)) * dt_fs / 1000.0
            e = np.asarray(etot, dtype=float)
            if not np.all(np.isfinite(e)):
                raise ValueError("the total energy became NaN")
            slope = float(np.polyfit(t_ps, e, 1)[0])
            resid = e - np.polyval(np.polyfit(t_ps, e, 1), t_ps)
            results.append({"index": k, "steps": steps, "dt_fs": dt_fs, "drift_ev_atom_ps": slope, "fluct_ev_atom": float(np.std(resid))})
        except Exception as exc:
            results.append({"index": k, "error": f"MD failed: {exc}"})
        log(f"[PROGRESS] conservation {k + 1}/{len(frames)}")
    Path(out_path).write_text(json.dumps({"results": results}), encoding="utf-8")
    log("[DONE] conservation")


def task_mc(spec, out_path):
    """Metropolis Monte Carlo on atom positions, one chain per start structure, with the first member.

    A step moves one atom by a Gaussian displacement (width ``step`` A) or, with probability ``p_all``, all atoms by a
    smaller one (0.3 * its own width; both widths are tuned separately). Atoms fixed in the structure stay fixed. A step is accepted with min(1, exp(-dE/kT)). During equilibration the step width is tuned
    towards an acceptance of 30-50 percent (if ``adapt``); it is then frozen for the production phase, so the production
    chain is a proper Markov chain. The energy after every production step is returned (the program computes the
    autocorrelation time from it); snapshots are written every ``thin`` production steps to ``<out>.samples.extxyz``."""
    from ase import units
    from ase.io import write

    frames = read(spec["structures"], index=":", format="extxyz")
    member = spec["members"][0]
    calc = build_member_calculator(member, spec)
    kT = float(spec.get("temperature_k", 300.0)) * units.kB
    n_eq, n_prod = int(spec.get("n_equil", 500)), int(spec.get("n_prod", 2000))
    thin = max(1, int(spec.get("thin", 20)))
    step = float(spec.get("step", 0.05))
    p_all = float(spec.get("p_all", 0.1))
    adapt = bool(spec.get("adapt", True))
    seed = int(spec.get("seed", 0))
    chains, snaps = [], []
    for k, atoms in enumerate(frames):
        rng = np.random.default_rng(seed + k)
        a = atoms.copy()
        a.calc = calc
        res = {"index": k, "n_atoms": len(a)}
        try:
            e_cur = float(a.get_potential_energy())
            if not np.isfinite(e_cur):
                raise ValueError("the starting energy is not finite")
            st = {"atom": step, "all": step}
            blk = {"atom": [0, 0], "all": [0, 0]}
            fixed = sorted({int(i) for c in a.constraints if type(c).__name__ == "FixAtoms" for i in c.get_indices()})
            free = [i for i in range(len(a)) if i not in set(fixed)]
            if not free:
                raise ValueError("every atom is fixed")
            res["start_energy"] = e_cur
            energies, n_acc_prod, n_acc_eq = [], 0, 0
            for it in range(n_eq + n_prod):
                old = a.positions.copy()
                if rng.random() < p_all:
                    kind = "all"
                    dx = rng.normal(scale=0.3 * st["all"], size=old.shape)
                    dx[fixed] = 0.0
                    a.positions = old + dx
                else:
                    kind = "atom"
                    j = free[int(rng.integers(len(free)))]
                    pos = old.copy()
                    pos[j] += rng.normal(scale=st["atom"], size=3)
                    a.positions = pos
                try:
                    e_new = float(a.get_potential_energy())
                except Exception:
                    e_new = float("inf")
                d = e_new - e_cur
                accept = np.isfinite(e_new) and (d <= 0 or rng.random() < np.exp(-d / kT))
                if accept:
                    e_cur = e_new
                else:
                    a.positions = old       # the energy of the kept state (e_cur) is already known
                if it < n_eq:
                    n_acc_eq += int(accept)
                    b = blk[kind]
                    b[0] += int(accept)
                    b[1] += 1
                    if adapt and b[1] >= (50 if kind == "atom" else 20):
                        r, low = b[0] / b[1], (0.005 if kind == "atom" else 0.0005)
                        if r < 0.05:
                            st[kind] = max(st[kind] * 0.5, 0.0005)
                        elif r > 0.5:
                            st[kind] = min(st[kind] * 1.2, 0.5)
                        elif r < 0.3:
                            st[kind] = max(st[kind] * 0.8, low)
                        blk[kind] = [0, 0]
                else:
                    n_acc_prod += int(accept)
                    energies.append(e_cur)
                    if (it - n_eq + 1) % thin == 0:
                        s = a.copy()
                        s.calc = None
                        s.info["mc_chain"] = k
                        s.info["mc_step"] = it - n_eq + 1
                        s.info["mc_energy"] = e_cur
                        snaps.append(s)
                if (it + 1) % 100 == 0:
                    log(f"[PROGRESS] mc chain {k + 1}/{len(frames)} step {it + 1}/{n_eq + n_prod}")
            res.update({"step_final": st["atom"], "acceptance_equil": n_acc_eq / max(n_eq, 1), "acceptance_prod": n_acc_prod / max(n_prod, 1),
                        "energies": energies})
        except Exception as exc:
            res["error"] = f"Monte Carlo failed: {exc}"
        chains.append(res)
    if snaps:
        write(str(out_path) + ".samples.extxyz", snaps, format="extxyz")
    Path(out_path).write_text(json.dumps({"chains": chains}), encoding="utf-8")
    log("[DONE] mc")


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):                                # a Windows console (cp1254) cannot show R̂ or ≈: "?" instead of a failed step
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(errors="replace") if _s.isatty() else _s.reconfigure(encoding="utf-8", errors="replace")     # a pipe or a log file: UTF-8, as the program reads it
    try:
        spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        task = spec.get("task", "predict")
        if task == "predict":
            task_predict(spec, sys.argv[2])
        elif task == "stability":
            task_stability(spec, sys.argv[2])
        elif task == "conservation":
            task_conservation(spec, sys.argv[2])
        elif task == "mc":
            task_mc(spec, sys.argv[2])
        else:
            raise ValueError(f"unknown task {task}")
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        sys.exit(1)
