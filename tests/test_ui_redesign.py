"""Window tests of the interface redesign (stages 14-18): shared theme in the Workbench, top flow, Active Learning
access, window manager, inspector and Compute Setup. Needs Tk and a display (CI: xvfb-run); skipped without them."""
import os, sys, tempfile, time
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
    from tkinter import ttk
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
check("Workbench opens in the stored dark theme", app._T["bg"] == theme.DARK["bg"] and app.main_paned.cget("bg").lower() == theme.DARK["sash"].lower())
app.set_theme("light")
top.update()
check("Workbench: switching to light re-colours the open window and stores the choice",
      theme.get_mode() == "light" and app.main_paned.cget("bg").lower() == theme.LIGHT["sash"].lower())
from ui.workbench import ui_kit
check("Workbench: setup windows built afterwards use the light colours", ui_kit.C["card"] == theme.LIGHT["surface"])

top.destroy()

# ---- stage 15: top flow, one place for Active Learning, project name ------------------------------------------------
import json


sys.path.insert(0, str(ROOT / "tests"))
from ui_audit import icon_of, labels_of, menu_at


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
check("guide: one row at the start, also on an empty project, with the sample and the bulb at its end", gp.strip.winfo_manager() and not gp.box.winfo_manager()
      and gp.btn_more.winfo_manager() and gp.btn_sample_top.winfo_manager())
gp.set_collapsed(False); top.update()
check("guide: 'What should I do now?' opens the text under it", gp.box.winfo_manager() == "grid")
gp.set_collapsed(True); top.update()
title_before = app.root.title()
gp.go_step("send"); top.update()
al = app.al_workspace.al
check("step 4 of the strip opens the Active Learning workspace tab", app.center_tabs.select() == str(app.al_workspace) and al is not None and al.embedded)
check("AL workspace: built inside the Workbench, the Workbench keeps its title", app.root.title() == title_before and al.root is app.root)
for cascade, label in (("Active Learning", "Active Learning Studio"), ("Active Learning", "Active Learning Cascade")):
    app.center_tabs.select(app.viewer_3d); top.update()
    m, j = menu_entry(app, cascade, label)
    if m is not None:
        m.invoke(j); top.update()
    check(f"{cascade} → {label} leads to the same Active Learning tab", m is not None and app.center_tabs.select() == str(app.al_workspace)
          and app.al_workspace.al is al)
m, j = menu_entry(app, "Active Learning", "Active Learning in Its Own Window...")
check("Active Learning menu: the separate Active Learning program is still offered", m is not None)
al.demo_project(); top.update()
check("AL workspace: the example project runs in the tab, the Workbench title stays", len(al.session.pool()) == 24 and app.root.title() == title_before)
app.lang_var.set("tr"); top.update()
check("language: the Workbench switch also turns the Active Learning tab Turkish",
      al.lang == "tr" and app.center_tabs.tab(app.al_workspace, "text") == i18n.t("alw_tab", "tr"))
app.lang_var.set("en"); top.update()
app.center_tabs.select(app.viewer_3d)
app.load_sample_structure(); gp.refresh(); top.update()
check("guide: with a structure loaded the box collapses into one line on the strip",
      gp.collapsed and not gp.box.winfo_manager() and gp.strip.winfo_manager() and not gp.btn_sample_top.winfo_manager())
gp.set_collapsed(False); top.update()
check("guide: it can be opened again and the choice is kept",
      gp.box.winfo_manager() == "grid" and json.loads((app.state_dir / "guide_settings.json").read_text(encoding="utf-8"))["collapsed"] is False)
gp.set_collapsed(True); top.update()
check("guide: the strip's steps are buttons with a tooltip", len(gp.step_btns) == 4 and all(b.winfo_class() == "TButton" for b in gp.step_btns))
top.destroy()

# ---- stage 16: hybrid MDI (child windows over a fixed explorer and 3D view), 3D toolbar --------------------------
top = tk.Toplevel(root)
top.geometry("1300x860+0+0")
app = MaterialsWorkbenchApp(top)
top.update()
app.load_sample_structure(); top.update()
_bar = app.root.nametowidget(app.root.cget("menu"))
names = [_bar.entrycget(i, "label") for i in range(_bar.index("end") + 1) if _bar.type(i) == "cascade"]
check("menus: nine, by subject", names == ["File", "Edit", "Structure", "Calculation", "Analysis", "Active Learning", "Tools", "View", "Help"], names)
for label in ("Cascade", "Tile Horizontally", "Tile Vertically", "Close All"):
    check(f"View > Arrange Windows: {label}", label in labels_of(menu_at(_bar, "View", "Arrange Windows")))
wins = app.child_windows.open_al_cascade(); top.update(); time.sleep(0.1); top.update()
check("Active Learning Cascade: the workspace tab and four views as child windows",
      app.center_tabs.select() == str(app.al_workspace) and [w.title() for w in wins] ==
      ["Pool [Active Learning]", "Models [Active Learning]", "Uncertainty [Active Learning]", "Selection [Active Learning]"])
