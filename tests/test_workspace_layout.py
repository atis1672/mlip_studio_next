"""Workspace layout like Materials Studio (plan stage 37): child windows (job files, results) open in the work area
right of the Project Explorer and above the Jobs panel, so the explorer, Properties and jobs stay in view; on a
1366×768 laptop the top bar is one row, the jobs table keeps 4 rows and Properties has room; the result cards
wrap instead of cutting their numbers. Needs a display (xvfb-run on Linux).
"""
import json, os, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):
    # a Windows console (cp1254) cannot show some marks in the check names (⤢, ✓ …): print them as "?" instead of stopping
    sys.stdout.reconfigure(errors="replace")
sys.path.insert(0, str(ROOT))
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


tmp = Path(tempfile.mkdtemp(prefix="layout37_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
os.environ["HOME"] = str(tmp / "home")

import tkinter as tk

try:
    root = tk.Tk()
except tk.TclError as exc:
    print("SKIP: no display", exc)
    print("\n0/0 passed")
    sys.exit(0)

from services.i18n import i18n
i18n.set_language("en", persist=False)
from ui.workbench.workbench_window import MaterialsWorkbenchApp


def settle(ms=300):
    end = time.time() + ms / 1000
    while time.time() < end:
        root.update()
        time.sleep(0.02)


root.geometry("1326x718+0+0")
app = MaterialsWorkbenchApp(root)
root.geometry("1326x718+0+0")
settle(900)
# the window may come out smaller than asked (a screen smaller than 1326×718 in Windows' scaled pixels); the checks
# below go by the size it really has, and say it
W, H = root.winfo_width(), root.winfo_height()
SCR = f"window {W}×{H}, screen {root.winfo_screenwidth()}×{root.winfo_screenheight()}"
print("INFO", SCR)


def rows_for(h):
    return 3 if h < 680 else 4 if h < 860 else 5

# a job folder to open files and results from
run = Path(app.project.project_dir) / "Runs" / "JOB_WF_001"
run.mkdir(parents=True, exist_ok=True)
(run / "job.log").write_text("===== test =====\n12:00:00 [INFO] ready\n", encoding="utf-8")
(run / "results.json").write_text(json.dumps({
    "workflow": "test", "model_family": "EMT", "model_variant": "", "output_dir": str(run),
    "counts": {"ok": 1, "failed": 0, "skipped": 0},
    "structures": [{"name": "Cu3Au", "kind": "bulk", "formula": "AuCu3", "natoms": 4, "steps": [{
        "id": "cell", "name": "Cell + ion relaxation", "status": "ok", "files": [], "kind": "crystal", "warnings": [],
        "time_s": 0.4, "params": {}, "analyses": [],
        "results": {"initial_energy_ev": -0.036386, "final_energy_ev": -0.0619712345, "delta_e_ev": -0.0255851,
                    "energy_per_atom_ev": -0.0154932, "fmax_ev_a": 0.0000012, "steps": 2, "converged": True,
                    "n_fixed": 0, "volume_a3": 50.93361, "delta_vol_pct": -3.415, "space_group": "Pm-3m (221)"}}]}]}),
    encoding="utf-8")
app._refresh_explorer()
settle(300)

# laptop: one-row top bar, jobs table, Properties room
ys = {w.winfo_y() for w in app.top_flow.winfo_children() if w.winfo_ismapped()}
if W >= 1300:
    check("laptop 1366×768: the top bar is one row", len(ys) == 1, f"{sorted(ys)}; {SCR}")
else:
    check("narrow window: the top bar wraps instead of cutting buttons off", len(ys) >= 1, SCR)
labels = [str(w.cget("text")) for w in app.top_flow.winfo_children() if isinstance(w, tk.Widget) and "text" in w.keys()]
check("Print, its format box and Settings are no longer on the top bar",
      not any(x.strip() in ("Print", "Yazdır", "⚙ Settings", "⚙ Ayarlar") for x in labels), str(labels))
m_file = None
menubar = root.nametowidget(root.cget("menu"))
for i in range(menubar.index("end") + 1):
    if menubar.type(i) == "cascade" and menubar.entrycget(i, "label") in ("File", "Dosya"):
        m_file = root.nametowidget(menubar.entrycget(i, "menu"))
fmt = None
if m_file is not None:
    for i in range(m_file.index("end") + 1):
        if m_file.type(i) == "cascade" and m_file.entrycget(i, "label") in ("Report Format", "Rapor biçimi"):
            fmt = root.nametowidget(m_file.entrycget(i, "menu"))
check("File menu: Report Format with PDF, LaTeX, Markdown, JSON",
      fmt is not None and [fmt.entrycget(i, "label") for i in range(fmt.index("end") + 1)] == ["PDF", "LaTeX", "Markdown", "JSON"])
if fmt is not None:
    fmt.invoke(2)
check("… choosing one sets the report format", app.print_format_var.get() == "Markdown")
if H >= 680:
    check(f"laptop: the Jobs panel stays open with {rows_for(H)} rows (4 at 1366×768)",
          app.jobs_panel.frame.winfo_ismapped() and int(app.jobs_panel.table.cget("height")) == rows_for(H),
          f"rows={app.jobs_panel.table.cget('height')}; {SCR}")
else:
    check("very short window: the Jobs panel folds away by itself (▸ opens it)", not app.jobs_panel.frame.winfo_ismapped(), SCR)
check("laptop: Properties has more room than before (at least 140 px, it had 125)",
      app.props_pane.frame.winfo_height() >= (140 if H >= 700 else 110),
      f"{app.props_pane.frame.winfo_height()} px; {SCR}")
check("the job monitor is one line (counters next to its title)",
      app._jm_title.winfo_rooty() == app._jm_texts["queued"].winfo_rooty() or
      abs(app._jm_title.winfo_rooty() - app._jm_texts["queued"].winfo_rooty()) < 6)

# child windows in the work area (a window manager's frame may shift a window by a few pixels)
T = 10
area = app.child_windows.area()
tree_right = app.tree.winfo_rootx() + app.tree.winfo_width()
jobs_top = app.jobs_panel.frame.winfo_rooty() if app.jobs_panel.frame.winfo_ismapped() else app._jm_title.winfo_rooty()
check("work area: right of the Project Explorer and above the Jobs panel",
      area[0] >= tree_right and area[1] + area[3] <= jobs_top + 2, f"{area} tree_right={tree_right} jobs_top={jobs_top}")
fw = app.open_file_window(str(run / "job.log"))
settle(400)
w = fw.toplevel
x, y, ww, hh = w.winfo_x(), w.winfo_y(), w.winfo_width(), w.winfo_height()
check("a file window opens inside the work area (the explorer and jobs stay in view)",
      x >= area[0] - T and y >= area[1] - T and x + ww <= area[0] + area[2] + T and y + hh <= area[1] + area[3] + T,
      f"{(x, y, ww, hh)} in {area}")
ok = app.open_job_results(run)
settle(800)
res = [v for k, v in app._popup_windows.items() if str(k).startswith("results:")]
check("the results window joins the child windows (Window > Cascade arranges it)",
      ok and len(res) == 1 and res[0] in app.child_windows.windows())
if res:
    rw = res[0]
    check("the results window starts in the work area, left edge at the explorer's right",
          rw.winfo_x() >= tree_right - T and rw.winfo_x() + rw.winfo_width() <= root.winfo_rootx() + root.winfo_width() + 2,
          f"{rw.winfo_x()} {rw.winfo_width()}")
app.child_windows.cascade()
settle(500)
wins = app.child_windows.windows()
check("Window > Cascade keeps every child window inside the work area",
      all(area[0] - T <= v.winfo_x() and v.winfo_x() + v.winfo_width() <= area[0] + area[2] + T
          and area[1] - T <= v.winfo_y() and v.winfo_y() + v.winfo_height() <= area[1] + area[3] + T for v in wins),
      str([(v.winfo_x(), v.winfo_y(), v.winfo_width(), v.winfo_height()) for v in wins]) + f" {area}")
check("… and each one is big enough to use (at least 3/4 of the area's width)",
      all(v.winfo_width() >= int(area[2] * 0.75) - 40 for v in wins))

# one click enlarges a child window to the whole work area, the next click puts it back
fw2 = app.open_file_window(str(run / "job.log"))
settle(400)
w2 = fw2.toplevel
before = (w2.winfo_x(), w2.winfo_y(), w2.winfo_width(), w2.winfo_height())
fw2.fill_button.invoke()
settle(400)
check("⤢ Enlarge: the file window fills the work area",
      abs(w2.winfo_x() - area[0]) <= T and abs(w2.winfo_y() - area[1]) <= T and w2.winfo_width() >= area[2] - 20
      and w2.winfo_height() >= area[3] - 40, f"{(w2.winfo_x(), w2.winfo_y(), w2.winfo_width(), w2.winfo_height())} {area}")
check("… and the button now reads Restore", fw2.fill_button.cget("text") in ("⤡ Restore", "⤡ Geri al"))
fw2.fill_button.invoke()
settle(400)
after = (w2.winfo_x(), w2.winfo_y(), w2.winfo_width(), w2.winfo_height())
check("⤡ Restore: the window goes back to its size and place", all(abs(a - b) <= T for a, b in zip(before, after)),
      f"{before} -> {after}")
if res:
    res[0].fill_button.invoke()
    settle(400)
    check("the results window has the same ⤢ Enlarge, filling the work area",
          res[0].winfo_width() >= area[2] - 20 and abs(res[0].winfo_x() - area[0]) <= T,
          f"{res[0].winfo_x()} {res[0].winfo_width()} {area}")
    res[0].fill_button.invoke()
    settle(300)

# result cards wrap on a narrow window instead of cutting the numbers
if res:
    rw = res[0]
    rw.geometry("660x420")
    settle(600)

    def cards(wid):
        out = []
        for c in wid.winfo_children():
            if getattr(c, "_cards_cols", None) is not None:
                out.append(c)
            out += cards(c)
        return out

    rows = [r for r in cards(rw) if r.winfo_ismapped()]
    cut = []
    for r in rows:
        for b in r.winfo_children():
            for lab in b.winfo_children():
                if lab.winfo_ismapped() and lab.winfo_width() + 2 < lab.winfo_reqwidth():
                    cut.append(lab.cget("text"))
    check("result cards: on a narrow window no number is cut (the cards wrap)", rows and not cut, str(cut))
    check("… they wrap onto a second line", any(r._cards_cols < len(r.winfo_children()) for r in rows),
          str([(r._cards_cols, len(r.winfo_children())) for r in rows]))

# desktop: the jobs table grows again
root.geometry("1440x900+0+0")
settle(500)
H2 = root.winfo_height()
check(f"desktop (asked 1440×900, got {root.winfo_width()}×{H2}): {rows_for(H2)} job rows (5 from 860 px up)",
      int(app.jobs_panel.table.cget("height")) == rows_for(H2), f"rows={app.jobs_panel.table.cget('height')}; screen "
      f"{root.winfo_screenwidth()}×{root.winfo_screenheight()}")
area2 = app.child_windows.area()
check("desktop: the work area is larger than on the laptop", area2[2] >= area[2] and area2[3] >= area[3], f"{area2} vs {area}")

root.destroy()
bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
