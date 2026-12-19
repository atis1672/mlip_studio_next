"""Windows added by the development plan (needs Tk and a display; CI: xvfb-run). Parts without Tk are skipped.

Monte Carlo in the Workbench: settings window with its cost note, results page; "Add to paper package" from the
results window; the "draw the figures" box of the Active Learning paper package. Runs the worker with ASE's EMT
potential, so no model package is needed.
"""
import json, os, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


try:
    import tkinter as tk
    root = tk.Tk(); root.withdraw()
except Exception as exc:
    print(f"SKIP windows ({exc})"); sys.exit(0)

from ase.build import bulk, molecule
from ase.io import write
from services.i18n import i18n

# ---- a real MC job with EMT (water + metal, so the water move is used) ------------------------------------------------
tmp = Path(tempfile.mkdtemp())
cell = bulk("Cu", "fcc", a=3.62, cubic=True).repeat((3, 3, 3))
w = molecule("H2O"); w.translate([1.8, 1.8, 9.0]); cell += w
cell.cell[2, 2] += 6.0
write(tmp / "CuH2O.cif", cell)
spec = {"structure_path": str(tmp / "CuH2O.cif"), "output_dir": str(tmp / "run"), "model_family": "EMT", "model_variant": "",
        "device": "cpu", "lang": "tr", "chain": True, "on_fail": "stop",
        "steps": [{"id": "mc", "params": {"temperature_k": 300, "n_equil": 20, "n_prod": 100, "thin": 10, "seed": 1,
                                          "uncertainty_model": "custom", "uncertainty_custom": "EMT/b", "uncertainty_every": 2}}]}
(tmp / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
p = subprocess.run([sys.executable, "-u", str(ROOT / "services/calculators/mlip_worker.py"), str(tmp / "spec.json"), str(tmp / "out.json")],
                   capture_output=True, text=True, timeout=900)
data = json.loads((tmp / "out.json").read_text(encoding="utf-8"))
step = data["structures"][0]["steps"][0]
check("worker: MC with a water molecule ran", step["status"] == "ok" and step["results"]["n_water"] == 1
      and step["results"]["moves"].get("molecule", {}).get("proposed", 0) > 0, (step.get("error"), p.stdout[-400:]))

# ---- settings window: Monte Carlo parameters and the cost note --------------------------------------------------------
from ui.workbench.step_dialogs import StepSettingsDialog
for lang in ("tr", "en"):
    i18n.set_language(lang, persist=False)
    dlg = StepSettingsDialog(root, "mc", [], {}, "bulk"); root.update()
    hint = dlg.hint_var.get()
    check(f"MC settings ({lang}): every parameter has a row, the note counts the energy evaluations",
          "water_moves" in dlg.vars and "uncertainty_threshold" in dlg.vars and "1200" in hint, hint)
    dlg.vars["n_prod"].set("5000"); root.update()
    check(f"MC settings ({lang}): the note follows the settings", "5200" in dlg.hint_var.get(), dlg.hint_var.get())
    dlg.vars["swap_pairs"].set(""); root.update()
    check(f"MC settings ({lang}): swap probability hidden without swap pairs", not dlg.rows["swap_prob"][0].winfo_ismapped())
    dlg.destroy()

# ---- results window: MC page and "Add to paper package" ----------------------------------------------------------------
from ui.workbench.results_window import WorkflowResultsWindow
from active_learning.project import ALProject
al = ALProject.create(tmp / "al", "pkg")
asked = []
i18n.set_language("tr", persist=False)
win = WorkflowResultsWindow(root, data, on_paper_project=lambda parent: asked.append(1) or str(al.root)); root.update()
win.tree.selection_set("s0_0"); win._show(); root.update()
names = [n for n, _f in win.page.figures]
check("results: MC page has the energy trace and the uncertainty plot", "mc_energy" in names and "mc_uncertainty" in names, names)
check("results: 'Makale paketine ekle' button is active", win.btn_paper is not None and str(win.btn_paper.cget("state")) == "normal"
      and win.btn_paper.cget("text") == "Makale paketine ekle")
folder = win.add_to_paper(al.root)
check("results: added to the Active Learning paper package (figures, tables, settings)",
      folder is not None and (folder / "figure_mc_energy.png").exists() and (folder / "mc_energy.csv").exists()
      and json.loads((folder / "settings.json").read_text(encoding="utf-8"))["step"]["params"]["n_prod"] == 100)
win.close()
win2 = WorkflowResultsWindow(root, data); root.update()
check("results: no paper button when the Workbench gives no callback (older callers keep working)", win2.btn_paper is None)
win2.close()

# ---- Active Learning: the "draw the figures" box ------------------------------------------------------------------------
from active_learning.gui import App
top = tk.Toplevel(root)
app = App(top); top.update()
app.lang_var.set("TR"); top.update()
check("AL: figures box ticked by default, Turkish text", app.paper_figs.get() is True and "Şekilleri" in app.c_paper_figs.cget("text"))
app.lang_var.set("EN"); top.update()
check("AL: figures box follows the language", "figures" in app.c_paper_figs.cget("text"))
top.destroy()
root.destroy()
bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