check("child windows: the explorer and the 3D view stay in the main window", app.tree.winfo_toplevel() is top and app.viewer_3d.winfo_toplevel() is top)
al = app.al_workspace.al
al.demo_project(); top.update()
wins[0].refresh(); top.update()
check("Pool view shows the Active Learning project", "Pool: 24" in wins[0].text.get("1.0", "end"))
area = app.child_windows.area()
geo = [(w.winfo_x(), w.winfo_y()) for w in wins]
check("cascade: each window a step lower and to the right, inside the Workbench", all(geo[i + 1][0] > geo[i][0] and geo[i + 1][1] > geo[i][1] for i in range(3))
      and all(area[0] <= x < area[0] + area[2] and area[1] <= y < area[1] + area[3] for x, y in geo))
import time


def settle(ms=300):
    end = time.time() + ms / 1000
    while time.time() < end:
        top.update(); time.sleep(0.02)


settle()
check("cascade: all windows get the same size, also those opened just now", len({(w.winfo_width(), w.winfo_height()) for w in wins}) == 1)
app.child_windows.tile("vertical"); settle()
box = [(w.winfo_x(), w.winfo_y(), w.winfo_width(), w.winfo_height()) for w in wins]
check("tile vertically: side by side, in two rows when four columns are too narrow, none over another", len({b[0] for b in box}) * len({b[1] for b in box}) == 4
      and not any(a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3] for i, a in enumerate(box) for b in box[:i]), box)
wins[3].go_to_tab(); top.update()
check("a view's 'Go to tab' selects the matching Active Learning tab", al.nb.select() == str(al.tabs[2]))
app.child_windows.close_all(); top.update()
check("Close All closes the child windows", not app.child_windows.windows() and not any(w.winfo_exists() for w in wins))
app.compute_panel.focus_calc = "ft"; app.compute_panel.open_setup_window(); settle()
_sw = next(w for w in top.winfo_children() if w.winfo_class() == "Toplevel" and hasattr(w, "btn_info_settings"))
check("Compute Setup: fine-tuning says where it is done, not that it is missing", _sw.info_reason.cget("text") == i18n.t("cap_ft_in_al")
      and _sw.info_where.cget("text") == i18n.t("ui_where_al") and _sw.btn_info_settings.winfo_manager() == "pack")
al.nb.select(al.tabs[0]); app.center_tabs.select(0); _sw.btn_info_settings.invoke(); settle()
check("Compute Setup: its button opens the fine-tuning step of Active Learning", app.center_tabs.select() == str(app.al_workspace) and al.nb.select() == str(al.tabs[4]))
_sw.destroy(); app.compute_panel.focus_calc = None
app.status_var.set("-"); app.child_windows.cascade()
check("Cascade with nothing to arrange says so", app.status_var.get() == i18n.t("cw_none"))
v = app.child_windows.open_view("log"); top.update()
check("Log view shows the Active Learning log", v.title() == "Log [Active Learning]" and v.text.get("1.0", "end").strip() != "")
app.child_windows.close_all()
# 3D toolbar: wraps at narrow widths, Fit
vw = app.viewer_3d
app.center_tabs.select(vw); top.update()
from ui.viewer.structure_3d_canvas import BOND_FACTOR_RANGE as s3d_range
_bond0 = vw.bond_factor
r1, = vw._rows
_vm = vw._view_menu
_labels = [_vm.entrycget(i, "label") for i in range(_vm.index("end") + 1) if _vm.type(i) != "separator"]
check("3D toolbar: Fit is on the row, what is drawn is in the Show menu", vw._fit_btn.winfo_manager() == "place" and vw._view_mb.winfo_manager() == "place"
      and _labels == ["Axes", "Cell box", "Selected atoms", "Distance (2 atoms)", "Angle (3 atoms)", "View cube", "Name and view angles", "Around the cell", vw._txt("lbl"),
                      "Bond length limit", vw._txt("projection")], _labels)
_vm.invoke(0); top.update()
check("3D toolbar: a tick in the View menu switches a part of the picture", vw.flags["Axes"] is False and not vw._flag_vars["Axes"].get())
vw.toggle_flag("Axes"); top.update()
check("3D toolbar: the tick follows a change made elsewhere", vw.flags["Axes"] is True and vw._flag_vars["Axes"].get())
_sub = vw.nametowidget(_vm.entrycget(_vm.index("Bond length limit"), "menu"))
_sub.invoke(0); top.update()
check("3D toolbar: the bond length limit is chosen in the menu", abs(vw.bond_factor - s3d_range[0]) < 1e-9 and vw._bond_var.get() == f"{s3d_range[0]:.2f}", vw.bond_factor)
vw.set_bond_factor(_bond0)
r1.relayout(240); top.update()
check("3D toolbar: on a narrow view the buttons wrap onto more rows instead of being cut off",
      r1.rows() > 1 and all(w.winfo_x() + w.winfo_reqwidth() <= 240 for w, *_g in r1.items))
