"""Elastic constants along the crystal's own axes, and the EOS of crystals that are not cubic (stage 85), with ASE's EMT: the primitive, the
conventional and a rotated cell of one crystal give the same Cij, and B from the EOS is the Reuss value of the elastic constants."""
import json, os, subprocess, sys, tempfile
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "calculators"))
os.environ.setdefault("MLIP_STUDIO_SETTINGS_DIR", tempfile.mkdtemp())
import mlip_worker as w
from ase import Atoms, units
from ase.build import bulk, fcc111
from ase.calculators.calculator import Calculator
from ase.calculators.emt import EMT
from ase.eos import EquationOfState
from ase.filters import FrechetCellFilter
from ase.io import read, write
from ase.optimize import BFGS

w.log = lambda *a, **k: None
w.LANG = "en"
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (str(extra) and not cond) else ""), flush=True)


tmp = lambda: Path(tempfile.mkdtemp())  # noqa: E731


def ctx():
    c = w.Ctx({"model_family": "TEST", "lang": "en"}, EMT())
    w.LANG = "en"
    return c


def relaxed(a):
    a = a.copy()
    a.calc = EMT()
    BFGS(FrechetCellFilter(a), logfile=None).run(fmax=1e-5, steps=300)
    a.calc = None
    return a


def from_cif(a):
    """As a CIF file is read: a along x, b in the xy plane, whatever the cell was before."""
    f = tmp() / "x.cif"
    write(f, a)
    return read(f)


Q, _ = np.linalg.qr(np.random.default_rng(5).normal(size=(3, 3)))
Q *= np.sign(np.linalg.det(Q))


def rotated(a):
    b = a.copy()
    b.set_cell(a.cell.array @ Q.T, scale_atoms=True)
    return b


def elastic(a, **p):
    return w.step_elastic(ctx(), a.copy(), {"points": "2", "strain_pct": 0.2, "relax_ions": False, **p}, "bulk", None, tmp())


def primitive(a):
    import spglib
    c, x, z = spglib.standardize_cell((a.cell.array, a.get_scaled_positions(), a.numbers), to_primitive=True, no_idealize=True, symprec=1e-3)
    return Atoms(numbers=z, cell=c, scaled_positions=x, pbc=True)


# ---- one crystal, several cells: cubic, tetragonal (body-centred), hexagonal, rhombohedral ------------------------------------------------
cu = relaxed(bulk("Cu", cubic=True))
fcc = [(0, 0, 0), (0, .5, .5), (.5, 0, .5), (.5, .5, 0)]
d022 = relaxed(Atoms(["Au", "Cu", "Cu", "Cu", "Cu", "Cu", "Cu", "Au"],
                     scaled_positions=[(0, 0, 0), (.5, .5, 0), (.5, 0, .25), (0, .5, .25), (0, 0, .5), (.5, 0, .75), (0, .5, .75), (.5, .5, .5)], cell=[3.75, 3.75, 7.5], pbc=True))
hcp = relaxed(bulk("Cu", "hcp", a=2.55, c=4.17))
ortho = relaxed(bulk("Cu", "hcp", a=2.55, c=4.17, orthorhombic=True))
s2 = 3.85 / np.sqrt(2)
l11 = Atoms("CuAuCuAuCuAu", scaled_positions=[(0, 0, 0), (1 / 3, 2 / 3, 1 / 6), (2 / 3, 1 / 3, 1 / 3), (0, 0, .5), (1 / 3, 2 / 3, 2 / 3), (2 / 3, 1 / 3, 5 / 6)],
            cell=[s2, s2, 2 * np.sqrt(3) * 3.85, 90, 90, 120], pbc=True)
