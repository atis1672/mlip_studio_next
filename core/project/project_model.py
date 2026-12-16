from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
import getpass
import json


SUBFOLDERS = [
    "Structures",
    "Models",
    "Jobs",
    "Results",
    "Reports",
    "Notes",
    "Exports",
]


def current_user_name() -> str:
    """The name of the person using the program (operating-system user name)."""
    try:
        return getpass.getuser() or "user"
    except Exception:
        return "user"


def safe_folder_name(name: str) -> str:
    """Folder name for a project name ('' when nothing usable is left)."""
    return "".join(c if c.isalnum() or c in (" ", "_", "-") else "_" for c in str(name)).strip()


@dataclass
class Project:
    """First-class research project container for MLIP Workbench."""

    name: str
    location: Path
    description: str = ""
    owner: str = field(default_factory=current_user_name)
    workspace_mode: str = "single_user"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    folder: Path | None = None  # set when the project was opened from an existing folder

    @property
    def project_dir(self) -> Path:
        if self.folder is not None:
            return Path(self.folder)
        return self.location / (safe_folder_name(self.name) or "Untitled_Project")

    def initialize(self) -> Path:
        base = self.project_dir
        base.mkdir(parents=True, exist_ok=True)
        for sub in SUBFOLDERS:
            (base / sub).mkdir(parents=True, exist_ok=True)
        manifest = {
            "name": self.name,
            "description": self.description,
            "owner": self.owner,
            "workspace_mode": self.workspace_mode,
            "created_at": self.created_at,
            "subfolders": SUBFOLDERS,
        }
        (base / "project.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        return base


def load_project(folder) -> "Project | None":
    """Open the project stored in ``folder`` (needs its project.json); None when there is none."""
    folder = Path(folder)
    f = folder / "project.json"
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    return Project(
        name=str(data.get("name") or folder.name),
        location=folder.parent,
        description=str(data.get("description", "")),
        owner=str(data.get("owner") or current_user_name()),
        workspace_mode=str(data.get("workspace_mode", "single_user")),
        created_at=str(data.get("created_at", "")),
        folder=folder,
    )


def list_projects(location) -> list:
    """Projects found directly under ``location``, most recently used first (damaged ones are skipped)."""
    out = []
    try:
        subs = [q for q in Path(location).iterdir() if q.is_dir()]
    except OSError:
        return out
    for q in subs:
        pj = load_project(q)
        if pj is None:
            continue
        try:
            mtime = (q / "project.json").stat().st_mtime
        except OSError:
            continue
        out.append({"name": pj.name, "path": q, "created": pj.created_at, "mtime": mtime})
    out.sort(key=lambda d: d["mtime"], reverse=True)
    return out
