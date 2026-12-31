"""Real results of every calculation type and the program to show them in: for test_every_result.py and test_result_windows.py.

Small jobs run through the worker first (EMT, a few seconds each), so the pages get what a real job writes. ``--keep=DIR`` keeps the jobs
there and uses them again. Importing this opens the Workbench; without a display the test ends as skipped."""
import json, os, shutil, subprocess, sys, tempfile, threading, time, tkinter as tk, traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "services" / "calculators")]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
ARGS = dict(a[2:].split("=", 1) for a in sys.argv[1:] if a.startswith("--") and "=" in a)
TMP = Path(tempfile.mkdtemp(prefix="results_"))
os.environ.update(MLIP_STUDIO_SETTINGS_DIR=str(TMP / "settings"), MLIP_STUDIO_ROOT=str(TMP / "root"), MLIP_NO_UPDATE_CHECK="1", HOME=str(TMP), USERPROFILE=str(TMP))
results, T0 = [], time.time()


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(f"{time.time() - T0:4.0f} s " + ("PASS " if cond else "FAIL ") + name + (f"  [{str(extra)[:3000]}]" if (not cond and str(extra)) else ""), flush=True)


try:
    root = tk.Tk()
except tk.TclError as exc:
    print(f"SKIP: no display ({exc})")
    sys.exit(0)
try:
    import matplotlib  # noqa: F401
except ImportError:
    print("SKIP: matplotlib is not installed in this Python")
    sys.exit(0)

# ---- real results -------------------------------------------------------------------------------------------------------
from ase import Atoms
from ase.build import add_adsorbate, bulk, fcc111, molecule
from ase.io import write

JOBS = Path(ARGS.get("keep", TMP / "jobs"))
IN = JOBS / "in"
(IN / "refs").mkdir(parents=True, exist_ok=True)


def S(sid, analyses=(), **params):
    return {"id": sid, "auto": False, "params": params, "analyses": list(analyses)}


def inputs() -> None:
    write(IN / "Cu.cif", bulk("Cu", "fcc", a=3.62, cubic=True))
    write(IN / "Cu1.cif", bulk("Cu", "fcc", a=3.6))
    slab = fcc111("Cu", (2, 2, 3), vacuum=7.0, a=3.59)
    for name, site in (("IS", "fcc"), ("FS", "hcp")):
        a = slab.copy()
        add_adsorbate(a, "O", 1.2, site)
        a.info = {}
        write(IN / f"{name}.extxyz", a)
    a = fcc111("Cu", (3, 3, 2), vacuum=9.0, a=3.59)
    a.info = {}
    write(IN / "slab.extxyz", a)
    write(IN / "C2H6O.xyz", molecule("CH3CH2OH"))
    corner = [[0, .5, .5], [.5, 0, .5], [.5, .5, 0], [0, 0, 0]]
    write(IN / "Cu3Au.cif", Atoms("Cu3Au", scaled_positions=corner, cell=[3.75] * 3, pbc=True))
    write(IN / "refs" / "CuAu_L10.cif", Atoms("Cu2Au2", scaled_positions=corner[:2] + [corner[3], corner[2]], cell=[3.9] * 3, pbc=True))
    write(IN / "refs" / "Au_fcc.cif", bulk("Au", "fcc", a=4.08, cubic=True))
    host = bulk("Cu", "fcc", a=3.62, cubic=True).repeat((2, 2, 2))
    write(IN / "host.cif", host)
    del host[3]
    host[5].symbol = "Au"
    write(IN / "defect.cif", host)