l11 = relaxed(l11)
tables = {}
for name, conv, system, others in (("cubic (fcc copper)", cu, "cubic", {}), ("tetragonal (Cu3Au, D0_22, body-centred)", d022, "tetragonal", {}), ("hexagonal (hcp copper)", hcp, "hexagonal", {"orthohexagonal": ortho}),
                                   ("rhombohedral (CuAu, L1_1)", l11, "trigonal", {})):
    ref = elastic(conv)
    c0 = np.array(ref["results"]["c_gpa"])
    tables[system] = ref["results"]
    cells = {"primitive": from_cif(primitive(conv)), "rotated": rotated(conv), "supercell": conv.repeat((1, 2, 1)), **others}
    if system == "hexagonal":
        cells["primitive"] = from_cif(conv)
    off, raw = {}, {}
    for k, a in cells.items():
        r = elastic(a)
        off[k] = round(float(np.abs(np.array(r["results"]["c_gpa"]) - c0).max()), 3)
        raw[k] = float(np.abs(np.array(r["results"]["c_cell_gpa"]) - c0).max())
        if r["results"]["c_axes_system"] != system or r["warnings"] != ref["warnings"] or np.abs(np.array(r["results"]["c_axes_cell"]) - ref["results"]["c_axes_cell"]).max() > 0.01:
            off[k] = r["results"]["c_axes_cell"]
        kg = [abs(r["results"][q] - ref["results"][q]) for q in ("k_voigt_gpa", "k_reuss_gpa", "g_voigt_gpa", "g_reuss_gpa")]
        if max(kg) > 0.35:
            off[k] = kg
    check(f"{name}: {', '.join(cells)} cell give the Cij of the conventional one", all(isinstance(v, float) and v < 0.5 for v in off.values()), (off, ref["results"].get("c_axes_space_group")))
    check(f"{name}: along the axes of the rotated cell they are different numbers", raw["rotated"] > 3, raw)
c = np.array(tables["cubic"]["c_gpa"])
check("cubic: C11 = C22 = C33 and C44 alone, a conventional cell is not turned at all", np.abs(c[:3, 3:]).max() < 0.02 and tables["cubic"]["c_gpa"] == tables["cubic"]["c_cell_gpa"] and
      tables["cubic"]["c_axes_rotation"] == np.eye(3).tolist() and tables["cubic"]["c_axes_rule"] == "abc", tables["cubic"])
c = np.array(tables["hexagonal"]["c_gpa"])
check("hexagonal: C66 = (C11 - C12) / 2", abs(c[5, 5] - (c[0, 0] - c[0, 1]) / 2) < 0.2 and tables["hexagonal"]["c_axes_rule"] == "ac", c.tolist())
c = np.array(tables["trigonal"]["c_gpa"])
check("rhombohedral: C14 = -C24 = C56, with its sign in every cell", abs(c[0, 3]) > 2 and abs(c[0, 3] + c[1, 3]) < 0.2 and abs(c[0, 3] - c[4, 5]) < 0.2, c.tolist())
check("a tensor turned and turned back is the same", np.abs(w.rotate_stiffness(w.rotate_stiffness(c, Q), Q.T) - c).max() < 1e-9)

# ---- which axes -----------------------------------------------------------------------------------------------------------------------------
from ase.spacegroup import crystal
pnma = crystal(["Ca", "Ti", "O", "O"], [(.035, .25, .993), (0, 0, .5), (.484, .25, .07), (.289, .037, .711)], spacegroup=62, cellpar=[5.44, 7.64, 5.38, 90, 90, 90])
pbnm = Atoms(numbers=pnma.numbers, scaled_positions=pnma.get_scaled_positions()[:, [2, 0, 1]], cell=np.diag([5.38, 5.44, 7.64]), pbc=True)
x, y = w.crystal_axes(pnma), w.crystal_axes(pbnm)
check("orthorhombic: the loaded setting is kept (Pbnm is not turned to Pnma)", x["cell"][:3] == [5.44, 7.64, 5.38] and y["cell"][:3] == [5.38, 5.44, 7.64] and np.allclose(y["rotation"], np.eye(3)), (x, y))
z = w.crystal_axes(rotated(pbnm))
check("orthorhombic, rotated: x, y, z follow a, b, c", z["cell"][:3] == [5.38, 5.44, 7.64] and np.allclose(z["rotation"] @ Q, np.eye(3), atol=1e-6), z)
mono = crystal(["Zr", "O", "O"], [(.275, .04, .208), (.07, .332, .345), (.45, .757, .48)], spacegroup=14, cellpar=[5.15, 5.21, 5.32, 90, 99.2, 90])
z = w.crystal_axes(rotated(mono))
R, cell = z["rotation"], rotated(mono).cell.array
check("monoclinic: y along b, z along c", z["rule"] == "bc" and abs(R[1] @ cell[1] / 5.21) > 1 - 1e-6 and abs(R[2] @ cell[2] / 5.32) > 1 - 1e-6 and abs(z["cell"][4] - 99.2) < 1e-3, z)
rng = np.random.default_rng(2)
p1 = Atoms("CuAuCu2", scaled_positions=np.array(fcc) + rng.normal(size=(4, 3)) * 0.02, cell=[3.7, 3.8, 3.9, 88, 94, 91], pbc=True)
a, b = (np.array(elastic(s)["results"]["c_gpa"]) for s in (p1, rotated(p1)))
check("no symmetry (P1): the axes follow the loaded cell, a rotated one gives the same", np.abs(a - b).max() < 0.05 and w.crystal_axes(p1)["system"] == "triclinic", np.abs(a - b).max())
left = cu.copy()
left.set_cell(cu.cell.array[[1, 0, 2]], scale_atoms=True)
check("a left-handed cell is read too", abs(np.linalg.det(w.crystal_axes(left)["rotation"]) - 1) < 1e-9)

