"""Timers die with their widget. tkinter names a callback's Tcl command after the object's id and the function's name, so a timer
left behind by a destroyed widget can call a NEW callback that got the freed name: with the wrong arguments, or as a command that
should never run. The name is reused on purpose here, so the test fails on the old code every time (found in Physics Campus, whose
window helpers came from this program); then widgets are built and closed quickly, where Python reuses the names by itself."""
import os
import sys
import tempfile
import time
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJ))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
results = []


def check(name, ok, info=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  [{info}]"), flush=True)


try:
    import tkinter as tk
    tk.Tk().destroy()
except Exception as exc:
    print(f"SKIP window ({exc})")
    sys.exit(0)

from tkinter import ttk

from ui import theme


def jobs(root):
    """{job id: name of the command it calls} of the pending timers."""
    out = {}
    for j in root.tk.splitlist(root.tk.call("after", "info")):
        try:
            out[j] = str(root.tk.splitlist(root.tk.splitlist(root.tk.call("after", "info", j))[0])[0])
        except (tk.TclError, IndexError):
            pass
    return out


def pump(root, s):
    end = time.time() + s
    while time.time() < end:
        root.update()
        time.sleep(0.01)


root = tk.Tk()
root.withdraw()
theme.apply_ttk(root)
errors = []
root.report_callback_exception = lambda *e: errors.append(repr(e[1]))

w = tk.Toplevel(root)
root.update()
a, b = w.after(150, lambda: None), w.after_idle(lambda: None)
w.destroy()
left = jobs(root)
check("a closed window's timers are cancelled at once", a not in left and b not in left, left)

f = tk.Frame(root)
a, b = f.after(150, lambda: None), f.after_idle(lambda: None)
f.destroy()
left = jobs(root)
check("a destroyed frame's timers are cancelled at once (a page that is built again)", a not in left and b not in left, left)

called = []
w = tk.Toplevel(root)
root.update()
job = w.after(100, lambda: None)
name = jobs(root)[job]
w.destroy()
e = ttk.Entry(root)
root.tk.createcommand(name, tk.CallWrapper(lambda _e: called.append(1), None, e).__call__)
pump(root, 0.35)
check("an old timer never calls a new callback that took its command's name", not errors and not called, (errors, called))
root.tk.deletecommand(name)
e.destroy()

ran = []
w = tk.Toplevel(root)
w.after(50, lambda: ran.append("after"))
w.after_idle(lambda: ran.append("idle"))
gone = tk.Frame(w)
gone.after(40, lambda: ran.append("must not run"))
gone.destroy()
pump(root, 0.3)
check("timers of an open window still run, also after another widget in it is destroyed", sorted(ran) == ["after", "idle"], ran)
w.destroy()

errors.clear()
for _k in range(40):                                                   # on the old code this alone gives errors in most runs
    w = tk.Toplevel(root)
    f = tk.Frame(w)
    for _i in range(5):
        f.after(5, lambda: None)
    f.destroy()
    for _i in range(5):
        tk.Entry(w).bind("<Key>", lambda _e: None)
    pump(root, 0.012)
    w.destroy()
check("pages built and closed quickly: no timer reaches a callback of the next page", not errors, (len(errors), errors[:1]))
root.destroy()

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
