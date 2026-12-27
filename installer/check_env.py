"""Import check used by the installer.

Runs inside one environment and tries the same imports the application uses.
Exit codes: 0 = OK, 1 = import error, 3 = PyTorch DLL could not be loaded
(on Windows this almost always means the Microsoft Visual C++ Redistributable
is missing or a restart is pending).

Usage: python check_env.py <gui|cli|mace|orb|sevenn|mattersim|chgnet|icet> [project_dir]
"""

from __future__ import annotations

import sys
import traceback


def _check_gui(project_dir: str | None) -> str:
    import tkinter  # noqa: F401
    import numpy  # noqa: F401
    import matplotlib  # noqa: F401
    import ase  # noqa: F401
    from ase.neighborlist import NeighborList  # noqa: F401

    if project_dir:
        sys.path.insert(0, project_dir)
        import ui.main_window  # noqa: F401
        import ui.workbench.workbench_window  # noqa: F401
    return "GUI modules OK"


def _check_cli(project_dir: str | None) -> str:
    """The command line of Active Learning (cluster use): ASE, NumPy, SciPy, no Tkinter."""
    import numpy  # noqa: F401
    import scipy  # noqa: F401
    import ase  # noqa: F401

    if project_dir:
        sys.path.insert(0, project_dir)
        import active_learning.cli  # noqa: F401
        import active_learning.hpc  # noqa: F401
        import active_learning.vasp_io  # noqa: F401
    return f"ase {ase.__version__}, numpy {numpy.__version__}, scipy {scipy.__version__}"


def _check_model(key: str) -> str:
    import torch

    if key == "mace":
        from mace.calculators import mace_mp, mace_off  # noqa: F401
        from mace.calculators import mace_polar  # noqa: F401
    elif key == "orb":
        from orb_models.forcefield import pretrained  # noqa: F401
        try:
            from orb_models.forcefield.inference.calculator import ORBCalculator  # noqa: F401
        except ImportError:
            from orb_models.forcefield.calculator import ORBCalculator  # noqa: F401
    elif key == "sevenn":
        try:
            from sevenn.calculator import SevenNetCalculator  # noqa: F401
        except ImportError:
            from sevenn.sevennet_calculator import SevenNetCalculator  # noqa: F401
    elif key == "mattersim":
        from mattersim.forcefield import MatterSimCalculator  # noqa: F401
    elif key == "chgnet":
        from chgnet.model import CHGNet  # noqa: F401
        from chgnet.model.dynamics import CHGNetCalculator  # noqa: F401
    else:
        raise SystemExit(f"unknown environment key: {key}")

    import ase  # noqa: F401
    import spglib  # noqa: F401
    from phono3py import Phono3py  # noqa: F401  (thermal conductivity, stage 69)
    return f"torch {torch.__version__}"


def _check_icet() -> str:
    """The optional cluster-expansion environment (no torch)."""
    import icet
    import mchammer  # noqa: F401
    import trainstation  # noqa: F401
    from icet.tools import enumerate_structures  # noqa: F401
    from mchammer.ensembles import CanonicalEnsemble  # noqa: F401

    return f"icet {icet.__version__}"


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    key = sys.argv[1]
    project_dir = sys.argv[2] if len(sys.argv) > 2 else None
    try:
        info = (_check_gui(project_dir) if key == "gui" else _check_cli(project_dir) if key == "cli"
                else _check_icet() if key == "icet" else _check_model(key))
    except OSError as exc:
        traceback.print_exc()
        text = str(exc)
        if "WinError 126" in text or "WinError 127" in text or ".dll" in text.lower():
            print("CHECK_RESULT=VCRUNTIME")
            return 3
        print("CHECK_RESULT=ERROR")
        return 1
    except Exception:
        traceback.print_exc()
        print("CHECK_RESULT=ERROR")
        return 1
    print(f"CHECK_RESULT=OK ({info})")
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):                                # a Windows console (cp1254) cannot show R̂ or ≈: "?" instead of a failed step
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(errors="replace")
    sys.exit(main())