EB = ["scale:1.02", "scale:0.98"]
WATCH = dict(uncertainty_model="custom", uncertainty_custom="EMT/scale:1.05", uncertainty_threshold=0.02)
MD = dict(steps=200, traj_interval=5)
MC = dict(n_equil=10, n_prod=40, thin=2)
GAS = dict(temperature_k=300, n_equil=60, n_prod=200, thin=10)
SPECS = {
    "bulk": ("Cu.cif", EB, [S("cell"), S("sp"), S("eos", points=7), S("elastic", points="2"), S("phon", supercell="2x2x2", npoints=60, dos_mesh=8, t_max=600, t_step=50),
                            S("ads", adsorbate="O", hkl="1,1,1", layers=3, repeat="2x2", max_sites=4, vacuum_a=10), S("surf", hkl="1,0,0", layers=4, vacuum_a=10),
                            S("vac", index=1, supercell="2x2x2"), S("freq")]),
    "expansion": ("Cu1.cif", [], [S("qha", supercell="2x2x2", points=5, dos_mesh=8, t_max=600, t_step=20)]),
    "md": ("Cu.cif", [], [S("npt", ("msd", "rdf"), temperature_k=600, barostat="mtk_iso", supercell="2x2x2", **MD), S("nvt", ("msd", "rdf"), temperature_k=900, thermostat="langevin", **MD), S("nve", ("msd", "rdf"), **MD)]),
    "slab": ("IS.extxyz", [], [S("cell", fmax=0.05), S("elastic", points="2", relax_ions=False), S("neb", final_file=str(IN / "FS.extxyz"), n_images=5, method="neb_then_ci", fmax=0.08, steps=200, optimizer="FIRE"),
                               S("ts", fmax=0.05, steps=200), S("freq"), S("eos")]),
    "molecule": ("C2H6O.xyz", [], [S("opt", fmax=0.05), S("sp"), S("freq", temperature_k=300), S("ir"), S("nvt", ("rdf", "msd"), **MD), S("mc", method="basin", search_steps=6)]),
    "mc": ("Cu.cif", [], [S("mc", method="hmc", n_chains=2, **MC, **WATCH), S("mc", method="metropolis", tempering="on", n_replicas=3, swap_every=5, **MC)]),
    "alloy": ("Cu3Au.cif", EB, [S("mc", method="hmc", ensemble="npt", cell_shape="aniso", n_chains=2, **MC), S("mc", method="anneal", search_steps=40), S("mc", method="metropolis", swap_pairs="Cu-Au", **MC),
                                S("hull", refs="folder", ref_dir=str(IN / "refs"))]),
    "gas": ("slab.extxyz", [], [S("gcmc", molecule="h2", pressures_kpa="1; 100; 3000", **GAS), S("gcmc", molecule="co2", gcmc_mode="widom", n_insertions=100)]),
    "gases": ("slab.extxyz", [], [S("gcmc", n_gases="2", molecule="co2", y_1=15, molecule_2="n2", y_2=85, pressures_kpa="10; 1000", **GAS, **WATCH)]),
    "defect": ("defect.cif", [], [S("defect", host_file=str(IN / "host.cif"), mu_mode="folder", ref_dir=str(IN / "refs")), S("defect")]),
}


