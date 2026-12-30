"""The Workbench queue: jobs added with "Add to queue" run one after another when the Queue button is pressed.
Checked without a display (tkinter replaced by a dummy; the window object is built without its widgets)."""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import sys, tempfile, types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import tkinter  # noqa: F401
    _REAL = True
except Exception:
    _REAL = False


class _Any:
    def __init__(self, *a, **k):
        pass

    def __getattr__(self, n):
        return lambda *a, **k: None


def _fake(name):
    m = types.ModuleType(name)
    m.TclError = type("TclError", (Exception,), {})
    m.__getattr__ = lambda n: (_Any if n[:1].isupper() else (lambda *a, **k: None)) if not n.startswith("__") else (_ for _ in ()).throw(AttributeError(n))
    return m


if not _REAL:
    for n in ("tkinter", "tkinter.ttk", "tkinter.scrolledtext", "tkinter.filedialog", "tkinter.messagebox", "tkinter.font"):
        sys.modules[n] = _fake(n)
    for n in ("ttk", "scrolledtext", "filedialog", "messagebox", "font"):
        setattr(sys.modules["tkinter"], n, sys.modules["tkinter." + n])

import ui.workbench.workbench_window as ww  # noqa: E402

ok = True


def check(name, cond):
    global ok
    ok = ok and bool(cond)
    print(("PASS " if cond else "FAIL ") + name)


class FakeRunner:
    def __init__(self):
        self.running = False
        self.started = []

    def is_running(self):
        return self.running

    def start(self, spec):
        self.running = True
        self.started.append(spec)

    def stop(self):
        return True


class FakeBox:
    def __init__(self, answer=True):
        self.answer, self.infos, self.asked = answer, [], []

    def askyesno(self, title, msg, **k):
        self.asked.append(msg)
        return self.answer

    def showinfo(self, title, msg, **k):
        self.infos.append(msg)

    showwarning = showerror = showinfo


struct = Path(tempfile.mkdtemp()) / "mil125.cif"
struct.write_text("data_x\n", encoding="utf-8")


def make_app(n_jobs=3, answer=True):
    a = ww.MaterialsWorkbenchApp.__new__(ww.MaterialsWorkbenchApp)
    a.jobs = []
    a.job_runner = FakeRunner()
    a._active_job_id = None
    a._job_start_ts = None
    a._queue_run = False
    a.pending = []
    a.root = types.SimpleNamespace(after=lambda ms, fn=None, *args: a.pending.append(fn))
    a.run_status_var = types.SimpleNamespace(set=lambda v: setattr(a, "status_text", v))
    a.status_text = ""
    a.project = types.SimpleNamespace(project_dir=Path(tempfile.mkdtemp()))
    a.top_flow = a.btn_run_top = a.btn_stop_top = a.compute_panel = a.center_tabs = a.job_progress = _Any()
    for m in ("_refresh_explorer", "_refresh_overview_tab", "_refresh_job_monitor"):
        setattr(a, m, lambda: None)
    a._confirm_license = lambda fam, var: True
    a._activity_items = []
    a.status_var = types.SimpleNamespace(set=lambda v: None)
    for i, model in enumerate(["MACE_MP", "SevenNet", "CHGNet"][:n_jobs]):
        spec = {"workflow": "Workflow", "structure_name": "mil125", "structure_path": str(struct), "model_family": model,
                "model_variant": "x", "model_name": model, "steps": [{"id": "cell"}]}
        a._queue_job_from_spec(spec)
    ww.messagebox = FakeBox(answer)
    return a


def finish_current(a, status="Completed"):
    jid = a._active_job_id
    a.job_runner.running = False
    a._finish_job_ui(jid, status)
    for _ in range(20):  # run what was scheduled with root.after, including follow-ups
        if not a.pending:
            break
        todo, a.pending = a.pending, []
        for fn in todo:
            fn()


