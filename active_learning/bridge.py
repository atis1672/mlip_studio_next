"""Hand-over from MLIP Workbench to Active Learning: structures loaded in the Workbench become pool structures.

No tkinter and no model code here, so it can be tested without a window. Duplicates and unusable structures are
reported by the same checks as every other way of filling the pool.
"""
from __future__ import annotations

from pathlib import Path

from active_learning.engine import ALSession
from active_learning.project import ALProject, create_named, default_projects_root, folder_name_for, resolve_project_folder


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


def existing_project_for(name: str, parent=None):
    """The Active Learning project folder that ``send_structures(new_name=name)`` would collide with, or None."""
    folder = folder_name_for(str(name).strip())
    if not folder:
        return None
    root = Path(parent) if parent else default_projects_root()
    cand = root / folder
    return cand if cand.exists() else None


def trajectory_frames(path, max_frames: int = 20, stride: int | None = None) -> dict:
    """{label: ase.Atoms} from a trajectory file. ``stride`` takes every n-th frame; without it the frames are spread evenly.
    At most ``max_frames`` are returned (the first frame, which is only the starting structure, is skipped)."""
    from ase.io import read
    path = Path(path)
    frames = read(str(path), index=":")
    if not isinstance(frames, list):
        frames = [frames]
    idx = list(range(1, len(frames))) or [0]
    if stride and stride > 1:
        idx = idx[::stride]
    max_frames = max(1, int(max_frames))
    if len(idx) > max_frames:
        step = (len(idx) - 1) / (max_frames - 1) if max_frames > 1 else 0
        idx = [idx[round(i * step)] for i in range(max_frames)] if max_frames > 1 else [idx[-1]]
    return {f"{path.stem}#{i}": frames[i] for i in idx}
