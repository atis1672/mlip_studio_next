"""Calls the user's own CASTEP and reads the result: the program is a manager, it ships no DFT engine.

Tested route (Materials Studio 17.1, Windows): ``<MS>\\etc\\CASTEP\\bin\\RunCASTEP.bat -np <cores> <seed>``, started once per
structure inside that structure's folder. Several seeds in one call would be continuation runs that share one .check file,
so this module never does that. Other installations use ``command_template`` (placeholders {script} {np} {seed}).

No tkinter here. ``run_batch`` is meant for a background thread: it takes a ``cancel`` callable and a ``log`` callable.
"""
from __future__ import annotations

import glob
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from active_learning.castep_io import parse_castep, scan_text

DEFAULT_TEMPLATE = "{script} -np {np} {seed}"
_WIN = sys.platform.startswith("win")


class DFTRunError(RuntimeError):
    pass


def find_castep_script() -> str | None:
    """Looks for a CASTEP start script in the usual places. Returns None when nothing is found (the user then picks it)."""
    env = os.environ.get("MLIP_AL_CASTEP")
    if env and Path(env).exists():
        return env
    found: list[str] = []
    if _WIN:
        for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), r"C:\Program Files (x86)", r"C:\Program Files"):
            if base:
                found += glob.glob(str(Path(base) / "BIOVIA" / "Materials Studio *" / "etc" / "CASTEP" / "bin" / "RunCASTEP.bat"))
    for name in ("RunCASTEP.sh", "RunCastep.sh", "castep.mpi", "castep"):
        p = shutil.which(name)
        if p:
            found.append(p)
    if not found:
        return None
    return sorted(dict.fromkeys(found))[-1]       # the newest-looking Materials Studio folder sorts last


def build_command(script: str, seed: str, n_cores: int = 1, template: str = DEFAULT_TEMPLATE) -> list:
    """Splits the template first and fills the placeholders per token, so a path with spaces stays one argument."""
    if not script:
        raise DFTRunError("no CASTEP start script is set")
    if not seed or any(c in seed for c in ' "\'&|<>^%;'):
        raise DFTRunError(f"unusable structure name: {seed!r}")
    cores = max(1, int(n_cores))
    return [tok.replace("{script}", str(script)).replace("{np}", str(cores)).replace("{seed}", seed) for tok in template.split()]


@dataclass
class RunResult:
    seed: str
    ok: bool
    status: str                       # "done" | "skipped" | "failed" | "cancelled"
    seconds: float = 0.0
    reasons: list = field(default_factory=list)


def valid_output_exists(folder, seed: str) -> bool:
    f = Path(folder) / f"{seed}.castep"
    if not f.exists():
        return False
    try:
        return parse_castep(f).ok
    except Exception:
        return False


def _kill_tree(proc: subprocess.Popen) -> None:
    """Stops only the process this module started (and its children)."""
    try:
        if _WIN:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False, timeout=15)
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except (OSError, ProcessLookupError, subprocess.TimeoutExpired):   # taskkill itself can hang on a restricted computer: go on to kill()
        pass
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
        except OSError:
            pass


def _validate_full(path):
    r = parse_castep(path)
    return r


def _validate_normal_end(path):
    info = scan_text(Path(path).read_text(encoding="utf-8", errors="replace"))
    ok = info["normal_end"] and not info["negative_flags"]
    return type("V", (), {"ok": ok, "reasons": [] if ok else ["no normal end in the .castep file or SCF not converged"]})()


