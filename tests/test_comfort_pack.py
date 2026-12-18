"""Tests for the comfort/DFT package: random selection, wording, Workbench bridge, paper package, TR/EN text parity."""
import os, sys, tempfile, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
import numpy as np
from ase.build import bulk

from active_learning import demo, paper
from active_learning.backends import ModelBackend
from active_learning.bridge import existing_project_for, send_structures, trajectory_frames
from active_learning.engine import ALSession
from active_learning.explain import explain
from active_learning.finetune import DemoFineTuner, FineTuneConfig
from active_learning.profile import DFTProfile
from active_learning.project import ALProject
from active_learning.selection import SelectionParams, select, SELECTED, WELL_KNOWN, FLAGGED

results = []
def check(name, cond, extra=""):
    results.append((name, bool(cond))); print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))

# ---- random selection
rng = np.random.default_rng(0)
u = np.concatenate([rng.uniform(0.01, 0.2, 30), [5.0, 6.0]])           # the last two are far above the upper threshold
fps = rng.normal(size=(32, 6))
lab = np.zeros((0, 6))
a = select(u, fps, lab, SelectionParams(n_select=8, method="random", seed=1))
b = select(u, fps, lab, SelectionParams(n_select=8, method="random", seed=1))
c = select(u, fps, lab, SelectionParams(n_select=8, method="random", seed=2))
pa = [r.index for r in a.selected()]
check("random: n picked", len(pa) == 8 and len(set(pa)) == 8)
check("random: same seed, same pick", pa == [r.index for r in b.selected()])
check("random: other seed, other pick", set(pa) != {r.index for r in c.selected()})
check("random: unphysical (flagged) structures never picked", not ({30, 31} & set(pa)) and a.records[30].status == FLAGGED)
text = explain(a.selected()[0], a, "en", None, "s1") + explain(a.selected()[0], a, "tr", None, "s1")
check("random: reason says random", "random" in text and "rastgele" in text)
try:
    select(u, fps, lab, SelectionParams(method="nonsense")); check("unknown method rejected", False)
except ValueError:
    check("unknown method rejected", True)
sel = select(u, fps, lab, SelectionParams(n_select=3))
check("default method unchanged: still committee rule", all(r.uncertainty >= sel.lo for r in sel.selected()))

# ---- wording of the lower-threshold sentence
wk = next(r for r in sel.records if r.status == WELL_KNOWN)
for lang in ("tr", "en"):
    t = explain(wk, sel, lang, None, "s9")
    check(f"well_known wording ({lang}) does not claim the model knows the structure",
          "biliyor" not in t and "already agree" not in t and "know" not in t.lower())

# ---- Workbench -> Active Learning bridge
d = Path(tempfile.mkdtemp())
x = bulk("Cu", cubic=True); y = x.copy(); y.rattle(0.1, seed=3)
r1 = send_structures({"x": x, "y": y, "x_again": x}, new_name="Köprü testi", parent=d)
check("bridge: new project, duplicates reported", len(r1["added"]) == 2 and r1["duplicates"] == 1 and r1["name"] == "Köprü testi", r1)
w = x.copy(); w.rattle(0.2, seed=9)
r2 = send_structures({"z": w}, project=r1["folder"])
check("bridge: added to existing project", len(r2["added"]) == 1)
pool = ALProject.open(r1["folder"])
s = ALSession(pool, None, None)
check("bridge: pool holds 3 structures with their source", len(s.pool()) == 3 and s.pool()[0].info["source"].startswith("workbench:"))
for bad in (dict(structures={}, new_name="a", parent=d), dict(structures={"x": x}), dict(structures={"x": x}, project=str(d))):
    try:
        send_structures(**bad); check("bridge: bad call rejected " + str(list(bad)), False)
    except ValueError:
        check("bridge: bad call rejected " + str(list(bad)), True)

# ---- second send with the same name is not an error any more: the caller can find the existing project
same = existing_project_for("Köprü testi", d)
check("bridge: existing project of the same name is found", same is not None and Path(same) == Path(r1["folder"]), same)
check("bridge: unknown name -> None", existing_project_for("yok boyle bir proje", d) is None)
check("bridge: empty name -> None", existing_project_for("   ", d) is None)
try:
    send_structures({"x": x}, new_name="Köprü testi", parent=d); check("bridge: same name still refuses to overwrite", False)
