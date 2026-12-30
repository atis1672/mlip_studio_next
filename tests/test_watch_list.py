"""Serdar's watch list: the areas that every interface change is checked against, in the light and the dark theme.

1. Theme consistency: the Workbench, the Active Learning tabs and the KMC window (its output box included) have no
   patches left in the other theme's colours and no text that is hard to read on its background.
2. 3D bonds: no bonds cut at the cell edge (they end on faded image atoms), image atoms are drawn, and Fit keeps every
   ball inside the view.
3. Clipping: the project name in the top strip, the 3D toolbar, Compute Setup and the path fields (CASTEP start file,
   pseudopotential folder, own model file) are not cut off.

Needs Tk and a display (CI: xvfb-run); skipped, and says so, without one. tests/local_check.py runs it.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import os, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
os.environ["MLIP_STUDIO_ROOT"] = tempfile.mkdtemp()
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
os.environ["HOME"] = tempfile.mkdtemp()

results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


try:
    import tkinter as tk
    import tkinter.font as tkfont
    root = tk.Tk()
    root.withdraw()
except Exception as exc:
    print(f"SKIP no display ({exc})")
    sys.exit(0)

from services.i18n import i18n
from ui import theme
from ui.workbench.workbench_window import MaterialsWorkbenchApp
from ui_audit import audit, light_patches, dark_patches, dark_texts, low_contrast

i18n.set_language("en", persist=False)
LONG_PATH = r"C:\Users\Serdar\AppData\Local\Programs\BIOVIA\MaterialsStudio2017\etc\CASTEP\bin\RunCASTEP.bat"


def settle(ms=300):
    end = time.time() + ms / 1000
    while time.time() < end:
        root.update()
        time.sleep(0.02)


def colour_problems(win, mode):
    if mode == "dark":
        return light_patches(win) + dark_texts(win) + low_contrast(win)
    return dark_patches(win) + low_contrast(win)


def path_field_ok(entry):
    """A path field shows a text that fits its width, keeps the start and the file name, and holds the whole path."""
    entry.update_idletasks()
    shown = entry.get()
    font = tkfont.nametofont(str(entry.cget("font")) or "TkTextFont")
    fits = font.measure(shown) <= entry.winfo_width()
    return fits and shown.startswith("C:\\") and shown.endswith("RunCASTEP.bat") and str(entry.cget("textvariable")) != ""


theme.set_mode("light")
top = tk.Toplevel(root)
top.geometry("1024x640+0+0")
app = MaterialsWorkbenchApp(top)
settle(600)
top.geometry("1024x640+0+0")
app.load_sample_structure()
settle(500)

for mode in ("light", "dark"):
    app.set_theme(mode)
    settle(500)
    M = f"[{mode}]"

    # ---- 1. theme consistency ----------------------------------------------------------------------------------
    app.center_tabs.select(app.center_tabs.tabs()[0]); settle(300)
    p = colour_problems(top, mode)
    check(f"{M} theme: the Workbench has no off-theme patches and no hard-to-read text", not p, str(p[:6]))
    app.center_tabs.select(app.al_workspace); settle(600)
    al = app.al_workspace.al
    bad, cut = {}, {}
    if al is not None:
        if al.session is None or not al.session.pool():
            al.demo_project(); settle(800)
        for t2 in list(al.tabs) + [al.mc_tab]:
            al.nb.select(t2); settle(250)
            pr = colour_problems(top, mode)
            if pr:
                bad[al.nb.tab(t2, "text")] = pr[:3]
            cutp = audit(top)
            if cutp:
                cut[al.nb.tab(t2, "text")] = cutp[:3]
    check(f"{M} theme: every Active Learning tab follows the theme", al is not None and not bad, str(bad)[:400])
    check(f"{M} clipping: no button or text in the Active Learning tabs is cut off (DFT path row and buttons included)",
          al is not None and not cut, str(cut)[:400])
    app.center_tabs.select(app.center_tabs.tabs()[0]); settle(300)
    before = set(root.winfo_children()) | set(top.winfo_children())
    app.open_kmc(); settle(500)
    kmc = [w for w in set(root.winfo_children()) | set(top.winfo_children()) if isinstance(w, tk.Toplevel) and w not in before]
    if kmc:
        kw = kmc[-1]
        stack, boxes = list(kw.winfo_children()), []
        while stack:
            w = stack.pop(); stack.extend(w.winfo_children())
            if isinstance(w, tk.Text):
                boxes.append(w)
        pr = colour_problems(kw, mode)
        check(f"{M} theme: the KMC window and its output box follow the theme, text readable",
              boxes and not pr, str(pr[:6]) or "no output box")
        check(f"{M} clipping: nothing in the KMC window is cut off", not audit(kw), str(audit(kw)[:4]))
        kw.destroy()
    else:
        check(f"{M} theme: the KMC window opens", False)

    # ---- 2. 3D bonds and Fit ------------------------------------------------------------------------------------
    vw = app.viewer_3d
    vw.set_neighbours("images"); vw.fit_view(); settle(300)
    cut = vw.stubs
    check(f"{M} 3D: no bonds cut at the cell edge; they end on faded image atoms",
          not cut and any(vw.disp_ghost) and len(vw.bonds) > 0, f"stubs={len(cut)} ghosts={sum(vw.disp_ghost)}")
    check(f"{M} 3D: a bond never joins two image atoms", not any(vw.disp_ghost[i] and vw.disp_ghost[j] for i, j in vw.bonds))
    W_, H_ = vw.canvas.winfo_width(), vw.canvas.winfo_height()
    sph = [it for it in vw._build_scene(W_, H_)[0] if it[0] == "sphere"]
    check(f"{M} 3D: after Fit every ball is inside the view ({W_}x{H_})",
          sph and all(it[1] - it[3] >= 0 and it[1] + it[3] <= W_ and it[2] - it[3] >= 0 and it[2] + it[3] <= H_ for it in sph))
    check(f"{M} 3D: the view background follows the theme",
          vw.canvas.cget("bg").lower() == (theme.DARK if mode == "dark" else theme.LIGHT)["surface"].lower())

    # ---- 3. clipping ---------------------------------------------------------------------------------------------
    pe = app.proj_entry
    check(f"{M} clipping: the project name in the top strip is shown whole, without a leading slash",
          pe.winfo_width() >= pe.winfo_reqwidth() - 1 and not str(pe.cget("text") or app.proj_name_var.get()).startswith(("/", "\\")),
          f"{pe.winfo_width()} < {pe.winfo_reqwidth()}")
    old_name = app.proj_name_var.get()
    app.proj_name_var.set("MIL125_Ti_updt_OPT_cif_hydrated_long_name"); settle(300)
    check(f"{M} clipping: a long project name still fits its box", "…" in pe.cget("text") and tkfont.Font(root=pe, font=pe.cget("font")).measure(pe.cget("text")) + 20 < pe.winfo_width(),
          f"{pe.cget('text')} in {pe.winfo_width()}")
    app.proj_name_var.set(old_name); settle(100)
    p = audit(vw)
    check(f"{M} clipping: the 3D toolbar and view are not cut off at 1024x640", not p, str(p[:4]))
    sw = app.compute_panel.open_setup_window(); settle(500)
    sw = sw if isinstance(sw, tk.Toplevel) else app.compute_panel.setup_window
    if sw is not None:
        sw.geometry("1024x600+0+0"); settle(400)
        p = audit(sw) + colour_problems(sw, mode)
        check(f"{M} clipping: Compute Setup is not cut off and follows the theme", not p, str(p[:4]))
        sw.destroy()
    cw = app.compute_panel.open_catalog(); settle(400)
    if cw is not None:
        cw.cpath.set(LONG_PATH); settle(200)
        from ui.widgets import PathEntry
        stack, pes = list(cw.winfo_children()), []
        while stack:
            w = stack.pop(); stack.extend(w.winfo_children())
            if isinstance(w, PathEntry):
                pes.append(w)
        check(f"{M} clipping: the own-model path field in the catalogue shows a fitting, shortened path",
              pes and all(path_field_ok(e) for e in pes), str([e.get() for e in pes]))
        cw.destroy()
    if al is not None:
        app.center_tabs.select(app.al_workspace); settle(400)
        al.dft_script.set(LONG_PATH); al.qe_ppdir.set(LONG_PATH); settle(200)
        al.nb.select(al.tabs[3] if len(al.tabs) > 3 else al.tabs[-1]); settle(300)
        from ui.widgets import PathEntry
        stack, pes = list(app.al_workspace.winfo_children()), []
        while stack:
            w = stack.pop(); stack.extend(w.winfo_children())
            if isinstance(w, PathEntry) and w.winfo_ismapped():
                pes.append(w)
        check(f"{M} clipping: the DFT path fields (CASTEP start file, pseudopotentials) show a fitting, shortened path",
              len(pes) >= 1 and all(path_field_ok(e) for e in pes), str([(e.get(), e.winfo_width()) for e in pes]))
        al.dft_script.set(""); al.qe_ppdir.set("")
        app.center_tabs.select(app.center_tabs.tabs()[0]); settle(300)

app.set_theme("light")
top.destroy()
root.destroy()
bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