r1.relayout(2000); top.update()
check("3D toolbar: on a wide view one row", r1.rows() == 1)
vw.zoom = 2.7; vw.fit_view()
check("3D toolbar: Fit brings the whole structure back (zoom 1)", vw.zoom == 1.0)
vw.canvas.configure(width=300); top.update(); vw.redraw()
hint = vw.canvas.find_withtag("hint")
check("3D view: the hint line wraps inside the view", hint and vw.canvas.bbox(hint[0])[2] <= max(140, vw.canvas.winfo_width() - 150) + 20)

# ---- stage 20: the 3D view looks three-dimensional and stays fluid ---------------------------------------------------
import numpy as np
from ase import Atoms
from ui.viewer import structure_3d_canvas as s3d
vw.canvas.configure(width=900, height=600); top.update()
a_, c_ = 3.785, 9.514
anat = Atoms([s for s, *_r in vw.coords], positions=[(x, y, z) for _s, x, y, z in vw.coords], cell=[a_, a_, c_], pbc=True)
vw.set_atoms(anat, name="anatase"); top.update()
imgs = [i for i in vw.canvas.find_all() if vw.canvas.type(i) == "image"]
check("3D: every atom is a shaded ball picture (not a flat disc)", s3d.HAS_PIL and len(imgs) == len(vw.disp_pos))
check("3D: atoms on the cell faces, edges and corners are shown on every side (whole-looking cell)",
      len(vw.disp_pos) > 12 and vw.disp_origin[:12] == list(range(12))
      and sum(1 for o, g in zip(vw.disp_origin, vw.disp_ghost) if o == 0 and not g) == 8)
check("3D: a small cell opens as 'cell only' (stage 39): no image atoms, no half bonds",
      vw.cell_mode() == "cell" and not vw.stubs and not any(vw.disp_ghost) and len(vw.bonds) > 10)
vw.cycle_cell_mode(); top.update()
check("3D: Ti–O bonds found; bonds leaving the cell end on faded image atoms, no half bonds (cell button: image atoms)",
      len(vw.bonds) > 20 and not vw.stubs and any(vw.disp_ghost) and vw.neighbours == "images"
      and all({vw.disp_symbols[i], vw.disp_symbols[j]} == {"Ti", "O"} for i, j in vw.bonds)
      and all(i < len(vw.disp_pos) and j < len(vw.disp_pos) for i, j in vw.bonds)
      and not any(vw.disp_ghost[i] and vw.disp_ghost[j] for i, j in vw.bonds))
# a bond across the cell face is found with the periodic images (wrapped coordinates), not the file coordinates
across = Atoms("TiO", positions=[(0.2, 2.5, 2.5), (3.4, 2.5, 2.5)], cell=[5.0, 5.0, 5.0], pbc=True)
vw.set_atoms(across, name="across"); top.update()
check("3D: Ti–O 1.8 Å across the cell face is bonded (3.2 Å apart in the file), and to an atom, not a stub",
      len(vw.bonds) >= 1 and not vw.stubs and min(np.linalg.norm(vw.disp_pos[i] - vw.disp_pos[j]) for i, j in vw.bonds) < 1.85)
vw.set_neighbours("stubs"); top.update()
check("3D: 'half bonds' mode draws the same bond as a half bond", len(vw.stubs) >= 1 and not any(vw.disp_ghost))
vw.set_neighbours("hide"); top.update()
check("3D: 'hidden' mode draws neither image atoms nor half bonds", not vw.stubs and not any(vw.disp_ghost))
vw.set_neighbours("images"); vw.set_atoms(anat, name="anatase"); top.update()
n_def = len(vw.bonds); vw.set_bond_factor(1.05); n_lo = len(vw.bonds); vw.set_bond_factor(1.35); n_hi = len(vw.bonds)
vw.set_bond_factor(1.20); top.update()
check("3D: the bond factor setting changes which pairs are bonded (1.05 ≤ 1.20 ≤ 1.35)", n_lo <= n_def <= n_hi and vw.bond_factor == 1.20)
vw.set_labels("element"); top.update()
lab = [vw.canvas.itemcget(i, "text") for i in vw.canvas.find_all() if vw.canvas.type(i) == "text"]
check("3D: element labels on the atoms", lab.count("Ti") >= 4)
vw.set_labels("index"); top.update()
lab = [vw.canvas.itemcget(i, "text") for i in vw.canvas.find_all() if vw.canvas.type(i) == "text"]
check("3D: element + number labels", "Ti1" in lab or any(t_.startswith("Ti") and t_[2:].isdigit() for t_ in lab))
vw.set_labels("off"); top.update()
for proj in ("perspective", "orthographic"):
    vw.set_projection(proj); vw.fit_view(); top.update()
    W_, H_ = vw.canvas.winfo_width(), vw.canvas.winfo_height()
    sph = [it for it in vw._build_scene(W_, H_)[0] if it[0] == "sphere"]
    check(f"3D: after Fit ({proj}) no ball touches the edge of the view",
          sph and all(it[1] - it[3] >= 0 and it[1] + it[3] <= W_ and it[2] - it[3] >= 46 and it[2] + it[3] <= H_ for it in sph))
