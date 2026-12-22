"""Tests for the CASTEP runner with a fake start script (no CASTEP needed)."""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import os, sys, tempfile, textwrap, time, threading
from pathlib import Path
PROJ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJ))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
from active_learning import demo, dft_runner as R
from active_learning.castep_io import write_job
from active_learning.profile import DFTProfile
from ase.build import bulk

results = []
def check(name, cond, extra=""):
    results.append((name, bool(cond))); print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))

tmp = Path(tempfile.mkdtemp())
fake = tmp / "fake castep.py"          # a space in the name on purpose
fake.write_text(textwrap.dedent(f'''
    import sys, time, os
    sys.path.insert(0, r"{PROJ}")
    from ase.io import read
    from active_learning import demo
    seed = sys.argv[-1]
    mode = os.environ.get("FAKE_MODE", "ok")
    if mode == "slow":
        time.sleep(30)
    atoms = read(seed + ".cif")
    if mode == "crash":
        sys.exit(3)
    demo.write_fake_castep(atoms, ".", seed, converged=(mode != "noconv"))
'''), encoding="utf-8")

# the template is split on whitespace, so the fake script path (with a space) is given as the {script} value
PY = sys.executable
# a launcher without spaces that starts the fake script
if sys.platform.startswith("win"):
    launch = tmp / "launch.bat"
    launch.write_text(f'@echo off\r\n"{PY}" "{fake}" %*\r\n', encoding="utf-8")
else:
    launch = tmp / "launch.sh"
    launch.write_text(f'#!/bin/sh\nexec "{PY}" "{fake}" "$@"\n', encoding="utf-8")
    os.chmod(launch, 0o755)

cmd = R.build_command("/a b/RunCASTEP.bat", "s000001", 8)
check("command: path with space stays one argument", cmd == ["/a b/RunCASTEP.bat", "-np", "8", "s000001"], cmd)
check("command: cores at least 1", R.build_command("x", "s1", 0)[2] == "1")
for bad in ("a b", "s1;rm", 's"1'):
    try: R.build_command("x", bad); check("bad seed rejected " + bad, False)
    except R.DFTRunError: check("bad seed rejected " + bad, True)
try: R.build_command("", "s1"); check("empty script rejected", False)
except R.DFTRunError: check("empty script rejected", True)

atoms = bulk("Cu", cubic=True).repeat((2, 1, 1)); atoms.rattle(0.05, seed=1)
root = tmp / "castep"
for sid in ("s000001", "s000002", "s000003"):
    write_job(atoms, root / sid, sid, DFTProfile())

log = []
res = R.run_batch(root, ["s000001", "s000002"], str(launch), 2, cancel=lambda: False, log=log.append)
check("two structures finished", [r.status for r in res] == ["done", "done"], [(r.status, r.reasons) for r in res])
check("outputs are valid", all(R.valid_output_exists(root / s, s) for s in ("s000001", "s000002")))
res = R.run_batch(root, ["s000001", "s000002", "s000003"], str(launch), 2, log=log.append)
check("resume skips finished, runs the rest", [r.status for r in res] == ["skipped", "skipped", "done"], [r.status for r in res])
check("log lines written", len(log) >= 4)

# failures do not stop the batch
for sid in ("s000004", "s000005"):
    write_job(atoms, root / sid, sid, DFTProfile())
os.environ["FAKE_MODE"] = "crash"
res = R.run_batch(root, ["s000004", "s000005"], str(launch), 1)
check("crash: both reported failed, batch went on", [r.status for r in res] == ["failed", "failed"] and "exit code 3" in res[0].reasons[0], [(r.status, r.reasons) for r in res])
os.environ["FAKE_MODE"] = "noconv"
write_job(atoms, root / "s000006", "s000006", DFTProfile())
res = R.run_batch(root, ["s000006"], str(launch), 1)
check("not converged is a failure with the reason", res[0].status == "failed" and any("converge" in x for x in res[0].reasons), res[0].reasons)

# cancel kills the child, and only that
os.environ["FAKE_MODE"] = "slow"
write_job(atoms, root / "s000007", "s000007", DFTProfile())
flag = {"stop": False}
threading.Timer(1.5, lambda: flag.__setitem__("stop", True)).start()
t0 = time.time()
res = R.run_batch(root, ["s000007"], str(launch), 1, cancel=lambda: flag["stop"])
check("cancel returns quickly with status cancelled", res[0].status == "cancelled" and time.time() - t0 < 15, (res[0].status, time.time() - t0))
os.environ["FAKE_MODE"] = "ok"

# time limit
os.environ["FAKE_MODE"] = "slow"
r = R.run_one(root / "s000007", "s000007", str(launch), 1, timeout=1.5)
check("time limit stops the run", r.status == "failed" and "time limit" in r.reasons[0], r.reasons)
os.environ["FAKE_MODE"] = "ok"

# missing inputs, missing script
r = R.run_one(tmp / "nowhere", "s9", str(launch))
check("missing inputs reported", r.status == "failed" and "not found" in r.reasons[0])
r = R.run_one(root / "s000001", "s000001", str(tmp / "no_such_script"))
check("missing script reported", r.status == "failed" and "could not start" in r.reasons[0], r.reasons)

check("estimate: none before a measurement", R.remaining_estimate([], 3) is None and R.remaining_estimate([0], 3) is None)
check("estimate: mean x remaining", abs(R.remaining_estimate([10, 20], 4) - 60) < 1e-9)
check("find script returns str or None", R.find_castep_script() is None or isinstance(R.find_castep_script(), str))

failed = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
sys.exit(1 if failed else 0)
