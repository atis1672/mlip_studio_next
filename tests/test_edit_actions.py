"""Undo, redo, cut, copy and paste (stage 73): the history of settings, atoms cut and pasted, the icons and the keys, and
tooltips that can be read in every theme. The window part is left out where there is no display."""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import copy, os, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
os.environ["MLIP_STUDIO_ROOT"] = tempfile.mkdtemp()
import numpy as np
import tkinter as tk
from tkinter import ttk

results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (not cond and str(extra)) else ""))


def finish():
    print(f"\n{sum(ok for _, ok in results)}/{len(results)} passed")
    sys.exit(0 if all(ok for _, ok in results) else 1)


# ---- the history, without a window ---------------------------------------------------------------------------------------
from ui import edit_actions as ea

v = {"model": "a", "d3": "bj", "T": "300", "focus": 1}
h = ea.History(lambda: dict(v), lambda s: (v.clear(), v.update(s)), typed=("T",), quiet=("focus",))
check("history: nothing to undo at the start", not h.what() and h.undo() == () and not h.note())
v.update(model="b", d3="none")
check("history: values changed together are one step", h.note() and h.what() == ("model", "d3"))
v["focus"] = 2
check("history: a quiet value is no step", not h.note() and len(h._undo) == 1)
for s in ("3", "35", "350"):
    v["T"] = s
    h.note()
check("history: typing in one box is one step", len(h._undo) == 2 and h.what() == ("T",))
h.undo()
check("history: ... and comes back whole", v["T"] == "300" and v["model"] == "b", v)
h.undo()
check("history: the value that depends on the changed one comes back too", v["model"] == "a" and v["d3"] == "bj", v)
h.redo()
h.redo()
check("history: redo gives the last state", v == {"model": "b", "d3": "none", "T": "350", "focus": 2} and not h.what(True), v)
h.undo()
v["model"] = "c"
h.note()
check("history: a new change ends the redo", not h.what(True) and h.redo() == ())
v["T"] = "9"
h.note()
v["T"] = "300"
n = len(h._undo)
h.note()
check("history: typed back to the old value: no step is left", len(h._undo) == n - 1 and h.what() == ("model",), h._undo)
v["d3"] = "zero"
h.absorb()
check("history: what the program fills in is no step", not h.note() and h.what() == ("model",))
for i in range(130):
    v["model"] = str(i)
    h.note()
check("history: 100 steps are kept", len(h._undo) == 100)

check("keys: a Russian keyboard on Windows still gives Ctrl+Z / Y / X / C / V", [ea.by_key_code("Cyrillic_ya", c, True) for c in (90, 89, 88, 67, 86)]
      == ["undo", "redo", "cut", "copy", "paste"] and ea.by_key_code("z", 90, True) == "" and ea.by_key_code("Cyrillic_ya", 52, False) == "" and ea.by_key_code("F5", 116, True) == "")

# ---- atoms: cut, copy, paste -----------------------------------------------------------------------------------------------
from ase import Atoms
from ase.build import bulk, molecule
from core.structure.editor import EditError, StructureEditor

box = Atoms("OH2CO", positions=[[0.1, 5, 5], [9.4, 5.6, 5], [0.86, 5.6, 5], [5, 5, 5], [5, 5, 6.13]], cell=[10, 10, 10], pbc=True)
ed = StructureEditor(box)
p0 = ed.atoms.get_positions().copy()
piece = ed.cut([0, 1, 2])
d = np.linalg.norm(piece.positions[1:] - piece.positions[0], axis=1)
check("cut: a molecule across the cell's edge comes out whole", ed.atoms.get_chemical_formula() == "CO" and np.allclose(d, [np.hypot(0.7, 0.6), np.hypot(0.76, 0.6)]), d)
check("cut: one step", ed.history() == ["cut 3"])
where = ed.paste(piece)
q = ed.atoms.get_positions()[ed.last_added]
gap = q - p0[:3]
gap -= 10 * np.round(gap / 10)
check("paste after cut: back in the old place, one step", where == "back" and np.allclose(gap, 0, atol=1e-9) and ed.history() == ["cut 3", "paste 3"], (where, gap))
check("paste: positions are inside the cell", (q >= 0).all() and (q < 10).all(), q)
where = ed.paste(ed.fragment([0, 1]))
check("paste after copy: a free place, nothing too close", where == "free" and not ed.close_contacts(only=ed.last_added), (where, ed.close_contacts()))
near = min(np.linalg.norm(ed.mic(ed.atoms.positions[i] - ed.atoms.positions[j])) for i in ed.last_added for j in range(5))
check("... and not bonded to anything", near > 1.4, near)
for _ in range(3):
    ed.undo()
