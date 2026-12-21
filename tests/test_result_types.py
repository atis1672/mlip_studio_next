"""Results say what they are (stage 43): a relaxation is no EOS and has no bulk modulus, the Comparison tab draws only
calculated points, the space group is found within 0.01 Å (0.001 Å shown too when it differs), the Inspector follows the
interface language. The window parts need a display (xvfb-run on Linux).
"""
import importlib.util, json, os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")   # a Windows console (cp1254) cannot show some marks
sys.path.insert(0, str(ROOT))
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


tmp = Path(tempfile.mkdtemp(prefix="results43_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
os.environ["HOME"] = str(tmp / "home")

import numpy as np
from ase.io import read
from core.results.result_models import EOSResult, MDResult, MSDResult, OptResult, RDFResult

# ---- space group ----------------------------------------------------------------------------------------------------
spec_ = importlib.util.spec_from_file_location("mlip_worker_under_test", ROOT / "services/calculators/mlip_worker.py")
w = importlib.util.module_from_spec(spec_)
spec_.loader.exec_module(w)
try:
    import spglib  # noqa: F401
    has_spglib = True
except ImportError:
    has_spglib = False
    print("SKIP space-group checks: spglib is not installed in this Python")
if has_spglib:
    anatase = read(ROOT / "tests/fixtures/dmol3/anatase_p1.cif")
    f = w.spacegroup_fields(anatase)
    check("ideal anatase: I4_1/amd (141), one line only", "(141)" in f["space_group"] and "space_group_tight" not in f, str(f))
    a = anatase.copy()
    a.positions += np.random.default_rng(0).normal(0, 1e-3, (len(a), 3))
    f = w.spacegroup_fields(a)
    check("0.001 Å of noise: still 141, and the tighter group is reported too",
          "(141)" in f["space_group"] and f.get("space_group_tight") and "(141)" not in f["space_group_tight"], str(f))
    a = anatase.copy()
    a.positions[0] += [0.1, 0.05, 0.02]
    f = w.spacegroup_fields(a)
    check("a real distortion (0.1 Å) is not called anatase", "(141)" not in f["space_group"], str(f))

# ---- result type ----------------------------------------------------------------------------------------------------
steps = [{"step": i, "energy_ev": e, "fmax_ev_a": m} for i, (e, m) in enumerate([(-107.581435, 0.1493), (-107.583708, 0.1187), (-107.587665, 0.003)])]
opt = OptResult("WF_001", final_energy_ev=-107.587665, volume_a3=136.268, fmax_ev_a=0.00302, conditions={"opt_steps": steps})
check("an optimisation is no EOS and has no bulk modulus", opt.kind == "OPT" and "bulk_modulus_gpa" not in opt.summary_dict())
check("a molecule's optimisation shows no volume", "volume_a3" not in OptResult("X").summary_dict())

# ---- window parts ---------------------------------------------------------------------------------------------------
import tkinter as tk
try:
    root = tk.Tk()
except tk.TclError as exc:
    root = None
    print(f"SKIP window checks: {exc}")
if root is not None:
    from services.i18n import i18n
    from ui.viewer.comparison_canvas import ComparisonChartWorkspace
    from ui.workbench.workbench_window import MaterialsWorkbenchApp
    i18n.set_language("tr")
    cw = ComparisonChartWorkspace(root)
    x, y, _xl, yl, _t = cw._extract_curve(opt)
    check("Comparison: an optimisation gives its own energies per step", x == [0.0, 1.0, 2.0] and y == [s["energy_ev"] for s in steps] and yl == "E (eV)")
    empty = [OptResult("A"), EOSResult("B"), EOSResult("C", v0_a3=136.0, e0_ev=-107.0), EOSResult("D", bulk_modulus_gpa=200.0, v0_a3=136.0, e0_ev=-107.0),
             RDFResult("E", rmax_a=8.0, peak_position_a=1.9, peak_height=3.0), MDResult("F"), MSDResult("G"), None]
    check("Comparison: without calculated points there is no curve, whatever the type", all(cw._extract_curve(r)[0] == [] == cw._extract_curve(r)[1] for r in empty))
    eos = EOSResult("H", bulk_modulus_gpa=190.0, v0_a3=136.0, e0_ev=-107.0, conditions={"volumes": [130, 136, 142], "energies": [-106.9, -107.0, -106.9]})
    check("Comparison: a real EOS keeps its points", cw._extract_curve(eos)[0] == [130.0, 136.0, 142.0])
    cw.update_comparison(opt, empty[1], {})
    check("Comparison: the empty side says so", any("çizilecek veri yok" in tx.get_text() for ax in cw.fig.axes for tx in ax.texts))
    cw.overlay_var.set(True)
    cw.update_comparison(opt, eos, {})
    check("Comparison: energy per step and E(V) are not drawn on one pair of axes", len(cw.fig.axes) == 2)
    cw.update_comparison(eos, eos, {})
    check("Comparison: two EOS curves are still overlaid", len(cw.fig.axes) == 1)
    cw.destroy()

    for ch in root.winfo_children():
        ch.destroy()
    app = MaterialsWorkbenchApp(root)
    i18n.set_language("tr")
    app.open_workflow_results = lambda *a, **k: None
    res = {"final_energy_ev": -107.587665, "delta_e_ev": -0.00623, "fmax_ev_a": 0.00302, "steps": 2, "volume_a3": 136.268,
           "space_group": "I4_1/amd (141)", "space_group_symprec_a": 0.01, "space_group_tight": "Ima2 (46)", "opt_steps": steps}
    app._handle_workflow_finished({"workflow": "Workflow", "job_id": "JOB_WF_001", "output_dir": str(tmp), "model_family": "ORB",
                                   "model_variant": "orb-v3-conservative-inf-mpa", "device": "cpu", "counts": {"ok": 2, "failed": 0, "skipped": 0},
                                   "structures": [{"name": "anatase_p1", "steps": [{"id": "cell", "status": "ok", "results": res},
                                                                                    {"id": "opt", "status": "ok", "results": res}]}]})
    got = [app.results[k] for k in list(app.results)[-2:]]
    check("a finished job is stored as CELL and OPT", [g.kind for g in got] == ["CELL", "OPT"], str(got)[:200])
    seen = {}
    app.right_panel.set_inspector_content = lambda title, text: seen.update(title=title, text=text)
    app._refresh_inspector_panel()
    tr = dict(seen)
    check("Inspector in Turkish: Yapı optimizasyonu, no EOS, no bulk modulus",
          tr["title"].startswith("Sonuç — ") and "Yapı optimizasyonu" in tr["text"] and "EOS" not in tr["text"] and "bulk" not in tr["text"], str(tr))
    check("Inspector: both space groups when they differ", "Uzay grubu (0,01 Å): I4_1/amd (141)" in tr["text"] and "Uzay grubu (0,001 Å): Ima2 (46)" in tr["text"], tr["text"])
    check("Inspector: no leftover English or raw names", not any(x in tr["text"] for x in ("Type ", "Created", "source_job", "fmax_ev_a", "ins_")), tr["text"])
    i18n.set_language("en")
    app._refresh_inspector_panel()
    check("Inspector in English", seen["title"].startswith("Result — ") and "Geometry optimisation" in seen["text"] and "ins_" not in seen["text"], str(seen))
    root.destroy()

bad = [n for n, okk in results if not okk]
print(f"{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
