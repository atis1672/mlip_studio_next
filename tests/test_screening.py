"""Batch screening: a folder of structures through one workflow, one row per structure in one CSV (plan stage 35).

Pure part: which files of a folder count as structures; a real workflow run (EMT stands in for a model) on three
structures with single point, cell relaxation and EOS, uncertainty on: one row each, every scalar result a column, the
error bars in "±" columns, a failed step named in the error column; sorting puts rows without a number last; the CSV
opens in Excel (UTF-8 with BOM); a one-structure job gets no CSV.
Queue part: the current setup is queued once for all chosen structures as a "Screening" job, or once per model.
Window part (needs a display): Calculation > Batch Screening, a folder, the queue, a finished job's table sorted, CSV saved.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import csv, json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
WORKER = ROOT / "services/calculators/mlip_worker.py"
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


from ase.build import bulk, molecule
from ase.io import write
from core.reports import screening

tmp = Path(tempfile.mkdtemp(prefix="screen_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
src = tmp / "set"
(src / "sub").mkdir(parents=True)
write(src / "Cu.cif", bulk("Cu", "fcc", a=3.62, cubic=True))
write(src / "POSCAR_Au", bulk("Au", "fcc", a=4.08, cubic=True), format="vasp")
write(src / "Ni.xyz", bulk("Ni", "fcc", a=3.52, cubic=True), format="extxyz")
write(src / "sub" / "Pd.cif", bulk("Pd", "fcc", a=3.89, cubic=True))
write(src / "H2O.xyz", molecule("H2O"))
(src / "notes.txt").write_text("x", encoding="utf-8")
(src / "Cu.defect.json").write_text("{}", encoding="utf-8")
found = [p.name for p in screening.find_structures(src)]
check("structure files found, notes and side files left out; subfolders only when asked",
      found == ["Cu.cif", "H2O.xyz", "Ni.xyz", "POSCAR_Au"] and len(screening.find_structures(src, True)) == 5, found)

files = [str(src / "Cu.cif"), str(src / "POSCAR_Au"), str(src / "H2O.xyz")]
out = tmp / "job"
spec = {"structure_path": files[0], "structures": files, "model_family": "EMT", "model_variant": "", "model_name": "EMT",
        "device": "cpu", "lang": "en", "extras": ["unc"], "errbar_members": ["scale:1.02", "scale:0.98"], "output_dir": str(out),
        "on_fail": "continue", "steps": [{"id": "sp", "params": {}}, {"id": "cell", "params": {"fmax": 0.02}},
                                         {"id": "eos", "params": {"points": 7}}]}
(tmp / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
p = subprocess.run([sys.executable, "-u", str(WORKER), str(tmp / "spec.json"), str(tmp / "o.json")], capture_output=True,
                   text=True, encoding="utf-8", errors="replace", timeout=900)
res = json.loads((out / "results.json").read_text(encoding="utf-8"))
cols, rows = screening.rows_from_results(res)
by = {r["structure"]: r for r in rows}
check("one row per structure, in order", [r["structure"] for r in rows] == ["Cu", "POSCAR_Au", "H2O"], (p.stdout + p.stderr)[-600:])
check("every scalar result is a column: energy, volume, bulk modulus",
      {"sp.energy_per_atom_ev", "cell.volume_a3", "eos.bulk_modulus_gpa", "eos.v0_a3"} <= set(cols)
      and isinstance(by["Cu"]["eos.bulk_modulus_gpa"], float))
check("error bars in '±' columns", "eos.bulk_modulus_gpa±" in cols and by["Cu"]["eos.bulk_modulus_gpa±"] > 0)
check("the molecule: the periodic steps are not run and say so; the row stays",
      by["H2O"]["steps_ok"] >= 1 and "eos.bulk_modulus_gpa" not in by["H2O"] and by["Cu"]["steps_ok"] == 3)
srt = screening.sort_rows(rows, "eos.bulk_modulus_gpa", descending=True)
check("sorting: largest bulk modulus first (Au > Cu in EMT), rows without the number last",
      [r["structure"] for r in srt] == sorted(["Cu", "POSCAR_Au"], key=lambda n: -by[n]["eos.bulk_modulus_gpa"]) + ["H2O"])
csv_p = screening.write_for_results(res, out)
raw = csv_p.read_bytes()
with open(csv_p, encoding="utf-8-sig", newline="") as fh:
    table = list(csv.reader(fh))
check("screening.csv next to results.json, UTF-8 with BOM, header + 3 rows", csv_p.name == "screening.csv"
      and raw.startswith(b"\xef\xbb\xbf") and table[0][0] == "structure" and len(table) == 4)
one = dict(res, structures=res["structures"][:1])
check("a one-structure job gets no screening.csv", screening.write_for_results(one, tmp / "nothing") is None)
bad = {"structures": [{"name": "x", "formula": "Cu", "natoms": 1, "kind": "bulk",
                       "steps": [{"id": "eos", "status": "failed", "error": "boom"}]}]}
c2, r2 = screening.rows_from_results(bad)
check("a failed step is counted and named in the error column", r2[0]["steps_failed"] == 1 and "eos: boom" in r2[0]["error"])

# ---- queue part (no display needed) --------------------------------------------------------------------------------
import types
from ui.workbench.compute_panel import ComputeSetupPanel, DEFAULT_MODEL
from core.models.model_registry import models_in_group


def make_panel(queue):
    pnl = ComputeSetupPanel.__new__(ComputeSetupPanel)
    pnl.group, pnl.model_key = "mace", DEFAULT_MODEL
    pnl.model_opts = {"modal": "", "head": "", "charge": "0", "spin": "1", "custom_path": "", "custom_type": "mace"}
    pnl.device, pnl.precision, pnl.d3, pnl.kind_choice = "cpu", "float64", "none", "auto"
    pnl.detected_kind = ("bulk", None)
    pnl.selected, pnl.step_params, pnl.chain, pnl.structures_mode, pnl.on_fail = ["cell", "eos"], {}, True, "current", "continue"
    pnl._plan = None
    pnl.active_structure_name, pnl.active_structure_path, pnl.structures_provider = "Cu", files[0], None
    pnl.on_queue_job = lambda s: queue.append(s)
    pnl.on_run_job = None
    pnl._struct_info = pnl._atoms = None
    pnl.refresh = lambda: None
    pnl.confirm_preflight = lambda parent=None: True
    return pnl


q = []
pnl = make_panel(q)
done, skipped = pnl.queue_batch(files, name="set")
check("queued once for all structures as a 'Screening' job; the panel is unchanged afterwards",
      len(q) == 1 and q[0]["structures"] == files and q[0]["workflow"] == "Screening" and q[0]["structure_name"] == "set"
      and [s["id"] for s in q[0]["steps"]] == ["cell", "eos"] and pnl._structure_paths() == [files[0]] and done == [DEFAULT_MODEL])
q2 = []
pnl2 = make_panel(q2)
other = [m for m in models_in_group("chgnet") if not m.custom][0].key
done2, _s2 = pnl2.queue_batch(files, keys=[DEFAULT_MODEL, other], name="set")
check("several models: one Screening job per model, each with all structures",
      len(q2) == 2 and all(s["structures"] == files and s["workflow"] == "Screening" for s in q2)
      and [s["model_key"] for s in q2] == [DEFAULT_MODEL, other])

# ---- window part --------------------------------------------------------------------------------------------------
try:
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
except Exception as exc:
    print(f"SKIP window part ({exc})")
    root = None
if root is not None:
    import shutil, time
    from services.i18n import i18n
    from ui.workbench.workbench_window import MaterialsWorkbenchApp
    i18n.set_language("en", persist=False)

    def settle(ms=300):
        end = time.time() + ms / 1000
        while time.time() < end:
            root.update()
            time.sleep(0.02)
    top = tk.Toplevel(root)
    app = MaterialsWorkbenchApp(top)
    settle(500)
    labels = []
    mb = app._menubar
    for j in range(mb.index("end") + 1):
        if mb.type(j) == "cascade" and mb.entrycget(j, "label") == "Calculation":
            m = mb.nametowidget(mb.entrycget(j, "menu"))
            labels = [m.entrycget(k, "label") for k in range(m.index("end") + 1) if m.type(k) == "command"]
    check("Calculation menu: Batch Screening...", "Batch Screening..." in labels)
    runs = Path(app.project.project_dir) / "Runs" / "JOB_SCREEN_001"
    runs.mkdir(parents=True, exist_ok=True)
    shutil.copy(out / "results.json", runs / "results.json")
    w = app.open_screening()
    settle(200)
    from ui import dnd
    dnd.drop(w, [str(src)])
    settle(100)
    check("a dropped folder lists its structures, all selected", len(w.chosen()) == 4 and w.count_var.get().startswith("4"))
    app.compute_panel.selected = ["cell"]
    app.compute_panel._plan = None
    app.compute_panel.confirm_preflight = lambda parent=None: True
    n_before = len(app.jobs)
    w.queue()
    settle(100)
    check("queue: one Screening job with the four structures", len(app.jobs) == n_before + 1
          and app.jobs[-1]["spec"]["workflow"] == "Screening" and len(app.jobs[-1]["spec"]["structures"]) == 4, w.status.get())
    w.refresh_jobs()
    w.job_var.set("JOB_SCREEN_001")
    w.load_job()
    w.sort_var.set("eos.bulk_modulus_gpa")
    w.desc_var.set(True)
    w.fill_table()
    first = w.tree.item(w.tree.get_children()[0], "values")[0]
    check("finished job: table with one row per structure, sorted by the chosen column",
          len(w.tree.get_children()) == 3 and first == srt[0]["structure"], first)
    saved = w.save_csv(str(tmp / "ranked.csv"))
    with open(saved, encoding="utf-8-sig", newline="") as fh:
        rr = list(csv.reader(fh))
    check("CSV saved in the shown order, the sort column second", rr[1][0] == srt[0]["structure"] and len(rr) == 4
          and rr[0][1] == "eos.bulk_modulus_gpa" and list(w.tree["columns"])[1] == "eos.bulk_modulus_gpa")
    w.destroy()
    top.destroy()
    root.destroy()

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
