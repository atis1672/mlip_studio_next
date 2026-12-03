from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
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


@dataclass
class Project:
    """First-class research project container for MACE Studio NEXT."""

    name: str
    location: Path
    description: str = ""
    owner: str = "Serdar"
    workspace_mode: str = "single_user"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))

    @property
    def project_dir(self) -> Path:
        safe = "".join(c if c.isalnum() or c in (" ", "_", "-") else "_" for c in self.name).strip()
        return self.location / (safe or "Untitled_Project")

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