check("undo brings everything back exactly", np.array_equal(ed.atoms.get_positions(), p0) and ed.atoms.get_chemical_formula() == box.get_chemical_formula())
ed.redo()
check("redo cuts again", len(ed.atoms) == 2)

slab = bulk("Cu", "fcc", a=3.61, cubic=True).repeat((2, 2, 1))
slab.center(vacuum=8, axis=2)
ed = StructureEditor(slab)
oh = Atoms("OH", positions=[[0, 0, 0], [0, 0, -0.97]])              # the H would point into the copper
top_atom = int(np.argmax(slab.positions[:, 2]))
where = ed.paste(oh, anchor=top_atom)
o, hy = ed.atoms.positions[ed.last_added]
check("paste beside an atom: at bond length, turned away from the surface, its own shape kept",
      where == "beside" and abs(np.linalg.norm(ed.mic(o - slab.positions[top_atom])) - (1.32 + 0.66)) < 0.02 and hy[2] > o[2]
      and abs(np.linalg.norm(hy - o) - 0.97) < 1e-9 and not ed.close_contacts(only=ed.last_added), (o, hy))
dense = StructureEditor(bulk("Cu", "fcc", a=3.61, cubic=True))
where = dense.paste(dense.fragment([0]))
r = min(np.linalg.norm(dense.mic(dense.atoms.positions[-1] - x)) for x in dense.atoms.positions[:-1])
check("paste into a dense crystal: the roomiest place, never on top of an atom", where == "free" and r > 1.5, r)
mol = StructureEditor(molecule("CH4"))
mol.atoms.set_initial_magnetic_moments([0, 1, 0, 0, 0])
mol.paste(mol.fragment([0, 1, 2, 3, 4]))
check("a molecule without a cell", len(mol.atoms) == 10 and not mol.close_contacts(only=mol.last_added) and mol.atoms.get_initial_magnetic_moments()[6] == 1)
from ase.geometry import find_mic
tilted = StructureEditor(bulk("Cu", "fcc", a=3.61).repeat((3, 3, 3)))
w0 = tilted.atoms.get_positions()[4].copy()
w = tilted.paste(tilted.cut([4]))
gap = find_mic(tilted.atoms.positions[-1:] - w0, tilted.atoms.cell, True)[1]
check("a tilted cell: back in the old place", w == "back" and gap[0] < 1e-9, (w, gap))
try:
    ed.paste(None)
    check("nothing to paste is refused", False)
except EditError:
    check("nothing to paste is refused", True)

# ---- the windows -----------------------------------------------------------------------------------------------------------
try:
    root = tk.Tk()
except tk.TclError as exc:                                          # the headless step on GitHub; the xvfb step runs this part
    print("NOTE no display, the windows are not checked:", exc)
    finish()
from services.i18n import i18n
from ui import theme
from ui.workbench import ui_kit

i18n.set_language("tr", persist=False)
theme.set_mode("light")
theme.apply_ttk(root)
ui_kit.refresh_palette()


def settle(ms=150):
    end = time.time() + ms / 1000
    while time.time() < end:
        root.update()
        time.sleep(0.01)


def key(w, seq, **kw):
    w.focus_force()
    root.update()
    w.event_generate(seq, **kw)
    settle(40)


def typed(w, text):
    w.focus_force()
    root.update()
    for ch in text:
        w.event_generate(f"<KeyPress-{ch}>")
        w.event_generate(f"<KeyRelease-{ch}>")
    settle(40)


