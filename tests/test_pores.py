"""Pore analysis of a framework (plan stage 32): LCD, PLD, void fraction, blocked pockets, surface area, PSD.

Pure part (NumPy/SciPy/ASE only), against cases with a known answer:
* one atom of radius 1.5 Å in a 6 Å cubic cell: LCD = 2(a√3/2 − r), PLD = 2(a/√2 − r), geometric void fraction
  1 − 4πr³/3a³, probe-centre fraction 1 − 4π(r+rp)³/3a³, ASA = 4π(r+rp)² (no overlap), 3D channels;
* a probe larger than the PLD: nothing is accessible, the whole surface is non-accessible;
* a closed shell of carbon atoms in a 20 Å cell: the inside is a blocked pocket of the expected size, the outside runs
  through the cell, and the pocket surface counts as non-accessible;
* a slab-like stack of atom planes: channels are 2D;
* a triclinic cell gives the same answer as the cubic cell it was made from (periodic images in a skewed cell);
* the report files (md, json, csv, png).
Window part (needs a display): Analysis > Pore Analysis (MOF), a run on a CIF, the summary and the plot.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import json, math, os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


import numpy as np
from ase import Atoms
from ase.io import write
from core.reports import pores

tmp = Path(tempfile.mkdtemp(prefix="pores_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"

a, r, rp = 6.0, 1.5, 0.5
sc = Atoms("Ar", positions=[[0, 0, 0]], cell=[a, a, a], pbc=True)
res = pores.analyse(sc, probe=rp, spacing=0.12, radii=np.array([r]), sa_points=1500)
check("simple cubic: LCD = 2(a√3/2 − r) within 0.05 Å", abs(res["lcd_a"] - 2 * (a * 3 ** 0.5 / 2 - r)) < 0.05, res["lcd_a"])
check("simple cubic: PLD = 2(a/√2 − r) within 0.1 Å", abs(res["pld_a"] - 2 * (a / 2 ** 0.5 - r)) < 0.1, res["pld_a"])
check("simple cubic: geometric void fraction within 0.005",
      abs(res["void_fraction_geometric"] - (1 - 4 / 3 * math.pi * r ** 3 / a ** 3)) < 0.005, res["void_fraction_geometric"])
check("simple cubic: probe-centre void fraction within 0.005",
      abs(res["void_fraction_probe_centre"] - (1 - 4 / 3 * math.pi * (r + rp) ** 3 / a ** 3)) < 0.005, res["void_fraction_probe_centre"])
check("simple cubic: occupiable fraction close to geometric (every void point reachable)",
      abs(res["void_fraction_occupiable"] - res["void_fraction_geometric"]) < 0.01, res["void_fraction_occupiable"])
check("simple cubic: ASA = 4π(r+rp)² within 1 %, nothing non-accessible",
      abs(res["asa_a2"] / (4 * math.pi * (r + rp) ** 2) - 1) < 0.01 and res["nasa_a2"] == 0, (res["asa_a2"], res["nasa_a2"]))
check("simple cubic: 3D channels, no blocked pocket", res["channel_dim"] == 3 and res["blocked_fraction_probe_centre"] == 0)
mass = 39.948 * pores.AMU_G
check("simple cubic: m²/g and cm³/g from the cell mass",
      abs(res["asa_m2_g"] - res["asa_a2"] * 1e-20 / mass) < 1e-6
      and abs(res["pore_volume_cm3_g_geometric"] - res["void_fraction_geometric"] * a ** 3 * 1e-24 / mass) < 1e-9)
check("simple cubic: the PSD peaks at the cavity size and sums to 1",
      abs(sum(res["psd"]["fraction"]) - 1) < 1e-9
      and abs(res["psd"]["diameter_a"][int(np.argmax(res["psd"]["fraction"]))] - res["lcd_a"]) < 0.6)

big = pores.analyse(sc, probe=3.0, spacing=0.2, radii=np.array([r]), sa_points=300)
check("probe larger than the PLD: nothing accessible, the probe does not fit",
      big["void_fraction_probe_centre"] == 0 and big["asa_a2"] == 0 and not big["probe_fits"] and big["blocked_fraction_probe_centre"] > 0,
      (big["void_fraction_probe_centre"], big["asa_a2"], big["probe_fits"]))

# closed carbon shell (radius 6 Å, 160 atoms) in a 20 Å cell
n, R = 160, 6.0
i = np.arange(n) + 0.5
phi, th = np.arccos(1 - 2 * i / n), math.pi * (1 + 5 ** 0.5) * i
pos = R * np.stack([np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)], 1) + 10
cage = Atoms(f"C{n}", positions=pos, cell=[20, 20, 20], pbc=True)
rc = pores.radii_for([6])[0]
cr = pores.analyse(cage, probe=1.0, spacing=0.3, sa_points=300)
inner = 4 / 3 * math.pi * (R - rc - 1.0) ** 3 / 8000
check("closed shell: the inside is a blocked pocket of the expected volume (±25 %)",
      abs(cr["blocked_fraction_probe_centre"] / inner - 1) < 0.25, (cr["blocked_fraction_probe_centre"], inner))
check("closed shell: outside is accessible in 3D, inner surface counted as non-accessible",
      cr["channel_dim"] == 3 and cr["nasa_a2"] > 0 and cr["asa_a2"] > cr["nasa_a2"])

# planes of atoms along z with a 6 Å gap: 2D channels
pl = Atoms("Ar4", positions=[[0, 0, 0], [1.6, 0, 0], [0, 1.6, 0], [1.6, 1.6, 0]], cell=[3.2, 3.2, 9.0], pbc=True)
pr = pores.analyse(pl, probe=0.8, spacing=0.2, radii=np.array([1.5] * 4), sa_points=200)
check("stacked planes: 2D channels", pr["channel_dim"] == 2, pr["channel_dim"])

# the same simple cubic lattice described in a triclinic cell (a, b, a+c)
tri = Atoms("Ar", positions=[[0, 0, 0]], cell=[[a, 0, 0], [0, a, 0], [a, 0, a]], pbc=True)
tres = pores.analyse(tri, probe=rp, spacing=0.12, radii=np.array([r]), sa_points=600)
check("triclinic cell of the same lattice: same LCD, PLD and void fraction",
      abs(tres["lcd_a"] - res["lcd_a"]) < 0.08 and abs(tres["pld_a"] - res["pld_a"]) < 0.12
      and abs(tres["void_fraction_geometric"] - res["void_fraction_geometric"]) < 0.01,
      (tres["lcd_a"], tres["pld_a"], tres["void_fraction_geometric"]))

out = pores.report_dir(tmp / "proj")
saved = pores.save(out, "sc.cif", res, "tr")
md = Path(saved["md"]).read_text(encoding="utf-8")
check("report: md (Turkish), json, csv and png written",
      "En büyük boşluk çapı (LCD)" in md and json.loads(Path(saved["json"]).read_text(encoding="utf-8"))["lcd_a"] == res["lcd_a"]
      and Path(saved["csv"]).read_text(encoding="utf-8").startswith("diameter_A") and saved["png"] and Path(saved["png"]).exists()
      and out.parent.name == "Reports" and out.name.startswith("pores_"))
write(tmp / "mol.xyz", Atoms("H2", positions=[[0, 0, 0], [0, 0, 0.74]]))
try:
    pores.load(tmp / "mol.xyz")
    check("a molecule (no cell) is refused with a reason", False)
except ValueError as exc:
    check("a molecule (no cell) is refused with a reason", "periodic" in str(exc), str(exc))

# ---- window part --------------------------------------------------------------------------------------------------
try:
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
except Exception as exc:
    print(f"SKIP window part ({exc})")
    root = None
if root is not None:
    import time
    from services.i18n import i18n
    from ui.workbench.workbench_window import MaterialsWorkbenchApp
    i18n.set_language("en", persist=False)

    def settle(ms=300):
        end = time.time() + ms / 1000
        while time.time() < end:
            root.update()
            time.sleep(0.02)
    write(tmp / "cage.cif", cage)
    top = tk.Toplevel(root)
    app = MaterialsWorkbenchApp(top)
    settle(500)
    app.load_structure(str(tmp / "cage.cif"))
    labels = []
    mb = app._menubar
    for j in range(mb.index("end") + 1):
        if mb.type(j) == "cascade" and mb.entrycget(j, "label") == "Analysis":
            m = mb.nametowidget(mb.entrycget(j, "menu"))
            labels = [m.entrycget(k, "label") for k in range(m.index("end") + 1) if m.type(k) == "command"]
    check("Analysis menu: Pore Analysis (MOF)...", "Pore Analysis (MOF)..." in labels)
    win = app.open_pores()
    settle(300)
    check("the window starts on the loaded structure", win.structure_path() == str(tmp / "cage.cif"), win.struct_var.get())
    win.probe_var.set("1.0")
    win.spacing_var.set("0.4")
    win.run(wait=True)
    settle(300)
    check("run: summary shows LCD, PLD and surface area; report saved under Reports/pores_<date>",
          "Largest cavity diameter (LCD)" in win.summary.get() and "m²/g" in win.summary.get()
          and win.saved.get("md") and Path(win.saved["md"]).exists() and win.canvas is not None,
          win.status.get())
    win.probe_var.set("nonsense")
    from tkinter import messagebox
    shown = []
    messagebox.showerror = lambda *a, **k: shown.append(a)
    win.run(wait=True)
    check("a bad probe value is refused with a message", shown and "0 and 5" in str(shown[-1]))
    win.destroy()
    top.destroy()
    root.destroy()

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
