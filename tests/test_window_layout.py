"""The Workbench window (stage 62): the 3D view gets the room, the panels around it open and close, and what the user chose
is there again after a restart. The window part is left out where there is no display."""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import json, os, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
os.environ["MLIP_STUDIO_ROOT"] = tempfile.mkdtemp()
import tkinter as tk
from tkinter import ttk

results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (not cond and str(extra)) else ""))


# ---- the stored choices, without a window ------------------------------------------------------------------------------
from ui.workbench import layout

d = Path(tempfile.mkdtemp())
check("no file: no choices, the size of the window decides", layout.load(d) == {} and [layout.is_open({}, p, 1480, 784) for p in ("left", "right", "jobs")] == [True, False, False]
      and [layout.is_open({}, p, 1920, 1000) for p in ("left", "right", "jobs")] == [True, True, True])
layout.save(d, right=True, left_w=333)
layout.save(d, jobs=False)
check("choices are added to the ones before", layout.load(d) == {"right": True, "left_w": 333, "jobs": False})
check("a choice wins over the size", layout.is_open(layout.load(d), "right", 1000, 600) and not layout.is_open(layout.load(d), "jobs", 1920, 1000))
(d / "layout.json").write_text(json.dumps({"left": "yes", "right_w": 9999, "jobs_h": 3, "x": 1, "left_w": True}), encoding="utf-8")
check("wrong values are left out, sizes stay within limits", layout.load(d) == {"right_w": layout.LIMITS["right_w"][1], "jobs_h": layout.LIMITS["jobs_h"][0]}, layout.load(d))
(d / "layout.json").write_text("{broken", encoding="utf-8")
check("a damaged file is no reason to stop", layout.load(d) == {} and layout.save(d, left=False) == {"left": False})

# ---- the window ----------------------------------------------------------------------------------------------------------
try:
    root = tk.Tk()
except tk.TclError as exc:                                          # the headless step on GitHub; the xvfb step runs this part
    print("NOTE no display, the window is not checked:", exc)
    print(f"\n{sum(ok for _, ok in results)}/{len(results)} passed")
    sys.exit(0 if all(ok for _, ok in results) else 1)
root.withdraw()
from services.i18n import i18n
from ui import theme
from ui.workbench.workbench_window import MaterialsWorkbenchApp

i18n.set_language("tr", persist=False)
theme.set_mode("light")
theme.apply_ttk(root)
W, H = min(1360, root.winfo_screenwidth() - 20), min(660, root.winfo_screenheight() - 90)


def start(geometry=None):
    top = tk.Toplevel(root)
    a = MaterialsWorkbenchApp(top)
    top.geometry(f"{geometry or f'{W}x{H}'}+0+0")                  # after the app, which sets a size of its own from the screen
    settle(top)
    return top, a


def settle(top, ms=500):
    end = time.time() + ms / 1000
    while time.time() < end:
        top.update()
        time.sleep(0.02)


def share(top, a):
    c = a.viewer_3d.canvas
    return c.winfo_width() * c.winfo_height() / (top.winfo_width() * top.winfo_height())


def cut_texts(w, out=None):
    """Buttons, labels and tabs that are narrower than their own text."""
    out = [] if out is None else out
    for c in w.winfo_children():
        if isinstance(c, tk.Toplevel) or not c.winfo_ismapped():
            continue
        if c.winfo_class() in ("TButton", "Button", "TMenubutton", "TCheckbutton") and c.winfo_width() < c.winfo_reqwidth() - 2:
            out.append((str(c.cget("text")), c.winfo_width(), c.winfo_reqwidth()))
        if isinstance(c, ttk.Notebook) and c.winfo_width() < c.winfo_reqwidth() and c.winfo_width() < 300:
            out.append(("tabs", c.winfo_width(), c.winfo_reqwidth()))
        cut_texts(c, out)
    return out


def last_tab_end(nb):
    """x where the last tab of a notebook ends."""
    x = nb.winfo_width() - 1
    while x > 0 and not str(nb.identify(x, 12)):
        x -= 1
    return x


top, app = start()
app.load_sample_structure()
settle(top)
check("small window: the 3D view has almost half of it, though the explorer is open", share(top, app) > (0.40 if W >= 1200 else 0.33) and app._left_pane.winfo_ismapped(), f"{100 * share(top, app):.0f} %")
check("small window: the Inspector and the jobs table start closed, a strip at the edge opens the Inspector",
      not app._right_pane.winfo_ismapped() and not app.jobs_panel.frame.winfo_ismapped() and app.right_strip.winfo_ismapped())
