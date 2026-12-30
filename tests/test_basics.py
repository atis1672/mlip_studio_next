"""What every program has (stage 74): unsaved changes, recent files, Save As, keys, text size, the window's place, the menu of
the Project Explorer. No display: the parts without a window run, the rest is skipped."""
from __future__ import annotations

import os
import re
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
TMP = Path(tempfile.mkdtemp(prefix="mlip_basics_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(TMP / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(TMP / "root")
(TMP / "root").mkdir()

OK = BAD = 0


def check(name: str, good, info="") -> None:
    global OK, BAD
    OK, BAD = OK + bool(good), BAD + (not good)
    print(("ok   " if good else "FAIL ") + name + (f"  [{info}]" if info != "" and not good else ""))


def finish() -> None:
    print(f"\n{OK}/{OK + BAD} passed")
    sys.exit(1 if BAD else 0)


# ------------------------------------------------------------------------------------------------ without a window
import numpy as np  # noqa: E402
from ase import Atoms  # noqa: E402
from ase.build import bulk  # noqa: E402
from ase.io import read  # noqa: E402

from services.i18n import i18n  # noqa: E402
from services.i18n.strings_basics import BASIC_STRINGS  # noqa: E402
from ui import textsize  # noqa: E402
from ui.workbench import basics, layout  # noqa: E402

check("every text is there in Turkish and English, with the same blanks", all(
    v["tr"].strip() and v["en"].strip() and set(re.findall(r"{\w+}", v["tr"])) == set(re.findall(r"{\w+}", v["en"])) for v in BASIC_STRINGS.values()))

left = []
for folder in ("ui", "gui", "active_learning"):
    for f in (HERE / folder).rglob("*.py"):
        for n, line in enumerate(f.read_text(encoding="utf-8-sig").splitlines(), 1):
            if re.search(r"\bfont=\(", line) and "int(size)" not in line and f.name != "textsize.py":
                left.append(f"{f.name}:{n}")
check("no text with a font of its own that would not follow the text size", not left, left[:5])

check("geometry of a window is read, also left of the main screen", basics.parse_geometry("1200x700+-1300+40") == (1200, 700, -1300, 40)
      and basics.parse_geometry("nonsense") is None and basics.parse_geometry("") is None)

si = bulk("Si", cubic=True)
si.positions[0] += [0.11, 0.02, 0.0]
for name in ("a.cif", "b.xyz", "c.vasp", "POSCAR_d", "e.pdb", "f.xsd", "h.gen", "i.json", "j.extxyz"):
    p = basics.write_structure(si, TMP / name)
    fmt = {"POSCAR_d": "vasp"}.get(name)
    try:
        b = read(str(p), format=fmt) if fmt else read(str(p))
        b = b[-1] if isinstance(b, list) else b
        d = b.get_distances(0, list(range(1, 8)), mic=True)
        d0 = si.get_distances(0, list(range(1, 8)), mic=True)
        good = len(b) == 8 and np.allclose(np.sort(d), np.sort(d0), atol=2e-3) and abs(b.get_volume() - si.get_volume()) < 0.05
        check(f"Save As {name}: read back with the same distances and cell", good, (len(b), np.abs(np.sort(d) - np.sort(d0)).max()))
    except Exception as exc:
        check(f"Save As {name}: read back", False, exc)
txt = basics.write_structure(si, TMP / "g.cell").read_text(encoding="utf-8")
num = [[float(x) for x in ln.split()[-3:]] for ln in txt.splitlines() if re.match(r"^(  |Si)", ln)]
check("Save As g.cell: CASTEP cell with lattice and fractional positions", np.allclose(num[:3], si.cell[:]) and np.allclose(np.array(num[3:]) @ np.array(num[:3]), si.positions, atol=1e-6))
check("an extension the program does not know: .cif is added", basics.write_structure(si, TMP / "k.abc").name == "k.abc.cif")
mol = Atoms("H2O", positions=[[0, 0, 0.12], [0, 0.76, -0.48], [0, -0.76, -0.48]])
check("a molecule without a cell as XYZ", len(read(str(basics.write_structure(mol, TMP / "w.xyz")))) == 3)
(TMP / "keep.cif").write_text("old", encoding="utf-8")
try:
    basics.write_structure(mol, TMP / "keep.cif")
    check("a molecule without a cell is refused as CIF", False)
except ValueError as exc:
    check("a molecule without a cell is refused as CIF, with a reason; the file there is untouched",
          ".cif" in str(exc) and (TMP / "keep.cif").read_text(encoding="utf-8") == "old" and not list(TMP.glob(".*.part")))

try:
    import tkinter as tk
    root = tk.Tk()
except Exception as exc:
    print("SKIP window part:", exc)
    finish()

# ------------------------------------------------------------------------------------------------ the Workbench
from tkinter import filedialog, messagebox, simpledialog  # noqa: E402

from ui import theme  # noqa: E402

i18n.set_language("en")
theme.set_mode("light")
ASKED: list[tuple[str, str]] = []
ANSWER = {"askyesnocancel": None, "askyesno": True}


def box(kind):
    def f(title="", message="", **_k):
        ASKED.append((kind, str(message)))
        return ANSWER.get(kind)
    return f


for kind in ("askyesnocancel", "askyesno", "showinfo", "showwarning", "showerror"):
    setattr(messagebox, kind, box(kind))

from ui.workbench.workbench_window import MaterialsWorkbenchApp  # noqa: E402


def settle(win, s=0.25) -> None:
    end = time.time() + s
    while time.time() < end:
        win.update()
        time.sleep(0.01)


app = MaterialsWorkbenchApp(root)
root.geometry("1000x640+20+10")
settle(root, 0.6)
STR = Path(app.project.project_dir) / "Structures"
STR.mkdir(exist_ok=True)
view = app.viewer_3d


def edit() -> None:
    """One atom less, not saved."""
    if not view.edit_mode:
        view.toggle_edit_mode(True)
    view.selected_indices = [0]
    view.edit_delete()
    settle(root, 0.05)


def files() -> set:
    return {p.name for p in STR.iterdir()}


for n, a in (("one", si), ("two", bulk("Cu", cubic=True)), ("three", bulk("NaCl", "rocksalt", a=5.64, cubic=True))):
    basics.write_structure(a, STR / f"{n}.cif")
    app.load_structure(str(STR / f"{n}.cif"))
settle(root)

# ---- unsaved changes
ASKED.clear()
check("nothing edited: nothing is asked", basics.keep_edits(app) and not ASKED)
edit()
ANSWER["askyesnocancel"] = None


def node(sid: str) -> str:
    for top in app.tree.get_children(""):
        for grp in app.tree.get_children(top):
            for x in app.tree.get_children(grp):
                if tuple(map(str, app.tree.item(x, "values"))) == ("Structure", sid):
                    return x
    return ""


app.tree.selection_set(node("one"))
settle(root)
check("another structure chosen in the explorer, Cancel: the edited one stays, with its change",
      len(ASKED) == 1 and app.active_structure_id == "three" and len(view.atoms) == 7 and basics.unsaved(app) == 1
      and app.tree.selection() == (node("three"),), (len(ASKED), app.active_structure_id, app.tree.selection()))
check("the question names the structure and the number of changes", "three" in ASKED[0][1] and "1 change" in ASKED[0][1], ASKED[0][1])
ASKED.clear()
app.tree.selection_set(node("three"))
settle(root)
check("the edited structure itself chosen again: no question, the change stays", not ASKED and basics.unsaved(app) == 1)
ANSWER["askyesnocancel"] = False
before = files()
app.tree.selection_set(node("one"))
settle(root)
check("No: the change is dropped, no file is written, the other structure is shown",
      app.active_structure_id == "one" and not basics.unsaved(app) and files() == before and len(view.atoms) == 8 and len(app.loaded_atoms["three"]) == 8)
edit()
ANSWER["askyesnocancel"] = True
app.tree.selection_set(node("two"))
settle(root)
new = files() - before
check("Yes: saved as a new file, then the other structure is shown",
      len(new) == 1 and len(read(str(STR / next(iter(new))))) == 7 and app.active_structure_id == "two" and len(read(str(STR / "one.cif"))) == 8, (new, app.active_structure_id))

edit()
ASKED.clear()
final = STR / "relaxed.cif"
basics.write_structure(si, final)
app.load_structure(str(final), show=not basics.unsaved(app))
settle(root, 0.1)
check("a finished job brings its structure onto the list, not over the structure being edited",
      not ASKED and "relaxed" in app.structures and app.active_structure_id == "two" and basics.unsaved(app) == 1)

gone: list[str] = []
real_destroy = root.destroy
root.destroy = lambda: gone.append("x")
ANSWER["askyesnocancel"] = None
app._on_close()
check("closing the window, Cancel: it stays open", not gone and basics.unsaved(app) == 1)
m_file = app._menubar.nametowidget(app._menubar.entrycget(1, "menu"))
exits = [i for i in range(m_file.index("end") + 1) if m_file.type(i) == "command" and m_file.entrycget(i, "accelerator") == "Ctrl+Q"]
ASKED.clear()
m_file.invoke(exits[0])
check("File > Exit takes the same way: it asks, and Cancel keeps the program", len(ASKED) == 1 and not gone, ASKED)
app.jobs.append({"id": "JOB_X", "status": "Running", "spec": {}})
run0 = app.job_runner.is_running
app.job_runner.is_running = lambda: True
ANSWER["askyesnocancel"], ANSWER["askyesno"] = False, False
ASKED.clear()
m_file.invoke(exits[0])
check("File > Exit while a job runs: asked, No keeps it running", [k for k, _m in ASKED] == ["askyesnocancel", "askyesno"] and not gone, ASKED)
app.job_runner.is_running = run0
app.jobs.pop()
edit()
ANSWER["askyesnocancel"] = None
check("New Project and Open Project ask as well", app._can_leave_project() is False)
ANSWER["askyesnocancel"], ANSWER["askyesno"] = False, True
check("... and go on after No", app._can_leave_project() is True and not basics.unsaved(app))

# ---- notes
notes = app.right_panel.notebook_text
notes.insert("end", "\nBand gap 3.2 eV")
check("changed notes are noticed", app.notes_changed())
app._on_close()
check("closing keeps the notes without a question", gone == ["x"] and "Band gap 3.2 eV" in app._notes_file().read_text(encoding="utf-8"))
app._seed_default_notebook()
check("the notes are read back at the next start (they were written over)", "Band gap 3.2 eV" in app._notes_now() and not app.notes_changed())
root.destroy = real_destroy

# ---- recent
r = basics.recent(app, "structures")
check("recent structures, newest first", Path(r[0]["path"]).name == "relaxed.cif" and {"one.cif", "two.cif", "three.cif"} <= {Path(i["path"]).name for i in r}, r)
tmpf = basics.write_structure(si, TMP / "away.cif")
app.recent.add_item("structures", {"name": "away", "path": str(tmpf)})
tmpf.unlink()
check("a file that is gone is left out", all(Path(i["path"]).name != "away.cif" for i in basics.recent(app, "structures")))
m = tk.Menu(root, tearoff=0)
basics._fill_recent(app, m, "structures")
check("the menu names the file and its folder", m.entrycget(0, "label").startswith("relaxed.cif") and "Structures" in m.entrycget(0, "label"))
m.invoke(0)
settle(root, 0.1)
check("a recent structure opens", app.active_structure_id == "relaxed")
other = TMP / "root" / "projects" / "Other"
from core.project.project_model import Project  # noqa: E402

pj = Project(name="Other", location=other.parent)
pj.initialize()
app.recent.add_item("projects", {"name": "Other", "path": str(pj.project_dir)})
app.recent.add_item("projects", {"name": app.project.name, "path": str(app.project.project_dir)})
check("recent projects: the open one is left out", [i["name"] for i in basics.recent(app, "projects")] == ["Other"])
went: list[str] = []
app._switch_project, keep = (lambda f: went.append(str(f))), app._switch_project
basics.open_recent(app, "projects", str(pj.project_dir))
check("a recent project opens the way Open Project does", went == [str(pj.project_dir)])
app._switch_project = keep
basics.clear_recent(app, "structures")
check("Clear the List empties the list and no folder", not basics.recent(app, "structures") and (STR / "one.cif").exists())

# ---- Save As
target = TMP / "copy.vasp"
filedialog.asksaveasfilename = lambda **_k: str(target)
app.tree.selection_set(node("two"))
settle(root)
out = app.shortcuts.do_saveas()
check("Save Structure As writes the format of the extension and keeps the active structure", out == target and len(read(str(target), format="vasp")) == 4 and app.active_structure_id == "two")
edit()
target = TMP / "changed.cif"
out = app.shortcuts.do_saveas()
settle(root, 0.1)
check("Save As with changes not saved yet: they are in the file, which is now the active structure",
      len(read(str(target))) == 3 and app.active_structure_id == "changed" and not basics.unsaved(app))
filedialog.asksaveasfilename = lambda **_k: ""
check("Save As cancelled: nothing", app.shortcuts.do_saveas() is None)

# ---- explorer
em = app.explorer_menu
app.tree.selection_set(node("two"))
settle(root, 0.1)
check("right click on a structure of the project", em.fill() == 7 and [r_[0] for r_ in em.entries("Structure", "two") if r_ and r_[2]] ==
      ["saveas", "folder", "path", "rename", "drop", "trash"])
check("a file outside the project is not renamed or moved", [r_[0] for r_ in em.entries("Structure", "changed") if r_ and not r_[2]] == ["rename", "trash"])
em.do_path("Structure", "two")
check("Copy Path", root.clipboard_get() == str(STR / "two.cif"))
order = list(app.structures)
em.do_rename("Structure", "two", "copper fcc")
settle(root, 0.1)
check("Rename: file, list and active structure follow", (STR / "copper fcc.cif").exists() and not (STR / "two.cif").exists()
      and list(app.structures) == ["copper fcc" if x == "two" else x for x in order] and "copper fcc" in app.loaded_atoms
      and app.compute_panel.active_structure_path.endswith("copper fcc.cif"))
check("names that Windows refuses, or that exist, are refused", not em.do_rename("Structure", "copper fcc", 'a:b') and not em.do_rename("Structure", "copper fcc", "con")
      and not em.do_rename("Structure", "copper fcc", "one") and (STR / "copper fcc.cif").exists())
app.jobs.append({"id": "JOB_Q", "status": "Queued", "spec": {"structure_path": str(STR / "one.cif")}})
check("a structure a queued job needs is neither renamed nor moved", not em.do_rename("Structure", "one", "uno") and em.do_trash("Structure", "one") is None and (STR / "one.cif").exists())
app.jobs.pop()
ANSWER["askyesno"] = False
check("move to the trash folder asks first", em.do_trash("Structure", "one") is None and (STR / "one.cif").exists())
ANSWER["askyesno"] = True
dest = em.do_trash("Structure", "one")
check("... and moves, it does not delete", dest.exists() and dest.parent.name == "Trash" and not (STR / "one.cif").exists() and "one" not in app.structures and len(read(str(dest))) == 8)
run = app._run_dir("JOB_WF_001")
run.mkdir(parents=True)
(run / "results.json").write_text("{}", encoding="utf-8")
app.jobs.append({"id": "JOB_WF_001", "status": "Running", "spec": {}})
app._refresh_explorer()
check("a running job is not moved", em.do_trash("Job", "JOB_WF_001") is None and run.exists())
app.jobs[-1]["status"] = "Completed"
dest = em.do_trash("Job", "JOB_WF_001")
check("a finished job goes to the trash folder with its results", dest is not None and (dest / "results.json").exists() and not run.exists() and all(j["id"] != "JOB_WF_001" for j in app.jobs))
for sid in list(app.structures):
    em.do_drop("Structure", sid)
settle(root, 0.1)
check("every structure off the list: the view shows its starting picture, the files stay", not app.structures and not app.compute_panel.active_structure_path and (STR / "three.cif").exists())

# ---- keys
hits: list[str] = []
sc = app.shortcuts
for a in ("new", "saveas", "save", "report", "find", "quit"):
    setattr(sc, "do_" + a, lambda a=a: hits.append(a))
app.search_entry.focus_force()
settle(root, 0.1)


def press(seq: str, w=None) -> None:
    (w or app.search_entry).event_generate(seq)
    settle(root, 0.05)


for seq in ("<Control-n>", "<Control-Shift-S>", "<Control-s>", "<Control-p>", "<Control-f>", "<Control-q>"):
    press(seq)
check("Ctrl+N, Ctrl+Shift+S, Ctrl+S, Ctrl+P, Ctrl+F, Ctrl+Q", hits == ["new", "saveas", "save", "report", "find", "quit"], hits)
hits.clear()
notes.focus_force()
for seq in ("<Control-n>", "<Control-p>", "<Control-f>"):
    press(seq, notes)
check("... also from a text box, once each", hits == ["new", "report", "find"], hits)
del sc.do_find
app.set_panel("left", False)
sc.do_find()
settle(root, 0.1)
check("Ctrl+F opens a closed explorer and goes to its search box", app.panel_open("left") and root.focus_get() is app.search_entry)
closed: list[str] = []
win = tk.Toplevel(root)
win.protocol("WM_DELETE_WINDOW", lambda: (closed.append("own"), win.destroy()))
e = tk.Entry(win)
e.pack()
settle(root, 0.1)
e.focus_force()
settle(root, 0.05)
press("<Control-w>", e)
check("Ctrl+W closes a child window the way its X does", closed == ["own"] and not win.winfo_exists())
press("<Control-w>")
check("... and never the main window", root.winfo_exists())
lst = sc.do_list()
rows = dict(lst.rows)
check("the list of shortcuts names them all", {"Ctrl+N", "Ctrl+Shift+S", "Ctrl+P", "Ctrl+F", "Ctrl+Q", "Ctrl+W", "Ctrl++ / Ctrl+- / Ctrl+0", "F2 / Del"} <= set(rows), list(rows))
lst.destroy()
used = [s_ for s_, _l, _a, _k in __import__("ui.workbench.shortcuts", fromlist=["x"]).SHORTCUTS for s_ in s_]
check("no key means two things", len(used) == len(set(used)))
menu_keys = {}
stack = [app._menubar]
while stack:
    mm = stack.pop()
    for i in range((mm.index("end") if mm.index("end") is not None else -1) + 1):
        if mm.type(i) == "cascade":
            stack.append(mm.nametowidget(mm.entrycget(i, "menu")))
        elif mm.type(i) == "command" and mm.entrycget(i, "accelerator"):
            menu_keys.setdefault(str(mm.entrycget(i, "accelerator")), []).append(str(mm.entrycget(i, "label")))
check("the menus show the keys, each once", {"Ctrl+N", "Ctrl+Shift+S", "Ctrl+P", "Ctrl+Q", "Ctrl++", "Ctrl+-", "Ctrl+0"} <= set(menu_keys)
      and all(len(v) == 1 for v in menu_keys.values()), menu_keys)

# ---- text size
import tkinter.font as tkfont  # noqa: E402

lab = app.right_panel.notebook_text
f = tkfont.nametofont(str(lab.cget("font")))
h0, row0 = f.metrics("linespace"), textsize.row_height()
press("<Control-plus>")
press("<Control-equal>")
check("Ctrl++ makes the text of an open window larger", textsize.step() == 2 and f.metrics("linespace") > h0 and textsize.row_height() > row0)
press("<Control-plus>")
check("... up to the largest step", textsize.step() == 2)
w = app.compute_panel.open_setup_window()
settle(root, 0.4)
body = tkfont.Font(root=root, font=textsize.fnt(theme.FONT, 9))
names = [w.tree.item(r_, "text") for r_ in w.tree.get_children()]
check("a window opened later has it too, and no model name is cut", int(tkfont.nametofont(textsize.fnt(theme.FONT, 9)).cget("size")) == 11
      and all(body.measure(n) + 20 <= w.tree.column("#0", "width") for n in names))
w.close()
check("it is remembered for the next start", i18n._read_settings().get("text_size") == 2)
for _ in range(4):
    press("<Control-minus>")
check("Ctrl+- goes down to the smallest step", textsize.step() == -1 and f.metrics("linespace") < h0)
press("<Control-Key-0>")
check("Ctrl+0: normal again, exactly as before", textsize.step() == 0 and f.metrics("linespace") == h0 and textsize.row_height() == row0)

# ---- saving an edit does not ask about the edit
from tkinter import messagebox as mb_  # noqa: E402

app.load_sample_structure()
settle(root, 0.3)
app.viewer_3d.toggle_edit_mode(True)
app.viewer_3d.selected_indices = [2]
app.viewer_3d.edit_delete()
heard, olds = [], (mb_.askyesno, mb_.askyesnocancel)
mb_.askyesno = mb_.askyesnocancel = lambda *a, **k: heard.append(a) or None
type(app.shortcuts).do_save(app.shortcuts)            # the key itself is stubbed above
settle(root, 0.3)
mb_.askyesno, mb_.askyesnocancel = olds
check("Ctrl+S saves an edited structure without a question and shows it", not heard and not basics.unsaved(app) and len(app.loaded_atoms[app.active_structure_id]) == 11,
      (app.active_structure_id, len(heard), basics.unsaved(app)))

# ---- the place of the window
root.geometry("940x610+33+21")
settle(root, 0.3)
basics.remember_place(app)
data = layout.load(app.state_dir)
check("size and place are remembered", basics.parse_geometry(data.get("window")) is not None and data["window"].startswith("940x610"), data)
sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
check("a place on the screen is good, one on a screen that is gone is not", basics.on_screen(root, (900, 600, 20, 20)) and (sys.platform.startswith("win") or (
    not basics.on_screen(root, (900, 600, sw + 300, 20)) and not basics.on_screen(root, (900, 600, -2000, 20)) and not basics.on_screen(root, (900, 600, 20, sh + 5)))))
layout.save(app.state_dir, window="860x605+15+12")
check("restored at the next start", basics.restore_place(app) and (settle(root, 0.3) or root.geometry().startswith("860x605")), root.geometry())
layout.save(app.state_dir, window=f"900x600+{sw + 5000}+10")
check("a lost place is not used", sys.platform.startswith("win") or not basics.restore_place(app))
layout.save(app.state_dir, left=True)
check("the panels' choices are kept beside it", layout.load(app.state_dir).get("left") is True and layout.load(app.state_dir).get("window"))
# ---- explanations under the mouse
from ui import tips  # noqa: E402
from services.i18n.strings import STRINGS, UI_PAIRS  # noqa: E402
from services.i18n.strings_tips import ABOUT_STRINGS, TIP_LABELS, TIP_STRINGS  # noqa: E402
from core.workflow.calc_catalog import CALCS as CALCULATIONS  # noqa: E402

texts = [*TIP_STRINGS.items(), *ABOUT_STRINGS.items(), *((f"{w_}: {k}", v) for w_, tab in TIP_LABELS.items() for k, v in tab.items())]
bad = [k for k, v in texts if not v.get("tr") or not v.get("en") or v["tr"] == v["en"] or max(len(v["tr"]), len(v["en"])) > 330]
check("every explanation is there in both languages and short", not bad, bad)
known = {tips._bare(v.get("en", "")) for v in STRINGS.values()} | {tips._bare(en) for en, _tr in UI_PAIRS}
same = {"|<", "<", ">", ">|", "▸", "▾", "↻ 30°", "3D", "XY", "XZ", "YZ", "Repeat", "SMILES", "ZPE"}     # written the same in both languages
lost = [(w_, k) for w_, tab in TIP_LABELS.items() for k in tab if k not in same
        and not (any(e.startswith(tips._bare(k.rstrip("*"))) for e in known) if k.endswith("*") else tips._bare(k) in known)]
check("each belongs to a text the program really shows", not lost, lost)
from core.workflow.step_params import params_for  # noqa: E402

plain = {"t_step", "t_min", "adsorbate_file", "selected_sites"}      # their names say it all
bare = sorted({(c.id, p_.name) for c in CALCULATIONS for p_ in params_for(c.id, []) if not tips.setting(c.id, p_.name)} - {(c.id, n) for c in CALCULATIONS for n in plain})
check("every physical setting is explained", not bare, bare)
check("an MD setting has the MD text, a NEB one its own", tips.setting("nvt", "steps") == "tp_md_steps" and tips.setting("neb", "ts_guess_file") == "tp_neb_ts_guess_file")
check("nothing for a text without explanation", tips.label_tip("main", "Hello") is None and tips.label_tip("nowhere", "Stop") is None)

tips.explain(root, "main")
stop = app.btn_stop_top
i18n.set_language("tr")
settle(root, 0.3)
tr_text = stop._tooltip.current_text()
i18n.set_language("en")
settle(root, 0.3)
check("a button's explanation follows the language", tr_text and stop._tooltip.current_text() and tr_text != stop._tooltip.current_text(), tr_text)
first = stop._tooltip
tips.explain(root, "main")
check("asking twice does not give two", stop._tooltip is first)
w = app.compute_panel.open_setup_window()
settle(root, 0.5)


def walk(top):
    out = [top]
    for w_ in out:
        out.extend(w_.winfo_children())
    return out


with_tip = [x for x in walk(w) if getattr(x, "_tooltip", None) is not None and x.winfo_ismapped()]
shown = {x._tooltip.current_text() for x in with_tip}
check("the calculations are explained in Compute Setup", len(shown & {v["en"] for v in ABOUT_STRINGS.values()}) >= 15, len(shown))
tile = next(x for x in with_tip if x._tooltip.current_text() == ABOUT_STRINGS["about_phon"]["en"] and x.winfo_children())
inner = next(x for x in tile.winfo_children() if getattr(x, "_tooltip", None) is not None)
tile._tooltip._schedule()
inner._tooltip._schedule()
settle(root, 0.8)
check("one explanation at a time", tile._tooltip.tip is None and inner._tooltip.tip is not None)
inner._tooltip._hide()
off = []
for x in [v for v in with_tip if v.winfo_rooty() < root.winfo_screenheight()][::6]:
    x._tooltip.show()
    root.update_idletasks()
    tw = x._tooltip.tip
    m = re.match(r"\d+x\d+\+(-?\d+)\+(-?\d+)", tw.geometry())
    if int(m[1]) < 0 or int(m[1]) + tw.winfo_reqwidth() > root.winfo_screenwidth() or int(m[2]) < 0 or int(m[2]) + tw.winfo_reqheight() > root.winfo_screenheight():
        off.append(tw.geometry())
    x._tooltip._hide()
check("they stay on the screen", not off, off)
w.close()
for mode in ("light", "dark"):
    theme.set_mode(mode)
    p_ = theme.palette()

    def lum(c):
        v = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        v = [q / 12.92 if q <= 0.04045 else ((q + 0.055) / 1.055) ** 2.4 for q in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    a_, b_ = sorted((lum(p_["tip_bg"]), lum(p_["tip_ink"])))
    check(f"readable in the {mode} theme", (b_ + 0.05) / (a_ + 0.05) > 7)
theme.set_mode("light")
root.destroy()
finish()
