"""Checks run when the user presses Start.

Three levels, as approved:
* ``block``   - the run cannot start (missing or invalid input);
* ``confirm`` - the run starts only after the user confirms (Dikkat items);
* ``info``    - shown for transparency (auto-added steps, dropped selections).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from core.models.model_registry import ModelEntry
from core.workflow.planner import Plan
from core.workflow.step_params import validate_params

BLOCK, CONFIRM, INFO = "block", "confirm", "info"


@dataclass
class Issue:
    level: str
    key: str
    kw: dict = field(default_factory=dict)
    step: str | None = None


@dataclass
class StructureInfo:
    path: str
    natoms: int = 0
    kind: str = "bulk"
    vacuum_axis: int | None = None
    symbols: tuple[str, ...] = ()


def _read_atoms(path: str):
    try:
        from ase.io import read  # noqa: PLC0415

        at = read(path)
        return at[0] if isinstance(at, list) else at
    except Exception:
        return None


# keys used below as pf_sel_<kind>: "pf_sel_syntax", "pf_sel_element", "pf_sel_molecule", "pf_sel_framework"
def selection_problem(structure, params: dict, analyses) -> tuple[str, str] | None:
    """(kind, what) of a molecule or pair in the MSD / RDF settings that the structure (a path or Atoms) does not have. The rule is the worker's own."""
    from services.calculators import mlip_worker as w  # noqa: PLC0415

    mols = str(params.get("msd_molecules", "auto") or "auto") if "msd" in analyses else "auto"
    pairs = str(params.get("rdf_pair_list", "auto") or "auto") if "rdf" in analyses and str(params.get("rdf_pairs", True)) == "True" else "auto"
    if mols.strip().lower() == "auto" and pairs.strip().lower() == "auto":
        return None
    at = _read_atoms(structure) if isinstance(structure, str) else structure
    if at is None:
        return None
    try:
        if mols.strip().lower() != "auto":
            w.pick_species(w.find_species(at, w.species_asked(mols))[0], mols)
        if pairs.strip().lower() != "auto":
            w.rdf_groups(at, pairs)
    except w.SelectionError as exc:
        return exc.kind, exc.what
    return None


def _fixed_that_move(start, final, params: dict) -> list[int]:
    """Atoms the NEB would hold fixed although they sit in different places at the two ends (same rule as the worker)."""
    from services.calculators import mlip_worker as w

    try:
        at = start.copy()
        kind, axis = w.detect_kind(at)
        fixed = w.apply_fix(at, params.get("fix", "auto"), params.get("fix_value", "2"), kind, axis if axis is not None else 2)
        return w.fixed_that_move(at, final, fixed)
    except Exception:
        return []


def gcmc_rest(params: dict) -> float | None:
    """Mole per cent left for the last gas of a mixture; None when a share is not a number or not above zero."""
    from core.workflow.step_params import gcmc_gas_names

    try:
        shares = [float(str(params.get(f"y_{k}", 0)).replace(",", ".")) for k in range(1, len(gcmc_gas_names(params)))]
    except ValueError:
        return None
    return None if any(s <= 0 for s in shares) else 100.0 - sum(shares)


def _gcmc_mixture_problem(params: dict) -> str | None:
    """What would stop a GCMC run in the worker, as a message key: found before the start instead of after the queue."""
    from core.workflow.step_params import gcmc_gas_names

    if str(params.get("gcmc_mode")) == "widom":
        return None
    names = gcmc_gas_names(params)
    pr = str(params.get("pressure_kind")) == "pr"
    if pr and "file" in names:
        return "pf_gcmc_pr"
    if len(names) == 1:
        return None
    keys = [(n, str(params.get("molecule_file" if i == 0 else f"molecule_file_{i + 1}", "")).strip() if n == "file" else "") for i, n in enumerate(names)]
    if len(set(keys)) < len(keys):
        return "pf_gcmc_same"
    rest = gcmc_rest(params)
    if rest is None or rest <= 0:
        return "pf_gcmc_share"
    if pr:
        from services.calculators.mlip_worker import parse_kij

        try:
            parse_kij(params.get("pr_kij", ""), names)
        except ValueError:
            return "pf_gcmc_kij"
    try:
        total = sum(float(str(params.get(k, d)).replace(",", ".")) for k, d in (("exchange_prob", 0.5), ("identity_prob", 0.15)))
        if str(params.get("framework")) == "free":
            total += float(str(params.get("framework_move_prob", 0.1)).replace(",", "."))
    except ValueError:
        return None
    return "pf_gcmc_prob" if total > 1.0 + 1e-9 else None


