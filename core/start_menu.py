"""Data behind the start screen (no tkinter, no ase), so it is tested where there is no display.

The start screen is the one door to both windows: "Try the example", "Calculate a structure (Workbench)",
"Improve a model with DFT (Active Learning)", "Path to a paper", and "Continue" buttons for the last project of
each window.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

# Step keys of the "Path to a paper" page; each has start_paper_<key> in services/i18n/strings.py.
PAPER_STEPS = ("wb_relax", "wb_md", "al_send", "al_round", "wb_model", "wb_paper", "al_package")

CHOICES = ("example", "workbench", "active_learning", "paper")


def studio_root() -> Path:
    """Same rule as the Workbench window: MLIP_STUDIO_ROOT if set, else the program folder."""
    env = os.environ.get("MLIP_STUDIO_ROOT", "")
    return Path(env).expanduser() if env else Path(__file__).resolve().parents[1]


def workbench_state_dir() -> Path:
    return studio_root() / ".workbench_state"


def last_workbench_project(state_dir=None) -> dict | None:
    """{name, path} of the project the Workbench opened last, or None (never opened, or the folder is gone)."""
    from core.project.project_model import load_project

    state = Path(state_dir) if state_dir else workbench_state_dir()
    try:
        path = json.loads((state / "last_project.json").read_text(encoding="utf-8")).get("path")
    except (OSError, ValueError, AttributeError):
        return None
    if not path:
        return None
    pj = load_project(path)
    if pj is None:
        return None
    # a name taken from a path ("/MIL125_Ti_updt_OPT_cif") is shown without its leading slash
    name = str(pj.name or "").strip().lstrip("/\\").strip() or Path(path).name
    return {"name": name, "path": str(Path(path))}


def last_al_project(parent=None) -> dict | None:
    """{name, path, round} of the most recently used Active Learning project in the default folder, or None.
    The example project (temporary folder) is never listed there."""
    from active_learning.project import default_projects_root, list_projects

    items = list_projects(parent if parent is not None else default_projects_root())
    if not items:
        return None
    it = items[0]
    return {"name": it["name"], "path": str(it["path"]), "round": it.get("round", 0)}


def parse_start_args(argv: list[str]) -> dict:
    """Options of launch_workbench.py: --start (show the start screen first), --sample (load the sample structure),
    --project <folder>, --model <file>."""
    def value(flag):
        if flag in argv and argv.index(flag) + 1 < len(argv):
            return argv[argv.index(flag) + 1]
        return None
    return {"start": "--start" in argv, "sample": "--sample" in argv, "project": value("--project"), "model": value("--model")}
