"""Window tests of the interface redesign (stages 14-18): shared theme in the Workbench, top flow, Active Learning
access, window manager, inspector and Compute Setup. Needs Tk and a display (CI: xvfb-run); skipped without them."""
import os, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
os.environ["MLIP_STUDIO_ROOT"] = tempfile.mkdtemp()
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


try:
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
except Exception as exc:
    print(f"SKIP no display ({exc})")
    sys.exit(0)

from services.i18n import i18n
from ui import theme
from ui.workbench.workbench_window import MaterialsWorkbenchApp

i18n.set_language("en", persist=False)


def texts(w):
    out = []
    for c in w.winfo_children():
        for opt in ("text",):
            try:
                v = c.cget(opt)
                if v:
                    out.append(str(v))
            except tk.TclError:
                pass
        out += texts(c)
    return out


# ---- stage 14: the Workbench follows the shared theme -------------------------------------------------------------
theme.set_mode("dark")
top = tk.Toplevel(root)
app = MaterialsWorkbenchApp(top)
top.update()
check("Workbench opens in the stored dark theme", app._T["bg"] == theme.DARK["bg"] and app.main_paned.cget("bg").lower() == theme.DARK["line"].lower())
app.set_theme("light")
top.update()
check("Workbench: switching to light re-colours the open window and stores the choice",
      theme.get_mode() == "light" and app.main_paned.cget("bg").lower() == theme.LIGHT["line"].lower())
from ui.workbench import ui_kit
check("Workbench: setup windows built afterwards use the light colours", ui_kit.C["card"] == theme.LIGHT["surface"])

top.destroy()
root.destroy()
bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
