"""The simple crystal structures of an element (sc, bcc, fcc, hcp, diamond), as files for a batch run: which one has the lowest energy?"""
from __future__ import annotations

import re
from pathlib import Path

NAMES = ("sc", "bcc", "fcc", "hcp", "diamond")


def prototypes(symbol: str) -> dict:
    """{name: Atoms}; neighbours at twice the covalent radius. A cell relaxation finds the real size of each."""
    from ase.build import bulk
    from ase.data import atomic_numbers, covalent_radii
    s = symbol.strip().capitalize()
    if s not in atomic_numbers or s == "X":
        raise ValueError(symbol)
    r = float(covalent_radii[atomic_numbers[s]])
    return {"sc": bulk(s, "sc", a=2 * r), "bcc": bulk(s, "bcc", a=4 * r / 3 ** 0.5), "fcc": bulk(s, "fcc", a=4 * r / 2 ** 0.5),
            "hcp": bulk(s, "hcp", a=2 * r, c=2 * r * (8 / 3) ** 0.5), "diamond": bulk(s, "diamond", a=8 * r / 3 ** 0.5)}


def write_prototypes(symbol: str, folder) -> Path:
    from ase.io import write
    p = prototypes(symbol)
    s = re.sub(r"[^A-Za-z]", "", symbol).capitalize()
    d = Path(folder) / f"{s}_structures"
    d.mkdir(parents=True, exist_ok=True)
    for k, a in p.items():
        write(d / f"{s}_{k}.cif", a)
    return d
