"""No event over any widget of any window may report an error (stage 77): pointer, wheel, clicks, common keys, open lists.

Every command of the menus that opens a window is run, with a structure loaded, and tests/widget_sweep.py goes over all that is shown,
in Turkish on the dark theme and in English on the light one. Needs a display."""
import faulthandler, os, sys, tempfile, threading, time, tkinter as tk, traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
_tmp = Path(tempfile.mkdtemp(prefix="sweep_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(_tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(_tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
os.environ["HOME"] = os.environ["USERPROFILE"] = str(_tmp)              # the error log and the last project of the user stay out of it
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (not cond and str(extra)) else ""), flush=True)


try:
    root = tk.Tk()
except tk.TclError as exc:
    print(f"SKIP: no display ({exc})")
    sys.exit(0)
from tkinter import colorchooser, filedialog, messagebox, simpledialog

for mod, names, answer in ((messagebox, ("showinfo", "showwarning", "showerror"), "ok"), (messagebox, ("askyesno", "askokcancel", "askretrycancel"), False),
                           (messagebox, ("askyesnocancel",), None), (messagebox, ("askquestion",), "no"),
                           (filedialog, ("askopenfilename", "asksaveasfilename", "askdirectory"), ""), (filedialog, ("askopenfilenames",), ()),
                           (simpledialog, ("askstring", "askinteger", "askfloat"), None), (colorchooser, ("askcolor",), (None, None))):
    for n_ in names:
        setattr(mod, n_, lambda *a, answer=answer, **k: answer)
import subprocess, webbrowser


def no_program(*a, **k):
    raise OSError("no other program is started by this test")


subprocess.Popen = no_program
os.startfile = lambda *a: None

webbrowser.open = lambda *a, **k: True
import widget_sweep as ws
from services.i18n import i18n
from ui.workbench import menus
from ui.workbench.workbench_window import MaterialsWorkbenchApp

root.geometry("1536x864+0+0")
app = MaterialsWorkbenchApp(root)
errors, where = [], ["start"]


def report(exc_type, exc, tb):
    own = [x for x in traceback.extract_tb(tb) if "tkinter" not in x.filename] or traceback.extract_tb(tb)
    errors.append(f"{where[0]}: {exc_type.__name__}: {exc} ({Path(own[-1].filename).name}:{own[-1].lineno})")


root.report_callback_exception = report
threading.excepthook = lambda a: report(a.exc_type, a.exc_value, a.exc_traceback)
root.tk.createcommand("bgerror", lambda *a: errors.append(f"{where[0]}: Tk: {str(root.tk.eval('set ::errorInfo'))[:300]}"))


def wait_window(self, window=None):
    """A window that waits for an answer: gone over like the others, then closed without one."""
    w = window or self
    if w.winfo_exists():
        ws.pump(root, 0.1)
        ws.sweep(w)
    if w.winfo_exists():
        w.destroy()


tk.Misc.wait_window = wait_window
from ase.build import bulk

cif = _tmp / "MgO.cif"
bulk("MgO", "rocksalt", a=4.21, cubic=True).write(str(cif))
# commands that end the program, start another one, start a job or change what this test sets itself
SKIP = ("Exit", "Çıkış", "Physics Campus", "Physics Laboratories", "Fizik", "Own Window", "Kendi Pencere", "Run Job", "Stop Job", "Check for Updates", "Güncelleme",
        "Obsidian", "Print", "PDF", "LaTeX", "Türkçe", "English", "Light", "Dark", "Same as", "Close All", "Full Screen", "Path to a Paper")


# buttons that start a job, a download or another program, or end this one
PRESS_SKIP = ("Çalıştır", "Run", "Başlat", "Start", "İndir", "Download", "Kur", "Install", "Onar", "Repair", "Kapat", "Close", "Exit", "Çıkış", "Sil", "Delete", "Tümünü", "TR", "EN")


def note(text: str) -> None:
    where[0] = text


