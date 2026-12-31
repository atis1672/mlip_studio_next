"""Tests for the start screen and the Workbench guide.

The logic parts need only the standard library. The sample structure needs ase; the window part needs Tk and a
display (CI: xvfb-run). Parts whose requirements are missing are skipped and say so.
"""
import json, os, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
os.environ["MLIP_STUDIO_LANG"] = "tr"

from core import start_menu
from core.workflow import guide
from services.i18n.strings import STRINGS, UI_PAIRS
from services.i18n.strings_guide import GUIDE_STRINGS, GUIDE_UI_PAIRS

ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):                             # output sent to a file or a pipe on Windows
    sys.stdout.reconfigure(errors="replace")
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


def write_run(runs, job, structures):
    d = Path(runs) / job
    d.mkdir(parents=True, exist_ok=True)
    (d / "results.json").write_text(json.dumps({"workflow": "Workflow", "structures": structures}), encoding="utf-8")


# ---- guide: step logic ------------------------------------------------------------------------------
tmp = Path(tempfile.mkdtemp())
proj = tmp / "proj"
runs = proj / "Runs"
cif = proj / "Structures" / "TiO2.cif"
cif.parent.mkdir(parents=True)
cif.write_text("data_x\n", encoding="utf-8")

st = guide.guide_state("", "", [])
check("guide: nothing loaded -> load step", st["key"] == "load" and st["index"] == 0 and st["done"] == [])
check("guide: nothing loaded but a job running -> running", guide.guide_state("", "", [], running=True)["key"] == "running")
check("guide: no Runs folder -> no records", guide.scan_runs(runs) == [])

st = guide.guide_state(str(cif), "TiO2", guide.scan_runs(runs))
check("guide: structure loaded, nothing run -> relax", st["key"] == "relax" and st["index"] == 1 and st["done"] == ["load"])

relaxed = proj / "Runs" / "JOB_WF_001" / "01_cell" / "relaxed.extxyz"
relaxed.parent.mkdir(parents=True)
relaxed.write_text("x", encoding="utf-8")
write_run(runs, "JOB_WF_001", [{"name": "TiO2", "path": str(cif), "steps": [
    {"id": "cell", "status": "ok", "files": [str(relaxed)]}]}])
recs = guide.scan_runs(runs)
st = guide.guide_state(str(cif), "TiO2", recs)
check("guide: after cell relaxation -> md", st["key"] == "md" and "relax" in st["done"])
st = guide.guide_state(str(relaxed), "relaxed", recs)
check("guide: the relaxed file the run wrote counts as relaxed", st["key"] == "md")
other = proj / "Structures" / "SrTiO3.cif"
other.write_text("data_y\n", encoding="utf-8")
check("guide: another structure is not relaxed by that run", guide.guide_state(str(other), "SrTiO3", recs)["key"] == "relax")

write_run(runs, "JOB_WF_002", [{"name": "TiO2", "path": str(cif), "steps": [
    {"id": "opt", "status": "failed", "files": []}]}])
check("guide: a failed step does not count", guide.guide_state(str(other), "SrTiO3", guide.scan_runs(runs))["key"] == "relax"
      and guide.guide_state(str(cif), "TiO2", guide.scan_runs(runs))["key"] == "md")

traj = proj / "Runs" / "JOB_WF_003" / "01_nvt" / "nvt_trajectory.extxyz"
traj.parent.mkdir(parents=True)
traj.write_text("x", encoding="utf-8")
write_run(runs, "JOB_WF_003", [{"name": "TiO2", "path": str(cif), "steps": [
    {"id": "nvt", "status": "ok", "files": [str(traj), str(traj.parent / "nvt_last_frame.extxyz")]}]}])
