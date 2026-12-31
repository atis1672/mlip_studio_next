"""Settings of every calculation step: defaults, choices, validation.

The settings dialog is built from these definitions, the pre-run check
validates against them and the worker reads the same names.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable


@dataclass(frozen=True)
class ParamDef:
    name: str
    kind: str  # int | float | choice | bool | file | text | supercell | hkl | grid | numlist
    default: Any
    choices: tuple = ()
    min: float | None = None
    max: float | None = None
    unit: str = ""
    optional: bool = False
    show_if: Callable[[dict, str], bool] | None = field(default=None, compare=False)

    def visible(self, values: dict, kind: str) -> bool:
        return True if self.show_if is None else bool(self.show_if(values, kind))

    def validate(self, value: Any) -> str | None:
        """Return an error message key, or None when valid."""
        s = str(value).strip() if value is not None else ""
        if self.kind == "bool":
            return None
        if self.kind == "choice":
            return None if s in [str(c) for c in self.choices] else "v_choice"
        if self.kind == "file":
            if not s:
                return None if self.optional else "v_file_missing"
            return None if Path(s).expanduser().exists() else "v_file_not_found"
        if self.kind == "text":
            return None if (s or self.optional) else "v_required"
        if self.kind == "supercell":
            return None if parse_supercell(s, allow_auto=True) is not None else "v_supercell"
        if self.kind == "grid":
            return None if parse_supercell(s, allow_auto=False, dims=2) is not None else "v_grid"
        if self.kind == "hkl":
            return None if parse_hkl(s) is not None else "v_hkl"
        if self.kind == "numlist":
            vals = parse_numlist(s)
            if not vals:
                return "v_numlist"
            if self.min is not None and min(vals) < self.min:
                return "v_min"
            if self.max is not None and max(vals) > self.max:
                return "v_max"
            return None
        if self.kind in ("int", "float"):
            if not s and self.optional:
                return None
            try:
                num = float(s.replace(",", "."))
            except ValueError:
                return "v_number"
            if self.kind == "int" and abs(num - round(num)) > 1e-9:
                return "v_integer"
            if self.min is not None and num < self.min:
                return "v_min"
            if self.max is not None and num > self.max:
                return "v_max"
        return None


def parse_numlist(text: str) -> list[float] | None:
    """'0,1; 1; 3' or '0.1 1 3' -> [0.1, 1.0, 3.0]; None if a value is not a number. ';' and spaces separate values and
    a comma is a decimal point; a comma right after a value is dropped, so '0.1, 1, 3' works too (same rule as the worker)."""
    out = []
    for tok in re.split(r"[;\s]+", str(text or "").strip()):
        tok = tok.strip().rstrip(",")
        if not tok:
            continue
        try:
            out.append(float(tok.replace(",", ".")))
        except ValueError:
            return None
    return out or None


def parse_supercell(text: str, allow_auto: bool = True, dims: int = 3):
    s = (text or "").strip().lower().replace("×", "x").replace("*", "x").replace(",", "x").replace(" ", "")
    if allow_auto and s in ("auto", "otomatik", ""):
        return "auto"
    parts = [p for p in s.split("x") if p]
    try:
        nums = [int(p) for p in parts]
    except ValueError:
        return None
    if len(nums) == 1:
        nums = nums * dims
    if len(nums) != dims or any(n < 1 or n > 20 for n in nums):
        return None
    return tuple(nums)


def parse_hkl(text: str):
    s = (text or "").strip().replace("(", "").replace(")", "")
    parts = [p for p in re.split(r"[ ,;]+", s) if p]
    if len(parts) == 1 and re.fullmatch(r"-?\d{3}", parts[0]):
        parts = list(parts[0])
    try:
        nums = tuple(int(p) for p in parts)
    except ValueError:
        return None
    if len(nums) != 3 or all(n == 0 for n in nums):
        return None
    return nums


def _eq(name: str, *vals) -> Callable[[dict, str], bool]:
    return lambda v, k: str(v.get(name)) in vals


def _kind(*kinds) -> Callable[[dict, str], bool]:
    return lambda v, k: k in kinds


# Monte Carlo: which settings belong to which method (sampling an ensemble, or searching for low minima)
def _mc_sampling(v: dict, k: str) -> bool:
    return str(v.get("method", "metropolis")) in ("hmc", "metropolis")


def _mc_water(v: dict, k: str) -> bool:
    return str(v.get("method", "metropolis")) == "metropolis" and str(v.get("water_moves")) != "off"


def _mc_npt(v: dict, k: str) -> bool:
    return k == "bulk" and _mc_sampling(v, k) and str(v.get("ensemble")) == "npt"


def _mc_pt(v: dict, k: str) -> bool:
    return str(v.get("method", "metropolis")) == "metropolis" and str(v.get("ensemble")) != "npt" and str(v.get("tempering")) == "on"


def _mc_unc(v: dict, k: str) -> bool:
    return _mc_sampling(v, k) and str(v.get("uncertainty_model")) != "none"


OPTIMIZERS = ("BFGS", "LBFGS", "FIRE", "MDMin")
FIX = ParamDef("fix", "choice", "auto", ("auto", "none", "bottom_layers", "z_below", "indices"))
FIX_VALUE = ParamDef("fix_value", "text", "2", optional=True, show_if=_eq("fix", "bottom_layers", "z_below", "indices"))
ADSORBATES = ("H", "O", "OH", "H2O", "CO", "CO2", "N2", "NH3", "CH4", "H2", "O2", "N", "C", "S", "file")

_MD_COMMON = (
    ParamDef("temperature_k", "float", 300.0, min=0.0, max=10000.0, unit="K"),
    ParamDef("steps", "int", 2000, min=10, max=10_000_000),
    ParamDef("timestep_fs", "float", 1.0, min=0.01, max=10.0, unit="fs"),
    ParamDef("supercell", "supercell", "1x1x1"),
    ParamDef("velocities", "choice", "continue", ("continue", "new")),
    ParamDef("traj_interval", "int", 10, min=1, max=100000),
    ParamDef("equil_fraction", "float", 0.5, min=0.0, max=0.95),
)
_ANALYSIS = {
    "msd": (
        ParamDef("msd_molecules", "text", "auto", optional=True),
        ParamDef("msd_fit_start_pct", "float", 20.0, min=0.0, max=90.0, unit="%"),
        ParamDef("msd_fit_end_pct", "float", 80.0, min=10.0, max=100.0, unit="%"),
    ),
    "rdf": (
        ParamDef("rdf_rmax", "float", 6.0, min=1.0, max=30.0, unit="Å"),
        ParamDef("rdf_nbins", "int", 200, min=20, max=5000),
        ParamDef("rdf_pairs", "bool", True),
        ParamDef("rdf_pair_list", "text", "auto", optional=True, show_if=_eq("rdf_pairs", "True")),
    ),
}

GCMC_GASES = ("water", "co2", "ch4", "n2", "h2", "ar", "file")
RETIRED = {"gcmc": ("pair_check", "max_molecules")}       # settings of older versions that a saved project may still hold: not used any more


def gcmc_gas_names(v: dict) -> list[str]:
    """The gases chosen, in order (the Henry constant takes one)."""
    n = 1 if str(v.get("gcmc_mode")) == "widom" else max(1, min(4, int(float(str(v.get("n_gases", 1) or 1)))))
    return [str(v.get("molecule" if i == 1 else f"molecule_{i}")) for i in range(1, n + 1)]


def _gases(n: int, file_of: str = ""):
    """Shown from ``n`` gases on; with ``file_of`` only when that gas comes from a file."""
    return lambda v, k: len(gcmc_gas_names(v)) >= n and (not file_of or str(v.get(file_of)) == "file")


PARAMS: dict[str, tuple[ParamDef, ...]] = {
    "sp": (),
    "opt": (
        ParamDef("optimizer", "choice", "BFGS", OPTIMIZERS),
        ParamDef("fmax", "float", 0.02, min=1e-5, max=5.0, unit="eV/Å"),
        ParamDef("steps", "int", 500, min=1, max=100000),
        FIX, FIX_VALUE,
    ),
    "cell": (
        ParamDef("optimizer", "choice", "BFGS", OPTIMIZERS),
        ParamDef("fmax", "float", 0.02, min=1e-5, max=5.0, unit="eV/Å"),
        ParamDef("steps", "int", 500, min=1, max=100000),
        ParamDef("pressure_gpa", "float", 0.0, min=-100.0, max=1000.0, unit="GPa"),
        FIX, FIX_VALUE,
    ),
    "eos": (
        ParamDef("eos_type", "choice", "birchmurnaghan", ("birchmurnaghan", "vinet", "murnaghan", "sj")),
        ParamDef("strain_pct", "float", 2.0, min=0.2, max=10.0, unit="%"),
        ParamDef("points", "int", 9, min=5, max=41),
        ParamDef("eos_shape", "choice", "auto", ("auto", "scale", "relax")),
        ParamDef("relax_ions", "bool", True),
        ParamDef("fmax", "float", 0.02, min=1e-5, max=5.0, unit="eV/Å"),
    ),
    "elastic": (
        ParamDef("strain_pct", "float", 1.0, min=0.1, max=5.0, unit="%"),
        ParamDef("points", "choice", "4", ("2", "4", "6")),
        ParamDef("relax_ions", "bool", True),
        ParamDef("fmax", "float", 0.01, min=1e-5, max=5.0, unit="eV/Å"),
    ),
    "nve": _MD_COMMON,
    "nvt": _MD_COMMON + (
        ParamDef("thermostat", "choice", "langevin", ("langevin", "bussi", "nose_hoover", "berendsen", "andersen")),
        ParamDef("friction", "float", 0.01, min=1e-5, max=1.0, unit="1/fs", show_if=_eq("thermostat", "langevin")),
        ParamDef("tdamp_fs", "float", 100.0, min=1.0, max=100000.0, unit="fs",
                 show_if=_eq("thermostat", "bussi", "nose_hoover", "berendsen")),
        ParamDef("andersen_prob", "float", 0.01, min=1e-5, max=1.0, show_if=_eq("thermostat", "andersen")),
    ),
    "npt": _MD_COMMON + (
        ParamDef("barostat", "choice", "mtk_iso", ("mtk_iso", "mtk_aniso", "berendsen_iso", "berendsen_aniso")),
        ParamDef("pressure_bar", "float", 1.0, min=-1e6, max=1e7, unit="bar"),
        ParamDef("tdamp_fs", "float", 100.0, min=1.0, max=100000.0, unit="fs"),
        ParamDef("pdamp_fs", "float", 1000.0, min=1.0, max=1e6, unit="fs"),
        ParamDef("compressibility", "float", 4.57e-5, min=1e-9, max=1.0, unit="1/bar",
                 show_if=_eq("barostat", "berendsen_iso", "berendsen_aniso")),
    ),
    "mc": (
        ParamDef("method", "choice", "hmc", ("hmc", "metropolis", "anneal", "basin")),
        ParamDef("temperature_k", "float", 300.0, min=1.0, max=10000.0, unit="K"),
        ParamDef("steps_unit", "choice", "sweep", ("sweep", "step"), show_if=_eq("method", "metropolis")),
        ParamDef("n_equil", "int", 50, min=0, max=10_000_000, show_if=_mc_sampling),
        ParamDef("n_prod", "int", 200, min=1, max=10_000_000, show_if=_mc_sampling),
        ParamDef("thin", "int", 5, min=1, max=100000, show_if=_mc_sampling),
        ParamDef("n_chains", "int", 1, min=1, max=64),
        ParamDef("seed", "int", 0, min=0, max=2**31 - 1),
        ParamDef("hmc_steps", "int", 10, min=1, max=1000, show_if=_eq("method", "hmc", "anneal")),
        ParamDef("hmc_timestep_fs", "float", 2.0, min=0.05, max=20.0, unit="fs", show_if=_eq("method", "hmc", "anneal")),
        ParamDef("step", "float", 0.05, min=0.001, max=1.0, unit="Å", show_if=_eq("method", "metropolis")),
        ParamDef("p_all", "float", 0.1, min=0.0, max=1.0, show_if=_eq("method", "metropolis")),
        ParamDef("adapt", "bool", True, show_if=_mc_sampling),
        ParamDef("water_moves", "choice", "auto", ("auto", "on", "off"), show_if=_eq("method", "metropolis")),
        ParamDef("water_move_prob", "float", 0.3, min=0.0, max=1.0, show_if=_mc_water),
        ParamDef("rotation_deg", "float", 30.0, min=0.0, max=180.0, unit="°", show_if=_mc_water),
        ParamDef("swap_pairs", "text", "", optional=True),
        ParamDef("swap_prob", "float", 0.1, min=0.0, max=1.0, show_if=lambda v, k: bool(str(v.get("swap_pairs") or "").strip())),
        FIX, FIX_VALUE,
        ParamDef("ensemble", "choice", "nvt", ("nvt", "npt"), show_if=lambda v, k: k == "bulk" and _mc_sampling(v, k)),
        ParamDef("mc_pressure_gpa", "float", 0.0, min=-1000.0, max=10000.0, unit="GPa", show_if=_mc_npt),
        ParamDef("cell_shape", "choice", "iso", ("iso", "aniso"), show_if=_mc_npt),
        ParamDef("volume_move_prob", "float", 0.5, min=0.001, max=0.9, show_if=_mc_npt),
        ParamDef("search_steps", "int", 200, min=2, max=10_000_000, show_if=_eq("method", "anneal", "basin")),
        ParamDef("anneal_t_max_k", "float", 1500.0, min=2.0, max=20000.0, unit="K", show_if=_eq("method", "anneal")),
        ParamDef("hop_step", "float", 0.3, min=0.01, max=3.0, unit="Å", show_if=_eq("method", "basin")),
        ParamDef("search_fmax", "float", 0.05, min=0.001, max=1.0, unit="eV/Å", show_if=_eq("method", "anneal", "basin")),
        ParamDef("tempering", "choice", "off", ("off", "on"), show_if=lambda v, k: str(v.get("method")) == "metropolis" and str(v.get("ensemble")) != "npt"),
        ParamDef("t_max_k", "float", 900.0, min=2.0, max=20000.0, unit="K", show_if=_mc_pt),
        ParamDef("n_replicas", "int", 4, min=2, max=32, show_if=_mc_pt),
        ParamDef("swap_every", "int", 10, min=1, max=100000, show_if=_mc_pt),
        ParamDef("rdf", "bool", True, show_if=_mc_sampling),
        ParamDef("rdf_rmax", "float", 6.0, min=2.0, max=30.0, unit="Å",
                 show_if=lambda v, k: _mc_sampling(v, k) and str(v.get("rdf", True)).lower() in ("true", "1")),
        ParamDef("uncertainty_model", "choice", "auto", ("auto", "none", "custom"), show_if=_mc_sampling),
        ParamDef("uncertainty_custom", "text", "", optional=True, show_if=lambda v, k: _mc_sampling(v, k) and str(v.get("uncertainty_model")) == "custom"),
        ParamDef("uncertainty_every", "int", 5, min=1, max=100000, show_if=_mc_unc),
        ParamDef("uncertainty_threshold", "float", 0.3, min=0.001, max=100.0, unit="eV/Å", show_if=_mc_unc),
    ),
    "ce": (
        ParamDef("substitutions", "text", "Cu: Cu, Au"),
        ParamDef("cutoffs", "numlist", "6; 4,5", min=1.0, max=20.0, unit="Å"),
        ParamDef("n_train", "int", 60, min=8, max=5000),
        ParamDef("enum_max_size", "int", 4, min=1, max=12),
        ParamDef("random_max_sites", "int", 64, min=4, max=2000),
        ParamDef("train_relax", "choice", "none", ("none", "positions")),
        ParamDef("fmax", "float", 0.05, min=0.001, max=1.0, unit="eV/Å", show_if=_eq("train_relax", "positions")),
        ParamDef("fit_method", "choice", "ardr", ("ardr", "lasso", "least-squares", "bayesian-ridge")),
        ParamDef("mc_mode", "choice", "canonical", ("canonical", "sgc", "off")),
        ParamDef("mc_composition", "text", "Au: 0,25", optional=True, show_if=lambda v, k: str(v.get("mc_mode")) != "off"),
        ParamDef("mc_dmu", "text", "Au: 0", optional=True, show_if=_eq("mc_mode", "sgc")),
        ParamDef("mc_temperatures", "numlist", "1500; 1000; 800; 600; 400; 200", min=1.0, max=20000.0, unit="K",
                 show_if=lambda v, k: str(v.get("mc_mode")) != "off"),
        ParamDef("mc_supercell", "supercell", "auto", show_if=lambda v, k: str(v.get("mc_mode")) != "off"),
        ParamDef("mc_sites", "int", 500, min=8, max=200000, show_if=lambda v, k: str(v.get("mc_mode")) != "off"),
        ParamDef("mc_sweeps", "int", 200, min=10, max=1_000_000, show_if=lambda v, k: str(v.get("mc_mode")) != "off"),
        ParamDef("seed", "int", 0, min=0, max=2**31 - 1),
    ),
    "gcmc": (                                            # the pair check and the largest number of molecules are the program's own (stage 61)
        ParamDef("gcmc_mode", "choice", "isotherm", ("isotherm", "widom")),
        ParamDef("n_insertions", "int", 5000, min=20, max=10_000_000, show_if=_eq("gcmc_mode", "widom")),
        ParamDef("temperature_k", "float", 298.15, min=1.0, max=5000.0, unit="K"),
        ParamDef("n_gases", "choice", "1", ("1", "2", "3", "4"), show_if=_eq("gcmc_mode", "isotherm")),
        ParamDef("molecule", "choice", "water", GCMC_GASES),
        ParamDef("y_1", "float", 50.0, min=0.0001, max=99.9999, unit="%", show_if=_gases(2)),
        ParamDef("molecule_file", "file", "", show_if=_eq("molecule", "file")),
        ParamDef("molecule_2", "choice", "n2", GCMC_GASES, show_if=_gases(2)),
        ParamDef("y_2", "float", 25.0, min=0.0001, max=99.9999, unit="%", show_if=_gases(3)),
        ParamDef("molecule_file_2", "file", "", show_if=_gases(2, "molecule_2")),
        ParamDef("molecule_3", "choice", "ch4", GCMC_GASES, show_if=_gases(3)),
        ParamDef("y_3", "float", 10.0, min=0.0001, max=99.9999, unit="%", show_if=_gases(4)),
        ParamDef("molecule_file_3", "file", "", show_if=_gases(3, "molecule_3")),
        ParamDef("molecule_4", "choice", "h2", GCMC_GASES, show_if=_gases(4)),
        ParamDef("molecule_file_4", "file", "", show_if=_gases(4, "molecule_4")),
        ParamDef("relax_template", "bool", True),
        ParamDef("pressure_kind", "choice", "ideal", ("ideal", "pr", "fugacity"), show_if=_eq("gcmc_mode", "isotherm")),
        ParamDef("pressures_kpa", "numlist", "0,1; 1; 3", min=1e-9, max=1e7, unit="kPa", show_if=_eq("gcmc_mode", "isotherm")),
        ParamDef("pr_kij", "text", "", optional=True, show_if=lambda v, k: _gases(2)(v, k) and str(v.get("pressure_kind")) == "pr"),
        ParamDef("n_equil", "int", 500, min=0, max=10_000_000, show_if=_eq("gcmc_mode", "isotherm")),
        ParamDef("n_prod", "int", 2000, min=1, max=10_000_000, show_if=_eq("gcmc_mode", "isotherm")),
        ParamDef("thin", "int", 20, min=1, max=100000, show_if=_eq("gcmc_mode", "isotherm")),
        ParamDef("exchange_prob", "float", 0.5, min=0.05, max=1.0, show_if=_eq("gcmc_mode", "isotherm")),
        ParamDef("identity_prob", "float", 0.15, min=0.0, max=0.9, show_if=_gases(2)),
        ParamDef("step", "float", 0.3, min=0.01, max=3.0, unit="Å", show_if=_eq("gcmc_mode", "isotherm")),
        ParamDef("rotation_deg", "float", 30.0, min=0.0, max=180.0, unit="°", show_if=_eq("gcmc_mode", "isotherm")),
        ParamDef("min_distance_a", "float", 1.5, min=0.0, max=4.0, unit="Å"),
        ParamDef("region_z_min", "float", 0.0, min=0.0, max=0.99, show_if=lambda v, k: k == "slab"),
        ParamDef("region_z_max", "float", 1.0, min=0.01, max=1.0, show_if=lambda v, k: k == "slab"),
        ParamDef("existing", "choice", "exchangeable", ("exchangeable", "fixed"), show_if=lambda v, k: "water" in gcmc_gas_names(v)),
        ParamDef("framework", "choice", "fixed", ("fixed", "free"), show_if=_eq("gcmc_mode", "isotherm")),
        ParamDef("framework_move_prob", "float", 0.1, min=0.0, max=0.9, show_if=_eq("framework", "free")),
        ParamDef("seed", "int", 0, min=0, max=2**31 - 1),
        ParamDef("uncertainty_model", "choice", "auto", ("auto", "none", "custom")),
        ParamDef("uncertainty_custom", "text", "", optional=True, show_if=_eq("uncertainty_model", "custom")),
        ParamDef("uncertainty_every", "int", 5, min=1, max=100000, show_if=lambda v, k: str(v.get("uncertainty_model")) != "none"),
        ParamDef("uncertainty_threshold", "float", 0.3, min=0.001, max=100.0, unit="eV/Å",
                 show_if=lambda v, k: str(v.get("uncertainty_model")) != "none"),
    ),
    "freq": (
        ParamDef("indices", "choice", "auto", ("auto", "all", "unfixed", "adsorbate", "list")),
        ParamDef("index_list", "text", "", optional=True, show_if=_eq("indices", "list")),
        ParamDef("delta", "float", 0.01, min=0.001, max=0.1, unit="Å"),
        ParamDef("nfree", "choice", "2", ("2", "4")),
        ParamDef("temperature_k", "float", 298.15, min=1.0, max=5000.0, unit="K"),
    ),
    "ir": (
        ParamDef("indices", "choice", "auto", ("auto", "all", "unfixed", "list")),
        ParamDef("index_list", "text", "", optional=True, show_if=_eq("indices", "list")),
        ParamDef("delta", "float", 0.01, min=0.001, max=0.1, unit="Å"),
        ParamDef("width_cm1", "float", 10.0, min=1.0, max=200.0, unit="cm⁻¹"),
    ),
    "phon": (
        ParamDef("supercell", "supercell", "auto"),
        ParamDef("min_length_a", "float", 10.0, min=4.0, max=40.0, unit="Å", show_if=_eq("supercell", "auto")),
        ParamDef("delta", "float", 0.01, min=0.001, max=0.1, unit="Å"),
        ParamDef("npoints", "int", 200, min=20, max=2000),
        ParamDef("dos_mesh", "int", 20, min=4, max=80),
        ParamDef("t_max", "float", 1000.0, min=10.0, max=5000.0, unit="K"),
        ParamDef("t_step", "float", 10.0, min=1.0, max=500.0, unit="K"),
    ),
    "qha": (
        ParamDef("vol_min_pct", "float", -3.0, min=-20.0, max=5.0, unit="%"),
        ParamDef("vol_max_pct", "float", 6.0, min=-5.0, max=40.0, unit="%"),
        ParamDef("points", "int", 7, min=5, max=25),
        ParamDef("qha_shape", "choice", "auto", ("auto", "scale", "relax")),
        ParamDef("fmax", "float", 0.005, min=1e-5, max=0.1, unit="eV/Å"),
        ParamDef("pressure_gpa", "float", 0.0, min=-20.0, max=500.0, unit="GPa"),
        ParamDef("supercell", "supercell", "auto"),
        ParamDef("min_length_a", "float", 10.0, min=4.0, max=40.0, unit="Å", show_if=_eq("supercell", "auto")),
        ParamDef("delta", "float", 0.01, min=0.001, max=0.1, unit="Å"),
        ParamDef("dos_mesh", "int", 20, min=4, max=80),
        ParamDef("temperature_k", "float", 300.0, min=1.0, max=5000.0, unit="K"),
        ParamDef("t_max", "float", 1000.0, min=20.0, max=5000.0, unit="K"),
        ParamDef("t_step", "float", 10.0, min=1.0, max=100.0, unit="K"),
    ),
    "bte": (
        ParamDef("supercell", "supercell", "auto"),
        ParamDef("min_length_a", "float", 8.0, min=4.0, max=40.0, unit="Å", show_if=_eq("supercell", "auto")),
        ParamDef("fc2_length_a", "float", 12.0, min=0.0, max=60.0, unit="Å"),
        ParamDef("pair_cutoff_a", "float", 0.0, min=0.0, max=30.0, unit="Å"),
        ParamDef("delta", "float", 0.03, min=0.001, max=0.2, unit="Å"),
        ParamDef("born_file", "file", "", optional=True),
        ParamDef("bte_solution", "choice", "rta", ("rta", "lbte")),
        ParamDef("q_length_a", "float", 50.0, min=5.0, max=300.0, unit="Å"),
        ParamDef("isotopes", "bool", True),
        ParamDef("grain_um", "float", 0.0, min=0.0, max=1e6, unit="µm"),
        ParamDef("check_cutoff", "bool", True),
        ParamDef("temperature_k", "float", 300.0, min=1.0, max=5000.0, unit="K"),
        ParamDef("t_min", "float", 100.0, min=1.0, max=5000.0, unit="K"),
        ParamDef("t_max", "float", 1000.0, min=10.0, max=5000.0, unit="K"),
        ParamDef("t_step", "float", 50.0, min=1.0, max=500.0, unit="K"),
        ParamDef("max_hours", "float", 24.0, min=0.0, max=1000.0, unit="h"),
    ),
    "neb": (
        ParamDef("initial_file", "file", "", optional=True),          # empty: the loaded structure / the previous step's
        ParamDef("final_file", "file", ""),
        ParamDef("ts_guess_file", "file", "", optional=True),
        ParamDef("n_images", "int", 7, min=1, max=50),
        ParamDef("interpolation", "choice", "idpp", ("idpp", "linear")),
        ParamDef("method", "choice", "ci", ("ci", "neb", "neb_then_ci")),
        ParamDef("k", "float", 0.1, min=0.001, max=10.0, unit="eV/Å²"),
        ParamDef("optimizer", "choice", "FIRE", ("FIRE", "BFGS", "LBFGS", "MDMin", "ODE")),
        ParamDef("tangent", "choice", "improvedtangent", ("improvedtangent", "aseneb", "spline", "string")),
        ParamDef("fmax", "float", 0.05, min=1e-4, max=5.0, unit="eV/Å"),
        ParamDef("steps", "int", 500, min=1, max=100000),
        ParamDef("relax_endpoints", "bool", True),
        ParamDef("endpoint_fmax", "float", 0.02, min=1e-4, max=5.0, unit="eV/Å", show_if=_eq("relax_endpoints", "True")),
        FIX, FIX_VALUE,
        ParamDef("ts_freq_check", "bool", True),
    ),
    "ts": (
        ParamDef("guess_file", "file", "", optional=True),
        ParamDef("fmax", "float", 0.02, min=1e-4, max=5.0, unit="eV/Å"),
        ParamDef("steps", "int", 500, min=1, max=100000),
        ParamDef("displacement", "float", 0.05, min=0.001, max=1.0, unit="Å"),
        FIX, FIX_VALUE,
        ParamDef("ts_freq_check", "bool", True),
    ),
    "ads": (
        ParamDef("adsorbate", "choice", "O", ADSORBATES),
        ParamDef("adsorbate_file", "file", "", show_if=_eq("adsorbate", "file")),
        ParamDef("height_a", "float", 2.0, min=0.5, max=5.0, unit="Å"),
        ParamDef("site_types", "choice", "all", ("all", "top", "bridge", "hollow")),
        ParamDef("max_sites", "int", 6, min=1, max=50),
        ParamDef("selected_sites", "text", "", optional=True),  # "label;label" chosen on the input screen; empty = automatic
        ParamDef("reference", "choice", "auto", ("auto", "custom")),
        ParamDef("ref_energy", "float", 0.0, unit="eV", show_if=_eq("reference", "custom")),
        ParamDef("hkl", "hkl", "1,1,1", show_if=_kind("bulk")),
        ParamDef("layers", "int", 4, min=1, max=30, show_if=_kind("bulk")),
        ParamDef("vacuum_a", "float", 12.0, min=4.0, max=50.0, unit="Å", show_if=_kind("bulk")),
        ParamDef("repeat", "grid", "2x2", show_if=_kind("bulk")),
        FIX, FIX_VALUE,
        ParamDef("fmax", "float", 0.03, min=1e-4, max=5.0, unit="eV/Å"),
        ParamDef("steps", "int", 400, min=1, max=100000),
    ),
    "surf": (
        ParamDef("hkl", "hkl", "1,1,1", show_if=_kind("bulk")),
        ParamDef("layers", "int", 6, min=2, max=40, show_if=_kind("bulk")),
        ParamDef("vacuum_a", "float", 12.0, min=4.0, max=50.0, unit="Å", show_if=_kind("bulk")),
        ParamDef("bulk_file", "file", "", show_if=_kind("slab")),
        ParamDef("relax_slab", "bool", True),
        ParamDef("fmax", "float", 0.03, min=1e-4, max=5.0, unit="eV/Å"),
    ),
    "hull": (
        ParamDef("relax", "bool", True),
        ParamDef("refs", "choice", "elements", ("elements", "folder")),
        ParamDef("ref_dir", "file", "", show_if=_eq("refs", "folder")),
        ParamDef("relax_refs", "bool", True),
        ParamDef("fmax", "float", 0.02, min=1e-4, max=5.0, unit="eV/Å"),
        ParamDef("steps", "int", 500, min=1, max=100000),
    ),
    "defect": (
        ParamDef("host_file", "file", "", optional=True),
        ParamDef("mu_mode", "choice", "elements", ("elements", "folder", "custom")),
        ParamDef("ref_dir", "file", "", show_if=_eq("mu_mode", "folder")),
        ParamDef("mu_text", "text", "", optional=True, show_if=_eq("mu_mode", "custom")),
        ParamDef("relax", "bool", True),
        ParamDef("fmax", "float", 0.03, min=1e-4, max=5.0, unit="eV/Å"),
        ParamDef("steps", "int", 500, min=1, max=100000),
    ),
    "vac": (
        ParamDef("index", "int", 1, min=1),
        ParamDef("supercell", "supercell", "1x1x1"),
        ParamDef("mu", "choice", "auto", ("auto", "custom")),
        ParamDef("mu_value", "float", 0.0, unit="eV", show_if=_eq("mu", "custom")),
        ParamDef("relax", "bool", True),
        ParamDef("fmax", "float", 0.03, min=1e-4, max=5.0, unit="eV/Å"),
    ),
}


def params_for(calc_id: str, analyses: list[str] | tuple = ()) -> tuple[ParamDef, ...]:
    out = list(PARAMS.get(calc_id, ()))
    for a in analyses:
        out.extend(_ANALYSIS.get(a, ()))
    return tuple(out)


def defaults_for(calc_id: str, analyses: list[str] | tuple = ()) -> dict[str, Any]:
    out = {p.name: p.default for p in params_for(calc_id, analyses)}
    if calc_id == "nvt" and "msd" in analyses:
        out["thermostat"] = "bussi"  # Langevin's friction makes the diffusion coefficient too small
    return out


def coerce(p: ParamDef, value: Any) -> Any:
    """Convert a value from the dialog (often a string) to its proper type."""
    if p.kind == "bool":
        return value if isinstance(value, bool) else str(value).strip().lower() in ("true", "1", "yes", "evet")
    if p.kind == "int":
        return int(round(float(str(value).replace(",", "."))))
    if p.kind == "float":
        s = str(value).strip().replace(",", ".")
        return float(s) if s else p.default
    return str(value).strip() if value is not None else ""


def validate_params(calc_id: str, values: dict, kind: str, analyses: list[str] | tuple = ()) -> list[tuple[str, str]]:
    """Return [(param name, error key)] for visible parameters."""
    errors = []
    merged = dict(defaults_for(calc_id, analyses))
    merged.update(values or {})
    str_vals = {k: str(v) for k, v in merged.items()}
    for p in params_for(calc_id, analyses):
        if not p.visible(str_vals, kind):
            continue
        err = p.validate(merged.get(p.name, p.default))
        if err:
            errors.append((p.name, err))
    return errors