def commands() -> list:
    """(label, function that runs it) of every entry in the menu bar."""
    out = []

    def walk(m):
        last = m.index("end")
        for k in range(0 if last is None else last + 1):
            kind = m.type(k)
            if kind == "cascade":
                walk(m.nametowidget(m.entrycget(k, "menu")))
            elif kind == "command" and str(m.entrycget(k, "state")) != "disabled":
                out.append((str(m.entrycget(k, "label")), lambda m=m, k=k: m.invoke(k)))
    walk(app._menubar)
    return out


def windows() -> dict:
    return {str(w): w for w in root.winfo_children() if isinstance(w, tk.Toplevel) and w.winfo_exists() and not w.overrideredirect() and str(root.tk.call("wm", "state", str(w))) != "withdrawn"}


def step(name: str, f) -> None:
    where[0] = name
    try:
        f()
        ws.pump(root, 0.4)
    except Exception:
        report(*sys.exc_info())


if "--trace" in sys.argv:
    faulthandler.dump_traceback_later(45)                              # where it hangs, if it does
only = [a for a in sys.argv[1:] if not a.startswith("--")]              # words of menu entries: only those, for a quick look
langs = [a[7:] for a in sys.argv[1:] if a.startswith("--lang=")] or ["tr", "en"]
part, parts = next((map(int, a[7:].split("/")) for a in sys.argv[1:] if a.startswith("--part=")), (1, 1))      # --part=2/3: the second third of the menus
for lang, mode in [x for x in (("tr", "dark"), ("en", "light")) if x[0] in langs]:
    step("language and theme", lambda: (i18n.set_language(lang, persist=False), app.set_theme(mode)))
    step("load a structure", lambda: app.load_structure(str(cif)))
    before, seen = len(errors), []
    where[0] = f"{lang} main window"
    points = {x: "main window" for x in ws.points(root)} if lang == "tr" else {}
    n = ws.sweep(root, seen) + ws.press(root, PRESS_SKIP, note) if part == 1 else 0
    check(f"[{lang}, {mode}] main window: {n} widgets, no error", len(errors) == before, errors[before:before + 6])
    opened, bad = 0, len(errors)
    for label, run in [c for k, c in enumerate(commands()) if k % parts == part - 1]:
        if any(s in label for s in SKIP) or (only and not any(o in label for o in only)):
            continue
        old = windows()
        step(f"{lang} {label}", run)
        for name, w in windows().items():
            if name in old:
                continue
            opened += 1
            t0 = time.monotonic()
            points.update({x: label for x in ws.points(w)} if lang == "tr" and w.winfo_exists() else {})
            k = ws.sweep(w, seen) if w.winfo_exists() else 0
            if w.winfo_exists():
                k += ws.press(w, PRESS_SKIP, note)
            print(f"  {label}: {k} widgets, {time.monotonic() - t0:.1f} s", flush=True)
        for name, w in windows().items():
            if name not in old and w.winfo_exists():
                cmd = root.tk.call("wm", "protocol", name, "WM_DELETE_WINDOW")
                step(f"{lang} close {label}", lambda: root.tk.eval(str(cmd)) if cmd else w.destroy())
                if w.winfo_exists():
                    w.destroy()
    ws.pump(root, 0.5)
    points = {x: label for x, label in points.items() if "0,25 · 0.25" not in x}        # says that both can be typed
    check(f"[{lang}] no decimal point in a Turkish window", not points, sorted(points.items())[:12])
    check(f"[{lang}, {mode}] {opened} windows of the menus: no error", len(errors) == bad, sorted(set(errors[bad:]))[:40])
    check(f"[{lang}] the sweep met lists, tables, texts and drawings", (only or parts > 1) or opened >= 20 and {"TCombobox", "Treeview", "Text", "Canvas"} <= set(seen), (opened, sorted(set(seen))))
check("the wheel changes no list, number or slider it passes over", not ws.turned, ws.turned[:8])
bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.stdout.flush()
os._exit(1 if bad else 0)
