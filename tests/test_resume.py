"""Resuming a calculation that stopped halfway (plan stage 25).

Worker part: an EMT workflow (single point -> relaxation -> EOS) is killed on purpose in the middle of the
relaxation, then started again with "resume": the single point is kept as it was, the relaxation goes on from its
last checkpoint, the EOS runs, and the resume folder is removed at the end. Needs only ASE.

The window part (the job list saved in the project, the question at start, "Resume" in the jobs menu) is in
tests/test_job_files.py style below and needs Tk and a display; it is skipped without one.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import json, os, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
WORKER = ROOT / "services/calculators/mlip_worker.py"
PY = sys.executable

from ase.build import bulk
from ase.io import read, write

results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


def run(spec, d):
    sp, out = d / "spec.json", d / "out.json"
    if out.exists():
        out.unlink()
    sp.write_text(json.dumps(spec), encoding="utf-8")
    p = subprocess.run([PY, "-u", str(WORKER), str(sp), str(out)], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=900)
    data = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
    return p, data


tmp = Path(tempfile.mkdtemp(prefix="resume_"))
cu = bulk("Cu", "fcc", a=3.70, cubic=True).repeat((2, 2, 2))
cu.rattle(0.12, seed=4)
cu_p = tmp / "Cu32.extxyz"
write(cu_p, cu)
S = lambda i, **p: {"id": i, "params": p}
run_dir = tmp / "Runs" / "JOB_WF_001"
spec = {"structure_path": str(cu_p), "output_dir": str(run_dir), "model_family": "EMT", "model_variant": "",
        "device": "cpu", "lang": "en", "chain": True, "on_fail": "skip",
        "steps": [S("sp"), S("cell", optimizer="FIRE", fmax=0.005, steps=600), S("eos", points=5)],
        "test_interrupt_after_opt_steps": 12}

# ---- 1. the first run dies in the middle of the relaxation ---------------------------------------------------
p1, d1 = run(spec, tmp)
res_dir = run_dir / "_resume"
prog = json.loads((res_dir / "progress.json").read_text(encoding="utf-8")) if (res_dir / "progress.json").exists() else {}
ck = run_dir / "02_cell" / "_checkpoint.extxyz"
check("an interrupted run leaves no results, but a resume point", p1.returncode == 9 and d1 is None and prog, p1.stdout[-400:])
check("the resume point holds the finished single point only",
      [r["id"] for r in prog["structures"][0]["srec"]["steps"]] == ["sp"] and not prog["structures"][0]["complete"])
ck_atoms = read(str(ck)) if ck.exists() else None
check("the relaxation left a checkpoint at a multiple of 5 optimiser steps",
      ck_atoms is not None and ck_atoms.info.get("opt_step") == 10, str(ck_atoms.info if ck_atoms is not None else "none"))
check("a heartbeat with the time is written", (res_dir / "heartbeat.json").exists()
      and time.time() - json.loads((res_dir / "heartbeat.json").read_text(encoding="utf-8"))["time"] < 300)
sp_first = prog["structures"][0]["srec"]["steps"][0]["results"]

# ---- 2. started again with resume -----------------------------------------------------------------------------
spec2 = dict(spec, resume=True)
spec2.pop("test_interrupt_after_opt_steps")
p2, d2 = run(spec2, tmp)
check("the resumed run finishes", p2.returncode == 0 and d2 is not None, p2.stdout[-600:])
st = {s["id"]: s for s in d2["structures"][0]["steps"]} if d2 else {}
check("the finished single point is kept as it was, not run again",
      st.get("sp", {}).get("results") == sp_first and "[RESUME] 1 finished step(s) kept" in p2.stdout)
r = st.get("cell", {}).get("results", {})
check("the relaxation goes on from its checkpoint and converges",
      r.get("resumed_from_step") == 10 and r.get("converged") and r.get("steps", 0) > 10
      and any("resumed" in w for w in st["cell"]["warnings"]), str({k: r.get(k) for k in ("resumed_from_step", "converged", "steps")}))
check("the steps after it run normally", st.get("eos", {}).get("status") == "ok")
check("progress counts every step once", p2.stdout.count("[PROGRESS]") == 3)
check("the resume folder and the checkpoint are removed when the job is done", not res_dir.exists() and not ck.exists())
check("results.json and the final structure are written", (run_dir / "results.json").exists()
      and Path(d2["structures"][0]["final_structure"]).exists())

# ---- 3. a plain run (no interruption) gives the same relaxed cell --------------------------------------------
plain = dict(spec, output_dir=str(tmp / "Runs" / "plain"))
plain.pop("test_interrupt_after_opt_steps")
p3, d3 = run(plain, tmp)
a_res = d2["structures"][0]["steps"][1]["results"]["cell_lengths_a"]
a_plain = d3["structures"][0]["steps"][1]["results"]["cell_lengths_a"]
check("resumed and uninterrupted relaxations end at the same cell (±0.005 Å)",
      all(abs(x - y) < 5e-3 for x, y in zip(a_res, a_plain)), f"{a_res} vs {a_plain}")

# ---- 4. a resume point for other steps is not used ------------------------------------------------------------
p4, _ = run(spec, tmp)                                       # interrupted again: resume point with sp done
other = dict(spec2, steps=[S("eos", points=5), S("sp")])
p5, d5 = run(other, tmp)
check("a resume point for other steps is ignored; the job starts from the beginning",
      p5.returncode == 0 and "other structures or steps" in p5.stdout and [s["status"] for s in d5["structures"][0]["steps"]] == ["ok", "ok"])
p6, d6 = run(dict(spec2, output_dir=str(tmp / "Runs" / "empty")), tmp)
check("resume with nothing saved simply runs the job", p6.returncode == 0 and "nothing saved to resume from" in p6.stdout)

# ---- window part ------------------------------------------------------------------------------------------------
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
os.environ["MLIP_STUDIO_ROOT"] = tempfile.mkdtemp()
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
try:
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
except Exception as exc:
    print(f"SKIP window part ({exc})")
    root = None

if root is not None:
    from tkinter import messagebox
    from services.i18n import i18n
    from ui.workbench import job_state
    from ui.workbench.workbench_window import MaterialsWorkbenchApp
    i18n.set_language("en", persist=False)

    def settle(ms=300):
        end = time.time() + ms / 1000
        while time.time() < end:
            root.update()
            time.sleep(0.02)

    top = tk.Toplevel(root)
    app = MaterialsWorkbenchApp(top)
    settle(600)
    proj = Path(app.project.project_dir)
    state_file = job_state.state_path(proj)
    cif = proj / "Structures" / "Cu.cif"
    cif.parent.mkdir(parents=True, exist_ok=True)
    write(cif, bulk("Cu", "fcc", a=3.6))
    spec_g = {"model_name": "EMT", "model_family": "EMT", "structure_path": str(cif), "workflow": "Workflow",
              "steps": [{"id": "sp"}]}
    app.jobs.append({"id": "JOB_WF_001", "kind": "WorkflowJob", "model": "EMT", "status": "Running", "progress": 40,
                     "started": time.time(), "spec": dict(spec_g, job_id="JOB_WF_001", output_dir=str(proj / "Runs" / "JOB_WF_001"))})
    app.jobs.append({"id": "JOB_WF_002", "kind": "WorkflowJob", "model": "EMT", "status": "Queued", "progress": 0, "spec": dict(spec_g)})
    app.jobs.append({"id": "JOB_WF_003", "kind": "WorkflowJob", "model": "EMT", "status": "Completed", "progress": 100, "spec": dict(spec_g)})
    app._refresh_job_monitor(); settle()
    saved = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    check("window: the queued and the running job are saved in the project, finished ones are not",
          sorted(j["id"] for j in saved.get("jobs", [])) == ["JOB_WF_001", "JOB_WF_002"], str(saved)[:300])
    (proj / "Runs" / "JOB_WF_001" / "_resume").mkdir(parents=True, exist_ok=True)
    ((proj / "Runs" / "JOB_WF_001" / "_resume") / "progress.json").write_text(json.dumps(
        {"version": 1, "abort": False, "structures": [{"srec": {"steps": [{"id": "sp"}]}, "complete": False}]}), encoding="utf-8")
    pend = job_state.pending(proj, known=set())
    check("window: on the next start the running job counts as interrupted, with its saved step count",
          [(j["id"], j["status"]) for j in pend] == [("JOB_WF_001", "Interrupted"), ("JOB_WF_002", "Queued")]
          and pend[0].get("done_steps") == 1, str(pend))
    hb = proj / "Runs" / "JOB_WF_001" / "_resume" / "heartbeat.json"
    hb.write_text(json.dumps({"time": time.time(), "pid": 1}), encoding="utf-8")
    check("window: a job whose heartbeat is fresh is still running somewhere, and is not offered",
          [j["id"] for j in job_state.pending(proj, known=set())] == ["JOB_WF_002"])
    hb.write_text(json.dumps({"time": time.time() - 600, "pid": 1}), encoding="utf-8")
    top.destroy(); settle()

    # a new Workbench on the same project asks; "keep in the queue" puts both back without running them
    top = tk.Toplevel(root)
    choices = []
    job_state.ASK_HOOK = lambda jobs: (choices.append([j["id"] for j in jobs]), "keep")[1]
    app = MaterialsWorkbenchApp(top, project_dir=proj)
    settle(1500)
    ids = {j["id"]: j for j in app.jobs}
    check("window: at start the interrupted and queued jobs are listed in one question", choices == [["JOB_WF_001", "JOB_WF_002"]], str(choices))
    check("window: 'keep' puts them back in the queue, the interrupted one marked to resume, nothing starts",
          ids.get("JOB_WF_001", {}).get("status") == "Queued" and ids["JOB_WF_001"]["spec"].get("resume") is True
          and ids.get("JOB_WF_002", {}).get("status") == "Queued" and not app.job_runner.is_running())
    check("window: the resumed job keeps its id and results folder",
          ids["JOB_WF_001"]["spec"].get("output_dir", "").endswith("JOB_WF_001") or app._run_dir("JOB_WF_001").name == "JOB_WF_001")
    n_before = len(app.jobs)
    new_id = app._queue_job_from_spec(dict(spec_g))
    on_disk = {d.name for d in (proj / "Runs").iterdir() if d.is_dir()}
    check("window: a new job never reuses the id of a results folder already on disk",
          "JOB_WF_001" in on_disk and new_id not in on_disk and new_id not in {j["id"] for j in app.jobs[:-1]}
          and len(app.jobs) == n_before + 1, new_id)
    top.destroy(); settle()

    top = tk.Toplevel(root)
    choices.clear()
    job_state.ASK_HOOK = lambda jobs: (choices.append(1), "drop")[1]
    app = MaterialsWorkbenchApp(top, project_dir=proj)
    settle(1500)
    check("window: 'drop' leaves them out and forgets them", choices == [1] and not job_state.pending(proj, known=set())
          and not any(j.get("status") == "Queued" for j in app.jobs))
    # right-click resume on a stopped job that left a resume point
    (proj / "Runs" / "JOB_WF_009" / "_resume").mkdir(parents=True, exist_ok=True)
    (proj / "Runs" / "JOB_WF_009" / "_resume" / "progress.json").write_text("{}", encoding="utf-8")
    app.jobs.append({"id": "JOB_WF_009", "kind": "WorkflowJob", "model": "EMT", "status": "Stopped", "progress": 30,
                     "spec": dict(spec_g, job_id="JOB_WF_009", output_dir=str(proj / "Runs" / "JOB_WF_009"))})
    check("window: a stopped job with a resume point can be resumed", app._can_resume("JOB_WF_009")
          and not app._can_resume("JOB_WF_003"))
    started = []
    app._start_job = lambda j: started.append((j["id"], j["status"], j["spec"].get("resume")))
    app._confirm_license = lambda *a, **k: True
    app._jobs_resume("JOB_WF_009"); settle()
    check("window: Resume runs it again under the same id with resume on", started == [("JOB_WF_009", "Queued", True)], str(started))
    job_state.ASK_HOOK = None
    top.destroy()
    root.destroy()

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
