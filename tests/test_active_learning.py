"""Tests for MLIP Active Learning Studio (no ML packages needed: the demo world uses Lennard-Jones models)."""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import json, os, sys, tempfile
from pathlib import Path
PROJ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJ))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
import numpy as np
from ase.build import bulk

from active_learning import demo
from active_learning.backends import ModelBackend
from active_learning.castep_io import _cell_mismatch_message, parse_castep, write_job, write_cell, write_param, scan_text
from active_learning.engine import ALSession, SessionError, base_member_index, foundation_member
from active_learning.finetune import FineTuneConfig, DemoFineTuner, MaceFineTuner, build_command, parse_help_flags, archive_stale_outputs, find_model_file
from active_learning.fingerprint import fingerprint, fingerprints, species_universe
from active_learning.labeled import load_labeled, split_roles
from active_learning.pool import check_structure, rattle_variants, strain_variants, load_structures
from active_learning.profile import DFTProfile
from active_learning.constants import ST_REJECTED
from active_learning.project import (ALProject, ProjectError, create_named, default_projects_root, folder_name_for,
                                     list_projects, resolve_project_folder)
from active_learning.report import check_numbers, methods_text, tune_summary_lines
from active_learning.selection import SelectionParams, select, suggest_thresholds
from active_learning.explain import explain
from active_learning.uncertainty import per_atom_force_std, structure_uncertainty

results = []
def check(name, cond, extra=""):
    results.append((name, bool(cond))); print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))

# ---- uncertainty ------------------------------------------------------------------------------
f = np.zeros((3, 2, 3)); f[0, 0] = [1, 0, 0]; f[1, 0] = [-1, 0, 0]; f[2, 0] = [0, 0, 0]
s = per_atom_force_std(f)
check("std of force vectors", abs(s[0] - np.sqrt(2.0 / 3.0)) < 1e-12 and s[1] == 0)
check("structure score is the max atom", structure_uncertainty(f)["atom"] == 0)
try:
    per_atom_force_std(f[:1]); check("one member rejected", False)
except ValueError:
    check("one member rejected", True)

# ---- fingerprint ------------------------------------------------------------------------------
tio2 = demo.build_anatase()
sp = species_universe([tio2])
big = tio2.repeat((2, 2, 1))
d_size = np.linalg.norm(fingerprint(tio2, sp) - fingerprint(big, sp))
vac = tio2.repeat((2, 2, 2)); del vac[0]
perfect = tio2.repeat((2, 2, 2))
noise = perfect.copy(); noise.rattle(0.01, seed=1)
d_vac = np.linalg.norm(fingerprint(vac, sp) - fingerprint(perfect, sp))
d_noise = np.linalg.norm(fingerprint(noise, sp) - fingerprint(perfect, sp))
check("fingerprint independent of cell size", d_size < 0.05 * np.linalg.norm(fingerprint(tio2, sp)), d_size)
check("single vacancy is clearly larger than 0.01 A rattle noise", d_vac > 1.5 * d_noise, (d_vac, d_noise))
other = bulk("Cu", "fcc", a=3.6, cubic=True)
check("species resolved: different elements differ", np.linalg.norm(fingerprint(other, ["Cu", "O", "Ti"]) - fingerprint(tio2, ["Cu", "O", "Ti"])) > 0.1)

# ---- selection --------------------------------------------------------------------------------
rng = np.random.default_rng(3)
u = np.array([0.01, 0.2, 0.3, 0.25, 2.0, 0.4, 0.05, 0.31])
fp = rng.normal(size=(8, 6)); fp[2] = fp[7] + 1e-4       # structure 2 and 7 nearly identical
r1 = select(u, fp, np.zeros((0, 6)), SelectionParams(n_select=3, lo=0.15, hi=1.0))
r2 = select(u, fp, np.zeros((0, 6)), SelectionParams(n_select=3, lo=0.15, hi=1.0))
st = {x.index: x.status for x in r1.records}
check("below lower threshold = well_known", st[0] == "well_known" and st[6] == "well_known")
check("above upper threshold = flagged, not picked", st[4] == "flagged")
check("cold start: first pick is the most uncertain candidate", r1.selected()[0].index == 5 and r1.cold_start)
check("near-identical structures are not picked together", not ({2, 7} <= {x.index for x in r1.selected()}))
check("selection deterministic", [x.index for x in r1.selected()] == [x.index for x in r2.selected()])
check("n_select respected", len(r1.selected()) == 3)
lab = fp[[5, 1]]
r3 = select(u, fp, lab, SelectionParams(n_select=2, lo=0.15, hi=1.0))
check("with labelled set: diversity measured against it", all(x.diversity is not None for x in r3.selected()) and not r3.cold_start)
lo, hi = suggest_thresholds(u); check("suggested thresholds ordered", 0 < lo < hi)
txt = explain(r1.selected()[0], r1, "tr", "O12", "s000006")
check("explanation (tr) has numbers and atom", "0,40" in txt and "O12" in txt and "0,15" in txt, txt)
check("explanation (en) uses decimal point", "0.40" in explain(r1.selected()[0], r1, "en"))
check("flagged explanation warns", "fiziksel" in explain([x for x in r1.records if x.status == "flagged"][0], r1, "tr"))

# ---- profile and CASTEP input -----------------------------------------------------------------
prof = DFTProfile()
check("default profile valid", prof.validate() == [])
check("defaults follow the real Materials Studio run (571.4 eV, 0.04 1/A, PBE)", prof.cut_off_energy_ev == 571.4 and prof.kpoints_mp_spacing == 0.04 and prof.xc_functional == "PBE")
check("bad profile detected", DFTProfile(cut_off_energy_ev=10).validate() != [])
cell = write_cell(tio2, prof); param = write_param(prof)
check("cell has blocks and k spacing", "%BLOCK LATTICE_CART" in cell and "%BLOCK POSITIONS_FRAC" in cell and "KPOINTS_MP_SPACING : 0.04" in cell)
check("param: single point, stress on", "TASK : SinglePoint" in param and "CALCULATE_STRESS : TRUE" in param and "CUT_OFF_ENERGY : 571.4 eV" in param)
spin = DFTProfile(spin_polarised=True, initial_spin={"Ti": 1.0})
check("initial spin written", "SPIN=1" in write_cell(tio2, spin) and "SPIN_POLARISED : TRUE" in write_param(spin))
tmp = Path(tempfile.mkdtemp())
write_job(tio2, tmp / "j1", "j1", prof)
check("job files written", all((tmp / "j1" / n).exists() for n in ("j1.cell", "j1.param", "j1.cif", "order.json")))

# ---- .castep parsing --------------------------------------------------------------------------
frame = demo.make_pool(3)[1]
good = demo.write_fake_castep(frame, tmp / "c", "good")
r = parse_castep(good, frame)
E, F, S = demo.label(frame)
check("parse: ok", r.ok, r.reasons)
check("parse: energy is the free energy", r.ok and abs(r.energy - (E - 0.0001)) < 1e-6)
check("parse: forces match", r.ok and np.abs(r.forces - F).max() < 1e-4)
check("parse: stress read (3x3)", r.ok and r.stress is not None and np.abs(r.stress - S).max() < 1e-6)
perm = frame[np.random.default_rng(5).permutation(len(frame))]
rp = parse_castep(demo.write_fake_castep(perm, tmp / "c", "perm"), perm)
Ep, Fp, Sp = demo.label(perm)
check("parse: forces go back to the original atom order", rp.ok and np.abs(rp.forces - Fp).max() < 1e-4, rp.reasons)
bad = parse_castep(demo.write_fake_castep(frame, tmp / "c", "bad", converged=False), frame)
check("reject: SCF not converged", (not bad.ok) and "converge" in " ".join(bad.reasons))
cut = parse_castep(demo.write_fake_castep(frame, tmp / "c", "cut", finish=False), frame)
check("reject: unfinished run", (not cut.ok) and "finish" in " ".join(cut.reasons))
moved = frame.copy(); moved.positions[0] += 0.4
check("reject: atoms do not match written structure", not parse_castep(good, moved).ok)
other_cell = frame.copy(); other_cell.set_cell(other_cell.cell.array * 1.05, scale_atoms=True)
check("reject: different cell", not parse_castep(good, other_cell).ok)
check("reject: missing file", not parse_castep(tmp / "nope.castep", frame).ok)
geo = Path(tmp / "c" / "geo.castep"); geo.write_text(good.read_text(encoding="utf-8").replace("single point energy", "geometry optimization"), encoding="utf-8")
check("reject: not a single point", not parse_castep(geo, frame).ok)
check("scan_text finds normal end", scan_text(good.read_text(encoding="utf-8"))["normal_end"])

