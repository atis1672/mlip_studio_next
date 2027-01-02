"""Copy, select all and the right-click menu in every window (stage 51). Needs a display."""
import os, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
tmp = Path(tempfile.mkdtemp(prefix="clip_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (not cond and str(extra)) else ""))


import tkinter as tk
from tkinter import ttk
from services.i18n import i18n
from ui import clipboard, theme

i18n.set_language("en", persist=False)
try:
    root = tk.Tk()
except tk.TclError as exc:
    print(f"SKIP: no display ({exc})")
    sys.exit(0)
late = []
root.tk.createcommand("bgerror", lambda *a: late.append(" ".join(map(str, a))))      # errors of timers and events that Tk reports in the background
theme.apply_ttk(root)
clipboard.install(root)                                                # a second call changes nothing
top = tk.Toplevel(root)
top.geometry("700x600+20+20")
clip = lambda: root.clipboard_get()  # noqa: E731


def names(w, x=0, y=0):
    return [q and (q[0], q[1] is not None) for q in clipboard.menu_items(w, x, y)]


def run(w, label, x=0, y=0):
    next(q for q in clipboard.menu_items(w, x, y) if q and q[0] == label)[1]()
    root.update()


def key(w, seq):
    w.focus_force()
    root.update()
    w.event_generate(seq)
    root.update()


tv = ttk.Treeview(top, columns=("a", "b"), show="headings", height=4)
tv.heading("a", text="Name"); tv.heading("b", text="E (eV)")
for q in (("x 1", "-1.50"), ("007", "2")):
    tv.insert("", "end", values=q)
tv.pack()
one = ttk.Treeview(top, columns=("s",), show="tree headings", selectmode="browse", height=3)
one.heading("#0", text="Item"); one.heading("s", text="State")
p_ = one.insert("", "end", text="job", values=("ok",), open=True)
one.insert(p_, "end", text="step", values=("done",))
one.pack()
txt = tk.Text(top, height=3); txt.insert("1.0", "line one\nline two"); txt.configure(state="disabled"); txt.pack()
var = tk.StringVar(value="TiO2")
ent = ttk.Entry(top, textvariable=var); ent.pack()
pw = ttk.Entry(top, show="•"); pw.insert(0, "secret"); pw.pack()
lab = ttk.Label(top, text="Report: C:/x"); lab.pack()
lb = tk.Listbox(top, selectmode="extended", height=3); lb.insert("end", "a.cif", "b.cif"); lb.pack()
own = ttk.Treeview(top, columns=("a",), show="headings", height=2); own.pack()
hits = []
own.bind("<Button-3>", lambda e: hits.append(1))
root.update()

key(tv, "<Control-a>")
check("table: Ctrl+A selects every row", len(tv.selection()) == 2, tv.selection())
key(tv, "<Control-c>")
check("table: Ctrl+C copies rows with the headings, numbers as shown", clip() == "Name\tE (eV)\nx 1\t-1.50\n007\t2", repr(clip()))
tv.selection_set(tv.get_children()[0])
x, y, w_, h_ = tv.bbox(tv.get_children()[0], "b")
run(tv, "Copy cell", x + w_ // 2, y + 3)
check("table: the cell under the pointer", clip() == "-1.50", clip())
run(tv, "Copy selected rows")
check("table: a single row without headings", clip() == "x 1\t-1.50", repr(clip()))
run(one, "Copy whole table")
check("tree: text column and open branches are copied", clip() == "Item\tState\njob\tok\nstep\tdone", repr(clip()))
check("tree with single selection: no 'select all'", "Select all" not in [q[0] for q in names(one) if q])
key(txt, "<Control-a>")
key(txt, "<<Copy>>")
check("read-only text: select all and copy", clip() == "line one\nline two", repr(clip()))
check("read-only text: cut and paste are off", dict(q for q in names(txt) if q) == {"Cut": False, "Copy": True, "Paste": False, "Select all": True}, names(txt))
key(ent, "<Control-a>")
check("entry: Ctrl+A", ent.selection_present() and ent.selection_get() == "TiO2")
clipboard.put(root, "SrTiO3")
run(ent, "Paste")
check("entry: paste replaces the selection", "SrTiO3" in var.get(), var.get())
pw.selection_range(0, "end")
check("a hidden key cannot be copied", dict(q for q in names(pw) if q)["Copy"] is False, names(pw))
run(lab, "Copy")
check("a message or path in a label", clip() == "Report: C:/x")
run(lb, "Copy whole list")
check("list", clip() == "a.cif\nb.cif", clip())
own.event_generate("<Button-3>", x=5, y=5)
root.update()
check("a widget with a menu of its own keeps it", hits == [1] and getattr(own, "_copy_menu", None) is None)
shown = []
tk.Menu.tk_popup, real = (lambda self, *a, **k: shown.append(self)), tk.Menu.tk_popup
for w in (tv, txt, ent, lab, lb):
    w.event_generate("<Button-3>", x=4, y=4)
    root.update()
check("right click opens the menu on table, text, entry, label and list", len(shown) == 5, len(shown))
i18n.set_language("tr", persist=False)
check("menu in Turkish", names(ent)[1][0] == "Kopyala" and names(tv)[2][0] == "Bütün tabloyu kopyala", names(tv))
i18n.set_language("en", persist=False)

# the real windows
from ui.workbench.workbench_window import MaterialsWorkbenchApp
app = MaterialsWorkbenchApp(tk.Toplevel(root))


def settle(sec=0.4):
    end = time.time() + sec
    while time.time() < end:
        root.update()
        time.sleep(0.02)


settle()
app.guide_panel.state = {"key": "relax"}                               # as with a structure loaded
app.guide_panel.set_collapsed(True)
settle(0.1)
was = bool(app.guide_panel.box.winfo_ismapped())
mb = app._menubar
helps = [mb.nametowidget(mb.entrycget(i, "menu")) for i in range(mb.index("end") + 1) if mb.type(i) == "cascade"][-1]
next(helps.invoke(i) for i in range(helps.index("end") + 1) if helps.type(i) == "command" and helps.entrycget(i, "label") == "Show Guide")
settle(0.2)
check("Help > Show Guide opens the collapsed guide box", not was and not app.guide_panel.collapsed_pref and app.guide_panel.box.winfo_ismapped())
from core.structure.online import Entry
win = app.open_online()
win._found([Entry("COD", str(1000000 + i), "O2 Ti", "Anatase", "I 41/a m d :1", (3.78, 3.78, 9.51, 90, 90, 90), 136.3) for i in range(3)])
settle(0.2)
key(win.tree, "<Control-a>")
key(win.tree, "<Control-c>")
check("structure search: all results copied as a table", clip().count("\n") == 3 and clip().startswith("ID\tFormula"), clip()[:80])
check("structure search: with several rows selected the first one is taken", win.current().id == "1000000")


size = (win.winfo_width(), win.winfo_height())
key(win.tree, "<F11>")
settle(0.6)
big = (win.winfo_width(), win.winfo_height())
check("F11 fills the screen with a child window", big[0] > 0.95 * win.winfo_screenwidth() and big[1] > 0.85 * win.winfo_screenheight(), (size, big))
key(win.tree, "<F11>")
settle(0.6)
check("F11 again gives the old size back", abs(win.winfo_width() - size[0]) < 5 and abs(win.winfo_height() - size[1]) < 5, (size, win.winfo_width(), win.winfo_height()))
if sys.platform.startswith("win"):
    from ui import maximize
    check("Windows: the child window has a maximize button", maximize.add_button(win))
key(win.tree, "<Control-a>")


def walk(w):
    yield w
    for c in w.winfo_children():
        yield from walk(c)


n = 0
shown.clear()
bad = []
for w in list(walk(app.root)):
    if w.winfo_class() in ("Text", "Treeview", "Listbox", "TEntry", "Entry", "TCombobox") and w.winfo_ismapped():
        n += 1
        before = len(shown)
        own_menu = any(w.bind(s) for s in ("<Button-3>", "<Button-2>"))
        try:
            w.event_generate("<Button-3>", x=3, y=3)
            root.update()
        except Exception as exc:
            bad.append((w.winfo_class(), str(exc)))
        if len(shown) == before and not own_menu:
            bad.append((w.winfo_class(), str(w)))
check(f"Workbench: right click works on all {n} text boxes, entries and tables in view", n > 5 and not bad, bad)
tk.Menu.tk_popup = real
from ui.widgets import EmptyHint, ScrollFrame
late.clear()
for how in ("window", "inside"):                                       # timers of a closed window, and of a part removed from an open one
    a_ = tk.Toplevel(root)
    f_ = ttk.Frame(a_)
    f_.pack()
    s_ = ScrollFrame(f_)
    s_.pack()
    tr_ = ttk.Treeview(s_.body)
    tr_.pack()
    EmptyHint(tr_, "empty")
    a_.after(150, lambda: None)
    f_.after(150, lambda: None)
    settle(0.1)
    (a_ if how == "window" else s_).destroy()
    settle(0.8)
for w in (win, app.open_analysis()):
    settle(0.2)
    w.destroy()
settle(0.8)
# the open list of a combo box is a widget of Tk alone: an event over it brings its name as a text, not a widget (stage 77)
from ui.widgets import ScrollFrame
box_top = tk.Toplevel(root)
ScrollFrame(box_top).pack()                                            # binds the wheel for the whole program
box = ttk.Combobox(box_top, values=[str(k) for k in range(60)], state="readonly")
box.pack()
settle(0.3)
raised, keep = [], root.report_callback_exception
root.report_callback_exception = lambda *a: raised.append(f"{a[0].__name__}: {a[1]}")
root.tk.call("ttk::combobox::Post", box)
settle(0.3)
lst = f"{box.tk.call('ttk::combobox::PopdownWindow', box)}.f.l"
for seq_ in ("<MouseWheel>", "<Button-4>", "<Button-5>", "<Motion>", "<Button-3>", "<Control-a>", "<Control-c>", "<Control-z>", "<Control-k>", "<Control-w>"):
    root.tk.call("focus", "-force", lst)
    root.tk.call("event", "generate", lst, seq_)
    settle(0.05)
root.tk.call("ttk::combobox::Unpost", box)
check("wheel and keys over the open list of a combo box report no error", not raised, raised[:4])
root.tk.call("ttk::combobox::Post", box)
settle(0.3)
tops = [root.tk.splitlist(root.tk.call(lst, "yview"))[0]]
for seq_ in (("<MouseWheel>", "-delta", -120), ("<Button-5>",))[sys.platform.startswith("linux"):]:
    root.tk.call("event", "generate", lst, *seq_)
    settle(0.05)
    tops.append(root.tk.splitlist(root.tk.call(lst, "yview"))[0])
root.tk.call("ttk::combobox::Unpost", box)
check("the open list of a combo box scrolls with the wheel", float(tops[-1]) > float(tops[0]), tops)
root.report_callback_exception = keep
box_top.destroy()
settle(0.3)
# two kinds of scrolling panel share one wheel handler: passing over one, or closing its window, leaves the other scrolling (stage 77)
from ui.workbench.ui_kit import Scroll
w_top, k_top = tk.Toplevel(root), tk.Toplevel(root)
w_top.geometry("240x160+10+10")
k_top.geometry("240x160+300+10")
one, two = ScrollFrame(w_top), Scroll(k_top)
one.pack(fill="both", expand=True)
two.pack(fill="both", expand=True)
rows = [tk.Label(p_, text=f"row {k}") for p_ in (one.body, two.inner) for k in range(60)]
for r_ in rows:
    r_.pack()
settle(0.6)


def wheel_over(panel) -> bool:
    before, c_ = panel.canvas.yview()[0], panel.canvas
    x_, y_ = c_.winfo_rootx() + c_.winfo_width() // 2, c_.winfo_rooty() + c_.winfo_height() // 2
    row = root.winfo_containing(x_, y_)
    for seq_ in ("<Enter>", "<Button-5>", "<Leave>"):
        row.event_generate(seq_, x=5, y=5, rootx=x_, rooty=y_)
        settle(0.05)
    return panel.canvas.yview()[0] > before


moved = [wheel_over(one), wheel_over(two), wheel_over(one)]
k_top.destroy()
settle(0.1)
moved.append(wheel_over(one))
check("the wheel scrolls both kinds of panel, also after the other was used and closed", all(moved) and not late, (moved, late[:2]))
w_top.destroy()
# the wheel over a closed list, a number box or a slider scrolls the panel around it and never changes the value (stage 91)
f_top = tk.Toplevel(root)
f_top.geometry("240x200+10+10")
panel = ScrollFrame(f_top)
panel.pack(fill="both", expand=True)
picks, told = [], []
for k in range(8):
    picks += [ttk.Combobox(panel.body, values=["a", "b", "c"], state=("readonly", "normal")[k % 2]), ttk.Spinbox(panel.body, from_=0, to=9), tk.Spinbox(panel.body, from_=0, to=9),
              ttk.Scale(panel.body, from_=0, to=9), tk.Scale(panel.body, from_=0, to=9, orient="horizontal")]
for f_ in picks:
    f_.set("b") if isinstance(f_, ttk.Combobox) else f_.set(4) if hasattr(f_, "set") else (f_.delete(0, "end"), f_.insert(0, "4"))
    f_.pack()
    for seq_ in ("<<ComboboxSelected>>", "<<Increment>>", "<<Decrement>>"):
        f_.bind(seq_, lambda _e: told.append(_e.widget))
settle(0.5)
still, goes = [], []
for f_ in picks[10:15]:
    for down, up in (("<Button-5>", "<Button-4>"), ("<MouseWheel>", "<MouseWheel>"), ("<Shift-MouseWheel>", "<Shift-MouseWheel>")):
        was = str(f_.get())
        for seq_, d_ in ((down, -120), (up, 120), (down, -1), (up, 1)):                             # Windows turns in steps of 120, a Mac in steps of 1
            panel.canvas.yview_moveto((f_.winfo_y() - 60) / panel.body.winfo_height())                 # the field in the middle of the panel
            settle(0.03)
            top_ = panel.canvas.yview()[0]
            f_.event_generate(seq_, x=5, y=5, rootx=f_.winfo_rootx() + 5, rooty=f_.winfo_rooty() + 5, **({"delta": d_} if "Wheel" in seq_ else {}))
            settle(0.03)
            if str(f_.get()) != was:
                still.append((f_.winfo_class(), seq_, d_, was, f_.get()))
            if "Shift" not in seq_ and (panel.canvas.yview()[0] > top_) != (d_ < 0):
                goes.append((f_.winfo_class(), seq_, d_, top_, panel.canvas.yview()[0]))
check("the wheel over a closed list, a number box or a slider changes no value", not still and not told, (still[:4], len(told)))
check("and scrolls the panel around it", not goes, goes[:4])
f_top.destroy()
from ase.build import bulk
from ui.viewer.structure_3d_canvas import Structure3DViewer
v_top = tk.Toplevel(root)
v3 = Structure3DViewer(v_top)
v3.set_atoms(bulk("MgO", "rocksalt", a=4.21), "x")
titles = []
for lang_ in ("tr", "en"):
    i18n.set_language(lang_, persist=False)
    titles.append(next(it[3] for it in v3._build_scene(600, 400)[0] if it[0] == "head"))
check("3D title: the count and the words follow the language", "(MgO (2 atom))" in titles[0] and "dönme" in titles[0] and "(MgO (2 atoms))" in titles[1] and "rot=" in titles[1], titles)
v_top.destroy()
settle(0.3)
check("closed windows leave no timers that report errors", not late, late[:4])
root.destroy()
bad = [n_ for n_, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