var = tk.StringVar(value="10")
seen = []
var.trace_add("write", lambda *_a: seen.append(var.get()))
ent = ttk.Entry(root, textvariable=var)
ent.pack()
plain = tk.Entry(root)
plain.pack()
pw = ttk.Entry(root, show="*")
pw.pack()
txt = tk.Text(root, height=3)
txt.pack()
log = tk.Text(root, height=2)
log._program_text = True
log.pack()
strip = ea.EditStrip(root)
strip.pack()
settle()
check("icons: all pale where there is nothing to do", not any(strip.on.values()), strip.on)
ent.focus_force()
ent.icursor("end")
typed(ent, "55")
check("box: typing makes 'undo' and 'paste' apply", var.get() == "1055" and strip.on == {"undo": True, "redo": False, "cut": False, "copy": False, "paste": True}, (var.get(), strip.on))
b = strip.buttons["undo"]
b.event_generate("<ButtonPress-1>", x=5, y=5)
b.event_generate("<ButtonRelease-1>", x=5, y=5)
settle(60)
check("box: the icon undoes it, the program is told, the keyboard stays in the box", var.get() == "10" and seen[-1] == "10" and root.focus_get() is ent, (var.get(), root.focus_get()))
key(ent, "<Control-y>")
check("box: Ctrl+Y", var.get() == "1055")
key(ent, "<Control-Z>", state=0x2 | 0x4)
check("box: Ctrl+Z with Caps Lock", var.get() == "10", var.get())
key(ent, "<Control-Z>", state=0x1 | 0x4)
check("box: Ctrl+Shift+Z is redo", var.get() == "1055", var.get())
ent.selection_range(0, "end")
settle(60)
strip.look()
check("box: with a selection cut and copy apply", strip.on["cut"] and strip.on["copy"], strip.on)
strip.press("cut")
settle(60)
check("box: cut by the icon", var.get() == "" and root.clipboard_get() == "1055")
strip.press("undo")
settle(60)
check("box: a cut can be undone", var.get() == "1055", var.get())
key(plain, "<KeyPress-a>")
plain.event_generate("<KeyRelease-a>")
settle(60)
strip.press("paste")
settle(60)
check("another box: paste by the icon", plain.get() == "a1055", plain.get())
key(plain, "<Control-z>")
check("each box has its own steps", plain.get() == "a" and var.get() == "1055", (plain.get(), var.get()))
var.set("7")
ent.focus_force()
settle(60)
check("box: what the program wrote is not undone", not strip.on["undo"], strip.on)
typed(pw, "secret")
check("a hidden key is not kept", getattr(pw, "_edit_field", None) is None and not strip.on["undo"])
key(txt, "<KeyPress-q>")
key(txt, "<Control-z>")
check("text: Ctrl+Z", txt.get("1.0", "end-1c") == "", repr(txt.get("1.0", "end-1c")))
key(txt, "<Control-y>")
check("text: Ctrl+Y", txt.get("1.0", "end-1c") == "q", repr(txt.get("1.0", "end-1c")))
ent.focus_force()
settle(60)
txt.delete("1.0", "end")
txt.insert("1.0", "another project")
txt.focus_force()
settle(60)
check("text: a note the program put there is not undone", not strip.on["undo"] and txt.get("1.0", "end-1c") == "another project", strip.on)
log.focus_force()
log.insert("end", "job 1\n")
settle(60)
key(log, "<Control-z>")
check("a log of the program has nothing to undo", log.get("1.0", "end-1c") == "job 1\n" and not strip.on["undo"], repr(log.get("1.0", "end-1c")))
for w in (ent, plain, pw, txt, log, strip):
    w.destroy()


# ---- contrast --------------------------------------------------------------------------------------------------------------
def lum(c):
    x = [q_ / 65535 for q_ in root.winfo_rgb(c)]
    x = [q_ / 12.92 if q_ <= 0.03928 else ((q_ + 0.055) / 1.055) ** 2.4 for q_ in x]
    return 0.2126 * x[0] + 0.7152 * x[1] + 0.0722 * x[2]


def contrast(a_, b_):
    x, y = sorted((lum(a_), lum(b_)), reverse=True)
    return (x + 0.05) / (y + 0.05)


from ui.widgets import Tooltip

real_light = theme._windows_light
anchor = ttk.Label(root, text="x")
anchor.pack()
settle()
for mode, windows_light in (("light", None), ("dark", None), ("system", False), ("system", True)):
    theme._windows_light = lambda w=windows_light: w
    theme.set_mode(mode)
    theme.apply(root)
    tip = Tooltip(anchor, "Sesli komut: bas ve konuş; yazı durunca durur.")
    tip.show()
    settle(350)                                                    # the recolouring of new windows runs twice in this time
    lab = tip.tip.winfo_children()[0]
    c = contrast(lab.cget("fg"), lab.cget("bg"))
    check(f"tooltip readable: {mode}{'' if windows_light is None else ', Windows ' + ('light' if windows_light else 'dark')}", c >= 7, f"{lab.cget('fg')} on {lab.cget('bg')}: {c:.1f}")
    tip._hide()
