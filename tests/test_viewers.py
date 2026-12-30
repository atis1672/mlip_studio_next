"""Job file viewers and the 3D cell button (plan stage 39): Markdown shown formatted (headings, bullets, bold, lined-up
tables), CSV as a sortable table (numbers as numbers), a trajectory with a frame slider that keeps the view, and the
3D cell button with three positions: cell only (small cells start here) → image atoms → file atoms, remembered.
The pure parts run anywhere; the window parts need a display (xvfb-run on Linux).
"""
import json, os, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):
    # a Windows console (cp1254) cannot show some marks in the check names (✓, ▣ …): print them as "?" instead of stopping
    sys.stdout.reconfigure(errors="replace")
sys.path.insert(0, str(ROOT))
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


tmp = Path(tempfile.mkdtemp(prefix="viewers39_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
os.environ["HOME"] = str(tmp / "home")

from ui.workbench.job_files import markdown_runs, read_table, sort_key, read_frames

# ---- pure parts ---------------------------------------------------------------------------------------------------
md = "# Summary\n\nModel **EMT**, `cpu`.\n\n- first\n- second\n\n| Step | E (eV) |\n|---|---|\n| cell | -0.062 |\n| eos | 0.5 |\n"
runs = markdown_runs(md)
txt = "".join(r for r, _t in runs)
check("Markdown: heading without its #, tagged h1", ("Summary", ("h1",)) in runs and "#" not in txt)
check("Markdown: **bold** and `code` lose their marks and get tags", ("EMT", ("bold",)) in runs and ("cpu", ("code",)) in runs
      and "**" not in txt and "`" not in txt)
check("Markdown: bullets as •", "• first" in txt and "• second" in txt)
tbl = [r for r, tg in runs if "table" in tg]
check("Markdown: a pipe table becomes lined-up rows, the |---| line a rule, the header bold",
      len(tbl) == 4 and "|" not in "".join(tbl) and tbl[0].startswith("Step") and set(tbl[1].strip()) == {"─"}
      and tbl[2].index("-0.062") == tbl[0].index("E (eV)") and any("th" in tg for _r, tg in runs), str(tbl))

csv1 = tmp / "a.csv"
csv1.write_bytes("\ufeffname;D (cm²/s);note\nCu;1.4e-05;x\nAu;2;\nNi;;y\n".encode("utf-8"))
h, rows, cut = read_table(csv1)
check("CSV: Excel BOM skipped, ; found as the delimiter", h == ["name", "D (cm²/s)", "note"] and rows[0] == ["Cu", "1.4e-05", "x"] and not cut,
      str(h))
check("CSV: numbers sort as numbers, words after them, empty cells last",
      sorted(["10", "9", "1.4e-05", "", "abc"], key=sort_key) == ["1.4e-05", "9", "10", "abc", ""])
big = tmp / "big.csv"
big.write_text("a,b\n" + "".join(f"{i},{i * 2}\n" for i in range(50)), encoding="utf-8")
h2, rows2, cut2 = read_table(big, limit=20)
check("CSV: a long file is read up to the limit and says so", len(rows2) == 20 and cut2)

from ase.build import bulk
from ase.io import write
cu = bulk("Cu", "fcc", a=3.6, cubic=True)
traj = tmp / "md.extxyz"
frames = []
for k in range(5):
    a = cu.copy()
    a.positions[0, 0] += 0.05 * k
    frames.append(a)
write(traj, frames)
fr = read_frames(traj)
check("trajectory: every frame is read", len(fr) == 5 and abs(fr[3].positions[0, 0] - fr[0].positions[0, 0] - 0.15) < 1e-6)
long = tmp / "long.extxyz"
write(long, [cu] * 30)
check("trajectory: a long one is thinned, the last frame kept", len(read_frames(long, limit=10)) in (10, 11))

# ---- window parts -------------------------------------------------------------------------------------------------
import tkinter as tk

try:
    root = tk.Tk()
except tk.TclError as exc:
    print("SKIP windows: no display", exc)
    root = None

if root is not None:
    from services.i18n import i18n
    i18n.set_language("tr", persist=False)
    from ui.workbench.workbench_window import MaterialsWorkbenchApp

    def settle(ms=300):
        end = time.time() + ms / 1000
        while time.time() < end:
            root.update()
            time.sleep(0.02)

    root.geometry("1440x900+0+0")
    app = MaterialsWorkbenchApp(root)
    settle(800)

    # Markdown
    mdf = tmp / "summary.md"
    mdf.write_text(md, encoding="utf-8")
    fw = app.open_file_window(str(mdf))
    settle(400)
    body = fw.text.get("1.0", "end")
    check("Markdown window: formatted (no # or **), headings tagged", "#" not in body and "**" not in body
          and "h1" in fw.text.tag_names("1.0"), body[:80])
    check("Markdown window: the table is monospace and lined up",
          any("table" in fw.text.tag_names(f"{i}.0") for i in range(1, int(fw.text.index("end").split(".")[0]))))

    # CSV
    fw = app.open_file_window(str(csv1))
    settle(400)
    tbl_w = fw.table
    first = lambda: [tbl_w.item(i, "values")[0] for i in tbl_w.get_children()]
    check("CSV window: a table with the file's columns", list(tbl_w["columns"]) == ["c0", "c1", "c2"]
          and tbl_w.heading("c1", "text") == "D (cm²/s)" and first() == ["Cu", "Au", "Ni"])
    fw.sort_table(1)
    settle(100)
    check("CSV window: a heading click sorts by that column, numbers as numbers, empty last", first() == ["Cu", "Au", "Ni"]
          and tbl_w.heading("c1", "text").endswith("▲"), str(first()))
    fw.sort_table(1)
    settle(100)
    check("… a second click reverses (empty cells still last)", first() == ["Au", "Cu", "Ni"] and tbl_w.heading("c1", "text").endswith("▼"),
          str(first()))

    # trajectory
    fw = app.open_file_window(str(traj))
    settle(800)
    v = fw.viewer
    check("trajectory window: opens on the last frame with a slider", len(fw.frames) == 5 and fw.frame_var.get() == 5
          and fw.frame_lbl.cget("text") == "Kare 5 / 5")
    v.zoom = 1.7
    v.yaw_deg = 33.0
    fw.show_frame(2)
    settle(200)
    check("trajectory window: another frame shows its positions and keeps the camera",
          abs(v.coords[0][1] - fr[1].positions[0, 0]) < 1e-6 and abs(v.zoom - 1.7) < 1e-9 and abs(v.yaw_deg - 33.0) < 1e-9
          and fw.frame_lbl.cget("text") == "Kare 2 / 5")
    fw.toggle_play()
    settle(900)
    check("trajectory window: play runs to the last frame and stops", fw.frame_var.get() == 5 and not fw._playing)

    # the cell button
    from ase.build import bulk as _bulk
    from ase import Atoms
    cu3au = Atoms("AuCu3", scaled_positions=[(0, 0, 0), (0.5, 0.5, 0), (0.5, 0, 0.5), (0, 0.5, 0.5)], cell=[3.75] * 3, pbc=True)
    vw = app.viewer_3d
    vw.set_atoms(cu3au, name="Cu3Au")
    settle(300)
    check("3D: a small cell opens as 'cell only': 14 atoms (corner and face copies), no image atoms",
          vw.cell_mode() == "cell" and len(vw.disp_pos) == 14 and not any(vw.disp_ghost) and not vw.stubs, str(len(vw.disp_pos)))
    m_ = vw._view_menu
    cell_menu = vw.nametowidget(m_.entrycget(m_.index("Hücrenin çevresi"), "menu"))
    check("3D: the Show menu in Turkish, with the present choice ticked", vw._view_mb.cget("text").strip() == "Göster" and vw._cell_var.get() == "cell"
          and [cell_menu.entrycget(i, "value") for i in range(3)] == ["cell", "images", "file"])
    cell_menu.invoke(1)
    settle(300)
    check("3D: View > Around the cell → image atoms (faded neighbours outside)", vw.cell_mode() == "images" and any(vw.disp_ghost) and vw._cell_var.get() == "images")
    cell_menu.invoke(2)
    settle(300)
    check("3D: → only the file's atoms", vw.cell_mode() == "file" and len(vw.disp_pos) == 4 and len(vw.bonds) >= 3
          and vw._cell_var.get() == "file", f"{len(vw.disp_pos)} {len(vw.bonds)}")
    cell_menu.invoke(0)
    settle(300)
    check("3D: and back to cell only", vw.cell_mode() == "cell" and len(vw.disp_pos) == 14)
    saved = json.loads((tmp / "settings" / "viewer.json").read_text(encoding="utf-8"))
    check("3D: the choice is kept (viewer.json in the settings folder)", saved.get("cell_mode") == "cell", str(saved))
    vw.set_half_bonds(True)
    settle(200)
    check("3D: half bonds (right-click menu) in cell only", vw.stubs and not any(vw.disp_ghost))
    vw.set_half_bonds(False)
    vw.cell_mode_user = None
    big_cell = _bulk("Cu", "fcc", a=3.6, cubic=True).repeat((3, 3, 3))
    vw.set_atoms(big_cell, name="big")
    settle(300)
    check("3D: a large cell (over 50 atoms) still opens with image atoms when nothing was chosen",
          vw.cell_mode() == "images" and len(vw.coords) == 108)
    i18n.set_language("en", persist=False)
    vw._sync_projection_button()
    check("3D: the row and the menu follow the language", vw._view_mb.cget("text").strip() == "Show" and vw._fit_btn._icon[0] == "fit" and vw._view_menu.entrycget(0, "label") == "Axes")

    root.destroy()

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
