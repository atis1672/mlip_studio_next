"""The DFT profile: one set of DFT settings applied to every structure.

Using a single profile keeps all labels consistent. The defaults below are starting
values only; the user must replace them with the settings of their own CASTEP (or VASP) work.
``code`` names the DFT program ("castep", "vasp" or "dmol3"); a project takes labels from one code only
(see ``ALSession.dft_code``). Profiles saved before the field existed are CASTEP profiles.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path

from active_learning.fileio import atomic_write


DFT_CODES = ("castep", "vasp", "dmol3")


@dataclass
class DFTProfile:
    name: str = "default"
    xc_functional: str = "PBE"
    cut_off_energy_ev: float = 571.4         # Materials Studio 2017 "Fine" for TiO2 (O + Ti ultrasoft)
    kpoints_mp_spacing: float = 0.04          # 1/Angstrom (CASTEP definition, without 2*pi)
    spin_polarised: bool = False
    initial_spin: dict = field(default_factory=dict)   # element -> initial moment, e.g. {"Ti": 1.0}
    elec_energy_tol_ev: float = 1.0e-6
    max_scf_cycles: int = 100
    calculate_stress: bool = True
    species_pot: dict = field(default_factory=dict)    # element -> pseudopotential file; empty = on-the-fly
    extra_param: dict = field(default_factory=dict)    # extra "key": "value" lines for the .param file
    extra_cell: dict = field(default_factory=dict)     # extra lines for the .cell file
    castep_command: str = "castep"
    code: str = "castep"                               # "castep" | "vasp" (one DFT source per project)
    vasp_command: str = "vasp_std"
    dmol_basis: str = "dnp"                            # DMol3 numerical basis set (dnp, dnd, dn, tnp ...)
    dmol_command: str = "RunDMol3.sh"
    note: str = "Starting values. Replace them with the settings of your own CASTEP work."

    def validate(self) -> list[str]:
        problems = []
        if not self.xc_functional.strip():
            problems.append("xc_functional is empty")
        if self.cut_off_energy_ev < 100:
            problems.append("cut_off_energy_ev looks too low (< 100 eV)")
        if not (0.005 <= self.kpoints_mp_spacing <= 1.0):
            problems.append("kpoints_mp_spacing should be between 0.005 and 1.0 (1/A)")
        if self.elec_energy_tol_ev <= 0:
            problems.append("elec_energy_tol_ev must be positive")
        if self.code not in DFT_CODES:
            problems.append(f"unknown DFT code {self.code!r} (use one of: {', '.join(DFT_CODES)})")
        return problems

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "DFTProfile":
        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    def save(self, path) -> None:
        atomic_write(path, json.dumps(self.to_dict(), indent=2, ensure_ascii=False))

    @classmethod
    def load(cls, path) -> "DFTProfile":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