ti = [i for i, s in enumerate(vw.disp_symbols) if s == "Ti"][0]
nb = sorted((np.linalg.norm(vw.disp_pos[j] - vw.disp_pos[ti]), j) for j in range(len(vw.disp_pos)) if vw.disp_symbols[j] == "O")[:2]
vw.selected_indices = []
front = vw._atom_hits[-1]
check("3D: a click on the nearest atom selects it", vw.click(front[0], front[1]) == f"atom:{front[3]}" and vw.selected_indices == [front[3]])
vw.selected_indices = []
for idx in (nb[0][1], ti, nb[1][1]):
    vw.toggle_select(idx)
m = vw.measurement()
check("3D: clicking two atoms gives their distance, a third the angle at the middle one",
      vw.selected_indices == [nb[0][1], ti, nb[1][1]] and abs(m["distance"] - nb[0][0]) < 1e-9 and 70 < m["angle"] < 180
      and any("d = " in (vw.canvas.itemcget(i, "text") or "") for i in vw.canvas.find_all() if vw.canvas.type(i) == "text"))
fx, fy = vw._atom_hits[0][:2]
vw._on_double(type("E", (), {"x": 2, "y": vw.canvas.winfo_height() - 2})()); top.update()
check("3D: a double click on empty space clears the selection", vw.selected_indices == [])
face = [f for f in vw._cube_faces if f[1] == "+Z"]
if face:
    cxp = sum(p[0] for p in face[0][0]) / 4; cyp = sum(p[1] for p in face[0][0]) / 4
    vw.click(cxp, cyp)
check("3D: a click on a view cube face looks along that axis", face and (vw.yaw_deg, vw.pitch_deg) == s3d.VIEWCUBE_FACES["+Z"])
vw.set_view(240, 22)
vw._on_press(type("E", (), {"x": 100, "y": 100})(), "pan")
vw._on_mouse_drag(type("E", (), {"x": 140, "y": 120})()); top.update()
check("3D: Shift+drag / right-drag pans", vw.pan == [40.0, 20.0])
vw.zoom = 2.0; vw.fit_view()
check("3D: Fit centres and resets the zoom", vw.zoom == 1.0 and vw.pan == [0.0, 0.0])
xs = [h[0] for h in vw._atom_hits]; ys = [h[1] for h in vw._atom_hits]
W, H = vw.canvas.winfo_width(), vw.canvas.winfo_height()
check("3D: the structure fills most of the view after Fit", (max(ys) - min(ys)) > 0.55 * H or (max(xs) - min(xs)) > 0.55 * W)
n1 = vw.disp_ghost.count(False)
vw.set_repeat(2, 2, 1); top.update()
check("3D: supercell repeat 2×2×1 for display (the structure itself is unchanged)", vw.disp_ghost.count(False) > 2.5 * n1 and len(vw.coords) == 12
      and vw._rep_vars[0].get() == "2")
vw.set_repeat(1, 1, 1)
mol = Atoms("OH2", positions=[(0, 0, 0), (0.76, 0.59, 0), (-0.76, 0.59, 0)])
vw.set_atoms(mol, name="water"); top.update()
check("3D: a molecule without a cell: no images, no repeat, O–H bonds only", len(vw.disp_pos) == 3 and len(vw.bonds) == 2 and not vw.stubs)
png = Path(tempfile.mkdtemp()) / "view.png"
vw.set_atoms(anat, name="anatase"); top.update()
vw.export_png(str(png), scale=3)
from PIL import Image as _Im
with _Im.open(png) as _im:
    check("3D: Save PNG writes a picture three times the view size (300 dpi)", _im.size == (3 * max(W, 400), 3 * max(H, 300))
          and abs(_im.info.get("dpi", (0, 0))[0] - 300) < 1)
big = anat.repeat((7, 6, 1))           # 504 atoms, the size of the MIL-125 cell
vw.set_atoms(big, name="504 atoms"); top.update()
times = []
for k in range(6):
    vw.yaw_deg += 9; vw.redraw(); top.update(); times.append(vw.last_redraw_s)
med = sorted(times)[3]
check(f"3D: a ~500-atom cell stays fluid (redraw {med * 1000:.0f} ms, limit 250 ms)", med < 0.25)
theme.set_mode("dark"); app.set_theme("dark"); top.update()
check("3D: the background follows the dark theme", vw.canvas.cget("bg").lower() == theme.DARK["surface"].lower())
app.set_theme("light"); top.update()
top.destroy()

# ---- stage 21: editing the structure in the 3D view ------------------------------------------------------------------
top = tk.Toplevel(root)
app = MaterialsWorkbenchApp(top)
top.update()
app.load_sample_structure(); top.update()
vw = app.viewer_3d
orig_path = Path(app.structures[app.active_structure_id]["path"])
orig_text = orig_path.read_text(encoding="utf-8")
check("editor: the edit bar is hidden until Edit Atoms, Undo / Redo / Save start disabled",
      not vw.edit_bar.winfo_manager() and str(vw.edit_buttons["undo"].cget("state")) == "disabled"
      and str(vw.edit_buttons["save"].cget("state")) == "disabled")
