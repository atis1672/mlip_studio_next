"""Hand-over from MLIP Workbench to Active Learning: structures loaded in the Workbench become pool structures.

No tkinter and no model code here, so it can be tested without a window. Duplicates and unusable structures are
reported by the same checks as every other way of filling the pool.
"""
from __future__ import annotations

from pathlib import Path

from active_learning.engine import ALSession
from active_learning.project import ALProject, create_named, default_projects_root, resolve_project_folder


def send_structures(structures: dict, project=None, new_name: str | None = None, parent=None) -> dict:
    """``structures``: {name: ase.Atoms}. Give ``project`` (an Active Learning project folder) to add to it, or ``new_name``
    to create a new project (under ``parent``, default: the usual Active Learning projects folder).
    Returns {"folder": str, "name": str, "added": [...], "duplicates": n, "rejected": [...]}."""
    frames = []
    for name, atoms in structures.items():
        a = atoms.copy()
        a.calc = None
        a.info["source"] = f"workbench:{name}"
        frames.append(a)
    if not frames:
        raise ValueError("no structures to send")
    if project:
        folder = resolve_project_folder(project)
        if folder is None:
            raise ValueError(f"not an Active Learning project: {project}")
        proj = ALProject.open(folder)
    elif new_name:
        proj = create_named(Path(parent) if parent else default_projects_root(), new_name)
    else:
        raise ValueError("give an existing project or a name for a new one")
    session = ALSession(proj, None, None)
    out = session.add_structures(frames)
    return {"folder": str(proj.root), "name": str(proj.data.get("name", "")), **out}
