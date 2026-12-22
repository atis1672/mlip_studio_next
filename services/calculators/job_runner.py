from __future__ import annotations

import json
import os
import queue
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Any

from core.env_registry import resolve_env_python
from core.models.model_registry import CUSTOM_TYPES, FAMILY_TO_ENV as REGISTRY_FAMILY_TO_ENV


# The worker is a standalone script (services/calculators/mlip_worker.py). It is
# copied to a temporary folder and run with the model environment's Python, so
# it must not import anything from this program.
WORKER_PATH = Path(__file__).with_name("mlip_worker.py")
_WORKER_SCRIPT = WORKER_PATH.read_text(encoding="utf-8")


class SimulationJobRunner:
    """Runs MLIP workflows asynchronously inside isolated model environments."""

    FAMILY_TO_ENV = dict(REGISTRY_FAMILY_TO_ENV)

    def __init__(self) -> None:
        self._proc: subprocess.Popen | None = None
        self._stop_requested = False
        self.live_dir: Path | None = None        # where the running job looks for "live.on" and writes "live.json" (live view)
        self.msg_queue: queue.Queue[tuple[str, Any]] = queue.Queue()

    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def resolve_python(self, model_family: str, custom_type: str | None = None) -> Path:
        if model_family == "Custom":
            env_key = CUSTOM_TYPES.get(custom_type or "mace", CUSTOM_TYPES["mace"])[1]
        else:
            env_key = self.FAMILY_TO_ENV.get(model_family, "mace")
        exe = resolve_env_python(env_key)
        if not exe.exists():
            # Do not silently fall back to another model's environment: the job
            # would fail later with a confusing "No module named ..." error.
            raise FileNotFoundError(
                f"The '{env_key}' environment for {model_family} is not installed.\n"
                f"Expected Python at: {exe}\n"
                "Run Install.bat (Windows installer) to install it."
            )
        return exe

    def start(self, job_spec: dict[str, Any]) -> None:
        if self.is_running():
            raise RuntimeError("A simulation job is already running.")
        self._stop_requested = False

        tmp_dir = Path(tempfile.mkdtemp(prefix="mlip_job_"))
        self.live_dir = tmp_dir
        worker_py = tmp_dir / "worker_run.py"
        spec_json = tmp_dir / "job_spec.json"
        out_json = tmp_dir / "job_result.json"

        worker_py.write_text(_WORKER_SCRIPT, encoding="utf-8")
        spec_json.write_text(json.dumps(job_spec, indent=2), encoding="utf-8")

        override = job_spec.get("python_executable")  # test hook
        py_exe = Path(override) if override else self.resolve_python(
            str(job_spec.get("model_family", "MACE_MP")),
            str((job_spec.get("model_options") or {}).get("custom_type", "mace")),
        )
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
                    if line.startswith("[DOWNLOAD] "):          # model weights being downloaded (stage 29)
                        try:
                            a, b = line.split()[1].split("/")
                            self.msg_queue.put(("download", (int(a), int(b))))
                        except Exception:
                            pass
                        continue
                    if line.startswith("[PROGRESS] "):
                        try:
                            a, b = line.split()[1].split("/")
                            self.msg_queue.put(("progress", (int(a), int(b))))
                        except Exception:
                            pass
                    self.msg_queue.put(("log", line))
                rc = self._proc.wait()
                if self._stop_requested:
                    self.msg_queue.put(("stopped", {"job_id": job_id}))
                elif rc in (0, 2) and out_json.exists():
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
