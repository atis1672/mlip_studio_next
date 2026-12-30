"""Filling pores with molecules (Structure > Fill the Pores with Molecules, stage 63). The packing itself needs no display; the window
part is skipped without one."""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
import numpy as np
from ase import Atoms
from ase.geometry import find_mic
from core.reports.pores import radii_for
from core.structure import fill

results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (not cond and str(extra)) else ""))


def worst(atoms, n_host, m):
    """Smallest distance / van der Waals sum between atoms of different molecules or a molecule and the host, over all copies."""
    rad, best = radii_for(atoms.numbers), 9.0
    owner = np.array([-1] * n_host + [k // m for k in range(len(atoms) - n_host)])
    cell = np.array(atoms.cell)
    shifts = np.array([(a, b, c) for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1)]) @ cell
    frac = atoms.get_scaled_positions(wrap=True) @ cell
    # molecules are whole in the file: distances inside one are taken without copies, all others with them
    for i in range(n_host, len(atoms)):
        d = np.linalg.norm(frac[None] + shifts[:, None] - frac[i], axis=2).min(0)
        other = owner != owner[i]
        best = min(best, float((d[other] / (rad[other] + rad[i])).min()) if other.any() else 9.0)
    return best


box = Atoms("Ar", positions=[[0.0, 0.0, 0.0]], cell=[18.0] * 3, pbc=True)
for name in ("water", "co2", "ch4", "n2", "ar"):
    mol, label = fill.template(name)
    r = fill.fill(box, mol, seed=1)
    a = r["atoms"]
    m = len(mol)
    check(f"{label}: an open box is filled, no two atoms closer than {fill.CONTACT} of the van der Waals sum", r["n"] > 40 and r["full"] and worst(a, 1, m) >= fill.CONTACT - 1e-6, (r["n"], worst(a, 1, m)))
    d = [a.positions[1 + m * k: 1 + m * (k + 1)] for k in range(r["n"])]
    ref = np.linalg.norm(mol.positions[:, None] - mol.positions[None], axis=2)
    check(f"{label}: every molecule is whole and has its shape, the host comes first", all(np.allclose(np.linalg.norm(x[:, None] - x[None], axis=2), ref, atol=1e-6) for x in d)
          and a.get_chemical_symbols() == ["Ar"] + mol.get_chemical_symbols() * r["n"] and np.allclose(a.positions[0], 0))
w, _l = fill.template("water")
r = fill.fill(box, w, seed=1)
check("water packs to a density near the liquid's (0.7 to 1.1 g/cm3)", 0.7 < r["density_g_cm3"] < 1.1, r["density_g_cm3"])
check("mmol/g follows from the host's mass", abs(r["mmol_g"] - 1000 * r["n"] / 39.948) < 0.1)
half = fill.fill(box, w, 50, seed=1)
check("50 per cent is half of the capacity", half["capacity"] == r["capacity"] and half["n"] == round(r["capacity"] / 2))
check("the same seed gives the same structure, another one another", np.allclose(fill.fill(box, w, 50, seed=1)["atoms"].positions, half["atoms"].positions)
      and not np.array_equal(fill.fill(box, w, 50, seed=2)["atoms"].positions[:4], half["atoms"].positions[:4]))
seven = fill.fill(box, w, count=7)
check("a number: exactly that many, without looking for the capacity", seven["n"] == 7 and seven["capacity"] is None and not seven["full"])
lots = fill.fill(box, w, count=9999, seed=1)
check("more than fit: as many as fit, and that is said", lots["full"] and lots["n"] == lots["capacity"] < 9999)
up = fill.fill(box, w, seed=1, z_range=(0.5, 1.0))
z = up["atoms"].get_scaled_positions(wrap=False)[1:, 2].reshape(-1, 3).mean(1)
check("limits along c are kept by the centres", up["n"] > 10 and z.min() > 0.45 and z.max() < 1.05, (z.min(), z.max()))

# a small, skewed cell: the copies of a molecule count too
tri = Atoms("He", positions=[[0, 0, 0]], cell=[[7.0, 0, 0], [2.0, 6.8, 0], [1.0, 1.5, 7.2]], pbc=True)
c2, _l = fill.template("co2")
r = fill.fill(tri, c2, seed=3)
check("small skewed cell: distances to all copies are kept", r["n"] >= 3 and worst(r["atoms"], 1, 3) >= fill.CONTACT - 1e-6, (r["n"], worst(r["atoms"], 1, 3)))
own = np.array([(a, b, c) for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1) if (a, b, c) != (0, 0, 0)]) @ np.array(tri.cell)
mol_ok = all((np.linalg.norm(x[None, :, None] + own[:, None, None] - x[None, None], axis=3) >= fill.CONTACT * (radii_for(c2.numbers)[:, None] + radii_for(c2.numbers)[None]) - 1e-6).all()
             for x in r["atoms"].positions[1:].reshape(-1, 3, 3))
