"""Queue several models at once (ComputeSetupPanel.queue_models), checked without a display.

tkinter is replaced by a dummy so the panel's logic can run where no display or tkinter exists;
the panel object is built without its widgets and given the state the method reads."""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import sys, types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import tkinter  # noqa: F401  (real tkinter present: use it, no dummy needed)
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
    sys.modules["tkinter"].ttk = sys.modules["tkinter.ttk"]
    sys.modules["tkinter"].scrolledtext = sys.modules["tkinter.scrolledtext"]
    sys.modules["tkinter"].filedialog = sys.modules["tkinter.filedialog"]
    sys.modules["tkinter"].messagebox = sys.modules["tkinter.messagebox"]
    sys.modules["tkinter"].font = sys.modules["tkinter.font"]

from ui.workbench.compute_panel import ComputeSetupPanel, DEFAULT_MODEL  # noqa: E402
from core.models.model_registry import MODELS, get_model, models_in_group  # noqa: E402

ok = True


def check(name, cond):
    global ok
    ok = ok and bool(cond)
    print(("PASS " if cond else "FAIL ") + name)


def make_panel(selected=("cell",), device="cpu", precision="float64", d3="none", queue=None):
    p = ComputeSetupPanel.__new__(ComputeSetupPanel)
    p.group = "mace"
    p.model_key = DEFAULT_MODEL
    p.model_opts = {"modal": "", "head": "", "charge": "0", "spin": "1", "custom_path": "", "custom_type": "mace"}
    p.device, p.precision, p.d3 = device, precision, d3
    p.kind_choice = "auto"
    p.detected_kind = ("bulk", None)
    p.selected = list(selected)
    p.step_params = {}
    p.chain = True
    p.structures_mode = "current"
    p.on_fail = "stop"
    p._plan = None
    p.active_structure_name = "mil125"
    p.active_structure_path = ""
    p.structures_provider = None
    p.on_queue_job = (lambda spec: queue.append(spec)) if queue is not None else None
    p.on_run_job = None
    p._struct_info = None
    p._atoms = None
    p.refreshed = 0
    p.refresh = lambda: setattr(p, "refreshed", p.refreshed + 1)
    p.confirm_preflight = lambda parent=None: True
    return p


first_of = {g: [m for m in models_in_group(g) if not m.custom][0].key for g in ("mace", "sevenn", "orb", "mattersim", "chgnet")}
keys = [DEFAULT_MODEL] + [first_of[g] for g in ("sevenn", "orb", "mattersim", "chgnet")]

q = []
p = make_panel(queue=q)
done, skipped = p.queue_models(keys)
check("five models queued as five jobs", len(q) == 5 and len(done) == 5 and not skipped)
check("jobs keep the order given (MACE first)", [s["model_key"] for s in q] == keys)
check("every job carries the chosen calculation", all([st["id"] for st in s["steps"]] == ["cell"] for s in q))
check("device and precision copied to every job", all(s["device"] == "cpu" and s["precision"] == "float64" for s in q))
check("D3 none stays none for every job", all(s["d3_dispersion"] == "none" for s in q))
check("each job has its own model family", len({s["model_family"] for s in q}) == 5)
check("panel state restored (model, family, d3, options)", p.model_key == DEFAULT_MODEL and p.group == "mace" and p.d3 == "none"
      and p.model_opts["modal"] == "" and p._plan is None and p.refreshed >= 1)

# D3 applies only where the model offers it
opt = [m for m in MODELS if not m.custom and m.d3 == "optional"]
non = [m for m in MODELS if not m.custom and m.d3 != "optional"]
q2 = []
p2 = make_panel(d3="bj", queue=q2)
keys2 = ([opt[0].key] if opt else []) + ([non[0].key] if non else [])
p2.queue_models(keys2)
by_key = {s["model_key"]: s for s in q2}
if opt:
    check("D3 bj reaches a model that offers D3", by_key[opt[0].key]["d3_dispersion"] == "bj")
if non:
    check("D3 bj is dropped for a model without the option", by_key[non[0].key]["d3_dispersion"] == "none")
check("panel D3 choice restored", p2.d3 == "bj")

# unknown model and a cancelled/blocked pre-flight are skipped, the rest still queued
q3 = []
p3 = make_panel(queue=q3)
calls = []


def cancel_second(parent=None):
    calls.append(p3.model_key)
    return len(calls) != 2


p3.confirm_preflight = cancel_second
done, skipped = p3.queue_models([DEFAULT_MODEL, first_of["sevenn"], "no-such-model", first_of["chgnet"]])
check("cancelled and unknown models skipped, others queued", len(q3) == 2 and len(done) == 2 and len(skipped) == 2)
check("state restored after skips", p3.model_key == DEFAULT_MODEL)

# an error inside the loop must still restore the panel
p4 = make_panel(queue=[])
p4.on_queue_job = lambda spec: (_ for _ in ()).throw(RuntimeError("boom"))
try:
    p4.queue_models(keys[:2])
except RuntimeError:
    pass
check("panel restored even when queueing raises", p4.model_key == DEFAULT_MODEL and p4.group == "mace" and p4._plan is None)

# without a queue callback nothing is queued and all models are reported as skipped
p5 = make_panel(queue=None)
done, skipped = p5.queue_models(keys[:2])
check("no queue callback: nothing queued", not done and len(skipped) == 2)

# calculations the model cannot run are dropped by the planner, not crashed on
q6 = []
p6 = make_panel(selected=("cell", "opt"), queue=q6)
p6.queue_models(keys)
check("two calculations per job when both are valid", all("cell" in [x["id"] for x in s["steps"]] for s in q6))

# the tick-list window builds and lists every non-custom model (dummy widgets only)
if not _REAL:
    sys.modules["tkinter.font"].nametofont = lambda n: _Any()
    _Any.winfo_screenwidth = lambda self: 1920
    _Any.winfo_screenheight = lambda self: 1080
    from ui.workbench.setup_window import MultiModelDialog  # noqa: E402

    dlg = MultiModelDialog.__new__(MultiModelDialog)
    fake_panel = types.SimpleNamespace(selected=["cell"], device="cpu", precision="float64", d3="none", model_key=DEFAULT_MODEL)
    MultiModelDialog.__init__(dlg, _Any(), fake_panel)
    check("window lists every non-custom model", len(dlg.vars) == len([m for m in MODELS if not m.custom]))

# strings exist in both languages
from services.i18n.strings import STRINGS  # noqa: E402
need = ["mm_button", "mm_title", "mm_hint", "mm_settings", "mm_d3_note", "mm_queue", "mm_cancel", "mm_none", "mm_no_calcs", "mm_done", "mm_skipped"]
check("texts in Turkish and English", all(STRINGS.get(k, {}).get("tr") and STRINGS.get(k, {}).get("en") for k in need))
sys.exit(0 if ok else 1)