theme._windows_light = real_light
theme.set_mode("light")
theme.apply(root)
strip = ea.EditStrip(root)
theme.set_mode("dark")
theme.apply(root)
settle()
strip.pack()
settle()
check("icons: a theme chosen before they first came on screen is there",
      {strip.cget("bg"), *(b.cget("bg") for b in strip.buttons.values())} == {theme.palette()["bg"]}, (strip.cget("bg"), theme.palette()["bg"]))
strip.destroy()
theme.set_mode("light")
theme.apply(root)
settle()
W, H = root.winfo_screenwidth(), root.winfo_screenheight()
far = tk.Toplevel(root)
far.geometry(f"60x30+{W - 62}+{H - 32}")
settle(300)
tip = Tooltip(far, "uzun bir açıklama " * 20)
tip.show()
settle(100)
tw = tip.tip
x0, y0, x1, y1 = tw.winfo_rootx(), tw.winfo_rooty(), tw.winfo_rootx() + tw.winfo_width(), tw.winfo_rooty() + tw.winfo_height()
check("tooltip at the corner stays on the screen and off its own widget", x0 >= 0 and y0 >= 0 and x1 <= W and y1 <= far.winfo_rooty(), (x0, y0, x1, y1, W, H))
tip._hide()
far.destroy()

# ---- the Workbench ---------------------------------------------------------------------------------------------------------
from ui.workbench.workbench_window import MaterialsWorkbenchApp

root.withdraw()
top = tk.Toplevel(root)
app = MaterialsWorkbenchApp(top)
top.geometry(f"{min(1480, W - 20)}x{min(784, H - 60)}+0+0")
settle(900)
strip, panel, vw = app.edit_strip, app.compute_panel, app.viewer_3d
check("main window: five icons in the top bar, whole, no new row", strip.actions == ea.ACTIONS and strip.winfo_ismapped() and app.top_flow.rows() == (1 if W >= 1280 else app.top_flow.rows())
      and strip.winfo_x() >= 0 and strip.winfo_x() + strip.winfo_width() <= app.top_flow.winfo_width() and strip.winfo_y() + strip.winfo_height() <= app.top_flow.winfo_height(), app.top_flow.rows())
check("main window: pale at the start", not any(strip.on.values()), strip.on)
app.load_sample_structure()
settle()
check("loading a structure is no step", not strip.on["undo"])


def look(w):
    settle(80)
    return w.edit_strip.on if hasattr(w, "edit_strip") else w.on


start = panel._choices()
panel.apply_preset("preset_crystal" if "preset_crystal" in __import__("core.workflow.calc_catalog", fromlist=["PRESETS"]).PRESETS else list(__import__("core.workflow.calc_catalog", fromlist=["PRESETS"]).PRESETS)[0])
panel.change("d3", "bj")
with_d3 = panel._choices()
panel.set_group("chgnet")
check("settings: the icon in the main window applies and says what", look(strip)["undo"] and "model" in strip.tip("undo") and "Ctrl+Z" in strip.tip("undo"), strip.tip("undo"))
spec = copy.deepcopy(panel.get_job_spec())
jid = app._queue_job_from_spec(panel.get_job_spec())
strip.press("undo")
settle(80)
check("settings: undo brings the model back and the D3 that went with it", panel._choices() == with_d3 and panel.d3 == "bj", panel._choices())
check("settings: ... and says so", "model" in app.status_var.get(), app.status_var.get())
job = next(j for j in app.jobs if j["id"] == jid)
strip.press("undo")
strip.press("undo")
settle(80)
check("settings: everything back at the start", {k: q_ for k, q_ in panel._choices().items() if k != "focus_calc"} == {k: q_ for k, q_ in start.items() if k != "focus_calc"} and not look(strip)["undo"], panel._choices())
check("a job in the queue keeps its settings", {k: q_ for k, q_ in job["spec"].items()} == spec and job["status"] == "Queued")
for _ in range(3):
    key(top, "<Control-y>")
check("settings: redo by the key", panel.model.group == "chgnet", panel.model_key)
app.jobs.remove(job)