recs = guide.scan_runs(runs)
st = guide.guide_state(str(cif), "TiO2", recs, guide.load_sent(proj))
check("guide: after MD -> send, with the trajectory found", st["key"] == "send" and st["trajectory"] == str(traj) and "md" in st["done"])
guide.mark_sent(proj, str(traj))
guide.mark_sent(proj, str(traj))
check("guide: a sent trajectory is remembered once", guide.load_sent(proj) == [str(traj)])
st = guide.guide_state(str(cif), "TiO2", recs, guide.load_sent(proj))
check("guide: after sending the path is finished, nothing is highlighted", st["key"] == "done" and st["index"] == len(guide.STEPS) == 4 and "send" in st["done"])
check("guide: running hides the step but keeps the strip", guide.guide_state(str(cif), "TiO2", recs, guide.load_sent(proj), running=True)["key"] == "running")

traj.unlink()
st = guide.guide_state(str(cif), "TiO2", guide.scan_runs(runs), [])
check("guide: MD done but its trajectory deleted -> nothing to send, finished", st["key"] == "done" and st["trajectory"] is None)

(runs / "JOB_BAD").mkdir()
(runs / "JOB_BAD" / "results.json").write_text("{oops", encoding="utf-8")
check("guide: a damaged results.json is skipped", len(guide.scan_runs(runs)) == 3)
check("guide: damaged guide file reads as nothing sent", (proj / guide.GUIDE_FILE).write_text("[1", encoding="utf-8") and guide.load_sent(proj) == [])

check("guide: relax picks cell + ions for a bulk crystal with stress", guide.calcs_for("relax", "bulk", True) == ["cell"])
check("guide: relax picks positions only for a slab or a model without stress",
      guide.calcs_for("relax", "slab", True) == ["opt"] and guide.calcs_for("relax", "bulk", False) == ["opt"])
check("guide: md picks NVT, other steps pick nothing", guide.calcs_for("md", "bulk", True) == ["nvt"] and guide.calcs_for("paper", "bulk", True) == [])

from core.workflow.calc_catalog import CALCS
_ids = {c.id for c in CALCS}
check("guide: the calculations it pre-selects exist", {"cell", "opt", "nvt"} <= _ids and set(guide.RELAX_IDS + guide.MD_IDS) <= _ids)

# ---- start screen data --------------------------------------------------------------------------------
check("start: no arguments -> plain Workbench", start_menu.parse_start_args([]) == {"start": False, "sample": False, "project": None, "model": None})
a = start_menu.parse_start_args(["--start", "--sample", "--project", "/x/p", "--model", "m.model"])
check("start: arguments read", a == {"start": True, "sample": True, "project": "/x/p", "model": "m.model"})
check("start: a flag without its value is ignored", start_menu.parse_start_args(["--project"])["project"] is None)

state = tmp / "state"
state.mkdir()
check("start: no last Workbench project", start_menu.last_workbench_project(state) is None)
from core.project.project_model import Project
_p = Project(name="Anataz deneme", location=tmp / "wb")
_p.initialize()
(state / "last_project.json").write_text(json.dumps({"path": str(_p.project_dir)}), encoding="utf-8")
lw = start_menu.last_workbench_project(state)
check("start: last Workbench project found with its name", lw is not None and lw["name"] == "Anataz deneme")
_p2 = Project(name="/MIL125_Ti_updt_OPT_cif", location=tmp / "wb2")
_p2.initialize()
(state / "last_project.json").write_text(json.dumps({"path": str(_p2.project_dir)}), encoding="utf-8")
lw2 = start_menu.last_workbench_project(state)
check("start: a project name taken from a path is shown without its leading slash", lw2 is not None and lw2["name"] == "MIL125_Ti_updt_OPT_cif")
(state / "last_project.json").write_text(json.dumps({"path": str(tmp / "gone")}), encoding="utf-8")
check("start: a deleted last project is not offered", start_menu.last_workbench_project(state) is None)
(state / "last_project.json").write_text("{bad", encoding="utf-8")
check("start: a damaged state file is not offered", start_menu.last_workbench_project(state) is None)

