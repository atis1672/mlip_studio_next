"""Several models against one reference structure (plan stage 27).

Readers: VASP (vasprun.xml fixture), Quantum ESPRESSO pw.x output of a vc-relax (the LAST cell and positions are the
reference) and QE XML (the output section). Comparison: one row per model, cell errors and RMSD known exactly for made-up
models, atoms paired by position when the order differs, a model with another atom count reported and not stopping the
rest. Report: Markdown, CSV and a picture. Window part (needs a display): the job list, unticking results with another
atom count, the report in Reports/, the last reference remembered.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import csv, json, os, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import numpy as np
from ase.io import write
from ase.spacegroup import crystal
from ase.units import Bohr

from core.reports import reference_compare as rc
from fixtures.qe.fake_pwo import fake_pwo

results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


tmp = Path(tempfile.mkdtemp(prefix="refcmp_"))
anat = crystal(["Ti", "O"], basis=[(0, 0, 0), (0, 0, 0.208)], spacegroup=141, cellpar=[3.785, 3.785, 9.514, 90, 90, 90])

# ---- readers -------------------------------------------------------------------------------------------------------
v = rc.read_reference(ROOT / "tests/fixtures/vasp/vasprun_si2.xml")
check("VASP: vasprun.xml is read as a VASP reference", rc.reference_kind(ROOT / "tests/fixtures/vasp/vasprun_si2.xml") == "vasp"
      and v.get_chemical_formula() == "Si2")
write(tmp / "CONTCAR", anat, format="vasp")
check("VASP: CONTCAR is read", rc.reference_kind(tmp / "CONTCAR") == "vasp" and len(rc.read_reference(tmp / "CONTCAR")) == 12)

start = anat.copy()
start.set_cell(start.cell * 1.02, scale_atoms=True)
txt = fake_pwo(start, -1000.0, np.zeros((12, 3)), steps=2)
alat = np.linalg.norm(start.cell[0]) / Bohr
txt += f"\nBegin final coordinates\n     new unit-cell volume = 900.0 a.u.^3\n\nCELL_PARAMETERS (alat= {alat:.8f})\n"
txt += "".join("  %.9f %.9f %.9f\n" % tuple(r) for r in anat.cell.array / (alat * Bohr))
txt += "\nATOMIC_POSITIONS (crystal)\n" + "".join("%s %.9f %.9f %.9f\n" % (s, *p) for s, p in zip(anat.get_chemical_symbols(), anat.get_scaled_positions()))
txt += "End final coordinates\n\n     JOB DONE.\n"
(tmp / "vc.pwo").write_text(txt, encoding="utf-8")
q = rc.read_reference(tmp / "vc.pwo")
check("QE: a vc-relax pw.x output gives its LAST cell and positions (not the starting 2 % larger cell)",
      rc.reference_kind(tmp / "vc.pwo") == "qe" and np.allclose(q.cell.cellpar(), anat.cell.cellpar(), atol=1e-5)
      and np.abs(q.get_scaled_positions() - anat.get_scaled_positions()).max() < 1e-6, str(q.cell.cellpar()))
(tmp / "scf.out").write_text(fake_pwo(start, -1000.0, np.zeros((12, 3))), encoding="utf-8")
q2 = rc.read_reference(tmp / "scf.out")
check("QE: an scf output gives its structure", np.allclose(q2.cell.lengths(), start.cell.lengths(), atol=1e-4))
cb = anat.cell.array / Bohr
xml = ['<?xml version="1.0"?>', '<qes:espresso xmlns:qes="http://www.quantum-espresso.org/ns/qes/qes-1.0">',
       '<input><atomic_structure nat="12"><atomic_positions>']
xml += ['<atom name="%s1" index="%d">%.8f %.8f %.8f</atom>' % (s, k, *p) for k, (s, p) in enumerate(zip(start.get_chemical_symbols(), start.positions / Bohr), 1)]
xml += ['</atomic_positions><cell>' + "".join('<a%d>%.8f %.8f %.8f</a%d>' % (k + 1, *(start.cell.array[k] / Bohr), k + 1) for k in range(3))
        + '</cell></atomic_structure></input>', '<output><atomic_structure nat="12"><atomic_positions>']
xml += ['<atom name="%s" index="%d">%.8f %.8f %.8f</atom>' % (s, k, *p) for k, (s, p) in enumerate(zip(anat.get_chemical_symbols(), anat.positions / Bohr), 1)]
xml += ['</atomic_positions><cell>' + "".join('<a%d>%.8f %.8f %.8f</a%d>' % (k + 1, *cb[k], k + 1) for k in range(3))
        + '</cell></atomic_structure></output></qes:espresso>']
(tmp / "data-file-schema.xml").write_text("\n".join(xml), encoding="utf-8")
x = rc.read_reference(tmp / "data-file-schema.xml")
check("QE XML: the output section is read (bohr -> Å, species labels like Ti1 -> Ti)",
      rc.reference_kind(tmp / "data-file-schema.xml") == "qe" and x.get_chemical_formula() == "O8Ti4"
      and np.abs(x.positions - anat.positions).max() < 1e-5)

# ---- comparison ------------------------------------------------------------------------------------------------------
m1 = anat.copy(); m1.set_cell(anat.cell * 1.01, scale_atoms=True)
m2 = anat.copy(); m2.rattle(0.02, seed=1); m2 = m2[::-1]
rows = rc.compare_many(q, [{"label": "A", "atoms": m1}, {"label": "B", "atoms": m2}, {"label": "C", "atoms": anat.repeat((2, 1, 1))}])
s1 = rc.summary(rows[0]["res"])
check("a cell 1 % larger: Δa = Δc = +1 %, ΔV = +3.03 %, RMSD 0 (uniform scaling only)",
      abs(s1["da_pct"] - 1.0) < 1e-6 and abs(s1["dv_pct"] - 3.0301) < 1e-3 and s1["rmsd"] < 1e-9, str(s1))
s2 = rc.summary(rows[1]["res"])
check("reversed atom order: atoms are paired by position and the small rattle is measured",
      s2["paired"] and 0.005 < s2["rmsd"] < 0.05 and abs(s2["dv_pct"]) < 1e-5, str(s2))
check("a model with another atom count is reported and does not stop the others", "error" in rows[2] and "12" in rows[2]["error"])
md = rc.format_multi(rows, "vc.pwo", q, "en")
check("report: summary row per model, the model closest in volume marked, bond table, not-compared list",
      "| B ★ |" in md and "| A |" in md and "O-Ti" in md and "Not compared" in md and "paired by position for: B" in md)
check("report: no '|' inside a table cell breaks the summary table",
      all(line.count("|") == 11 for line in md.split("## Summary")[1].split("\n\n")[1].splitlines()))
out = rc.save(rows, "vc.pwo", q, tmp / "rep", "tr")
with open(out["csv"], encoding="utf-8") as fh:
    tab = list(csv.reader(fh))
check("Markdown, CSV (one row per model) and the picture are written",
      out["md"].exists() and len(tab) == 4 and tab[1][0] == "A" and abs(float(tab[1][5]) - 3.0301) < 1e-3 and tab[3][-1]
      and (out["png"] is None or out["png"].exists()), str(tab[:2]))
check("Turkish report", "Referansla kıyas" in out["md"].read_text(encoding="utf-8"))

# candidates from the project's job folders
proj = tmp / "proj"
for i, name in enumerate(("MACE-MPA-0 medium", "ORB v3")):
    d = proj / "Runs" / f"JOB_WF_{i + 1:03d}"
    d.mkdir(parents=True)
    write(d / "final_structure.cif", m1)
    (d / "results.json").write_text(json.dumps({"provenance": {"model_name": name}, "structures": [
        {"name": "anatase", "formula": "O8Ti4", "natoms": 12, "final_structure": str(d / "final_structure.cif")}]}), encoding="utf-8")
(proj / "Runs" / "JOB_WF_003").mkdir()         # a job without results is left out
cands = rc.candidates(proj)
check("the project's finished jobs are offered with their model names", sorted(c["model"] for c in cands) == ["MACE-MPA-0 medium", "ORB v3"])
moved = Path(str(proj) + "_moved")
proj.rename(moved)
check("a project folder that was moved still finds the final structures in the job folders",
      len(rc.candidates(moved)) == 2 and all(Path(c["path"]).exists() for c in rc.candidates(moved)))
moved.rename(proj)

# ---- window part ------------------------------------------------------------------------------------------------------
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
os.environ["MLIP_STUDIO_ROOT"] = tempfile.mkdtemp()
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
try:
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
except Exception as exc:
    print(f"SKIP window part ({exc})")
    root = None

if root is not None:
    from services.i18n import i18n
    from ui.workbench.workbench_window import MaterialsWorkbenchApp
    from ui import theme
    i18n.set_language("en", persist=False)

    def settle(ms=300):
        end = time.time() + ms / 1000
        while time.time() < end:
            root.update()
            time.sleep(0.02)

    top = tk.Toplevel(root)
    app = MaterialsWorkbenchApp(top)
    settle(600)
    pd = Path(app.project.project_dir)
    for i, (name, atoms) in enumerate((("MACE-MPA-0 medium", m1), ("ORB v3", m2), ("big cell", anat.repeat((2, 1, 1))))):
        d = pd / "Runs" / f"JOB_WF_{i + 1:03d}"
        d.mkdir(parents=True)
        write(d / "final_structure.cif", atoms)
        (d / "results.json").write_text(json.dumps({"provenance": {"model_name": name}, "structures": [
            {"name": "anatase", "formula": atoms.get_chemical_formula(), "natoms": len(atoms),
             "final_structure": str(d / "final_structure.cif")}]}), encoding="utf-8")
    win = app.open_reference_compare(str(tmp / "vc.pwo"))
    settle(600)
    labels = {it["label"].split(" (")[0]: it for it in win.items.values()}
    check("window: the finished jobs are listed", set(labels) == {"MACE-MPA-0 medium", "ORB v3", "big cell"}, str(list(labels)))
    check("window: the reference is read and described", "Quantum ESPRESSO" in win.ref_info.get() and "12 atoms" in win.ref_info.get())
    check("window: a result with another atom count is unticked", labels["big cell"]["use"] is False and labels["ORB v3"]["use"])
    rws = win.run()
    settle(300)
    rep = list((pd / "Reports").glob("reference_compare_*/reference_compare.md"))
    check("window: one click compares the ticked results and writes the report into Reports/",
          rws is not None and len(rws) == 2 and len(rep) == 1 and str(win.btn_report.cget("state")) == "normal")
    vals = [win.sum_tree.item(i, "values") for i in win.sum_tree.get_children()]
    check("window: summary table with ΔV, RMSD and the closest model marked",
          len(vals) == 2 and any("closest" in v[-1] for v in vals), str(vals))
    win.open_report(); settle(300)
    check("window: 'Open the report' opens it in a child window", any(w.title().startswith("reference_compare.md") for w in app.child_windows.windows()))
    win.destroy(); settle()
    win2 = app.open_reference_compare()
    settle(400)
    check("window: the last reference is remembered for the next time", win2.ref_var.get() == str(tmp / "vc.pwo"))
    sys.path.insert(0, str(ROOT / "tests"))
    from ui_audit import audit, light_patches
    win2.geometry("900x600"); settle(300)
    check("window: nothing is cut off at 900x600", not audit(win2), str(audit(win2)[:4]))
    app.set_theme("dark"); settle(400)
    check("window: follows the dark theme", not light_patches(win2), str(light_patches(win2)[:4]))
    app.set_theme("light")
    win2.destroy()
    top.destroy()
    root.destroy()

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