check("loading a structure leaves the Inspector closed", not app.panel_open("right"))
before = share(top, app)
app.right_strip.command(); settle(top)
check("the strip opens the Inspector with the structure's data", app._right_pane.winfo_ismapped() and not app.right_strip.winfo_ismapped()
      and "TiO2" in app.right_panel.inspector_text.get("1.0", "end") and share(top, app) < before)
check("the open panel is written down", json.loads((Path(app.state_dir) / "layout.json").read_text(encoding="utf-8")).get("right") is True)
app.set_panel("jobs", True); settle(top)
check("nothing is left in the panes twice", len(app.main_paned.panes()) == 3 and len(app.v_paned.panes()) == 2)

for lang in ("tr", "en"):
    app.lang_var.set(lang); app._on_lang_change(); settle(top)
    bad = cut_texts(top)
    check(f"all panels open, {lang}: no button is cut", not bad, bad)
    nb = app.right_panel.nb
    check(f"all panels open, {lang}: the ✕ does not lie on the last tab", last_tab_end(nb) <= app.right_panel.btn_close.winfo_x() + 1,
          (last_tab_end(nb), app.right_panel.btn_close.winfo_x()))
    from tkinter import font as tkfont
    f = tkfont.Font(root=top, font=("Segoe UI", 9, "bold"))
    tb = app.jobs_panel.table
    short = [tb.heading(c, "text") for c in tb.cget("columns") if int(tb.column(c, "width")) < f.measure(tb.heading(c, "text")) + 8]
    check(f"jobs table, {lang}: every title fits its column", not short, short)
    tabs = [app.center_tabs.tab(x, "text") for x in app.center_tabs.tabs()]
    f2 = tkfont.Font(root=top, font=ttk.Style(top).lookup("TNotebook.Tab", "font") or "TkDefaultFont")
    if W >= 1200:
        check(f"workspace tabs, {lang}: short names that fit side by side", sum(f2.measure(x) + 28 for x in tabs) <= app.center_tabs.winfo_width() + 4, (tabs, app.center_tabs.winfo_width()))
    else:                                                          # a 1024 px screen (GitHub's Windows): not with every panel open
        print(f"NOTE window of {W} px: the workspace tabs are not measured with every panel open ({lang})")

# the pointer over a divider: the resize arrow belongs to the divider alone (events only, the user's mouse is left where it is)
def shown_over(w):
    """The cursor Tk shows over a widget: its own or that of the nearest one above."""
    while w is not None and w is not top:
        if str(w.cget("cursor")):
            return str(w.cget("cursor"))
        w = w.master
    return ""


from ui import widgets as _w

first = [str(top.tk.call(str(n), "cget", "-cursor")) for p in (app.main_paned, app.v_paned) for n in p.panes()]
check("before any move of the mouse: every panel already has the arrow", set(first) == {"arrow"}, first)
guard = getattr(root, "_pointer_guard", None)                          # one for the program, kept by its first window
check("the guard of the pointer is there on Windows, and only there", (guard is not None) == (sys.platform == "win32"), guard)


class _User32:                                                        # stands in for Windows: one pointer, set and read
    now = "we"
    def GetCursor(self): return self.now
    def SetCursor(self, c): self.now = c


g = object.__new__(_w.PointerGuard)
g.root, g.user32, g.shape = top, _User32(), {n: n for n in ("arrow", "xterm", "hand2", "we", "ns")}
seen = []
for shown in ("we", "ns"):
    for w in (app.viewer_3d.canvas, app.tree, app.center_tabs, app.left_strip):
        g.user32.now = shown
        seen.append((g.mend(w), g.user32.now))
check("a resize pointer left over a panel is put back", seen == [(True, "arrow"), (True, "arrow"), (True, "arrow"), (True, "hand2")] * 2, seen)
g.user32.now = "arrow"
check("the right pointer is left alone", not g.mend(app.viewer_3d.canvas) and g.user32.now == "arrow")
if sys.platform == "win32" and guard is not None:                      # the real pointer of Windows
    guard.user32.SetCursor(guard.shape["we"])
    if guard.user32.GetCursor() == guard.shape["we"]:                  # not every service session keeps one
        check("Windows: the arrow is really back", guard.mend(app.viewer_3d.canvas) and guard.user32.GetCursor() == guard.shape["arrow"])
    else:
        print("NOTE this session keeps no pointer: not checked with the real one")