except Exception:
    check("bridge: same name still refuses to overwrite", True)

# ---- MD frames -> Active Learning
from ase.io import write as ase_write
traj = d / "nvt_trajectory.extxyz"
frames = []
for i in range(31):
    f = x.copy(); f.rattle(0.02, seed=100 + i); frames.append(f)
ase_write(str(traj), frames)
fr = trajectory_frames(traj, max_frames=10)
check("trajectory: at most 10 frames, evenly spread, start structure skipped", len(fr) == 10 and "nvt_trajectory#0" not in fr and "nvt_trajectory#30" in fr, list(fr))
check("trajectory: fewer frames than the limit -> all of them", len(trajectory_frames(traj, max_frames=100)) == 30)
check("trajectory: stride", len(trajectory_frames(traj, max_frames=100, stride=5)) == 6)
check("trajectory: a single frame file works", len(trajectory_frames(d / "nvt_trajectory.extxyz", max_frames=1)) == 1)
r3 = send_structures(fr, new_name="MD kareleri", parent=d)
check("trajectory: frames go into a new pool", len(r3["added"]) == 10 and r3["duplicates"] == 0, r3)

# ---- fine-tuned model -> Workbench launcher
from core.platform_utils import workbench_command
cmd = workbench_command()
check("workbench command points at launch_workbench.py", Path(cmd[-1]).name == "launch_workbench.py" and Path(cmd[-1]).exists(), cmd)
import importlib.util
spec = importlib.util.spec_from_file_location("lw", str(Path(__file__).resolve().parents[1] / "launch_workbench.py"))
src = Path(spec.origin).read_text(encoding="utf-8")
check("launch_workbench understands --model", "--model" in src and "_use_model" in src)
class _Panel:
    def __init__(self): self.model_opts = {}; self.selected = None
    def select_model(self, k): self.selected = k
class _App:
    compute_panel = _Panel()
ns = {}
# run only the two small helpers without importing tkinter-based modules
import ast
tree = ast.parse(src)
for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name in ("_model_arg", "_use_model"):
        exec(compile(ast.Module([node], []), "lw", "exec"), {"sys": sys, "Path": Path}, ns)
mf = d / "r001_s1.model"; mf.write_bytes(b"x")
ns["_use_model"](_App, str(mf))
check("workbench: model file becomes the user's own model", _App.compute_panel.model_opts.get("custom_path") == str(mf)
      and _App.compute_panel.model_opts.get("custom_type") == "mace" and _App.compute_panel.selected == "Custom:file")
_App.compute_panel = _Panel(); ns["_use_model"](_App, str(d / "nicht.model"))
check("workbench: a missing model file changes nothing", _App.compute_panel.selected is None)
sys.argv = ["x", "--model", str(mf)]
check("workbench: --model argument is read", ns["_model_arg"]() == str(mf))
sys.argv = ["x"]
check("workbench: no argument -> None", ns["_model_arg"]() is None)

# ---- whole demo round, then paper package
root = d / "round"
project = ALProject.create(root, "paper demo"); project.data["demo"] = True; project.save()
ses = ALSession(project, ModelBackend(python_override=sys.executable), DemoFineTuner(), lang="en")
ses.add_structures(demo.make_pool(20))
ses.set_committee(demo.members_for_round(1)); ses.run_committee(log=lambda s: None)
ses.select(SelectionParams(n_select=4, method="random", seed=5))
prep = ses.prepare_castep(DFTProfile(), n_valid=3)
rec = ses.project.current(); by_id = ses.pool_by_id()
for i in rec["castep_ids"]:
    demo.write_fake_castep(by_id[i], Path(prep["folder"]) / i, i)
