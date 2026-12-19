"""SYNTHETIC DMol3 output for the tests: written by this script, not by DMol3.

It follows the .outmol layout that ASE's DMol3 interface reads (ase/calculators/dmol.py) and the echo block of a real
DMol3 2017 .outmol (keywords between "INPUT_DMOL keywords (for archive):" and a ">8" rule, each line marked "<--"):
'translation vector [a0]' cell lines, 'Ef ...Ha' energy lines, the 'df ATOMIC COORDINATES (au) DERIVATIVES (au)'
block and 'Message: DMol3 job finished successfully'. It is NOT a check that the reader understands real DMol3 files:
that needs a real .outmol from Materials Studio.
"""
from __future__ import annotations

import numpy as np
from ase.units import Bohr, Hartree


def outmol(atoms, energy_ev, forces_ev_a, functional="pbe", basis="dnp", spin="restricted", finished=True,
           derivatives=True, n_blocks=1, scf_failed=False, calculate="gradient", symmetry="off") -> str:
    e_ha = energy_ev / Hartree
    grad = -np.asarray(forces_ev_a) / (Hartree / Bohr)
    pos = atoms.positions / Bohr
    rule = "______________________________________________________________________>8"
    echo = [("Calculate", calculate), ("Symmetry", symmetry), ("Spin_polarization", spin), ("Basis", basis), ("Functional", functional)]
    lines = ["  DMol3/Materials Studio (synthetic test file)", "", "INPUT_DMOL keywords (for archive):", rule, "# Task parameters"]
    lines += [f"{k:<30s}{v:<70s}<--" for k, v in echo] + [rule, "", f"N_atoms =   {len(atoms)}     N_atom_types =  2", ""]
    if atoms.pbc.all():
        for k, v in enumerate(atoms.cell / Bohr, start=1):
            lines.append(f"    translation vector [a0]    {k}  {v[0]:12.6f}  {v[1]:12.6f}  {v[2]:12.6f}")
    def scf(e):
        for it in range(3):
            lines.append(f"Ef     {e + 10 ** -(it + 3):18.6f}Ha    0.000000Ha   0.1E-0{it + 3}    {it + 1}")
        lines.append(f"Ef     {e:18.6f}Ha    0.000000Ha   0.1E-06    9")
    if scf_failed:
        scf(e_ha)
        lines.append("Warning: SCF not converged")
    elif calculate == "energy":
        scf(e_ha)
        lines.append("Message: SCF converged")
    for b in range(n_blocks if (calculate != "energy" and not scf_failed) else 0):
        e_b = e_ha - 0.002 * b                                # each optimisation step a little lower in energy
        scf(e_b)
        lines.append("Message: SCF converged")
        lines.append("df              ATOMIC  COORDINATES (au)                            DERIVATIVES (au)")
        lines.append("df            x          y          z                      x          y          z")
        shift = 0.02 * b                                      # later steps move the atoms
        for s, p, g in zip(atoms.get_chemical_symbols(), pos + shift, grad * (1 - 0.3 * b)):
            tail = f"   {g[0]:12.6f} {g[1]:12.6f} {g[2]:12.6f}" if derivatives else ""
            lines.append(f"df  {s:>3s}  {p[0]:12.6f} {p[1]:12.6f} {p[2]:12.6f}{tail}")
        lines.append(f"df  binding energy      {e_b * 0.01:14.7f}Ha")
    if finished:
        lines.append("Message: DMol3 job finished successfully")
    return "\n".join(lines) + "\n"


def grad_file(atoms, forces_ev_a) -> str:
    grad = -np.asarray(forces_ev_a) / (Hartree / Bohr)
    out = ["$coordinates"] + [f"{s} 0 0 0" for s in atoms.get_chemical_symbols()] + ["$gradients"]
    out += [f"{s} {g[0]:.8f} {g[1]:.8f} {g[2]:.8f}" for s, g in zip(atoms.get_chemical_symbols(), grad)]
    return "\n".join(out + ["$end"]) + "\n"