vw.toggle_edit_mode(True); top.update()
check("editor: Edit Atoms shows the bar with element, delete, change, add atom, add water, save; undo and redo are on the top bar",
      vw.edit_bar.winfo_manager() == "pack" and set(vw.edit_buttons) == {"delete", "change", "add", "water", "undo", "redo", "save"})
vw.selected_indices = []
check("editor: nothing selected -> nothing happens, a hint says to select", not vw.edit_delete() and "Select" in vw.edit_status.get())
vw.selected_indices = [4]
vw.canvas.event_generate("<Delete>"); top.update()
if len(vw.atoms) == 12:          # no keyboard focus under a bare X server: call the same handler
    vw.edit_delete()
check("editor: Del removes the selected atom (shown at once)", len(vw.atoms) == 11 and len(vw.coords) == 11)
vw.selected_indices = [0]; vw.edit_elem.set("zr")
vw.edit_change(); top.update()
check("editor: change element (typed in lower case)", vw.atoms[0].symbol == "Zr" and vw.edit_elem.get() == "Zr")
vw.selected_indices = [1]; vw.edit_elem.set("H"); vw.edit_add(); top.update()
check("editor: add an atom next to the selected one; the new atom is selected", len(vw.atoms) == 12 and vw.atoms[11].symbol == "H"
      and vw.selected_indices == [11])
vw.selected_indices = [2]; vw.edit_water(); top.update()
check("editor: add a water molecule", len(vw.atoms) == 15 and vw.atoms.get_chemical_symbols()[-3:] == ["O", "H", "H"])
vw.selected_indices = [0, 1]; vw.edit_elem.set("O"); vw.edit_add(); top.update()
check("editor: an atom between two atoms is too close: a warning is shown", "⚠" in vw.edit_status.get() and vw.last_edit_warning)
vw.edit_undo(); top.update()
check("editor: undo", len(vw.atoms) == 15 and str(vw.edit_buttons["redo"].cget("state")) == "normal")
vw.edit_redo(); vw.edit_undo(); top.update()
check("editor: the original file is untouched while editing", orig_path.read_text(encoding="utf-8") == orig_text)
n_struct = len(app.structures)
newp = vw.edit_save(); top.update()
check("editor: Save as New Structure writes <name>_edit1.cif in the project and loads it as the active structure",
      newp is not None and Path(newp).name.endswith("_edit1.cif") and Path(newp).parent == orig_path.parent
      and len(app.structures) == n_struct + 1 and app.active_structure_id == Path(newp).stem
      and app.structures[app.active_structure_id]["atoms"] == 15 and orig_path.read_text(encoding="utf-8") == orig_text)
check("editor: after saving there is nothing left to undo", vw.editor is None and str(vw.edit_buttons["save"].cget("state")) == "disabled"
      and "edit1" in vw.edit_status.get())
vw.toggle_edit_mode(False)
check("editor: Edit Atoms again hides the bar", not vw.edit_bar.winfo_manager())
top.destroy()

# ---- stage 17: inspector empty state, green Run / red Stop, Compute Setup cards --------------------------------------
top = tk.Toplevel(root)
app = MaterialsWorkbenchApp(top)
top.update()
rp = app.right_panel
check("inspector: with nothing selected a card replaces the empty text box",
      rp.empty_card is not None and rp.empty_card.winfo_manager() == "grid" and not rp.inspector_text.frame.winfo_manager()
      and "Nothing selected." in texts(rp.empty_card))
check("inspector: three steps, the first two are links (load, Compute Setup), the third says to press Run",
      len(rp.empty_steps) == 3 and rp.empty_steps[0]._step_callback is not None and rp.empty_steps[1]._step_callback is not None
      and rp.empty_steps[2]._step_callback is None and "Run" in rp.empty_steps[2].cget("text"))
opened = []
app.compute_panel.open_setup_window = lambda *a, **k: opened.append(1)
rp.empty_steps[1]._step_callback(); top.update()
check("inspector: step 2 opens Compute Setup", opened == [1])
app.load_sample_structure(); top.update()
sid = next(iter(app.structures))
app.selected_kind, app.selected_id = "Structure", sid
app._refresh_inspector_panel(); top.update()
check("inspector: a selected structure brings the text box back", rp.inspector_text.frame.winfo_manager() == "grid"
      and not rp.empty_card.winfo_manager() and "Formula" in rp.inspector_text.get("1.0", "end"))
st = ttk.Style(top)
check("Run, Stop and undo are icons of one height; Stop is pale while nothing runs", [icon_of(b) for b in (app.btn_run_top, app.btn_stop_top)] == ["play", "stop"]
      and len({b.winfo_height() for b in (app.btn_run_top, app.btn_stop_top, app.btn_queue_top, app.btn_save)}) == 1 and str(app.btn_stop_top.cget("state")) == "disabled")