win = panel.open_setup_window()
settle(400)
check("setup window: its own icons, whole", win.edit_strip.winfo_ismapped() and win.edit_strip.winfo_rootx() + win.edit_strip.winfo_width() <= win.winfo_rootx() + win.winfo_width())
before = panel._choices()
win.precision_var.set("float32")
win.device_var.set("cuda")
win.kind_var.set(win._kind_labels()["molecule"])
win._on_kind()
win.chain_var.set(not panel.chain)
panel.set_chain(win.chain_var.get())
settle(80)
for _ in range(4):
    win.edit_strip.press("undo")
settle(80)
check("setup window: undo reaches every box", panel._choices() == before and (win.precision_var.get(), win.device_var.get(), win.chain_var.get()) == (panel.precision, panel.device, panel.chain)
      and win.kind_var.get() == win._kind_labels()[panel.kind_choice], (panel.precision, win.precision_var.get(), win.kind_var.get()))
from core.models.model_registry import GROUPS, models_in_group

spin = next((m.key for g in GROUPS for m in models_in_group(g) if m.charge_spin), None)
if spin:
    panel.select_model(spin)
    settle(120)
    box_ = next(c for c in win.extra_box.winfo_children() if c.winfo_class() in ("Entry", "TEntry"))
    box_.focus_force()
    box_.icursor("end")
    typed(box_, "2")
    ok = panel.model_opts["charge"] == "02"
    key(box_, "<Control-z>")
    check("setup window: a typed charge is undone in its box", ok and panel.model_opts["charge"] == "0" and win._opt_vars["charge"].get() == "0" and box_.winfo_exists(), panel.model_opts)
i18n.set_language("en", persist=False)
settle(200)
check("setup window: icons are there after a change of language", win.edit_strip.winfo_ismapped() and "Undo" in win.edit_strip.tip("undo"), win.edit_strip.tip("undo"))
i18n.set_language("tr", persist=False)
win.close()
settle()

# every settings window: change all, undo all, redo all
from core.workflow.calc_catalog import CALCS
from ui.workbench.step_dialogs import StepSettingsDialog
from ui.workbench.step_screens import StepScreen

bad = []
for c in [c for c in CALCS if c.has_settings]:
    s = StepScreen.create(top, panel, c.id, None)
    settle(60)
    a0 = s.state()
    for name, sv in list(s.vars.items()):
        p = s.pdefs[name]
        if p.kind == "bool":
            sv.set(not sv.get())
        elif p.kind == "choice":
            from ui.workbench.step_dialogs import choice_label
            sv.set(next((choice_label(p, x) for x in p.choices if choice_label(p, x) != sv.get()), sv.get()))
        elif name != "initial_file":
            sv.set(str(sv.get()) + "1")
        root.update()
    a1 = s.state()
    if not s.vars:                                                  # nothing to set
        s.destroy()
        continue
    n = 0
    while s.edit_strip.press("undo"):
        n += 1
    b0 = s.state()
    while s.edit_strip.press("redo"):
        pass
    b1 = s.state()
    if not (a0 == b0 and a1 == b1 and a0 != a1 and n >= 2):
        bad.append((c.id, n, [k for k in a0 if a0[k] != b0.get(k)][:4], [k for k in a1 if a1[k] != b1.get(k)][:4]))
    if s.edit_strip.winfo_rootx() + s.edit_strip.winfo_width() > s.winfo_rootx() + s.winfo_width():
        bad.append((c.id, "icons cut"))
    s.destroy()
    root.update()
check("settings of every calculation: all changes undone and redone", not bad, bad)

panel.set_selection(["nvt"])
md = StepScreen.create(top, panel, "nvt", None)
settle(100)
thermo = md.raw()["thermostat"]
for sv in md.an_vars.values():
    sv.set(True)
md.on_analyses()
settle(100)
changed = md.raw()["thermostat"]
md.edit_strip.press("undo")
settle(60)
check("MD: undoing the diffusion analysis brings back the thermostat it had chosen", changed != thermo and md.raw()["thermostat"] == thermo and md.analyses == [] and not any(q_.get() for q_ in md.an_vars.values()), (thermo, changed, md.raw()["thermostat"]))
md.vars["temperature_k"].set("450")
settle(60)
md._ok()
panel.apply_editor_result("nvt", md)
settle(60)
check("a settings window closed with OK is one step of the setup", panel.step_params["nvt"]["temperature_k"] == 450 and panel.history.what() == ("step:nvt",), panel.history.what())
strip.press("undo")
check("... that can be undone", "nvt" not in panel.step_params, panel.step_params)