def run(name: str) -> dict:
    """One job, as the program runs it: the worker in a process of its own."""
    structure, members, steps = SPECS[name]
    d = JOBS / name
    if not (d / "out.json").exists():
        d.mkdir(exist_ok=True)
        spec = dict(structure_path=str(IN / structure), chain=True, on_fail="skip", extras=["unc"], model_family="EMT", model_variant="", model_name="EMT", device="cpu", lang=ARGS.get("lang", "tr"), output_dir=str(d / "run"),
                    steps=steps, errbar_members=members)
        (d / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
        p = subprocess.run([sys.executable, "-u", str(ROOT / "services/calculators/mlip_worker.py"), str(d / "spec.json"), str(d / "out.json")], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=600, env=dict(os.environ, OMP_NUM_THREADS="1"))
        if not (d / "out.json").exists():
            print(p.stdout[-1500:], p.stderr[-1500:])
    return json.loads((d / "out.json").read_text(encoding="utf-8"))


def ir_result() -> dict:
    """EMT has no dipole: fixed charges give it one."""
    import mlip_worker as w
    import numpy as np
    from ase.calculators.emt import EMT

    class Charged(EMT):
        implemented_properties = EMT.implemented_properties + ["dipole"]

        def calculate(self, atoms=None, properties=("energy",), system_changes=("positions",)):
            super().calculate(atoms, ["energy", "forces"], list(system_changes))
            q = np.array([{"O": -0.8, "H": 0.4}[s] for s in atoms.get_chemical_symbols()])
            self.results["dipole"] = q @ atoms.positions

    a = molecule("H2O")
    a.center(vacuum=6)
    w.LANG = "tr"
    return w.step_ir(w.Ctx({"model_family": "EMT", "lang": "tr"}, Charged()), a, {"indices": "all"}, "molecule", None, TMP)["results"]


def job_data() -> dict:
    inputs()
    t0 = time.time()
    with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        got = dict(zip(SPECS, pool.map(run, SPECS)))
    data = {k: v for k, v in got["bulk"].items() if k != "structures"}
    data["structures"] = []
    for name, d in got.items():
        s = d["structures"][0]
        s["name"] = name
        data["structures"].append(s)
    by = {s["name"]: s for s in data["structures"]}
    more = json.loads((ROOT / "tests/fixtures/results/ce_bte.json").read_text(encoding="utf-8"))
    sp = by["bulk"]["steps"][1]
    for key in ("bte", "ce", "ce_sgc"):                                # their packages are not in every test Python: kept results of real jobs
        by["bulk"]["steps"].append(dict(sp, id=key.split("_")[0], params={}, **more[key]))
    n = sp["results"].get("natoms") or 4
    by["bulk"]["steps"].append(dict(sp, results=dict(sp["results"], extras=dict(symbols=["Fe"] * n, magmoms=[2.21, 2.19, 0.4, 2.2][:n], total_magmom=7.0, dipole_eA=[0.01, -0.2, 0.37], dipole_debye=2.02,
                                                                               charges=[0.1, -0.1, 0.2, -0.2][:n], force_error_est_ev_a=[0.02, 0.15, 0.04, 0.03][:n]))))
    ir = next(x for x in by["molecule"]["steps"] if x["id"] == "ir")   # the failed one stays: a page of its own
    by["molecule"]["steps"].append(dict(ir, status="ok", error=None, results=ir_result(), files=by["molecule"]["steps"][0]["files"]))
    data["counts"] = {k: sum(x["status"] == k for s in data["structures"] for x in s["steps"]) for k in ("ok", "failed", "skipped")}
    print(f"  jobs: {time.time() - t0:.0f} s, {data['counts']}")
    return data


DATA = job_data()
if "--jobs" in sys.argv:                                               # only the jobs, for tests that follow
    sys.exit(0)

# ---- the program ----------------------------------------------------------------------------------------------------------
from tkinter import filedialog, font as tkfont, messagebox, simpledialog, ttk

said, saved = [], []
for mod, names, answer in ((messagebox, ("showinfo", "showwarning", "showerror"), "ok"), (messagebox, ("askyesno", "askokcancel", "askretrycancel"), False), (messagebox, ("askyesnocancel",), None),
                           (filedialog, ("askopenfilename", "askdirectory"), ""), (filedialog, ("askopenfilenames",), ()), (simpledialog, ("askstring", "askinteger", "askfloat"), None)):
    for n_ in names:
        setattr(mod, n_, lambda *a, answer=answer, n_=n_, **k: (said.append((n_, a)), answer)[1])


def save_as(**k):
    """Every "save" gets a file, the pictures in turn as png, svg and pdf."""
    ext = k.get("defaultextension", ".txt")
    ext = (".png", ".svg", ".pdf")[len(saved) % 3] if ext == ".png" else ext
    saved.append(TMP / f"saved_{len(saved)}{ext}")
    return str(saved[-1])


filedialog.asksaveasfilename = save_as
import webbrowser

import widget_sweep as ws
from services.i18n import i18n
from ui.workbench import results_window as rw
from ui.workbench.workbench_window import MaterialsWorkbenchApp
from ui_audit import audit

folders = []
rw.open_folder = folders.append
webbrowser.open = lambda *a, **k: True
if str(root.tk.call("tk", "windowingsystem")) == "win32":
    tk.Menu.tk_popup = lambda self, *a, **k: None                       # on Windows it waits until the menu is closed by hand
errors, where = [], ["start"]


def report(exc_type, exc, tb):
    if isinstance(exc, KeyError) and "#!menu" in str(exc) and str(root.tk.call("tk", "windowingsystem")) != "win32":
        return                                                          # the wheel of Windows, made by the test on Linux, over a menu bar that is a window only there (matplotlib)
    own = [x for x in traceback.extract_tb(tb) if "tkinter" not in x.filename and "matplotlib" not in x.filename] or traceback.extract_tb(tb)
    if "--trace" in sys.argv:
        traceback.print_exception(exc_type, exc, tb)
    errors.append(f"{where[0]}: {exc_type.__name__}: {exc} ({Path(own[-1].filename).name}:{own[-1].lineno})")


SCALE = 1.25                                                           # Windows at 125 %
root.tk.call("tk", "scaling", 1.3333 * SCALE)
root.geometry("1536x864+0+0")
i18n.set_language("tr", persist=False)
app = MaterialsWorkbenchApp(root)
root.report_callback_exception = report
threading.excepthook = lambda a: report(a.exc_type, a.exc_value, a.exc_traceback)
root.tk.createcommand("bgerror", lambda *a: errors.append(f"{where[0]}: Tk: {str(root.tk.eval('set ::errorInfo'))[:300]}"))
app._paper_project = lambda parent=None: str(TMP / "al_project")
app.send_trajectory_to_active_learning = lambda p: said.append(("md", p))


def open_window(data=DATA) -> rw.WorkflowResultsWindow:
    app.open_workflow_results(data)
    ws.pump(root, 0.3)
    w = [x for x in root.winfo_children() if isinstance(x, rw.WorkflowResultsWindow) and x.winfo_exists()][-1]
    w.lift()
    return w


def close(w) -> None:
    root.tk.eval(str(root.tk.call("wm", "protocol", str(w), "WM_DELETE_WINDOW")))
    ws.pump(root, 0.05)


def texts(w) -> list:
    out = []

    def walk(x):
        try:
            if isinstance(x, ttk.Treeview):
                out.extend(str(x.heading(c, "text")) for c in ("#0", *x["columns"]))
                out.extend(str(x.item(i, "text")) + " " + " ".join(map(str, x.item(i, "values"))) for i in x.get_children())
            elif isinstance(x, ttk.Notebook):
                out.extend(str(x.tab(t_, "text")) for t_ in x.tabs())
            elif "text" in x.keys():
                out.append(str(x.cget("text")))
        except tk.TclError:
            pass
        for c in x.winfo_children():
            walk(c)
    walk(w)
    if getattr(w, "page", None) is not None:
        out.extend(tx.get_text() for _n, f in w.page.figures for ax in f.axes for tx in [ax.xaxis.label, ax.yaxis.label, ax.title] + list(ax.get_legend().get_texts() if ax.get_legend() else []))
    return sorted(x for x in out if x.strip())


def finish() -> None:
    bad = [n for n, ok in results if not ok]
    print(f"\n{len(results) - len(bad)}/{len(results)} passed")
    sys.stdout.flush()
    os._exit(1 if bad else 0)
