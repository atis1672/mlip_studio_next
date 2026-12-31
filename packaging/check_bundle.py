"""Checks a built PyInstaller package before it is turned into an installer.

    python packaging/check_bundle.py [dist/MLIPStudioNext] [build/mlip_studio]

It looks for what the program needs at run time but PyInstaller cannot see by itself: ASE's file-format modules (loaded by name),
the worker scripts (started as separate processes) and the Active Learning modules the self-tests use. Exit code 1 lists what is missing.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bundle_licenses import missing as _missing_licences  # noqa: E402

REQUIRED_MODULES = [
    "core.structure.crystal", "spglib.spg", "core.structure.molecule", "rdkit.Chem", "rdkit.Geometry", "core.bundle_test", "ase.io.xsd", "ase.io.extxyz", "ase.io.cif", "ase.io.vasp", "ase.io.espresso", "ase.io.xyz",
    "active_learning.gui", "active_learning.backends", "active_learning.engine",
    "active_learning.selfcheck", "active_learning.guicheck", "active_learning.castep_io", "active_learning.report",
    "scipy.special", "scipy.integrate",
]
# al_worker.py is a data file, not a module: it is checked under REQUIRED_FILES
REQUIRED_FILES = ["active_learning/al_worker.py", "services/calculators/mlip_worker.py", "services/i18n/decimals.py", "ACTIVE_LEARNING.md", "LICENSE"]
# RDKit's compiled parts (molecule sketcher): in a list of their own, because their names end differently on every system
REQUIRED_COMPILED = ["rdkit/Chem/rdchem*", "rdkit/Chem/rdDepictor*", "rdkit/Chem/rdDistGeom*", "rdkit/Chem/rdForceFieldHelpers*"]
REQUIRED_EXES = ["MLIP Workbench.exe", "MLIP Workbench (console).exe",
                 "MLIP Active Learning Studio.exe", "MLIP Active Learning Studio (console).exe"]
# the physics laboratories moved to Physics Campus (stage 53): their programs must not come back into the bundle
GONE = ["Particle Lab.exe", "Optics Lab.exe", "PARTICLE_LAB.md", "OPTICS_LAB.md"]


def _find(dist: Path, rel: str) -> bool:
    return any((base / rel).exists() for base in (dist, dist / "_internal"))


def check(dist, build) -> list[str]:
    """Return a list of problems; empty when the package has everything."""
    dist, build = Path(dist), Path(build)
    problems: list[str] = []
    if not dist.is_dir():
        return [f"package folder not found: {dist}"]
    if sys.platform.startswith("win") or any(dist.glob("*.exe")):
        problems += [f"missing program: {e}" for e in REQUIRED_EXES if not (dist / e).exists()]
    problems += [f"missing file in the package: {f}" for f in REQUIRED_FILES if not _find(dist, f)]
    problems += [f"left over from the laboratories (now Physics Campus): {g}" for g in GONE if _find(dist, g)]
    problems += [f"compiled module not bundled: {g}" for g in REQUIRED_COMPILED if not any(any(base.glob(g)) for base in (dist, dist / "_internal"))]
    if sys.platform.startswith("win") and not any((dist / "_internal").glob("rdkit.libs/RDKitForceFieldHelpers*.dll")):
        problems.append("RDKit's DLLs are missing (rdkit.libs)")
    problems += [f"licence text not in the package: {n}" for n in _missing_licences(dist)]
    tocs = sorted(build.glob("PYZ-*.toc")) if build.is_dir() else []
    if not tocs:
        problems.append(f"no PYZ-*.toc found in {build}, cannot list the bundled modules")
    else:
        text = "\n".join(t.read_text(encoding="utf-8", errors="replace") for t in tocs)
        problems += [f"module not bundled: {m}" for m in REQUIRED_MODULES if f"'{m}'" not in text]
    return problems


def main(argv) -> int:
    root = Path(__file__).resolve().parents[1]
    dist = Path(argv[0]) if argv else root / "dist" / "MLIPStudioNext"
    build = Path(argv[1]) if len(argv) > 1 else root / "build" / "mlip_studio"
    problems = check(dist, build)
    for p in problems:
        print("MISSING:", p)
    print("bundle check FAILED" if problems else "bundle check OK")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
