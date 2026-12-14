"""Standalone worker run inside a model environment (mace / sevenn / orb / mattersim).

    python al_worker.py spec.json out.npz

It needs only ASE and NumPy plus the model package; it imports nothing from this program.
Tasks:
  predict    energies, forces and (where offered) stress of every member on every structure
  stability  short Langevin MD with the first member; reports whether the run stayed sane
  conservation  short NVE MD with the first member; reports the drift of the total energy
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


if __name__ == "__main__":
    try:
        spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        task = spec.get("task", "predict")
        if task == "predict":
            task_predict(spec, sys.argv[2])
        elif task == "stability":
            task_stability(spec, sys.argv[2])
        elif task == "conservation":
            task_conservation(spec, sys.argv[2])
        else:
            raise ValueError(f"unknown task {task}")
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        sys.exit(1)
