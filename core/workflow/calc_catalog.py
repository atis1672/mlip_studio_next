"""The calculations the program offers, in interface order."""
from __future__ import annotations

from dataclasses import dataclass

CATEGORIES = ("basic", "mechanics", "dynamics", "trajectory", "sampling", "vibrations", "reaction", "surface", "model", "development")


@dataclass(frozen=True)
class CalcDef:
    id: str
    category: str
    role: str = "step"  # step | analysis (of an MD trajectory) | extra (saved with every step) | separate
    produces_structure: bool = False
    implemented: bool = True
    has_settings: bool = True


CALCS: tuple[CalcDef, ...] = (
    CalcDef("sp", "basic", has_settings=False),
    CalcDef("opt", "basic", produces_structure=True),
    CalcDef("cell", "basic", produces_structure=True),
    CalcDef("hull", "basic"),
    CalcDef("eos", "mechanics"),
    CalcDef("elastic", "mechanics"),
    CalcDef("nve", "dynamics", produces_structure=True),
    CalcDef("nvt", "dynamics", produces_structure=True),
    CalcDef("npt", "dynamics", produces_structure=True),
    CalcDef("mc", "sampling"),
    CalcDef("gcmc", "sampling"),
    CalcDef("ce", "sampling"),
    CalcDef("msd", "trajectory", role="analysis"),
    CalcDef("rdf", "trajectory", role="analysis"),
    CalcDef("freq", "vibrations"),
    CalcDef("phon", "vibrations"),
    CalcDef("qha", "vibrations"),
    CalcDef("bte", "vibrations", implemented=False),
    CalcDef("ir", "vibrations"),
    CalcDef("neb", "reaction", produces_structure=True),
    CalcDef("ts", "reaction", produces_structure=True),
    CalcDef("ads", "surface", produces_structure=True),
    CalcDef("surf", "surface"),
    CalcDef("vac", "surface"),
    CalcDef("defect", "surface"),
    CalcDef("mag", "model", role="extra", has_settings=False),
    CalcDef("dip", "model", role="extra", has_settings=False),
    CalcDef("unc", "model", role="extra", has_settings=False),
    CalcDef("ft", "development", role="separate", implemented=False),
)

CALC_BY_ID = {c.id: c for c in CALCS}

# Order in which selected steps run. Structure-producing steps hand their
# structure on to the steps after them when chaining is on.
RUN_ORDER = ("cell", "opt", "sp", "hull", "eos", "elastic", "phon", "qha", "bte", "ads", "surf", "vac", "defect",
             "neb", "ts", "freq", "ir", "npt", "nvt", "nve", "mc", "gcmc", "ce")
MD_STEPS = ("npt", "nvt", "nve")
ANALYSES = ("msd", "rdf")
EXTRAS = ("mag", "dip", "unc")

PRESETS: dict[str, tuple[str, ...]] = {
    "preset_crystal": ("cell", "eos", "elastic", "phon"),
    "preset_surface": ("ads", "freq"),
    "preset_md": ("cell", "npt", "nvt", "msd", "rdf"),
    "preset_reaction": ("neb", "ts", "freq"),
}
