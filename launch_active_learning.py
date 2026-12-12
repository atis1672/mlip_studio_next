import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def selftest() -> int:
    """Checks, without a window, that the program can do what the first steps need: build a pool, save and reload it (.extxyz),
    run the Demo committee, and read/write a CIF. The release workflow runs this on the built Windows program so a missing file-format module is caught
    before a release, not by a user."""
    import tempfile
    import traceback
    try:
        from ase.io import read, write
        from active_learning import demo
        from active_learning.backends import ModelBackend
        from active_learning.engine import ALSession
        from active_learning.finetune import DemoFineTuner
        from active_learning.project import ALProject
        root = Path(tempfile.mkdtemp(prefix="mlip_al_selftest_")) / "p"
        session = ALSession(ALProject.create(root, "selftest"), ModelBackend(python_override=sys.executable), DemoFineTuner(), lang="en")
        added = session.add_structures(demo.make_pool(8))["added"]
        if len(added) != 8:
            raise RuntimeError(f"expected 8 structures in the pool, got {len(added)}")
        again = ALSession(ALProject.open(root), ModelBackend(python_override=sys.executable), DemoFineTuner(), lang="en")
        if len(again.pool()) != 8:
            raise RuntimeError("the saved pool could not be read back")
        again.set_committee(demo.members_for_round(1))
        found = again.run_committee()          # runs the model worker: in the packaged program that must not open a second window
        if len(found["ids"]) != 8:
            raise RuntimeError(f"the committee should have scored 8 structures, got {len(found['ids'])}")
        cif = root / "check.cif"
        write(str(cif), again.pool()[0], format="cif")
        if not len(read(str(cif))):
            raise RuntimeError("CIF round trip failed")
        print("selftest OK")
        return 0
    except Exception:
        traceback.print_exc()
        print("selftest FAILED")
        return 1


if __name__ == "__main__":
    if "--selftest" in sys.argv[1:]:
        sys.exit(selftest())
    from active_learning.gui import main
    main()
