"""Powder XRD with a measured pattern on top, and peak matching (plan stage 31).

Pure part (NumPy/SciPy only): reading measured patterns (.xy with spaces, .csv, semicolons with decimal commas,
PANalytical .xrdml), background removal, peak finding, and matching against a stored pymatgen pattern of Si
(tests/fixtures/xrd). A "measured" Si pattern is made from a 0.57 % smaller cell with a 0.05° zero shift and an extra
impurity peak: the matching must find every Si peak, the cell difference and the shift, and flag the extra peak.
Calculation part (needs pymatgen here or in a model environment, skipped otherwise): Si (111) at 28.44° for Cu Kα.
Window part (needs a display): Analysis > Powder XRD, a run with the measured file, the table and the summary.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import json, os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


import numpy as np
from core.reports import xrd

tmp = Path(tempfile.mkdtemp(prefix="xrd_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
calc = json.loads((ROOT / "tests/fixtures/xrd/si_cuka_calc.json").read_text(encoding="utf-8"))
peaks = xrd.merge_close(calc)
wl = calc["wavelength_a"]
check("stored Si pattern: (111) is the strongest, at 28.44° ± 0.05 (Cu Kα)",
      peaks[0]["hkl"].startswith("(1 1 1)") and abs(peaks[0]["two_theta"] - 28.44) < 0.05 and peaks[0]["intensity"] == 100.0)

# a made-up measurement: cell 0.57 % smaller (5.40 vs 5.431 Å), zero shift +0.05°, an impurity peak at 33.0°, background
true_scale, true_zero = 5.40 / 5.431, 0.05
meas = xrd.shifted(peaks, wl, true_scale, true_zero) + [{"two_theta": 33.0, "intensity": 20.0, "hkl": "x", "d": 2.7}]
x = np.linspace(10, 100, 9001)
y = 80 * xrd.profile(meas, x, 0.12) / 100 * 100 + 30 + 0.2 * x + np.random.default_rng(1).normal(0, 0.3, x.size)
np.savetxt(tmp / "meas.xy", np.c_[x, y], header="2theta intensity")
with open(tmp / "meas.csv", "w", encoding="utf-8") as f:
    f.write("2Theta,Intensity\n" + "".join(f"{a:.4f},{b:.3f}\n" for a, b in zip(x, y)))
with open(tmp / "meas_eu.txt", "w", encoding="utf-8") as f:
    f.write("".join(f"{a:.4f};{b:.3f}\n".replace(".", ",") for a, b in zip(x, y)))
counts = " ".join(f"{v:.1f}" for v in y)
(tmp / "meas.xrdml").write_text(
    '<?xml version="1.0" encoding="UTF-8"?>\n<xrdMeasurements xmlns="http://www.xrdml.com/XRDMeasurement/1.5">'
    '<xrdMeasurement><scan><dataPoints><positions axis="2Theta" unit="deg"><startPosition>10.0</startPosition>'
    f'<endPosition>100.0</endPosition></positions><positions axis="Omega" unit="deg"><startPosition>5</startPosition>'
    f'<endPosition>50</endPosition></positions><counts unit="counts">{counts}</counts></dataPoints></scan>'
    '</xrdMeasurement></xrdMeasurements>', encoding="utf-8")
reads = {n: xrd.read_experimental(tmp / n) for n in ("meas.xy", "meas.csv", "meas_eu.txt", "meas.xrdml")}
check("reading: .xy (spaces, header), .csv, semicolons with decimal commas and .xrdml give the same data",
      all(len(v[0]) == x.size and np.allclose(v[0], x, atol=1e-3) and np.allclose(v[1], y, atol=0.2) for v in reads.values()),
      str({k: len(v[0]) for k, v in reads.items()}))
yb = xrd.subtract_background(x, y)
check("background removal: the flat and sloping part goes to about zero, the peaks stay",
      np.median(yb) < 1.5 and yb.max() > 70, f"median {np.median(yb):.2f}, max {yb.max():.1f}")
ep = xrd.find_peaks(x, yb)
check("peak finding: the 7 Si peaks in range and the impurity peak", len(ep) == 8, str([round(e["two_theta"], 2) for e in ep]))
res = xrd.match(peaks, ep, wl, tol=0.25)
s = res["summary"]
check("matching: every strong Si peak is matched although the high-angle ones are 0.7° off",
      s["share_strong_matched"] == 1.0 and s["n_pairs"] == len([p for p in peaks if p["intensity"] >= 2]), str(s))
check("matching: the cell difference (+0.57 %) and the zero shift (+0.05°) are found",
      abs(s["cell_larger_than_exp_pct"] - 100 * (1 / true_scale - 1)) < 0.03 and abs(s["zero_shift_deg"] - true_zero) < 0.02, str(s))
check("matching: the impurity peak is the one unmatched measured peak",
      s["n_unmatched_exp"] == 1 and abs(res["unmatched_exp"][0]["two_theta"] - 33.0) < 0.05)
res0 = xrd.match(peaks, ep, wl, tol=0.25, correct=False)
check("without the cell correction the high-angle peaks would be lost (why the correction is there)",
      res0["summary"]["share_strong_matched"] < 1.0)
rp = xrd.r_profile(x, yb, res["moved_peaks"], 0.12)
check("Rp after the correction is small for the matching phase", rp < 25, f"{rp:.1f}")
out = xrd.save(tmp / "rep", "Si.cif", calc, peaks, (x, yb), dict(res, rp=rp), 0.12, "tr")
md = out["md"].read_text(encoding="utf-8")
check("report: CSV of calculated and matched peaks, PNG and a Turkish summary",
      out["csv"].exists() and out["matched"].exists() and out.get("png") and out["png"].exists()
      and "Hesaplanan hücre deneyden büyük" in md and "+0.57%" in md, md)

# ---- calculation part (pymatgen) -----------------------------------------------------------------------------------
py = xrd._python_with_pymatgen()
if py is None:
    print("SKIP calculation part (no pymatgen here and no model environment)")
else:
    from ase.build import bulk
    from ase.io import write
    write(tmp / "Si.cif", bulk("Si", "diamond", a=5.431))
    c = xrd.compute_pattern(tmp / "Si.cif", "CuKa", (10, 100))
    check("pymatgen: Si (111) at 28.44° with Cu Kα, space group Fd-3m",
          abs(c["two_theta"][0] - 28.44) < 0.05 and c["spacegroup"] == "Fd-3m" and c["hkl"][0].startswith("(1 1 1)"))
    check("the indices of a primitive cell are those of the conventional one", [h.split(" / ")[0] for h in c["hkl"][:4]] == ["(1 1 1)", "(2 2 0)", "(3 1 1)", "(4 0 0)"], c["hkl"][:4])
    c2 = xrd.compute_pattern(tmp / "Si.cif", 0.7107, (5, 40))
    check("a wavelength in Å works too (Mo Kα: (111) near 13.0°)", abs(c2["two_theta"][0] - 13.0) < 0.1, str(c2["two_theta"][:2]))
    from ase import Atoms
    write(tmp / "mol.xyz", Atoms("H2", positions=[[0, 0, 0], [0, 0, 0.74]]))
    try:
        xrd.compute_pattern(tmp / "mol.xyz")
        check("a molecule (no cell) is refused with a reason", False)
    except RuntimeError as exc:
        check("a molecule (no cell) is refused with a reason", "periodic" in str(exc), str(exc))

# ---- window part --------------------------------------------------------------------------------------------------
try:
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
except Exception as exc:
    print(f"SKIP window part ({exc})")
    root = None
if root is not None and py is not None:
    import time
    from services.i18n import i18n
    from ui.workbench.workbench_window import MaterialsWorkbenchApp
    i18n.set_language("en", persist=False)

    def settle(ms=300):
        end = time.time() + ms / 1000
        while time.time() < end:
            root.update()
            time.sleep(0.02)
    top = tk.Toplevel(root)
    app = MaterialsWorkbenchApp(top)
    settle(500)
    app.load_structure(str(tmp / "Si.cif"))
    labels = []
    mb = app._menubar
    for i in range(mb.index("end") + 1):
        if mb.type(i) == "cascade" and mb.entrycget(i, "label") == "Analysis":
            m = mb.nametowidget(mb.entrycget(i, "menu"))
            labels = [m.entrycget(j, "label") for j in range(m.index("end") + 1) if m.type(j) == "command"]
    check("Analysis menu: Powder XRD...", "Powder XRD..." in labels)
    win = app.open_xrd()
    settle(300)
    check("the window starts on the loaded structure", win.structure_path() == str(tmp / "Si.cif"), win.struct_var.get())
    from ui import dnd
    dnd.drop(win, [str(tmp / "meas.xrdml")])
    check("a measured file dropped on the window becomes the measured pattern", win.exp_var.get() == str(tmp / "meas.xrdml"))
    win.hi_var.set("100")
    win.run(wait=True)
    settle(300)
    rows = [win.tree.item(i, "values") for i in win.tree.get_children()]
    check("run: matched peaks in the table, the summary names the cell difference and the impurity",
          len(rows) == 7 and "0.57% larger" in win.summary.get() and "Unmatched measured peaks: 1" in win.summary.get(),
          win.status.get() + " | " + win.summary.get())
    check("run: report saved under Reports/xrd_<date>", win.saved.get("md") and Path(win.saved["md"]).exists()
          and Path(win.saved["dir"]).parent.name == "Reports" and win.canvas is not None)
    win.destroy()
    top.destroy()
    root.destroy()

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
