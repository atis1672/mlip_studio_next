"""Molecule sketcher (drawing, SMILES, hydrogens, 3D geometry, box / surface / void).

Drawing: atoms, bonds, groups and rings put together by clicks give the same molecules as their SMILES; valence mistakes name the
atom; charges, radicals, stereo centres and cis/trans bonds come out as drawn. Geometry: bond lengths against the G2 set of ASE
(MP2/6-31G*), including the small molecules RDKit's MMFF94 gets wrong without saying so (CO2, N2). Placing: vacuum, height, the atom
over the site, shortest distances, a void that is too small. Without RDKit: the program opens, the window says what to do.
Window part (needs a display): Structure > Molecule Sketcher, mouse and keys, placing, saving, both themes and languages.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import os, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (not cond and str(extra)) else ""))


def finish():
    bad = [n for n, ok in results if not ok]
    print(f"\n{len(results) - len(bad)}/{len(results)} checks passed")
    sys.exit(1 if bad else 0)


tmp = Path(tempfile.mkdtemp(prefix="molecule_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
os.environ["HOME"] = str(tmp / "home")

import numpy as np
from ase import Atoms
from ase.build import bulk, fcc111, molecule as g2, surface
from ase.data import covalent_radii
from ase.io import read, write
from core.structure import molecule as mo
from core.workflow.structure_kind import detect_structure_kind


def fails(key, fn):
    try:
        fn()
    except mo.MoleculeError as exc:
        return exc.key == key and exc
    return False


# ---- without RDKit -------------------------------------------------------------------------------------------------------
real = sys.modules.get("rdkit")
sys.modules["rdkit"] = None                                        # "import rdkit" now fails, as in an old interface environment
check("without RDKit: the module loads and says so", not mo.available() and fails("mb_e_rdkit", lambda: mo.from_smiles("C")))
if real is None:
    del sys.modules["rdkit"]
else:
    sys.modules["rdkit"] = real
HAVE = mo.available()
if not HAVE:
    print("SKIP chemistry checks: RDKit is not installed in this Python (it is in installer/requirements/gui.txt)")

smi = lambda s: mo.check(s).smiles  # noqa: E731
same = lambda s, text: smi(s) == mo.check(mo.from_smiles(text)).smiles  # noqa: E731
make = lambda text: mo.to_3d(mo.check(mo.from_smiles(text)))  # noqa: E731


def bonds(a):
    d, r = a.get_all_distances(), covalent_radii[a.numbers]
    s = a.get_chemical_symbols()
    return sorted((*sorted((s[i], s[j])), round(float(d[i, j]), 4)) for i in range(len(a)) for j in range(i) if d[i, j] < 1.25 * (r[i] + r[j]))


def chemistry():
    # -------- drawing
    s = mo.Sketch()
    a = s.add_atom("C", 0, 0)
    b = s.grow(a, "C")
    c = s.grow(b, "O")
    k = mo.check(s)
    p = s.xy()
    ang = np.degrees(np.arccos((p[a] - p[b]) @ (p[c] - p[b]) / mo.BOND ** 2))
    check("three clicks C, C, O: ethanol, hydrogens 3, 2, 1; a zigzag of 120 degrees", k.formula == "C2H6O" and k.hydrogens == [3, 2, 1] and abs(ang - 120) < 1e-6 and abs(k.mass - 46.07) < 0.01, (k.formula, k.hydrogens, ang, k.mass))
    s.click_bond(s.bonds[1], 1)
    check("a click on a bond that is single already: double (acetaldehyde); then triple is an error at the oxygen", same(s, "CC=O") and (s.click_bond(s.bonds[1], 3) or (e := fails("mb_e_valence", lambda: mo.check(s)))) and e.atoms == (c,) and e.kw["el"] == "O")
    check("undo and redo", s.undo() and same(s, "CC=O") and s.undo() and same(s, "CCO") and s.redo() and same(s, "CC=O") and not mo.Sketch().undo())
    s.delete_atom(a)
    check("an atom deleted: the numbers of the bonds follow", len(s.bonds) == 1 and same(s, "C=O"))
    s = mo.Sketch()
    s.add_piece("benzene")
    s.add_piece("cooh", atom=0)
    s.add_piece("cooh", atom=3)
    check("benzene and two COOH: terephthalic acid, the same as the ready H2BDC", same(s, mo.MOLECULES["bdc"]) and mo.check(s).formula == "C8H6O4")
    q = s.xy()
    d = np.linalg.norm(q[:, None] - q[None], axis=2)[np.triu_indices(len(q), 1)]
    check("the pieces do not overlap in the drawing", d.min() > 0.9 * mo.BOND, d.min())
    s = mo.Sketch()
    s.add_piece("benzene")
    s.fuse("benzene", s.bonds[0])
    n10 = same(s, "c1ccc2ccccc2c1")
    s = mo.Sketch()
    s.add_piece("benzene")
    s.fuse("pyrrole", s.bonds[0])
    ind = same(s, "c1ccc2[nH]ccc2c1") or same(s, "c1ccc2c[nH]cc2c1")
    s = mo.Sketch()
    s.add_piece("cyclohexane")
    s.fuse("benzene", s.bonds[0])
    check("a ring clicked onto a bond shares it: naphthalene, (iso)indole, tetralin", n10 and ind and same(s, "C1CCc2ccccc2C1"))
    s = mo.Sketch()
    s.add_piece("benzene")
    s.fuse("benzene", s.bonds[0])
    mid = next(b for b in s.bonds if len(s.neighbours(b.a)) == 3 and len(s.neighbours(b.b)) == 3)
    before = (smi(s), len(s.atoms), len(s._undo))
    check("a third ring on the shared bond is refused, the drawing stays", fails("mb_e_fuse", lambda: s.fuse("benzene", mid)) and before == (smi(s), len(s.atoms), len(s._undo)))
    s = mo.Sketch()
    for t in range(5):
        s.add_atom("N" if t == 0 else "C", np.cos(t * 1.2566) * 1.28, np.sin(t * 1.2566) * 1.28)
    for t in range(5):
        s.connect(t, (t + 1) % 5, 1.5)
    k = mo.check(s)
    check("five aromatic bonds drawn by hand with one N: pyrrole, the hydrogen of the N is found", same(s, "c1cc[nH]c1") and k.hydrogens[0] == 1, k.smiles)
    s.atoms[0].el = "C"
    check("aromatic bonds that cannot be (five carbons): said, with the atoms", (e := fails("mb_e_aromatic", lambda: mo.check(s))) and len(e.atoms) == 5)
    s = mo.Sketch()
    s.add_atom("C", 0, 0)
    s.add_atom("O", 5, 0)
    check("messages: empty, two parts, bad SMILES, too large, whole molecule on an atom", fails("mb_e_empty", lambda: mo.check(mo.Sketch())) and fails("mb_e_parts", lambda: mo.check(s)) and fails("mb_e_smiles", lambda: mo.from_smiles("C1CC"))
          and fails("mb_e_smiles_valence", lambda: mo.from_smiles("C(C)(C)(C)(C)C")) and fails("mb_e_smiles_empty", lambda: mo.from_smiles(" ")) and fails("mb_e_big", lambda: make("C" * 90)) and fails("mb_e_whole", lambda: s.add_piece("water", atom=0)))
    kept = ["C[C@H](N)C(=O)O", "C[C@@H](N)C(=O)O", "F/C=C/F", "F/C=C\\F", "[CH3]", "[OH]", "[OH-]", "[NH4+]", "[O]", "O=[N+]([O-])c1ccccc1", "[C-]#[O+]", "[H][H]", "c1ccc2[nH]ccc2c1", "CC(C)=O", "O=S(=O)(O)O", "C1CC2CCC1C2"]
    bad = []
    for text in kept:
        s = mo.from_smiles(text)
        one = smi(s)
        s.tidy()
        if one != mo.check(mo.from_smiles(one)).smiles or smi(s) != one:
            bad.append((text, one, smi(s)))
    check("SMILES -> drawing -> SMILES, also after Tidy up: hands, cis/trans, charges and radicals stay", not bad and same(mo.from_smiles(kept[0]), kept[0]) and smi(mo.from_smiles(kept[0])) != smi(mo.from_smiles(kept[1])), bad)
    vol = []
    for text in kept[:2]:
        a = make(text).atoms.positions                           # C, C*, N, C(=O): the sign of the triple product tells the hand
        vol.append(float(np.dot(a[0] - a[1], np.cross(a[2] - a[1], a[3] - a[1]))))
    check("L- and D-alanine are mirror images in 3D", vol[0] * vol[1] < 0 and abs(abs(vol[0]) - abs(vol[1])) < 0.3, vol)
    ff = [make(t).atoms.get_distance(0, 3) for t in kept[2:4]]
    check("trans and cis difluoroethene: F...F far and near", ff[0] > 3.4 and ff[1] < 3.0, ff)
    k = mo.check(mo.from_smiles("CC(N)C(=O)O"))
    check("an open stereocentre is reported, a radical and a charge are counted", k.open_centres == [1] and mo.check(mo.from_smiles("[CH3]")).unpaired == 1 and mo.check(mo.from_smiles("[OH-]")).charge == -1)
    s = mo.from_smiles("CO")
    s.set_hydrogens(1, 0)
    r = mo.check(s)
    s.set_charge(1, -1)
    check("methoxy: no hydrogen on O: a radical; with a charge of -1: closed shell", r.formula == "CH3O" and r.unpaired == 1 and mo.check(s).unpaired == 0 and mo.check(s).charge == -1)

    # -------- geometry against G2
    names = {"CH3CH2OH": "CCO", "C6H6": "c1ccccc1", "C2H4": "C=C", "C2H2": "C#C", "H2O": "O", "NH3": "N", "CH4": "C", "H2CO": "C=O", "HCOOH": "OC=O", "CH3OH": "CO", "HCN": "C#N", "C4H4NH": "c1cc[nH]c1",
             "C4H4O": "c1ccoc1", "C4H4S": "c1ccsc1", "C5H5N": "c1ccncc1", "CH3COOH": "CC(=O)O", "CH3SH": "CS", "CH3COCH3": "CC(C)=O", "CF4": "FC(F)(F)F", "SiH4": "[SiH4]", "CH3Cl": "CCl", "C3H8": "CCC",
             "CH3NO2": "C[N+](=O)[O-]", "H2O2": "OO", "PH3": "P", "SiF4": "F[Si](F)(F)F", "Cl2": "ClCl", "CH3": "[CH3]", "OH": "[OH]"}
    worst, bad = 0.0, []
    for n, text in names.items():
        m = make(text)
        x, y = bonds(m.atoms), bonds(g2(n))
        if [t[:2] for t in x] != [t[:2] for t in y] or not m.converged or m.field != "MMFF94":
            bad.append((n, m.field, x))
            continue
        worst = max(worst, max(abs(i[2] - j[2]) for i, j in zip(x, y)))
    check(f"{len(names)} molecules: every bond within 0.03 Å of the G2 geometry", not bad and worst < 0.03, (worst, bad))
    small = {text: make(text) for text in mo.G2}
    check("small molecules MMFF94 has no numbers for take the G2 geometry: CO2 1.18, N2 1.13 Å, not a single-bond length",
          all(m.field == "G2" for m in small.values()) and abs(bonds(small["O=C=O"].atoms)[0][2] - 1.179) < 2e-3 and abs(bonds(small["N#N"].atoms)[0][2] - 1.130) < 2e-3, {k: m.field for k, m in small.items()})
    m = small["[N-]=[N+]=O"].atoms
    check("the G2 geometry keeps the order of the drawn atoms: N-N-O has the N in the middle", m.get_chemical_symbols() == ["N", "N", "O"] and m.get_distance(0, 2) > 2.2 > 1.3 > m.get_distance(1, 2))
    m = make("[N-]=[N+]=[N-]")
    check("another guessed multiple bond (azide): UFF, about 1.2 Å instead of 1.46", m.field == "UFF" and all(1.1 < b[2] < 1.3 for b in bonds(m.atoms)), (m.field, bonds(m.atoms)))
    bad = []
    for key in mo.PIECES:
        s = mo.Sketch()
        s.add_piece(key)
        m = mo.to_3d(mo.check(s))
        if m.field not in ("MMFF94", "G2") or not m.converged or len(bonds(m.atoms)) < len(m.atoms) - 1 or m.atoms.get_chemical_formula() != Atoms(mo.check(s).formula.replace("-", "")).get_chemical_formula():
            bad.append((key, m.field, mo.check(s).formula))
    check(f"all {len(mo.PIECES)} ready pieces give a clean 3D molecule", not bad, bad)
    x, y = make(mo.MOLECULES["bpdc"]), make(mo.MOLECULES["bpdc"])
    check("the same drawing gives the same geometry again; a flexible molecule is tried in several shapes", np.allclose(x.atoms.positions, y.atoms.positions) and x.conformers > 1)
    m = make("[Cu]")
    n = mo.to_3d(mo.check(mo.from_smiles("[Cu]Cl")))
    check("elements no force field knows are still built", len(m.atoms) == 1 and len(n.atoms) == 2 and n.field in ("", "UFF"))

    # -------- placing
    bdc, water = make(mo.MOLECULES["bdc"]).atoms, make("O").atoms
    q = mo.in_box(bdc, 12)
    f = q.atoms.get_scaled_positions(wrap=False)
    gap = q.atoms.cell.lengths() - np.ptp(q.atoms.positions, axis=0)
    check("box: 12 Å between the copies on every axis, the molecule in the middle and unchanged, seen as a molecule", np.allclose(gap, 12) and np.allclose((f.min(axis=0) + f.max(axis=0)) / 2, 0.5)
          and np.allclose(q.atoms.get_all_distances(), bdc.get_all_distances()) and detect_structure_kind(q.atoms)[0] == "molecule" and fails("mb_e_vacuum", lambda: mo.in_box(bdc, 0)))
    slab = fcc111("Cu", (3, 3, 3), vacuum=12.0, periodic=True)
    topz = slab.positions[:, 2].max()
    q = mo.on_surface(slab, bdc, 3.0, (), None, 0, (2, 2))
    mol = q.atoms.positions[q.n_host:]
    check("surface: lying flat 3 Å above the top layer, slab atoms unmoved", q.n_host == 108 and abs(mol[:, 2].min() - q.atoms.positions[:108, 2].max() - 3.0) < 1e-6 and np.ptp(mol[:, 2]) < 1.0
          and np.allclose(np.sort(q.atoms.positions[:27, 2]), np.sort(slab.positions[:, 2])) and detect_structure_kind(q.atoms) == ("slab", 2), (np.ptp(mol[:, 2]),))
    tops = [i for i in range(27) if slab.positions[i, 2] > topz - 0.1]
    q = mo.on_surface(slab, water, 2.0, (tops[4],), 0)
    o = q.atoms.positions[27]
    check("surface: the chosen atom points down and stands over the chosen slab atom; contact and height are right", np.allclose(o[:2], slab.positions[tops[4], :2], atol=1e-6) and abs(o[2] - topz - 2.0) < 1e-6
          and q.contact[:2] == ("Cu", "O") and abs(q.contact[2] - 2.0) < 1e-6 and (q.atoms.positions[28:, 2] > o[2]).all(), (o, q.contact))
    a, b = mo.on_surface(slab, bdc, 3, (), None, 0, (2, 2)), mo.on_surface(slab, bdc, 3, (), None, 90, (2, 2))
    va, vb = (x.atoms.positions[108 + 1] - x.atoms.positions[108 + 9] for x in (a, b))
    check("surface: turning by 90 degrees turns the molecule about the normal", abs(va[:2] @ vb[:2]) < 1e-6 * np.linalg.norm(va) * np.linalg.norm(vb) + 1e-6 and abs(va[2] - vb[2]) < 1e-9)
    edge = sorted(tops, key=lambda i: slab.positions[i, 0])
    near = [edge[0], edge[-1]]
    q = mo.on_surface(slab, make("[Cu]").atoms, 2.0, near)
    d = q.atoms.get_distances(27, near, mic=True)
    check("surface: the middle of two atoms is taken across the cell's edge", abs(d[0] - d[1]) < 1e-6 and d[0] <= slab.get_distance(*near, mic=True), d)
    low = slab.copy()
    low.positions[:, 2] -= 13.5                                       # the slab now lies across the cell's bottom
    low.wrap()
    q2 = mo.on_surface(low, water, 2.0, (), 0)
    check("surface: a slab that lies across the cell's bottom works the same", abs(q2.contact[2] - mo.on_surface(slab, water, 2.0, (), 0).contact[2]) < 1e-6 and detect_structure_kind(q2.atoms)[0] == "slab")
    ti = bulk("Ti", "hcp", a=2.95, c=4.68)
    tilt = surface(ti, (1, 0, 1), 6, periodic=True)
    tilt.center(vacuum=10, axis=2)
    q3 = mo.on_surface(tilt, water, 2.2, (int(np.argmax(tilt.positions[:, 2])),), 0, repeat=(2, 2))
    check("surface: a stepped (101) face", abs(q3.contact[2] - 2.2) < 1e-6 or q3.contact[2] < 2.2, q3.contact)
    check("surface: too low is noticed, copies and the vacuum left are measured", mo.touching(mo.on_surface(slab, bdc, 0.8, (), None, 0, (2, 2)).contact) and not mo.touching(a.contact)
          and mo.on_surface(slab, bdc, 3).image < 2.5 < a.image and 15 < a.gap < 24, (a.image, a.gap, mo.on_surface(slab, bdc, 3).image))
    cu = bulk("Cu", "fcc", a=3.61, cubic=True)
    check("surface: messages for no structure, a crystal, a wrong height", fails("mb_e_no_host", lambda: mo.on_surface(None, water)) and fails("mb_e_not_slab", lambda: mo.on_surface(cu, water)) and fails("mb_e_height", lambda: mo.on_surface(slab, water, 0)))
    host = cu.repeat((5, 5, 5))
    centre = host.positions[int(np.argmin(np.linalg.norm(host.positions - host.cell.array.sum(axis=0) * 0.5, axis=1)))].copy()
    del host[[i for i in range(len(host)) if np.linalg.norm(host.positions[i] - centre) < 6.0]]
    q = mo.in_void(host, make("CCO").atoms)
    in_it = np.linalg.norm(q.atoms.positions[q.n_host:] - centre, axis=1).max()
    check("void: ethanol goes into the cavity cut into copper, with room on all sides", in_it < 5.0 and q.contact[2] > 2.2 and not mo.touching(q.contact) and 2.5 < q.void < 6.5 and len(q.atoms) == len(host) + 9, (in_it, q.contact, q.void))
    q2 = mo.in_void(host, make("CCO").atoms)
    check("void: the same again gives the same place", np.allclose(q.atoms.positions, q2.atoms.positions))
    check("void: messages for too small a void, a slab, and a molecule that would touch its own copy", fails("mb_e_nofit", lambda: mo.in_void(cu.repeat((4, 4, 4)), make("c1ccccc1").atoms)) and fails("mb_e_use_surface", lambda: mo.in_void(slab, water))
          and (fails("mb_e_copy", lambda: mo.in_void(cu, bdc)) or fails("mb_e_nofit", lambda: mo.in_void(cu, bdc))))
    p1, p2 = mo.save(q, tmp / "S", "Cu+C2H6O"), mo.save(q, tmp / "S", "Cu+C2H6O")
    check("saved as a new CIF each time and read back whole", p1.name == "Cu+C2H6O.cif" and p2.name == "Cu+C2H6O_2.cif" and len(read(p1)) == len(q.atoms))
    from core.bundle_test import run
    check("the test of the packaged program (--bundletest) passes here", run() == 0)


if HAVE:
    chemistry()

from services.i18n import i18n, strings
src = "".join((ROOT / f).read_text(encoding="utf-8") for f in ("core/structure/molecule.py", "ui/workbench/molecule_window.py", "ui/viewer/sketch_canvas.py"))
import re
used = set(re.findall(r'"(mb_[a-z0-9_]+[a-z0-9])"', src)) | {f"mb_m_{k}" for k in mo.MOLECULES} | {f"mb_r_{k}" for k in mo.RINGS} | {f"mb_{x}_{k}" for x in ("p", "note") for k in ("box", "surface", "void")} \
    | {"mb_" + k for k in ("undo", "redo", "tidy", "fit", "clear")}
have = set(strings.MOLECULE_STRINGS)
check("every text of the sketcher exists in both languages, none is left over", used == have and all(v.get("tr") and v.get("en") for v in strings.MOLECULE_STRINGS.values()), (used - have, have - used))
pin = [ln for ln in (ROOT / "installer/requirements/gui.txt").read_text(encoding="utf-8").splitlines() if ln.startswith("rdkit")]
others = [p.name for p in (ROOT / "installer/requirements").glob("*.txt") if p.name != "gui.txt" and "rdkit" in p.read_text(encoding="utf-8")]
spec = (ROOT / "packaging/mlip_studio.spec").read_text(encoding="utf-8")
check("RDKit is pinned in the interface environment only, its libraries go into the package", len(pin) == 1 and "==" in pin[0] and not others and 'collect_delvewheel_libs_directory("rdkit"' in spec, (pin, others))

# ---- window ------------------------------------------------------------------------------------------------------------
try:
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
    if os.environ.get("MLIP_TEST_SCALE"):                          # e.g. 1.25: how a Windows screen at 125 % lays the window out
        root.tk.call("tk", "scaling", 1.3333 * float(os.environ["MLIP_TEST_SCALE"]))
except Exception as exc:
    print(f"SKIP window checks: no display ({exc})")
    finish()
from ui import theme
from ui.workbench.workbench_window import MaterialsWorkbenchApp
from ui_audit import audit, dark_patches, dark_texts, light_patches, low_contrast


def settle(ms=300):
    end = time.time() + ms / 1000
    while time.time() < end:
        root.update()
        time.sleep(0.02)


i18n.set_language("tr", persist=False)
theme.set_mode("light")
top = tk.Toplevel(root)
top.geometry("1200x760+0+0")
app = MaterialsWorkbenchApp(top)
settle(400)
sys.modules["rdkit"] = None
win = app.open_molecule()
settle(300)
win.load_smiles("CCO")
win.load_molecule(0)
win.tidy()
win.sketch.click(200, 200)
settle(500)
check("window without RDKit: opens, says to run Install.bat, nothing can be saved", "Install.bat" in win.msg["text"] and win.save() is None and str(win.b_save["state"]) == "disabled", win.msg["text"])
cut = audit(win)
check("window without RDKit: nothing cut off", not cut, cut)
win.close()
app._last_sketch = None
if real is None:
    del sys.modules["rdkit"]
else:
    sys.modules["rdkit"] = real
if not HAVE:
    finish()
view_file = app.viewer_3d._SETTINGS_FILE
before = view_file.read_text(encoding="utf-8") if view_file.exists() else None
win = app.open_molecule()
settle(300)
s = win.sketch
check("Structure > Molecule Sketcher opens once; empty: a hint and nothing to save", app.open_molecule() is win and str(win.b_save["state"]) == "disabled" and "SMILES" in win.msg["text"], win.msg["text"])


def at(i):
    return tuple(int(round(v)) for v in s.to_screen(s.sketch.atoms[i].x, s.sketch.atoms[i].y))


def mouse(*pts):
    """Press at the first point, move over the others, release at the last."""
    s.event_generate("<ButtonPress-1>", x=pts[0][0], y=pts[0][1])
    for x, y in pts[1:]:
        s.event_generate("<B1-Motion>", x=x, y=y, state=0x100)
    s.event_generate("<ButtonRelease-1>", x=pts[-1][0], y=pts[-1][1])
    root.update()


w, h = s.winfo_width(), s.winfo_height()
mouse((w // 2, h // 2))
mouse(at(0))
settle(500)
check("mouse: a click, a click on the atom: ethane with its hydrogens in 3D", win.checked.formula == "C2H6" and len(win.viewer.coords) == 8 and "8 atom" in win.info["text"], win.info["text"])
win.tool_var.set("el:O")
x, y = at(1)
mouse((x, y), (x + 20, y), (x + 60, y + 2))
check("mouse: dragging from an atom to an empty place: a new O at a 30 degree step", [a.el for a in s.sketch.atoms] == ["C", "C", "O"] and abs(s.sketch.atoms[2].y - s.sketch.atoms[1].y) < 1e-6)
win.order_var.set("2")
b = s.sketch.bond(1, 2)
(x1, y1), (x2, y2) = at(1), at(2)
mouse(((x1 + x2) // 2, (y1 + y2) // 2))
settle(500)
check("mouse: the double bond chosen and the bond clicked: acetaldehyde", b.order == 2 and win.checked.smiles == "CC=O", win.checked and win.checked.smiles)
s.focus_force()
s.event_generate("<Key>", keysym="n")
s.event_generate("<Key>", keysym="1")
settle(100)
check("keys: n chooses nitrogen, 1 the single bond", win.tool_var.get() == "el:N" and win.order_var.get() == "1" and s.order == 1, (win.tool_var.get(), win.order_var.get()))
mouse(at(0))
settle(500)
check("a click on another element changes it: formamide", win.checked.smiles == "NC=O", win.checked.smiles)
win.order_var.set("3")
b = s.sketch.bond(1, 2)
(x1, y1), (x2, y2) = at(1), at(2)
mouse(((x1 + x2) // 2, (y1 + y2) // 2))
settle(500)
check("too many bonds: the atom is marked red and named, nothing old stays on the screen", s.bad and "bağı fazla" in win.msg["text"] and not win.viewer.coords and win.placed is None and str(win.b_save["state"]) == "disabled", win.msg["text"])
s.event_generate("<Control-z>")
settle(500)
check("Ctrl+Z: back to formamide", win.checked and win.checked.smiles == "NC=O")
win.tool_var.set("erase")
mouse(at(2))
win.tool_var.set("piece:benzene")
mouse(at(1))
settle(500)
check("erase, then a ring clicked onto an atom: benzylamine", win.checked.smiles == "NCc1ccccc1", win.checked.smiles)
m = s.menu_for(("atom", 0))
lab = [m.entrycget(k, "label") for k in range(m.index("end") + 1) if m.type(k) != "separator"]
m.invoke(0)
settle(500)
check("right click on an atom: charge, hydrogens, the atom that faces the surface, delete; charge +1 warns", "Yüzeye bu atom baksın" in lab and "Sil" in lab and win.checked.charge == 1 and "yükü +1" in win.warn["text"], (lab, win.warn["text"]))
m = s.menu_for(("bond", s.sketch.bonds[0]))
check("right click on a bond: the four orders, wedge, delete", m.index("end") >= 7)
win.other_var.set("se")
check("another element typed: it is the tool", win.tool_var.get() == "el:Se" and s.tool == "el:Se")
win.smiles_var.set("CC(N)C(=O)O")
win.b_smiles.invoke()
settle(300)
check("SMILES typed: drawn, with the note about the open stereocentre", win.checked.formula == "C3H7NO2" and "stereo" in win.warn["text"], win.warn["text"])
win.tool_var.set("move")
x, y = at(0)
old = s.sketch.xy()[0]
mouse((x, y), (x + 15, y + 9), (x + 30, y + 12))
settle(500)
check("Move: the atom goes with the mouse, the molecule stays the same", np.linalg.norm(s.sketch.xy()[0] - old) > 0.3 and win.checked.formula == "C3H7NO2")
win.load_molecule(list(mo.MOLECULES).index("co2"))
settle(300)
check("CO2 from the list: the box is 15 Å larger than the molecule, named CO2", win.name_var.get() == "CO2" and abs(max(win.placed.atoms.cell.lengths()) - 15 - 2 * 1.179) < 0.01 and "G2" in win.msg["text"], win.msg["text"])
p1 = win.save()
settle(300)
check("Save and load: a new CIF in Structures, active in the Workbench", p1.parent == Path(app.project.project_dir) / "Structures" and app.active_structure_id == "CO2" and app.structures["CO2"]["atoms"] == 3, p1)
write(tmp / "Cu111.cif", fcc111("Cu", (3, 3, 3), vacuum=12.0, periodic=True))
app.load_structure(str(tmp / "Cu111.cif"))
win.place_var.set("surface")
win.host_var.set("Cu111")
settle(600)
check("on a surface: the loaded slab with the molecule, named after both", win.placed and win.placed.n_host == 27 and len(win.viewer.atoms) == 30 and win.name_var.get() == "Cu111+CO2", (win.msg["text"], win.name_var.get()))
tops = [i for i, z in enumerate(win.placed.atoms.positions[:27, 2]) if z > win.placed.atoms.positions[:27, 2].max() - 0.1]
win.use_site()
none = win.msg["text"]
win.viewer.toggle_select(win.viewer.disp_origin.index(tops[0]))
win.b_site.invoke()
settle(300)
mid = win.placed.atoms.positions[27:].mean(axis=0)
check("above the selected atom: the molecule moves over it; without a selection it says what to do", "tıklayın" in none and np.allclose(mid[:2], win.placed.atoms.positions[tops[0], :2], atol=0.01) and f"Cu{tops[0] + 1}" in win.note["text"], (none, win.note["text"]))
s.set_anchor(0)
settle(500)
check("the atom that faces the surface: CO2 stands on its O", np.ptp(win.placed.atoms.positions[27:, 2]) > 2.3)
win.height_var.set("abc")
settle(500)
check("a wrong height: said, the molecule itself stays in view", "Yükseklik" in win.msg["text"] and len(win.viewer.coords) == 3 and win.placed is None, win.msg["text"])
win.height_var.set("2,5")
settle(500)
check("a decimal comma works", win.placed is not None)
win.place_var.set("void")
settle(600)
check("the slab chosen for a void: said what to use instead", "yüzeyin üstü" in win.msg["text"], win.msg["text"])
host = bulk("Cu", "fcc", a=3.61, cubic=True).repeat((4, 4, 4))
c0 = host.positions[100].copy()
del host[[i for i in range(len(host)) if np.linalg.norm(host.positions[i] - c0) < 5.6]]
write(tmp / "Cu_void.cif", host)
app.load_structure(str(tmp / "Cu_void.cif"))
win._hosts()
win.host_var.set("Cu_void")
settle(1200)
check("in a void: placed, the diameter of the void is shown", win.placed and win.placed.void and "çapı" in win.msg["text"], win.msg["text"])
drawing = win.checked.smiles
win.close()
win = app.open_molecule()
settle(600)
check("closed and opened again: the drawing is still there", win.checked and win.checked.smiles == drawing)
win.clear()
empty = win.checked is None and not win.viewer.coords
win.tools["undo"].invoke()
settle(500)
check("Clear and Undo", empty and win.checked.smiles == drawing)
for mode in ("light", "dark"):
    app.set_theme(mode)
    for lang in ("tr", "en"):
        i18n.set_language(lang, persist=False)
        win.close()
        win = app.open_molecule()
        win.geometry("{}x{}+0+0".format(*win.minsize()))
        win.load_molecule(1)
        out = []
        for place in ("box", "surface", "void"):
            win.place_var.set(place)
            win.host_var.set("Cu111" if place == "surface" else "Cu_void")
            win.refresh()
            settle(400)
            out += [(place, x) for x in audit(win)[:3]]
            out += [(place, x) for x in ((light_patches(win) + dark_texts(win) if mode == "dark" else dark_patches(win)) + low_contrast(win))[:3]]
        check(f"[{mode}, {lang}] smallest window, all three places: nothing cut off, colours of the theme", not out, out[:5])
i18n.set_language("tr", persist=False)
check("the preview does not change the main 3D view's settings", (view_file.read_text(encoding="utf-8") if view_file.exists() else None) == before)
win.close()
check("closed: the window can be opened again", "molecule" not in app._popup_windows and app.open_molecule().winfo_exists())
finish()