# ---- without a symmetry; layers -------------------------------------------------------------------------------------------------------------
found, w.symmetry_dataset = w.symmetry_dataset, lambda *a, **k: None
r = elastic(from_cif(primitive(cu)))
check("symmetry not found: the numbers stay along the cell's axes, with a warning", r["results"]["c_gpa"] == r["results"]["c_cell_gpa"] and r["results"]["c_axes"] == "cell" and any("loaded cell" in x for x in r["warnings"]), r["warnings"])
check("cubic without spglib: cube, fcc and bcc primitive cells, not every rhombohedron", w.is_cubic(cu) and w.is_cubic(bulk("Cu")) and w.is_cubic(bulk("Fe", "bcc", a=2.87)) and not w.is_cubic(hcp) and
      not w.is_cubic(Atoms("Bi", cell=[4.7, 4.7, 4.7, 57.2, 57.2, 57.2], pbc=True)))
no_sym = r["results"]
w.symmetry_dataset = found
slab = fcc111("Cu", (1, 1, 3), vacuum=8)
r2 = w.step_elastic(ctx(), slab, {"points": "2", "relax_ions": False}, "slab", 2, tmp())
check("a layer is not turned: in-plane constants along the axes of its cell", r2["results"]["dimension"] == "2D" and "c_axes" not in r2["results"], r2["results"])

# ---- the EOS --------------------------------------------------------------------------------------------------------------------------------
E = lambda a, **p: w.step_eos(ctx(), a.copy(), {"points": 7, "strain_pct": 1.0, "fmax": 1e-3, **p}, "bulk", None, tmp())  # noqa: E731


def by_hand(a, n=7, amp=0.01):
    """The cell scaled by the same ratio in every direction, nothing relaxed: V0 and B."""
    v, e = [], []
    for s in np.linspace(1 - amp, 1 + amp, n):
        x = a.copy()
        x.set_cell(a.cell.array * s, scale_atoms=True)
        x.calc = EMT()
        v.append(x.get_volume())
        e.append(x.get_potential_energy())
    v0, _e, B = EquationOfState(v, e, eos="birchmurnaghan").fit()
    return v0, B / units.GPa


for name, a in (("conventional", cu), ("primitive", bulk("Cu", a=float(cu.cell.lengths()[0])))):
    r, (v0, B) = E(a)["results"], by_hand(a)
    check(f"cubic, {name} cell: only scaled, the same V0 and B as by hand", r["cell_shape"] == "scaled" and abs(r["v0_a3"] - v0) < 1e-3 and abs(r["bulk_modulus_gpa"] - B) < 0.01, (r["v0_a3"], v0, r["bulk_modulus_gpa"], B))