def run_preflight(plan: Plan, step_params: dict, model: ModelEntry, model_options: dict,
                  structures: list[StructureInfo]) -> list[Issue]:
    issues: list[Issue] = []
    opts = model_options or {}

    if not structures:
        issues.append(Issue(BLOCK, "pf_no_structure"))
    if not plan.steps and not plan.separate:
        issues.append(Issue(BLOCK, "pf_no_steps"))

    # Model options -------------------------------------------------------------
    if model.custom:
        path = str(opts.get("custom_path", "")).strip()
        if not path or not Path(path).expanduser().exists():
            issues.append(Issue(BLOCK, "pf_custom_file"))
    if model.modals and "auto" not in model.modals and not str(opts.get("modal", "")).strip():
        issues.append(Issue(BLOCK, "pf_modal", {"model": model.name}))
    if model.head and not str(opts.get("head", "")).strip():
        issues.append(Issue(BLOCK, "pf_head", {"model": model.name}))
    if model.charge_spin:
        try:
            charge = float(str(opts.get("charge", "0")).replace(",", "."))
            spin = float(str(opts.get("spin", "1")).replace(",", "."))
            if abs(charge - round(charge)) > 1e-9 or abs(spin - round(spin)) > 1e-9 or spin < 1:
                raise ValueError
        except ValueError:
            issues.append(Issue(BLOCK, "pf_charge_spin"))

    first = structures[0] if structures else None
    kinds = {s.kind for s in structures}
    if len(structures) > 1 and len(kinds) > 1:
        issues.append(Issue(INFO, "pf_batch_mixed"))

    for s in structures[:20]:                                          # partly filled sites or overlapping atoms of a measured file (stage 49)
        at = _read_atoms(s.path) if s.path else None
        if at is not None:
            from core.structure.online import check_structure
            issues += [Issue(CONFIRM, k, kw) for k, kw in check_structure(at) if k in ("on_occ", "on_close")]

    # Per-step input checks ------------------------------------------------------------
    for step in plan.steps:
        params = step_params.get(step.id, {})
        kind = first.kind if first else "bulk"
        for name, err in validate_params(step.id, params, kind, step.analyses):
            issues.append(Issue(BLOCK, "pf_param", {"param": name, "err": err}, step.id))
        if "msd" in step.analyses:
            if step.id == "npt":
                issues.append(Issue(CONFIRM, "pf_msd_npt", step=step.id))
            elif step.id == "nvt" and str(params.get("thermostat")) in ("langevin", "andersen"):
                issues.append(Issue(CONFIRM, "pf_msd_thermostat", step=step.id))
        if step.analyses and first is not None and first.path:
            bad = selection_problem(first.path, params, step.analyses)
            if bad:
                issues.append(Issue(BLOCK if len(structures) == 1 else CONFIRM, f"pf_sel_{bad[0]}", {"what": bad[1]}, step.id))
        if step.id == "neb" and first is not None:
            fs = str(params.get("final_file", "")).strip()
            is_file = str(params.get("initial_file", "") or "").strip()
            start = _read_atoms(is_file) if is_file and Path(is_file).expanduser().exists() else None
            if is_file and start is None and Path(is_file).expanduser().exists():
                issues.append(Issue(BLOCK, "pf_neb_is_unreadable", step=step.id))
            elif is_file and len(structures) > 1:
                issues.append(Issue(CONFIRM, "pf_neb_is_batch", {"n": len(structures)}, step.id))
            n0 = len(start) if start is not None else first.natoms
            sym0 = tuple(start.get_chemical_symbols()) if start is not None else tuple(first.symbols or ())
            if fs and Path(fs).expanduser().exists():
                at = _read_atoms(fs)
                if at is None:
                    issues.append(Issue(BLOCK, "pf_neb_unreadable", step=step.id))
                elif n0 and len(at) != n0:
                    issues.append(Issue(BLOCK, "pf_neb_natoms", {"a": n0, "b": len(at)}, step.id))
                elif sym0 and tuple(at.get_chemical_symbols()) != sym0:
                    issues.append(Issue(BLOCK, "pf_neb_order", step=step.id))
                else:
                    begin = start if start is not None else (_read_atoms(first.path) if first.path else None)
                    moved = _fixed_that_move(begin, at, params) if begin is not None else []
                    if moved:
                        issues.append(Issue(CONFIRM, "pf_neb_fixed_moves", {"what": ", ".join(str(i + 1) for i in moved[:8])}, step.id))
        if step.id == "ts" and "neb" not in plan.step_ids and not str(params.get("guess_file", "")).strip():
            issues.append(Issue(INFO, "pf_ts_uses_loaded", step=step.id))
        if step.id in ("ads", "surf", "vac") and first is not None and first.kind == "slab" and first.vacuum_axis not in (2, None):
            issues.append(Issue(BLOCK, "pf_vacuum_axis", step=step.id))
        if step.id == "vac" and first is not None and first.natoms:
            try:
                idx = int(float(str(params.get("index", 1))))
                if not 1 <= idx <= first.natoms:
                    issues.append(Issue(BLOCK, "pf_vac_index", {"n": first.natoms}, step.id))
            except ValueError:
                pass
        if step.id == "gcmc":
            try:
                z0 = float(str(params.get("region_z_min", 0.0)).replace(",", "."))
                z1 = float(str(params.get("region_z_max", 1.0)).replace(",", "."))
                if z0 >= z1 and first is not None and first.kind == "slab":
                    issues.append(Issue(BLOCK, "pf_gcmc_region", step=step.id))
            except ValueError:
                pass
            if first is not None and first.kind == "slab" and first.vacuum_axis not in (2, None):
                issues.append(Issue(BLOCK, "pf_vacuum_axis", step=step.id))
            wrong = _gcmc_mixture_problem(params)
            if wrong:
                issues.append(Issue(BLOCK, wrong, step=step.id))
        if step.id == "ce":
            from core.env_registry import icet_available

            subs = {}
            for part in str(params.get("substitutions", "")).split(";"):
                if ":" in part:
                    k, v = part.split(":", 1)
                    vals = [x for x in v.replace(" ", ",").split(",") if x.strip()]
                    if k.strip() and vals:
                        subs[k.strip()] = vals
            if not subs:
                issues.append(Issue(BLOCK, "pf_ce_subs", step=step.id))
            elif first is not None and first.symbols and not set(subs) <= set(first.symbols):
                issues.append(Issue(BLOCK, "pf_ce_subs_missing", {"el": ", ".join(sorted(set(subs) - set(first.symbols)))}, step.id))
            if str(params.get("mc_mode", "canonical")) == "canonical" and ":" not in str(params.get("mc_composition", "")):
                issues.append(Issue(BLOCK, "pf_ce_composition", step=step.id))
            if not icet_available():
                issues.append(Issue(CONFIRM, "pf_ce_icet", step=step.id))
        if step.capability is not None and step.capability.status == "warn":
            issues.append(Issue(CONFIRM, step.capability.key, dict(step.capability.kw), step.id))
        if step.auto:
            issues.append(Issue(INFO, "pf_auto", {"why": step.why_key}, step.id))

    for cid, cap in plan.dropped:
        issues.append(Issue(INFO, "pf_dropped", {"reason": cap.key}, cid))
    for cid in plan.separate:
        issues.append(Issue(INFO, "pf_separate", step=cid))
    return issues


def has_blockers(issues: list[Issue]) -> bool:
    return any(i.level == BLOCK for i in issues)


def needs_confirmation(issues: list[Issue]) -> bool:
    return any(i.level == CONFIRM for i in issues)
