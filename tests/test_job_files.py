"""Tests for the job folders, the Properties pane and the jobs panel (plan stage 24).

The logic part needs only the standard library (ase for the structure rows). The window part needs Tk and a display
(CI: xvfb-run); it is skipped, and says so, when there is none.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import json, os, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
os.environ["MLIP_STUDIO_ROOT"] = tempfile.mkdtemp()
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
os.environ["HOME"] = tempfile.mkdtemp()

from services.i18n import i18n
from services.i18n.strings import STRINGS
from ui.workbench import job_files as jf

results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


i18n.set_language("en")

# ---- logic ---------------------------------------------------------------------------------------------------
tmp = Path(tempfile.mkdtemp())
check("file kinds by extension and name",
      [jf.file_kind(tmp / n) for n in ("a.cif", "POSCAR", "b.png", "c.log", "d.json", "e.bin")]
      == ["structure", "structure", "image", "text", "text", "other"])
check("a folder is a folder", jf.file_kind(tmp) == "folder")
(tmp / "z.log").write_text("x", encoding="utf-8"); (tmp / "a_step").mkdir(); (tmp / "B.cif").write_text("x", encoding="utf-8"); (tmp / "__pycache__").mkdir()
(tmp / ".hidden").write_text("x", encoding="utf-8")
check("job folder listing: folders first, then files by name, hidden and caches left out",
      [p.name for p in jf.list_dir(tmp)] == ["a_step", "B.cif", "z.log"], str([p.name for p in jf.list_dir(tmp)]))
check("job number from the id", jf.job_number("JOB_WF_007") == 7 and jf.job_number("custom") == 0)

job = {"id": "JOB_WF_001", "status": "Completed", "model": "MACE", "started": time.time() - 60,
       "spec": {"model_name": "MACE-MP-0b3 medium", "model_family": "MACE", "device": "cpu", "precision": "float64",
                "d3_dispersion": "none", "steps": [{"id": "opt", "params": {"fmax": 0.01}}, {"id": "eos"}, {"id": "md"}]}}
desc = jf.job_description(job)
check("job description: number, model and the calculations, with a count when there are more than two",
      desc.startswith("001 MACE-MP-0b3 medium · ") and "(+1)" in desc and " + " in desc, desc)
check("job description of a job with no steps is the number and model only",
      jf.job_description({"id": "JOB_OPT_012", "spec": {"model_name": "ORB"}}) == "012 ORB")

proj = Path(tempfile.mkdtemp())
run = proj / "Runs" / "JOB_WF_001"
(run / "01_opt").mkdir(parents=True)
(run / "results.json").write_text(json.dumps({
    "model_family": "MACE", "model_variant": "mace-mp-0b3-medium", "time_s": 83.4,
    "counts": {"ok": 1, "failed": 0, "skipped": 0},
    "structures": [{"name": "TiO2", "steps": [{"id": "opt", "status": "ok",
                                              "results": {"final_energy_ev": -100.912345, "fmax_ev_a": 0.009}}]}]}), encoding="utf-8")
rows = dict(jf.job_properties(job, run))
check("job properties: model, calculations, device, D3 and fmax from the job's settings",
      rows.get("Model") == "MACE-MP-0b3 medium" and "Geometry" in rows.get("Calculations", "") and rows.get("D3") == "none"
      and rows.get("fmax") == "0.01 eV/Å" and rows.get("Device") == "cpu / float64", str(rows))
check("job properties: duration, step counts and the final energy from results.json",
      rows.get("Duration") == "00:01:23" and rows.get("Final energy") == "-100.912345 eV" and "1 ok" in rows.get("Steps", ""),
      str(rows))
check("job properties: start time and results folder", "Started" in rows and rows.get("Folder") == str(run))

old = proj / "Runs" / "JOB_OPT_004"
old.mkdir()
(old / "results.json").write_text(json.dumps({"model_family": "ORB", "counts": {"ok": 0, "failed": 1},
                                              "structures": [{"steps": [{"id": "opt"}]}]}), encoding="utf-8")
(proj / "Runs" / "JOB_EOS_005").mkdir()
dj = jf.disk_jobs(proj, {"JOB_WF_001"})
check("job folders of earlier sessions are found, the ones already listed are not",
      sorted(j["id"] for j in dj) == ["JOB_EOS_005", "JOB_OPT_004"], str([j["id"] for j in dj]))
check("a job folder whose results show only failures is Failed; one without results is Unknown",
      {j["id"]: j["status"] for j in dj} == {"JOB_OPT_004": "Failed", "JOB_EOS_005": "Unknown"})

check("filter keeps rows whose name or value contains the text, case ignored",
      jf.filter_rows([("Model", "MACE"), ("D3", "none"), ("Folder", "/x/mace")], "mace") == [("Model", "MACE"), ("Folder", "/x/mace")]
      and len(jf.filter_rows([("a", "b")], "")) == 1)
fp = dict(jf.file_properties(run / "results.json"))
check("file properties: name, kind, size, date and folder",
      fp.get("Name") == "results.json" and fp.get("Kind") == "text" and fp.get("Size", "").endswith("kB")
      and fp.get("Folder") == str(run), str(fp))

try:
    from ase.build import bulk
    from ase.io import write
    a = bulk("Si", "diamond", a=5.43, cubic=True)
    write(str(run / "01_opt" / "opt_final.cif"), a)
    sp = dict(jf.structure_properties(a))
    check("structure properties: formula, atoms, cell, volume and density",
          sp.get("Formula") == "Si8" and sp.get("Atoms") == "8" and sp.get("Cell a b c", "").startswith("5.4300")
          and abs(float(sp["Density"].split()[0]) - 2.329) < 0.01, str(sp))
    rs = jf.read_structure(run / "01_opt" / "opt_final.cif")
    check("a structure file is read back", rs is not None and len(rs) == 8)
    check("a file that is not a structure reads as None", jf.read_structure(run / "results.json") is None)
    have_ase = True
except ImportError:
    print("SKIP structure rows (ase is not installed)")
    have_ase = False

i18n.set_language("tr")
check("Turkish labels for the properties", dict(jf.job_properties(job, run)).get("Son enerji") == "-100.912345 eV")
i18n.set_language("en")
missing = [k for k in ("jf_props", "jf_filter", "jf_props_empty", "jf_jobs_empty", "jf_stop_confirm", "jf_st_skipped",
                       "jf_rerun_done", "jf_rerun_none", "jf_open_folder")
           + tuple(f"jf_col_{c}" for c in jf.JOB_COLS) if k not in STRINGS or not all(STRINGS[k].get(l) for l in ("tr", "en"))]
check("every text of the job panels has Turkish and English", not missing, str(missing))

# ---- window -----------------------------------------------------------------------------------------------------
try:
    import tkinter as tk
    root = tk.Tk()
except Exception as exc:  # no display
    print(f"SKIP window part ({exc})")
    root = None

if root is not None:
    from ui import theme
    from ui.workbench.workbench_window import MaterialsWorkbenchApp
    from tkinter import messagebox

    def settle(ms=300):
        end = time.time() + ms / 1000
        while time.time() < end:
            root.update()
            time.sleep(0.02)

    root.geometry("1366x860+0+0")
    app = MaterialsWorkbenchApp(root)
    settle(600)
    root.geometry("1366x860+0+0")
    settle()

    # a finished job with its folder, and a queued one
    jid = "JOB_WF_001"
    d = app._run_dir(jid)
    (d / "01_opt").mkdir(parents=True, exist_ok=True)
    (d / "results.json").write_text((run / "results.json").read_text(encoding="utf-8"), encoding="utf-8")
    (d / "summary.md").write_text("# Summary\nok\n", encoding="utf-8")
    (d / "01_opt" / "opt.log").write_text("Step Energy\n0 -100.1\n1 -100.9\n", encoding="utf-8")
    png_ok = False
    try:
        from PIL import Image
        Image.new("RGB", (60, 40), "white").save(d / "01_opt" / "energy.png")
        png_ok = True
    except ImportError:
        pass
    if have_ase:
        write(str(d / "01_opt" / "opt_final.cif"), a)
        write(str(d / "final_structure.cif"), a)
    spec = dict(job["spec"], structure_path=str(d / "final_structure.cif"), workflow="Workflow", job_id=jid, output_dir=str(d))
    app.jobs.append({"id": jid, "kind": "WorkflowJob", "model": "MACE", "status": "Completed", "progress": 100,
                     "elapsed": "00:01:23", "started": time.time() - 90, "spec": spec})
    app.jobs.append({"id": "JOB_WF_002", "kind": "WorkflowJob", "model": "SevenNet", "status": "Queued", "progress": 0,
                     "spec": {"model_name": "SevenNet-0", "steps": [{"id": "eos"}]}})
    app._refresh_explorer()
    app._jobs_open = True
    app._sync_jobs_panel()
    app._refresh_job_monitor()
    settle()

    tree = app.tree

    def find(parent, text):
        return next((n for n in tree.get_children(parent) if text in tree.item(n, "text")), None)

    jobs_node = next((n for n in tree.get_children("") for c in [n] if "Jobs" in tree.item(c, "text")), None)
    if jobs_node is None:  # the Jobs node may sit one level down
        for top in tree.get_children(""):
            jobs_node = jobs_node or find(top, "Jobs")
    jnode = find(jobs_node, "001 MACE-MP-0b3 medium") if jobs_node else None
    check("explorer: the job is listed with its number, model and calculations", jnode is not None,
          str([tree.item(n, "text") for n in tree.get_children(jobs_node)] if jobs_node else "no Jobs node"))
    if jnode:
        tree.item(jnode, open=True); tree.focus(jnode); app._on_tree_open(); settle()
        names = [tree.item(n, "text") for n in tree.get_children(jnode)]
        check("explorer: opening a job lists its folder's step folders and files",
              any("01_opt" in x for x in names) and any("results.json" in x for x in names), str(names))
        step = find(jnode, "01_opt")
        tree.item(step, open=True); tree.focus(step); app._on_tree_open(); settle()
        files = [tree.item(n, "text") for n in tree.get_children(step)]
        check("explorer: a step folder opens lazily with its files", any("opt.log" in x for x in files), str(files))

        tree.selection_set(jnode); tree.focus(jnode); settle()
        prow = dict(app.props_pane.rows)
        check("Properties: a selected job shows model, final energy and folder",
              prow.get("Model") == "MACE-MP-0b3 medium" and prow.get("Final energy") == "-100.912345 eV"
              and prow.get("Folder") == str(d), str(prow))
        app.props_pane.filter_var.set("energy"); settle(100)
        shown = [app.props_pane.table.item(i, "values")[0] for i in app.props_pane.table.get_children()]
        check("Properties: the filter leaves only the matching rows", shown == ["Final energy"], str(shown))
        first = app.props_pane.table.get_children()[0]
        app.props_pane._show_detail(first)
        check("Properties: the whole value of a row is written under the table",
              app.props_pane.detail.cget("text") == "Final energy: -100.912345 eV")
        app.props_pane.filter_var.set(""); settle(100)

        logn = find(step, "opt.log")
        tree.selection_set(logn); tree.focus(logn); settle()
        check("Properties: a selected file shows its kind and size", dict(app.props_pane.rows).get("Kind") == "text")
        if have_ase:
            cn = find(step, "opt_final.cif")
            tree.selection_set(cn); tree.focus(cn); settle()
            check("Properties: a selected structure file shows formula and cell",
                  dict(app.props_pane.rows).get("Formula") == "Si8" and "Cell a b c" in dict(app.props_pane.rows))

        n_before = len(app.child_windows.windows())
        fw_t = app.open_file_window(str(d / "01_opt" / "opt.log")); settle()
        check("a text file opens in a text child window with its content",
              fw_t.kind == "text" and "-100.9" in fw_t.text.get("1.0", "end"))
        if png_ok:
            fw_i = app.open_file_window(str(d / "01_opt" / "energy.png")); settle()
            check("a picture opens in a picture child window", fw_i.kind == "image" and fw_i.toplevel.winfo_exists())
        if have_ase:
            fw_s = app.open_file_window(str(d / "01_opt" / "opt_final.cif")); settle(500)
            check("a structure opens in a 3D child window", fw_s.kind == "structure" and getattr(fw_s, "viewer", None) is not None)
            area = app.child_windows.area()
            check("the 3D child window is large enough to use (at least 70 % of the area's width)",
                  fw_s.toplevel.winfo_width() >= min(720, int(area[2] * 0.7)) - 10,
                  f"{fw_s.toplevel.winfo_width()} of {area[2]}")
        check("file windows join the child windows that Window > Cascade arranges",
              len(app.child_windows.windows()) > n_before and fw_t.toplevel in app.child_windows.windows())
        fw_t = app.open_file_window(str(d / "01_opt" / "opt.log")); settle()
        check("opening the same file again replaces its window instead of adding one",
              sum(1 for w in app.child_windows.windows() if w.title().startswith("opt.log")) == 1)
        app.child_windows.cascade(); settle()

    # jobs panel
    tbl = app.jobs_panel.table
    vals = [tbl.item(i, "values") for i in tbl.get_children()]
    check("jobs panel: one row per job with description, id, model, status, progress, start and folder",
          len(vals) == 2 and vals[0][1] == jid and vals[0][3] == "Completed" and vals[0][4] == "100 %"
          and vals[0][6] == f"Runs/{d.name}" and vals[1][3] == "Queued" and vals[1][6] == "–", str(vals))
    sel_before = tbl.get_children()[0]
    tbl.selection_set(sel_before)
    app._fill_jobs_panel(); settle(100)
    check("jobs panel: a refresh keeps the rows and the selection", tbl.selection() == (sel_before,))

    n_jobs = len(app.jobs)
    orig_info = messagebox.showinfo
    messagebox.showinfo = lambda *a, **k: None
    try:
        new_id = app._jobs_rerun(jid)
    finally:
        messagebox.showinfo = orig_info
    settle()
    new = next((j for j in app.jobs if j["id"] == new_id), None)
    check("Run again queues a copy with the same settings and a new id and folder",
          new is not None and len(app.jobs) == n_jobs + 1 and new["status"] == "Queued" and new_id != jid
          and new["spec"].get("model_name") == spec["model_name"] and new["spec"].get("output_dir") != spec["output_dir"],
          str(new))
    check("the new queued job shows in the jobs panel", any(tbl.item(i, "values")[1] == new_id for i in tbl.get_children()))

    orig_ask = messagebox.askyesno
    messagebox.askyesno = lambda *a, **k: False
    app._jobs_stop("JOB_WF_002"); settle()
    check("Stop asks first; No leaves the queued job in the queue",
          next(j for j in app.jobs if j["id"] == "JOB_WF_002")["status"] == "Queued")
    messagebox.askyesno = lambda *a, **k: True
    app._jobs_stop("JOB_WF_002"); settle()
    messagebox.askyesno = orig_ask
    check("Stop on a queued job takes it out of the queue",
          next(j for j in app.jobs if j["id"] == "JOB_WF_002")["status"] == "Stopped")
    app._jobs_stop(jid, ask=False)
    check("Stop does nothing to a finished job", next(j for j in app.jobs if j["id"] == jid)["status"] == "Completed")

    app._jobs_show(jid); settle()
    check("Show its files selects the job in the explorer",
          tree.focus() and jid in str(tree.item(tree.focus(), "values")))

    app.toggle_jobs_panel(); settle()
    check("the ▾ / ▸ button closes the jobs panel", not app.jobs_panel.frame.winfo_ismapped() and app.btn_jobs_toggle.cget("text") == "▸")
    app.toggle_jobs_panel(); settle()
    check("… and opens it again", app.jobs_panel.frame.winfo_ismapped())
    root.geometry("1024x640+0+0"); settle(400)
    check("a short window shows fewer job rows (but at least 3)", int(tbl.cget("height")) == 3, tbl.cget("height"))
    root.geometry("1366x860+0+0"); settle(300)
    app._jobs_user_choice = False          # as at start, before the user has used ▾ / ▸
    root.geometry("1024x600+0+0"); settle(400)
    check("on a short window the jobs panel folds away by itself", not app.jobs_panel.frame.winfo_ismapped())
    root.geometry("1366x860+0+0"); settle(400)
    check("… and comes back when the window grows", app.jobs_panel.frame.winfo_ismapped())

    app.lang_var.set("tr"); app._on_lang_change(); settle()
    check("language: the panels switch to Turkish",
          app.props_pane.frame.cget("text") == "Özellikler" and tbl.heading("status", "text") == "Durum")
    app.lang_var.set("en"); app._on_lang_change(); settle()

    app.set_theme("dark"); settle(300)
    from tests.ui_audit import light_patches
    check("dark theme: no light patches in the Properties pane and the jobs panel",
          not light_patches(app.props_pane.frame) and not light_patches(app.jobs_panel.frame),
          str(light_patches(app.props_pane.frame) + light_patches(app.jobs_panel.frame)))
    if jnode:
        check("dark theme: file windows have no light patches", not light_patches(fw_t.toplevel), str(light_patches(fw_t.toplevel)))
    app.set_theme("light"); settle()
    root.destroy()

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
