"""The sample structure offered to new users: 12-atom conventional anatase TiO2 (I4_1/amd, a = 3.785 Å, c = 9.514 Å).

Written into the project's Structures folder on request, so the user can relax it, run MD on it and send it on like
any of their own files. Needs ase (present in the GUI environment).
"""
from __future__ import annotations

from pathlib import Path

SAMPLE_NAME = "TiO2_Anatase_12atom.cif"


def write_sample(folder) -> Path:
    """Write the sample CIF into ``folder`` (created if needed) and return its path. An existing file is kept,
    so a user's edits to it are never overwritten."""
    from ase.io import write

    from active_learning.demo import build_anatase

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / SAMPLE_NAME
    if not path.exists():
        atoms = build_anatase()
        atoms.info.pop("source", None)
        write(str(path), atoms, format="cif")
    return path