check("small skewed cell: a molecule does not run into its own copies", mol_ok)

# a hollow ball of atoms: closed to the outside
g = np.arange(400) + 0.5
phi, th = np.arccos(1 - 2 * g / 400), np.pi * (1 + 5 ** 0.5) * g
shell = 7.0 * np.c_[np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)] + 11.0
ball = Atoms(["C"] * 400, positions=shell, cell=[22.0] * 3, pbc=True)
ar, _l = fill.template("ar")
r = fill.fill(ball, ar, seed=1)
inside = np.linalg.norm(r["atoms"].positions[400:] - 11.0, axis=1) < 6.0
check("a pocket closed to the outside stays empty, and that is reported", r["n"] > 20 and not inside.any() and r["closed_pockets"], (r["n"], int(inside.sum()), r["closed_pockets"]))
from ase.build import bulk
r = fill.fill(bulk("Cu", cubic=True) * (2, 2, 2), w)
check("a dense crystal: nothing fits, no error", r["n"] == 0 and r["capacity"] == 0)
bad = 0
for args in ((Atoms("Ar"), w, 100), (box, w, 0), (box, w, 120)):
    try:
        fill.fill(*args)
    except ValueError:
        bad += 1
check("no cell, 0 % or 120 % are refused", bad == 3)

# ---- the window --------------------------------------------------------------------------------------------------------------
try:
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
except Exception as exc:
    print("window part skipped:", exc)
else:
    from ase.io import read, write
    from services.i18n import i18n
    from ui.workbench.fill_window import FillWindow

    tmp = Path(tempfile.mkdtemp())
    write(str(tmp / "kutu.cif"), box)
    seen = []

    class App:
        def load_structure(self, p):
            seen.append(p)

    for lang in ("tr", "en"):
        i18n.set_language(lang, persist=False)
        win = FillWindow(root, tmp, str(tmp / "kutu.cif"), app=App())
        root.update()
        win.percent_var.set("25")
        win.run(wait=True)
        root.update()
        n = win.result["n"]
        check(f"window ({lang}): 25 % placed, the numbers are written out", n == round(win.result["capacity"] / 4) and str(n) in win.info.get() and "mmol/g" in win.info.get()
              and ("," in win.info.get().split("mmol/g")[0]) == (lang == "tr"), win.info.get())
        p = win.save()
        b = read(str(p))
        check(f"window ({lang}): saved into Structures with whole molecules, loaded, never over an older file",
              p.exists() and seen[-1] == str(p) and len(b) == 1 + 3 * n and len(set(seen)) == len(seen) and max(b.get_distance(1, 2), b.get_distance(1, 3)) < 1.1)
        win.mol_var.set(i18n.t("c_molecule_file")); root.update()
        check(f"window ({lang}): the file row shows only for a molecule from a file", win.file_row.winfo_manager() == "grid")
        win.mol_var.set(i18n.t("c_molecule_co2")); root.update()
        win.mode_var.set("count"); win.count_var.set("3"); win._sync()
        win.run(wait=True)
        check(f"window ({lang}): a number of molecules", win.result["n"] == 3 and win.file_row.winfo_manager() == "")
        win.destroy()
    root.destroy()

print(f"\n{sum(ok for _, ok in results)}/{len(results)} passed")
sys.exit(0 if all(ok for _, ok in results) else 1)