al_root = tmp / "al"
check("start: no Active Learning projects", start_menu.last_al_project(al_root) is None)
try:
    from active_learning.project import create_named
    create_named(al_root, "Havuz 1")
    la = start_menu.last_al_project(al_root)
    check("start: last Active Learning project found", la is not None and la["name"] == "Havuz 1" and la["round"] >= 0)
except ImportError as exc:
    print(f"SKIP Active Learning project ({exc})")

old_root = os.environ.pop("MLIP_STUDIO_ROOT", None)
check("start: state folder follows the Workbench rule (program folder)", start_menu.workbench_state_dir() == ROOT / ".workbench_state")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "home")
check("start: state folder follows MLIP_STUDIO_ROOT", start_menu.workbench_state_dir() == tmp / "home" / ".workbench_state")
os.environ.pop("MLIP_STUDIO_ROOT")
if old_root:
    os.environ["MLIP_STUDIO_ROOT"] = old_root

# ---- texts ------------------------------------------------------------------------------------------
keys = list(GUIDE_STRINGS)
check("texts: all start and guide texts are in the catalogue", all(k in STRINGS for k in keys))
check("texts: every text exists in Turkish and English", all(STRINGS[k].get("tr") and STRINGS[k].get("en") for k in keys))
check("texts: placeholders match in both languages",
      all(all((ph in STRINGS[k]["tr"]) == (ph in STRINGS[k]["en"]) for ph in ("{n}", "{r}", "{msg}", "{calc}")) for k in keys))
need = [f"start_{c}" for c in ("wb", "al", "paper")] + [f"start_{c}_d" for c in ("wb", "al", "paper")] + ["start_pc", "pc_title", "pc_text", "pc_open", "pc_download"]
need += [f"start_paper_{s}" for s in start_menu.PAPER_STEPS]
need += [f"guide_step_{s}" for s in guide.STEPS] + [f"guide_{s}" for s in guide.STEPS if s != "relax"] + ["guide_relax", "guide_running"]
missing = [k for k in need if k not in STRINGS]
check("texts: every key the screens ask for exists", not missing, ", ".join(missing))
check("texts: menu entries translate", all(p in UI_PAIRS for p in GUIDE_UI_PAIRS))
_wb = (ROOT / "ui" / "workbench" / "menus.py").read_text(encoding="utf-8")
check("Tools menu: one entry points to Physics Campus; the two laboratory entries are gone (stage 52)",
      '"Physics Laboratories: Physics Campus..."' in _wb and '"Particle Lab' not in _wb and '"Optics & Laser' not in _wb
      and ("Physics Laboratories: Physics Campus...", "Fizik laboratuvarları: Physics Campus...") in UI_PAIRS)
check("texts: the Help menu entries the window adds have Turkish pairs",
      all(f'"{en}"' in _wb for en, _tr in GUIDE_UI_PAIRS))

# ---- launchers ---------------------------------------------------------------------------------------
for name in ("MLIP_Start.bat", "MLIP_Start.sh", "MLIP_Start.command"):
    txt = (ROOT / name).read_text(encoding="utf-8")
    check(f"launcher {name}: opens the start screen", "launch_workbench.py" in txt and "--start" in txt)
_iss = (ROOT / "packaging" / "windows" / "MLIPStudioNext.iss").read_text(encoding="utf-8-sig")
check("installer (.exe): start screen shortcut with --start", 'MLIP Start"; Filename: "{app}\\{#MyAppExe}"; Parameters: "--start"' in _iss)
_ps = (ROOT / "installer" / "install.ps1").read_text(encoding="utf-8-sig")
check("installer (source): desktop shortcut is the start screen, old third window removed",
      "$StartName.lnk" in _ps and "' --start'" in _ps and "launch_studio_next.py" not in _ps)
check("installer (source): shortcuts carry the program's icon, not Python's",
      "packaging\\icon.ico" in _ps and (ROOT / "packaging" / "icon.ico").exists())