# ---- a real Materials Studio 2017 file (tests/fixtures) ------------------------------------------
from ase import Atoms as _A
_cell = [[3.7845, 0, 0], [0, 3.7845, 0], [0, 0, 9.5143]]
_sp = [("O", (0, 0, .2081)), ("O", (.5, .5, .7081)), ("O", (0, .5, .4581)), ("O", (.5, 0, .9581)), ("O", (.5, 0, .5419)), ("O", (0, .5, .0419)),
       ("O", (.5, .5, .2919)), ("O", (0, 0, .7919)), ("Ti", (0, 0, 0)), ("Ti", (.5, .5, .5)), ("Ti", (0, .5, .25)), ("Ti", (.5, 0, .75))]
_orig = _A([s for s, _ in _sp[::-1]], scaled_positions=[p for _, p in _sp[::-1]], cell=_cell, pbc=True)
_real = PROJ / "tests" / "fixtures" / "ms2017_anatase.castep"
rr = parse_castep(_real, _orig)
check("real MS2017 file: accepted", rr.ok, rr.reasons)
check("real MS2017 file: free energy", rr.ok and abs(rr.energy + 9913.348168121) < 1e-6)
check("real MS2017 file: forces mapped to original order (Ti4 is first in the reversed original)", rr.ok and abs(rr.forces[0][0] + 0.00004) < 1e-9 and abs(rr.forces[-1][2] - 0.09411) < 1e-9, str(rr.forces[:1]) if rr.ok else "")
check("real MS2017 file: missing stress is a warning, not a rejection", rr.ok and rr.stress is None and any("stress" in w for w in rr.warnings))
check("real MS2017 file: cut-off, functional, k-grid recognised", rr.castep_info.get("cut_off_ev") == 571.4 and rr.castep_info.get("mp_grid") == [7, 7, 3] and "Perdew" in rr.castep_info.get("functional_text", ""))
mm = ALSession._profile_mismatch(rr.castep_info, {"cut_off_energy_ev": 500, "xc_functional": "PBE", "kpoints_mp_spacing": 0.05}, _orig)
check("real file vs draft profile: cut-off and k-grid warned, PBE name accepted", len(mm) == 2 and any("571" in m for m in mm) and any("7x7x3" in m for m in mm), mm)
check("real file vs matching profile: no warning", ALSession._profile_mismatch(rr.castep_info, {"cut_off_energy_ev": 571.4, "xc_functional": "PBE", "kpoints_mp_spacing": 0.04}, _orig) == [])

rs = parse_castep(PROJ / "tests" / "fixtures" / "ms2017_anatase_stress.castep", _orig)
check("real file with stress: accepted", rs.ok, rs.reasons)
check("real file with stress: last of the 3 finite-basis energies is used (571.4 eV level)", rs.ok and abs(rs.energy + 9913.348168072) < 1e-6, rs.energy)
check("real file with stress: stress read in eV/A^3 (-4.886 GPa)", rs.ok and rs.stress is not None and abs(rs.stress[0][0] + 4.886163 / 160.21766208) < 1e-6 and abs(rs.stress[2][2] + 6.204379 / 160.21766208) < 1e-6, str(rs.stress))
check("real file with stress: pressure sign consistent (-trace/3 = +5.3256 GPa)", rs.ok and abs(-np.trace(rs.stress) / 3 * 160.21766208 - 5.3256) < 1e-3)
check("real file with stress: no stress warning", rs.ok and not any("stress" in w for w in rs.warnings))

# round trip: structure written by this program -> Materials Studio 2017 -> .castep
_o = json.loads((PROJ / "tests" / "fixtures" / "ms2017_roundtrip_order.json").read_text(encoding="utf-8"))
_written = _A(_o["symbols"], scaled_positions=_o["scaled_positions"], cell=_o["cell"], pbc=True)
rt = parse_castep(PROJ / "tests" / "fixtures" / "ms2017_roundtrip_s000001.castep", _written)
check("round trip (program CIF -> Materials Studio): accepted without warnings", rt.ok and not rt.warnings, (rt.reasons, rt.warnings))
check("round trip: forces and stress read, atom order kept", rt.ok and abs(rt.forces[0][0] + 0.16716) < 1e-9 and abs(rt.forces[11][2] - 3.16128) < 1e-9 and rt.stress is not None and abs(rt.stress[1][1] * 160.21766208 + 12.774227) < 1e-4)
check("round trip: matching profile gives no warning", ALSession._profile_mismatch(rt.castep_info, {"cut_off_energy_ev": 571.4, "xc_functional": "PBE", "kpoints_mp_spacing": 0.04}, _written) == [])

