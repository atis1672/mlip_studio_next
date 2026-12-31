import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def selftest() -> int:
    """Checks, without a window, that the program can do what a whole round needs: build a pool, save and reload it (.extxyz),
    run the Demo committee, select, write CASTEP inputs, import (simulated) CASTEP outputs, fine-tune, close the round and write
    the report, and read/write a CIF. The release workflow runs this on the built Windows program so a missing file-format
    module or a worker that cannot start is caught before a release, not by a user."""
    import traceback
    try:
        from ase.io import read, write
        from active_learning.selfcheck import run_demo_round
        result = run_demo_round(log=print)
        from active_learning.pool import load_pool
        root = Path(result["root"])
        cif = root / "check.cif"
        write(str(cif), load_pool(root / "pool" / "pool.extxyz")[0], format="cif")
        if not len(read(str(cif))):
            raise RuntimeError("CIF round trip failed")
        print("selftest OK")
        return 0
    except Exception:
        traceback.print_exc()
        print("selftest FAILED")
        return 1


def guitest() -> int:
    """Opens the real window and presses its buttons through a whole demo round (needs a display); see active_learning/guicheck.py."""
    import traceback
    try:
        from active_learning.guicheck import run_gui_check
        run_gui_check(log=print)
        print("guitest OK")
        return 0
    except Exception:
        traceback.print_exc()
        print("guitest FAILED")
        return 1


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):                                # a Windows console (cp1254) cannot show R̂ or ≈: "?" instead of a failed step
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(errors="replace")
    if "--version" in sys.argv[1:]:
        from core.version import __version__
        print(__version__)
        sys.exit(0)
    if "--selftest" in sys.argv[1:]:
        sys.exit(selftest())
    if "--guitest" in sys.argv[1:]:
        sys.exit(guitest())
    from core.app_icon import set_taskbar_identity
    set_taskbar_identity()
    from active_learning.gui import main
    argv = sys.argv[1:]
    main(project=argv[argv.index("--project") + 1] if "--project" in argv and argv.index("--project") + 1 < len(argv) else None,
         demo="--demo" in argv)