for name, first_window in (("launch_workbench.py", "choice = run_start_screen()"), ("launch_studio_next.py", "root = tk.Tk()"),
                           ("launch_active_learning.py", "main(project=")):
    txt = (ROOT / name).read_text(encoding="utf-8")
    check(f"taskbar: {name} takes its own identity before the first window",
          0 <= txt.find("set_taskbar_identity()") < txt.find(first_window))
from core import app_icon as _icon  # noqa: E402
_was = _icon.set_taskbar_identity()
check("taskbar: Windows accepts the program's identity, other systems are left alone", _was == sys.platform.startswith("win"))
if _was:
    import ctypes
    _id = ctypes.c_wchar_p()
    ctypes.windll.shell32.GetCurrentProcessExplicitAppUserModelID(ctypes.byref(_id))
    check("taskbar: the identity is the program's, not Python's", _id.value == _icon.APP_ID)
_al = (ROOT / "launch_active_learning.py").read_text(encoding="utf-8")
check("Active Learning: --demo starts the example", 'demo="--demo" in argv' in _al)

# ---- sample structure (needs ase) ---------------------------------------------------------------------
try:
    import ase  # noqa: F401
    from ase.io import read
    from core.sample_structure import SAMPLE_NAME, write_sample
    p = write_sample(tmp / "sample" / "Structures")
    at = read(str(p))
    check("sample: 12-atom anatase written as CIF", p.name == SAMPLE_NAME and len(at) == 12
          and at.get_chemical_formula() in ("O8Ti4", "Ti4O8") and abs(at.cell.lengths()[2] - 9.514) < 1e-3)
    p.write_text(p.read_text(encoding="utf-8") + "# user edit\n", encoding="utf-8")
    write_sample(p.parent)
    check("sample: an existing file is never overwritten", p.read_text(encoding="utf-8").endswith("# user edit\n"))
except ImportError as exc:
    print(f"SKIP sample structure (ase not installed: {exc})")

# ---- windows (need Tk and a display) ------------------------------------------------------------------
try:
    import tkinter as tk
    root = tk.Tk()
except Exception as exc:  # no Tk or no display
    root = None
    print(f"SKIP windows ({exc})")
