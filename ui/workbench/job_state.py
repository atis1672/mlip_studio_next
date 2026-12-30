"""The Workbench's job list kept in the project, so queued and interrupted jobs survive a closed window or a crash
(plan stage 25).

<project>/Jobs/queue_state.json holds the jobs that were queued or running. On the next start the Workbench asks
once: resume them now, keep them in the queue, or drop them. A running job that was cut off restarts with
``"resume": true`` under the same id, so the worker keeps the finished steps and goes on with an interrupted
relaxation from its last checkpoint (services/calculators/mlip_worker.py, "resume").

The functions need no display; ``ask`` draws the question.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Callable

from services.i18n import i18n
from ui.textsize import fnt

t = i18n.t
STATE_FILE = "queue_state.json"
HEARTBEAT_FRESH_S = 90.0          # a worker writes its heartbeat every 15 s; older than this means it is gone
ASK_HOOK: Callable[[list[dict]], str] | None = None      # tests: answer the question without a window
_last_written: dict[str, str] = {}


def state_path(project_dir: str | os.PathLike) -> Path:
    return Path(project_dir) / "Jobs" / STATE_FILE


def run_dir(project_dir: str | os.PathLike, job_id: str) -> Path:
    return Path(project_dir) / "Runs" / str(job_id)


def _plain(job: dict) -> dict:
    keep = ("id", "kind", "model", "status", "progress", "started", "spec")
    return {k: job[k] for k in keep if k in job}


def save(project_dir: str | os.PathLike, jobs: list[dict]) -> bool:
    """Write the queued and running jobs (only when the list changed). True when the file was written."""
    keep = [_plain(j) for j in jobs if j.get("status") in ("Queued", "Running")]
    text = json.dumps({"version": 1, "saved": time.strftime("%Y-%m-%d %H:%M:%S"), "jobs": keep}, indent=1, default=str)
    key = str(state_path(project_dir))
    body = json.dumps(keep, default=str, sort_keys=True)
    if _last_written.get(key) == body:
        return False
    p = state_path(project_dir)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(str(tmp), str(p))
        _last_written[key] = body
        return True
    except OSError:
        return False


def clear(project_dir: str | os.PathLike) -> None:
    save(project_dir, [])


def heartbeat_age(project_dir: str | os.PathLike, job_id: str) -> float | None:
    try:
        data = json.loads((run_dir(project_dir, job_id) / "_resume" / "heartbeat.json").read_text(encoding="utf-8"))
        return max(0.0, time.time() - float(data.get("time", 0)))
    except (OSError, ValueError, TypeError):
        return None


def saved_steps(project_dir: str | os.PathLike, job_id: str) -> int | None:
    """How many steps of an interrupted job are already finished (None when it left no resume point)."""
    try:
        data = json.loads((run_dir(project_dir, job_id) / "_resume" / "progress.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return sum(len((s.get("srec") or {}).get("steps") or []) for s in data.get("structures") or [])


def resumable(project_dir: str | os.PathLike, job_id: str) -> bool:
    return (run_dir(project_dir, job_id) / "_resume" / "progress.json").exists()


def pending(project_dir: str | os.PathLike, known: set[str]) -> list[dict]:
    """The jobs to offer at start: a job saved as running is Interrupted (unless its worker still writes a heartbeat,
    i.e. it is still running in the background), a queued one stays Queued. Jobs the window already lists are left out."""
    try:
        data = json.loads(state_path(project_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for j in data.get("jobs") or []:
        jid = str(j.get("id", ""))
        if not jid or jid in known:
            continue
        j = dict(j)
        if j.get("status") == "Running":
            age = heartbeat_age(project_dir, jid)
            if age is not None and age < HEARTBEAT_FRESH_S:
                continue
            j["status"] = "Interrupted"
            j["done_steps"] = saved_steps(project_dir, jid)
        elif j.get("status") != "Queued":
            continue
        out.append(j)
    return out


def describe(job: dict) -> str:
    from ui.workbench.job_files import job_description
    line = job_description(job)
    if job.get("status") == "Interrupted":
        n = job.get("done_steps")
        total = len((job.get("spec") or {}).get("steps") or [])
        state = t("rs_interrupted_steps", done=n, total=total) if n is not None and total else t("rs_interrupted")
    else:
        state = t("rs_queued")
    return f"{line}  —  {state}"


def ask(parent, jobs: list[dict]) -> str:
    """'resume', 'keep' or 'drop' for the jobs left from the last session."""
    if ASK_HOOK is not None:
        return ASK_HOOK(jobs)
    import tkinter as tk
    from tkinter import ttk
    win = tk.Toplevel(parent)
    win.title(t("rs_title"))
    win.transient(parent.winfo_toplevel())
    choice = {"v": "keep"}
    body = ttk.Frame(win, padding=14)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text=t("rs_body", n=len(jobs)), font=fnt("Segoe UI", 10, "bold")).pack(anchor="w")
    lst = ttk.Frame(body)
    lst.pack(fill="x", pady=(6, 8))
    for j in jobs[:12]:
        ttk.Label(lst, text="•  " + describe(j), justify="left", wraplength=640).pack(anchor="w", pady=1)
    if len(jobs) > 12:
        ttk.Label(lst, text=f"… +{len(jobs) - 12}").pack(anchor="w")
    note = ttk.Label(body, text=t("rs_note"), justify="left", wraplength=640, style="Muted.TLabel")
    note.pack(anchor="w", pady=(0, 10))
    row = ttk.Frame(body)
    row.pack(fill="x")

    def pick(v: str) -> None:
        choice["v"] = v
        win.destroy()

    ttk.Button(row, text=t("rs_resume"), style="Run.TButton", command=lambda: pick("resume")).pack(side="left")
    ttk.Button(row, text=t("rs_keep"), command=lambda: pick("keep")).pack(side="left", padx=8)
    ttk.Button(row, text=t("rs_drop"), command=lambda: pick("drop")).pack(side="right")
    win.protocol("WM_DELETE_WINDOW", lambda: pick("keep"))
    try:
        from ui import theme
        theme.follow(win)
    except Exception:
        pass
    win.update_idletasks()
    win.grab_set()
    win.wait_window()
    return choice["v"]


def restore(job: dict) -> dict[str, Any]:
    """A saved job made ready to go into the Workbench's list again (queued; an interrupted one resumes)."""
    j = {k: v for k, v in job.items() if k != "done_steps"}
    spec = dict(j.get("spec") or {})
    if job.get("status") == "Interrupted":
        spec["resume"] = True
    j["spec"] = spec
    j["status"] = "Queued"
    j.setdefault("progress", 0)
    return j