del app.compute_panel.open_setup_window
sw = app.compute_panel.open_setup_window(); top.update()
check("Compute Setup: the 'Training data · level' column is wide enough to read", int(sw.tree.column("data", "width")) >= 170)
cbs = [w for w in sw.d3_cb.master.grid_slaves() if w.winfo_class() == "TCombobox"]
check("Compute Setup: Device, Precision and D3 dispersion on one row", len(cbs) == 3 and len({int(w.grid_info()["row"]) for w in cbs}) == 1)
from ui.workbench.ui_kit import card, C
o, b = card(sw, "x")
check("cards: flat, one thin line around them", int(b.master.cget("highlightthickness")) == 1 and b.master.cget("highlightbackground").lower() == C["line"].lower() and b.master.master is o)
o.destroy()


def colours_of(w):                          # every badge and text of the open window, the rows of its table, the chosen row
    out = [str(w.cget(o)).lower().replace("#000000", theme.LIGHT["ink"].lower()) for o in ("bg", "fg") if w.winfo_class() == "Label"]
    if w.winfo_class() == "Treeview":
        out += [str(w.tag_configure("asl", "foreground")).lower(), str(ttk.Style(w).lookup("Kit.Treeview", "background", ("selected",))).lower()]
    return out + [x for c in w.winfo_children() if c.winfo_class() != "Toplevel" for x in colours_of(c)]   # not an explanation that opened under the pointer


from ui.workbench import ui_kit as _uk
before = colours_of(sw)
app.set_theme("dark"); top.update()
dark = set(colours_of(sw))
check("Compute Setup open while the theme changes: badges, the rows of the models and the chosen row follow",
      not dark & {v.lower() for v in _uk._LIGHT_STATUS.values()} and _uk._DARK_STATUS["warn_fg"].lower() in dark and theme.DARK["sel"].lower() in dark
      and theme.LIGHT["sel"].lower() not in dark, dark & {v.lower() for v in _uk._LIGHT_STATUS.values()})
app.set_theme("light"); top.update()
check("... and back in the light theme it looks as before", colours_of(sw) == before, [x for x in zip(before, colours_of(sw)) if x[0] != x[1]][:5])
sw.destroy()

# ---- stage 18: Ask AI and Interpret Result ---------------------------------------------------------------------------
import json, urllib.request
from services.ai import assistant
from ui.inspector import ai_dialogs
net = []
_real_urlopen = urllib.request.urlopen
urllib.request.urlopen = lambda *a, **k: net.append(a) or (_ for _ in ()).throw(OSError("network blocked in test"))
rp.refresh_ai_status(); top.update()
check("AI tab: off by default, says so, and offers AI Settings", "off" in rp.ai_status_lbl.cget("text").lower()
      and "AI Settings..." in texts(rp.tab_ai))
rp.ai_input.insert("1.0", "hello")
check("AI tab: with the AI off, Send opens nothing and sends nothing", rp.send_message() is None and net == []
      and "The AI is off" in rp.ai_chat.get("1.0", "end"))
sw_ai = rp.open_ai_settings(); top.update()
check("AI Settings: Off is selected, the key field is masked", sw_ai.provider.get() == "off" and sw_ai.key_entry.cget("show") == "•")
sw_ai.provider.set("local"); sw_ai.local_url.set("https://ai.example.edu/v1"); sw_ai._sync(); top.update()
check("AI Settings: an address that is not on this computer is flagged", sw_ai.remote_warn.winfo_manager() == "grid")
sw_ai.provider.set("claude"); sw_ai.claude_key.set("sk-ant-api03-GUIKEY0987654321"); sw_ai._sync()
sw_ai.save(); top.update()
check("AI Settings: saving stores the choice and updates the tab", assistant.load_settings()["provider"] == "claude"
      and "Claude" in rp.ai_status_lbl.cget("text"))


class _Resp:
    def __init__(self, obj): self.b = json.dumps(obj).encode("utf-8")
    def read(self): return self.b
    def __enter__(self): return self
    def __exit__(self, *a): return False


fake_calls = []
fake = lambda r, timeout=None: fake_calls.append(json.loads(r.data.decode("utf-8"))) or _Resp(
    {"content": [{"type": "text", "text": "B0 looks reasonable."}], "stop_reason": "end_turn"})
dlg = rp.ask_ai("Is B0 = 180 GPa plausible?", context="", opener=fake); top.update()
check("Ask AI: a window shows exactly what will be sent, the key hidden, and nothing is sent yet",
      isinstance(dlg, ai_dialogs.SendPreview) and "Is B0 = 180 GPa plausible?" in dlg.preview()
      and "GUIKEY" not in dlg.preview() and "x-api-key: ***" in dlg.preview() and fake_calls == [] and net == [])
