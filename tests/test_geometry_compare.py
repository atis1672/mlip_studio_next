"""Tests for core/reports/geometry_compare.py (reference vs MLIP structure comparison)."""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
from ase.build import molecule
from ase.spacegroup import crystal

from core.reports.geometry_compare import GeometryCompareError, compare_structures, format_report

results = []
def check(name, cond, extra=""):
    results.append((name, bool(cond))); print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))

rutile = crystal(["Ti", "O"], [(0, 0, 0), (0.3053, 0.3053, 0)], spacegroup=136, cellpar=[4.594, 4.594, 2.959, 90, 90, 90])
sc = rutile.repeat((2, 2, 3))
rng = np.random.default_rng(1)

same = compare_structures(sc, sc)
check("identical: zero RMSD and zero bond differences",
      same["displacement"]["rmsd"] < 1e-9 and all(b["max_abs_diff"] < 1e-9 for b in same["bonds"].values()))
check("identical: Ti-O bonds found", "O-Ti" in same["bonds"] and same["bonds"]["O-Ti"]["n"] > 0)

t = sc.copy(); t.set_cell(sc.cell.array * 1.02, scale_atoms=True)
r = compare_structures(sc, t)
check("cell scaled 2 %: a, b, c and volume percentages", abs(r["cell"]["a"]["pct"] - 2.0) < 1e-6 and abs(r["cell"]["volume"]["pct"] - 6.1208) < 1e-3, r["cell"]["volume"]["pct"])
check("cell scaled 2 %: bonds grow by about 2 %", abs(r["bonds"]["O-Ti"]["mean_diff"] / r["bonds"]["O-Ti"]["ref_mean"] - 0.02) < 1e-6)

s = sc.copy(); s.positions += np.array([0.5, -0.2, 0.1])
check("rigid translation is not counted as displacement", compare_structures(sc, s)["displacement"]["rmsd"] < 1e-9)

n = sc.copy(); n.positions += rng.normal(0, 0.03, n.positions.shape)
rn = compare_structures(sc, n)
check("noise 0.03 A/axis gives RMSD about 0.052 A", 0.04 < rn["displacement"]["rmsd"] < 0.065, rn["displacement"]["rmsd"])

w = sc.copy(); w.positions[0] += sc.cell.array[0]          # one atom moved a whole cell vector: same place in a crystal
check("whole cell shift of an atom is the same position", compare_structures(sc, w)["displacement"]["rmsd"] < 1e-9)

# test file written with other periodic images (wrapped into 0..1): bonds must still be the same bonds
wr = sc.copy(); wr.set_scaled_positions(wr.get_scaled_positions(wrap=True))
rw = compare_structures(sc, wr)
check("wrapped copy: bond differences stay zero", max(b["max_abs_diff"] for b in rw["bonds"].values()) < 1e-9)
sh = sc.copy(); sh.positions += np.array([0.7, 0.0, 0.0]); sh.wrap()
rs = compare_structures(sc, sh)
check("shifted and wrapped copy: bonds and RMSD unchanged", max(b["max_abs_diff"] for b in rs["bonds"].values()) < 1e-9 and rs["displacement"]["rmsd"] < 1e-9)

perm = rng.permutation(len(sc)); p = sc[perm]
try:
    compare_structures(sc, p); check("different order is refused", False)
except GeometryCompareError:
    check("different order is refused", True)
rp = compare_structures(sc, p, match_order=True)
check("match_order pairs atoms back", rp["displacement"]["rmsd"] < 1e-9 and rp["notes"])

try:
    compare_structures(sc, sc.repeat((2, 1, 1))); check("different atom count is refused", False)
except GeometryCompareError:
    check("different atom count is refused", True)
try:
    compare_structures(molecule("H2O"), molecule("H2O")); check("non-periodic is refused", False)
except GeometryCompareError:
    check("non-periodic is refused", True)

txt_tr, txt_en = format_report(r, "ref", "mlip", "tr"), format_report(r, "ref", "mlip", "en")
check("report text TR/EN", "Geometri karşılaştırması" in txt_tr and "Geometry comparison" in txt_en and "O-Ti" in txt_en)

# errors and notes in the user's language (final check, 19 Dec): the window used to show "Use match_order=True"
from core.reports.geometry_compare import error_text
try:
    compare_structures(sc, p)
except GeometryCompareError as exc:
    e_tr, e_en = error_text(exc, "tr"), error_text(exc, "en")
check("order error in Turkish names the window's box and the CLI flag", "sırayı konumdan eşle" in e_tr and "--match-order" in e_tr
      and "match_order=True" not in e_tr, e_tr)
check("order error in English names the box and the flag", "pair atoms by position" in e_en and "--match-order" in e_en, e_en)
try:
    compare_structures(sc, sc.repeat((2, 1, 1)))
except GeometryCompareError as exc:
    check("atom-count error in Turkish keeps the numbers", "Atom sayıları farklı" in error_text(exc, "tr") and str(len(sc)) in error_text(exc, "tr"), error_text(exc, "tr"))
check("other errors keep their own text", error_text(OSError("x y"), "tr") == "x y")
rep_tr = format_report(rp, "ref", "mlip", "tr")
check("pairing note in the Turkish report is Turkish", "konumdan eşlendi" in rep_tr and "paired by position" not in rep_tr)
check("pairing note in the English report is English", "paired by position" in format_report(rp, "ref", "mlip", "en"))

