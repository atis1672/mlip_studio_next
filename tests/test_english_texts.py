"""English texts (plan item 8): with English selected no Turkish text is left in the windows.

String tables are checked without a display. The windows (Active Learning on every tab with the example project, the
Workbench main window, its menus and setup windows) need Tk and a display (CI: xvfb-run); without them that part is
skipped. A text counts as Turkish when it holds a Turkish letter (ğ ı ş ç ö ü İ Ş Ğ Ç Ö Ü). Allowed: the language name
"Türkçe" in the language menu and the authors' names.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import os, re, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
os.environ.setdefault("MLIP_STUDIO_ROOT", tempfile.mkdtemp())
results = []
TR = re.compile(r"[ğışçöüİŞĞÇÖÜ]")
ALLOWED = ("Türkçe", "Önen", "Genç", "Dil / Language")


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


def turkish(s):
    s = str(s)
    for a in ALLOWED:
        s = s.replace(a, "")
    return bool(TR.search(s))


# ---- string tables ------------------------------------------------------------------------------------------------------
from services.i18n import strings as S
bad = [k for k, v in S.STRINGS.items() if isinstance(v, dict) and ("en" not in v or turkish(v["en"]))]
check("Workbench string table: every key has an English text without Turkish letters", not bad, bad[:5])
from active_learning import gui as algui
bad = [k for k, v in algui.TXT["en"].items() if turkish(v)]
check("Active Learning texts: English table has no Turkish letters", not bad, bad[:5])
check("Active Learning texts: same keys in both languages", set(algui.TXT["tr"]) == set(algui.TXT["en"]))

# ---- windows ------------------------------------------------------------------------------------------------------------
try:
    import tkinter as tk
    from tkinter import ttk
    root = tk.Tk(); root.withdraw()
except Exception as exc:
    print(f"SKIP windows ({exc})")
    root = None


def texts(w):
    out = []
    for opt in ("text", "title", "label"):
        try:
            v = w.cget(opt)
            if v:
                out.append(str(v))
        except Exception:
            pass
    try:
        if isinstance(w, ttk.Notebook):
            out += [w.tab(t, "text") for t in w.tabs()]
        if isinstance(w, ttk.Treeview):
            out += [w.heading(c, "text") for c in w["columns"]]
        if isinstance(w, ttk.Combobox):
            out += list(w.cget("values"))
        if isinstance(w, tk.Menu) and w.index("end") is not None:
            for i in range(w.index("end") + 1):
                try:
                    out.append(w.entrycget(i, "label"))
                except Exception:
                    pass
    except Exception:
        pass
    for c in w.winfo_children():
        out += texts(c)
    return out


if root is not None:
    from services.i18n import i18n
    i18n.set_language("en", persist=False)
    top = tk.Toplevel(root)
    app = algui.App(top); app.lang_var.set("EN"); top.update()
    app.demo_project(); top.update()
    for tab in list(app.tabs) + [app.mc_tab]:
        app.nb.select(tab); top.update()
    left = [s for s in texts(top) if turkish(s)]
    app.dft_code_var.set("VASP"); app._refresh(); top.update()
    left += [s for s in texts(top) if turkish(s)]
    check("Active Learning window in English: no Turkish text on any tab (CASTEP and VASP)", not left, left[:5])
    top.destroy()
    try:
        from ui.workbench.workbench_window import MaterialsWorkbenchApp
    except Exception as exc:
        print(f"SKIP Workbench window ({exc})")
    else:
        wtop = tk.Toplevel(root)
        wb = MaterialsWorkbenchApp(wtop); wtop.update()
        left = [s for s in texts(wtop) if turkish(s)]
        try:
            left += [s for s in texts(wtop.nametowidget(wtop.cget("menu"))) if turkish(s)]
        except Exception:
            pass
        for fn in ("open_setup_window", "open_catalog", "open_matrix"):
            w = getattr(wb.compute_panel, fn)(); wtop.update()
            left += [s for s in texts(w) if turkish(s)]
        before = set(wtop.winfo_children()) | set(root.winfo_children())
        wb.open_simulation_settings_window(); wtop.update()
        for t in set(wtop.winfo_children()) | set(root.winfo_children()):
            if isinstance(t, tk.Toplevel) and t not in before:
                left += [s for s in texts(t) if turkish(s) and s != "Türkçe"]
                check("settings window: a few rows, so its size is fixed (no maximize button, no empty screen)", not any(int(v) for v in t.resizable()) and t.winfo_reqwidth() < 700, t.resizable())
        check("Workbench in English: main window, menus, setup, catalog, matrix and settings windows have no Turkish text", not left, left[:5])
    root.destroy()

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
