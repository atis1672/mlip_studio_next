"""Model weights on this computer: what is ready to run offline, and fetching it ahead of time (plan stage 29).

The model packages download their weights themselves the first time a model is used (MACE, ORB, MatterSim, the
larger SevenNet models; CHGNet and the small SevenNet models come with their package). This module does not copy those
download rules: it asks the model's own environment to build the model once on the CPU (mlip_worker.py with
``weights_mode``), which downloads exactly the files a job would, or builds it with the network blocked to check that
it can run offline.

What is known is kept in <settings>/model_weights.json, per model key: the weight files a successful build read (path,
size, SHA-256 from the worker's provenance), when it was checked, and how much was downloaded. A model counts as ready
when that record exists and its files are still there with the same size. Jobs that finish add their record too.
"""
from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

READY, CHANGED, UNKNOWN, NEEDS_DOWNLOAD, NO_ENV, CUSTOM = "ready", "changed", "unknown", "needs_download", "no_env", "custom"


def ledger_path() -> Path:
    root = os.environ.get("MLIP_STUDIO_SETTINGS_DIR")
    base = Path(root).expanduser() if root else Path.home() / ".mlip_studio"
    return base / "model_weights.json"


def load_ledger() -> dict[str, dict]:
    try:
        data = json.loads(ledger_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_ledger(data: dict) -> None:
    p = ledger_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def record(key: str, *, ok: bool, weights: list | None = None, downloaded_bytes: int = 0, mode: str = "job",
           needs_network: bool = False, error: str = "") -> dict:
    """Store what one build found for ``key``; returns the stored entry."""
    data = load_ledger()
    old = data.get(key) or {}
    entry = {"ok": bool(ok), "checked": time.strftime("%Y-%m-%d %H:%M"), "mode": mode,
             "needs_network": bool(needs_network), "error": str(error)[:300],
             "files": [{"path": w.get("path"), "size_bytes": int(w.get("size_bytes") or 0), "sha256": w.get("sha256", "")}
                       for w in (weights or []) if w.get("path")],
             "downloaded_bytes": int(downloaded_bytes or 0) + (int(old.get("downloaded_bytes") or 0) if ok else 0)}
    if ok and not entry["files"] and old.get("files"):
        entry["files"] = old["files"]         # a build that read nothing new keeps what an earlier one noted
    data[key] = entry
    _save_ledger(data)
    return entry


def record_from_results(key: str, results: dict) -> dict | None:
    """After a finished job: its provenance names the weight files it read."""
    prov = (results or {}).get("provenance") or {}
    if not key or not prov:
        return None
    return record(key, ok=True, weights=prov.get("weights") or [], mode="job")


def files_size(entry: dict) -> int:
    return sum(int(f.get("size_bytes") or 0) for f in (entry or {}).get("files") or [])


def status(model, env_ok: bool, ledger: dict | None = None) -> str:
    """READY (checked, files still there), CHANGED (a noted file is gone or changed size), NEEDS_DOWNLOAD (the
    offline check failed for want of the network), UNKNOWN (not checked yet), NO_ENV, CUSTOM (a file you pick)."""
    if getattr(model, "custom", False) or model.family == "Custom":
        return CUSTOM
    if not env_ok:
        return NO_ENV
    entry = (ledger if ledger is not None else load_ledger()).get(model.key)
    if not entry:
        return UNKNOWN
    if not entry.get("ok"):
        return NEEDS_DOWNLOAD if entry.get("needs_network") else UNKNOWN
    for f in entry.get("files") or []:
        p = Path(str(f.get("path") or ""))
        try:
            if not p.is_file() or (f.get("size_bytes") and p.stat().st_size != int(f["size_bytes"])):
                return CHANGED
        except OSError:
            return CHANGED
    return READY


def fetch_spec(model, mode: str = "download") -> dict[str, Any]:
    """The worker spec that builds ``model`` once on the CPU (``mode`` "download" or "check")."""
    opts: dict[str, Any] = {}
    modals = [m for m in getattr(model, "modals", ()) or () if m != "auto"]
    if modals:
        opts["modal"] = modals[0]
    return {"weights_mode": mode, "model_key": model.key, "model_family": model.family, "model_variant": model.variant,
            "model_name": model.name, "model_options": opts, "device": "cpu", "precision": "float64", "lang": "en"}


class WeightsRunner:
    """Runs downloads / checks one model after another in the models' own environments, in a background thread.
    Messages on ``q``: ("start", key), ("progress", key, done, total), ("log", key, line), ("done", key, result),
    ("all_done", None)."""

    def __init__(self, python_for=None, extra_spec: dict | None = None) -> None:
        self.q: queue.Queue = queue.Queue()
        self.extra_spec = dict(extra_spec or {})          # added to every spec (tests)
        self._python_for = python_for
        self._proc: subprocess.Popen | None = None
        self._cancel = threading.Event()
        self.thread: threading.Thread | None = None

    def running(self) -> bool:
        return self.thread is not None and self.thread.is_alive()

    def python_for(self, model) -> Path:
        if self._python_for is not None:
            return Path(self._python_for(model))
        from core.env_registry import resolve_env_python
        return resolve_env_python(model.env)

    def start(self, models, mode: str = "download", extra_spec: dict | None = None) -> None:
        if self.running():
            raise RuntimeError("busy")
        self._cancel.clear()
        extra = {**self.extra_spec, **(extra_spec or {})}
        self.thread = threading.Thread(target=self._run, args=(list(models), mode, extra), daemon=True)
        self.thread.start()

    def cancel(self) -> None:
        self._cancel.set()
        p = self._proc
        if p is not None and p.poll() is None:
            try:
                p.terminate()
            except Exception:
                pass

    def _run(self, models, mode, extra) -> None:
        for m in models:
            if self._cancel.is_set():
                break
            self.q.put(("start", m.key))
            res = self._one(m, mode, extra)
            if not self._cancel.is_set():
                record(m.key, ok=res.get("ok", False), weights=res.get("weights"), downloaded_bytes=res.get("downloaded_bytes", 0),
                       mode=mode, needs_network=res.get("needs_network", False), error=res.get("error", ""))
            self.q.put(("done", m.key, res))
        self.q.put(("all_done", None))

    def _one(self, m, mode, extra) -> dict:
        tmp = Path(tempfile.mkdtemp(prefix="mlip_weights_"))
        spec_p, out_p = tmp / "spec.json", tmp / "out.json"
        spec_p.write_text(json.dumps({**fetch_spec(m, mode), **extra}), encoding="utf-8")
        from services.calculators.job_runner import WORKER_PATH     # the same standalone worker the jobs use
        worker = tmp / "worker_run.py"
        worker.write_text(WORKER_PATH.read_text(encoding="utf-8"), encoding="utf-8")
        try:
            py = self.python_for(m)
            if not py.exists():
                return {"ok": False, "error": f"environment '{m.env}' not installed"}
            env = dict(os.environ, PYTHONIOENCODING="utf-8")
            self._proc = subprocess.Popen([str(py), "-u", str(worker), str(spec_p), str(out_p)], stdout=subprocess.PIPE,
                                          stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=env,
                                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0)
            for line in self._proc.stdout or ():
                if line.startswith("[DOWNLOAD] "):
                    try:
                        a, b = line.split()[1].split("/")
                        self.q.put(("progress", m.key, int(a), int(b)))
                    except Exception:
                        pass
                elif line.strip():
                    self.q.put(("log", m.key, line.rstrip()))
            self._proc.wait()
            if self._cancel.is_set():
                return {"ok": False, "error": "cancelled", "cancelled": True}
            if out_p.exists():
                return json.loads(out_p.read_text(encoding="utf-8"))
            return {"ok": False, "error": f"the worker stopped (exit code {self._proc.returncode})"}
        except Exception as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        finally:
            self._proc = None
