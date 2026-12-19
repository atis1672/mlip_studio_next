"""Backends: where the committee predictions and the fine-tuning actually run.

``ModelBackend`` starts ``al_worker.py`` inside the model environments the application
already knows (mace_env, sevenn_env, ...). Members of different families are grouped by
environment and run one after another. ``python_override`` is a test hook.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import shutil
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from active_learning.labeled import save_labeled
from active_learning.pool import save_pool

WORKER = Path(__file__).with_name("al_worker.py")
MLIP_WORKER = Path(__file__).resolve().parents[1] / "services" / "calculators" / "mlip_worker.py"


class Cancelled(Exception):
    pass


@dataclass
class Predictions:
    energies: np.ndarray                  # (members, structures)
    forces: list                          # per member: list of (atoms_i, 3) arrays
    labels: list
    errors: dict = field(default_factory=dict)
    stress: np.ndarray | None = None      # (members, structures, 6) Voigt, eV/A^3; NaN where a model gives none

    def forces_for(self, s: int) -> np.ndarray:
        return np.stack([f[s] for f in self.forces])  # (members, atoms, 3)

    def valid_members(self) -> list:
        return [m for m in range(len(self.labels)) if np.isfinite(self.energies[m]).any()]


def _env_key_for(member: dict) -> str:
    from core.models.model_registry import FAMILY_TO_ENV
    fam = member.get("family", "")
    if fam == "Demo":
        return "demo"
    if member.get("model_path"):
        return "sevenn" if fam == "SevenNet" else "mace"      # a fine-tuned SevenNet checkpoint runs in the SevenNet environment
    return FAMILY_TO_ENV.get(fam, "mace")


def utf8_env(base: dict | None = None) -> dict:
    """Environment for child Python processes that always print UTF-8.

    Without it a Windows console code page such as cp1254 makes tools like
    ``mace_run_train --help`` crash with UnicodeEncodeError when stdout is a pipe.
    """
    env = dict(os.environ if base is None else base)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def no_window() -> dict:
    """Keyword arguments that keep child console programs from opening a console window on Windows.

    The application starts with pythonw (no console), so every child ``python.exe`` of a model environment would
    otherwise open and close a console window of its own while it runs. Empty on other systems.
    """
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


def run_process(cmd, log=None, cancel: threading.Event | None = None, cwd=None, env=None) -> int:
    """Run a command, stream its output to ``log`` and honour ``cancel``."""
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace", cwd=cwd, env=utf8_env(env), **no_window())
    try:
        for line in proc.stdout:
            if log:
                log(line.rstrip("\n"))
            if cancel is not None and cancel.is_set():
                proc.terminate()
                raise Cancelled()
        return proc.wait()
    finally:
        if proc.poll() is None:
            proc.kill()


def run_worker_inprocess(spec_path, out, log=None) -> int:
    """Run al_worker in this process. Used by the packaged program: there ``sys.executable`` is the application itself, so
    starting it with a script would open a second window instead of running the worker. Only the Demo model uses this path;
    real model families always run in their own environment's Python."""
    import traceback
    try:
        mod_spec = importlib.util.spec_from_file_location("al_worker_inprocess", str(WORKER))
        mod = importlib.util.module_from_spec(mod_spec)
        mod_spec.loader.exec_module(mod)
        if log:
            mod.log = lambda msg: log(str(msg))
        spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
        task = spec.get("task", "predict")
        if task == "predict":
            mod.task_predict(spec, str(out))
        elif task == "stability":
            mod.task_stability(spec, str(out))
        elif task == "conservation":
            mod.task_conservation(spec, str(out))
        elif task == "mc":
            mod.task_mc(spec, str(out))
        else:
            raise ValueError(f"unknown task {task}")
        return 0
    except Exception:
        if log:
            log(traceback.format_exc())
        return 1


