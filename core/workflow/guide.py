"""Workbench guide: which step a new user is on and what to do next.

Pure Python (standard library only), so it is tested where there is no display and no ase. The Workbench window
turns the answer into the "What should I do now?" box and the step strip.

The basic path a newcomer follows in the Workbench:

    0 load    load a structure (or the sample anatase structure)
    1 relax   relax it (geometry or cell + ions) with a model
    2 md      run a short MD (stability at temperature, frames for Active Learning)
    3 send    send the MD frames to Active Learning (optional: only when the model must be improved with DFT)

What has been done is read from the project's run folders (``Runs/<job>/results.json`` written by the worker), so
the guide remembers finished steps after the window is closed and opened again. A step counts for the structure on
screen when the run used that structure, or when the structure on screen is a file that the run wrote (for example
the relaxed structure that the Workbench loads after a run).
"""
from __future__ import annotations

import json
from pathlib import Path

STEPS = ("load", "relax", "md", "send")
RELAX_IDS = ("opt", "cell")
MD_IDS = ("nvt", "npt", "nve")
GUIDE_FILE = "workbench_guide.json"   # in the project folder: trajectories already sent to Active Learning


def scan_runs(runs_dir) -> list[dict]:
    """Structure records ({name, path, steps: [{id, status, files}]}) from every results.json under ``runs_dir``.
    Damaged or unreadable files are skipped; newest run first."""
    root = Path(runs_dir)
    if not root.is_dir():
        return []
    found = []
    for f in root.glob("*/results.json"):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            mtime = f.stat().st_mtime
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        for s in data.get("structures") or []:
            if isinstance(s, dict):
                found.append((mtime, s))
    found.sort(key=lambda x: x[0], reverse=True)
    return [s for _m, s in found]


def _same(a, b) -> bool:
    if not a or not b:
        return False
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return str(a) == str(b)


def _record_matches(rec: dict, path: str, name: str) -> bool:
    if name and str(rec.get("name", "")) == name:
        return True
    if _same(rec.get("path"), path):
        return True
    for st in rec.get("steps") or []:
        for f in st.get("files") or []:
            if _same(f, path):
                return True
    return False


def _ok_steps(records: list[dict], ids) -> list[dict]:
    return [st for rec in records for st in (rec.get("steps") or []) if st.get("id") in ids and st.get("status") == "ok"]


def trajectory_of(step: dict) -> str | None:
    """The MD trajectory file a finished MD step wrote, if it still exists."""
    for f in step.get("files") or []:
        name = Path(f).name
        if name.endswith(".extxyz") and "trajectory" in name and Path(f).exists():
            return str(f)
    return None


def load_sent(project_dir) -> list[str]:
    try:
        data = json.loads((Path(project_dir) / GUIDE_FILE).read_text(encoding="utf-8"))
        return [str(x) for x in data.get("sent", [])]
    except (OSError, ValueError, AttributeError):
        return []


def mark_sent(project_dir, trajectory: str) -> None:
    """Remember that a trajectory went to Active Learning. Never raises: the guide must not break the window."""
    try:
        p = Path(project_dir) / GUIDE_FILE
        sent = load_sent(project_dir)
        if str(trajectory) not in sent:
            sent.append(str(trajectory))
        p.write_text(json.dumps({"sent": sent}, indent=1, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def guide_state(structure_path: str, structure_name: str, records: list[dict], sent: list[str] | None = None,
                running: bool = False) -> dict:
    """Where the user is on the basic path.

    Returns {"key": step key, "done" (the path is finished: further calculations are the user's own choice in Compute
    Setup) or "running", "index": 0..3 (step to highlight; 4 = none), "done": [step keys done],
    "trajectory": newest MD trajectory of this structure or None}.
    """
    sent = sent or []
    if not structure_path:
        return {"key": "running" if running else "load", "index": 0, "done": [], "trajectory": None}
    mine = [r for r in records if _record_matches(r, structure_path, structure_name)]
    relaxed = bool(_ok_steps(mine, RELAX_IDS))
    md_steps = _ok_steps(mine, MD_IDS)
    traj = next((t for t in (trajectory_of(s) for s in md_steps) if t), None)
    is_sent = bool(traj) and any(_same(traj, s) for s in sent)
    done = ["load"]
    if relaxed:
        done.append("relax")
    if md_steps:
        done.append("md")
    if is_sent:
        done.append("send")
    if not relaxed:
        key = "relax"
    elif not md_steps:
        key = "md"
    elif traj and not is_sent:
        key = "send"
    else:
        key = "done"
    out = {"key": key, "index": STEPS.index(key) if key in STEPS else len(STEPS), "done": done, "trajectory": traj}
    if running:
        out["key"] = "running"
    return out


def calcs_for(key: str, kind: str, has_stress: bool) -> list[str]:
    """The calculations the "Do it" button pre-selects in Compute Setup for a step (the user still presses Run)."""
    if key == "relax":
        return ["cell"] if kind == "bulk" and has_stress else ["opt"]
    if key == "md":
        return ["nvt"]
    return []
