"""Turn a set of selected calculations into an ordered, chained workflow.

Rules (approved design):
* steps run in RUN_ORDER, whatever order the user clicked them in;
* prerequisites are added automatically and marked as such
  (relaxed cell before EOS/elastic/phonons/thermal expansion/NPT, optimised structure before a
  frequency or IR calculation, an MD run for MSD/RDF, a single point when only
  model outputs were chosen);
* MSD and RDF are analyses of the last MD step's trajectory, not steps;
* magnetic moments, dipoles and uncertainty are saved with every step;
* calculations the selected model/structure cannot do are dropped and listed;
* fine-tuning runs as a separate job.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from core.models.model_registry import ModelEntry
from core.workflow.calc_catalog import ANALYSES, CALC_BY_ID, EXTRAS, MD_STEPS, RUN_ORDER
from core.workflow.capability import NO, WARN, Capability, capability

BULK_PROPERTY_STEPS = ("eos", "elastic", "phon", "qha", "bte", "npt")
VIB_STEPS = ("freq", "ir")


@dataclass
class PlanStep:
    id: str
    auto: bool = False
    why_key: str = ""
    input_key: str = "input_loaded"
    input_kw: dict = field(default_factory=dict)
    analyses: list[str] = field(default_factory=list)
    capability: Capability | None = None

    @property
    def needs_confirmation(self) -> bool:
        return self.capability is not None and self.capability.status == WARN


@dataclass
class Plan:
    steps: list[PlanStep] = field(default_factory=list)
    extras: list[str] = field(default_factory=list)
    analyses: list[str] = field(default_factory=list)
    dropped: list[tuple[str, Capability]] = field(default_factory=list)
    separate: list[str] = field(default_factory=list)
    chain: bool = True

    @property
    def step_ids(self) -> list[str]:
        return [s.id for s in self.steps]

    @property
    def auto_count(self) -> int:
        return sum(1 for s in self.steps if s.auto)

    @property
    def runnable(self) -> bool:
        return bool(self.steps)

    def position(self, calc_id: str) -> int | None:
        for i, s in enumerate(self.steps):
            if s.id == calc_id:
                return i
        return None


def build_plan(selected, model: ModelEntry, kind: str = "bulk", chain: bool = True,
               custom_type: str = "mace") -> Plan:
    selected = list(dict.fromkeys(selected))  # keep order, drop duplicates
    caps = {cid: capability(cid, model, kind, custom_type) for cid in CALC_BY_ID}
    valid = [c for c in selected if c in caps and caps[c].status != NO]
    dropped = [(c, caps[c]) for c in selected if c in caps and caps[c].status == NO]
    has = set(valid)
    auto: dict[str, str] = {}

    def add_auto(cid: str, why: str) -> None:
        if cid not in has and cid not in auto and caps[cid].status != NO:
            auto[cid] = why

    if any(c in has for c in BULK_PROPERTY_STEPS) and "cell" not in has:
        add_auto("cell", "why_cell")
    structure_before_vib = any(c in has or c in auto for c in ("cell", "opt", "ads", "neb", "ts"))
    if any(c in has for c in VIB_STEPS) and not structure_before_vib:
        add_auto("opt", "why_opt_vib")
    if any(c in has for c in ANALYSES) and not any(c in has for c in MD_STEPS):
        no_time = "msd" in has and any(c in has for c in ("mc", "gcmc", "ce"))
        add_auto("nvt", "why_md_no_time" if no_time else "why_md_analysis")
    in_steps = lambda c: c in has or c in auto  # noqa: E731
    if any(c in has for c in EXTRAS) and not any(in_steps(c) for c in RUN_ORDER):
        add_auto("sp", "why_sp_extras")

    step_ids = [c for c in RUN_ORDER if in_steps(c)]
    analyses = [c for c in ANALYSES if c in has]
    md_in_plan = [c for c in step_ids if c in MD_STEPS]
    last_md = md_in_plan[-1] if md_in_plan else None

    steps: list[PlanStep] = []
    cur_key, cur_kw = None, {}  # main line (cell, opt, MD)
    br_key, br_kw = None, {}  # branch (adsorption configuration, TS): feeds freq / IR only
    for i, cid in enumerate(step_ids):
        num = i + 1
        if chain and cid in ("freq", "ir") and br_key:
            in_key, in_kw = br_key, dict(br_kw)
        elif chain and cur_key:
            in_key, in_kw = cur_key, dict(cur_kw)
        else:
            in_key, in_kw = "input_loaded", {}
        if cid == "neb":
            in_key, in_kw = ("input_neb_chain", dict(cur_kw)) if (chain and cur_key) else ("input_neb", {})
        elif cid == "ts":
            if "neb" in step_ids and step_ids.index("neb") < i:
                in_key, in_kw = "input_ts_from_neb", {"n": step_ids.index("neb") + 1}
            else:
                in_key, in_kw = "input_ts_guess", {}
        elif cid in ("ads", "surf") and kind == "bulk":
            in_key, in_kw = "input_builds_slab", {}
        step = PlanStep(
            id=cid, auto=cid in auto, why_key=auto.get(cid, ""), input_key=in_key, input_kw=in_kw,
            analyses=list(analyses) if cid == last_md else [], capability=caps[cid],
        )
        steps.append(step)
        main = {"cell": "out_cell", "opt": "out_opt", "npt": "out_npt", "nvt": "out_md", "nve": "out_md"}.get(cid)
        branch = {"ads": "out_ads", "neb": "out_neb", "ts": "out_ts"}.get(cid)
        if main:
            cur_key, cur_kw = main, {"n": num}
        if branch:
            br_key, br_kw = branch, {"n": num}

    return Plan(
        steps=steps,
        extras=[c for c in EXTRAS if c in has],
        analyses=analyses,
        dropped=dropped,
        separate=[c for c in selected if c in caps and CALC_BY_ID[c].role == "separate" and caps[c].status != NO],
        chain=chain,
    )