for name, a in (("tetragonal", d022), ("hexagonal", hcp), ("rhombohedral", l11)):
    full = elastic(a, relax_ions=True, fmax=1e-4)["results"]
    ions, frozen, fixed = E(a)["results"], E(a, relax_ions=False)["results"], E(a, eos_shape="scale")["results"]
    KR, KV = full["k_reuss_gpa"], full["k_voigt_gpa"]
    print(f"     {name}: K_R {KR}, K_V {KV}; EOS relaxed {ions['bulk_modulus_gpa']}, fixed shape {fixed['bulk_modulus_gpa']}")
    check(f"{name}: B of the EOS with relaxed shape is the Reuss value", ions["cell_shape"] == "relaxed" and abs(ions["bulk_modulus_gpa"] / KR - 1) < 0.01, (ions["bulk_modulus_gpa"], KR))
    check(f"{name}: a fixed shape gives the Voigt value, as before", fixed["cell_shape"] == "scaled" and abs(fixed["bulk_modulus_gpa"] / KV - 1) < 0.01, (fixed["bulk_modulus_gpa"], KV))
    check(f"{name}: the volumes are the same, no energy is above that of the scaled cell", np.abs(np.array(ions["volumes"]) - fixed["volumes"]).max() < 2e-3 and max(np.array(ions["energies"]) - fixed["energies"]) < 2e-6)
    check(f"{name}: works without moving the atoms in the cell too", frozen["cell_shape"] == "relaxed" and frozen["bulk_modulus_gpa"] <= fixed["bulk_modulus_gpa"] + 0.05 and frozen["bulk_modulus_gpa"] >= ions["bulk_modulus_gpa"] - 0.3,
          (frozen["bulk_modulus_gpa"], fixed["bulk_modulus_gpa"]))



class Layered(Calculator):
    """A crystal whose elastic constants are known: energy V0/2 e C e of the Green-Lagrange strain e, soft along c like a layered one."""
    implemented_properties = ["energy", "forces", "stress"]
    C6 = np.array([[200, 60, 15, 0, 0, 0], [60, 200, 15, 0, 0, 0], [15, 15, 40, 0, 0, 0], [0, 0, 0, 20, 0, 0], [0, 0, 0, 0, 20, 0], [0, 0, 0, 0, 0, 50.0]]) * units.GPa
    H0 = np.diag([3.0, 3.0, 6.0])

    def calculate(self, atoms=None, properties=("energy",), system_changes=()):
        super().calculate(atoms, properties, system_changes)
        F = (np.linalg.inv(self.H0) @ atoms.cell.array).T
        e = (F.T @ F - np.eye(3)) / 2
        e6 = np.array([e[0, 0], e[1, 1], e[2, 2], 2 * e[1, 2], 2 * e[0, 2], 2 * e[0, 1]])
        s6, V0 = self.C6 @ e6, np.linalg.det(self.H0)
        S = np.array([[s6[0], s6[5], s6[4]], [s6[5], s6[1], s6[3]], [s6[4], s6[3], s6[2]]])
        sig = F @ S @ F.T / np.linalg.det(F)
        self.results = {"energy": V0 / 2 * float(e6 @ s6), "forces": np.zeros((len(atoms), 3)), "stress": sig[[0, 1, 2, 1, 0, 0], [0, 1, 2, 2, 2, 1]]}


toy = lambda: w.Ctx({"model_family": "TEST", "lang": "en"}, Layered())  # noqa: E731
one = Atoms("Cu", cell=Layered.H0, pbc=True)
S6 = np.linalg.inv(Layered.C6 / units.GPa)
KR, KV = 1 / S6[:3, :3].sum(), Layered.C6[:3, :3].sum() / units.GPa / 9
B = {k: w.step_eos(toy(), one.copy(), {"strain_pct": 1, "points": 7, "eos_shape": k}, "bulk", None, tmp())["results"]["bulk_modulus_gpa"] for k in ("auto", "scale")}
check(f"soft along c, known constants: K_R {KR:.1f} and K_V {KV:.1f} GPa; the EOS gives {B['auto']:.1f}, with a fixed shape {B['scale']:.1f}", abs(B["auto"] / KR - 1) < 0.02 and abs(B["scale"] / KV - 1) < 0.02, B)
r = w.step_elastic(toy(), one.copy(), {"points": "4", "strain_pct": 0.2}, "bulk", None, tmp())["results"]
check("soft along c: the elastic step gives the constants back", np.abs(np.array(r["c_gpa"]) - Layered.C6 / units.GPa).max() < 0.1 and abs(r["k_reuss_gpa"] - KR) < 0.05, r["c_gpa"])

