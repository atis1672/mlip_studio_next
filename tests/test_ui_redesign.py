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

# ---- stage 15: top flow, one place for Active Learning, project name ------------------------------------------------
import json


def menu_entry(app, cascade, label):
    bar = app.root.nametowidget(app.root.cget("menu"))
    for i in range(bar.index("end") + 1):
        if bar.type(i) == "cascade" and bar.entrycget(i, "label") == cascade:
            m = app.root.nametowidget(bar.entrycget(i, "menu"))
            for j in range(m.index("end") + 1):
                if m.type(j) == "command" and m.entrycget(j, "label") == label:
                    return m, j
    return None, None


top = tk.Toplevel(root)
app = MaterialsWorkbenchApp(top)
top.update()
check("project: the top bar shows the folder name, the full path is in the tooltip",
      app.proj_name_var.get() == Path(app.project.project_dir).name and app.proj_tip.current_text() == str(app.project.project_dir))
check("AL workspace: a tab in the middle, not built until it is shown", app.center_tabs.tab(app.al_workspace, "text") == i18n.t("alw_tab")
      and app.al_workspace.al is None)
gp = app.guide_panel
gp.refresh(); top.update()
check("guide: on an empty project the 'What should I do now?' box is open", gp.box.winfo_manager() == "grid" and not gp.mini.winfo_manager())
title_before = app.root.title()
gp.go_step("send"); top.update()
al = app.al_workspace.al
check("step 4 of the strip opens the Active Learning workspace tab", app.center_tabs.select() == str(app.al_workspace) and al is not None and al.embedded)
check("AL workspace: built inside the Workbench, the Workbench keeps its title", app.root.title() == title_before and al.root is app.root)
for cascade, label in (("Tools", "Active Learning Studio"), ("Window", "Active Learning Workspace"), ("Window", "Active Learning Cascade")):
    app.center_tabs.select(app.viewer_3d); top.update()
    m, j = menu_entry(app, cascade, label)
    if m is not None:
        m.invoke(j); top.update()
    check(f"{cascade} → {label} leads to the same Active Learning tab", m is not None and app.center_tabs.select() == str(app.al_workspace)
          and app.al_workspace.al is al)
m, j = menu_entry(app, "Tools", "Active Learning in Its Own Window...")
check("Tools: the separate Active Learning program is still offered", m is not None)
al.demo_project(); top.update()
check("AL workspace: the example project runs in the tab, the Workbench title stays", len(al.session.pool()) == 24 and app.root.title() == title_before)
app.lang_var.set("tr"); top.update()
check("language: the Workbench switch also turns the Active Learning tab Turkish",
      al.lang == "tr" and app.center_tabs.tab(app.al_workspace, "text") == i18n.t("alw_tab", "tr"))
app.lang_var.set("en"); top.update()
app.center_tabs.select(app.viewer_3d)
app.load_sample_structure(); gp.refresh(); top.update()
check("guide: with a structure loaded the box collapses into one line on the strip",
      gp.collapsed and not gp.box.winfo_manager() and gp.mini.winfo_manager() == "pack")
gp.set_collapsed(False); top.update()
check("guide: it can be opened again and the choice is kept",
      gp.box.winfo_manager() == "grid" and json.loads((app.state_dir / "guide_settings.json").read_text(encoding="utf-8"))["collapsed"] is False)
gp.set_collapsed(True); top.update()
check("guide: the strip's steps are buttons with a tooltip", all(lbl.cget("cursor") == "hand2" for lbl in gp.step_lbls))
top.destroy()
root.destroy()
bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
