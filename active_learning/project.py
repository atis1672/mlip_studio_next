"""Project folder and its project.json.

pool/pool.extxyz              candidate structures (ids in atoms.info["al_id"])
rounds/round_001/...          committee result, selection, CASTEP jobs, models
labeled/labeled.extxyz        accumulated labelled structures (train and validation)
profile/dft_profile.json      DFT settings
report/                       method text drafts
project.json                  state (schema version, rounds, pool status)

Writes are atomic (temp file + replace) so a crash never leaves a half-written file.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

from active_learning.constants import SCHEMA_VERSION, ST_POOL
from active_learning.fileio import atomic_write


class ProjectError(Exception):
    pass


_atomic_write = atomic_write


class ALProject:
    def __init__(self, root, data: dict):
        self.root = Path(root)
        self.data = data

    # -- creation / loading --------------------------------------------------------
    @classmethod
    def create(cls, root, name: str, app_version: str = "") -> "ALProject":
        root = Path(root)
        if (root / "project.json").exists():
            raise ProjectError(f"a project already exists in {root}")
        for sub in ("pool", "rounds", "labeled", "profile", "report"):
            (root / sub).mkdir(parents=True, exist_ok=True)
        data = {
            "schema_version": SCHEMA_VERSION,
            "name": name,
            "created": datetime.now().isoformat(timespec="seconds"),
            "app_version": app_version,
            "language": "tr",
            "next_id": 1,
            "current_round": 0,
            "rounds": [],
            "pool_status": {},       # al_id -> {"status": ..., "round": n, "reason": ""}
            "settings": {},
        }
        p = cls(root, data)
        p.save()
        return p

    @classmethod
    def open(cls, root) -> "ALProject":
        root = Path(root)
        f = root / "project.json"
        if not f.exists():
            raise ProjectError(f"project.json not found in {root}")
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ProjectError(f"project.json is damaged: {exc}") from exc
        ver = int(data.get("schema_version", 0))
        if ver > SCHEMA_VERSION:
            raise ProjectError(f"project was made by a newer version (schema {ver}); update the program")
        return cls(root, data)

    def save(self) -> None:
        _atomic_write(self.root / "project.json", json.dumps(self.data, indent=2, ensure_ascii=False))

    # -- paths -----------------------------------------------------------------------
    @property
    def pool_file(self) -> Path:
        return self.root / "pool" / "pool.extxyz"

    @property
    def labeled_file(self) -> Path:
        return self.root / "labeled" / "labeled.extxyz"

    @property
    def profile_file(self) -> Path:
        return self.root / "profile" / "dft_profile.json"

    def round_dir(self, n: int) -> Path:
        return self.root / "rounds" / f"round_{n:03d}"

    # -- ids and pool status -------------------------------------------------------
    def new_id(self) -> str:
        n = int(self.data["next_id"])
        self.data["next_id"] = n + 1
        return f"s{n:06d}"

    def set_status(self, al_id: str, status: str, round_no: int | None = None, reason: str = "") -> None:
        self.data["pool_status"][al_id] = {"status": status, "round": round_no, "reason": reason}

    def status_of(self, al_id: str) -> str:
        return self.data["pool_status"].get(al_id, {}).get("status", ST_POOL)

    # -- rounds ----------------------------------------------------------------------
    def current(self) -> dict | None:
        n = int(self.data["current_round"])
        return self.data["rounds"][n - 1] if n >= 1 and len(self.data["rounds"]) >= n else None

    def start_round(self) -> dict:
        n = len(self.data["rounds"]) + 1
        rec = {"n": n, "stage": "new", "started": datetime.now().isoformat(timespec="seconds")}
        self.data["rounds"].append(rec)
        self.data["current_round"] = n
        self.round_dir(n).mkdir(parents=True, exist_ok=True)
        self.save()
        return rec


# -- simple naming and listing (used by the "New project" / "Open project" windows) ------
_BAD_CHARS = '<>:"/\\|?*'
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def default_projects_root() -> Path:
    """Where new projects are made unless the user picks another place."""
    return Path.home() / "MLIP Studio Next" / "projects" / "AL"


def folder_name_for(name: str) -> str:
    """A safe folder name from the name the user typed ('' means it cannot be used)."""
    clean = "".join("_" if (c in _BAD_CHARS or ord(c) < 32) else c for c in str(name)).strip().strip(".").strip()
    if clean.split(".")[0].upper() in _RESERVED:
        clean = "_" + clean
    return clean[:80]


def create_named(parent, name: str, app_version: str = "") -> "ALProject":
    """Make a project called ``name`` in its own folder under ``parent``; never touches an existing folder."""
    name = str(name).strip()
    folder = folder_name_for(name)
    if not folder:
        raise ProjectError("the project name is empty")
    root = Path(parent) / folder
    if root.exists():
        raise ProjectError(f"a folder named {folder!r} already exists in {parent}")
    return ALProject.create(root, name, app_version)


def list_projects(parent) -> list:
    """Projects found directly under ``parent``, most recently used first. Damaged ones are skipped."""
    out = []
    try:
        subs = [q for q in Path(parent).iterdir() if q.is_dir()]
    except OSError:
        return out
    for q in subs:
        f = q / "project.json"
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            mtime = f.stat().st_mtime
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        out.append({"name": str(data.get("name") or q.name), "path": q, "created": str(data.get("created", "")),
                    "round": int(data.get("current_round", 0) or 0), "mtime": mtime})
    out.sort(key=lambda d: d["mtime"], reverse=True)
    return out


def resolve_project_folder(folder):
    """The folder itself if it holds a project, else its ``MLIP_AL_project`` subfolder (older projects), else None."""
    folder = Path(folder)
    for cand in (folder, folder / "MLIP_AL_project"):
        if (cand / "project.json").is_file():
            return cand
    return None