if root is not None:
    from ui.start_window import StartWindow, show_paper_path
    root.withdraw()
    win = StartWindow(root)
    root.update_idletasks()

    def texts(w):
        out = []
        for c in w.winfo_children():
            try:
                out.append(str(c.cget("text")))
            except tk.TclError:
                pass
            out += texts(c)
        return out
    tx = texts(root)
    check("start window: the choices are shown", all(STRINGS[f"start_{c}"]["tr"] in tx for c in ("wb", "al", "paper")))
    win.lang_var.set("EN")
    end_ = __import__("time").monotonic() + 0.3                          # the window is built again a moment after the list's own event
    while __import__("time").monotonic() < end_:
        root.update()
    check("start window: language switch rebuilds the texts", STRINGS["start_wb"]["en"] in texts(root))
    pw = show_paper_path(root)
    check("start window: path to a paper lists every step", sum(1 for s in texts(pw) if s.endswith(".") and len(s) <= 3) == len(start_menu.PAPER_STEPS))
    pw.destroy()
    win.open_workbench()
    check("start window: 'Calculate a structure' asks for the Workbench", win.result == {"action": "workbench", "project": None})

    # Guide panel on a stand-in Workbench (the real window needs the whole GUI environment)
    from services.i18n import i18n
    i18n.set_language("tr", persist=False)
    from ui.workbench.guide_panel import GuidePanel, guide_visible, save_guide_visible

    class Panel:
        def __init__(self):
            self.active_structure_path, self.active_structure_name = str(cif), "TiO2"
            self.kind, self.selected, self.focus_calc, self.opened = "bulk", [], None, 0
            self.model = type("M", (), {"stress": True})()
        def set_selection(self, ids): self.selected = list(ids)
        def refresh(self): pass
        def open_setup_window(self): self.opened += 1

    class App:
        def __init__(self, r):
            self.root, self.compute_panel, self._active_job_id = r, Panel(), None
            self.project = type("P", (), {"project_dir": proj})()
            self.status_var = tk.StringVar(r)
            self.sent = []
        def browse_structure(self): return ""
        def send_trajectory_to_active_learning(self, p): self.sent.append(p); return True
        def set_guide_visible(self, v): self.visible = v

    root2 = tk.Tk(); root2.withdraw()
    app = App(root2)
    for f in (proj / guide.GUIDE_FILE,):
        f.unlink(missing_ok=True)
    shutil = __import__("shutil"); shutil.rmtree(runs)
    gp = GuidePanel(root2, app, {"bg": "#fff", "surface": "#fff", "ink": "#000", "muted": "#555", "accent": "#25d", "sel": "#eef"})
    gp.pack()
    gp.refresh()
    check("guide panel: a loaded, unrun structure asks to relax", gp.state["key"] == "relax" and "Hücre" in gp.text_lbl.cget("text"))
    gp.do_it()
    check("guide panel: 'Do it' pre-selects the relaxation and opens Compute Setup, nothing runs",
          app.compute_panel.selected == ["cell"] and app.compute_panel.opened == 1)
    traj.parent.mkdir(parents=True, exist_ok=True); traj.write_text("x", encoding="utf-8")
    write_run(runs, "JOB_WF_010", [{"name": "TiO2", "path": str(cif), "steps": [
        {"id": "cell", "status": "ok", "files": []}, {"id": "nvt", "status": "ok", "files": [str(traj)]}]}])
    gp.refresh()
    check("guide panel: after MD the skip button is offered", gp.state["key"] == "send" and gp.btn_skip.winfo_manager() == "pack")
    gp.do_it()
    check("guide panel: 'Do it' sends the trajectory and the step is marked done", app.sent == [str(traj)] and gp.state["key"] == "done")
    gp.hide()
    check("guide panel: hide asks the window to hide it", getattr(app, "visible", True) is False)
    save_guide_visible(tmp, False)
    check("guide panel: hidden state is kept", guide_visible(tmp) is False and guide_visible(tmp / "none") is True)
    root2.destroy()   # the start window's own root was closed by its "Calculate a structure" button

    # ---- stage 14: cards, recent work rows, settings (shared theme) --------------------------------------------
    from ui import start_window as sw
    from ui import theme
    i18n.set_language("en", persist=False)
    orig = (start_menu.last_workbench_project, start_menu.last_al_project)
    start_menu.last_workbench_project = lambda: {"name": "MIL125_Ti", "path": str(tmp / "wbproj")}
    start_menu.last_al_project = lambda: {"name": "TiO2 Ovac", "path": str(tmp / "alproj"), "round": 2}
    root3 = tk.Tk(); root3.withdraw()
    w3 = sw.StartWindow(root3)
    root3.update_idletasks()
    tx3 = texts(root3)
    check("start cards: three cards, two with the windows they open; the laboratories are no card", sorted(w3.cards) == ["al", "paper", "wb"]
          and "MLIP Workbench" in tx3 and "MLIP Active Learning Studio" in tx3 and "Particle Lab" not in tx3 and "Optics Lab" not in tx3)
    check("start: a line points to Physics Campus, where the laboratories went", STRINGS["start_pc"]["en"] in tx3)
    check("start window with recent work fits a laptop screen (768 px with title bar and taskbar)", root3.winfo_reqheight() <= 690, root3.winfo_reqheight())
    check("start cards: each card has its icon", all(any(getattr(c, "_icon", None) for c in w3.cards[k].winfo_children()) for k in w3.cards))
    check("recent work: one row per window, with name and round", len(w3.recent_rows) == 2
          and "Workbench: MIL125_Ti" in tx3 and "Active Learning: TiO2 Ovac (round 2)" in tx3)
    check("recent work: the full folder is in the tooltip", str(tmp / "wbproj") in w3.recent_rows[0].tooltip.current_text())
    calls = []
    w3._launch_al = lambda project=None, demo=False: calls.append((project, demo))
    w3.cards["paper"]._command  # every card keeps its action
    import webbrowser
    opened = []
    _wb_open = webbrowser.open
    webbrowser.open = lambda url, *a, **k: opened.append(url) or True
    root3.deiconify(); root3.update()
    w3.pc_link.event_generate("<Button-1>")
    root3.update()
    pcw = [x for x in root3.winfo_children() if isinstance(x, tk.Toplevel)]
    check("start: the Physics Campus line opens a small window that says where the laboratories went",
          len(pcw) == 1 and STRINGS["pc_text"]["en"] in texts(pcw[0]) and w3.result is None)
    if pcw:
        pcw[0].btn_page.invoke()
        pcw[0].btn_release.invoke()
        pcw[0].destroy()
    webbrowser.open = _wb_open
    root3.update(); root3.withdraw()
    check("start: its buttons open the program's page and its latest release in the browser, nothing else starts",
          opened == ["https://github.com/atis1672/physics-campus", "https://github.com/atis1672/physics-campus/releases/latest"], opened)
    w3.recent_rows[1]._command()
    check("recent work: the Active Learning row opens that project", calls == [(str(tmp / "alproj"), False)])
    sw_set = w3.open_settings()
    root3.update_idletasks()
    check("settings: language and theme in one small window", any("Light" == x for x in texts(sw_set)) and any("Dark" == x for x in texts(sw_set)))
    import tkinter.font as tkfont
    for lang in ("tr", "en"):
        i18n.set_language(lang, persist=False); w3._build(); root3.update_idletasks()
        lines = {}
        for k, c in w3.cards.items():
            d = c._desc
            f = tkfont.Font(font=d.cget("font"))
            words, n, cur = d.cget("text").split(), 1, ""
            for wd in words:                         # the same greedy wrap Tk uses
                trial = (cur + " " + wd).strip()
                if f.measure(trial) > sw.DESC_WRAP and cur:
                    n, cur = n + 1, wd
                else:
                    cur = trial
            lines[k] = n
        check(f"start cards ({lang}): every description fits in two lines", max(lines.values()) <= 2, lines)
    i18n.set_language("en", persist=False); w3._build(); root3.update_idletasks()
    badge_cells = [c for k in ("wb", "al") for c in w3.cards[k].winfo_children()[1].winfo_children()[0].grid_slaves(column=1)]
    check("start cards: the badge has its own grid column, the title column takes the spare width",
          len(badge_cells) == 2 and all(int(c.master.grid_columnconfigure(0)["weight"]) == 1 for c in badge_cells))
    w3.set_theme("dark")
    root3.update_idletasks()
    check("settings: dark theme is stored for all windows and the screen is rebuilt in it",
          theme.get_mode() == "dark" and w3.body.cget("bg") == theme.DARK["bg"])
    w3.set_theme("light")
    check("settings: back to light", theme.get_mode() == "light" and w3.body.cget("bg") == theme.LIGHT["bg"])
    check("recent work: the rows take Enter from the keyboard", all(r.bind("<Return>") for r in w3.recent_rows)
          and all(w3.cards[k].bind("<Return>") for k in w3.cards))
    if sys.platform.startswith("win"):
        check("taskbar: Windows' Tk reads the .ico file", root3.tk.call("wm", "iconbitmap", root3._w, "-default", str(_icon.ico_path())) is not None)
    w3.recent_rows[0]._command()
    check("recent work: the Workbench row opens that project in the Workbench",
          w3.result == {"action": "workbench", "project": str(tmp / "wbproj")})
    start_menu.last_workbench_project, start_menu.last_al_project = orig

failed = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
sys.exit(1 if failed else 0)