dlg.destroy(); top.update(); settle(300)
check("Ask AI: closing the window sends nothing", fake_calls == [] and net == [])
dlg = rp.ask_ai("Is B0 = 180 GPa plausible?", context="", opener=fake); top.update()
body = json.loads(dlg.preview().split("\n\n", 1)[1])
dlg.send(); settle(600); top.update()
check("Ask AI: Send sends the shown body once and the answer appears in the chat",
      len(fake_calls) == 1 and fake_calls[0] == body and "B0 looks reasonable." in rp.ai_chat.get("1.0", "end") and not rp.ai_busy)
assistant.save_settings({"provider": "off"})
iw_note = app.interpret_selected_result(); top.update()
iw = app.interpret_window
check("Interpret Result: offline checks open in their own window with the AI off, without an AI button",
      iw.winfo_exists() and iw.lines and iw.btn_ask is None and "nothing is sent" in " ".join(texts(iw)) and net == [])
iw.destroy()
assistant.save_settings({"provider": "claude"})
app.interpret_selected_result(); top.update()
check("Interpret Result: with an AI set up, 'Ask the AI too...' is offered", app.interpret_window.btn_ask is not None)
app.interpret_window.destroy()
assistant.save_settings({"provider": "off"})
urllib.request.urlopen = _real_urlopen

# ---- stage 23: nothing is cut off at a small window size; dark theme reaches every window --------------------------
sys.path.insert(0, str(ROOT / "tests"))
from ui_audit import audit, light_patches
from ui.widgets import FlowFrame, ScrollFrame, ThemedMenuBar

theme.set_mode("light"); app.set_theme("light")
top.geometry("1024x600+0+0"); settle(600)
if not app.structures:
    app.load_sample_structure(); settle()
bad23 = {}
for tab in app.center_tabs.tabs():
    app.center_tabs.select(tab); settle(400)
    probs = audit(top)
    if probs:
        bad23[app.center_tabs.tab(tab, "text")] = probs
for tab in app.right_panel.nb.tabs():
    app.right_panel.nb.select(tab); settle()
    probs = audit(top)
    if probs:
        bad23[app.right_panel.nb.tab(tab, "text")] = probs
check("1024x600: no widget of the Workbench, its centre tabs or its right-hand tabs is cut off", not bad23, str(bad23)[:400])
app.center_tabs.select(app.al_workspace); settle(400)
al = app.al_workspace.al
if al is not None:
    reach = []
    for t2 in list(al.tabs) + [al.mc_tab]:
        al.nb.select(t2); settle(250)
        kids = [w for w in t2.body.winfo_children() if w.winfo_manager()]
        last = max(kids, key=lambda w: w.winfo_y() + w.winfo_height()) if kids else None
        if last is not None:
            t2.see(last); settle(150)
            top_y = t2.canvas.canvasy(0)
            inside = last.winfo_y() + 2 >= top_y and last.winfo_y() + min(last.winfo_height(), 20) <= top_y + t2.canvas.winfo_height() + 2
            reach.append((al.nb.tab(t2, "text"), isinstance(t2, ScrollFrame) and inside,
                          last.winfo_y(), last.winfo_height(), int(top_y), t2.canvas.winfo_height()))
    check("Active Learning: every tab scrolls, and the last row of each tab can be brought into view",
          reach and all(r[1] for r in reach), str(reach))
    al._show_busy(True); settle(200)
    check("Active Learning: the progress bar is in the window at 1024x600 while something runs, and gone after it", al.prog.winfo_ismapped() and str(al.cancel_btn.cget("state")) == "normal")
    al._show_busy(False); settle(100)
    check("Active Learning: nothing runs, no bar and no Cancel", not al.prog.winfo_ismapped() and str(al.cancel_btn.cget("state")) == "disabled")
    # stage 23b: fine-tune actions grouped, steps that are not reached yet look locked, long paths shortened
    check("Fine-tune: 'Run fine-tuning' is a main button; the four outputs sit in a two-column group",
          str(al.b_tune.cget("style")) == "Run.TButton"
          and {(int(b.grid_info()["row"]), int(b.grid_info()["column"])) for b in (al.b_fin, al.b_rep, al.b_paper, al.b_wb)}
          == {(0, 0), (0, 1), (1, 0), (1, 1)} and all(b.master is al.out_box for b in (al.b_fin, al.b_rep, al.b_paper, al.b_wb)))
    al._mark(-1); top.update()
    pics = lambda: [str(al.nb.tab(x, "image") or "") for x in al.tabs[:5]]
    check("AL steps: with no project open no tab carries a mark, and the sentence stands once", not any(pics()) and al.state_lbl.cget("text") == ""
          and al.now_lbl.cget("text") == al.T("nofiles") and al.now_box.cget("text") == al.T("now"))
    al._mark(2); top.update()
    p = pics()
    check("AL steps: a tick on the tabs that are done, an arrow on the present one, none on the later ones; the box names the step",
          p[0] and p[0] == p[1] and p[2] and p[2] != p[0] and not p[3] and not p[4]
          and al.T("steps")[2] in al.now_box.cget("text") and "3" in al.now_box.cget("text"), str(p))
    al._mark(6); top.update()
    check("AL steps: at the report every tab but the last is ticked", pics()[:4] == [p[0]] * 4 and pics()[4] == p[2], str(pics()))
    al.nb.select(al.tabs[0]); settle(150)
    check("AL pool: both ways of adding structures stand on one row", abs(al.b_add.winfo_y() - al.b_var.winfo_y()) < 4 and al.b_var.winfo_ismapped(),
          f"{al.b_add.winfo_y()} {al.b_var.winfo_y()}")
    al._refresh()
    from ui.widgets import PathEntry, shorten_middle
    import tkinter.font as tkfont
    long_p = r"C:\Users\Serdar\AppData\Local\Programs\BIOVIA\MaterialsStudio2017\etc\CASTEP\bin\RunCASTEP.bat"
    short = shorten_middle(long_p, tkfont.nametofont("TkTextFont"), 200)
    check("Path fields: a long path is cut in the middle, keeping the drive and the file name",
          short.startswith("C:\\") and short.endswith("RunCASTEP.bat") and "…" in short
          and tkfont.nametofont("TkTextFont").measure(short) <= 200)
    pv = tk.StringVar(value=long_p)
    pe = PathEntry(top, textvariable=pv, width=20); pe.place(x=0, y=0, width=220); top.update(); settle(100)
    shown = pe.get()
    pe.focus_force(); pe._edit(); top.update()
    full_on_edit = pe.get() == long_p
    pe._done(); top.update()
    check("Path fields: shortened while not edited, whole while edited, the value itself never cut",
          "…" in shown and full_on_edit and pv.get() == long_p)
    pe.destroy()
