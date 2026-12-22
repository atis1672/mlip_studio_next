"""DMol3 as a separate DFT engine (plan item 10). No window, no model package.

The .outmol files here are SYNTHETIC (tests/fixtures/dmol3/fake_outmol.py), written in the layout that ASE's DMol3
interface reads. They test the program's own logic (units, signs, atom matching, checks, the round), not that the
reader understands real DMol3 files: that needs a real .outmol from Materials Studio, and until then the program
marks DMol3 as experimental.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import os, sys, tempfile, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "fixtures" / "dmol3"))
import numpy as np
from ase.build import bulk, molecule
from ase.calculators.lj import LennardJones

from active_learning import demo, dmol_io, hpc
from active_learning.backends import ModelBackend
from active_learning.engine import ALSession, SessionError
from active_learning.finetune import DemoFineTuner, FineTuneConfig
from active_learning.labeled import load_labeled
from active_learning.profile import DFTProfile
from active_learning.project import ALProject
from active_learning.selection import SelectionParams
from active_learning import report
from fake_outmol import outmol, grad_file

results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


LJ = LennardJones(epsilon=0.0103, sigma=3.4, rc=6.0, smooth=True)


def truth(atoms):
    a = atoms.copy(); a.calc = LJ
    return a.get_potential_energy() - 1234.5, a.get_forces()


def write_fake(atoms, folder, seed, rotate=False, shuffle=False, **kw):
    """What a DMol3 run on ``atoms`` would leave (synthetic): seed.outmol, optionally rotated cell and other atom order."""
    a = atoms.copy()
    e, f = truth(a)
    if shuffle:
        order = np.argsort(np.array(a.get_chemical_symbols()), kind="stable")[::-1]
        a, f = a[order], f[order]
    if rotate:
        th = 0.4
        R = np.array([[np.cos(th), -np.sin(th), 0], [np.sin(th), np.cos(th), 0], [0, 0, 1]])
        a.set_cell(a.cell.array @ R.T, scale_atoms=True)
        f = f @ R.T
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{seed}.outmol").write_text(outmol(a, e, f, **kw), encoding="utf-8")
    return folder / f"{seed}.outmol", e, f


def session(name, lang="en"):
    pj = ALProject.create(Path(tempfile.mkdtemp()) / name, name); pj.data["demo"] = True; pj.save()
    return ALSession(pj, ModelBackend(python_override=sys.executable), DemoFineTuner(), lang=lang)


def to_round(S, n_pool=14, n_sel=4):
    S.add_structures(demo.make_pool(n_pool))
    S.set_committee(demo.members_for_round(1)); S.run_committee(log=lambda s: None)
    S.select(SelectionParams(n_select=n_sel, method="random", seed=3))


# ---- reading ------------------------------------------------------------------------------------------------------------
tmp = Path(tempfile.mkdtemp())
ti = demo.build_anatase()
ti.rattle(0.05, seed=1)
p, e, f = write_fake(ti, tmp / "a", "x1")
r = dmol_io.parse_dmol(p, ti, seed="x1")
check("energy: last 'Ef' line in Ha -> eV", r.ok and abs(r.energy - e) < 1e-4, r.reasons)
check("forces: minus the derivatives, Ha/bohr -> eV/Å", r.ok and np.allclose(r.forces, f, atol=1e-5))
check("no stress label (DMol3 single point)", r.ok and r.stress is None and any("stress" in w for w in r.warnings))
check("every label carries the 'not tested with a real DMol3 output' warning", r.ok and dmol_io.UNTESTED_NOTE in r.warnings)
p2, e2, f2 = write_fake(ti, tmp / "b", "x2", rotate=True, shuffle=True)
r2 = dmol_io.parse_dmol(p2, ti, seed="x2")
check("rotated cell and other atom order: matched back to the written structure", r2.ok and np.allclose(r2.forces, f, atol=1e-5), r2.reasons)
p3, _, _ = write_fake(ti, tmp / "c", "x3", derivatives=False)
check("without derivatives and without .grad: refused with the reason", not dmol_io.parse_dmol(p3, ti).ok
      and "gradient" in dmol_io.parse_dmol(p3, ti).reasons[0])
(tmp / "c" / "x3.grad").write_text(grad_file(ti, f), encoding="utf-8")
r3 = dmol_io.parse_dmol(p3, ti)
check("forces taken from the .grad file next to it", r3.ok and np.allclose(r3.forces, f, atol=1e-5), r3.reasons)
p4, _, _ = write_fake(ti, tmp / "d", "x4", finished=False)
check("unfinished run refused", not dmol_io.parse_dmol(p4, ti).ok)
p5, _, _ = write_fake(ti, tmp / "e", "x5", scf_failed=True)
check("SCF not converged refused", not dmol_io.parse_dmol(p5, ti).ok)
p6, e6, f6 = write_fake(ti, tmp / "f", "x6", n_blocks=3)
r6 = dmol_io.parse_dmol(p6, ti)
check("geometry optimisation (3 steps): the first step, the written structure, is the label (its energy and forces)",
      r6.ok and abs(r6.energy - e6) < 1e-4 and np.allclose(r6.forces, f6, atol=1e-5) and any("first step" in w for w in r6.warnings), r6.reasons)
p7, _, _ = write_fake(ti, tmp / "g", "x7", calculate="energy", symmetry="on")
r7 = dmol_io.parse_dmol(p7, ti)
check("an energy-only job ('Calculate energy', as Materials Studio's Energy task) is refused with the reason and the fix",
      not r7.ok and "energy only" in r7.reasons[0] and "gradient" in r7.reasons[0], r7.reasons)
p8, _, _ = write_fake(ti, tmp / "h", "x8", symmetry="on")
r8 = dmol_io.parse_dmol(p8, ti)
check("'Symmetry on' gives a warning", r8.ok and any("Symmetry on" in w for w in r8.warnings))
st = dmol_io.scan_outmol(p7.read_text(encoding="utf-8"))["settings"]
check("echoed settings read through the '<--' marks", st.get("calculate") == "energy" and st.get("functional") == "pbe" and st.get("basis") == "dnp", st)
other = ti.copy(); other.positions[0] += 0.3
check("a changed structure is refused", not dmol_io.parse_dmol(p, other).ok)
w = dmol_io.profile_mismatch(dmol_io.scan_outmol((tmp / "a" / "x1.outmol").read_text(encoding="utf-8")), DFTProfile(xc_functional="PW91").to_dict())
check("functional different from the profile gives a warning", any("functional" in x for x in w), w)
mol = molecule("H2O"); mol.center(vacuum=4.0); mol.pbc = False
pm, em, fm = write_fake(mol, tmp / "m", "h2o")
rm = dmol_io.parse_dmol(pm, mol)
check("isolated molecule (no cell): read and matched", rm.ok and np.allclose(rm.forces, fm, atol=1e-5), rm.reasons)

# ---- a real DMol3 2017 optimisation (trimmed, shipped) --------------------------------------------------------------------------
from ase.io import read as _read
bz = _read(str(ROOT / "tests" / "fixtures" / "dmol3" / "benzene_box15.cif"))
rb = dmol_io.parse_dmol(ROOT / "tests" / "fixtures" / "dmol3" / "benzene_opt_real_trimmed.outmol", bz, seed="bz")
check("real optimisation: atoms matched (DMol3 wrapped them into another periodic image), first step used",
      rb.ok and any("first step" in w for w in rb.warnings), rb.reasons)
check("real optimisation: energy = the first step's converged 'Ef' (-232.004172 Ha)", rb.ok and abs(rb.energy - (-232.004172 * 27.211386245988)) < 1e-3)
check("real optimisation: force = minus the derivative (atom 1: dE/dx = +0.003992 Ha/bohr -> -0.2053 eV/Å), sums to zero",
      rb.ok and abs(rb.forces[0, 0] + 0.003992 * 27.211386245988 / 0.52917721067) < 1e-4 and np.abs(rb.forces.sum(axis=0)).max() < 1e-6)
x1 = [8.896950, 8.895448]; x7 = [9.984000, 9.985755]          # x of atoms 1 and 7 in steps 1 and 2 (from the same output)
check("real optimisation: the forces point the way DMol3's optimiser moved the atoms (C1 inward, H7 outward)",
      rb.ok and np.sign(rb.forces[0, 0]) == np.sign(x1[1] - x1[0]) and np.sign(rb.forces[6, 0]) == np.sign(x7[1] - x7[0]))
check("real optimisation: settings read (optimize, Symmetry off, pbe, dnp)", rb.ok and rb.castep_info["settings"].get("calculate") == "optimize"
      and rb.castep_info["settings"].get("symmetry") == "off" and rb.castep_info["settings"].get("functional") == "pbe")

an = _read(str(ROOT / "tests" / "fixtures" / "dmol3" / "anatase_p1.cif"))
ra = dmol_io.parse_dmol(ROOT / "tests" / "fixtures" / "dmol3" / "anatase_opt_real_trimmed.outmol", an, seed="an")
check("real anatase optimisation (k-points 5x5x2): read, atoms matched across the wrapped cell", ra.ok, ra.reasons)
check("real anatase: first step's energy (-3999.589348 Ha), forces only on O along z, Ti free, sum zero",
      ra.ok and abs(ra.energy - (-3999.589348 * 27.211386245988)) < 1e-3 and np.abs(ra.forces[:4]).max() < 1e-6
      and np.abs(ra.forces[4:, :2]).max() < 1e-6 and abs(abs(ra.forces[4, 2]) - 0.002195 * 27.211386245988 / 0.52917721067) < 1e-4
      and np.abs(ra.forces.sum(axis=0)).max() < 1e-6)
z1, z3 = [1.979926, 1.981760], [7.534374, 7.532540]          # z of O1 and O3 in steps 1 and 2 (from the same output)
check("real anatase: the forces point the way DMol3's optimiser moved the O atoms (O1 up, O3 down)",
      ra.ok and np.sign(ra.forces[4, 2]) == np.sign(z1[1] - z1[0]) and np.sign(ra.forces[6, 2]) == np.sign(z3[1] - z3[0]))
check("real anatase: k-point grid read from the settings", ra.ok and "5 5 2" in ra.castep_info["settings"].get("kpoints", ""))

# ---- a real DMol3 output, when one is given (not shipped: it is the user's own file) ----------------------------------------
real = os.environ.get("MLIP_TEST_DMOL_OUTMOL")
if real and Path(real).exists():
    info = dmol_io.scan_outmol(Path(real).read_text(encoding="utf-8", errors="replace"))
    print("  real .outmol:", {k: info[k] for k in ("finished", "scf_converged", "energy_ha", "dftd_energy_ha", "n_atoms")}, info["settings"])
    check("real .outmol: normal end and SCF convergence found", info["finished"] and info["scf_converged"])
    check("real .outmol: settings echo read (calculate, functional, basis, spin)",
          all(k in info["settings"] for k in ("calculate", "functional", "basis", "spin_polarization")), info["settings"])
    check("real .outmol: energy = last 'Ef' line (equals 'Total DFT-D energy' when DFT-D is on)",
          info["energy_ha"] is not None and (info["dftd_energy_ha"] is None or abs(info["energy_ha"] - info["dftd_energy_ha"]) < 1e-5))
    rr = dmol_io.parse_dmol(real)
    check("real .outmol: read as a label, or refused with a stated reason", rr.ok or bool(rr.reasons), rr.reasons)
else:
    print("SKIP real DMol3 output (set MLIP_TEST_DMOL_OUTMOL to a .outmol file)")

# ---- writing and a whole DMol3 round ---------------------------------------------------------------------------------------
S = session("dmol")
to_round(S)
prep = S.prepare_dft(DFTProfile(code="dmol3", dmol_basis="dnd"), n_valid=2)
job = Path(prep["folder"]) / prep["ids"][0]
inp = (job / f"{prep['ids'][0]}.input").read_text(encoding="utf-8")
check("DMol3 inputs: .car, .input (gradient, functional, basis, symmetry off), .cif, settings text",
      (job / f"{prep['ids'][0]}.car").exists() and "gradient" in inp and "pbe" in inp and "dnd" in inp and "off" in inp
      and (job.parent / "DMOL3_AYARLAR.txt").exists() and "DENEYSEL" in (job.parent / "DMOL3_AYARLAR.txt").read_text(encoding="utf-8"))
check("project fixed to DMol3", S.dft_code() == "dmol3" and S.project.current()["dft_code"] == "dmol3")
try:
    S.prepare_dft(DFTProfile(code="castep")); check("CASTEP refused in a DMol3 project", False)
except SessionError:
    check("CASTEP refused in a DMol3 project", True)
by_id = S.pool_by_id()
for i in prep["ids"]:
    write_fake(by_id[i], job.parent / i, i, functional="pbe", basis="dnd", rotate=True)
res = S.import_dft()
check("DMol3 outputs imported", sum(x.ok for x in res) == len(prep["ids"]), [x.reasons for x in res if not x.ok])
check("round labelled", S.project.current()["stage"] == "labeled")
lab = load_labeled(S.project.labeled_file)
check("labels have no stress, energy kind 'energy'", all("REF_stress" not in a.info and a.info["energy_kind"] == "energy" for a in lab))
try:
    S.import_dft([tmp / "a" / "x1.outmol", ROOT / "tests" / "fixtures" / "vasp" / "vasprun_si2.xml"])
    check("DMol3 and VASP files together are refused", False)
except SessionError:
    check("DMol3 and VASP files together are refused", True)
ft = S.fine_tune(FineTuneConfig(method="naive", max_epochs=2), log=lambda s: None, run_stability=False)
check("fine-tuning runs on DMol3 labels (no stress term)", S.project.current()["stage"] == "finetuned")
fx = S.report_facts()
en, trt = report.methods_text(fx, "en"), report.methods_text(fx, "tr")
check("method text names DMol3 and its basis, not CASTEP", "DMol3" in en and "dnd" in en and "CASTEP" not in en and "DMol3" in trt)
check("references: Delley (DMol3), not the CASTEP paper", "Delley" in en and "First principles methods using CASTEP" not in en)

# ---- HPC package ---------------------------------------------------------------------------------------------------------
H = session("dmolhpc")
to_round(H)
ph = H.prepare_dft(DFTProfile(code="dmol3"), n_valid=0)
pk = hpc.make_package(H)
names = zipfile.ZipFile(pk["zip"]).namelist()
top = names[0].split("/")[0]
check("HPC package with DMol3 inputs and a DMol3 run line", all(f"{top}/jobs/{i}/{i}.car" in names and f"{top}/jobs/{i}/{i}.input" in names for i in ph["ids"])
      and "RunDMol3" in zipfile.ZipFile(pk["zip"]).read(f"{top}/submit_slurm.sh").decode())
back = Path(tempfile.mkdtemp())
byh = H.pool_by_id()
i0 = ph["ids"][0]
_, _, fh = write_fake(byh[i0], back / i0, i0, derivatives=False)
(back / i0 / f"{i0}.grad").write_text(grad_file(byh[i0], fh), encoding="utf-8")
out = hpc.import_results(H, back)
check("HPC import: .outmol with its .grad comes in, the round waits for the rest", out["imported"] == [i0] and H.external_status()["waiting"], out)

# ---- CASTEP and VASP unchanged -----------------------------------------------------------------------------------------------
C = session("castep")
to_round(C)
pc = C.prepare_dft(DFTProfile(), n_valid=0)
check("CASTEP path unchanged: .cell/.param written, code castep", (Path(pc["folder"]) / pc["ids"][0] / f"{pc['ids'][0]}.cell").exists() and C.dft_code() == "castep")
fx_c = {"profile": DFTProfile().to_dict(), "rounds": 1, "selected_total": 1, "labeled_total": 1, "valid_total": 0, "lo": 0.1, "hi": 0.5, "members": ["a"]}
check("CASTEP method text and reference unchanged", "with CASTEP" in report.methods_text(fx_c, "en") and "First principles methods using CASTEP" in report.methods_text(fx_c, "en"))
fx_v = dict(fx_c, profile=DFTProfile(code="vasp").to_dict())
check("VASP method text names VASP and cites Kresse & Furthmüller (was CASTEP before)",
      "with VASP" in report.methods_text(fx_v, "en") and "Kresse" in report.methods_text(fx_v, "en") and "CASTEP" not in report.methods_text(fx_v, "en"))

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