def run_one(folder, seed: str, script: str, n_cores: int = 1, template: str = DEFAULT_TEMPLATE,
            cancel=lambda: False, log=lambda s: None, poll: float = 0.5, timeout: float | None = None,
            validate=None) -> RunResult:
    folder = Path(folder)
    cmd = build_command(script, seed, n_cores, template)
    if not (folder / f"{seed}.cell").exists() or not (folder / f"{seed}.param").exists():
        return RunResult(seed, False, "failed", reasons=[f"{seed}.cell / {seed}.param not found in {folder}"])
    t0 = time.time()
    kw: dict = dict(cwd=str(folder), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if _WIN:
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kw["start_new_session"] = True
    try:
        proc = subprocess.Popen(cmd, **kw)
    except OSError as exc:
        return RunResult(seed, False, "failed", reasons=[f"could not start: {exc}"])
    out_lines: list = []
    import threading

    def _drain():
        for line in proc.stdout:               # keep the pipe empty so the child never blocks
            out_lines.append(line.decode("utf-8", "replace").rstrip())
    th = threading.Thread(target=_drain, daemon=True)
    th.start()
    cancelled = False
    while proc.poll() is None:
        if cancel():
            cancelled = True
            _kill_tree(proc)
            break
        if timeout and time.time() - t0 > timeout:
            _kill_tree(proc)
            th.join(2)
            return RunResult(seed, False, "failed", time.time() - t0, [f"stopped after {timeout:.0f} s (time limit)"])
        time.sleep(poll)
    th.join(5)
    dt = time.time() - t0
    if cancelled:
        return RunResult(seed, False, "cancelled", dt)
    out = folder / f"{seed}.castep"
    res = (validate or _validate_full)(out) if out.exists() else None
    if res is None:
        tail = " | ".join(out_lines[-3:])
        return RunResult(seed, False, "failed", dt, [f"exit code {proc.returncode}, no {seed}.castep was written" + (f" ({tail})" if tail else "")])
    if not res.ok:
        return RunResult(seed, False, "failed", dt, list(res.reasons))
    return RunResult(seed, True, "done", dt)


def run_batch(castep_root, seeds, script: str, n_cores: int = 1, template: str = DEFAULT_TEMPLATE,
              cancel=lambda: False, log=lambda s: None, on_result=lambda r: None, skip_done: bool = True,
              time_limit: float | None = None) -> list:
    """One structure after the other (in the order given). Finished structures with a valid .castep are skipped, so a
    stopped batch resumes. A failed structure does not stop the rest."""
    root = Path(castep_root)
    results = []
    todo = list(seeds)
    for k, seed in enumerate(todo, start=1):
        if cancel():
            results.append(RunResult(seed, False, "cancelled"))
            break
        folder = root / seed
        if skip_done and valid_output_exists(folder, seed):
            r = RunResult(seed, True, "skipped")
            log(f"[{k}/{len(todo)}] {seed}: already has a valid .castep, skipped")
        else:
            log(f"[{k}/{len(todo)}] {seed}: CASTEP started ({max(1, int(n_cores))} core(s))")
            r = run_one(folder, seed, script, n_cores, template, cancel=cancel, log=log, timeout=time_limit)
            log(f"[{k}/{len(todo)}] {seed}: {r.status} in {r.seconds:.0f} s" + ("" if r.ok else " - " + "; ".join(r.reasons)))
        results.append(r)
        on_result(r)
        if r.status == "cancelled":
            break
    return results


def remaining_estimate(done_seconds: list, n_left: int):
    """Mean of the measured runs times the number left; None until one run is measured (no invented numbers)."""
    done = [s for s in done_seconds if s and s > 0]
    if not done or n_left <= 0:
        return None
    return sum(done) / len(done) * n_left


SI_CELL = """%BLOCK LATTICE_CART
 0.0 2.715 2.715
 2.715 0.0 2.715
 2.715 2.715 0.0
%ENDBLOCK LATTICE_CART
%BLOCK POSITIONS_FRAC
 Si 0.00 0.00 0.00
 Si 0.25 0.25 0.25
%ENDBLOCK POSITIONS_FRAC
KPOINTS_MP_GRID 2 2 2
"""
SI_PARAM = """TASK : SinglePoint
XC_FUNCTIONAL : PBE
CUT_OFF_ENERGY : 200
CALCULATE_STRESS : true
"""


def selftest(script: str, n_cores: int = 1, template: str = DEFAULT_TEMPLATE, cancel=lambda: False, keep=None) -> RunResult:
    """Runs a 2-atom silicon single point (about 5 s on the tested machine) in a temporary folder and checks that CASTEP
    finished normally. Proves the start script and the licence work, nothing about the user's own systems."""
    base = Path(keep) if keep else Path(tempfile.mkdtemp(prefix="mlip_al_castep_test_"))
    folder = base / "si"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "si.cell").write_text(SI_CELL, encoding="utf-8")
    (folder / "si.param").write_text(SI_PARAM, encoding="utf-8")
    r = run_one(folder, "si", script, n_cores, template, cancel=cancel, timeout=300, validate=_validate_normal_end)
    if not keep:
        shutil.rmtree(base, ignore_errors=True)
    return r