# ---- the other results with a direction (stage 86) -------------------------------------------------------------------------------------------
k = np.random.default_rng(4).normal(size=(5, 6))
full = np.array([[[q[0], q[5], q[4]], [q[5], q[1], q[3]], [q[4], q[3], q[2]]] for q in k])
turned = np.array([Q @ m @ Q.T for m in full])
check("a tensor of rank two in turned axes", np.abs(w.rotate_tensor(k, Q) - np.array([[m[0, 0], m[1, 1], m[2, 2], m[1, 2], m[0, 2], m[0, 1]] for m in turned])).max() < 1e-12)

a0 = float(cu.cell.lengths()[0])
prim = bulk("Cu", a=a0)
r = w.step_cell(ctx(), prim.copy(), {"fmax": 1e-3}, "bulk", None, tmp())["results"]
check("cell relaxation of a primitive cell also gives the lattice constant of the conventional one", abs(r["conventional_cell"][0] - a0) < 1e-3 and abs(r["cell_lengths_a"][0] - a0 / np.sqrt(2)) < 1e-3, r["conventional_cell"])
check("...and says nothing where the loaded cell is that one", "conventional_cell" not in w.step_cell(ctx(), cu.copy(), {"fmax": 1e-3}, "bulk", None, tmp())["results"])
one, two = E(d022)["results"], E(from_cif(primitive(d022)))["results"]
check("EOS: the cell at each volume is the conventional one, whichever was loaded", one["cells_of"] == two["cells_of"] == "conventional" and np.abs(np.array(one["cells"]) - two["cells"]).max() < 0.02, (one["cells"][0], two["cells"][0]))

qp = {"supercell": "2x2x2", "dos_mesh": 5, "points": 6, "t_max": 400, "fmax": 1e-4}
rows = {}
for name, a in (("hexagonal", l11), ("primitive", from_cif(primitive(l11)))):
    rows[name] = w.step_qha(ctx(), a.copy(), dict(qp, supercell="2x2x1") if name == "hexagonal" else qp, "bulk", None, tmp())["results"]
P1 = rows["primitive"]
al, edge = P1["alpha_axes_ref_1e6_k"], [float(np.interp(P1["t_ref_k"], P1["temperatures_k"], x)) for x in zip(*P1["alpha_axes_cell_1e6_k"])]
check("thermal expansion of a rhombohedral primitive cell: a and c of the hexagonal cell, not its three equal edges", max(edge) - min(edge) < 0.05 and abs(al[0] - al[1]) < 0.05 and abs(al[2] - al[0]) > 0.5
      and abs(sum(al) - P1["alpha_v_ref_1e6_k"]) < 0.1 and np.abs(np.array(P1["conventional_cell_ref"][:3]) / rows["hexagonal"]["conventional_cell_ref"][:3] - 1).max() < 2e-3, (al, edge, P1["conventional_cell_ref"], rows["hexagonal"]["conventional_cell_ref"]))

for hkl, plane, per_atom in (((1, 0, 0), (1, 1, 1), np.sqrt(3) / 4), ((0, 1, 1), (1, 0, 0), 0.5)):
    h, says = w.hkl_note(prim, hkl)
    s_ = w.build_slab(prim, hkl, 4, 10)
    area = np.linalg.norm(np.cross(s_.cell[0], s_.cell[1])) / (np.abs(s_.positions[:, 2] - s_.positions[:, 2].max()) < 0.1).sum() / a0 ** 2
    check(f"Miller indices of a primitive cell: {hkl} is the plane {plane}, and the result says so", h == plane and str(plane).replace(",", "") in says and abs(area - per_atom) < 1e-3, (h, says, area))
check("...nothing to say for the conventional cell, or where both give the same plane", w.hkl_note(cu, (1, 0, 0)) == (None, None) and w.hkl_note(prim, (1, 1, 1))[1] is None and w.hkl_note(cu.repeat(2), (1, 1, 0))[1] is None)
r = w.step_surf(ctx(), prim.copy(), {"hkl": "1,0,0", "layers": 4, "vacuum_a": 8}, "bulk", None, tmp())
check("surface energy: the plane in the result and in the warnings", r["results"]["hkl_conventional"] == [1, 1, 1] and any("(1 1 1)" in x for x in r["warnings"]), r["warnings"])

