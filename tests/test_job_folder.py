"""Job folders like a Materials Studio job (plan stage 36): the folder keeps the job's settings (job_spec.json), its
log (job.log) and, in each step folder, the curves as CSV + PNG (convergence of a relaxation, EOS, MD series, MSD,
RDF). A double click on a job, or on its results.json, opens the job's results window.
Worker part: EMT stands in for a model. Window part (needs a display): the Project Explorer.
"""
import csv, json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):
    # a Windows console (cp1254) cannot show some marks in the check names (⤢, ✓ …): print them as "?" instead of stopping
    sys.stdout.reconfigure(errors="replace")
sys.path.insert(0, str(ROOT))
WORKER = ROOT / "services/calculators/mlip_worker.py"
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


from ase.build import bulk
from ase.io import write

tmp = Path(tempfile.mkdtemp(prefix="jobfolder_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
write(tmp / "Cu.cif", bulk("Cu", "fcc", a=3.7, cubic=True))
out = tmp / "Runs" / "JOB_WF_001"
spec = {"structure_path": str(tmp / "Cu.cif"), "model_family": "EMT", "model_variant": "", "model_name": "EMT",
        "device": "cpu", "lang": "en", "extras": [], "output_dir": str(out),
        "steps": [{"id": "cell", "params": {"fmax": 0.01}}, {"id": "eos", "params": {"points": 7}},
                  {"id": "nvt", "analyses": ["msd", "rdf"], "params": {"steps": 200, "temperature_k": 500, "supercell": "2x2x2"}}]}
(tmp / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
p = subprocess.run([sys.executable, "-u", str(WORKER), str(tmp / "spec.json"), str(tmp / "o.json")], capture_output=True,
                   text=True, encoding="utf-8", errors="replace", timeout=900)
res = json.loads((out / "results.json").read_text(encoding="utf-8"))
check("job ran", res.get("counts", {}).get("ok") == 3, (p.stdout + p.stderr)[-600:])
js = json.loads((out / "job_spec.json").read_text(encoding="utf-8"))
check("job_spec.json: the settings the job ran with", js["model_family"] == "EMT" and [s["id"] for s in js["steps"]] == ["cell", "eos", "nvt"]
      and not any(k.startswith("_") for k in js))
logt = (out / "job.log").read_text(encoding="utf-8")
check("job.log: the same lines the program shows, with times", "[STEP 1/3]" in logt and "[DONE]" in logt and logt.startswith("====="))


def rows(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.reader(fh))


c1 = out / "01_cell" / "convergence.csv"
check("relaxation: convergence.csv (step, energy, fmax, volume) and convergence.png",
      c1.exists() and rows(c1)[0] == ["step", "energy_ev", "fmax_ev_a", "volume_a3"] and len(rows(c1)) > 2
      and (out / "01_cell" / "convergence.png").exists())
e = rows(out / "02_eos" / "eos_curve.csv")
check("EOS: eos_curve.csv with the 7 points, the same as results.json, and eos_curve.png",
      len(e) == 8 and [float(x[0]) for x in e[1:]] == res["structures"][0]["steps"][1]["results"]["volumes"]
      and (out / "02_eos" / "eos_curve.png").exists())
md = out / "03_nvt"
check("MD: md_series.csv/png, msd.csv/png, rdf.csv/png",
      all((md / f).exists() for f in ("md_series.csv", "md_series.png", "msd.csv", "msd.png", "rdf.csv", "rdf.png"))
      and "temperature_k" in rows(md / "md_series.csv")[0] and rows(md / "rdf.csv")[0][:2] == ["r_a", "g_total"])
st = res["structures"][0]["steps"]
check("the new files are listed with the step's files", any(f.endswith("eos_curve.png") for f in st[1]["files"])
      and any(f.endswith("md_series.csv") for f in st[2]["files"]))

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
    from ui.workbench import results_window as rw
    i18n.set_language("en", persist=False)

    def settle(ms=300):
        end = time.time() + ms / 1000
        while time.time() < end:
            root.update()
            time.sleep(0.02)
    opened = []
    orig = rw.WorkflowResultsWindow.__init__

    def spy(self, *a, **k):
        opened.append(a[1] if len(a) > 1 else k.get("data"))
        return orig(self, *a, **k)
    rw.WorkflowResultsWindow.__init__ = spy
    top = tk.Toplevel(root)
    app = MaterialsWorkbenchApp(top)
    settle(500)
    shutil.copytree(out, Path(app.project.project_dir) / "Runs" / "JOB_WF_001")
    app._refresh_explorer()
    settle(200)
    tr = app.tree

    def find(val, parent=""):
        for c in tr.get_children(parent):
            if val in [str(x) for x in tr.item(c, "values")]:
                return c
            r = find(val, c)
            if r:
                return r
    node = find("JOB_WF_001")
    tr.see(node)
    settle(100)
    import types
    bb = tr.bbox(node)
    app._on_tree_double(types.SimpleNamespace(x=bb[0] + 30, y=bb[1] + 4))
    settle(300)
    check("double click on a job opens its results window", len(opened) == 1 and opened[0].get("structures"), len(opened))
    tr.item(node, open=True)
    tr.focus(node)
    app._on_tree_open()
    settle(100)
    rj = find(str(Path(app.project.project_dir) / "Runs" / "JOB_WF_001" / "results.json"))
    tr.see(rj)
    settle(100)
    bb = tr.bbox(rj)
    app._on_tree_double(types.SimpleNamespace(x=bb[0] + 30, y=bb[1] + 4))
    settle(300)
    check("double click on results.json opens the results window, not the raw text", len(opened) == 2)
    labels = [tr.item(c, "text") for c in tr.get_children(rj and tr.parent(rj))]
    check("the job folder shows job.log and job_spec.json", any("job.log" in x for x in labels) and any("job_spec.json" in x for x in labels), labels)
    rw.WorkflowResultsWindow.__init__ = orig
    top.destroy()
    root.destroy()

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