from ui.workbench.atom_pick import AtomPickWindow

pick = AtomPickWindow(top, app.loaded_atoms[next(iter(app.loaded_atoms))] if app.loaded_atoms else vw.atoms, [0, 1])
settle(200)
pick.pick(3)
pick.pick(5)
key(pick, "<Control-z>")
check("choosing atoms in 3D: undo", pick.fixed == {0, 1, 3} and look(pick)["undo"], pick.fixed)
pick.destroy()
settle(60)

# ---- atoms in the 3D view ---------------------------------------------------------------------------------------------------
app.center_tabs.select(vw)
vw.toggle_select(0)
check("3D: copy applies without the edit mode, cut and paste say what is missing", look(strip)["copy"] and not strip.on["cut"] and "Atom düzenle" in strip.tip("cut"), strip.tip("cut"))
vw.toggle_edit_mode(True)
vw.selected_indices = []
for i in range(5):
    vw.toggle_select(i, more=i > 2)
check("3D: Ctrl+click selects more than three atoms while editing", vw.selected_indices == [0, 1, 2, 3, 4] and vw.measurement() == {}, vw.selected_indices)
settle(60)
n = len(vw.atoms)
key(vw.canvas, "<Control-x>")
check("3D: Ctrl+X", len(vw.atoms) == n - 5 and vw.editor.history() == ["cut 5"], len(vw.atoms))
key(vw.canvas, "<Control-v>")
check("3D: Ctrl+V puts them back in place, one step, and they are selected", len(vw.atoms) == n and len(vw.editor.history()) == 2 and len(vw.selected_indices) == 5 and not vw.last_edit_warning, vw.edit_status.get())
kept = panel._choices()
strip.press("undo")
strip.press("undo")
check("3D: two times back, the settings are untouched", len(vw.atoms) == n and not vw.editor.changed and panel._choices() == kept)
strip.press("undo")
check("3D: with nothing left undo does not go on to the settings", panel._choices() == kept and not look(strip)["undo"])
vw.selected_indices = [0]
strip.press("copy")
vw.toggle_select(0)
vw.toggle_select(6)
strip.press("paste")
check("3D: paste goes beside the atom selected after the copy", len(vw.atoms) == n + 1 and "yan" in vw.edit_status.get(), vw.edit_status.get())
key(vw.canvas, "<Control-Z>", state=0x2 | 0x4)
check("3D: Ctrl+Z with Caps Lock", len(vw.atoms) == n)
key(vw.canvas, "<Control-a>")
check("3D: Ctrl+A selects each atom once", len(vw._selected_atoms()) == n == len(vw.selected_indices), len(vw.selected_indices))
type(vw).clip = Atoms("H2", positions=[[0, 0, 0], [0, 0, 0.74]])
vw.selected_indices = []
vw._clip_sel = set()
strip.press("paste")
check("3D: atoms of another structure can be pasted; too close is reported as before", len(vw.atoms) == n + 2, vw.edit_status.get())
strip.press("undo")
vw.toggle_edit_mode(False)

# ---- the Edit menu, crystal and molecule windows ------------------------------------------------------------------------------
mb = app._menubar
at = [i for i in range(mb.index("end") + 1) if mb.type(i) == "cascade"]
labels = [mb.entrycget(i, "label") for i in at]
m = mb.nametowidget(mb.entrycget(at[1], "menu"))
m.tk.call(m.cget("postcommand")) if m.cget("postcommand") else None
rows = [(m.entrycget(i, "label"), m.entrycget(i, "accelerator"), m.entrycget(i, "state")) for i in range(m.index("end") + 1) if m.type(i) == "command"]
check("Edit menu between File and Tools, with its keys", labels[1] == "Düzen" and [r[0] for r in rows] == ["Geri al", "İleri al", "Kes", "Kopyala", "Yapıştır", "Sil", "Tümünü seç"]
      and [r[1] for r in rows] == ["Ctrl+Z", "Ctrl+Y", "Ctrl+X", "Ctrl+C", "Ctrl+V", "Del", "Ctrl+A"], (labels, rows))
check("Edit menu: what does not apply is pale", rows[2][2] == "disabled" and rows[0][2] == "normal", rows)

