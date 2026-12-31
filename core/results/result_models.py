from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class BaseResult:
    result_id: str
    kind: str
    model_name: str = ""
    backend: str = ""
    device: str = "cpu"
    conditions: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))

    def summary_dict(self) -> dict[str, Any]:
        return {
            "id": self.result_id,
            "kind": self.kind,
            "model": self.model_name,
            "backend": self.backend,
            "device": self.device,
        }


@dataclass
class RDFResult(BaseResult):
    kind: str = "RDF"
    rmax_a: float = 0.0
    peak_position_a: float = 0.0
    peak_height: float = 0.0
    coordination_number: float = 0.0

    def summary_dict(self) -> dict[str, Any]:
        base = super().summary_dict()
        base.update({
            "peak_position_a": self.peak_position_a,
            "peak_height": self.peak_height,
            "coordination_number": self.coordination_number,
        })
        return base


@dataclass
class MSDResult(BaseResult):
    kind: str = "MSD"
    final_msd_a2: float = 0.0
    diffusion_coeff_cm2_s: float = 0.0

    def summary_dict(self) -> dict[str, Any]:
        base = super().summary_dict()
        base.update({
            "final_msd_a2": self.final_msd_a2,
            "diffusion_coeff_cm2_s": self.diffusion_coeff_cm2_s,
        })
        return base


@dataclass
class EOSResult(BaseResult):
    kind: str = "EOS"
    bulk_modulus_gpa: float = 0.0
    v0_a3: float = 0.0
    e0_ev: float = 0.0

    def summary_dict(self) -> dict[str, Any]:
        base = super().summary_dict()
        base.update({
            "bulk_modulus_gpa": self.bulk_modulus_gpa,
            "v0_a3": self.v0_a3,
            "e0_ev": self.e0_ev,
        })
        return base


@dataclass
class OptResult(BaseResult):
    """A geometry optimisation ("OPT") or a cell + ion relaxation ("CELL"). It has no E(V) curve and no bulk modulus."""

    kind: str = "OPT"
    final_energy_ev: float = 0.0
    volume_a3: float = 0.0      # 0: not periodic
    fmax_ev_a: float = 0.0

    def summary_dict(self) -> dict[str, Any]:
        base = super().summary_dict()
        base["final_energy_ev"] = self.final_energy_ev
        if self.volume_a3 > 0:
            base["volume_a3"] = self.volume_a3
        base["fmax_ev_a"] = self.fmax_ev_a
        return base


@dataclass
class MDResult(BaseResult):
    kind: str = "MD"
    avg_temp_k: float = 0.0
    energy_drift_ev_per_atom: float = 0.0

    def summary_dict(self) -> dict[str, Any]:
        base = super().summary_dict()
        base.update({
            "avg_temp_k": self.avg_temp_k,
            "energy_drift_ev_per_atom": self.energy_drift_ev_per_atom,
        })
        return base


INTERNAL = ("c_axes", "c_axes_rule", "c_axes_system", "c_axes_own", "cells_of")      # how a result is written; the result page says it in words


@dataclass
class GenericResult(BaseResult):
    """A workflow step without a dedicated result class (elastic, phonons, NEB, adsorption...)."""

    kind: str = "STEP"
    headline: str = ""
    values: dict[str, Any] = field(default_factory=dict)

    def summary_dict(self) -> dict[str, Any]:
        base = super().summary_dict()
        base["headline"] = self.headline
        for k, v in self.values.items():
            if isinstance(v, (int, float, str, bool)) and k not in INTERNAL:
                base[k] = v
        return base
