"""Can calculation X be done with model M on a structure of kind K?

Three answers, as approved in the interface design:

* ``ok``   - selectable;
* ``warn`` - selectable, but the user confirms before the run (the reason says why);
* ``no``   - not selectable; the reason says why.

Reasons are message keys for ``services.i18n.i18n.t``.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from core.models.model_registry import ModelEntry
from core.workflow.calc_catalog import CALC_BY_ID

OK, WARN, NO = "ok", "warn", "no"

PERIODIC_ONLY = {"cell", "eos", "elastic", "phon", "qha", "bte", "npt", "ads", "surf", "vac", "rdf", "gcmc", "ce", "hull", "defect"}
NEEDS_STRESS = {"cell", "eos", "elastic", "npt", "hull", "qha"}
DIRECT_SENSITIVE = {"elastic", "nve", "freq", "phon", "qha", "bte", "neb", "ts", "ir"}
INORGANIC_ONLY = {"eos", "elastic", "phon", "qha", "bte", "ads", "surf", "vac", "hull", "defect"}


@dataclass(frozen=True)
class Capability:
    status: str
    key: str
    kw: dict = field(default_factory=dict)

    @property
    def selectable(self) -> bool:
        return self.status != NO


def capability(calc_id: str, model: ModelEntry, kind: str = "bulk", custom_type: str = "mace") -> Capability:
    calc = CALC_BY_ID[calc_id]
    if calc_id == "ft":                                                # done in Active Learning, not as a step of a job
        return Capability(NO, "cap_ft_in_al")
    if not calc.implemented:
        return Capability(NO, "cap_not_in_version")

    # Model-specific outputs ------------------------------------------------
    if calc_id == "mag":
        if model.magmom or (model.custom and custom_type == "chgnet"):
            return Capability(OK, "cap_mag_ok")
        return Capability(NO, "cap_mag_no")
    if calc_id == "dip":
        if model.dipole:
            return Capability(OK, "cap_dip_fukui_ok" if model.fukui else "cap_dip_ok")
        return Capability(NO, "cap_dip_no")
    if calc_id == "unc":
        if model.confidence:
            return Capability(OK, "cap_unc_orb")
        if model.committee:
            return Capability(OK, "cap_unc_committee")
        from core.models.model_registry import spread_members  # noqa: PLC0415
        if spread_members(model):
            return Capability(OK, "cap_unc_spread")
        return Capability(NO, "cap_unc_no")

    # Dipole/polarizability-only model (MACE-MDP) -----------------------------
    if not model.energy:
        if calc_id == "sp":
            return Capability(OK, "cap_sp_dipole_only")
        return Capability(NO, "cap_no_energy")

    if calc_id == "ir":
        if model.dipole:
            return Capability(WARN, "cap_direct") if model.direct else Capability(OK, "cap_ir_ok")
        return Capability(NO, "cap_ir_no")

    # Structure kind --------------------------------------------------------------
    if kind == "molecule":
        if calc_id in PERIODIC_ONLY:
            return Capability(NO, "cap_molecule_no_periodic")
    if kind == "slab":
        if calc_id == "eos":
            return Capability(NO, "cap_slab_no_eos")
        if calc_id == "qha":
            return Capability(NO, "cap_slab_no_qha")
        if calc_id == "bte":
            return Capability(NO, "cap_slab_no_bte")
        if calc_id == "hull":
            return Capability(NO, "cap_slab_no_hull")
    if model.molecular and calc_id in INORGANIC_ONLY:
        return Capability(NO, "cap_molecular_model")
    if not model.stress and calc_id in NEEDS_STRESS:
        return Capability(NO, "cap_no_stress")

    # Warnings that need confirmation ---------------------------------------------
    if model.direct and calc_id in DIRECT_SENSITIVE:
        return Capability(WARN, "cap_direct")
    if kind == "slab" and calc_id == "cell":
        return Capability(WARN, "cap_slab_cell_inplane")
    if kind == "slab" and calc_id == "elastic":
        return Capability(WARN, "cap_slab_elastic_2d")
    if kind == "slab" and calc_id == "npt":
        return Capability(WARN, "cap_slab_npt_inplane")
    if kind == "bulk" and calc_id in ("ads", "surf"):
        return Capability(WARN, "cap_bulk_builds_slab")
    if model.molecular and kind in ("bulk", "slab") and calc_id in ("sp", "opt", "cell", "nve", "nvt", "npt"):
        return Capability(WARN, "cap_molecular_on_periodic")
    if calc_id == "ts":
        return Capability(OK, "cap_ts_ok")
    if calc_id == "neb":
        return Capability(OK, "cap_neb_ok")
    return Capability(OK, f"cap_{calc_id}_ok" if calc_id in _OK_KEYS else "cap_ok")


_OK_KEYS = {"sp", "opt", "cell", "eos", "elastic", "nve", "nvt", "npt", "msd", "rdf", "freq", "phon", "qha", "bte",
            "ads", "surf", "vac", "mc", "gcmc", "ce", "hull", "defect"}