app.center_tabs.select(app.center_tabs.tabs()[0]); settle()

# a row of buttons lays itself out again when a button's text gets longer (language switch)
ff = FlowFrame(top); ff.place(x=0, y=0, width=300)
b1 = ff.add(ttk.Button(ff, text="A")); b2 = ff.add(ttk.Button(ff, text="B")); settle(200)
b1.configure(text="A much longer label"); settle(300)
check("FlowFrame: a button that gets a longer text does not overlap the next one",
      b2.winfo_x() >= b1.winfo_x() + b1.winfo_reqwidth() or b2.winfo_y() > b1.winfo_y())
ff.destroy()

check("Explorer: its title is the project name, no leading slash",
      not app.proj_name_var.get().startswith(("/", "\\")) and app.proj_entry.winfo_class() == "TLabel")
check("3D toolbar: PNG and PostScript are one picture menu", app.viewer_3d._save_menu.index("end") == 1)

# Help in the dark theme: dark pages, Next with an empty search box goes to the next section, version from core
from core import version as _ver
app.set_theme("dark"); settle()
app.open_help_window(); settle(400)
hw = app._popup_windows.get("help"); ctl = hw._help_ctl
st = ctl._texts["guide"]
check("Help: the pages follow the dark theme", st.cget("bg").lower() == theme.DARK["surface"].lower() and not light_patches(hw),
      str(light_patches(hw))[:300])
check("Help: the manual's title shows the running version", f"(v{_ver.__version__})" in st.get("1.0", "4.0"))
ctl.q.set(""); before = st.index("@0,0"); ctl.btn_next.invoke(); settle(200)
first = st.index("@0,0"); ctl.btn_next.invoke(); settle(200)
check("Help: Next with an empty search box jumps from section to section",
      first != before or st.index("@0,0") != first, f"{before} {first} {st.index('@0,0')}")
ctl.q.set("model"); settle(); i0 = ctl._hit_i; ctl.btn_next.invoke(); settle()
check("Help: Next moves to the next match", ctl._hit_i == (i0 + 1) % max(1, len(ctl._hits)) and len(ctl._hits) > 1)
hw.destroy(); app._popup_windows.pop("help", None)

# a child window built with Tk's light defaults follows the dark theme by itself
tw = tk.Toplevel(top); tk.Text(tw, height=3).pack(); tk.Frame(tw, height=20).pack(fill="x"); settle(500)
check("Dark theme: a new child window gets dark backgrounds without its own code", not light_patches(tw), str(light_patches(tw)))
tw.destroy()

# the dark menu bar used on Windows (forced here): same menus, translated with the window
os.environ["MLIP_THEMED_MENUBAR"] = "1"
app._sync_menubar(); settle()
mb = app._themed_menubar
check("Dark theme: a themed menu bar shows the same menus and replaces the native one",
      isinstance(mb, ThemedMenuBar) and mb.winfo_ismapped() and top.cget("menu") == ""
      and [l.cget("text") for l, _m in mb.items] == [app._menubar.entrycget(i, "label") for i in range(app._menubar.index("end") + 1)
                                                         if app._menubar.type(i) == "cascade"])
app.set_theme("light"); settle()
check("Light theme: the native menu bar comes back", top.cget("menu") != "" and not mb.winfo_ismapped())
os.environ.pop("MLIP_THEMED_MENUBAR", None)

top.destroy()
root.destroy()
bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
