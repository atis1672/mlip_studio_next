"""Particle Lab: nuclei, particles through matter, collisions and decays, an accelerator ring, a hit on a crystal atom.

    python launch_particle_lab.py [--page nuclear|matter|events|ring|crystal] [--selftest | --guitest | --version]"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _check(fn, name) -> int:
    import traceback
    try:
        fn(log=print)
        print(f"{name} OK")
        return 0
    except Exception:
        traceback.print_exc()
        print(f"{name} FAILED")
        return 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")      # a cp1254 console cannot show every letter
    argv = sys.argv[1:]
    if "--version" in argv:
        from lab_common.version import __version__
        print(__version__)
        sys.exit(0)
    if "--selftest" in argv:
        from particle_lab.selfcheck import run_physics_check
        sys.exit(_check(run_physics_check, "selftest"))
    if "--guitest" in argv:
        from particle_lab.selfcheck import run_window_check
        sys.exit(_check(run_window_check, "guitest"))
    from particle_lab.gui import main
    main(argv[argv.index("--page") + 1] if "--page" in argv and argv.index("--page") + 1 < len(argv) else "nuclear")