ses.import_castep(None)
ses.fine_tune(FineTuneConfig(method="naive", max_epochs=3), log=lambda s: None)
ses.finish_round()
pk = paper.build(ses)
names = sorted(Path(f).relative_to(pk["folder"]).as_posix() for f in pk["files"])
check("paper: expected files", {"README.txt", "references.txt", "tables/labeled.csv", "tables/selection_round_1.csv", "methods_en.md", "yontem_tr.md"} <= set(names), names)
check("paper: zip holds the same files", sorted(zipfile.ZipFile(pk["zip"]).namelist()) == names)
lab_csv = (Path(pk["folder"]) / "tables" / "labeled.csv").read_text(encoding="utf-8").strip().splitlines()
check("paper: one row per labelled structure", len(lab_csv) == 1 + 7, len(lab_csv))
sel_csv = (Path(pk["folder"]) / "tables" / "selection_round_1.csv").read_text(encoding="utf-8").strip().splitlines()
check("paper: selection table has every pool structure and random reasons", len(sel_csv) == 21 and "random" in "\n".join(sel_csv), len(sel_csv))

# ---- TR/EN parity of the window texts (needs tkinter for the import)
try:
    import tkinter  # noqa: F401
    from active_learning.gui import TXT
    miss = set(TXT["tr"]) ^ set(TXT["en"])
    check("window texts: TR and EN have the same keys", not miss, sorted(miss))
    check("window texts: same placeholders", all(sorted(__import__("re").findall(r"\{\w+\}", str(TXT["tr"][k]))) == sorted(__import__("re").findall(r"\{\w+\}", str(TXT["en"][k])))
                                                  for k in TXT["tr"] if isinstance(TXT["tr"][k], str)))
except ImportError:
    print("SKIP window text parity (no tkinter)")

# ---- fine-tune learning rate (selectable in the window) ------------------------------------------
from active_learning.finetune import FineTuneConfig, build_command
_c = FineTuneConfig(lr=0.001)
_cmd, _ = build_command(_c, "py", "n", "t.xyz", "v.xyz", 1, flags=None)
check("finetune: chosen learning rate reaches the training command", "--lr" in _cmd and _cmd[_cmd.index("--lr") + 1] == "0.001" or "--lr=0.001" in _cmd, _cmd)
_d, _ = build_command(FineTuneConfig(), "py", "n", "t.xyz", "v.xyz", 1, flags=None)
check("finetune: default learning rate stays 0.01", "--lr=0.01" in _d or ("--lr" in _d and _d[_d.index("--lr") + 1] == "0.01"))
_g = open(str(__import__("pathlib").Path(__file__).resolve().parents[1] / "active_learning" / "gui.py"), encoding="utf-8").read()
check("gui: learning-rate box exists and is passed to FineTuneConfig", "lr_v" in _g and "lr=float(self.lr_v.get()" in _g and '"ft_lr"' in _g)

# ---- committee model list: every entry must exist in the model registry ------------------------------
import re as _re
from core.models.model_registry import find_model as _find_model
_gtxt = open(str(__import__("pathlib").Path(__file__).resolve().parents[1] / "active_learning" / "gui.py"), encoding="utf-8").read()
_fams = _re.findall(r'\{"label": "([^"]+)", "family": "([^"]+)", "variant": "([^"]+)"\}', _gtxt.split("PRESETS = [", 1)[1].split("SETTINGS =", 1)[0])
check("committee list: 6 models (MACE x2, SevenNet, ORB, MatterSim, CHGNet)", [f for _l, f, _v in _fams] == ["MACE_MP", "MACE_MP", "SevenNet", "ORB", "MatterSim", "CHGNet"], _fams)
check("committee list: every family/variant exists in the registry", all(_find_model(f, v) is not None for _l, f, v in _fams), [(f, v) for _l, f, v in _fams if _find_model(f, v) is None])
check("committee list: only the first two are ticked by default", 'name in ("MACE-MP medium", "SevenNet 7net-0")' in _gtxt)
check("Turkish wording: no English 'Committee' left in the Turkish strings", "Committee için" not in open(str(__import__("pathlib").Path(__file__).resolve().parents[1] / "active_learning" / "engine.py"), encoding="utf-8").read())

failed = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
sys.exit(1 if failed else 0)