# 1. three queued jobs run in order, each under its own id
a = make_app()
check("queued jobs are only list entries until the queue is started", a.job_runner.started == [] and [j["status"] for j in a.jobs] == ["Queued"] * 3)
ids = [j["id"] for j in a.jobs]
a.run_queued_jobs()
check("the list shown before starting names the jobs", len(ww.messagebox.asked) == 1 and ids[0] in ww.messagebox.asked[0] and "SevenNet" in ww.messagebox.asked[0])
check("first job started, others still queued", len(a.job_runner.started) == 1 and a.job_runner.started[0]["job_id"] == ids[0]
      and [j["status"] for j in a.jobs if j["id"] != ids[0]] == ["Queued", "Queued"])
finish_current(a)
check("second job starts when the first finishes", len(a.job_runner.started) == 2 and a.job_runner.started[1]["job_id"] == ids[1])
finish_current(a)
finish_current(a)
check("all three ran in the order queued", [s["job_id"] for s in a.job_runner.started] == ids)
check("all three marked Completed, nothing left queued", [j["status"] for j in a.jobs] == ["Completed"] * 3)
check("queue switched off at the end", a._queue_run is False)
check("each job keeps its model", [s["model_family"] for s in a.job_runner.started] == ["MACE_MP", "SevenNet", "CHGNet"])
check("no duplicate job entries", len(a.jobs) == 3)
check("output folder is Runs/<job id>", all(Path(s["output_dir"]).name == s["job_id"] for s in a.job_runner.started))

# 2. a failed job does not stop the rest
a = make_app()
a.run_queued_jobs()
finish_current(a, "Failed")
check("queue goes on after a failed job", len(a.job_runner.started) == 2)

# 3. stopping stops the queue
a = make_app()
a.run_queued_jobs()
a.stop_active_compute_job()
finish_current(a, "Stopped")
check("Stop also stops the rest of the queue", len(a.job_runner.started) == 1 and a._queue_run is False
      and [j["status"] for j in a.jobs].count("Queued") == 2)

# 4. answering No starts nothing
a = make_app(answer=False)
a.run_queued_jobs()
check("declining the question starts nothing", a.job_runner.started == [] and a._queue_run is False)

# 5. empty queue, running job
a = make_app(n_jobs=0)
a.run_queued_jobs()
check("empty queue gives a message", ww.messagebox.infos and a.job_runner.started == [])
a = make_app()
a.job_runner.running = True
a.run_queued_jobs()
check("not started while another job runs", a.job_runner.started == [] and a._queue_run is False)

# 6. declined licence: that job is skipped, the next one runs
a = make_app()
a._confirm_license = lambda fam, var: fam != "SevenNet"
a.run_queued_jobs()
finish_current(a)
check("job with a declined licence is skipped, the next one runs",
      [j["status"] for j in a.jobs if j["spec"]["model_family"] == "SevenNet"] == ["Skipped"]
      and len(a.job_runner.started) == 2 and a.job_runner.started[1]["model_family"] == "CHGNet")

# 7. missing structure file: skipped, not crashed
a = make_app(n_jobs=2)
a.jobs[1]["spec"]["structure_path"] = str(struct.parent / "gone.cif")
a.run_queued_jobs()
finish_current(a)
check("job whose structure file is gone is skipped", a.jobs[1]["status"] == "Skipped" and len(a.job_runner.started) == 1)

# 8. direct start still works as before
a = make_app(n_jobs=0)
spec = {"workflow": "Workflow", "structure_name": "m", "structure_path": str(struct), "model_family": "MACE_MP", "steps": []}
a._run_job_from_spec(spec)
check("direct start still adds one Running job", len(a.jobs) == 1 and a.jobs[0]["status"] == "Running" and a.job_runner.started)

from services.i18n.strings import STRINGS, UI_PAIRS  # noqa: E402
check("texts exist in both languages", all(STRINGS.get(k, {}).get("tr") and STRINGS[k].get("en") for k in ("rq_title", "rq_empty", "rq_confirm", "mm_done")))
check("top-bar button translated", ("Queue", "Kuyruk") in UI_PAIRS)
sys.exit(0 if ok else 1)
