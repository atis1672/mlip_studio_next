"""Demo project ("Örnekle dene" / "Try the example").

A small TiO2 anatase pool, a Lennard-Jones "DFT" as ground truth, and a committee of
perturbed Lennard-Jones models stands in for the MLIPs, so the whole loop - including
reading real-format .castep files - runs in a minute without CASTEP or any ML package.
The numbers are made up; the demo only shows how the program works.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from ase import Atoms
from ase.calculators.lj import LennardJones
from ase.spacegroup import crystal

TRUTH = {"epsilon": 0.012, "sigma": 1.75, "rc": 6.0}
_DELTAS = [(+0.14, -0.07), (-0.12, +0.08), (+0.06, +0.12)]


def build_anatase() -> Atoms:
    a = crystal(["Ti", "O"], basis=[(0.0, 0.0, 0.0), (0.0, 0.0, 0.2081)], spacegroup=141,
                cellpar=[3.785, 3.785, 9.514, 90, 90, 90], primitive_cell=False)
    a.info["source"] = "anatase (demo)"
    return a


def truth_calculator() -> LennardJones:
    return LennardJones(epsilon=TRUTH["epsilon"], sigma=TRUTH["sigma"], rc=TRUTH["rc"], smooth=True)


def members_for_round(round_no: int, strength: float | None = None) -> list[dict]:
    """Committee members; their spread shrinks with every demo "fine-tune" round."""
    shrink = 0.45 ** max(0, round_no - 1) if strength is None else strength
    out = []
    for k, (de, ds) in enumerate(_DELTAS):
        out.append({"label": f"demo-model-{k + 1}", "family": "Demo", "variant": f"m{k + 1}",
                    "options": {"epsilon": TRUTH["epsilon"] * (1 + de * shrink), "sigma": TRUTH["sigma"] * (1 + ds * shrink), "rc": TRUTH["rc"]}})
    return out


def make_pool(n: int = 24, seed: int = 7) -> list[Atoms]:
    rng = np.random.default_rng(seed)
    base = build_anatase()
    frames = []
    for k in range(n):
        a = base.copy()
        sd = float(rng.choice([0.02, 0.05, 0.10, 0.18]))
        a.rattle(stdev=sd, seed=int(rng.integers(1_000_000)))
        eps = rng.uniform(-0.04, 0.04, size=(3, 3))
        eps = 0.5 * (eps + eps.T)
        a.set_cell(a.cell.array @ (np.eye(3) + eps), scale_atoms=True)
        a.info["source"] = f"demo rattle {sd:g} #{k}"
        frames.append(a)
    return frames


def label(atoms: Atoms):
    """The made-up 'DFT' result: energy (eV), forces (eV/A), stress (3x3, eV/A^3)."""
    a = atoms.copy()
    a.calc = truth_calculator()
    from ase.stress import voigt_6_to_full_3x3_stress
    return float(a.get_potential_energy()), np.array(a.get_forces()), voigt_6_to_full_3x3_stress(a.get_stress())


def write_fake_castep(atoms: Atoms, folder, seed: str, converged: bool = True, finish: bool = True) -> Path:
    """Write a .castep file in the real layout (species ordered by atomic number), with demo numbers."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    energy, forces, stress = label(atoms)
    order = sorted(range(len(atoms)), key=lambda i: (atoms.numbers[i], i))   # CASTEP groups by species
    frac = atoms.get_scaled_positions(wrap=False)
    cell = atoms.cell.array
    recip = 2 * np.pi * np.linalg.inv(cell).T
    L = []
    L.append(" Materials Studio CASTEP version 17.2 (demo fixture)")
    L.append(" Welcome to Materials Studio CASTEP")
    L.append("")
    L.append(" ************************************ Title ************************************")
    L.append("")
    L.append(" ***************************** General Parameters ******************************")
    L.append("")
    L.append("  output verbosity                               : normal  (1)")
    L.append("  type of calculation                            : single point energy")
    L.append("  using functional                               : Perdew Burke Ernzerhof (PBE)")
    L.append("  plane wave basis set cut-off                   :   571.4000   eV")
    L.append("  stress calculation                             : on")
    L.append("")
    L.append(" *******************************************************************************")
    L.append("")
    L.append("                           -------------------------------")
    L.append("                                      Unit Cell")
    L.append("                           -------------------------------")
    L.append("        Real Lattice(A)                      Reciprocal Lattice(1/A)")
    for r, q in zip(cell, recip):
        L.append("   " + " ".join(f"{x:10.7f}" for x in r) + "      " + " ".join(f"{x:10.7f}" for x in q))
    L.append("")
    L.append("                           -------------------------------")
    L.append("                                     Cell Contents")
    L.append("                           -------------------------------")
    L.append("            Total number of species in cell = " + f"{len(set(atoms.numbers)):10d}")
    L.append("            Total number of ions in cell = " + f"{len(atoms):10d}")
    L.append("")
    L.append("           x  Element    Atom        Fractional coordinates of atoms")
    L.append("                        Number           u          v          w")
    L.append("           ----------------------------------------------------------------")
    counts: dict = {}
    for i in order:
        s = atoms[i].symbol
        counts[s] = counts.get(s, 0) + 1
        u, v, w = frac[i]
        L.append(f"           x  {s:<8s}{counts[s]:6d}  {u:10.6f} {v:10.6f} {w:10.6f}   x")
    L.append("           ----------------------------------------------------------------")
    L.append("")
    if converged:
        L.append(" Total energy has converged to within 1.000E-06 eV/atom")
    else:
        L.append(" WARNING - SCF cycles performed but system has not reached the groundstate")
    L.append("")
    L.append(f" Final energy, E             = {energy:20.12f}     eV")
    L.append(f" Final free energy (E-TS)    = {energy - 0.0001:20.12f}     eV")
    L.append(f" NB est. 0K energy (E-0.5TS) = {energy - 0.00005:20.12f}     eV")
    L.append("")
    L.append(" ***************** Forces *****************")
    L.append(" *                                         *")
    L.append(" * Cartesian components (eV/A)             *")
    L.append(" * --------------------------------------- *")
    L.append(" *                   x            y            z *")
    counts.clear()
    for i in order:
        s = atoms[i].symbol
        counts[s] = counts.get(s, 0) + 1
        fx, fy, fz = forces[i]
        L.append(f" * {s:<3s}{counts[s]:>10d}   {fx:12.5f} {fy:12.5f} {fz:12.5f} *")
    L.append(" *                                         *")
    L.append(" ***********************************************")
    L.append("")
    gpa = 160.21766208
    full = stress * gpa
    L.append(" ***************** Stress Tensor *****************")
    L.append(" *                                               *")
    L.append(" * Cartesian components (GPa)                    *")
    L.append(" * --------------------------------------------- *")
    L.append(" *                      x             y             z *")
    for name, row in zip("xyz", full):
        L.append(f" *  {name}  {row[0]:12.6f}  {row[1]:12.6f}  {row[2]:12.6f} *")
    L.append(" *                                               *")
    L.append(f" *  Pressure:   {-np.trace(full) / 3:12.6f} *")
    L.append("")
    L.append(" Peak Memory Use = 12345 kB")
    L.append("")
    L.append(" Total time          =       3.20 s")
    if finish:
        L.append(" Finalisation time   =       3.25 s")
    path = folder / f"{seed}.castep"
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
    return path