ph = {k: w.step_phon(ctx(), a.copy(), {"supercell": s, "npoints": 30, "dos_mesh": 4, "t_max": 300}, "bulk", None, tmp())["results"] for k, a, s in (("primitive", prim, "3x3x3"), ("cube", cu, "2x2x2"))}
check("phonons: the lattice of the path, and how often the branches are folded", ph["primitive"]["band_lattice"] == "face-centred cubic" and ph["primitive"]["cells_per_primitive"] == 1 and ph["cube"]["cells_per_primitive"] == 4,
      [(x["band_lattice"], x.get("cells_per_primitive")) for x in ph.values()])

# ---- as a job: error bars, files -----------------------------------------------------------------------------------------------------------
d = tmp()
write(d / "Cu.cif", bulk("Cu", a=float(cu.cell.lengths()[0])))
spec = dict(structure_path=str(d / "Cu.cif"), chain=True, on_fail="stop", model_family="EMT", model_variant="", model_name="EMT", device="cpu", lang="en", extras=["unc"], errbar_members=["scale:1.02", "scale:0.98"],
            output_dir=str(d / "run"), steps=[{"id": "elastic", "params": {"points": "2"}}])
(d / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
p = subprocess.run([sys.executable, "-u", str(ROOT / "services/calculators/mlip_worker.py"), str(d / "spec.json"), str(d / "out.json")], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
st = json.loads((d / "out.json").read_text(encoding="utf-8"))["structures"][0]["steps"][-1]
eb = st["results"]["errorbars"]["values"]
check("error bars of a primitive cell stand along the same axes: ± 2 % of C11, C12, C44", all(abs(eb[k]["value"] - st["results"]["c_gpa"][i][j]) < 1e-6 and abs(eb[k]["std"] - 0.02 * eb[k]["value"]) < 0.03
      for k, i, j in (("c11_gpa", 0, 0), ("c12_gpa", 0, 1), ("c44_gpa", 3, 3))), eb)
table = [x.split(",") for x in next(Path(f) for f in st["files"] if f.endswith("elastic_constants.csv")).read_text(encoding="utf-8").splitlines()]
check("elastic_constants.csv: both matrices, each with its axes", len(table) == 13 and {len(x) for x in table} == {8} and "x || a" in table[1][0] and "loaded cell" in table[7][0] and float(table[1][2]) == st["results"]["c_gpa"][0][0], table[:2])

# ---- what the program says about it --------------------------------------------------------------------------------------------------------
from core.reports.methods_text import step_sentence
from services.i18n import i18n
from ui.workbench.results_window import elastic_axes

say = lambda sid, r, **p: step_sentence({"id": sid, "params": p, "results": r}, r)  # noqa: E731
s = say("elastic", tables["trigonal"])
check("paper text: axes of the elastic constants", "conventional cell (R-3m" in s and "z ∥ c, y normal to both" in s and "Cartesian axes" in say("elastic", no_sym) and "refer" not in say("elastic", {"dimension": "3D"}), s)
s = say("eos", E(hcp)["results"])
check("paper text: how the volumes were made", "cell shape and the atomic positions relaxed at each fixed volume to 0.001 eV/Å" in s and "isotropic strain" in say("eos", E(cu)["results"]) and "isotropic strain" in say("eos", {}), s)
old = i18n.get_language()
for lang, words in (("en", ("Axes of the conventional cell", "3.5", "earlier version", "not found", "in-plane")), ("tr", ("geleneksel hücresi", "3,5", "eski sürüm", "bulunamadı", "düzlem"))):
    i18n.set_language(lang)
    got = (elastic_axes(tables["cubic"]), elastic_axes(tables["cubic"]), elastic_axes({"dimension": "3D", "c_gpa": []}), elastic_axes(no_sym), elastic_axes(r2["results"]))
    check(f"result page ({lang}): along which axes, also for an old result", all(a in b for a, b in zip(words, got)), got)
i18n.set_language(old)
s = say("phon", ph["cube"])
check("paper text: band path and expansion name their cell", "4 primitive cells" in s and "conventional cell (R-3m)" in say("qha", P1) and "folded" not in say("phon", ph["primitive"]), (s, say("qha", P1)[-300:]))

print(f"\n{sum(ok for _n, ok in results)}/{len(results)} passed")
sys.exit(0 if all(ok for _n, ok in results) else 1)
