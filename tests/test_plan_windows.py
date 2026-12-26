"""Windows added by the development plan (needs Tk and a display; CI: xvfb-run). Parts without Tk are skipped.

Monte Carlo in the Workbench: settings window with its cost note, results page; "Add to paper package" from the
results window; the "draw the figures" box of the Active Learning paper package. Runs the worker with ASE's EMT
potential, so no model package is needed.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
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
                   capture_output=True, text=True, timeout=900, encoding="utf-8", errors="replace")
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
          "water_moves" in dlg.vars and "uncertainty_threshold" in dlg.vars and "2500" in hint, hint)
    from core.workflow.step_params import params_for as _pf0
    from ui.workbench.step_dialogs import choice_label as _cl0
    _m = {q.name: q for q in _pf0("mc")}
    dlg.vars["method"].set(_cl0(_m["method"], "metropolis")); dlg.vars["steps_unit"].set(_cl0(_m["steps_unit"], "step")); dlg.vars["n_equil"].set("200"); root.update()
    dlg.vars["n_prod"].set("5000"); root.update()
    check(f"MC settings ({lang}): the note follows the settings", "5200" in dlg.hint_var.get(), dlg.hint_var.get())
    dlg.vars["swap_pairs"].set(""); root.update()
    check(f"MC settings ({lang}): swap probability hidden without swap pairs", not dlg.rows["swap_prob"][0].winfo_ismapped())
    check(f"MC settings ({lang}): tempering rows hidden while tempering is off", dlg.rows["t_max_k"][0].winfo_manager() == ""
          and dlg.rows["n_replicas"][0].winfo_manager() == "")
    from core.workflow.step_params import params_for as _pf
    from ui.workbench.step_dialogs import choice_label as _cl
    _pd = {q.name: q for q in _pf("mc")}
    dlg.vars["tempering"].set(_cl(_pd["tempering"], "on")); root.update()
    dlg.vars["n_replicas"].set("4"); root.update()
    check(f"MC settings ({lang}): tempering rows shown, the note counts one energy per replica",
          dlg.rows["t_max_k"][0].winfo_manager() == "grid" and "20800" in dlg.hint_var.get(), dlg.hint_var.get())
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

# ---- results window: MC with parallel tempering and g(r) (plan stage 10a) ---------------------------------------------
cu = bulk("Cu", "fcc", a=3.6, cubic=True).repeat((2, 2, 2))
write(tmp / "Cu32.cif", cu)
spec_pt = dict(spec, structure_path=str(tmp / "Cu32.cif"), output_dir=str(tmp / "run_pt"), lang="en",
               steps=[{"id": "mc", "params": {"temperature_k": 300, "n_equil": 20, "n_prod": 80, "thin": 10, "seed": 2,
                                              "uncertainty_model": "none", "tempering": "on", "t_max_k": 900, "n_replicas": 3,
                                              "swap_every": 4, "rdf": True, "rdf_rmax": 3.5}}])
(tmp / "spec_pt.json").write_text(json.dumps(spec_pt), encoding="utf-8")
p = subprocess.run([sys.executable, "-u", str(ROOT / "services/calculators/mlip_worker.py"), str(tmp / "spec_pt.json"), str(tmp / "out_pt.json")],
                   capture_output=True, text=True, timeout=900, encoding="utf-8", errors="replace")
data_pt = json.loads((tmp / "out_pt.json").read_text(encoding="utf-8"))
st_pt = data_pt["structures"][0]["steps"][0]
check("worker: MC with parallel tempering ran", st_pt["status"] == "ok" and len(st_pt["results"]["tempering"]["replicas"]) == 3,
      (st_pt.get("error"), p.stdout[-400:]))
i18n.set_language("en", persist=False)
win3 = WorkflowResultsWindow(root, data_pt); root.update()
win3.tree.selection_set("s0_0"); win3._show(); root.update()
names = [n for n, _f in win3.page.figures]
tabs = [n for n, *_ in win3.page.tables]
check("results: tempering page (E and heat capacity against T) and g(r) page", "mc_tempering" in names and "rdf" in names, names)
check("results: tempering and g(r) tables for the paper package", "mc_tempering" in tabs and "rdf" in tabs, tabs)
win3.close()
win2.close()

# ---- GCMC (plan stage 8): settings screen with the cost estimate, results page, paper package -------------------------
from types import SimpleNamespace
from ui.workbench.step_screens import StepScreen
from ase.io import read as _read
_slit = bulk("Cu", "fcc", a=3.62, cubic=True).repeat((2, 2, 1)); _slit.cell[2, 2] = 3.62 + 6.0
_panel = SimpleNamespace(kind="bulk", atoms=_slit, detected_kind=("bulk", None), step_params={}, d3="none",
                         plan=SimpleNamespace(position=lambda cid: 0, extras=[], step_ids=["gcmc"]))
for lang in ("tr", "en"):
    i18n.set_language(lang, persist=False)
    scr = StepScreen.create(root, _panel, "gcmc"); root.update()
    rows = {}
    for fr_ in scr.summary_box.winfo_children():
        labs = [c.cget("text") for c in fr_.winfo_children()]
        if len(labs) == 2:
            rows[labs[0]] = labs[1]
    est = rows.get(i18n.t("ss_calls_estimate"))
    check(f"GCMC screen ({lang}): estimate of energy evaluations shown (3 points x 2500 + 302)", est == "7802", rows)
    scr.vars["pressures_kpa"].set("1"); root.update(); scr.refresh()
    rows = {c.winfo_children()[0].cget("text"): c.winfo_children()[1].cget("text") for c in scr.summary_box.winfo_children() if len(c.winfo_children()) == 2}
    check(f"GCMC screen ({lang}): the estimate follows the pressure list", rows.get(i18n.t("ss_calls_estimate")) == "2802", rows)
    notes = [c.cget("text") for c in scr.notes_box.winfo_children()]
    check(f"GCMC screen ({lang}): cost and dispersion notes", i18n.t("ss_note_gcmc_cost") in notes and i18n.t("ss_note_gcmc_dispersion") in notes, notes)
    on = lambda n: scr.boxes[n].winfo_manager() != ""                       # noqa: E731
    check(f"GCMC screen ({lang}): what the program settles itself is not asked", not {"pair_check", "max_molecules"} & set(scr.boxes)
          and not on("existing") and not on("region_z_min") and not on("molecule_2"))
    scr.vars["n_gases"].set(i18n.t("c_n_gases_3")); scr.vars["molecule"].set(i18n.t("c_molecule_co2")); scr.vars["y_1"].set("15"); scr.vars["y_2"].set("80,5")
    root.update(); scr.refresh()
    rows = {c.winfo_children()[0].cget("text"): c.winfo_children()[1].cget("text") for c in scr.summary_box.winfo_children() if len(c.winfo_children()) == 2}
    dec = "," if lang == "tr" else "."
    check(f"GCMC screen ({lang}): three gases, the last one is the rest", on("molecule_3") and on("y_2") and not on("y_3")
          and rows.get(i18n.t("ss_gcmc_gas")) == f"CO₂ 15 % · N₂ 80{dec}5 % · CH₄ 4{dec}5 %", rows)
    check(f"GCMC screen ({lang}): the hint names the rest", "CH₄" in scr.section_hints["ss_sec_gcmc_guest"].cget("text") and scr.section_hints["ss_sec_gcmc_guest"].winfo_manager() != "")
    scr.vars["y_2"].set("90"); root.update(); scr.refresh()
    check(f"GCMC screen ({lang}): shares over 100 % are named beside them", scr.section_hints["ss_sec_gcmc_guest"].cget("text") == i18n.t("pf_gcmc_share"))
    scr.vars["gcmc_mode"].set(i18n.t("c_gcmc_mode_widom")); root.update(); scr.refresh()
    check(f"GCMC screen ({lang}): the Henry constant takes one gas", not on("n_gases") and not on("molecule_2") and not on("y_1") and on("molecule"))
    check(f"GCMC screen ({lang}): molecule file row hidden until 'from a file' is chosen", not scr.boxes["molecule_file"].winfo_ismapped())
    scr.destroy()
i18n.set_language("tr", persist=False)
write(tmp / "slit.cif", _slit)
spec_g = {"structure_path": str(tmp / "slit.cif"), "output_dir": str(tmp / "run_g"), "model_family": "EMT", "model_variant": "",
          "device": "cpu", "lang": "tr", "chain": True, "on_fail": "stop",
          "steps": [{"id": "gcmc", "params": {"temperature_k": 300, "pressures_kpa": "1; 100", "n_equil": 20, "n_prod": 100, "thin": 10,
                                            "seed": 5, "uncertainty_model": "custom", "uncertainty_custom": "EMT/b", "uncertainty_every": 2}}]}
(tmp / "spec_g.json").write_text(json.dumps(spec_g), encoding="utf-8")
p = subprocess.run([sys.executable, "-u", str(ROOT / "services/calculators/mlip_worker.py"), str(tmp / "spec_g.json"), str(tmp / "out_g.json")],
                   capture_output=True, text=True, timeout=900, encoding="utf-8", errors="replace")
data_g = json.loads((tmp / "out_g.json").read_text(encoding="utf-8"))
check("worker: GCMC job ran", data_g["structures"][0]["steps"][0]["status"] == "ok", p.stdout[-400:])
win = WorkflowResultsWindow(root, data_g, on_paper_project=lambda parent: str(al.root)); root.update()
win.tree.selection_set("s0_0"); win._show(); root.update()
names = [n for n, _f in win.page.figures]
check("results: GCMC page has the isotherm, the count trace, the density map and the check plot",
      {"gcmc_isotherm", "gcmc_count", "gcmc_density_xy", "gcmc_uncertainty"} <= set(names), names)
check("results: GCMC page has the pair check with its curve and its table", "gcmc_pair" in names and "gcmc_pair" in [x[0] for x in win.page.tables], names)
folder = win.add_to_paper(al.root)
check("results: GCMC isotherm goes into the paper package (PNG, SVG, CSV)",
      folder is not None and (folder / "figure_gcmc_isotherm.png").exists() and (folder / "figure_gcmc_isotherm.svg").exists()
      and (folder / "gcmc_isotherm.csv").exists())
win.close()

# ---- Active Learning: the "draw the figures" box ------------------------------------------------------------------------
from active_learning.gui import App
top = tk.Toplevel(root)
app = App(top); top.update()
app.lang_var.set("TR"); top.update()
check("AL: figures box ticked by default, Turkish text", app.paper_figs.get() is True and "Şekilleri" in app.c_paper_figs.cget("text"))
app.lang_var.set("EN"); top.update()
check("AL: figures box follows the language", "figures" in app.c_paper_figs.cget("text"))
# ---- Active Learning: DFT program choice, HPC package buttons, large-structure box (plan items 6, 7) -------------------
app.lang_var.set("TR"); top.update()
check("AL: DFT program starts as CASTEP, run buttons active, HPC buttons labelled",
      app.dft_code_var.get() == "CASTEP" and str(app.b_runcastep.cget("state")) == "normal"
      and "HPC" in app.b_hpc.cget("text") and app.b_hpc_imp.cget("text"))
app.dft_code_var.set("VASP"); app._refresh(); top.update()
check("AL: VASP chosen: prepare/load texts change, local CASTEP run is off",
      "VASP" in app.b_prep.cget("text") and "VASP" in app.b_load.cget("text") and str(app.b_runcastep.cget("state")) == "disabled")
app.dft_code_var.set("CASTEP"); app._refresh(); top.update()
check("AL: back to CASTEP restores the old buttons", "VASP" not in app.b_prep.cget("text") and str(app.b_runcastep.cget("state")) == "normal")
check("AL: large-structure box off by default (old behaviour kept)", app.ext_on.get() is False and app.c_ext.cget("text"))
app.demo_project(); top.update()
app.ext_on.set(True); app.ext_max.set(1500); app._save_limits()
check("AL: ticking the box stores the limit in the project", app.session.limits()["external_max_atoms"] == 1500)
app.ext_on.set(False); app._save_limits()
check("AL: unticking sets it back to off", app.session.limits()["external_max_atoms"] == 0)
app.dft_code_var.set("DMol3"); app._refresh(); top.update()
check("AL: DMol3 offered as a separate engine, marked experimental, local run off",
      "DMol3" in app.b_prep.cget("text") and ("deneysel" in app.b_prep.cget("text") or "experimental" in app.b_prep.cget("text"))
      and str(app.b_runcastep.cget("state")) == "disabled")
app.dft_code_var.set("QE"); app._refresh(); top.update()
_cfg = [0]
app.tabs[3].bind("<Configure>", lambda e: _cfg.__setitem__(0, _cfg[0] + 1), add="+")
app.nb.select(app.tabs[3])
import time as _time
_t = _time.time()
while _time.time() - _t < 2:
    root.tk.dooneevent(tk._tkinter.ALL_EVENTS | tk._tkinter.DONT_WAIT)
check("AL: Quantum ESPRESSO offered; its cut-off and pseudopotential fields show; local run off",
      "Quantum ESPRESSO" in app.b_prep.cget("text") and bool(app.qe_frame.winfo_manager()) and str(app.b_runcastep.cget("state")) == "disabled")
check("AL: the DFT tab settles with the QE fields (no resize loop)", _cfg[0] < 50, _cfg[0])
app.qe_ppdir.set("/x/sssp"); app.qe_ecut.set("60"); app.qe_erho.set("480")
_p = app._profile()
check("AL: the QE fields go into the profile", _p.code == "qe" and _p.qe_ecutwfc_ry == 60 and _p.qe_ecutrho_ry == 480 and _p.qe_pseudo_dir == "/x/sssp")
app.dft_code_var.set("CASTEP"); app._refresh(); top.update()
check("AL: back to CASTEP hides the QE fields", not app.qe_frame.winfo_manager())
check("AL: fine-tune model box: MACE by default; SevenNet fixes the method to naive", app.ft_family.get() == "MACE"
      and str(app.cb_method.cget("state")) == "readonly")
app.ft_family.set("SevenNet"); app._ft_family_changed(); top.update()
check("AL: SevenNet chosen: method naive, method box off, note shown", app.method.get() == "naive" and str(app.cb_method.cget("state")) == "disabled"
      and "SevenNet" in app.l_ft_note.cget("text"))
app.ft_family.set("MACE"); app._ft_family_changed(); top.update()
check("AL: 'go on with what came back' is off when nothing is waiting", str(app.b_hpc_go.cget("state")) == "disabled" and app.b_hpc_go.cget("text"))
# ---- results window: cluster expansion page (plan stage 10c); results as the worker writes them ---------------------
ce_res = {"substitutions": {"Cu": ["Cu", "Au"]}, "cutoffs_a": [6.0, 4.5], "n_primitive_sites": 1, "n_enumerated": 36, "n_enumerated_total": 136,
          "n_random": 24, "relax": "none",
          "fit": {"n_parameters": 8, "n_nonzero": 8, "n_train": 60, "n_skipped": 0, "method": "ardr", "rmse_cv_mev": 1.3, "rmse_train_mev": 1.1,
                  "y_mlip_ev": [0.0, -0.1, -0.18, -0.12, 0.0], "y_ce_ev": [0.001, -0.099, -0.181, -0.121, -0.001],
                  "orbits": [{"order": 0, "radius_a": 0.0, "multiplicity": 1, "eci_mev": -120.0},
                             {"order": 2, "radius_a": 1.34, "multiplicity": 6, "eci_mev": 25.0}],
                  "reference_ev_site": {"Au": 0.43, "Cu": 0.12}, "mixing_energy": True},
          "mc": {"mode": "canonical", "supercell": [6, 6, 6], "n_sites": 216, "n_active_sites": 216, "temperatures_k": [1000, 600, 300],
                 "sweeps": 100, "rows": [{"temperature_k": tk, "mean_energy_ev_site": e, "energy_error_ev_site": 0.0002, "cv_kb_site": c,
                                          "cv_error_kb_site": 0.02, "acceptance": 0.3, "concentration": {}, "sro_first_shell": {"Au_Cu": a}}
                                         for tk, e, c, a in ((1000, -0.15, 0.06, -0.11), (600, -0.16, 0.15, -0.15), (300, -0.18, 0.11, -0.33))],
                 "lowest_t_energy_ev_site": -0.184}}
data_ce = {"output_dir": str(tmp), "structures": [{"name": "Cu", "structure_path": str(tmp / "Cu32.cif"), "kind": "bulk",
                                                   "steps": [{"id": "ce", "status": "ok", "results": ce_res, "files": [], "warnings": ["w"],
                                                              "headline": "CV", "params": {}}]}]}
for lang in ("tr", "en"):
    i18n.set_language(lang, persist=False)
    try:
        win4 = WorkflowResultsWindow(root, data_ce); root.update()
        win4.tree.selection_set("s0_0"); win4._show(); root.update()
        names4 = [n for n, _f in win4.page.figures]
        tabs4 = [n for n, *_ in win4.page.tables]
        check(f"results ({lang}): cluster expansion page: parity plot, ECI table, MC plot (E, Cv, SRO) and tables",
              "ce_parity" in names4 and "ce_mc" in names4 and "ce_parity" in tabs4 and "ce_mc" in tabs4, (names4, tabs4))
        win4.close()
    except Exception as exc:
        check(f"results ({lang}): cluster expansion page", False, repr(exc))
from ui.workbench.step_dialogs import StepSettingsDialog as _SD
dlg = _SD(root, "ce", [], {}, "bulk"); root.update()
check("CE settings: rows for substitutions, cutoffs, Monte Carlo; Δμ hidden in canonical mode",
      "substitutions" in dlg.vars and "mc_temperatures" in dlg.vars and dlg.rows["mc_dmu"][0].winfo_manager() == "")
dlg.destroy()

# ---- kinetic Monte Carlo window (plan stage 10b) ----------------------------------------------------------------------
from ui.workbench.kmc_dialog import KMCDialog, parse_temps
import tkinter.messagebox as _mb
_shown = []
_old = (_mb.showerror, _mb.showinfo)
_mb.showerror = lambda *a, **k: _shown.append(("error", a))
_mb.showinfo = lambda *a, **k: _shown.append(("info", a))
for lang in ("tr", "en"):
    i18n.set_language(lang, persist=False)
    kd = KMCDialog(root, out_dir=tmp / "kmc"); root.update()
    check(f"KMC window ({lang}): title and the hop table", kd.title() and tuple(kd.tree["columns"]) == ("from", "to", "ea", "nu", "disp", "m", "label"))
    kd.add_cubic_example(); root.update()
    check(f"KMC window ({lang}): the cubic example adds six hops", len(kd.tree.get_children()) == 6)
    kd.v["disp"].set("abc")
    ok = kd.add_from_form(); root.update()
    check(f"KMC window ({lang}): a bad row is refused with a message", ok is False and _shown and _shown[-1][0] == "error")
    kd.temps_var.set("400; 600"); kd.walkers_var.set("40"); kd.hops_var.set("300")
    res = kd.run(wait=True); root.update()
    check(f"KMC window ({lang}): run gives D at both temperatures and the report", res and len(res["points"]) == 2
          and all(q["d_m2_s"] > 0 for q in res["points"]) and "Arrhenius" in kd.txt.get("1.0", "end"))
    files = kd.save(str(tmp / f"kmc_{lang}")); root.update()
    check(f"KMC window ({lang}): CSV and Arrhenius plot saved", files and all(Path(f).exists() for f in files) and len(files) == 2, files)
    kd.tree.selection_set("0"); kd.remove_selected(); root.update()
    check(f"KMC window ({lang}): a selected row is removed", len(kd.rows) == 5)
    kd.destroy()
check("KMC: temperature list with ';', spaces and decimal commas", parse_temps("300; 400,5 500") == [300.0, 400.5, 500.0])
_mb.showerror, _mb.showinfo = _old
from services.i18n.i18n import translate_text as _tt
check("KMC: Tools menu entry translated", _tt("Kinetic Monte Carlo (NEB barriers)...", "tr") == "Kinetik Monte Carlo (NEB bariyerleri)...")

top.destroy()
root.destroy()
bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
