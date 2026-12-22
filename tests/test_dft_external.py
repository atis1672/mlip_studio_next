"""External DFT (plan items 5, 6, 7, 7b): one DFT source per project, VASP inputs and outputs, the HPC package with the
waiting round and partial import, the command line, and large structures as "external only". No window, no model package.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import hashlib, json, os, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "fixtures" / "vasp"))
import numpy as np
from ase.build import bulk
from ase.calculators.lj import LennardJones
from ase.io import read

from active_learning import demo, hpc, vasp_io
from active_learning.backends import ModelBackend
from active_learning.engine import ALSession, SessionError
from active_learning.finetune import DemoFineTuner
from active_learning.labeled import load_labeled
from active_learning.profile import DFTProfile
from active_learning.project import ALProject
from active_learning.selection import SelectionParams
from fake_vasprun import vasprun as fake_vasprun

results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


def session(name, lang="en"):
    pj = ALProject.create(Path(tempfile.mkdtemp()) / name, name); pj.data["demo"] = True; pj.save()
    return ALSession(pj, ModelBackend(python_override=sys.executable), DemoFineTuner(), lang=lang)


def to_round(S, n_pool=16, n_sel=4):
    S.add_structures(demo.make_pool(n_pool))
    S.set_committee(demo.members_for_round(1)); S.run_committee(log=lambda s: None)
    S.select(SelectionParams(n_select=n_sel, method="random", seed=3))


LJ = LennardJones(epsilon=0.0103, sigma=3.4, rc=6.0, smooth=True)


def write_fake_vasp(atoms, folder, encut=571.4, converged=True, finished=True, shuffle=True):
    """What a VASP run on this structure would leave: vasprun.xml with toy (LJ) energies and forces, atoms in POSCAR order."""
    a = atoms.copy()
    if shuffle:
        a = a[np.argsort(np.array(a.get_chemical_symbols()), kind="stable")]
    a.calc = LJ
    e, f, st = a.get_potential_energy(), a.get_forces(), a.get_stress(voigt=False)
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=True)
    txt = fake_vasprun(a.get_chemical_symbols(), a.cell.array, a.get_scaled_positions(wrap=False), e - 0.001, e, f, -st / 0.1 * 160.21766208 / 1000 * 1000 / 1,
                       encut=encut, n_scsteps=70 if not converged else 12, finished=finished, kpts=(1, 1, 1))
    (folder / "vasprun.xml").write_text(txt, encoding="utf-8")
    return folder / "vasprun.xml", e, f


# ---- 6. VASP reading -------------------------------------------------------------------------------------------------
fx = ROOT / "tests" / "fixtures" / "vasp" / "vasprun_si2.xml"
r = vasp_io.parse_vasp(fx)
ase_a = read(str(fx), index=-1, format="vasp-xml")
check("vasprun fixture: energy (free) and forces equal ASE's direct read",
      r.ok and abs(r.energy - ase_a.calc.results["free_energy"]) < 1e-12 and np.allclose(r.forces, ase_a.get_forces()), r.reasons)
r0 = vasp_io.parse_vasp(fx, energy_kind="energy")
check("energy(sigma->0) can be chosen", r0.ok and abs(r0.energy - ase_a.get_potential_energy()) < 1e-12)
check("settings read: ENCUT, functional, ISPIN, k-point grid, POTCAR titles (not the POTCAR)",
      r.castep_info["params"]["ENCUT"].startswith("520") and vasp_io.functional_of(r.castep_info["params"]) == "PBE"
      and r.castep_info["kpoint_grid"] == [4, 4, 4] and r.castep_info["potcar_titles"] == ["PAW_PBE Si 05Jan2001"])
try:
    import ase as _ase
    oc = Path(_ase.__file__).parent / "test" / "testdata" / "vasp" / "OUTCAR_example_1"
    if oc.exists():
        ro = vasp_io.parse_vasp(oc)
        ra = read(str(oc), index=-1, format="vasp-out")
        check("OUTCAR (ASE sample): energy and forces equal ASE's direct read",
              ro.ok and abs(ro.energy - ra.calc.results["free_energy"]) < 1e-9 and np.allclose(ro.forces, ra.get_forces()), ro.reasons)
    else:
        print("SKIP OUTCAR sample (not shipped with this ase)")
except Exception as exc:
    check(f"OUTCAR sample ({exc})", False)
tmp = Path(tempfile.mkdtemp())
si = bulk("Si", "diamond", a=5.43)
p_unconv, _, _ = write_fake_vasp(si, tmp / "unconv", converged=False)
check("unconverged electronic loop is refused", not vasp_io.parse_vasp(p_unconv).ok and "converge" in vasp_io.parse_vasp(p_unconv).reasons[0])
p_cut, _, _ = write_fake_vasp(si, tmp / "cut", finished=False)
check("a run that stopped (vasprun.xml cut) is refused", not vasp_io.parse_vasp(p_cut).ok)
w = vasp_io.profile_mismatch(vasp_io.scan(fx), DFTProfile(code="vasp").to_dict())
check("ENCUT different from the profile gives a warning", any("ENCUT" in x for x in w), w)

# ---- 6. VASP inputs and a whole VASP round ----------------------------------------------------------------------------
S = session("vasp")
to_round(S)
prep = S.prepare_dft(DFTProfile(code="vasp", species_pot={"Ti": "Ti_pv"}), n_valid=2)
job = Path(prep["folder"]) / prep["ids"][0]
inc = (job / "INCAR").read_text(encoding="utf-8")
check("VASP inputs: POSCAR, INCAR (ENCUT, GGA=PE), KPOINTS, POTCAR names, no POTCAR",
      (job / "POSCAR").exists() and "ENCUT = 571.4" in inc and "GGA = PE" in inc and (job / "KPOINTS").exists()
      and "Ti_pv" in (job / "POTCAR_NEEDED.txt").read_text(encoding="utf-8") and not (job / "POTCAR").exists())
check("project fixed to VASP", S.dft_code() == "vasp" and S.project.current()["dft_code"] == "vasp")
by_id = S.pool_by_id()
half = prep["ids"][: len(prep["ids"]) // 2]
for i in half:
    write_fake_vasp(by_id[i], job.parent / i)
res = S.import_dft()
check("VASP outputs imported (atoms matched back from the sorted POSCAR order)", sum(x.ok for x in res) == len(half), [x.reasons for x in res])
lab = {a.info["al_id"]: a for a in load_labeled(S.project.labeled_file)}
i0 = half[0]
a0 = by_id[i0].copy(); a0.calc = LJ
check("imported forces are in the pool structure's atom order", np.allclose(lab[i0].arrays["REF_forces"], a0.get_forces(), atol=1e-6))
check("partial VASP import (no HPC package) behaves like CASTEP: labels usable at once", S.project.current()["stage"] == "labeled")
try:
    S.import_castep([demo.write_fake_castep(by_id[prep["ids"][-1]], tmp / "c", prep["ids"][-1])])
    check("CASTEP output refused in a VASP project", False)
except SessionError as exc:
    check("CASTEP output refused in a VASP project, with the reason", "VASP" in str(exc) and "CASTEP" in str(exc), exc)
for i in prep["ids"][len(half):]:
    write_fake_vasp(by_id[i], job.parent / i)
S.import_dft()
check("all VASP labels in: round labelled", S.project.current()["stage"] == "labeled")

# ---- 5. one DFT source: a CASTEP project refuses VASP, old projects stay CASTEP -------------------------------------------
C = session("castep", lang="tr")
to_round(C)
pc = C.prepare_castep(DFTProfile(), n_valid=2)
try:
    C.prepare_dft(DFTProfile(code="vasp"))
    check("VASP inputs refused in a CASTEP project", False)
except SessionError as exc:
    check("VASP inputs refused in a CASTEP project (Turkish reason)", "CASTEP ile" in str(exc), exc)
f_v, _, _ = write_fake_vasp(C.pool_by_id()[pc["ids"][0]], tmp / pc["ids"][0])
try:
    C.import_dft([f_v]); check("VASP import refused in a CASTEP project", False)
except SessionError:
    check("VASP import refused in a CASTEP project", True)
try:
    C.import_dft([f_v, Path(demo.write_fake_castep(C.pool_by_id()[pc["ids"][0]], tmp / "x", pc["ids"][0]))])
    check("a mixed CASTEP + VASP choice is refused whole", False)
except SessionError:
    check("a mixed CASTEP + VASP choice is refused whole", True)
# an "old" project: no dft_code, profiles without "code"
O = session("old")
to_round(O)
O.prepare_castep(DFTProfile(), n_valid=1)
O.project.data.pop("dft_code", None)
for rr in O.project.data["rounds"]:
    if rr.get("profile"):
        rr["profile"].pop("code", None)
    rr.pop("dft_code", None)
O.project.save()
O2 = ALSession(ALProject.open(O.project.root), O.backend, O.tuner, lang="en")
check("old project counts as CASTEP and asks for CASTEP as before", O2.dft_code() == "castep" and O2.next_action()["key"] == "run_castep"
      and "CASTEP" in O2.next_action()["text"])
check("old profile without 'code' is no conflict with a CASTEP profile", O2.profile_conflicts(DFTProfile().to_dict(), upto=2) == [])
check("profile conflict names the DFT code", any("code" in x for x in O2.profile_conflicts(DFTProfile(code="vasp").to_dict(), upto=2)))

# ---- 7. HPC package, waiting round, partial and tampered import ---------------------------------------------------------
H = session("hpc")
to_round(H, n_sel=4)
ph = H.prepare_castep(DFTProfile(), n_valid=2)
pk = hpc.make_package(H)
z = zipfile.ZipFile(pk["zip"]); names = z.namelist()
top = names[0].split("/")[0]
check("package: jobs, manifest, SHA256SUMS, Slurm script, README, job list",
      all(f"{top}/{n}" in names for n in ("manifest.json", "SHA256SUMS", "submit_slurm.sh", "README.txt", "jobs.txt"))
      and pk["n_jobs"] == 6 and all(f"{top}/jobs/{i}/{i}.cell" in names for i in ph["ids"]))
unz = Path(tempfile.mkdtemp())
z.extractall(unz)
ok_sums = all(hashlib.sha256((unz / top / p).read_bytes()).hexdigest() == h for h, p in
              (ln.split("  ", 1) for ln in (unz / top / "SHA256SUMS").read_text(encoding="utf-8").splitlines()))
check("package: every input matches its SHA-256 line", ok_sums)
check("package: Slurm array over all jobs, editable #SBATCH lines", "#SBATCH --job-name" in (unz / top / "submit_slurm.sh").read_text(encoding="utf-8")
      and "sbatch --array=1-6" in (unz / top / "README.txt").read_text(encoding="utf-8"))
check("round marked as waiting, with the date", H.external_status()["waiting"] and H.next_action()["key"] == "external_wait"
      and H.project.data["rounds"][0]["external"]["sent"])
H3 = ALSession(ALProject.open(H.project.root), H.backend, H.tuner, lang="tr")
check("waiting state survives closing and reopening (Turkish text with counts)", H3.next_action()["key"] == "external_wait" and "0/6" in H3.next_action()["text"])
# the cluster runs half of the jobs and sends a zip back
byh = H.pool_by_id()
jobs = unz / top / "jobs"
first = ph["ids"][:3]
for i in first:
    demo.write_fake_castep(byh[i], jobs / i, i)
back = Path(tempfile.mkdtemp()) / "back_half.zip"
with zipfile.ZipFile(back, "w") as zz:
    for i in first:
        for f in (jobs / i).iterdir():
            zz.write(f, f"jobs/{i}/{f.name}")
out = hpc.import_results(H, back)
st = H.external_status()
check("partial import: 3 labels in, round still waiting, 3 missing", len(out["imported"]) == 3 and st["n_done"] == 3 and st["waiting"]
      and len(out["missing"]) == 3 and H.project.current()["stage"] == "inputs", out)
# one remaining job comes back from a changed input
bad = ph["ids"][3]
(jobs / bad / f"{bad}.param").write_text((jobs / bad / f"{bad}.param").read_text(encoding="utf-8") + "\ncut_off_energy : 300 eV\n", encoding="utf-8")
demo.write_fake_castep(byh[bad], jobs / bad, bad)
for i in ph["ids"][4:]:
    demo.write_fake_castep(byh[i], jobs / i, i)
out = hpc.import_results(H, unz / top)
check("a result from a changed input is refused, the others are taken", any(i == bad and "differs" in why for i, why in out["refused"])
      and len(out["imported"]) == 2 and H.external_status()["missing"] == [bad], out["refused"])
(jobs / bad / f"{bad}.param").write_bytes((Path(ph["folder"]) / bad / f"{bad}.param").read_bytes())
out = hpc.import_results(H, unz / top)
check("after the input is restored the last one comes in: round labelled", out["imported"] == [bad] and H.project.current()["stage"] == "labeled"
      and not H.external_status()["waiting"])

# going on with part of the results
W = session("wait")
to_round(W)
pw = W.prepare_castep(DFTProfile(), n_valid=0)
hpc.make_package(W)
bw = W.pool_by_id(); rd = Path(tempfile.mkdtemp())
demo.write_fake_castep(bw[pw["ids"][0]], rd / pw["ids"][0], pw["ids"][0])
hpc.import_results(W, rd)
check("waiting round: one of four in, still waiting", W.project.current()["stage"] == "inputs" and W.external_status()["n_done"] == 1)
W0 = session("wait0"); to_round(W0); W0.prepare_castep(DFTProfile(), n_valid=0); hpc.make_package(W0)
try:
    W0.stop_waiting(); check("going on with nothing back is refused", False)
except SessionError:
    check("going on with nothing back is refused, still waiting", W0.external_status()["waiting"])
W.stop_waiting()
check("'go on with what came back': round labelled, waiting ends", W.project.current()["stage"] == "labeled" and not W.external_status()["waiting"]
      and W.next_action()["key"] == "finetune")
from active_learning import cli
W2 = session("wait2"); to_round(W2); pw2 = W2.prepare_castep(DFTProfile(), n_valid=0); hpc.make_package(W2)
rd2 = Path(tempfile.mkdtemp()); b2 = W2.pool_by_id()
demo.write_fake_castep(b2[pw2["ids"][0]], rd2 / pw2["ids"][0], pw2["ids"][0]); hpc.import_results(W2, rd2)
check("command line 'goon' does the same", cli.main(["goon", str(W2.project.root)]) == 0
      and ALSession(ALProject.open(W2.project.root), None, None).project.current()["stage"] == "labeled")

# ---- 7. command line: no window, works on the project folder ---------------------------------------------------------------
H2 = session("cli")
to_round(H2)
p2 = H2.prepare_castep(DFTProfile(), n_valid=0)
env = dict(os.environ, PYTHONIOENCODING="utf-8"); env.pop("DISPLAY", None)   # the child writes UTF-8, read as UTF-8 below
cp = subprocess.run([sys.executable, "-c", "import sys; sys.argv=['x']; import active_learning.cli as c; "
                     f"rc=c.main(['pack', {str(H2.project.root)!r}]); print('TK', 'tkinter' in sys.modules); sys.exit(rc)"],
                    cwd=str(ROOT), capture_output=True, text=True, env=env, timeout=300, encoding="utf-8", errors="replace")
check("cli pack: runs without a display and without tkinter", cp.returncode == 0 and "TK False" in cp.stdout and '"n_jobs": 4' in cp.stdout, cp.stdout + cp.stderr)
cp = subprocess.run([sys.executable, "-m", "active_learning.cli", "status", str(H2.project.root)], cwd=str(ROOT), capture_output=True, text=True, env=env, timeout=300, encoding="utf-8", errors="replace")
check("cli status: shows the waiting round", cp.returncode == 0 and '"waiting": true' in cp.stdout and '"n_total": 4' in cp.stdout, cp.stdout + cp.stderr)
res_dir = Path(tempfile.mkdtemp())
by2 = H2.pool_by_id()
for i in p2["ids"]:
    demo.write_fake_castep(by2[i], res_dir / i, i)
cp = subprocess.run([sys.executable, "-m", "active_learning.cli", "import", str(H2.project.root), str(res_dir)], cwd=str(ROOT), capture_output=True, text=True, env=env, timeout=300, encoding="utf-8", errors="replace")
H2b = ALSession(ALProject.open(H2.project.root), H2.backend, H2.tuner)
check("cli import: all results in, round labelled", cp.returncode == 0 and H2b.project.current()["stage"] == "labeled", cp.stdout[-500:] + cp.stderr[-500:])

# ---- 7 / 7b. large structures: refused by default, "external only" when allowed, Monte Carlo from them ------------------------
L = session("large")
big = bulk("Ar", "fcc", a=5.26, cubic=True).repeat((5, 5, 5))[:400]
big.info["source"] = "big.cif"
res = L.add_structures([big])
check("default: a 400-atom structure is refused (unchanged behaviour)", not res["added"] and res["rejected_details"][0][1][0]["code"] == "too_many_atoms")
L.set_limits(external_max_atoms=2000)
res = L.add_structures([big])
big_id = L.pool()[-1].info["al_id"]
check("allowed: added as 'external only'", len(res["added"]) == 1 and res["external_only"] == [("big.cif", 400)] and L.pool_by_id()[big_id].info.get("al_external_only"))
small = bulk("Ar", "fcc", a=5.26, cubic=True).repeat((2, 2, 2)); small.info["source"] = "small.cif"
L.add_structures([small])
check("small structures are not marked", not L.pool()[-1].info.get("al_external_only"))
from active_learning.mc import MCParams
member = {"family": "Demo", "variant": "lj", "label": "demo", "options": {"epsilon": 0.0103, "sigma": 3.4, "rc": 6.0}}
out = L.monte_carlo(member, ids=[big_id], params=MCParams(temperature_k=50.0, n_equil=20, n_prod=60, thin=20, seed=1))
added = [a for a in L.pool() if a.info["al_id"] in out["added"]]
check("7b: Monte Carlo starts from the 400-atom structure; its samples are 'external only'",
      len(added) >= 2 and all(a.info.get("al_external_only") and len(a) == 400 for a in added), (len(added), out.get("rejected")))
L.set_limits(mc_start_max_atoms=300)
try:
    L.monte_carlo(member, ids=[big_id], params=MCParams(n_equil=1, n_prod=2, thin=1)); check("MC start limit is separate", False)
except SessionError:
    check("MC start limit is separate from the DFT limit", L.limits()["local_dft_max_atoms"] == 300 and L.limits()["mc_start_max_atoms"] == 300)
L2 = ALSession(ALProject.open(L.project.root), L.backend, L.tuner)
check("limits are kept in the project", L2.limits()["external_max_atoms"] == 2000)

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