class ModelBackend:
    def __init__(self, python_override: str | None = None, device: str = "cpu", precision: str = "float64"):
        self.python_override = python_override
        self.device = device
        self.precision = precision

    def python_for(self, key: str) -> str:
        if self.python_override or key == "demo":
            return self.python_override or sys.executable
        from core.env_registry import resolve_env_python
        exe = resolve_env_python(key)
        if not Path(exe).exists():
            raise FileNotFoundError(f"The '{key}' environment is not installed (expected {exe}).")
        return str(exe)

    MODEL_PACKAGES = ("torch", "mace-torch", "e3nn", "ase", "numpy", "sevenn", "orb-models", "mattersim", "chgnet")

    def package_versions(self, members: list) -> dict:
        """Versions of the model packages in every environment the members use: {env key: {package: version}}.
        Best effort for the manifest: an environment that cannot be asked is left out, and the Demo model has none."""
        code = ("import json, importlib.metadata as m\nout = {}\nfor n in %r:\n    try:\n        out[n] = m.version(n)\n    except Exception:\n"
                "        pass\nprint('PKGVERSIONS ' + json.dumps(out))" % (self.MODEL_PACKAGES,))
        out: dict = {}
        for key in sorted({_env_key_for(m) for m in members}):
            if key == "demo":
                continue
            try:
                py = self.python_for(key)
                if getattr(sys, "frozen", False) and Path(py).resolve() == Path(sys.executable).resolve():
                    continue
                r = subprocess.run([py, "-c", code], capture_output=True, text=True, encoding="utf-8", errors="replace",
                                   timeout=60, env=utf8_env(), **no_window())
                for line in (r.stdout or "").splitlines():
                    if line.startswith("PKGVERSIONS "):
                        out[key] = json.loads(line[len("PKGVERSIONS "):])
            except Exception:
                continue
        return out

    def _run_group(self, key, members, frames, task, log, cancel, extra=None):
        tmp = Path(tempfile.mkdtemp(prefix="mlip_al_"))
        structs = tmp / "structures.extxyz"
        save_pool(frames, structs)
        spec = {"task": task, "structures": str(structs), "members": members, "device": self.device,
                "precision": self.precision, "mlip_worker_path": str(MLIP_WORKER)}
        spec.update(extra or {})
        (tmp / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
        worker = tmp / "al_worker.py"
        worker.write_text(WORKER.read_text(encoding="utf-8"), encoding="utf-8")
        out = tmp / ("out.npz" if task == "predict" else "out.json")
        try:
            py = self.python_for(key)
            if getattr(sys, "frozen", False) and Path(py).resolve() == Path(sys.executable).resolve():
                rc = run_worker_inprocess(tmp / "spec.json", out, log=log)     # the packaged exe cannot be its own worker
            else:
                rc = run_process([py, "-u", str(worker), str(tmp / "spec.json"), str(out)], log=log, cancel=cancel)
            if rc != 0 or not out.exists():
                raise RuntimeError(f"worker for '{key}' failed (exit code {rc}); see the log")
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)       # a failed or cancelled run leaves nothing behind
            raise
        return out

    @staticmethod
    def _discard(out) -> None:
        """Remove the work folder of a finished _run_group call (its result has been read)."""
        shutil.rmtree(Path(out).parent, ignore_errors=True)

    def predict(self, members: list, frames: list, log=None, cancel=None) -> Predictions:
        outs: list = []
        try:
            return self._predict(members, frames, log, cancel, outs)
        finally:
            for out in outs:            # work folders of finished groups; also after a later group failed
                self._discard(out)

    def _predict(self, members: list, frames: list, log, cancel, outs: list) -> Predictions:
        M, S = len(members), len(frames)
        energies = np.full((M, S), np.nan)
        forces: list = [[None] * S for _ in range(M)]
        errors: dict = {}
        stress = np.full((M, S, 6), np.nan)
        groups: dict = {}
        for m, mem in enumerate(members):
            groups.setdefault(_env_key_for(mem), []).append(m)
        natoms = [len(a) for a in frames]
        for key, idxs in groups.items():
            out = self._run_group(key, [members[i] for i in idxs], frames, "predict", log, cancel)
            outs.append(out)
            data = np.load(out)
            offs = np.concatenate([[0], np.cumsum(natoms)])
            for local, m in enumerate(idxs):
                energies[m] = data["energies"][local]
                if "stress" in data.files:
                    stress[m] = data["stress"][local]
                for s in range(S):
                    forces[m][s] = data["forces"][local, offs[s]:offs[s + 1]]
            data.close()                    # release the file so the work folder can be removed on Windows
            try:
                errors.update(json.loads(Path(str(out) + ".errors.json").read_text(encoding="utf-8")))
            except Exception:
                pass
        labels = [mem.get("label", f"member{i}") for i, mem in enumerate(members)]
        return Predictions(energies=energies, forces=forces, labels=labels, errors=errors, stress=stress)

    def stability(self, member: dict, frames: list, steps: int = 200, temperature_k: float = 300.0, log=None, cancel=None) -> list:
        out = self._run_group(_env_key_for(member), [member], frames, "stability", log, cancel,
                              extra={"steps": steps, "temperature_k": temperature_k})
        try:
            return json.loads(Path(out).read_text(encoding="utf-8"))["results"]
        finally:
            self._discard(out)

    def conservation(self, member: dict, frames: list, steps: int = 200, dt_fs: float = 0.5, temperature_k: float = 300.0,
                     log=None, cancel=None) -> list:
        """Short NVE runs with one model; one result per structure (see ``task_conservation`` in al_worker.py)."""
        out = self._run_group(_env_key_for(member), [member], frames, "conservation", log, cancel,
                              extra={"steps": steps, "dt_fs": dt_fs, "temperature_k": temperature_k})
        try:
            return json.loads(Path(out).read_text(encoding="utf-8"))["results"]
        finally:
            self._discard(out)

    def monte_carlo(self, member: dict, frames: list, temperature_k: float = 300.0, n_equil: int = 500, n_prod: int = 2000,
                    thin: int = 20, step: float = 0.05, p_all: float = 0.1, adapt: bool = True, seed: int = 0,
                    log=None, cancel=None) -> tuple:
        """Metropolis chains with one model, one per start structure (see ``task_mc`` in al_worker.py).
        Returns ``(chain results, snapshots)``; the snapshots are ASE Atoms with ``mc_chain``, ``mc_step``, ``mc_energy`` in info."""
        from ase.io import read as ase_read
        out = self._run_group(_env_key_for(member), [member], frames, "mc", log, cancel,
                              extra={"temperature_k": temperature_k, "n_equil": n_equil, "n_prod": n_prod, "thin": thin,
                                     "step": step, "p_all": p_all, "adapt": adapt, "seed": seed})
        try:
            chains = json.loads(Path(out).read_text(encoding="utf-8"))["chains"]
            sf = Path(str(out) + ".samples.extxyz")
            snaps = list(ase_read(str(sf), index=":", format="extxyz")) if sf.exists() else []
            return chains, snaps
        finally:
            self._discard(out)
