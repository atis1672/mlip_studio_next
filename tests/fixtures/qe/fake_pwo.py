"""Synthetic pw.x outputs for the tests. The line formats follow real pw.x outputs (QE 6.x and 7.x): the header with
alat, crystal axes and positions in alat units, the "!" total energy, "Forces acting on atoms" in Ry/au and the
"total   stress" block in Ry/bohr**3. The numbers come from the test, so expected labels are known exactly."""
from __future__ import annotations

import numpy as np
from ase.units import create_units

U = create_units("2006")


def fake_pwo(atoms, energy_ev, forces_ev_a, stress_ev_a3=None, *, version="7.3.1", ecutwfc=50.0, ecutrho=400.0, xc="PBE",
             finished=True, converged=True, spin=False, steps=1, error=None, pseudos=None, labels=None) -> str:
    alat_bohr = float(np.linalg.norm(atoms.cell[0])) / U["Bohr"]
    alat = alat_bohr * U["Bohr"]
    nat = len(atoms)
    labels = labels or atoms.get_chemical_symbols()
    out = [f"\n     Program PWSCF v.{version} starts on 19Dec2026 at 10:00:00 \n",
           "     This program is part of the open-source Quantum ESPRESSO suite",
           "     \"P. Giannozzi et al., J. Phys.:Condens. Matter 21 395502 (2009);",
           "     Parallel version (MPI), running on     4 processors\n",
           "     bravais-lattice index     =            0",
           f"     lattice parameter (alat)  =  {alat_bohr:11.4f}  a.u.",
           f"     unit-cell volume          =  {atoms.get_volume() / U['Bohr'] ** 3:11.4f} (a.u.)^3",
           f"     number of atoms/cell      =  {nat:11d}",
           f"     number of atomic types    =  {len(set(labels)):11d}",
           f"     kinetic-energy cutoff     =  {ecutwfc:11.4f}  Ry",
           f"     charge density cutoff     =  {ecutrho:11.4f}  Ry",
           f"     Exchange-correlation= {xc}\n                           (   1   4   3   4   0   0   0)"]
    if spin:
        out.append("\n     Starting magnetic structure \n     atomic species    magnetization")
    out.append("\n     crystal axes: (cart. coord. in units of alat)")
    for k, v in enumerate(atoms.cell.array / alat, start=1):
        out.append(f"               a({k}) = ( {v[0]:10.6f} {v[1]:10.6f} {v[2]:10.6f} )  ")
    for k, (el, f) in enumerate((pseudos or {}).items(), start=1):
        out.append(f"\n     PseudoPot. # {k} for {el:2s} read from file:\n     /pseudo/{f}")
    out.append("\n   Cartesian axes\n\n     site n.     atom                  positions (alat units)")
    for k, (lab, p) in enumerate(zip(labels, atoms.positions / alat), start=1):
        out.append(f"     {k:5d}           {lab:3s} tau({k:4d}) = ( {p[0]:12.7f} {p[1]:12.7f} {p[2]:12.7f}  )")
    out.append("\n     number of k points=     4  Marzari-Vanderbilt smearing, width (Ry)=  0.0100")
    if error:
        out.append("\n %%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%\n"
                   f"     Error in routine {error[0]} (1):\n     {error[1]}\n"
                   " %%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%\n")
        return "\n".join(out) + "\n"
    if steps > 1:
        out.append("\n     BFGS Geometry Optimization")
    for step in range(steps):
        e = energy_ev - 0.01 * step
        if not converged and step == 0:
            out.append("\n     convergence NOT achieved after 100 iterations: stopping")
            break
        out.append(f"\n!    total energy              = {e / U['Ry']:17.8f} Ry")
        out.append("     estimated scf accuracy    <       0.00000010 Ry")
        out.append("\n     convergence has been achieved in  12 iterations")
        out.append("\n     Forces acting on atoms (cartesian axes, Ry/au):\n")
        f = np.asarray(forces_ev_a) * (0.5 if step else 1.0) / (U["Ry"] / U["Bohr"])
        for k, row in enumerate(f, start=1):
            out.append(f"     atom {k:4d} type  1   force = {row[0]:14.8f} {row[1]:14.8f} {row[2]:14.8f}")
        out.append("\n     Total force =     0.100000     Total SCF correction =     0.000010")
        if stress_ev_a3 is not None:
            s = -np.asarray(stress_ev_a3) / (U["Ry"] / U["Bohr"] ** 3)
            out.append("\n\n     Computing stress (Cartesian axis) and pressure\n")
            out.append("          total   stress  (Ry/bohr**3)                   (kbar)     P=       1.00")
            for r in s:
                out.append(f"  {r[0]:12.8f} {r[1]:12.8f} {r[2]:12.8f}          0.00      0.00      0.00")
        if spin:
            out.append("\n     total magnetization       =     0.00 Bohr mag/cell")
    if finished:
        out.append("\n   JOB DONE.\n")
    return "\n".join(out) + "\n"
