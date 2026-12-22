"""Window smoke test: builds the window, runs the demo project through the first steps. Skipped without a display."""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
try:
    import tkinter as tk
    root = tk.Tk()
except Exception as exc:  # no tkinter or no display
    print(f"SKIP no display ({exc})"); sys.exit(0)
from tkinter import messagebox
from active_learning.gui import App
for _n in ("showinfo", "showwarning", "showerror"):                    # nobody is there to press OK: a message box would wait for ever
    setattr(messagebox, _n, lambda *a, _n=_n, **k: check(f"no message box ({_n}: {' | '.join(map(str, a))})", _n != "showerror"))

ok = True
def check(name, cond):
    global ok
    ok = ok and bool(cond); print(("PASS " if cond else "FAIL ") + name)

def wait(app, limit=120):
    t0 = time.time()
    while app.busy and time.time() - t0 < limit:
        root.update(); time.sleep(0.05)
    root.update()

app = App(root)
check("window opens without project", app.session is None)
app.demo_project(); root.update()
check("demo project has a pool", len(app.session.pool()) == 24)
check("guidance says run committee", app.session.next_action()["key"] == "run_committee")
app.run_committee(); wait(app)
check("committee done", app.session.next_action()["key"] == "select")
app.nsel.set(5); app.do_select(); wait(app)
check("selection table filled", len(app.tree.get_children()) > 0)
# box with the reasons for structures that were not added (plan item 1b)
from active_learning.pool import structure_problems
from ase.build import bulk
big = bulk("Si", "diamond", a=5.43, cubic=True).repeat((4, 4, 4))[:502]
crash = bulk("Si", "diamond", a=5.43, cubic=True); crash.positions[1] = crash.positions[0] + 0.2
res = {"added": [], "duplicates": 0, "rejected": [1, 2],
       "rejected_details": [("MIL125.cif", structure_problems(big)), ("crash.cif", structure_problems(crash))]}
app.lang_var.set("TR"); root.update()
box = app.show_rejections(res); root.update()
check("rejection box (tr): both files, reasons and the Workbench hint",
      box is not None and "MIL125.cif: 502 atom: DFT maliyeti çok yüksek (sınır 300)" in box.rej_text
      and "crash.cif: atomlar çok yakın" in box.rej_text and "Workbench'te MLIP ile hesaplayabilirsin" in box.rej_text)
def _buttons(w):
    out = []
    for c in w.winfo_children():
        if c.winfo_class() == "TButton":
            out.append(c.cget("text"))
        out += _buttons(c)
    return out
check("rejection box: 'Open the Workbench' button for the atom limit", "Workbench'i aç" in _buttons(box))
box.destroy()
# shared theme (stage 14): the switch in the top bar stores the choice for every window
from ui import theme
check("theme switch: shows the stored choice", app.theme_cb.get() in ("Açık", "Light"))
app.set_theme("dark"); root.update()
check("theme switch: dark is stored and applied", theme.get_mode() == "dark" and app.pal["bg"] == theme.DARK["bg"]
      and app.detail.cget("background").lower() == theme.DARK["surface"].lower())
app.set_theme("light"); root.update()
check("theme switch: back to light", theme.get_mode() == "light" and app.detail.cget("background").lower() == theme.LIGHT["surface"].lower())
check("no box when nothing was rejected", app.show_rejections({"added": [1], "rejected": [], "rejected_details": [], "duplicates": 0}) is None)
app.lang_var.set("EN"); root.update()
check("language switch", app.lang == "en" and app.now_lbl.cget("text") != "")
box = app.show_rejections(res); root.update()
check("rejection box (en): English reasons and hint", "502 atoms: DFT cost will be very high (limit 300)" in box.rej_text
      and "in the Workbench" in box.rej_text and "Open the Workbench" in _buttons(box))
box.destroy()
root.destroy()
# the same check the packaged program runs with --guitest: a whole round through the buttons, then a narrow window
from active_learning.guicheck import run_gui_check
try:
    run_gui_check(log=print)
    check("window: whole round through the buttons, long lines wrap in a narrow window", True)
except Exception as exc:
    import traceback; traceback.print_exc()
    check(f"window: whole round through the buttons ({exc})", False)
sys.exit(0 if ok else 1)
