from __future__ import annotations

import json
import os
import queue
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Any

from core.env_registry import KNOWN_ENVS


_WORKER_SCRIPT = r'''
import json
import sys
import tempfile
import traceback
from pathlib import Path
import numpy as np
from ase import units
from ase.io import read, write
from ase.optimize import BFGS, LBFGS, FIRE

try:
    from ase.filters import FrechetCellFilter as CellFilter
except ImportError:
    from ase.constraints import ExpCellFilter as CellFilter


def build_calculator(spec):
    family = spec.get("model_family", "MACE_MP")
    variant = spec.get("model_variant", "medium-0b2")
    device = spec.get("device", "cpu")
    dtype = spec.get("precision", "float64")
    d3 = spec.get("d3_dispersion", "none")

    if family in ("MACE_MP", "MACE_OFF23", "MACE_POLAR"):
        from mace.calculators import mace_mp, mace_off, mace_polar
        if family == "MACE_OFF23":
            return mace_off(model=variant or "medium", device=device, default_dtype=dtype)
        if family == "MACE_POLAR":
            return mace_polar(model=variant or "polar-1-m", device=device, default_dtype=dtype)
        disp = d3 in ("bj", "zero")
        kwargs = dict(model=variant or "medium", device=device, default_dtype=dtype)
        if disp:
            try:
                import torch_dftd  # noqa: F401
                kwargs.update(dispersion=True, damping=d3, dispersion_xc="pbe")
            except ImportError:
                print("[WARN] torch-dftd not installed; running without D3.", flush=True)
        return mace_mp(**kwargs)

    if family == "SevenNet":
        from sevenn.sevennet_calculator import SevenNetCalculator
        model_arg = variant if variant and variant != "default" else "7net-0"
        return SevenNetCalculator(model=model_arg, device=device)

    if family == "ORB_v2":
        from orb_models.forcefield import pretrained
        from orb_models.forcefield.calculator import ORBCalculator
        orbff = pretrained.orb_v2(device=device)
        return ORBCalculator(orbff, device=device)

    if family == "MatterSim":
        from mattersim.forcefield import MatterSimCalculator
        return MatterSimCalculator(device=device)

    raise ValueError(f"Unsupported model family: {family}")


def get_spacegroup_name(atoms):
    if atoms.cell.volume <= 0:
        return "Non-periodic"
    try:
        import spglib
        cell = (atoms.cell.array, atoms.get_scaled_positions(), atoms.get_atomic_numbers())
        return spglib.get_spacegroup(cell, symprec=1e-3) or "-"
    except Exception:
        return "-"


def run_job(spec_path: str, out_path: str) -> None:
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    struct_path = spec["structure_path"]
    workflow = spec.get("workflow", "Optimization")
    params = spec.get("params", {})
    out_dir = Path(spec.get("output_dir", Path(struct_path).parent))
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(struct_path).stem

    print(f"[INFO] Reading structure: {struct_path}", flush=True)
    atoms = read(struct_path)
    print(f"[INFO] Formula: {atoms.get_chemical_formula()} ({len(atoms)} atoms)", flush=True)
    print(f"[INFO] Loading model {spec.get('model_family')} / {spec.get('model_variant')} on {spec.get('device')} ({spec.get('precision')})...", flush=True)

    calc = build_calculator(spec)
    atoms.calc = calc
    print("[INFO] Calculator ready.", flush=True)

    result = {
        "workflow": workflow,
        "structure": stem,
        "formula": atoms.get_chemical_formula(),
        "num_atoms": len(atoms),
        "model_family": spec.get("model_family"),
        "model_variant": spec.get("model_variant"),
        "device": spec.get("device"),
    }

    if workflow == "Optimization":
        alg_name = str(params.get("Algorithm", "BFGS")).strip()
        fmax = float(params.get("fmax (eV/A)", params.get("fmax (eV/Å)", 0.01)))
        max_steps = int(float(params.get("Max Steps", 200)))
        relax_cell = str(params.get("Cell Relax", "True")).strip().lower() in ("true", "1", "yes", "evet")
        do_vib = str(params.get("Vibrations/ZPE", "False")).strip().lower() in ("true", "1", "yes", "evet")

        e0 = float(atoms.get_potential_energy())
        v0 = float(atoms.get_volume()) if atoms.cell.volume > 0 else 0.0
        target = CellFilter(atoms) if (relax_cell and atoms.cell.volume > 0) else atoms
        opt_cls = {"BFGS": BFGS, "LBFGS": LBFGS, "FIRE": FIRE}.get(alg_name, BFGS)
        opt = opt_cls(target, logfile="-")
        opt_steps = []

        def _append_opt_snapshot(step_idx: int) -> None:
            f_now = float(np.abs(atoms.get_forces()).max())
            e_now = float(atoms.get_potential_energy())
            v_now = float(atoms.get_volume()) if atoms.cell.volume > 0 else 0.0
            opt_steps.append({
                "step": int(step_idx),
                "energy_ev": round(e_now, 6),
                "fmax_ev_a": round(f_now, 6),
                "volume_a3": round(v_now, 4),
                "positions": atoms.get_positions().round(6).tolist(),
                "cell": atoms.get_cell().round(6).tolist(),
            })

        _append_opt_snapshot(0)

        def _record_opt_step():
            _append_opt_snapshot(int(opt.nsteps))
        opt.attach(_record_opt_step, interval=1)
        print(f"[INFO] Running {alg_name} optimization (fmax={fmax}, max_steps={max_steps}, cell_relax={relax_cell})...", flush=True)
        opt.run(fmax=fmax, steps=max_steps)
        if not opt_steps:
            _record_opt_step()

        e1 = float(atoms.get_potential_energy())
        f1 = float(np.abs(atoms.get_forces()).max())
        v1 = float(atoms.get_volume()) if atoms.cell.volume > 0 else 0.0
        opt_file = out_dir / f"{stem}_opt.cif"
        write(str(opt_file), atoms)

        result.update({
            "initial_energy_ev": round(e0, 6),
            "final_energy_ev": round(e1, 6),
            "delta_e_ev": round(e1 - e0, 6),
            "fmax_ev_a": round(f1, 6),
            "steps": int(opt.nsteps),
            "volume_a3": round(v1, 4),
            "delta_vol_pct": round(((v1 - v0) / v0) * 100.0, 3) if v0 > 0 else 0.0,
            "space_group": get_spacegroup_name(atoms),
            "output_file": str(opt_file),
            "opt_steps": opt_steps,
        })

        if do_vib:
            from ase.vibrations import Vibrations
            print("[INFO] Running harmonic Vibrations / ZPE analysis...", flush=True)
            with tempfile.TemporaryDirectory() as tmpd:
                vib = Vibrations(atoms, name=str(Path(tmpd) / "vib"), delta=0.01)
                vib.run()
                freqs = vib.get_frequencies()
                zpe = float(vib.get_zero_point_energy())
                vib.clean()
            imag_cnt = sum(1 for f in freqs if np.imag(f) >= 1e-3)
            result["zpe_ev"] = round(zpe, 6)
            result["imag_modes"] = int(imag_cnt)

    elif workflow == "EOS":
        from ase.eos import EquationOfState
        strain_raw = str(params.get("Strain Range", "0.03")).replace("±", "").replace("%", "").strip()
        try:
            strain_pct = float(strain_raw.split()[0].replace("(", ""))
            strain_amp = strain_pct / 100.0 if strain_pct > 0.5 else strain_pct
        except Exception:
            strain_amp = 0.04
        n_pts = max(5, int(float(params.get("Points", 7))))
        relax_ions = str(params.get("Relax Ions/Cell", "True")).strip().lower() in ("true", "1", "yes", "evet")
        fmax = float(params.get("fmax (eV/A)", params.get("fmax (eV/Å)", 0.02)))

        if atoms.cell.volume <= 0:
            raise ValueError("EOS requires a periodic unit cell.")

        # Quick pre-relax of reference cell if requested
        if relax_ions:
            print("[INFO] Pre-relaxing equilibrium cell before EOS scan...", flush=True)
            BFGS(CellFilter(atoms), logfile=None).run(fmax=fmax, steps=80)

        base_cell = atoms.get_cell().copy()
        scales = np.linspace(1.0 - strain_amp, 1.0 + strain_amp, n_pts)
        volumes, energies = [], []
        print(f"[INFO] Scanning {n_pts} volume points (linear strain +/-{strain_amp*100:.1f}%)...", flush=True)
        for i, s in enumerate(scales):
            at_i = atoms.copy()
            at_i.set_cell(base_cell * s, scale_atoms=True)
            at_i.calc = calc
            if relax_ions:
                BFGS(at_i, logfile=None).run(fmax=fmax, steps=60)
            vol_i = float(at_i.get_volume())
            e_i = float(at_i.get_potential_energy())
            volumes.append(round(vol_i, 4))
            energies.append(round(e_i, 6))
            print(f"[EOS {i+1}/{n_pts}] V = {vol_i:.3f} A^3 | E = {e_i:.6f} eV", flush=True)

        eos = EquationOfState(volumes, energies, eos="birchmurnaghan")
        v0, e0, B = eos.fit()
        b0_gpa = float(B / units.kJ * 1.0e24)
        result.update({
            "v0_a3": round(float(v0), 4),
            "e0_ev": round(float(e0), 6),
            "bulk_modulus_gpa": round(b0_gpa, 2),
            "volumes": volumes,
            "energies": energies,
        })

    elif workflow in ("MD", "MSD"):
        from ase.md.velocitydistribution import MaxwellBoltzmannDistribution
        from ase.md.langevin import Langevin
        from ase.md.nvtberendsen import NVTBerendsen
        from ase.md.verlet import VelocityVerlet

        thermostat = str(params.get("Thermostat", "Langevin")).strip()
        temp_k = float(params.get("Temp (K)", 300))
        steps = max(10, int(float(params.get("Steps", 200))))
        dt_fs = float(params.get("dt (fs)", 1.0))
        sc_raw = str(params.get("Supercell", "1")).strip().lower().split("x")[0]
        sc = max(1, int(float(sc_raw)))

        md_atoms = atoms.repeat((sc, sc, sc)) if (atoms.cell.volume > 0 and sc > 1) else atoms.copy()
        md_atoms.calc = calc
        MaxwellBoltzmannDistribution(md_atoms, temperature_K=temp_k)
        pos0 = md_atoms.get_positions().copy()

        if thermostat == "NVT-Berendsen":
            dyn = NVTBerendsen(md_atoms, timestep=dt_fs * units.fs, temperature_K=temp_k, taut=100.0 * units.fs)
        elif thermostat == "NVE-VelocityVerlet":
            dyn = VelocityVerlet(md_atoms, timestep=dt_fs * units.fs)
        else:
            dyn = Langevin(md_atoms, timestep=dt_fs * units.fs, temperature_K=temp_k, friction=0.01 / units.fs)

        traj_file = out_dir / f"{stem}_{workflow.lower()}.xyz"
        if traj_file.exists():
            traj_file.unlink()

        times, temps, epots, msds = [], [], [], []
        stride = max(1, steps // 40)
        print(f"[INFO] Starting {workflow} ({thermostat}, T={temp_k} K, steps={steps}, dt={dt_fs} fs, atoms={len(md_atoms)})...", flush=True)

        def _cb():
            nstep = dyn.nsteps
            if nstep % stride == 0 or nstep == steps:
                t_now = float(md_atoms.get_temperature())
                ep_now = float(md_atoms.get_potential_energy()) / len(md_atoms)
                disp = md_atoms.get_positions() - pos0
                msd_now = float(np.mean(np.sum(disp ** 2, axis=1)))
                times.append(round(nstep * dt_fs, 2))
                temps.append(round(t_now, 2))
                epots.append(round(ep_now, 6))
                msds.append(round(msd_now, 5))
                write(str(traj_file), md_atoms, append=True)
                print(f"[{workflow} {nstep}/{steps}] T={t_now:.1f} K | Epot={ep_now:.5f} eV/atom | MSD={msd_now:.4f} A^2", flush=True)

        dyn.attach(_cb, interval=1)
        dyn.run(steps)

        half_t = temps[len(temps) // 2:] or temps
        half_e = epots[len(epots) // 2:] or epots
        drift = float(np.std(half_e)) if len(half_e) > 1 else 0.0
        final_msd = msds[-1] if msds else 0.0
        total_time_s = (steps * dt_fs) * 1e-15
        diff_cm2_s = ((final_msd * 1e-16) / (6.0 * total_time_s)) if total_time_s > 0 else 0.0

        result.update({
            "avg_temp_k": round(float(np.mean(half_t)), 2),
            "energy_drift_ev_per_atom": round(drift, 6),
            "final_msd_a2": round(final_msd, 4),
            "diffusion_coeff_cm2_s": float(f"{diff_cm2_s:.3e}"),
            "times": times,
            "temps": temps,
            "epots": epots,
            "msds": msds,
            "output_file": str(traj_file),
        })

    elif workflow == "RDF":
        from ase.geometry.rdf import get_rdf
        rmax = float(params.get("rmax (A)", 6.5))
        nbins = max(30, int(float(params.get("nbins", 120))))
        if atoms.cell.volume <= 0:
            raise ValueError("RDF requires a periodic unit cell or bounding box.")
        sc_atoms = atoms.repeat((2, 2, 2)) if min(atoms.cell.lengths()) < 2.0 * rmax else atoms
        if min(sc_atoms.cell.lengths()) < 2.0 * rmax:
            sc_atoms = sc_atoms.repeat((2, 2, 2))
        print(f"[INFO] Computing RDF (rmax={rmax} A, nbins={nbins}, atoms={len(sc_atoms)})...", flush=True)
        rdf_vals, r_vals = get_rdf(sc_atoms, rmax=rmax, nbins=nbins)
        rdf_arr = np.asarray(rdf_vals, dtype=float)
        r_arr = np.asarray(r_vals, dtype=float)
        peak_idx = int(np.argmax(rdf_arr)) if len(rdf_arr) else 0
        peak_r = float(r_arr[peak_idx]) if len(r_arr) else 0.0
        peak_h = float(rdf_arr[peak_idx]) if len(rdf_arr) else 0.0
        rho = len(sc_atoms) / float(sc_atoms.get_volume())
        dr = float(r_arr[1] - r_arr[0]) if len(r_arr) > 1 else rmax / nbins
        mask = r_arr <= (peak_r + 0.45)
        coord_num = float(np.sum(4.0 * np.pi * (r_arr[mask] ** 2) * rdf_arr[mask] * rho * dr))
        result.update({
            "rmax_a": round(rmax, 3),
            "peak_position_a": round(peak_r, 3),
            "peak_height": round(peak_h, 3),
            "coordination_number": round(coord_num, 2),
            "r_vals": [round(float(x), 4) for x in r_arr],
            "g_vals": [round(float(y), 4) for y in rdf_arr],
        })

    Path(out_path).write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"[DONE] Saved result JSON -> {out_path}", flush=True)


if __name__ == "__main__":
    try:
        run_job(sys.argv[1], sys.argv[2])
    except Exception:
        traceback.print_exc()
        sys.exit(1)
'''


