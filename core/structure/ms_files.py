"""Materials Studio .xsd files, read with their symmetry.

ASE's own reader takes only the first group of atoms of the file and none of its symmetry operations: a crystal saved in
Materials Studio with a space group came out with a few atoms (quartz: one O instead of Si3O6) and without any message, or not
at all (NaCl-type cells). ``install()`` puts the reader below in ASE's place, so that every ``ase.io.read`` of this process gives
the whole cell. The block between the two marks is also in services/calculators/mlip_worker.py, which runs in the model
environments and imports nothing of the program; tests/test_crystal.py checks that the two copies are the same.
"""
from __future__ import annotations

# --- xsd reader (begin) ---
def read_xsd(fd):
    """Materials Studio .xsd -> Atoms: every atom of the cell, from the asymmetric unit and the file's own operations."""
    import xml.etree.ElementTree as ET

    import numpy as np
    from ase import Atoms
    root = ET.parse(fd).getroot()
    system = root.find(".//SymmetrySystem")
    where = system.find("MappingSet") if system is not None else root
    if where is None:
        raise ValueError(".xsd: no atoms found")

    def atom(e):
        s = (e.get("Components") or "").split(",")[0].strip()
        x = [float(v) for v in (e.get("XYZ") or "0,0,0").split(",")]
        return ("H" if s in ("D", "T") else s), x
    # an atom with ImageOf is a symmetry copy that Materials Studio keeps for the picture; its position is not in the file
    found = [atom(e) for e in where.iter("Atom3d") if e.get("ImageOf") is None and e.get("Components")]
    if not found:
        raise ValueError(".xsd: no atoms found")
    sym, xyz = [s for s, _x in found], np.array([x for _s, x in found], float)
    if system is None:
        return Atoms(sym, positions=xyz, pbc=False)
    group = next(where.iter("SpaceGroup"), None)
    if group is None:
        raise ValueError(".xsd: this system has no 3D cell (a surface without a vacuum slab?); build the slab in Materials Studio first")
    cell = np.array([[float(v) for v in group.get(k).split(",")] for k in ("AVector", "BVector", "CVector")])
    ops = np.array([[float(v) for v in o.split(",")] for o in (group.get("Operators") or "1,0,0,0,0,1,0,0,0,0,1,0").split(":") if o.strip()])
    ops = ops.reshape(-1, 3, 4)
    out_s, out_f = [], []
    for s, f in zip(sym, xyz):
        if len(ops) == 1:                                  # P1: the positions as they are, not wrapped
            out_s.append(s)
            out_f.append(f)
            continue
        mine = []
        for g in ops[:, :, :3] @ f + ops[:, :, 3]:
            g = g - np.floor(g + 1e-9)
            d = np.array(mine) - g if mine else np.zeros((0, 3))
            if not len(d) or np.linalg.norm((d - np.round(d)) @ cell, axis=1).min() > 0.05:
                mine.append(g)
        out_s += [s] * len(mine)
        out_f += mine
    return Atoms(out_s, cell=cell, scaled_positions=np.array(out_f), pbc=True)
# --- xsd reader (end) ---


def install() -> None:
    """Use this reader for .xsd files in ase.io.read (this process only)."""
    import ase.io.xsd
    ase.io.xsd.read_xsd = read_xsd
