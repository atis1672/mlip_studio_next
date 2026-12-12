"""Backends: where the committee predictions and the fine-tuning actually run.

``ModelBackend`` starts ``al_worker.py`` inside the model environments the application
already knows (mace_env, sevenn_env, ...). Members of different families are grouped by
environment and run one after another. ``python_override`` is a test hook.
"""
from __future__ import annotations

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
        return "mace"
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


def run_process(cmd, log=None, cancel: threading.Event | None = None, cwd=None, env=None) -> int:
    """Run a command, stream its output to ``log`` and honour ``cancel``."""
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace", cwd=cwd, env=utf8_env(env))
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
            rc = run_process([self.python_for(key), "-u", str(worker), str(tmp / "spec.json"), str(out)], log=log, cancel=cancel)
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
