"""Changing the language in the open Workbench leaves no text behind in the old one (stage 79).

The window is opened in one language and switched to the other; what it shows then must be what a window opened in that language shows:
with nothing selected, with a structure, and with a finished and a failed job. Needs a display."""
import collections, json, os, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(errors="replace")


def shown(root) -> list:
    """Every text the window shows: labels, buttons, menus, tabs, tables, drawings, text boxes."""
    out = []

    def tree(w, node=""):
        for c in w.get_children(node):
            out.append(("row", str(w.item(c, "text")).strip()))
            out.extend(("cell", str(v)) for v in w.item(c, "values"))
            tree(w, c)

    def walk(w):
        cls = w.winfo_class()
        try:
            if cls == "Menu":
                if hasattr(w, "_recent"):                              # filled whenever it opens
                    w.tk.eval(str(w.cget("postcommand")))
                last = w.index("end")
                out.extend(("menu", str(w.entrycget(k, "label"))) for k in range(0 if last is None else last + 1) if w.type(k) not in ("separator", "tearoff"))
            elif cls == "TNotebook":
                out.extend(("tab", str(w.tab(t, "text"))) for t in w.tabs())
            elif cls == "Treeview":
                out.extend(("heading", str(w.heading(c, "text"))) for c in ("#0", *w.cget("columns")))
                tree(w)
            elif cls == "Text":
                out.append(("text", w.get("1.0", "end").strip()))
            elif cls == "Canvas":
                out.extend(("drawing", str(w.itemcget(i, "text"))) for i in w.find_all() if w.type(i) == "text")
            elif cls in ("TCombobox", "TEntry", "Entry", "TSpinbox", "Spinbox"):
                out.append(("field", str(w.get())))
                if cls == "TCombobox":
                    out.extend(("choice", str(v)) for v in w.cget("values"))
            elif "text" in w.keys():
                out.append((cls, str(w.cget("text")).strip()))
        except Exception as exc:
            out.append(("unreadable", f"{cls}: {exc}"))
        for c in w.winfo_children():
            if c.winfo_manager() or c.winfo_class() == "Menu":         # not what was taken off the window: it is filled again before it is shown
                walk(c)
    walk(root)
    return [list(x) for x in out if x[1]]


def child(start: str, end: str, home: str, out: str) -> None:
    import tkinter as tk
    from tkinter import messagebox
    for n in ("showinfo", "showwarning", "showerror"):
        setattr(messagebox, n, lambda *a, **k: "ok")
    from ase.build import bulk
    from services.i18n import i18n
    from ui.workbench.workbench_window import MaterialsWorkbenchApp

    i18n.set_language(start)
    root = tk.Tk()
    root.geometry("1536x864+0+0")
    app = MaterialsWorkbenchApp(root)

    def pump(s=0.8):
        t = time.time() + s
        while time.time() < t:
            root.update()
            time.sleep(0.01)
    pump(2.0)
    cif = Path(home) / "MgO.cif"
    if not cif.exists():
        bulk("MgO", "rocksalt", a=4.21, cubic=True).write(str(cif))
    states = {}

    def look(name):
        """The texts in the language asked for; the switch is made with this state on the screen."""
        app.lang_var.set(start)
        pump()
        if name == "structure":
            app.load_structure(str(cif))
        elif name == "jobs":
            for k, st in ((901, "Completed"), (902, "Failed")):
                app.jobs.append({"id": f"JOB_WF_{k}", "name": "x", "status": st, "model": "medium-mpa-0", "progress": "-", "elapsed": "00:00:10", "calcs": ["opt"]})
            app._refresh_job_monitor()
            app._refresh_explorer()
            app._refresh_overview_tab()
            app.selected_kind, app.selected_id = "Job", "JOB_WF_901"
            app._refresh_inspector_panel()
        pump()
        if end != start:
            app.lang_var.set(end)
        else:                                                          # the sentence about the change belongs to both windows
            app.status_var.set(f"{i18n.t('lang_changed')} | {app.project.name}")
        pump(1.2)
        states[name] = shown(root)
    for name in ("empty", "structure", "jobs"):
        look(name)
    Path(out).write_text(json.dumps(states, ensure_ascii=False), encoding="utf-8")
    root.destroy()


def run(start: str, end: str) -> dict:
    home = tempfile.mkdtemp(prefix="lang_")
    env = dict(os.environ, HOME=home, USERPROFILE=home, MLIP_STUDIO_SETTINGS_DIR=home + "/settings", MLIP_STUDIO_ROOT=home + "/root", MLIP_NO_UPDATE_CHECK="1",
               PYTHONIOENCODING="utf-8")
    env.pop("MLIP_STUDIO_LANG", None)
    out = Path(home) / "out.json"
    p = subprocess.run([sys.executable, __file__, "--child", start, end, home, str(out)], env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=400)
    if not out.exists():
        print(p.stdout[-1500:], p.stderr[-3000:])
        return {}
    return json.loads(out.read_text(encoding="utf-8").replace(json.dumps(home)[1:-1], "~").replace(Path(home).name, "~").replace("My Project", "Projem"))      # the first project's name is given once, not translated


if __name__ == "__main__":
    if "--child" in sys.argv:
        child(*sys.argv[2:6])
        sys.exit(0)
    import tkinter as tk
    try:
        tk.Tk().destroy()
    except tk.TclError as exc:
        print(f"SKIP: no display ({exc})")
        sys.exit(0)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(2) as pool:
        got = dict(zip([("tr", "tr"), ("en", "tr"), ("en", "en"), ("tr", "en")], pool.map(lambda x: run(*x), [("tr", "tr"), ("en", "tr"), ("en", "en"), ("tr", "en")])))
    bad = 0
    for lang, other in (("tr", "en"), ("en", "tr")):
        for state in ("empty", "structure", "jobs"):
            a, b = (collections.Counter(map(tuple, got[k].get(state, []))) for k in ((lang, lang), (other, lang)))
            left = sorted((b - a).items())
            missing = sorted((a - b).items())
            ok = len(a) > 100 and not left and not missing
            bad += not ok
            print(("PASS " if ok else "FAIL ") + f"[{other} -> {lang}] {state}: {len(a)} texts, the switched window shows what a fresh one does")
            for sign, items in (("left behind", left), ("expected", missing)):
                for (kind, text), n in ([] if ok else items[:40]):
                    print(f"      {sign}: {kind} {text[:140]!r}")
    print(f"\n{6 - bad}/6 checks passed")
    sys.exit(1 if bad else 0)