class SimulationJobRunner:
    """Runs MLIP workflows asynchronously inside isolated model environments."""

    FAMILY_TO_ENV = {
        "MACE_MP": "mace",
        "MACE_OFF23": "mace",
        "MACE_POLAR": "mace",
        "SevenNet": "sevenn",
        "ORB_v2": "orb",
        "MatterSim": "mattersim",
    }

    def __init__(self) -> None:
        self._proc: subprocess.Popen | None = None
        self._stop_requested = False
        self.msg_queue: queue.Queue[tuple[str, Any]] = queue.Queue()

    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def resolve_python(self, model_family: str) -> Path:
        env_key = self.FAMILY_TO_ENV.get(model_family, "mace")
        exe = KNOWN_ENVS.get(env_key, KNOWN_ENVS["mace"])
        return exe if exe.exists() else KNOWN_ENVS["mace"]

    def start(self, job_spec: dict[str, Any]) -> None:
        if self.is_running():
            raise RuntimeError("A simulation job is already running.")
        self._stop_requested = False

        tmp_dir = Path(tempfile.mkdtemp(prefix="mlip_job_"))
        worker_py = tmp_dir / "worker_run.py"
        spec_json = tmp_dir / "job_spec.json"
        out_json = tmp_dir / "job_result.json"

        worker_py.write_text(_WORKER_SCRIPT, encoding="utf-8")
        spec_json.write_text(json.dumps(job_spec, indent=2), encoding="utf-8")

        py_exe = self.resolve_python(str(job_spec.get("model_family", "MACE_MP")))
        job_id = str(job_spec.get("job_id", "JOB_001"))

        def _thread_target() -> None:
            try:
                env = os.environ.copy()
                env["PYTHONIOENCODING"] = "utf-8"
                self.msg_queue.put(("log", f"[{job_id}] Launching {py_exe.name} ({job_spec.get('model_family')})...\n"))
                self._proc = subprocess.Popen(
                    [str(py_exe), "-u", str(worker_py), str(spec_json), str(out_json)],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    env=env,
                )
                assert self._proc.stdout is not None
                for line in self._proc.stdout:
                    self.msg_queue.put(("log", line))
                rc = self._proc.wait()
                if self._stop_requested:
                    self.msg_queue.put(("stopped", {"job_id": job_id}))
                elif rc == 0 and out_json.exists():
                    data = json.loads(out_json.read_text(encoding="utf-8"))
                    data["job_id"] = job_id
                    self.msg_queue.put(("finished", data))
                else:
                    self.msg_queue.put(("failed", {"job_id": job_id, "returncode": rc}))
            except Exception as exc:
                self.msg_queue.put(("failed", {"job_id": job_id, "error": str(exc)}))
            finally:
                self._proc = None

        threading.Thread(target=_thread_target, daemon=True).start()

    def stop(self) -> bool:
        self._stop_requested = True
        if self._proc is not None and self._proc.poll() is None:
            try:
                self._proc.terminate()
                return True
            except Exception:
                return False
        return False
