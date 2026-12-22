"""Structure and trajectory analysis for any system: crystal, liquid, molecule, surface, framework, glass, alloy.

trajectory.py reads files and knows the time between frames; the analyses are in structure.py, dynamics.py and local.py and register
themselves in base.REGISTRY; templates.py holds ready sets of analyses for common topics; runner.py runs a set and writes the report.
No window and no model environment is needed: numpy, scipy and ase only."""
from core.analysis import dynamics, local, structure  # noqa: F401  (fills the registry)
from core.analysis.base import REGISTRY, AnalysisError, Cancelled, Plot, Result, Table  # noqa: F401

_ORDER = ("summary", "species", "bonds", "coordination", "angles", "rdf", "hbonds", "diffusion", "residence", "vdos", "drift", "polyhedra", "crystal", "order", "defects",
          "layers", "profile", "network")
for _k in _ORDER:                                                      # the order in lists; a new one lands at the end
    REGISTRY[_k] = REGISTRY.pop(_k)