# ---- files, report saving and the Workbench window (plan item 1) ---------------------------------------
import csv, os, tempfile, time
from ase.io import write
from core.reports.geometry_compare import main as gc_main
from core.reports.geometry_export import read_structure, run_compare, save_report

tmp = Path(tempfile.mkdtemp())
write(tmp / "ref.cif", sc); write(tmp / "test.extxyz", n)
res_files = run_compare(tmp / "ref.cif", tmp / "test.extxyz")
check("files: same numbers as from the Atoms objects", abs(res_files["displacement"]["rmsd"] - rn["displacement"]["rmsd"]) < 1e-4,
      (res_files["displacement"]["rmsd"], rn["displacement"]["rmsd"]))
md, cs = save_report(res_files, tmp / "out" / "rapor", "ref.cif", "test.extxyz", "tr")
rows = list(csv.reader(open(cs, encoding="utf-8")))
check("save: Markdown and CSV written next to each other", md.suffix == ".md" and md.exists() and cs.with_suffix(".md") == md)
check("save: CSV has cell, displacement and bond rows",
      {r[0] for r in rows[1:]} == {"cell", "displacement", "bond"} and any(r[1].startswith("O-Ti") for r in rows))
check("save: CSV RMSD equals the computed RMSD",
      abs(float(next(r for r in rows if r[1] == "rmsd_A")[4]) - res_files["displacement"]["rmsd"]) < 1e-6)
gc_main([str(tmp / "ref.cif"), str(tmp / "test.extxyz"), "-o", str(tmp / "cli.md"), "--lang", "tr"])
check("window/helper and command line give the same report", (tmp / "cli.md").read_text(encoding="utf-8") == md.read_text(encoding="utf-8"))

try:
    import ase as _ase
    vdir = Path(_ase.__file__).parent / "test" / "testdata" / "vasp"
    vx, oc = vdir / "vasprun_pstress.xml", vdir / "OUTCAR_example_1"
    if vx.exists() and oc.exists():
        a = read_structure(vx)
        write(tmp / "from_vasprun.cif", a)
        rv = run_compare(vx, tmp / "from_vasprun.cif")
        check("VASP: vasprun.xml read as the reference (last frame)", len(a) == 2 and rv["displacement"]["rmsd"] < 1e-4)
        b = read_structure(oc)
        check("VASP: OUTCAR read (last frame)", len(b) == 18 and b.cell.rank == 3)
    else:
        print("SKIP VASP sample files (not shipped with this ase)")
except Exception as exc:
    check(f"VASP sample files ({exc})", False)

# a cell of about MIL-125 size (500+ atoms): must be well under one minute
big = rutile.repeat((4, 4, 6))  # 576 atoms
bn = big.copy(); bn.positions += rng.normal(0, 0.02, bn.positions.shape)
perm_big = rng.permutation(len(big))
t0 = time.time()
rb = compare_structures(big, bn[perm_big], match_order=True)
dt = time.time() - t0
check(f"{len(big)} atoms with order matching under one minute ({dt:.1f} s)", dt < 60 and rb["displacement"]["rmsd"] < 0.06)

# window (needs Tk and a display)
try:
    import tkinter as tk
    root = tk.Tk(); root.withdraw()
except Exception as exc:
    print(f"SKIP window ({exc})"); root = None
if root is not None:
    os.environ.setdefault("MLIP_STUDIO_SETTINGS_DIR", tempfile.mkdtemp())
    from services.i18n import i18n
    from ui.workbench.geometry_compare_dialog import GeometryCompareDialog
    for lang in ("tr", "en"):
        i18n.set_language(lang, persist=False)
        dlg = GeometryCompareDialog(root, test_path=str(tmp / "test.extxyz"), ref_path=str(tmp / "ref.cif"), out_dir=tmp / "Reports")
        root.update()
        res_w = dlg.run(); root.update()
        shown = dlg.txt.get("1.0", "end")
        check(f"window ({lang}): report shown, numbers as the command line", res_w is not None and
              abs(res_w["displacement"]["rmsd"] - res_files["displacement"]["rmsd"]) < 1e-12 and
              ("Geometri karşılaştırması" if lang == "tr" else "Geometry comparison") in shown)
        out = dlg.save(str(tmp / "Reports" / f"w_{lang}.md"))
        check(f"window ({lang}): saved MD + CSV", out is not None and out[0].exists() and out[1].exists())
        dlg.destroy()
    # the Workbench menu entry exists and is translated
    from services.i18n.strings import UI_PAIRS
    check("menu entry has a Turkish translation", ("Geometry Comparison Report...", "Geometri kıyas raporu...") in UI_PAIRS)
    src = "".join((Path(__file__).resolve().parents[1] / "ui" / "workbench" / n).read_text(encoding="utf-8") for n in ("workbench_window.py", "menus.py"))
    check("Workbench Analysis menu opens the comparison window", "Geometry Comparison Report..." in src and "def open_geometry_compare" in src)
    root.destroy()

bad = sum(1 for _, ok in results if not ok)
print(f"\n{len(results) - bad}/{len(results)} checks passed")
sys.exit(1 if bad else 0)
