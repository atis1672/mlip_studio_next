"""SevenNet fine-tuning (plan item 9).

Always: the training file and the input.yaml SevenNet gets, the energy-reference shift, and that a fine-tuned SevenNet
checkpoint is run in the SevenNet environment with SevenNet (not MACE). With a SevenNet environment (the installed one,
or the Python given in MLIP_TEST_SEVENN_PYTHON) also a whole round: SevenNet-0 committee, labels, fine-tuning with
SevenNet's own trainer, the error before/after on held-out structures. The labels come from ASE's EMT potential, so the
test measures that the training works, not physical accuracy.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import os, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "fixtures" / "vasp"))
import numpy as np
from ase.build import bulk
from ase.calculators.emt import EMT
from ase.io import read

from active_learning import backends, finetune
from active_learning.finetune import FineTuneConfig, SevennetFineTuner, MaceFineTuner, sevenn_yaml, fit_element_shift, write_sevenn_sets
from active_learning.labeled import make_labeled

results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


def cu_frames(n, seed, offset=0.0):
    rng = np.random.default_rng(seed)
    out = []
    for k in range(n):
        a = bulk("Cu", "fcc", a=3.61, cubic=True).repeat((2, 2, 2))
        a.rattle(0.08, seed=seed + k)
        e = rng.uniform(-0.02, 0.02, (3, 3)); a.set_cell(a.cell.array @ (np.eye(3) + 0.5 * (e + e.T)), scale_atoms=True)
        a.calc = EMT()
        out.append(make_labeled(a, a.get_potential_energy() + offset * len(a), a.get_forces(), a.get_stress(voigt=False), f"s{seed + k:06d}", "train", 1))
    return out


# ---- without SevenNet -----------------------------------------------------------------------------------------------------
PRESET = (ROOT / "tests" / "fixtures" / "sevenn_fine_tune_preset.yaml").read_text(encoding="utf-8")
cfg = FineTuneConfig(model_family="SevenNet", max_epochs=7, lr=0.003, batch_size=2)
txt, notes = sevenn_yaml(PRESET, cfg, 5, "/w/train.extxyz", "/w/valid.extxyz", True, "7net-0")
check("input.yaml: seed, epochs, learning rate, batch, stress on, SevenNet-0 checkpoint, our files",
      "random_seed: 5" in txt and "epoch: 7" in txt and "lr: 0.003" in txt and "batch_size: 2" in txt and "is_train_stress: True" in txt
      and "checkpoint: 'SevenNet-0_11July2024'" in txt and "['/w/train.extxyz']" in txt and "['/w/valid.extxyz']" in txt
      and "load_testset_path" not in txt and not notes, notes)
check("input.yaml: model keys kept exactly as SevenNet's preset has them",
      all(ln in txt for ln in PRESET.splitlines() if ln.strip().startswith(("channel:", "lmax:", "cutoff:", "num_convolution_layer:"))))
txt2, notes2 = sevenn_yaml(PRESET, cfg, 1, "/w/train.extxyz", None, False, "7net-0")
check("labels without stress (DMol3): stress term off, no validation file line", "is_train_stress: False" in txt2 and "load_validset_path" not in txt2
      and "['Stress', 'RMSE']" not in txt2 and any("stress" in n for n in notes2))
check("a MACE alias left in the box means SevenNet-0", finetune.sevenn_foundation(FineTuneConfig(foundation="medium")) == "7net-0")
fr = cu_frames(4, 1, offset=-1500.0)                            # CASTEP-like energy zero, far from SevenNet-0's
shift = fit_element_shift(fr, [a.info["REF_energy"] + 1500.0 * len(a) - 3.0 for a in fr])
check("energy shift: the offset between the DFT zero and the model's is found per element", abs(shift["Cu"] - (-1500.0 + 3.0 / 32)) < 1e-6, shift)
tmp = Path(tempfile.mkdtemp())
f = write_sevenn_sets(fr, tmp / "t.extxyz", shift)
back = read(str(f), index=":")
check("training file: shifted energy, same forces and stress (ASE single-point result), no REF_ keys left",
      abs(back[0].get_potential_energy() - (fr[0].info["REF_energy"] - 32 * shift["Cu"])) < 1e-6
      and np.allclose(back[0].get_forces(), fr[0].arrays["REF_forces"]) and np.allclose(back[0].get_stress(voigt=False), fr[0].info["REF_stress"])
      and not any(k.startswith("REF_") for k in back[0].info))
sys.path.insert(0, str(ROOT / "services" / "calculators"))
import mlip_worker as _mw
check("SevenNet: a Windows checkpoint path is not split at the drive letter's ':' (plan stage 8c)",
      _mw.sevenn_model_arg(r"C:\Users\user\proj\rounds\round_001\models\sevenn_s1.pth") == (r"C:\Users\user\proj\rounds\round_001\models\sevenn_s1.pth", None)
      and _mw.sevenn_model_arg("D:/runs/checkpoint_best.pth") == ("D:/runs/checkpoint_best.pth", None))
check("SevenNet: model names with a fidelity are still split", _mw.sevenn_model_arg("7net-mf-ompa:omat24") == ("7net-mf-ompa", "omat24")
      and _mw.sevenn_model_arg("7net-mf-ompa") == ("7net-mf-ompa", "mpa") and _mw.sevenn_model_arg("7net-0") == ("7net-0", None)
      and _mw.sevenn_model_arg("default") == ("7net-0", None))
check("a fine-tuned SevenNet checkpoint runs in the SevenNet environment",
      backends._env_key_for({"family": "SevenNet", "model_path": "x.pth"}) == "sevenn" and backends._env_key_for({"family": "MACE_MP", "model_path": "x.model"}) == "mace")
src = (ROOT / "active_learning" / "al_worker.py").read_text(encoding="utf-8")
check("worker: a SevenNet checkpoint is loaded with SevenNet, not MACE", 'if path and family == "SevenNet"' in src and src.index('family == "SevenNet"') < src.index("MACECalculator(model_paths"))
from active_learning.engine import ALSession, foundation_member, base_member_index
check("foundation member and base index know SevenNet",
      foundation_member("medium", "SevenNet") == {"label": "SevenNet-7net-0", "family": "SevenNet", "variant": "7net-0"}
      and base_member_index([{"family": "MACE_MP", "variant": "medium"}, {"family": "SevenNet", "variant": "7net-0"}], "medium", "SevenNet") == 1)
S0 = ALSession.__new__(ALSession); S0.tuner, S0.backend = MaceFineTuner(), None
check("the project's MACE tuner hands a SevenNet request to the SevenNet tuner", isinstance(S0._tuner_for(FineTuneConfig(model_family="SevenNet")), SevennetFineTuner)
      and isinstance(S0._tuner_for(FineTuneConfig()), MaceFineTuner))
lw = (ROOT / "launch_workbench.py").read_text(encoding="utf-8")
check("Workbench opens a fine-tuned .pth as a SevenNet model file", '"sevenn" if p.suffix.lower() == ".pth" else "mace"' in lw)
try:
    SevennetFineTuner(python=sys.executable).run(FineTuneConfig(model_family="SevenNet", method="lora"), "a", None, tmp, 1)
    check("LoRA / replay are refused for SevenNet", False)
except RuntimeError as exc:
    check("LoRA / replay are refused for SevenNet", "naive" in str(exc))

# ---- with SevenNet: a whole round ------------------------------------------------------------------------------------------
py = os.environ.get("MLIP_TEST_SEVENN_PYTHON")
if not py:
    try:
        from core.env_registry import resolve_env_python
        cand = resolve_env_python("sevenn")
        py = str(cand) if Path(cand).exists() else None
    except Exception:
        py = None
if not py:
    print("SKIP SevenNet round (no SevenNet environment; set MLIP_TEST_SEVENN_PYTHON)")
else:
    from active_learning.backends import ModelBackend
    from active_learning.project import ALProject
    from active_learning.selection import SelectionParams
    from active_learning.profile import DFTProfile
    from fake_vasprun import vasprun as fake_vasprun
    pj = ALProject.create(Path(tempfile.mkdtemp()) / "sevenn", "sevenn")
    S = ALSession(pj, ModelBackend(python_override=py), MaceFineTuner(), lang="en")
    pool = [a.copy() for a in cu_frames(16, 100)]
    for a in pool:
        a.calc = None
        for k in [k for k in a.info if k.startswith(("REF_", "al_"))]:
            a.info.pop(k)
        a.arrays.pop("REF_forces", None)
    S.add_structures(pool)
    S.set_committee([{"label": "SevenNet-0", "family": "SevenNet", "variant": "7net-0"}, {"label": "SevenNet-l3i5", "family": "SevenNet", "variant": "7net-l3i5"}])
    S.run_committee(log=lambda s: None)
    S.select(SelectionParams(n_select=10, method="random", seed=1))
    prep = S.prepare_dft(DFTProfile(code="vasp", cut_off_energy_ev=520.0), n_valid=4)
    by_id = S.pool_by_id()
    for i in prep["ids"]:
        a = by_id[i].copy(); a.calc = EMT()
        e, fo, st = a.get_potential_energy(), a.get_forces(), a.get_stress(voigt=False)
        d = Path(prep["folder"]) / i
        (d / "vasprun.xml").write_text(fake_vasprun(a.get_chemical_symbols(), a.cell.array, a.get_scaled_positions(wrap=False), e - 1500.0 * len(a),
                                                     e - 1500.0 * len(a), fo, -st * 1602.1766208, encut=520.0, kpts=(1, 1, 1)), encoding="utf-8")
    imp = S.import_dft()
    check("round: VASP-format labels (EMT, zero moved by -1500 eV/atom) imported", all(r.ok for r in imp), [r.reasons for r in imp if not r.ok])
    ft_log = []
    ft = S.fine_tune(FineTuneConfig(model_family="SevenNet", seeds=(1,), max_epochs=10, lr=0.004, batch_size=4), log=ft_log.append, run_stability=False)
    m = ft.get("metrics") or {}
    print("  force RMSE SevenNet-0:", m.get("base_force_before"), "-> fine-tuned:", m.get("tuned_force_mean"))
    if m.get("tuned_force_mean") is None:   # say why the validation gave no numbers (warnings and notes of the run)
        for line in [str(x) for x in ft_log if "WARN" in str(x) or "ERROR" in str(x) or "rror" in str(x)][-10:]:
            print("  log:", line[:400])
        for n in (ft.get("notes") or getattr(ft, "notes", None) or []):
            print("  note:", str(n)[:400])
    check("fine-tuned with SevenNet's trainer; committee is now the SevenNet checkpoint",
          ft["config"]["model_family"] == "SevenNet" and ft["config"]["foundation"] == "7net-0"
          and all(x["family"] == "SevenNet" and x["model_path"].endswith(".pth") for x in S.committee_members()))
    check("held-out force error went down clearly (at least by half)", m.get("base_force_before") and m.get("tuned_force_mean") is not None
          and m["tuned_force_mean"] < 0.5 * m["base_force_before"], m)
    facts = S.report_facts()
    from active_learning import report
    en = report.methods_text(facts, "en")
    check("method text: fine-tuned from 7net-0, SevenNet reference cited", "7net-0" in en and "Park" in en, en[-600:])

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