app.v_paned.event_generate("<Motion>", x=200, y=app.v_paned.sash_coord(0)[1] + 3)
app.main_paned.event_generate("<Motion>", x=app.main_paned.sash_coord(0)[0] + 3, y=120)
check("over a divider: the resize pointer", shown_over(app.main_paned) == "sb_h_double_arrow", shown_over(app.main_paned))
g.user32.now = "we"
check("over a divider the guard leaves the resize pointer", not g.mend(app.main_paned) and g.user32.now == "we")
check("over the 3D view at the same moment: the arrow", shown_over(app.viewer_3d.canvas) == "arrow", shown_over(app.viewer_3d.canvas))
own = [str(top.tk.call(str(n), "cget", "-cursor")) for p in (app.main_paned, app.v_paned) for n in p.panes() if str(n) != str(app.main_paned)]
check("every panel has a cursor of its own and takes none from the divider", len(own) == 4 and set(own) == {"arrow"}, own)
settle(top, 350)

# sizes and choices after a restart
app.main_paned.sash_place(0, 330, 1); settle(top, 200)
app._remember_sizes()
wide = app._left_pane.winfo_width()
app.set_panel("left", False); settle(top)
check("closing the explorer leaves its strip on the left", app.left_strip.winfo_ismapped() and not app._left_pane.winfo_ismapped())
app.set_guide_visible(False); settle(top, 200)
check("the Window menu shows what is open", [app._panel_vars[k].get() for k in ("left", "right", "jobs", "guide")] == [False, True, True, False])
top.destroy(); root.update()
top, app = start()
check("restart: the same panels are open and closed", (app.panel_open("left"), app.panel_open("right"), app.panel_open("jobs")) == (False, True, True)
      and app.left_strip.winfo_ismapped() and app._right_pane.winfo_ismapped() and app.jobs_panel.frame.winfo_ismapped() and not app._panel_vars["guide"].get())
app.set_panel("left", True); settle(top)
check("restart: the explorer comes back in the width it had", abs(app._left_pane.winfo_width() - wide) <= 12, (app._left_pane.winfo_width(), wide))
app._panel_vars["jobs"].set(False); app._panel_from_menu("jobs"); settle(top)
check("the Window menu closes a panel", not app.jobs_panel.frame.winfo_ismapped() and app.btn_jobs_toggle.cget("text") == "▸")
top.geometry(f"{W - 200}x{H - 40}+0+0"); settle(top)
check("another window size does not undo a choice", app.panel_open("right") and not app.panel_open("jobs"))
bar = app._menubar
m_theme = next(app.root.nametowidget(bar.entrycget(i, "menu")) for i in range(bar.index("end") + 1) if bar.type(i) == "cascade" and bar.entrycget(i, "label") in ("Theme", "Tema"))
check("the Theme menu is in the menu bar with its three choices, the light theme ticked",
      [m_theme.entrycget(i, "label") for i in range(m_theme.index("end") + 1)] in (["Light", "Dark", "Same as the System"], ["Açık", "Koyu", "Sistemle aynı"])
      and app._theme_choice.get() == "light", app._theme_choice.get())
m_theme.invoke(1); settle(top)
_st = ttk.Style(app.root)
check("after a live switch the text of buttons, menu buttons and lists has the dark theme's colour",
      all(str(_st.lookup(s, "foreground")) == theme.DARK["ink"] for s in ("TButton", "TMenubutton", "Treeview", "TCheckbutton")),
      str([str(_st.lookup(s, "foreground")) for s in ("TButton", "TMenubutton", "Treeview", "TCheckbutton")]))
check("Theme > Dark changes the window and is stored", theme.get_mode() == "dark" and app._T["surface"] == theme.DARK["surface"])
sash = theme.DARK["sash"].lower()
check("dark theme: dividers and strips take its colours", app.main_paned.cget("bg").lower() == sash == app.v_paned.cget("bg").lower()
      and app.left_strip.cget("bg").lower() == theme.DARK["surface"].lower(), (app.main_paned.cget("bg"), app.left_strip.cget("bg")))
app.set_panel("right", False); settle(top)
app.show_right(app.right_panel.tab_inspector); settle(top, 200)
check("a panel the user closed does not open by itself", not app.panel_open("right"))
app.show_right(app.right_panel.tab_ai, ask=True); settle(top, 200)
check("... but it opens for something the user asked for", app.panel_open("right") and app.right_panel.nb.select() == str(app.right_panel.tab_ai))
top.destroy()
theme.set_mode("light")

print(f"\n{sum(ok for _, ok in results)}/{len(results)} passed")
sys.exit(0 if all(ok for _, ok in results) else 1)