cw = app.open_crystal()
settle(200)
cw.load_example(0)
settle(100)
first = cw._typed_in()
cw.cell_vars["a"].set("9")
settle(400)
cw.set_rows([("Ti", "0", "0", "0")])
cw._changed(edited=True)
settle(400)
ok = cw.crystal is not None
cw.edit_strip.press("undo")
cw.edit_strip.press("undo")
settle(100)
check("crystal builder: cell and atom rows come back, the crystal is built again", cw._typed_in() == first and cw.crystal is not None and cw.src_var.get(), [k for k in first if first[k] != cw._typed_in().get(k)])
cw.edit_strip.press("undo")
settle(100)
check("crystal builder: ... and the empty table before the example", cw.crystal is None and cw.sg_var.get() == "" and look(cw)["redo"])
cw.edit_strip.press("redo")
settle(100)
check("crystal builder: redo", cw._typed_in() == first)
cw.close()
try:
    import rdkit  # noqa: F401
    mw = app.open_molecule()
    settle(300)
    mw.sketch.sketch.add_atom("C", 0, 0)
    mw.sketch._changed()
    key(mw, "<Control-z>")
    check("molecule sketcher: Ctrl+Z anywhere in the window", len(mw.sketch.sketch.atoms) == 0, len(mw.sketch.sketch.atoms))
    mw.close()
except ImportError:
    print("NOTE rdkit is not installed, the sketcher is not checked")

# ---- both themes, and texts readable everywhere they have a colour of their own --------------------------------------------------
app.set_theme("dark")
settle(300)
check("dark theme: the icons stand on the bar's colour", strip.cget("bg") == theme.palette()["bg"] and all(b.cget("bg") == strip.cget("bg") for b in strip.buttons.values()))


def tag_problems(w, out):
    for c in w.winfo_children():
        if c.winfo_class() == "Text":
            for tg in c.tag_names():
                f, b = c.tag_cget(tg, "foreground") or c.cget("fg"), c.tag_cget(tg, "background") or c.cget("bg")
                if tg != "sel" and contrast(f, b) < 3:
                    out.append((str(c)[-30:], tg, f, b))
        elif c.winfo_class() == "Label" and str(c.cget("text")).strip() and contrast(c.cget("fg"), c.cget("bg")) < 3:
            out.append(("Label", c.cget("text")[:30], c.cget("fg"), c.cget("bg")))
        elif c.winfo_class() == "Treeview":
            for tg in ("best", "err", "off", "bad", "warn", "asl", "auto"):
                f, b = str(c.tag_configure(tg, "foreground")) or theme.palette()["ink"], str(c.tag_configure(tg, "background")) or theme.palette()["surface"]
                if contrast(f, b) < 3:
                    out.append(("Treeview", tg, f, b))
        if not isinstance(c, tk.Toplevel):
            tag_problems(c, out)
    return out


from core.workflow.preflight import BLOCK, CONFIRM, INFO, Issue
from ui.workbench.step_dialogs import PreflightDialog

out = tag_problems(top, [])
panel.set_selection(["cell", "surf", "nvt"])
panel.set_kind_choice("molecule")
sw = panel.open_setup_window()
sw.toggle_workflow()
settle(400)
panel.set_group("orb")                                              # these parts are built again while the window is open
panel.set_selection(["cell", "surf", "nvt"])
settle(200)
out += tag_problems(sw, [])
sw.close()
s = StepScreen.create(top, panel, "nvt", None)
settle(400)
s.vars["steps"].set("5000")
settle(200)
out += tag_problems(s, [])
s.destroy()
dlg = PreflightDialog(top, [Issue(lv, "pf_none") for lv in (BLOCK, CONFIRM, INFO)])
settle(400)
out += tag_problems(dlg, [])
dlg.destroy()
rc = app.open_reference_compare()
settle(400)
out += tag_problems(rc if isinstance(rc, tk.Misc) else top, [])
check("dark theme: no text with a fixed colour on a swapped one", not out, out)

used = {k for k in __import__("services.i18n.strings_edit", fromlist=["EDIT_STRINGS"]).EDIT_STRINGS}
from services.i18n.strings import STRINGS

check("texts: every one in Turkish and English", all(STRINGS[k]["tr"] and STRINGS[k]["en"] for k in used))
finish()
