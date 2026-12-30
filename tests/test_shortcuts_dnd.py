"""Keyboard shortcuts and dropped files (plan stage 28).

Pure part: which dropped file is loaded as a structure, opened in a viewer, or skipped; how the dropped path list is
split. Window part (needs Tk and a display): the keys Ctrl+O, Ctrl+S, F5, Esc (asks first), F1 and Ctrl+/, the keys
shown in the menus, files dropped on the main window, on the reference comparison window and on the Active Learning
window. The drop itself is simulated (ui.dnd.drop), as no mouse can drag a file here; when tkinterdnd2 is installed the
drop targets must really be registered.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import importlib.util, json, os, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


import numpy as np
from ase.build import bulk
from ase.io import write
from fixtures.qe.fake_pwo import fake_pwo
from ui.workbench.shortcuts import plan_drop, SHORTCUTS, ACCEL

tmp = Path(tempfile.mkdtemp(prefix="dnd_"))
si = bulk("Si", "diamond", a=5.43)
write(tmp / "a.cif", si)
write(tmp / "CONTCAR", si, format="vasp")
(tmp / "si.pwo").write_text(fake_pwo(si, -100.0, np.zeros((2, 3)), steps=2) + "\n     JOB DONE.\n", encoding="utf-8")
(tmp / "notes.log").write_text("hello\n", encoding="utf-8")
(tmp / "blob.bin").write_bytes(b"\0\1")
job = tmp / "JOB_OPT_001"
job.mkdir()
(job / "results.json").write_text("{}", encoding="utf-8")
sdir = tmp / "structs"
sdir.mkdir()
for i in range(3):
    write(sdir / f"s{i}.xyz", si)
(sdir / "readme.txt").write_text("x", encoding="utf-8")
(tmp / "empty").mkdir()

plan = plan_drop([tmp / "a.cif", tmp / "CONTCAR", tmp / "si.pwo", tmp / "notes.log", tmp / "blob.bin", job, sdir,
                  tmp / "empty", tmp / "nothere.cif"])
acts = [(a, Path(p).name) for a, p in plan]
check("drop plan: structure files and VASP / QE outputs load as structures",
      ("structure", "a.cif") in acts and ("structure", "CONTCAR") in acts and ("structure", "si.pwo") in acts, str(acts))
check("drop plan: text opens in a viewer, an unknown file is skipped",
      ("view", "notes.log") in acts and ("skip", "blob.bin") in acts)
check("drop plan: a job folder opens its results; a folder of structures loads each (not its text files)",
      ("job", "JOB_OPT_001") in acts and [n for a, n in acts if n.startswith("s") and n.endswith(".xyz")] == ["s0.xyz", "s1.xyz", "s2.xyz"]
      and ("structure", "readme.txt") not in acts)
check("drop plan: an empty folder and a missing file are reported, not opened",
      ("empty", "empty") in acts and ("missing", "nothere.cif") in acts)
check("shortcut table: Ctrl+O, Ctrl+S, F5, Esc, F1, Ctrl+/",
      {"Ctrl+O", "Ctrl+S", "F5", "Esc", "F1", "Ctrl+/"} <= {s[1] for s in SHORTCUTS} and ACCEL["run"] == "F5")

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
    from ui import dnd
    from ui.workbench.workbench_window import MaterialsWorkbenchApp
    i18n.set_language("en", persist=False)

    def settle(ms=300):
        end = time.time() + ms / 1000
        while time.time() < end:
            root.update()
            time.sleep(0.02)

    check("paths: braces and file:// addresses are split into plain paths",
          dnd.split_paths(root, "{/tmp/My Files/a.cif} /tmp/b.cif file:///tmp/c%20d.cif")
          == [str(Path("/tmp/My Files/a.cif")), str(Path("/tmp/b.cif")), str(Path("/tmp/c d.cif"))])

    if importlib.util.find_spec("tkinterdnd2") is not None:
        got = []
        check("the program's own main window (a plain tk.Tk) takes drops too", dnd.register(root, got.extend), dnd.why_not(root))

    top = tk.Toplevel(root)
    top.geometry("1200x780+0+0")
    app = MaterialsWorkbenchApp(top)
    settle(700)
    sc = app.shortcuts
    has_dnd = importlib.util.find_spec("tkinterdnd2") is not None
    check("drop target on the main window " + ("registered (tkinterdnd2 installed)" if has_dnd else "skipped without tkinterdnd2"),
          sc.dnd_ok == has_dnd and hasattr(top, "_mlip_on_drop"), dnd.why_not(top))

    def accel(menu, label):
        for i in range(menu.index("end") + 1):
            try:
                if menu.type(i) == "command" and menu.entrycget(i, "label") in label:
                    return menu.entrycget(i, "accelerator")
            except tk.TclError:
                pass
        return None

    mb = app._menubar
    menus = {mb.entrycget(i, "label"): mb.nametowidget(mb.entrycget(i, "menu")) for i in range(mb.index("end") + 1)
             if mb.type(i) == "cascade"}
    m_file, m_calc, m_help = menus.get("File"), menus.get("Calculation"), menus.get("Help")
    check("menus show the keys: Load Structure Ctrl+O, Save Ctrl+S, Run F5, Stop Esc, Help F1, Shortcuts Ctrl+/",
          accel(m_file, ("Load Structure (CIF/XYZ/POSCAR)...",)) == "Ctrl+O" and accel(m_file, ("Save",)) == "Ctrl+S"
          and accel(m_calc, ("Run Job",)) == "F5" and accel(m_calc, ("Stop Job...",)) == "Esc"
          and accel(m_help, ("Workbench Help...",)) == "F1" and accel(m_help, ("Keyboard Shortcuts...",)) == "Ctrl+/",
          str(list(menus)))

    calls = []
    app.browse_structure = lambda: calls.append("open")
    app.run_active_compute_job = lambda: calls.append("run")
    app.open_help_window = lambda *a: calls.append("help")
    for seq in ("<Control-o>", "<F5>", "<F1>"):
        top.focus_force()
        app.viewer_3d.canvas.event_generate(seq)
        settle(150)
    check("keys: Ctrl+O loads a structure, F5 runs, F1 opens Help", calls == ["open", "run", "help"], str(calls))

    calls.clear()
    txt = tk.Text(top)
    txt.insert("1.0", "ab")
    txt.event_generate("<Control-o>")
    settle(150)
    check("Ctrl+O in a text box loads a structure and does not insert a line break",
          calls == ["open"] and txt.get("1.0", "end-1c") == "ab", repr(txt.get("1.0", "end-1c")))
    txt.destroy()

    running = {"v": False}
    stopped = []
    app.job_runner.is_running = lambda: running["v"]
    app.stop_active_compute_job = lambda: stopped.append(1)
    app.viewer_3d.canvas.event_generate("<Escape>")
    settle(150)
    check("Esc with no job running says so and stops nothing", not stopped and "No job is running" in app.status_var.get())
    asked = []
    answer = {"v": False}
    _ask = messagebox.askyesno
    messagebox.askyesno = lambda *a, **k: (asked.append(a[1] if len(a) > 1 else k.get("message")), answer["v"])[1]
    running["v"] = True
    app._active_job_id = "JOB_WF_003"
    app.viewer_3d.canvas.event_generate("<Escape>")
    settle(150)
    check("Esc while a job runs asks first (No keeps it running)", asked and "JOB_WF_003" in asked[0] and not stopped, str(asked))
    answer["v"] = True
    app.viewer_3d.canvas.event_generate("<Escape>")
    settle(150)
    check("Esc + Yes stops the job", stopped == [1])
    app.viewer_3d.canvas.event_generate("<F5>")
    settle(150)
    check("F5 while a job runs does not start another", calls == ["open"] and "already" in app.status_var.get().lower(),
          app.status_var.get())
    messagebox.askyesno = _ask
    running["v"] = False

    # Ctrl+S: an edited structure is saved as a new file, plus the note and the project memory
    app.load_sample_structure()
    settle(200)
    vw = app.viewer_3d
    vw.toggle_edit_mode(True)
    vw.selected_indices = [3]
    vw.edit_delete()
    saved = sc.do_save()
    proj = Path(app.project.project_dir)
    new = [n for n in saved if n.endswith(".cif")]
    check("Ctrl+S saves the edited structure as a new file, the project note and the project memory",
          new and (proj / "Structures" / new[0]).exists() and "project_notebook.md" in saved and len(saved) == 3
          and len(app.loaded_atoms[app.active_structure_id]) == 11, str(saved))
    vw.toggle_edit_mode(False)

    # dropping on the main window
    n_before = len(app.structures)
    res = sc.on_drop([str(tmp / "a.cif"), str(tmp / "si.pwo"), str(sdir), str(tmp / "notes.log"), str(job),
                      str(tmp / "blob.bin")])
    settle(300)
    keys = [k for k in app._popup_windows if str(k).startswith("file:")]
    check("drop on the main window: 5 structures loaded (cif, QE output, 3 from the folder)",
          res["structure"] == 5 and len(app.structures) >= n_before + 4 and app.active_structure_id == "s2", str(res))
    check("drop on the main window: the log and the job's results open in viewer windows, the unknown file is counted",
          res["view"] == 1 and res["job"] == 1 and res["skip"] == 1 and any("notes.log" in k for k in keys)
          and any("results.json" in k for k in keys), str(keys))
    check("drop on the main window: the status line says what happened", "5 structure(s) loaded" in app.status_var.get(),
          app.status_var.get())
    dnd.drop(top, [str(tmp / "CONTCAR")])
    settle(200)
    check("ui.dnd.drop goes through the registered handler", app.active_structure_id == "CONTCAR")

    # the reference comparison window
    write(proj / "ref.cif", si)
    write(proj / "m1.cif", si)
    win = app.open_reference_compare()
    settle(300)
    win.ref_var.set("")
    dnd.drop(win.ref_entry, [str(proj / "ref.cif"), str(proj / "m1.cif")])
    settle(200)
    paths = [win.tree.item(i, "values") for i in win.tree.get_children()]
    check("reference window: a file dropped on the reference box becomes the reference, the next one is added",
          win.ref_var.get() == str(proj / "ref.cif") and win.ref_atoms is not None and any("m1.cif" in str(v) for v in paths),
          str(paths)[:300])
    n = len(win.tree.get_children())
    dnd.drop(win, [str(tmp / "a.cif")])
    settle(200)
    check("reference window: files dropped elsewhere on it are added to compare",
          len(win.tree.get_children()) == n + 1 and win.ref_var.get() == str(proj / "ref.cif"))
    if has_dnd:
        check("reference window: both drop targets are registered", hasattr(win, "_mlip_on_drop") and hasattr(win.ref_entry, "_mlip_on_drop"))
    win.destroy()

    # the shortcut list
    w = sc.do_list()
    settle(200)
    rows = [r[0] for r in w.rows]
    check("Ctrl+/ lists the shortcuts and where files can be dropped", rows[:4] == ["Ctrl+O", "Ctrl+S", "F5", "Esc"]
          and {"F1", "Ctrl+/", "F11", "Ctrl+Space", "Ctrl+Z / Ctrl+Y", "Ctrl+N"} <= set(rows) and len(rows) == len(set(rows)), str(rows))
    w.destroy()

    # the Active Learning window: dropped files go into the pool
    from active_learning.gui import App
    al_top = tk.Toplevel(root)
    al = App(al_top)
    al.demo_project()
    t0 = time.time()
    while al.busy and time.time() - t0 < 60:
        settle(100)
    n_pool = len(al.session.pool())
    write(tmp / "al_new.extxyz", bulk("Cu", "fcc", a=3.6).repeat((2, 1, 1)))
    dnd.drop(al.outer, [str(tmp / "al_new.extxyz"), str(sdir)])
    t0 = time.time()
    settle(300)
    while al.busy and time.time() - t0 < 60:
        settle(100)
    check("Active Learning: a dropped file goes into the pool (a folder is left out)", len(al.session.pool()) == n_pool + 1,
          f"{n_pool} -> {len(al.session.pool())}")
    al_top.destroy()
    top.destroy()
    root.destroy()

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
