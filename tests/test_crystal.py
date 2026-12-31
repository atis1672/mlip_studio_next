"""Crystal builder (space group, cell, asymmetric unit) and Materials Studio .xsd files with symmetry.

Builder: all 530 settings of the 230 space groups give the right number of copies of a general position, and spglib finds the
same group again in the built atoms; seven published structures (anatase, rutile, a cubic and an orthorhombic perovskite, NaCl,
wurtzite, corundum) have the atom counts, bond lengths and densities that follow from the published cells, and equal what
ase.spacegroup.crystal builds; the anatase origin trap, special positions, primitive cells, symbols, numbers and messages.
.xsd: files written here in the layout of Materials Studio (families, picture copies, face centring) give the whole cell, and the
copy of the reader in the worker is the same.
Window part (needs a display): Structure > Crystal Builder, typing, an example, warnings, saving twice.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import math, os, subprocess, sys, tempfile, time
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


tmp = Path(tempfile.mkdtemp(prefix="crystal_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
os.environ["HOME"] = str(tmp / "home")

import numpy as np
from ase.io import read, write
from ase.neighborlist import neighbor_list
from ase.spacegroup import crystal as ase_crystal
from core.structure import crystal as cr
from core.structure import ms_files

def fails(key, fn):
    try:
        fn()
    except cr.CrystalError as exc:
        return exc.key == key
    return False


try:
    import spglib  # noqa: F401
except ImportError:
    check("without spglib the builder says what to install", fails("cb_e_spglib", lambda: cr.find_settings("141")))
    print("SKIP: spglib is not installed in this Python (it is in installer/requirements/gui.txt)")
    finish()


def example(key, kind="conventional", rep=(1, 1, 1)):
    e = next(x for x in cr.EXAMPLES if x.key == key)
    return cr.build(cr.example_setting(e), e.cell, [cr.Site(s[0], *(cr.number(q) for q in s[1:])) for s in e.sites], kind, rep)


# ---- every setting -------------------------------------------------------------------------------------------------
CELL = {"a": 9.1, "b": 10.3, "c": 11.9, "alpha": 83.0, "beta": 97.0, "gamma": 101.0}
FACTOR = {"P": 1, "A": 2, "B": 2, "C": 2, "I": 2, "F": 4, "R": 3}
n_bad, g_bad, p_bad = [], [], []
for s in cr.settings():
    v = dict(CELL, alpha=77.0) if s.choice == "R" else CELL
    c = cr.build(s, v, [cr.Site("Si", 0.113, 0.207, 0.341), cr.Site("O", 0.052, 0.387, 0.171)])
    if c.multiplicity != [len(cr.operations(s.hall)[0])] * 2:
        n_bad.append((s.hall, c.multiplicity))
    if cr.found_group(c.atoms, 1e-4)[1] != s.number:
        g_bad.append((s.hall, s.symbol, cr.found_group(c.atoms, 1e-4)))
    q = cr.primitive(c.atoms, s.centring)
    if len(q) * FACTOR[s.centring] != len(c.atoms) or abs(q.get_volume() * FACTOR[s.centring] / c.atoms.get_volume() - 1) > 1e-9:
        p_bad.append((s.hall, s.symbol, len(q), len(c.atoms)))
check("530 settings: 230 groups", len(cr.settings()) == 530 and {s.number for s in cr.settings()} == set(range(1, 231)))
check("every setting: a general position has as many copies as the group has operations", not n_bad, n_bad[:3])
check("every setting: spglib finds the same space group in the built atoms", not g_bad, g_bad[:5])
check("every setting: primitive cell = conventional / centring (atoms and volume)", not p_bad, p_bad[:5])

# ---- published structures ------------------------------------------------------------------------------------------
# atoms in the conventional and primitive cell, bond (pair, neighbours, Å from the published cell), g/cm³ from cell and atomic masses
u = 0.20806
KNOWN = {
    "anatase": (12, 6, 141, [("Ti", "O", 4, math.hypot(3.7845 / 2, (0.25 - u) * 9.5143)), ("Ti", "O", 2, u * 9.5143)]),
    "rutile": (6, 6, 136, [("Ti", "O", 2, 0.30478 * math.sqrt(2) * 4.5937), ("Ti", "O", 4, math.hypot((0.5 - 0.30478) * math.sqrt(2) * 4.5937, 2.9587 / 2))]),
    "srtio3": (5, 5, 221, [("Ti", "O", 6, 3.90528 / 2), ("Sr", "O", 12, 3.90528 / math.sqrt(2))]),
    "catio3": (20, 20, 62, None),
    "nacl": (8, 2, 225, [("Na", "Cl", 6, 5.6401 / 2)]),
    "zno": (4, 4, 186, [("Zn", "O", 1, 0.3821 * 5.2068), ("Zn", "O", 3, math.hypot(3.2494 / math.sqrt(3), (0.5 - 0.3821) * 5.2068))]),
    "al2o3": (30, 10, 167, None),
}
for key, (n, np_, group, bonds) in KNOWN.items():
    e = next(x for x in cr.EXAMPLES if x.key == key)
    c, q = example(key), example(key, "primitive")
    a = c.atoms
    check(f"{key}: {n} atoms ({np_} in the primitive cell), space group {group} found again in both",
          (len(a), len(q.atoms)) == (n, np_) and cr.found_group(a)[1] == group and cr.found_group(q.atoms)[1] == group,
          (len(a), len(q.atoms), cr.found_group(a), cr.found_group(q.atoms)))
    check(f"{key}: no warning", not c.contacts and not c.moved and c.other_origin is None, (c.contacts, c.moved, c.other_origin))
    if bonds:
        i, j, d = neighbor_list("ijd", a, 3.2)
        sym = np.array(a.get_chemical_symbols())
        first = {x: list(sym).index(x) for x, _y, _n, _d in bonds}
        got = [(int(np.sum((i == first[x]) & (sym[j] == y) & (abs(d - r) < 5e-4))), m) for x, y, m, r in bonds]
        check(f"{key}: neighbours and bond lengths of the published cell", all(g == m for g, m in got), got)
    s = cr.example_setting(e)
    if key != "catio3":                                   # ASE's tables hold only the standard axes of group 62
        ref = ase_crystal([x[0] for x in e.sites], basis=[[cr.number(q_) for q_ in x[1:]] for x in e.sites], spacegroup=e.group,
                          setting=2 if e.choice == "2" else 1, cellpar=c.cellpar)
        i1, i2 = [sorted(zip(x.get_chemical_symbols(), map(tuple, np.round(x.get_scaled_positions() % 1.0 % 0.99999, 4)))) for x in (a, ref)]
        check(f"{key}: the same atoms as ase.spacegroup.crystal", i1 == i2 and np.allclose(a.cell, ref.cell), s)
ct = example("catio3").atoms
i, j, d = neighbor_list("ijd", ct, 2.3)
sym = np.array(ct.get_chemical_symbols())
ti = [k for k in range(20) if sym[k] == "Ti"]
check("catio3 (Pbnm axes): every Ti has 6 O between 1.94 and 1.98 Å", all(((i == k) & (sym[j] == "O")).sum() == 6 for k in ti)
      and 1.94 < d[np.isin(i, ti)].min() and d[np.isin(i, ti)].max() < 1.98, d[np.isin(i, ti)])
check("densities: anatase 3.89, rutile 4.25, NaCl 2.16 g/cm³", [round(cr.density(example(k).atoms), 2) for k in ("anatase", "rutile", "nacl")] == [3.89, 4.25, 2.16])

# ---- traps -----------------------------------------------------------------------------------------------------------
TIO2 = [cr.Site("Ti", 0, 0, 0), cr.Site("O", 0, 0, u)]
o1, o2 = (next(x for x in cr.settings() if x.number == 141 and x.choice == k) for k in "12")
cell = {"a": 3.7845, "c": 9.5143}
w = cr.build(o2, cell, TIO2)
check("anatase with origin 1 coordinates in origin 2: 24 atoms, too close, and the hint names origin 1 with 12",
      len(w.atoms) == 24 and w.contacts and w.other_origin == ("1", 12), (len(w.atoms), w.contacts, w.other_origin))
r2 = cr.build(o2, cell, [cr.Site("Ti", 0, 0.75, 0.125), cr.Site("O", 0, 0.75, 0.125 + u)])
dist = lambda a: np.sort(neighbor_list("d", a, 4.0))  # noqa: E731
check("anatase written for origin 2 is the same crystal as in origin 1", len(r2.atoms) == 12 and np.allclose(dist(r2.atoms), dist(example("anatase").atoms)))
r2 = cr.build(o1, cell, [cr.Site("Ti", 0, 0.75, 0.125), cr.Site("O", 0, 0.75, 0.125 + u)])
check("... and origin 2 coordinates in origin 1 give the hint too", r2.other_origin == ("2", 12), (len(r2.atoms), r2.other_origin))
zn = cr.find_settings("P63mc")[0]
z = cr.build(zn, {"a": 3.2494, "c": 5.2068}, [cr.Site("Zn", 0.333, 0.667, 0), cr.Site("O", 0.3333, 0.6667, 0.3821)])
check("0.333 for 1/3: moved onto the special position (4 atoms, not 12), and told", len(z.atoms) == 4 and [k for k, _d in z.moved] == [0, 1]
      and np.allclose(dist(z.atoms), dist(example("zno").atoms), atol=1e-6), (len(z.atoms), z.moved))
g = cr.build(cr.find_settings("Pm-3m")[0], {"a": 6.0}, [cr.Site("Si", 0.02, 0.0, 0.0)])
check("an atom 0.12 Å off a special position stays there (6 copies) and the overlap is a warning", g.multiplicity == [6] and g.contacts, (g.multiplicity, g.moved))
p1 = cr.build(cr.find_settings("P1")[0], {"a": 5, "b": 6, "c": 7, "alpha": 80, "beta": 95, "gamma": 105}, [cr.Site("Fe", 0.1, 0.2, 0.3)])
check("P1: one atom, all six cell values used", len(p1.atoms) == 1 and np.allclose(p1.atoms.cell.cellpar(), [5, 6, 7, 80, 95, 105]))
sup = example("anatase", rep=(3, 3, 2))
check("supercell 3x3x2 of anatase: 216 atoms, cell multiplied", len(sup.atoms) == 216 and np.allclose(sup.atoms.cell.lengths(), [3 * 3.7845, 3 * 3.7845, 2 * 9.5143]) and len(sup.unit) == 12)

# ---- symbols, free parameters, numbers ------------------------------------------------------------------------------
first = lambda s: (cr.find_settings(s)[0].number, cr.find_settings(s)[0].choice)  # noqa: E731
want = {"141": (141, "2"), "I41/amd": (141, "2"), "I4_1/amd:1": (141, "1"), "i 41/amd": (141, "2"), "Fm3m": (225, ""), "Fm-3m": (225, ""), "FM-3M": (225, ""), "Fd-3m:2": (227, "2"), "Ia3d": (230, ""),
        "Pbnm": (62, "cab"), "Pnma": (62, ""), "P21/n": (14, "b2"), "P2_1/c": (14, "b1"), "P 1 21/c 1": (14, "b1"), "P63/mmc": (194, ""), "R-3c": (167, "H"), "R-3m:R": (166, "R"), "P3221": (154, ""),
        "Cmca": (64, ""), "Cmce": (64, ""), "P-43m": (215, ""), "C2/m": (12, "b1")}
got = {k: first(k) for k in want}
check(f"{len(want)} ways to write a group are understood", got == want, {k: v for k, v in got.items() if v != want[k]})
check("unknown or missing group: a clear message", fails("cb_e_sg", lambda: cr.find_settings("Q23")) and fails("cb_e_sg", lambda: cr.find_settings("231"))
      and fails("cb_e_sg", lambda: cr.find_settings("0")) and fails("cb_e_sg_empty", lambda: cr.find_settings(" ")))
fp = lambda s: cr.free_parameters(cr.find_settings(s)[0])  # noqa: E731
check("free cell values: cubic a; tetragonal and hexagonal a, c; rhombohedral axes a, alpha; monoclinic with its own angle",
      fp("225") == ("a",) and fp("141") == ("a", "c") and fp("186") == ("a", "c") and fp("R-3c:R") == ("a", "alpha") and fp("P21/n") == ("a", "b", "c", "beta") and fp("P112") == ("a", "b", "c", "gamma") and len(fp("2")) == 6)
rh = cr.build(cr.find_settings("R-3c:R")[0], {"a": 5.12843, "alpha": 55.2849}, [cr.Site("Al", 0.35216, 0.35216, 0.35216), cr.Site("O", 0.25 + 0.30624, 0.25 - 0.30624, 0.25)])
check("corundum with rhombohedral axes: 10 atoms, the bonds of the hexagonal description", len(rh.atoms) == 10
      and np.allclose(np.sort(neighbor_list("d", rh.atoms, 2.1)), np.sort(neighbor_list("d", example("al2o3", "primitive").atoms, 2.1)), atol=2e-3), rh.multiplicity)
check("numbers: 0,208 · 1/3 · -1/4 · .5; not: 'x', '1/0', empty", [round(cr.number(q), 6) for q in ("0,208", "1/3", "-1/4", ".5")] == [0.208, 0.333333, -0.25, 0.5]
      and all(fails("cb_e_number", lambda q=q: cr.number(q)) for q in ("x", "1/0", "", "nan")))
check("pasted lines: plain, CIF loop with labels, occupancy and uncertainty, decimal commas",
      cr.parse_sites("Ti 0 0 0\nO 0 0 0.208\n") == [("Ti", "0", "0", "0"), ("O", "0", "0", "0.208")]
      and cr.parse_sites("loop_\n_atom_site_label\nTi1 Ti 0.0000 0.7500 0.1250 1.0\nO1 O2- 0.0 0.75 0.33306(5) 1.0 Uiso 0.01") == [("Ti", "0.0000", "0.7500", "0.1250"), ("O", "0.0", "0.75", "0.33306")]
      and cr.parse_sites("O;0,25;0;1/3") == [("O", "0.25", "0", "1/3")] and cr.parse_sites("hello world") == [],
      cr.parse_sites("loop_\n_atom_site_label\nTi1 Ti 0.0000 0.7500 0.1250 1.0\nO1 O2- 0.0 0.75 0.33306(5) 1.0 Uiso 0.01"))
sto = cr.find_settings("221")[0]
check("bad input: no atoms, unknown element, two atoms on one place, missing or impossible cell, too many atoms",
      fails("cb_e_no_atoms", lambda: cr.build(sto, {"a": 4}, [])) and fails("cb_e_element", lambda: cr.build(sto, {"a": 4}, [cr.Site("Xx", 0, 0, 0)]))
      and fails("cb_e_same", lambda: cr.build(sto, {"a": 4}, [cr.Site("O", 0.5, 0, 0), cr.Site("N", 0, 0.5, 0)]))
      and fails("cb_e_param", lambda: cr.build(sto, {}, TIO2)) and fails("cb_e_length", lambda: cr.build(sto, {"a": 0.1}, TIO2))
      and fails("cb_e_cell", lambda: cr.cell_parameters(cr.find_settings("P1")[0], {"a": 5, "b": 5, "c": 5, "alpha": 150, "beta": 30, "gamma": 40}))
      and fails("cb_e_many", lambda: cr.build(sto, {"a": 4}, [cr.Site("Fe", .1, .2, .3)], repeat=(9, 9, 9))))
from services.i18n.strings import STRINGS
import re as _re
keys = set(_re.findall(r'"(cb_[a-z0-9_]+)"', (ROOT / "core/structure/crystal.py").read_text(encoding="utf-8") + (ROOT / "ui/workbench/crystal_window.py").read_text(encoding="utf-8")))
keys = {k for k in keys if not k.endswith("_")} | {"cb_sys_" + cr.system_of(n) for n in (1, 5, 20, 80, 150, 170, 200)} | {"cb_origin_1", "cb_origin_2", "cb_axes_h", "cb_axes_r"} | {"cb_ex_" + e.key for e in cr.EXAMPLES}
check("every text exists in Turkish and English", all(STRINGS.get(k, {}).get("tr") and STRINGS.get(k, {}).get("en") for k in keys), [k for k in keys if k not in STRINGS])

folder = tmp / "Structures"
f1, f2 = cr.save(example("anatase"), folder, "TiO2 anatase"), cr.save(example("anatase", "primitive"), folder, "TiO2 anatase")
(folder / "x.xyz").write_text("0\n\n", encoding="utf-8")
f3 = cr.save(example("nacl"), folder, "x")
check("saving: a new name each time (also beside another extension), the file reads back as the same crystal",
      (f1.name, f2.name, f3.name) == ("TiO2_anatase.cif", "TiO2_anatase_2.cif", "x_2.cif") and len(read(f1)) == 12 and len(read(f2)) == 6 and cr.found_group(read(f1))[1] == 141
      and cr.found_group(read(f3))[1] == 225, (f1.name, f2.name, f3.name))

# ---- Materials Studio .xsd ---------------------------------------------------------------------------------------------


def xsd(c_atoms, setting, sites, families=True):
    """A file in the layout of Materials Studio 7-23: the cell in the first family, each special site in its own one, picture copies."""
    rot, tr = cr.operations(setting.hall)
    ops = ":".join(",".join(f"{x:g}" for k in range(3) for x in (*r[k], round(v[k], 12))) for r, v in zip(rot, tr))
    vec = [",".join(f"{x:.12f}" for x in row) for row in c_atoms.cell.array]
    one = "1,0,0,0,0,1,0,0,0,0,1,0"
    grp = f'<SpaceGroup ID="5" AVector="{vec[0]}" BVector="{vec[1]}" CVector="{vec[2]}" GroupName="{setting.symbol}" Operators="{ops}" ITNumber="{setting.number}"/>'
    at = [f'<Atom3d ID="{20 + k}" Name="{el}{k}"' + ("" if xyz == (0, 0, 0) else f' XYZ="{",".join(map(str, xyz))}"') + f' Components="{el}"/>' for k, (el, xyz) in enumerate(sites)]
    img = lambda k: f'<ImageMapping ID="{40 + k}" Element="1,0,0,1,0,1,0,0,0,0,1,0"><Atom3d ID="{60 + k}" ImageOf="{20 + k}"/></ImageMapping>'  # noqa: E731
    if families:
        fam = f'<MappingFamily><IdentityMapping Element="{one}">{grp}</IdentityMapping></MappingFamily>' + "".join(
            f'<MappingFamily><IdentityMapping Element="{one}">{a}</IdentityMapping>{img(k)}</MappingFamily>' for k, a in enumerate(at))
    else:
        fam = f'<MappingFamily><IdentityMapping Element="{one}">{"".join(at)}{grp}</IdentityMapping></MappingFamily>'
    return ('<?xml version="1.0" encoding="latin1"?>\n<!DOCTYPE XSD []>\n<XSD Version="17.1" WrittenBy="Materials Studio 17.1"><AtomisticTreeRoot ID="1">'
            f'<SymmetrySystem ID="2"><MappingSet ID="6">{fam}</MappingSet></SymmetrySystem></AtomisticTreeRoot></XSD>\n')


ms_files.install()
qs = cr.find_settings("P3221")[0]
quartz = [("O", (0.4141, 0.2681, 0.7855)), ("Si", (0.4697, 0, 2 / 3))]
q = cr.build(qs, {"a": 4.9134, "c": 5.4052}, [cr.Site(e, *x) for e, x in quartz])
cases = {"quartz": (q, xsd(q.atoms, qs, quartz)), "NaCl": (example("nacl"), xsd(example("nacl").atoms, cr.find_settings("225")[0], [("Na", (0, 0, 0)), ("Cl", (.5, .5, .5))])),
         "anatase": (example("anatase"), xsd(example("anatase").atoms, o1, [("Ti", (0, 0, 0)), ("O", (0, 0, u))], families=False))}
ok = {}
for k, (c, text) in cases.items():
    p = tmp / f"{k}.xsd"
    p.write_text(text, encoding="latin1")
    a = read(p)
    ok[k] = len(a) == len(c.atoms) and sorted(a.get_chemical_symbols()) == sorted(c.atoms.get_chemical_symbols()) and np.allclose(dist(a), dist(c.atoms), atol=1e-4)
check(".xsd with a space group: the whole cell (quartz 9 atoms, NaCl 8, anatase 12)", all(ok.values()), ok)
write(tmp / "p1.xsd", example("anatase").atoms)
check(".xsd without symmetry (P1): unchanged", len(read(tmp / "p1.xsd")) == 12 and np.allclose(dist(read(tmp / "p1.xsd")), dist(example("anatase").atoms), atol=1e-6))
(tmp / "mol.xsd").write_text('<?xml version="1.0"?><XSD><AtomisticTreeRoot><Molecule><Atom3d ID="3" XYZ="1.5,0,-2" Components="O"/><Bond ID="4" Connects="3,5"/>'
                             '<Atom3d ID="5" XYZ="1.5,0.96,-2" Components="H"/></Molecule></AtomisticTreeRoot></XSD>', encoding="utf-8")
m = read(tmp / "mol.xsd")
check(".xsd molecule: positions in Å, no cell", m.get_chemical_formula() == "HO" and abs(m.get_distance(0, 1) - 0.96) < 1e-9 and not m.pbc.any())
mark = lambda f: (lambda s: s[s.index("# --- xsd reader (begin) ---"):s.index("# --- xsd reader (end) ---")])((ROOT / f).read_text(encoding="utf-8"))  # noqa: E731
check("the reader in the worker is the same text", mark("core/structure/ms_files.py") == mark("services/calculators/mlip_worker.py"))
import json
spec = {"structure_path": str(tmp / "NaCl.xsd"), "model_family": "EMT", "model_variant": "", "model_name": "EMT", "device": "cpu", "lang": "en", "extras": [], "output_dir": str(tmp / "job"),
        "steps": [{"id": "sp", "params": {}}]}
(tmp / "NaCl.xsd").write_text(cases["NaCl"][1].replace('"Na"', '"Cu"').replace('"Cl"', '"Au"'), encoding="latin1")      # EMT knows metals only
(tmp / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
r = subprocess.run([sys.executable, "-u", str(ROOT / "services/calculators/mlip_worker.py"), str(tmp / "spec.json"), str(tmp / "out.json")], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
res = json.loads((tmp / "job/results.json").read_text(encoding="utf-8"))["structures"][0] if (tmp / "job/results.json").exists() else {}
check("a calculation started from such an .xsd runs on all 8 atoms", res.get("natoms") == 8 and res["steps"][0]["status"] == "ok", (res.get("natoms"), (r.stdout + r.stderr)[-400:]))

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
from services.i18n import i18n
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
view_file = app.viewer_3d._SETTINGS_FILE
before = view_file.read_text(encoding="utf-8") if view_file.exists() else None
win = app.open_crystal()
settle(300)
check("Structure > Crystal Builder opens once; empty: nothing to save, a hint what to do", app.open_crystal() is win and str(win.b_save["state"]) == "disabled" and "örnek" in win.msg["text"], win.msg["text"])
win.sg_var.set("I41/amd")
settle(400)
check("the group typed: its settings are listed, only a and c can be typed", len(win.settings) == 2 and win.setting().choice == "2"
      and [n for n, e in win.cell_entries.items() if str(e["state"]) == "normal"] == ["a", "c"], (win.set_var.get(), [str(e["state"]) for e in win.cell_entries.values()]))
win.cell_vars["a"].set("3,7845")
win.cell_vars["c"].set("9.5143")
win.set_rows([("ti", "0", "0", "0"), ("", "", "", ""), ("O", "0", "0", "0,20806")])
settle(500)
check("live: 24 atoms with the origin warning, b and the angles filled in, copies counted per row", len(win.crystal.atoms) == 24 and "başlangıç 1" in win.warn["text"]
      and win.cell_vars["b"].get() == "3.7845" and win.cell_vars["gamma"].get() == "90" and [r["mult"].get() for r in win.rows] == ["8", "", "16"], (win.info["text"], win.warn["text"]))
win.set_cb.current(1)
win.set_cb.event_generate("<<ComboboxSelected>>")
settle(500)
check("origin 1 chosen: 12 atoms, no warning, 3.893 g/cm³, shown in 3D", len(win.crystal.atoms) == 12 and not win.warn["text"] and "3,893" in win.info["text"] and len(win.viewer.coords) == 12
      and str(win.b_save["state"]) == "normal", (win.info["text"], win.warn["text"]))
win.rows[2]["el"].set("Zz")
settle(500)
check("a mistake names the row and nothing old stays on the screen", "3. satır" in win.msg["text"] and win.crystal is None and not win.viewer.coords and str(win.b_save["state"]) == "disabled", win.msg["text"])
win.rows[2]["el"].set("O")
win.kind_var.set("primitive")
settle(500)
p1 = win.save()
settle(300)
p2 = win.save()
settle(300)
check("Save and load: a new CIF in Structures, active in the Workbench; again: another file", p1 and p2 and p1 != p2 and p1.parent == Path(app.project.project_dir) / "Structures" and len(read(p1)) == 6
      and app.active_structure_id == p2.stem and app.structures[p1.stem]["atoms"] == 6 and app.structures[p2.stem]["formula"] == "O4Ti2", (p1, p2))
win.clipboard_clear()
win.clipboard_append("Na1 Na 0 0 0 1.0\nCl1 Cl 0.5 0.5 0.5 1.0\n")
win.set_rows([])
win.kind_var.set("conventional")
win.sg_var.set("225")
win.cell_vars["a"].set("5.6401")
win.paste()
settle(500)
check("atoms pasted from the clipboard: NaCl with 8 atoms", win.crystal is not None and win.crystal.atoms.get_chemical_formula() == "Cl4Na4", win.msg["text"])
for mode in ("light", "dark"):
    app.set_theme(mode)
    for lang in ("tr", "en"):
        i18n.set_language(lang, persist=False)
        win.close()
        win = app.open_crystal()
        win.geometry("{}x{}+0+0".format(*win.minsize()))
        for k, e in enumerate(cr.EXAMPLES):
            win.ex_cb.current(k + 1)
            win.load_example(k)
            if win.crystal is None or win.warn["text"] or e.source not in win.src_var.get():
                check(f"example {e.key} loads", False, (win.msg["text"], win.warn["text"]))
        win.set_cb.current(0)
        win.load_example(0)
        win.set_cb.current([s.choice for s in win.settings].index("2"))
        win.refresh()
        settle(400)
        cut = audit(win)
        col = (light_patches(win) + dark_texts(win) if mode == "dark" else dark_patches(win)) + low_contrast(win)
        check(f"[{mode}, {lang}] smallest window with two warnings: nothing cut off, colours of the theme", not cut and not col and win.warn["text"], (cut[:4], col[:4]))
i18n.set_language("tr", persist=False)
win.load_example(0)
win.rows[1]["z"].set("0.21")
settle(400)
check("an edited example no longer claims the published source", win.src_var.get() == "" and win.ex_cb.current() == 0)
check("the builder's preview does not change the main 3D view's settings", (view_file.read_text(encoding="utf-8") if view_file.exists() else None) == before)
info = app.load_structure(str(tmp / "quartz.xsd"))
check("Load Structure: a Materials Studio .xsd with a space group gives the whole cell", info["atoms"] == 9 and info["formula"] == "O6Si3", info)
win.close()
check("closed: the window can be opened again", "crystal" not in app._popup_windows and app.open_crystal().winfo_exists())
finish()
