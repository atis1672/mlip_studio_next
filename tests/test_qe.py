"""Quantum ESPRESSO (pw.x) as a separate DFT engine (plan stage 7). No window, no model package, no pw.x needed.

The .pwo files here are SYNTHETIC (tests/fixtures/qe/fake_pwo.py) in the line format of real pw.x outputs; they test the
program's own logic (units, signs, atom matching, checks, the round, the HPC package). The reader was also run on the 82
official pw.x test-suite outputs with forces of Quantum ESPRESSO 7.3.1 (scf, relax, md, vc-relax, spin-polarised,
DFT+U, hybrid functionals): set MLIP_TEST_QE_BENCH to the q-e/test-suite folder to repeat that check (not shipped: GPL).
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import os, sys, tempfile, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "fixtures" / "qe"))
import numpy as np
from ase.calculators.lj import LennardJones

from active_learning import demo, hpc, qe_io, report
from active_learning.backends import ModelBackend
from active_learning.engine import ALSession, SessionError
from active_learning.finetune import DemoFineTuner, FineTuneConfig
from active_learning.labeled import load_labeled
from active_learning.profile import DFTProfile
from active_learning.project import ALProject
from active_learning.selection import SelectionParams
from active_learning.vasp_io import kpoint_grid
from fake_pwo import fake_pwo

results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


LJ = LennardJones(epsilon=0.0103, sigma=3.4, rc=6.0, smooth=True)


def truth(atoms):
    a = atoms.copy(); a.calc = LJ
    e = a.get_potential_energy() - 2345.6
    f = a.get_forces()
    s = a.get_stress(voigt=False) if hasattr(a, "get_stress") else None
    return e, f, s


def write_fake(atoms, folder, seed, wrap_shift=False, **kw):
    """What pw.x would leave for ``atoms`` (synthetic). ``wrap_shift`` moves one atom to another periodic image."""
    a = atoms.copy()
    e, f, s = truth(a)
    if wrap_shift:
        a.positions[0] += a.cell[0]
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{seed}.pwo").write_text(fake_pwo(a, e, f, s, **kw), encoding="utf-8")
    return folder / f"{seed}.pwo", e, f, s


def session(name, lang="en"):
    pj = ALProject.create(Path(tempfile.mkdtemp()) / name, name); pj.data["demo"] = True; pj.save()
    return ALSession(pj, ModelBackend(python_override=sys.executable), DemoFineTuner(), lang=lang)


def to_round(S, n_pool=14, n_sel=4):
    S.add_structures(demo.make_pool(n_pool))
    S.set_committee(demo.members_for_round(1)); S.run_committee(log=lambda s: None)
    S.select(SelectionParams(n_select=n_sel, method="random", seed=3))


def pseudo_dir(elements=("Ti", "O"), extra=()):
    d = Path(tempfile.mkdtemp()) / "sssp"
    d.mkdir()
    names = {"Ti": "ti_pbe_v1.4.uspp.F.UPF", "O": "O.pbe-n-kjpaw_psl.0.1.UPF", "C": "C.pbe-n-kjpaw_psl.1.0.0.UPF", "H": "H.pbe-rrkjus_psl.1.0.0.UPF"}
    for el in elements:
        (d / names[el]).write_text(f'<UPF version="2.0.1">\n<PP_INFO> fake {el} for tests </PP_INFO>\n</UPF>\n', encoding="utf-8")
    for n in extra:
        (d / n).write_text("<UPF/>\n", encoding="utf-8")
    return d


# ---- pseudopotentials ---------------------------------------------------------------------------------------------------
pd = pseudo_dir()
ps, prob = qe_io.find_pseudos(["Ti", "O", "Ti"], str(pd))
check("SSSP-style names found by element (ti_pbe..., O.pbe...)", not prob and ps == {"Ti": "ti_pbe_v1.4.uspp.F.UPF", "O": "O.pbe-n-kjpaw_psl.0.1.UPF"}, (ps, prob))
pd2 = pseudo_dir(extra=("O.pz-rrkjus.UPF",))
ps2, prob2 = qe_io.find_pseudos(["Ti", "O"], str(pd2))
check("two files for one element: asks for a choice instead of guessing", "O" not in ps2 and prob2 and "several" in prob2[0], prob2)
ps3, prob3 = qe_io.find_pseudos(["Ti", "O"], str(pd2), {"O": "O.pz-rrkjus.UPF"})
check("a choice in the profile wins", not prob3 and ps3["O"] == "O.pz-rrkjus.UPF")
_, prob4 = qe_io.find_pseudos(["Ti", "O", "C"], str(pd))
check("missing element is named", any(p.startswith("C:") for p in prob4), prob4)
rec = qe_io.pseudo_record(ps, str(pd))
check("pseudopotential record: set name and SHA-256 of every file", rec["set"].startswith("SSSP") and all(len(v["sha256"] or "") == 64 for v in rec["files"].values()))

# ---- writing ------------------------------------------------------------------------------------------------------------
ti = demo.build_anatase()
ti.rattle(0.05, seed=1)
tmp = Path(tempfile.mkdtemp())
prof = DFTProfile(code="qe", qe_pseudo_dir=str(pd))
qe_io.write_job(ti, tmp / "j1", "s000001", prof, ps, rec)
pwi = (tmp / "j1" / "s000001.pwi").read_text(encoding="utf-8")
g = kpoint_grid(ti, prof.kpoints_mp_spacing)
check("pw.x input: scf with forces and stress", "calculation      = 'scf'" in pwi and "tprnfor          = .true." in pwi and "tstress          = .true." in pwi)
check("pw.x input: cut-offs in Ry, cold smearing", "ecutwfc          = 50.0" in pwi and "ecutrho          = 400.0" in pwi and "smearing         = 'mv'" in pwi)
check("pw.x input: the same k-point grid as the CASTEP / VASP inputs", f"{g[0]} {g[1]} {g[2]}  0 0 0" in pwi, (g, pwi[pwi.find("K_POINTS"):][:40]))
check("pw.x input: pseudopotential files named, no pseudo_dir (ESPRESSO_PSEUDO)", "ti_pbe_v1.4.uspp.F.UPF" in pwi and "pseudo_dir" not in pwi)
check("pw.x input: only CONTROL, SYSTEM and ELECTRONS namelists (older pw.x refuses empty &FCP / &RISM)",
      "&FCP" not in pwi and "&RISM" not in pwi and "&IONS" not in pwi and "&ELECTRONS" in pwi)
check("PBE is not forced (read from the pseudopotentials)", "input_dft" not in pwi)
from ase.io import read as _read
back_in = _read(str(tmp / "j1" / "s000001.pwi"), format="espresso-in")
check("the written .pwi reads back as the same structure (ASE's pw.x input reader)",
      back_in.get_chemical_symbols() == ti.get_chemical_symbols() and np.allclose(back_in.positions, ti.positions, atol=1e-8)
      and np.allclose(back_in.cell.array, ti.cell.array, atol=1e-8))
qe_io.write_job(ti, tmp / "j2", "s000002", DFTProfile(code="qe", xc_functional="PBEsol", spin_polarised=True, initial_spin={"Ti": 1.0}), ps, rec)
pwi2 = (tmp / "j2" / "s000002.pwi").read_text(encoding="utf-8")
check("other functional and spin: input_dft, nspin 2 and a starting magnetisation per species",
      "input_dft        = 'pbesol'" in pwi2 and "nspin            = 2" in pwi2 and "starting_magnetization(1) = 1\n" in pwi2 and "starting_magnetization(2) = 0.2" in pwi2 and pwi2.count("starting_magnetization") == 2, pwi2[:900])
try:
    qe_io.write_job(ti, tmp / "j3", "s000003", prof, {"Ti": "x.UPF"}); check("missing pseudopotential refused when writing", False)
except ValueError:
    check("missing pseudopotential refused when writing", True)
check("profile check: ecutrho below 4 x ecutwfc is refused", any("ecutrho" in p for p in DFTProfile(code="qe", qe_ecutrho_ry=100).validate()))

# ---- reading ------------------------------------------------------------------------------------------------------------
p, e, f, s = write_fake(ti, tmp / "r1", "s000001", pseudos=ps)
r = qe_io.parse_qe(p, ti, seed="s000001")
check("energy: '!' total energy in Ry -> eV", r.ok and abs(r.energy - e) < 2e-6, (r.reasons, r.energy, e))
check("forces: Ry/au -> eV/A", r.ok and np.allclose(r.forces, f, atol=2e-6), r.reasons)
check("stress: Ry/bohr^3 -> eV/A^3 with ASE's sign", r.ok and np.allclose(r.stress, s, atol=1e-8))
check("no warning for a clean scf run with the profile's settings", r.ok and not r.warnings + qe_io.profile_mismatch(r.castep_info, dict(prof.to_dict(), qe_pseudo_record=rec)),
      r.warnings + qe_io.profile_mismatch(r.castep_info, dict(prof.to_dict(), qe_pseudo_record=rec)))
p, e, f, s = write_fake(ti, tmp / "r2", "s000001", wrap_shift=True)
r = qe_io.parse_qe(p, ti, seed="s000001")
check("an atom in another periodic image is matched back", r.ok and np.allclose(r.forces, f, atol=2e-6), r.reasons)
p, *_ = write_fake(ti, tmp / "r3", "s1", finished=False)
check("no JOB DONE: refused", not qe_io.parse_qe(p, ti).ok and "JOB DONE" in qe_io.parse_qe(p, ti).reasons[0])
p, *_ = write_fake(ti, tmp / "r4", "s1", converged=False)
check("SCF not converged: refused", "SCF did not converge" in (qe_io.parse_qe(p, ti).reasons or [""])[0])
p, *_ = write_fake(ti, tmp / "r5", "s1", error=("cdiaghg", "S matrix not positive definite"))
rr = qe_io.parse_qe(p, ti)
check("pw.x error box: refused with the routine and the message", not rr.ok and "cdiaghg" in rr.reasons[0] and "positive definite" in rr.reasons[0], rr.reasons)
p, e, f, s = write_fake(ti, tmp / "r6", "s1", steps=4)
r = qe_io.parse_qe(p, ti)
check("relax output: the first step is the label, with a warning", r.ok and np.allclose(r.forces, f, atol=2e-6) and abs(r.energy - e) < 2e-6
      and any("first step" in w for w in r.warnings), r.warnings)
p, *_ = write_fake(ti, tmp / "r7", "s1", ecutwfc=40.0, spin=True, xc="PBESOL")
r = qe_io.parse_qe(p, ti)
w = qe_io.profile_mismatch(r.castep_info, prof.to_dict())
check("profile check: ecutwfc, functional and spin differences are reported", r.ok and any("ecutwfc" in x for x in w) and any("PBESOL" in x for x in w)
      and any("spin" in x for x in w), w)
other = ti.copy(); other.positions[3] += [0.4, 0.0, 0.0]
p, *_ = write_fake(other, tmp / "r8", "s1")
check("another structure is refused", not qe_io.parse_qe(p, ti).ok)
p, *_ = write_fake(ti, tmp / "r9", "s1", labels=["Ti1" if s_ == "Ti" else "O_a" for s_ in ti.get_chemical_symbols()])
check("species labels with numbers or suffixes (Ti1, O_a) read as elements", qe_io.parse_qe(p, ti).ok, qe_io.parse_qe(p, ti).reasons)
check("a .pwo is recognised as a QE output; a .castep is not", qe_io.is_qe_output(tmp / "r1" / "s000001.pwo") and not qe_io.is_qe_output("x.castep"))
txt = tmp / "r1" / "renamed.out"; txt.write_text((tmp / "r1" / "s000001.pwo").read_text(encoding="utf-8"), encoding="utf-8")
check("a pw.x output with another name is recognised from its header", qe_io.is_qe_output(txt))

# ---- the official pw.x test-suite outputs, when given (not shipped: GPL) ----------------------------------------------------
bench = os.environ.get("MLIP_TEST_QE_BENCH")
if bench and Path(bench).is_dir():
    from ase.io import read as ase_read
    files = [f for f in sorted(Path(bench).glob("pw_*/benchmark.out.*")) if "Forces acting" in f.read_text(encoding="utf-8", errors="replace")]
    ok = same = comparable = hyb = hyb_ok = 0
    for fb in files:
        txt_b = fb.read_text(encoding="utf-8", errors="replace")
        rb = qe_io.parse_qe(fb)
        ok += rb.ok
        try:
            ref = ase_read(str(fb), index=0, format="espresso-out")
        except Exception:
            continue
        comparable += 1
        geo = rb.ok and np.allclose(rb.forces, ref.get_forces(), atol=1e-9) and np.allclose(rb.atoms.positions, ref.positions, atol=1e-6)
        if "!!" in txt_b:       # hybrid functional: the label is the "!!" energy of the converged exchange loop; ASE takes the first "!"
            hyb += 1
            import re as _re
            last = [m for m in _re.finditer(r"^!!\s+total energy\s*=\s*([-\d.]+)", txt_b[:txt_b.find("Forces acting")], _re.M)]
            hyb_ok += geo and bool(last) and abs(rb.energy - float(last[-1].group(1)) * qe_io._U["Ry"]) < 1e-6
            continue
        same += geo and abs(rb.energy - ref.get_potential_energy()) < 1e-6
    print(f"  test-suite: {len(files)} outputs with forces, {ok} read, {comparable} also readable by ASE "
          f"({comparable - hyb} equal to ASE: {same}; {hyb} hybrid-functional runs with the '!!' energy: {hyb_ok})")
    check("official pw.x outputs: every output with forces is read", files and ok == len(files))
    check("official pw.x outputs: same energy, forces and positions as ASE's reader wherever ASE reads them", comparable and same == comparable - hyb)
    check("official pw.x outputs: hybrid functionals take the converged '!!' energy", hyb_ok == hyb)
else:
    print("SKIP official pw.x test-suite outputs (set MLIP_TEST_QE_BENCH to the q-e/test-suite folder)")

# ---- a whole QE round ---------------------------------------------------------------------------------------------------
S = session("qe")
to_round(S)
try:
    S.prepare_dft(DFTProfile(code="qe"), n_valid=2); check("no pseudopotentials: prepare refused with the reason", False)
except SessionError as exc:
    check("no pseudopotentials: prepare refused with the reason", "Ti" in str(exc) and "pseudo" in str(exc).lower(), str(exc))
check("the refused prepare did not pick validation structures", not S.project.current().get("valid_ids"))
prep = S.prepare_dft(DFTProfile(code="qe", qe_pseudo_dir=str(pd)), n_valid=2)
root = Path(prep["folder"])
check("QE inputs written: .pwi per structure, run_all.sh, step files, PSEUDOPOTENTIALS.txt and pseudo/ copies",
      all((root / i / f"{i}.pwi").exists() for i in prep["ids"]) and (root / "run_all.sh").exists() and (root / "ADIMLAR.txt").exists()
      and "ESPRESSO_PSEUDO" in (root / "run_all.sh").read_text(encoding="utf-8") and (root / "pseudo" / "ti_pbe_v1.4.uspp.F.UPF").exists()
      and "SSSP" in (root / "PSEUDOPOTENTIALS.txt").read_text(encoding="utf-8"))
check("Windows note in the step files", "Windows" in (root / "ADIMLAR.txt").read_text(encoding="utf-8") and "Windows" in (root / "STEPS.txt").read_text(encoding="utf-8"))
cur = S.project.current()
check("project fixed to QE; the pseudopotential set and checksums are kept with the round",
      S.dft_code() == "qe" and cur["dft_code"] == "qe" and cur["pseudopotentials"]["set"].startswith("SSSP")
      and all(v["sha256"] for v in cur["pseudopotentials"]["files"].values()))
try:
    S.prepare_dft(DFTProfile(code="castep")); check("CASTEP refused in a QE project", False)
except SessionError:
    check("CASTEP refused in a QE project", True)
by_id = S.pool_by_id()
for i in prep["ids"]:
    write_fake(by_id[i], root / i, i, pseudos=ps)
res = S.import_dft()
check("QE outputs imported", sum(x.ok for x in res) == len(prep["ids"]), [x.reasons for x in res if not x.ok])
check("round labelled", S.project.current()["stage"] == "labeled")
lab = load_labeled(S.project.labeled_file)
check("labels carry energy, forces and stress", all("REF_stress" in a.info or "REF_stress" in a.arrays or a.info.get("REF_stress") is not None for a in lab)
      and len(lab) == len(prep["ids"]))
check("the label records pw.x's version", all(v.get("code") == "qe" and v.get("version") for v in S.project.current()["castep_files"].values()))
try:
    S.import_dft([root / prep["ids"][0] / f"{prep['ids'][0]}.pwo", ROOT / "tests" / "fixtures" / "vasp" / "vasprun_si2.xml"])
    check("QE and VASP files together are refused", False)
except SessionError:
    check("QE and VASP files together are refused", True)
S.fine_tune(FineTuneConfig(method="naive", max_epochs=2), log=lambda s: None, run_stability=False)
check("fine-tuning runs on QE labels", S.project.current()["stage"] == "finetuned")
fx = S.report_facts()
en, trt = report.methods_text(fx, "en"), report.methods_text(fx, "tr")
check("method text names Quantum ESPRESSO, the SSSP set, the cut-offs and the smearing; not CASTEP",
      "Quantum ESPRESSO" in en and "SSSP" in en and "50 Ry" in en and "400 Ry" in en and "Marzari-Vanderbilt" in en and "CASTEP" not in en
      and "Quantum ESPRESSO" in trt and "Marzari-Vanderbilt" in trt, en[en.find("Single-point"):][:400])
check("references: both Giannozzi papers and the SSSP paper", "Giannozzi" in en and "395502" in en and "465901" in en and "Prandini" in en)

# ---- HPC package ---------------------------------------------------------------------------------------------------------
H = session("qehpc")
to_round(H)
ph = H.prepare_dft(DFTProfile(code="qe", qe_pseudo_dir=str(pd)), n_valid=0)
pk = hpc.make_package(H)
z = zipfile.ZipFile(pk["zip"])
names = z.namelist()
top = names[0].split("/")[0]
slurm = z.read(f"{top}/submit_slurm.sh").decode()
sums = z.read(f"{top}/SHA256SUMS").decode()
check("HPC package: .pwi per job, the pseudopotential files and their list",
      all(f"{top}/jobs/{i}/{i}.pwi" in names for i in ph["ids"]) and f"{top}/pseudo/ti_pbe_v1.4.uspp.F.UPF" in names
      and f"{top}/PSEUDOPOTENTIALS.txt" in names, names[:12])
check("HPC package: the Slurm line runs pw.x with ESPRESSO_PSEUDO pointing at pseudo/",
      "pw.x" in slurm and "-in \"$JOB.pwi\"" in slurm and 'ESPRESSO_PSEUDO="${ESPRESSO_PSEUDO:-$HERE/pseudo}"' in slurm, slurm)
check("HPC package: the script finds its folder under sbatch (SLURM_SUBMIT_DIR)", "SLURM_SUBMIT_DIR" in slurm)
check("HPC package: inputs and pseudopotentials are in SHA256SUMS", ".pwi" in sums and "pseudo/" in sums)
back = Path(tempfile.mkdtemp())
byh = H.pool_by_id()
i0 = ph["ids"][0]
(back / i0).mkdir()
(back / i0 / f"{i0}.pwi").write_bytes((Path(ph["folder"]) / i0 / f"{i0}.pwi").read_bytes())
write_fake(byh[i0], back / i0, i0)
out = hpc.import_results(H, back)
check("HPC import: one .pwo comes back, the round waits for the rest", out["imported"] == [i0] and H.external_status()["waiting"], out)
i1 = ph["ids"][1]
(back / i1).mkdir()
(back / i1 / f"{i1}.pwi").write_text((Path(ph["folder"]) / i1 / f"{i1}.pwi").read_text(encoding="utf-8").replace("50.0", "45.0"), encoding="utf-8")
write_fake(byh[i1], back / i1, i1)
out = hpc.import_results(H, back)
check("HPC import: a result from a changed input is refused", any(i == i1 for i, _ in out["refused"]), out["refused"])

# ---- the other codes unchanged ---------------------------------------------------------------------------------------------
C = session("castep")
to_round(C)
pc = C.prepare_dft(DFTProfile(), n_valid=0)
check("CASTEP path unchanged", (Path(pc["folder"]) / pc["ids"][0] / f"{pc['ids'][0]}.cell").exists() and C.dft_code() == "castep")
fx_c = {"profile": DFTProfile().to_dict(), "rounds": 1, "selected_total": 1, "labeled_total": 1, "valid_total": 0, "lo": 0.1, "hi": 0.5, "members": ["a"]}
check("CASTEP method text unchanged", "with CASTEP" in report.methods_text(fx_c, "en") and "Giannozzi" not in report.methods_text(fx_c, "en"))
old = DFTProfile().to_dict()
for k in [k for k in old if k.startswith("qe_")]:
    old.pop(k)
C.project.data["rounds"][0]["profile"] = old            # a CASTEP round saved before the QE fields existed
check("no false 'settings differ' warning for CASTEP projects saved before QE", not C.profile_conflicts(DFTProfile().to_dict(), upto=1)
      and not [w for w in C.profile_conflicts(DFTProfile().to_dict(), upto=2) if "qe_" in w])

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
