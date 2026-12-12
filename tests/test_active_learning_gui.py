"""Window smoke test: builds the window, runs the demo project through the first steps. Skipped without a display."""
import os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
try:
    import tkinter as tk
    root = tk.Tk()
except Exception as exc:  # no tkinter or no display
    print(f"SKIP no display ({exc})"); sys.exit(0)
from active_learning.gui import App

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
app.lang_var.set("EN"); root.update()
check("language switch", app.lang == "en" and app.now_lbl.cget("text") != "")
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