# triclinic cell whose orientation is lost in the CIF (Materials Studio re-orients it)
from scipy.spatial.transform import Rotation as _Rot
tri = demo.make_pool(8)[3]
tri.set_cell(tri.cell.array @ np.array([[1.0, 0.02, 0.01], [0.0, 1.0, -0.015], [0.0, 0.0, 1.0]]), scale_atoms=True)
_Rm = _Rot.from_euler("zyx", [31, -17, 8], degrees=True).as_matrix()
tri_rot = tri.copy(); tri_rot.set_cell(tri.cell.array @ _Rm, scale_atoms=False); tri_rot.positions = tri.positions @ _Rm
Et, Ft, St = demo.label(tri)
rtri = parse_castep(demo.write_fake_castep(tri_rot, tmp / "c", "tri"), tri)
check("re-oriented triclinic cell is accepted", rtri.ok, rtri.reasons)
check("forces and stress are rotated back to the written frame", rtri.ok and np.abs(rtri.forces - Ft).max() < 1e-4 and np.abs(rtri.stress - St).max() < 1e-6, (np.abs(rtri.forces - Ft).max() if rtri.ok else ""))
sheared = tri.copy(); sheared.set_cell(tri.cell.array @ np.array([[1.0, 0.1, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]), scale_atoms=True)
check("a really different (sheared) cell is still rejected", not parse_castep(demo.write_fake_castep(sheared, tmp / "c", "sh"), tri).ok)

# ---- pool helpers -----------------------------------------------------------------------------
check("check_structure accepts anatase", check_structure(tio2) == [])
crash = tio2.copy(); crash.positions[1] = crash.positions[0] + 0.3
check("check_structure finds close atoms", any("too close" in p for p in check_structure(crash)))
nocell = tio2.copy(); nocell.set_cell([0, 0, 0])
check("check_structure needs a cell", any("cell" in p for p in check_structure(nocell)))
check("rattle/strain variants", len(rattle_variants(tio2, 3)) == 3 and len(strain_variants(tio2, 2)) == 2)
# reasons as codes, in Turkish and English (plan item 1b)
from active_learning.pool import problem_text, rejection_lines, structure_problems
big502 = tio2.repeat((5, 5, 2))[:502] if len(tio2.repeat((5, 5, 2))) >= 502 else tio2.repeat((6, 6, 2))[:502]
codes = structure_problems(big502)
check("502 atoms: code too_many_atoms with the numbers", any(c["code"] == "too_many_atoms" and c["n"] == 502 and c["limit"] == 300 for c in codes), codes)
check("502 atoms: Turkish and English sentences",
      problem_text(codes[0], "tr") == "502 atom: DFT maliyeti çok yüksek (sınır 300)" and
      problem_text(codes[0], "en") == "502 atoms: DFT cost will be very high (limit 300)")
cc = structure_problems(crash)[0]
check("close atoms: code with the pair and the distance", cc["code"] == "too_close" and cc["d"] < 0.6 and problem_text(cc, "tr").endswith(f"{cc['d']:.2f} Å".replace(".", ",")))
check("check_structure keeps its English sentences", check_structure(big502) == ["502 atoms: DFT cost will be very high (limit 300)"])
rl_tr = rejection_lines([("MIL125.cif", codes), ("x.cif", [cc])], "tr")
rl_en = rejection_lines([("MIL125.cif", codes), ("x.cif", [cc])], "en")
check("box lines: every file once, Workbench hint in both languages",
      rl_tr[0].startswith("• MIL125.cif: 502 atom") and rl_tr[1].startswith("• x.cif: atomlar çok yakın") and
      "Workbench'te MLIP ile hesaplayabilirsin" in rl_tr[-1] and "in the Workbench" in rl_en[-1])
check("box lines: no Workbench hint without an atom limit", not any("Workbench" in x for x in rejection_lines([("x.cif", [cc])], "tr")))
from ase.io import write as ase_write
ase_write(str(tmp / "t.xyz"), [tio2, tio2], format="extxyz")
check("multi-frame file gives several structures", len(load_structures(tmp / "t.xyz")) == 2)

# ---- project ----------------------------------------------------------------------------------
proot = Path(tempfile.mkdtemp()) / "proj"
pr = ALProject.create(proot, "test")
check("project folders", all((proot / d).is_dir() for d in ("pool", "rounds", "labeled", "profile", "report")))
check("project reopens", ALProject.open(proot).data["name"] == "test")
try:
    ALProject.create(proot, "again"); check("create twice refused", False)
except ProjectError:
    check("create twice refused", True)
d = json.loads((proot / "project.json").read_text(encoding="utf-8")); d["schema_version"] = 99
(proot / "project.json").write_text(json.dumps(d), encoding="utf-8")
try:
    ALProject.open(proot); check("newer schema refused", False)
except ProjectError:
    check("newer schema refused", True)
(proot / "project.json").write_text("{broken", encoding="utf-8")
try:
    ALProject.open(proot); check("damaged project.json reported", False)
except ProjectError:
    check("damaged project.json reported", True)

# ---- fine-tune command ------------------------------------------------------------------------
cfg = FineTuneConfig(method="replay")
cmd, notes = build_command(cfg, "py", "n", "t.xyz", "v.xyz", 1, atomic_numbers=[8, 22], flags=None, has_stress=True)
check("replay flags", "--multiheads_finetuning=True" in cmd and "--pt_train_file=mp" in cmd and "--atomic_numbers=[8, 22]" in cmd)
check("keys match labelled file", "--energy_key=REF_energy" in cmd and "--forces_key=REF_forces" in cmd and "--stress_key=REF_stress" in cmd)
_ns, _ = build_command(FineTuneConfig(), "py", "n", "t.xyz", None, 1, flags=None, has_stress=False)
check("command without stresses or a validation file: no empty --stress_key / --valid_file (MACE stops at them)", not any(c.startswith(("--stress_key", "--valid_file")) for c in _ns), _ns)
cmd2, notes2 = build_command(FineTuneConfig(method="lora"), "py", "n", "t.xyz", None, 1, flags={"--name", "--foundation_model", "--train_file", "--lora", "--lora_rank"})
check("lora flags", "--lora=True" in cmd2 and "--lora_rank=4" in cmd2)
check("unsupported flags are left out and reported", "--E0s=average" not in cmd2 and any("--E0s" in n for n in notes2))
check("help parser", {"--lr", "--E0s"} <= parse_help_flags("  --lr LR   x\n  --E0s E0S"))
bad_pre = MaceFineTuner(python="/nonexistent/python").preflight()
check("preflight reports a missing MACE environment", bad_pre["ok"] is False and bad_pre["problems"])

# stale checkpoints of an earlier run with the same name must not be picked up (found in the anatase trial: a naive epoch-39 file beat the LoRA run's epoch-23 file)
_wd = Path(tempfile.mkdtemp(prefix="al_stale_"))
(_wd / "checkpoints").mkdir()
(_wd / "logs").mkdir()
for _f in ("r001_s1.model", "r001_s1_compiled.model", "checkpoints/r001_s1_run-1_epoch-39.pt", "checkpoints/r001_s1_run-1.model", "logs/r001_s1_run-1.log",
           "r001_s10.model", "checkpoints/r001_s2_run-2_epoch-38.pt", "unrelated.txt"):
    (_wd / _f).write_text("x", encoding="utf-8")
_moved = archive_stale_outputs(_wd, "r001_s1")
check("stale outputs of the same run name are moved", len(_moved) == 5 and not (_wd / "r001_s1.model").exists() and not (_wd / "checkpoints" / "r001_s1_run-1_epoch-39.pt").exists())
check("other seeds, longer names and unrelated files stay", (_wd / "r001_s10.model").exists() and (_wd / "checkpoints" / "r001_s2_run-2_epoch-38.pt").exists() and (_wd / "unrelated.txt").exists())
check("moved files are kept, not deleted", len(list((_wd / "_old").rglob("*.pt"))) == 1 and len(list((_wd / "_old").rglob("*"))) >= 6)
check("archived models are not found as the model", find_model_file(_wd, "r001_s1") is None)
check("nothing to move the second time", archive_stale_outputs(_wd, "r001_s1") == [])

# child programs must not open console windows (the app starts with pythonw; every model-environment python.exe showed its own window)
from active_learning.backends import no_window as _nw
_kw = _nw()
check("child processes get no console window on Windows only", (_kw == {}) if os.name != "nt" else (_kw.get("creationflags", 0) & 0x08000000 == 0x08000000))

# the window starts in the language the Workbench uses and writes a change back to the same setting
import tempfile as _tf
from active_learning.lang import save_language as _save_lang, shared_language as _shared_lang
_old_dir, _old_env = os.environ.get("MLIP_STUDIO_SETTINGS_DIR"), os.environ.pop("MLIP_STUDIO_LANG", None)
with _tf.TemporaryDirectory() as _sd:
    os.environ["MLIP_STUDIO_SETTINGS_DIR"] = _sd
    from services.i18n import i18n as _i18n
    _i18n.set_language("en", persist=False)
    check("window follows the shared language (en)", _shared_lang() == "en")
    _i18n.set_language("tr", persist=False)
    check("window follows the shared language (tr)", _shared_lang() == "tr")
    _save_lang("en")
    check("a change in the window is saved to the shared setting", json.loads((Path(_sd) / "settings.json").read_text(encoding="utf-8")).get("language") == "en" and _shared_lang() == "en")
    _save_lang("EN"); _save_lang("TR")
    check("language choice is case-insensitive and ends as tr", _shared_lang() == "tr")
if _old_dir is None:
    os.environ.pop("MLIP_STUDIO_SETTINGS_DIR", None)
else:
    os.environ["MLIP_STUDIO_SETTINGS_DIR"] = _old_dir
if _old_env is not None:
    os.environ["MLIP_STUDIO_LANG"] = _old_env

# ---- number check and report text -------------------------------------------------------------
check("number check passes for reformatting", check_numbers("RMSE 0,12 ve 3 tur", "RMSE 0.12 ve 3 tur")["ok"])
chk = check_numbers("RMSE 0,12 ve 3 tur", "RMSE 0,21 ve 3 tur")
check("number check catches a changed number", (not chk["ok"]) and chk["missing"] == ["0.12"] and chk["added"] == ["0.21"])

# a new round with no candidates left (everything labelled) asks for new structures, not for a committee run
from active_learning.constants import ST_LABELED as _STL
_r2 = Path(tempfile.mkdtemp()) / "nocand"
_p2 = ALProject.create(_r2, "nocand")
_S2 = ALSession(_p2, ModelBackend(python_override=sys.executable), DemoFineTuner(), lang="en")
_S2.add_structures(demo.make_pool(4))
_S2.set_committee(demo.members_for_round(1))
check("with candidates the next step is the committee", _S2.next_action()["key"] == "run_committee")
for _a in _S2.pool():
    _p2.set_status(_a.info["al_id"], _STL)
check("no candidates left: next step is to add structures", _S2.next_action()["key"] == "add_pool" and "No candidate" in _S2.next_action()["text"])
_S2.lang = "tr"
check("no candidates left: Turkish text", "aday" in _S2.next_action()["text"])

# ---- the whole loop with the demo world -------------------------------------------------------
backend = ModelBackend(python_override=sys.executable)
tuner = DemoFineTuner()
root = Path(tempfile.mkdtemp()) / "demo"
pj = ALProject.create(root, "demo")
S = ALSession(pj, backend, tuner, lang="en")
check("next action: add pool", S.next_action()["key"] == "add_pool")
add = S.add_structures(demo.make_pool(24) + [crash])
check("pool: 24 added, close-atom structure rejected", len(add["added"]) == 24 and len(add["rejected"]) == 1, add)
check("pool: reasons also as codes for the box", add["rejected_details"] and add["rejected_details"][0][1][0]["code"] == "too_close"
      and add["rejected"][0][1][0].startswith("atoms too close"))
add2 = S.add_structures(demo.make_pool(24))
check("pool: duplicates are skipped", add2["duplicates"] == 24 and not add2["added"])
check("next action: choose committee", S.next_action()["key"] == "set_committee")
S.set_committee(demo.members_for_round(1))
check("next action: run committee", S.next_action()["key"] == "run_committee")
logs = []
com = S.run_committee(log=logs.append)
check("committee ran through the worker process", len(com["ids"]) == 24 and any("[PROGRESS]" in l for l in logs))
u1 = np.array(com["uncertainty"])
check("committee uncertainty finite and varied", np.isfinite(u1).all() and u1.std() > 0)
sel = S.select(SelectionParams(n_select=6))
check("6 selected", len(sel["selected_ids"]) == 6 and sel["cold_start"])
check("explanations written", (pj.round_dir(1) / "explanations_tr.txt").read_text(encoding="utf-8").count("\n") == 6)
sel_b = S.select(SelectionParams(n_select=4))
check("re-running selection replaces the previous one", len(sel_b["selected_ids"]) == 4 and S.counts()["selected"] == 4)
sel_d = S.select(SelectionParams(n_select=4, method="d_optimal"))
check("D-optimal selection through the session: 4 picks, method and gains recorded", len(sel_d["selected_ids"]) == 4 and S.counts()["selected"] == 4
      and sel_d["params"]["method"] == "d_optimal" and all(r["gain"] is not None for r in sel_d["rows"] if r["status"] == "selected"), sel_d["params"])
check("D-optimal explanations are written", (pj.round_dir(1) / "explanations_tr.txt").read_text(encoding="utf-8").count("D-optimallik") == 4)
sel = S.select(SelectionParams(n_select=6))
try:
    S.prepare_castep(DFTProfile(cut_off_energy_ev=10)); check("bad profile blocks CASTEP preparation", False)
except SessionError:
    check("bad profile blocks CASTEP preparation", True)
prep = S.prepare_castep(DFTProfile(), n_valid=4, seed=11)
check("CASTEP folders for selected + validation structures", len(prep["ids"]) == 10 and all((Path(prep["folder"]) / i / f"{i}.cell").exists() for i in prep["ids"]))
steps = Path(prep["folder"])
check("batch and instruction files", all((steps / n).exists() for n in ("run_all.bat", "run_all.sh", "ADIMLAR.txt", "STEPS.txt")))
check("Materials Studio guide written with profile values", "571.4" in (steps / "MATERIALS_STUDIO_STEPS.txt").read_text(encoding="utf-8") and "PBE" in (steps / "MATERIALS_STUDIO_ADIMLAR.txt").read_text(encoding="utf-8"))
check("bat file uses CRLF, sh file LF", b"\r\n" in (steps / "run_all.bat").read_bytes() and b"\r" not in (steps / "run_all.sh").read_bytes())
check("validation structures are not in the selection", not (set(pj.current()["valid_ids"]) & set(pj.current()["selected_ids"])))
check("next action: run CASTEP", S.next_action()["key"] == "run_castep")
by_id = S.pool_by_id()
for i in prep["ids"][:-1]:
    demo.write_fake_castep(by_id[i], steps / i, i)
demo.write_fake_castep(by_id[prep["ids"][-1]], steps / prep["ids"][-1], prep["ids"][-1], converged=False)
imp = S.import_castep()
check("9 imported, 1 rejected with a reason", sum(r.ok for r in imp) == 9 and sum(not r.ok for r in imp) == 1)
lab = load_labeled(pj.labeled_file)
tr, va = split_roles(lab)
check("labelled set has train and validation roles", len(tr) + len(va) == 9 and len(va) >= 3)
check("labels carry REF keys", all("REF_energy" in a.info and "REF_forces" in a.arrays and "REF_stress" in a.info for a in lab))
check("matching profile gives no mismatch warning", S._profile_mismatch({"cut_off_ev": 500.0, "functional_text": "Perdew Burke Ernzerhof (PBE)"}, {"cut_off_energy_ev": 500, "xc_functional": "PBE"}) == [])
check("cut-off and functional mismatch are warned", len(S._profile_mismatch({"cut_off_ev": 340.0, "functional_text": "Local Density Approximation"}, {"cut_off_energy_ev": 500, "xc_functional": "PBE"})) == 2)
check("cut-off read from .castep text", scan_text(good.read_text(encoding="utf-8")).get("cut_off_ev") == 571.4)
imp2 = S.import_castep()
check("importing again does not duplicate", len(load_labeled(pj.labeled_file)) == 9)
check("rejected one stays selected (can be re-run)", pj.status_of(prep["ids"][-1]) == "selected")
ft = S.fine_tune(FineTuneConfig(), log=logs.append)
m = ft["metrics"]
check("validation statistics are part of the metrics", "stats_warnings" in m and "force_after_ci" in m and m["force_after_ci"]["lo"] <= m["force_after_ci"]["hi"], sorted(m))
check("paired before/after change is reported and consistent", "paired" in m and abs(m["paired"]["after"] - m["force_rmse_after"]) < 1e-9 and abs(m["paired"]["before"] - m["force_rmse_before"]) < 1e-9, m.get("paired"))
check("the metrics stay JSON-serialisable", bool(json.dumps(m, default=str)))
from active_learning.report import statistics_lines, symmetry_lines
_sym = ft.get("symmetry")
check("symmetry check ran for every tuned model", _sym and _sym["n_structures"] >= 1 and len(_sym["members"]) == len(S.committee_members()), _sym)
check("the demo models respect the symmetries", all(r["ok"] for mm in _sym["members"] for r in mm["rows"]) and all(len(mm["rows"]) == 3 for mm in _sym["members"]), _sym)
check("symmetry lines say OK", all("OK" in x for x in symmetry_lines(_sym, True)) and len(symmetry_lines(_sym, True)) == len(_sym["members"]))
_broken = {"n_structures": 3, "members": [{"label": "X", "rows": [{"kind": "rotation", "n": 3, "max_dE_per_atom": 0.2, "max_dF": 0.5, "ok": False}]}]}
check("a broken symmetry is named and the model is not trusted", "BOZUK" in symmetry_lines(_broken, True)[0] and "güvenmeyin" in symmetry_lines(_broken, True)[0])
check("symmetry result is in the manifest", S.read_manifest() is not None and (S.read_manifest()["finetune"] or {}).get("symmetry") is not None)
check("no symmetry lines when nothing was run", symmetry_lines(None, True) == [])
from active_learning.report import conservation_lines
_cons = ft.get("conservation")
check("energy conservation ran on the first tuned model", _cons and _cons["n_structures"] >= 1 and len(_cons["rows"]) == _cons["n_structures"], _cons)
check("the demo model conserves energy", all(r["ok"] and abs(r["drift_ev_atom_ps"]) <= _cons["limit_ev_atom_ps"] for r in _cons["rows"]), _cons)
check("conservation lines say OK", len(conservation_lines(_cons, True)) == 1 and "OK" in conservation_lines(_cons, True)[0] and "OK" in conservation_lines(_cons, False)[0])
_cbad = {"n_structures": 3, "label": "X", "steps": 200, "dt_fs": 0.5, "limit_ev_atom_ps": 1e-3,
         "rows": [{"index": 1, "ok": False, "drift_ev_atom_ps": 0.2, "fluct_ev_atom": 0.1, "steps": 200, "dt_fs": 0.5}]}
check("a drifting model is named and not trusted", "KAYIYOR" in conservation_lines(_cbad, True)[0] and "güvenmeyin" in conservation_lines(_cbad, True)[0] and "DRIFTS" in conservation_lines(_cbad, False)[0])
check("conservation result is in the manifest", (S.read_manifest()["finetune"] or {}).get("conservation") is not None)
check("no conservation lines when nothing was run", conservation_lines(None, True) == [])
check("an error is reported, not hidden", "çalışmadı" in conservation_lines({"error": "boom", "rows": []}, True)[0])
_sl = statistics_lines(m, True)
check("statistics lines are written from the metrics", any(f"{m['paired']['diff']:.3f}".replace(".", ",") in x for x in _sl) and any("aralık" in x for x in _sl), _sl)
check("statistics lines exist in English too", any("interval" in x for x in statistics_lines(m, False)))
check("methods text carries the paired change (both languages)",
      f"{m['paired']['diff']:.3f}".replace(".", ",") in methods_text(S.report_facts(), "tr") and f"{m['paired']['diff']:.3f}" in methods_text(S.report_facts(), "en"))
from active_learning.citations import model_references, refs_for_member
_cr = model_references([{"family": "MACE_OFF23", "variant": "small"}, {"family": "ORB", "variant": "orb-v3-conservative-inf-omat"},
                        {"family": "ORB", "variant": "orb-v3-direct-20-omat"}, {"family": "Demo"}, {"family": "MACE_OMOL"}])
check("references: one per family, no repeats, nothing for Demo or an unchecked family", len(_cr) == 2 and any("10.1021/jacs.4c07099" in x for x in _cr) and any("2504.06231" in x for x in _cr), _cr)
check("references: an older Orb variant gets the first Orb paper", "2410.22570" in refs_for_member({"family": "ORB", "variant": "orb-v2"})[0])
check("references: a fine-tuned foundation model adds the MACE-MP paper", any("2401.00096" in x for x in model_references([], foundation_used=True)))
check("references: no members, no references", model_references([]) == [])
_f = dict(S.report_facts()); _f["model_refs"] = _cr
check("methods text lists the model references (both languages)", all(x in methods_text(_f, lg) for x in _cr for lg in ("tr", "en")))
check("demo project adds no model references", S.report_facts()["model_refs"] == [], S.report_facts()["model_refs"])
from active_learning.manifest import license_warnings, member_license
check("licence: MIT model allows commercial use", member_license({"family": "MACE_MP", "variant": "medium"}) == {"key": "MIT", "commercial_allowed": True, "url": "https://opensource.org/license/mit"}, member_license({"family": "MACE_MP", "variant": "medium"}))
_asl = member_license({"family": "MACE_OFF23", "variant": "small"})
check("licence: ASL model is academic only", _asl and _asl["key"] == "ASL" and _asl["commercial_allowed"] is False, _asl)
check("licence: demo model has none", member_license({"family": "Demo", "variant": "x"}) is None)
_cu = member_license({"family": "MACE_MP", "variant": "medium", "model_path": "x.model"})
check("licence: a model file only gets a reminder, no verdict", _cu["commercial_allowed"] is None and "base model" in _cu["note"], _cu)
_lw = license_warnings([{"label": "A", "family": "MACE_OFF23", "license": _asl}, {"label": "B", "license": _cu}, {"label": "C", "license": {"key": "MIT", "commercial_allowed": True}}])
check("licence warnings: one for ASL, one for the model file, none for MIT", len(_lw) == 2 and "academic" in _lw[0] and "base model" in _lw[1], _lw)
check("no statistics lines when the round has none", statistics_lines({"force_rmse_before": 0.1}, True) == [])
_cf = statistics_lines({"conformal": {"alpha": 0.1, "n": 5, "q": float("inf"), "finite": False, "n_min": 9, "loo_coverage": 1.0}}, True)
check("too few structures: the line says no bound is given", len(_cf) == 1 and "verilmedi" in _cf[0] and "9" in _cf[0], _cf)
check("fine-tune: before/after metrics on validation set", m is not None and m["force_rmse_after"] < m["force_rmse_before"], m)
check("fine-tune: per-model and stress numbers are reported", m.get("n_tuned") == 3 and m.get("tuned_force_mean") is not None
      and m.get("tuned_force_min") <= m["tuned_force_mean"] <= m.get("tuned_force_max"), m)
check("fine-tune: stress error is computed before and after", m.get("stress_before") is not None and m.get("stress_after") is not None, m)
check("foundation model can be evaluated alone", foundation_member("small") == {"label": "MACE-MP-small", "family": "MACE_MP", "variant": "small"} and foundation_member("x/y/m.model")["model_path"] == "x/y/m.model")
check("base member lookup by foundation name", base_member_index([{"family": "MACE-MP", "variant": "small"}, {"family": "MACE-MP", "variant": "medium"}, {"family": "SevenNet", "variant": "medium"}], "medium") == 1
      and base_member_index([{"family": "Demo"}], "medium") is None)
_m = {"n_valid": 11, "force_rmse_before": 0.068, "force_rmse_after": 0.069, "base_label": "MACE-MP medium", "base_force_before": 0.102, "n_tuned": 3,
      "tuned_force_mean": 0.082, "tuned_force_min": 0.071, "tuned_force_max": 0.095, "base_stress_before": 0.005, "tuned_stress_mean": 0.016,
      "base_energy_centered_before": 0.03, "tuned_energy_centered_mean": 0.04}
_l = "\n".join(tune_summary_lines(_m, True))
check("result lines: same model before/after, stress, committee apart", "0,102 -> 0,082" in _l and "0,0050 -> 0,0160" in _l and "Komite ortalaması" in _l and "DİKKAT" in _l, _l)
check("energy line explains the E0 offset (TR and EN)", "E0" in _l and "tek bileşimli" in _l.lower() and "single composition" in "\n".join(tune_summary_lines(_m, False)), _l)
check("result lines fall back to committee numbers without a base model", "0.068 -> 0.069" in "\n".join(tune_summary_lines({"n_valid": 5, "force_rmse_before": 0.068, "force_rmse_after": 0.069}, False)))
check("report text uses the same-model numbers", "0,102" in methods_text({"members": ["a"], "rounds": 1, "selected_total": 1, "labeled_total": 1, "valid_total": 1, "lo": .1, "hi": .5, "profile": {}, "finetune": {"seeds": [1]}, "metrics": _m}, "tr"))
check("stability test ran", ft["stability"] and all(x["ok"] for x in ft["stability"]), ft["stability"])
check("committee replaced by the fine-tuned one", (pj.data["committee"]["origin"] == "finetuned"))
check("next action after fine-tune", S.next_action()["key"] in ("finish_round", "done"))
S.finish_round()
check("round closed; unlabeled selected go back to the pool", pj.status_of(prep["ids"][-1]) == "pool")
check("a closed round can be reopened for another fine-tune", S.reopen_last_round() and pj.current()["stage"] == "labeled" and not S.reopen_last_round())
S.finish_round()
com2 = S.run_committee()
u2 = np.array(com2["uncertainty"])
check("round 2 opened automatically", pj.data["current_round"] == 2 and len(pj.data["rounds"]) == 2)
check("committee agrees more after fine-tuning (mean uncertainty falls)", u2.mean() < u1.mean(), (u1.mean(), u2.mean()))
sel2 = S.select(SelectionParams(n_select=5))
check("round 2 is not a cold start and uses labelled structures", not sel2["cold_start"] and any(r["diversity"] is not None for r in sel2["rows"] if r["status"] == "selected"))
check("already labelled structures are never scored again", not (set(com2["ids"]) & {a.info["al_id"] for a in lab}))
# resume after "closing the program"
pj2 = ALProject.open(pj.root)
S2 = ALSession(pj2, backend, tuner, lang="tr")
check("resume: state and next step restored", pj2.data["current_round"] == 2 and S2.next_action()["key"] == "prepare")
files = S2.write_report()
tr_text = files[0].read_text(encoding="utf-8"); en_text = files[1].read_text(encoding="utf-8")
check("method text written in both languages", "Aktif öğrenme" in tr_text and "Active learning" in en_text)
check("method text carries the real numbers", "2 turda" in tr_text and "PBE" in tr_text and "571.4" in en_text)
check("method text lists references", "CASTEP" in en_text and "ASE" in en_text and "MACE" in en_text)

# ---- the user guide names the buttons the window really has ---------------------------------
import re as _re
guide = (Path(__file__).resolve().parents[1] / "ACTIVE_LEARNING.md").read_text(encoding="utf-8")
check("guide has both languages", "<!-- TR -->" in guide and "<!-- EN -->" in guide)
g_tr, g_en = guide.split("<!-- EN -->", 1)
import ast as _ast  # read the window texts without importing tkinter (the test also runs where there is none)
_tree = _ast.parse((Path(__file__).resolve().parents[1] / "active_learning" / "gui.py").read_text(encoding="utf-8-sig"))
_TXT = next(_ast.literal_eval(n.value) for n in _tree.body if isinstance(n, _ast.Assign) and getattr(n.targets[0], "id", "") == "TXT")
check("guide (TR) uses the real button names", all(_TXT["tr"][k].rstrip("…") in g_tr for k in ("go", "finish", "load", "now")))
check("guide (EN) uses the real button names", all(_TXT["en"][k].rstrip("…") in g_en for k in ("go", "finish", "load", "now")))
check("guide shows the default DFT profile", "571" in g_tr and "571" in g_en and "0,04" in g_tr and "0.04" in g_en)
check("window texts exist in both languages", set(_TXT["tr"]) == set(_TXT["en"]))
# documents agree with the code (plan item 2): the program runs CASTEP, the 300-atom limit refuses, a start-to-paper page exists
_root = Path(__file__).resolve().parents[1]
_docs = {n: (_root / n).read_text(encoding="utf-8") for n in ("README.md", "ACTIVE_LEARNING.md", "ROADMAP_2.0.md")}
check("docs no longer say the program does not run CASTEP",
      not any(x in t for t in _docs.values() for x in ("CASTEP'i çalıştırmaz", "does not run CASTEP", "CASTEP'in program tarafından çalıştırılması.")))
check("guide explains the 300-atom refusal and the Workbench (TR/EN)",
      "Workbench'te atom sınırı yok" in g_tr and "Workbench has no atom limit" in g_en)
_wf = (_root / "docs" / "WORKFLOW.md").read_text(encoding="utf-8")
_wf_tr, _wf_en = _wf.split("<!-- EN -->", 1)
check("WORKFLOW.md: both languages with the real button names",
      _TXT["tr"]["paper"] in _wf_tr and _TXT["en"]["paper"] in _wf_en and _TXT["tr"]["use_wb"] in _wf_tr and _TXT["en"]["use_wb"] in _wf_en
      and _TXT["tr"]["load"] in _wf_tr and _TXT["en"]["load"] in _wf_en)
check("README links the start-to-paper page", "docs/WORKFLOW.md" in _docs["README.md"])

# child processes must print UTF-8 even when the console code page cannot (Windows cp1254: mace_run_train --help crashed)
from active_learning.backends import utf8_env, run_process
_ue = utf8_env({"PATH": "x"})
check("utf8_env forces UTF-8 for children", _ue.get("PYTHONUTF8") == "1" and _ue.get("PYTHONIOENCODING") == "utf-8" and _ue.get("PATH") == "x")
_out = []
_rc = run_process([sys.executable, "-c", "print('hyphen \\u2010 end')"], log=_out.append, env={**os.environ, "PYTHONIOENCODING": "cp1254", "PYTHONUTF8": "0"})
check("run_process child prints a non-cp1254 character without crashing", _rc == 0 and any("\u2010" in line for line in _out), str(_out))

# MACE 0.3.17 turns multihead fine-tuning on by default and then rejects --E0s=average
_cn, _ = build_command(FineTuneConfig(method="naive"), "py", "n", "t.xyz", "v.xyz", 1)
check("naive fine-tune switches multihead fine-tuning off", "--multiheads_finetuning=False" in _cn and "--E0s=average" in _cn)
_cl, _ = build_command(FineTuneConfig(method="lora"), "py", "n", "t.xyz", "v.xyz", 1)
check("LoRA fine-tune switches multihead fine-tuning off", "--multiheads_finetuning=False" in _cl)
_cr, _nr = build_command(FineTuneConfig(method="replay"), "py", "n", "t.xyz", "v.xyz", 1)
check("replay fine-tune keeps multihead on and avoids average E0s", "--multiheads_finetuning=True" in _cr and "--E0s=average" not in _cr and "--E0s=estimated" in _cr and _nr)
check("replay limits the foundation-data sample (CPU speed)", "--num_samples_pt=300" in _cr and not any(c.startswith("--num_samples_pt") for c in _cn))
_cs, _ = build_command(FineTuneConfig(), "py", "n", "t.xyz", "v.xyz", 1, has_stress=True)
_c1, _ = build_command(FineTuneConfig(stress_weight=1), "py", "n", "t.xyz", "v.xyz", 1, has_stress=True)
_c0, _ = build_command(FineTuneConfig(), "py", "n", "t.xyz", "v.xyz", 1, has_stress=False)
check("stress weight 30 is the default, left out at 1 and when stress is not used", "--stress_weight=30" in _cs and not any(c.startswith("--stress_weight") for c in _c1 + _c0))
_c_a = np.array([[3.7845, 0, 0], [0, 3.7845, 0], [0, 0, 9.5143]])
_c_b = np.array([[3.80, 0, 0], [0, 3.7845, 0], [0, 0, 9.5143]])
_msg_small = _cell_mismatch_message(_c_b, _c_a)
check("cell mismatch names the parameters, values, difference and tolerance", all(k in _msg_small for k in ("a: file 3.8000", "expected 3.7845", "diff +0.0155", "gamma", "tolerance 0.002")), _msg_small)
check("small cell difference is called rounding, large one another structure", "rounding" in _msg_small and "another structure" in _cell_mismatch_message(2 * _c_a, _c_a))
check("steps text points to the DFT tab", "DFT" in __import__("active_learning.castep_io", fromlist=["x"]).STEPS_TR and "CASTEP\" sekmesinde" not in __import__("active_learning.castep_io", fromlist=["x"]).STEPS_TR)

# --- v1.5.1: atomic writes and work-folder cleanup ---
import tempfile as _tf
from active_learning.fileio import atomic_write as _aw
_d = Path(_tf.mkdtemp(prefix="al_t_"))
_aw(_d / "x.json", "one"); _aw(_d / "x.json", "two")
check("atomic_write replaces the file and leaves no temp file", (_d / "x.json").read_text(encoding="utf-8") == "two" and [p.name for p in _d.iterdir()] == ["x.json"])
_dp = DFTProfile(); _dp.save(_d / "sub" / "profile.json")
check("profile saved atomically and reloads", DFTProfile.load(_d / "sub" / "profile.json").to_dict() == _dp.to_dict() and not list((_d / "sub").glob("*.tmp")))
from active_learning.backends import ModelBackend as _MB
_mb = _MB()
_calls = []
class _FakeBackend(_MB):
    def _run_group(self, key, members, frames, task, log, cancel, extra=None):
        w = Path(_tf.mkdtemp(prefix="mlip_al_t_"))
        _calls.append(w)
        n = sum(len(a) for a in frames)
        np.savez(w / "out.npz", energies=np.zeros((len(members), len(frames))), forces=np.zeros((len(members), n, 3)), stress=np.zeros((len(members), len(frames), 6)))
        return w / "out.npz"
_fb = _FakeBackend()
from ase.build import bulk as _bulk
_pr = _fb.predict([{"label": "a", "family": "MACE_MP"}], [_bulk("Cu")])
check("predict removes its work folders after reading the result", len(_calls) >= 1 and all(not w.exists() for w in _calls))

# --- a project closed in the middle of a step is repaired when it is opened
from active_learning.constants import ST_LABELED as _STL, ST_SELECTED as _STS
from active_learning.labeled import save_labeled as _save_lab
_S3 = ALSession(ALProject.open(pj.root), backend, tuner, lang="en")
check("reconcile: nothing to repair in a healthy project", _S3.reconcile() == [])
_lid = load_labeled(pj.labeled_file)[0].info["al_id"]
_S3.project.set_status(_lid, _STS)                       # as if the last import was interrupted after labeled.extxyz was written
(_S3.project.root / "labeled" / "labeled.extxyz.abc.tmp").write_text("x", encoding="utf-8")
_msgs = _S3.reconcile()
check("reconcile: label status and leftover temp files are repaired", _S3.project.status_of(_lid) == _STL and not list(_S3.project.root.rglob("*.tmp")) and len(_msgs) == 2, _msgs)
_before = pj.labeled_file.read_bytes()
_save_lab(load_labeled(pj.labeled_file), pj.labeled_file)
check("labelled data is written atomically and unchanged", pj.labeled_file.read_bytes() == _before and not list(pj.root.rglob("*.tmp")))
# --- help text: styles, no stray markup, ten attention callouts in each language
from active_learning.helptext import parse as _hparse, plain as _hplain
_seg = _hparse("### Title\n> **Bold** and `code` and *it*\n- item\n1. step\nplain")
check("help renderer: headings, callouts, bold, code, italic, lists",
      ("Title\n", ("h3",)) in _seg and ("Bold", ("warn", "b")) in _seg and ("code", ("warn", "code")) in _seg and ("it", ("warn", "i")) in _seg
      and ("\u2022 ", ("li",)) in _seg and ("1. ", ("li",)) in _seg, _seg)
for _name, _part in (("TR", g_tr), ("EN", g_en)):
    _shown = _hplain(_part)
    check(f"help ({_name}): no raw markup left over", "**" not in _shown and "`" not in _shown and "<!--" not in _shown and "###" not in _shown)
    check(f"help ({_name}): ten attention callouts", sum(1 for t, tg in _hparse(_part) if tg and tg[0] == "warn" and t.startswith(tuple("123456789")) ) == 10, _name)
check("help: both languages explain recovery and common mistakes", "Kesinti ve kurtarma" in g_tr and "Sık yapılan hatalar" in g_tr and "Interruptions and recovery" in g_en and "Common mistakes" in g_en)
# --- packaged program: sys.executable is the application itself, so the Demo worker must run in this process, not start a new window
import active_learning.backends as _bk
_calls = []
_orig_run_process = _bk.run_process
_bk.run_process = lambda *a, **k: (_calls.append(a), 99)[1]
sys.frozen = True
try:
    _SF = ALSession(ALProject.create(Path(tempfile.mkdtemp(prefix="al_frozen_")) / "p", "frozen"), ModelBackend(python_override=sys.executable), DemoFineTuner(), lang="en")
    _SF.add_structures(demo.make_pool(6))
    _SF.set_committee(demo.members_for_round(1))
    _found = _SF.run_committee()
finally:
    del sys.frozen
    _bk.run_process = _orig_run_process
check("packaged program: the Demo worker runs in-process, no child process is started", not _calls and len(_found["ids"]) == 6, (_calls, _found["ids"]))
# --- a whole demo round with the engine calls the buttons use (the same function the packaged program's --selftest runs)
from active_learning.selfcheck import run_demo_round as _round
_r = _round(log=lambda m: None)
check("whole demo round: pool, committee, selection, CASTEP inputs, import, fine-tune, close round, report",
      _r["pool"] == 24 and _r["imported"] > 0 and len(_r["report"]) >= 1 and _r["metrics"], _r)
sys.frozen = True
try:
    _rf = _round(log=lambda m: None)
finally:
    del sys.frozen
check("whole demo round also works as if packaged (in-process worker)", _rf["imported"] == _r["imported"])
from active_learning.selfcheck import run_demo_round as _rdr
_warn_log = []
_rdr(log=_warn_log.append)
check("demo round: no warnings in the log (the Demo model has no foundation model to evaluate)", not [l for l in _warn_log if "[WARN]" in l], [l for l in _warn_log if "[WARN]" in l])
# --- round manifest: versions, checksums, verification, report sentence, never blocks a step
import active_learning.manifest as _mf
_root = Path(_r["root"])
_MS = ALSession(ALProject.open(_root), ModelBackend(python_override=sys.executable), DemoFineTuner(), lang="en")
_m = _MS.read_manifest(1)
check("manifest: written for the round with program, pool, committee, selection, DFT, labels, fine-tune",
      _m and all(k in _m for k in ("program", "pool", "committee", "selection", "dft", "labels", "finetune")) and _m["stage"] == "closed", sorted(_m or {}))
check("manifest: program and package versions recorded", _m["program"]["version"] and "ase" in _m["program"]["packages"] and "numpy" in _m["program"]["packages"])
check("manifest: committee members, selected and validation ids, validation seed, DFT profile",
      len(_m["committee"]["members"]) == 3 and len(_m["selection"]["selected_ids"]) > 0 and len(_m["selection"]["validation_ids"]) > 0
      and _m["selection"]["validation_seed"] == 0 and _m["dft"]["profile"]["xc_functional"])
check("manifest: SHA-256 of CASTEP inputs and imported outputs", len(_m["dft"]["inputs"]) > 0 and len(_m["dft"]["outputs_imported"]) == _r["imported"]
      and all(len(e["sha256"]) == 64 for e in _m["dft"]["inputs"] + _m["dft"]["outputs_imported"]))
check("manifest: an untouched round verifies clean", _MS.verify_manifest(1) == [], _MS.verify_manifest(1))
_pool_bytes = (_root / "pool" / "pool.extxyz").read_bytes()
(_root / "pool" / "pool.extxyz").write_bytes(_pool_bytes + b"\n")
_vm = _MS.verify_manifest(1)
(_root / "pool" / "pool.extxyz").write_bytes(_pool_bytes)
check("manifest: a changed pool file is reported by verify, and restoring it clears the report",
      any("changed: pool/pool.extxyz" in x for x in _vm) and _MS.verify_manifest(1) == [], _vm)
_cf = next(iter((_m["dft"]["outputs_imported"])))
(_root / _cf["path"]).unlink() if not Path(_cf["path"]).is_absolute() else Path(_cf["path"]).unlink()
check("manifest: a deleted CASTEP output is reported as missing", any(x.startswith("missing:") for x in _MS.verify_manifest(1)))
_rep = _MS.write_report()
check("report: also writes manifest_rounds.json with every round", any(Path(f).name == "manifest_rounds.json" for f in _rep))
_en = (_root / "report" / "methods_en.md").read_text(encoding="utf-8"); _tr = (_root / "report" / "yontem_tr.md").read_text(encoding="utf-8")
check("report: both languages state software versions and where the checksums are kept",
      "Software: MLIP Active Learning Studio" in _en and "manifest.json" in _en and "Yazılım: MLIP Active Learning Studio" in _tr and "manifest.json" in _tr)
# model files are checksummed (real MACE runs put model paths into the fine-tune record)
_fake_model = _root / "rounds" / "round_001" / "models" / "r001_s1.model"
_fake_model.parent.mkdir(parents=True, exist_ok=True); _fake_model.write_bytes(b"weights")
_MS.project.data["rounds"][0]["finetune"]["models"] = [str(_fake_model)]
_MS.write_manifest(1)
_m2 = _MS.read_manifest(1)
check("manifest: fine-tuned model files are listed with their SHA-256",
      _m2["finetune"]["models"] and _m2["finetune"]["models"][0]["path"].endswith("r001_s1.model") and _m2["finetune"]["models"][0]["sha256"] == _mf.sha256_file(_fake_model))
check("manifest: committee member with a model file records its SHA-256", _MS._member_spec({"label": "x", "family": "MACE_MP", "model_path": str(_fake_model)})["model_sha256"] == _mf.sha256_file(_fake_model))
# a failing manifest must never stop a step
_orig_build = _mf.build
_mf.build = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
try:
    _blocked = _MS.write_manifest(1)
    _S9 = ALSession(ALProject.create(Path(tempfile.mkdtemp(prefix="al_mf_")) / "p", "mf"), ModelBackend(python_override=sys.executable), DemoFineTuner(), lang="en")
    _S9.add_structures(demo.make_pool(6)); _S9.set_committee(demo.members_for_round(1))
    _ok9 = len(_S9.run_committee()["ids"]) == 6
finally:
    _mf.build = _orig_build
check("manifest: a failing manifest returns None and never blocks a step", _blocked is None and _ok9)
check("backend: the Demo model has no environment versions to ask for", ModelBackend(python_override=sys.executable).package_versions(demo.members_for_round(1)) == {})
# --- validation split by source group, and one DFT profile for the whole project
_groups = ALSession.structure_group
_ga, _gb, _gc = demo.make_pool(3)
_ga.info["source"] = "md.xyz#4"; _gb.info["source"] = "md.xyz#9"; _gc.info["source"] = "md.xyz|rattle0.05#2"
check("group: frames of one trajectory and its variants share a group", _groups(_ga) == _groups(_gb) == _groups(_gc) == "md.xyz")
_gd = demo.make_pool(1)[0]; _gd.info["source"] = "other.cif"
check("group: another file is another group", _groups(_gd) == "other.cif")

def _split_session(tag):
    S = ALSession(ALProject.create(Path(tempfile.mkdtemp(prefix="al_grp_")) / "p", tag), ModelBackend(python_override=sys.executable), DemoFineTuner(), lang="en")
    pool = []
    for gi, src in enumerate(["trajA.xyz", "trajB.xyz", "trajC.xyz", "trajD.xyz", "trajE.xyz"]):
        for k, a in enumerate(demo.make_pool(4, seed=20 + gi)):
            a.info["source"] = f"{src}#{k}"
            pool.append(a)
    S.add_structures(pool)
    S.set_committee(demo.members_for_round(1)); S.run_committee()
    return S
_S5 = _split_session("grp")
_rec5 = _S5.project.current()
_by = _S5.pool_by_id()
_rec5["selected_ids"] = [i for i, a in _by.items() if _groups(a) == "trajA.xyz"][:3]     # training picks come from trajA only
_v1 = _S5.pick_validation(4, seed=3)
_vg = {_groups(_by[i]) for i in _v1}
check("validation: whole groups, none shared with the training picks", len(_v1) == 4 and "trajA.xyz" not in _vg and len(_vg) == 1, (_v1, _vg))
_S6 = _split_session("grp2"); _S6.project.current()["selected_ids"] = _rec5["selected_ids"]
_S6.pick_validation(4, seed=3)
check("validation: same seed and pool give the same split (fixed, repeatable)", _S6.project.current()["valid_ids"] == _rec5["valid_ids"], (_S6.project.current()["valid_ids"], _rec5["valid_ids"]))
_again = _S5.pick_validation(4, seed=99)
check("validation: ids already drawn stay in the stored set", set(_v1) <= set(_S5.project.current()["valid_ids"]))
_S7 = _split_session("grp3")                                           # only trajE is free of training picks
_r7 = _S7.project.current(); _b7 = _S7.pool_by_id()
_r7["selected_ids"] = [i for i, a in _b7.items() if _groups(a) != "trajE.xyz"][:4]
for i, a in _b7.items():
    if _groups(a) != "trajE.xyz":
        _S7.project.set_status(i, ST_REJECTED, _r7["n"])
_S7.pick_validation(6, seed=1)
check("validation: only the 4 independent structures are drawn, no warning needed", len(_r7["valid_ids"]) == 4 and not _r7.get("warnings"), _r7)
_S8x = _split_session("grp4")                                          # training picks touch every group: fill-up with a warning
_r8 = _S8x.project.current(); _b8 = _S8x.pool_by_id()
_r8["selected_ids"] = [next(i for i, a in _b8.items() if _groups(a) == g) for g in ("trajA.xyz", "trajB.xyz", "trajC.xyz", "trajD.xyz", "trajE.xyz")]
_S8x.pick_validation(3, seed=1)
check("validation: when every group has training picks, the split is filled up and a warning is kept",
      len(_r8["valid_ids"]) == 3 and any("same file or trajectory" in w for w in _r8.get("warnings", [])), _r8.get("warnings"))
_p1 = DFTProfile().to_dict(); _p2 = dict(_p1, cut_off_energy_ev=_p1["cut_off_energy_ev"] + 100)
_S8 = _split_session("prof")
_S8.project.data["rounds"][0]["profile"] = _p1
_S8.project.data["rounds"].append({"n": 2, "stage": "new", "profile": _p2})
_c = _S8.profile_conflicts(_p2, upto=2)
check("profile: a different cut-off in a later round is reported with both values", len(_c) == 1 and "cut_off_energy_ev" in _c[0] and "round 1" in _c[0], _c)
check("profile: the same profile gives no conflict", _S8.profile_conflicts(_p1, upto=2) == [])
check("profile: round 1 never conflicts with itself", _S8.profile_conflicts(_p1, upto=1) == [])
failed = [n for n, ok in results if not ok]
# ---- simple project naming, listing and opening (the New / Open windows)
import time as _time
_PR = Path(tempfile.mkdtemp())
check("naming: default projects folder is under MLIP Studio Next/projects/AL", default_projects_root().parts[-3:] == ("MLIP Studio Next", "projects", "AL"), default_projects_root())
check("naming: forbidden characters become underscores", folder_name_for('TiO2: "anatas" / test?') == 'TiO2_ _anatas_ _ test_', folder_name_for('TiO2: "anatas" / test?'))
check("naming: an empty or dots-only name is not usable", folder_name_for("   ") == "" and folder_name_for("...") == "")
check("naming: Windows reserved names are changed", folder_name_for("CON") == "_CON" and folder_name_for("nul.txt") == "_nul.txt")
_pa = create_named(_PR, "  Anatas denemesi  ")
check("naming: a project is made in its own folder with the typed name", _pa.root == _PR / "Anatas denemesi" and _pa.data["name"] == "Anatas denemesi" and (_pa.root / "project.json").is_file())
try:
    create_named(_PR, "Anatas denemesi")
    _dup = False
except ProjectError:
    _dup = True
check("naming: an existing folder is never reused", _dup)
try:
    create_named(_PR, "  ")
    _emp = False
except ProjectError:
    _emp = True
check("naming: an empty name is refused", _emp)
_time.sleep(0.05)
_pb = create_named(_PR, "Perovskit")
(_PR / "not_a_project").mkdir()
(_PR / "damaged").mkdir(); (_PR / "damaged" / "project.json").write_text("{oops", encoding="utf-8")
_lst = list_projects(_PR)
check("listing: only real projects, newest first, damaged ones skipped", [d["name"] for d in _lst] == ["Perovskit", "Anatas denemesi"], [d["name"] for d in _lst])
check("listing: a missing folder gives an empty list", list_projects(_PR / "yok") == [])
_old = Path(tempfile.mkdtemp()); ALProject.create(_old / "MLIP_AL_project", "eski")
check("open: a project folder is found directly", resolve_project_folder(_pa.root) == _pa.root)
check("open: the parent of an older MLIP_AL_project folder is found too", resolve_project_folder(_old) == _old / "MLIP_AL_project")
check("open: a folder without a project gives None", resolve_project_folder(_PR / "not_a_project") is None)

print(f"\n{len(results) - len(failed)}/{len(results)} passed")
if failed:
    print("FAILED:", failed)
    sys.exit(1)
