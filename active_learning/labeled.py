"""The labelled data set (.extxyz) that fine-tuning reads."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from ase import Atoms
from ase.io import read as ase_read, write as ase_write

from active_learning.fileio import atomic_save
from active_learning.constants import KEY_ENERGY, KEY_FORCES, KEY_STRESS, ROLE_TRAIN, ROLE_VALID


def make_labeled(atoms: Atoms, energy: float, forces, stress, al_id: str, role: str, round_no: int,
                 energy_kind: str = "free_energy") -> Atoms:
    a = atoms.copy()
    a.calc = None
    a.info[KEY_ENERGY] = float(energy)
    a.arrays[KEY_FORCES] = np.asarray(forces, dtype=float)
    if stress is not None:
        a.info[KEY_STRESS] = np.asarray(stress, dtype=float).reshape(3, 3)
    a.info.update({"al_id": al_id, "al_role": role, "al_round": int(round_no), "energy_kind": energy_kind})
    return a


def load_labeled(path) -> list[Atoms]:
    p = Path(path)
    if not p.exists() or p.stat().st_size == 0:
        return []
    frames = ase_read(str(p), index=":", format="extxyz")
    return list(frames) if isinstance(frames, list) else [frames]


def save_labeled(frames, path) -> None:
    frames = list(frames)
    atomic_save(path, lambda tmp: ase_write(tmp, frames, format="extxyz"))


def split_roles(frames) -> tuple[list[Atoms], list[Atoms]]:
    train = [a for a in frames if a.info.get("al_role", ROLE_TRAIN) != ROLE_VALID]
    valid = [a for a in frames if a.info.get("al_role") == ROLE_VALID]
    return train, valid


def export_for_training(frames, folder) -> dict:
    """Write train.extxyz and valid.extxyz (valid may be absent) into ``folder``."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    train, valid = split_roles(frames)
    out = {"train": None, "valid": None, "n_train": len(train), "n_valid": len(valid)}
    if train:
        out["train"] = folder / "train.extxyz"
        ase_write(str(out["train"]), train, format="extxyz")
    if valid:
        out["valid"] = folder / "valid.extxyz"
        ase_write(str(out["valid"]), valid, format="extxyz")
    return out
