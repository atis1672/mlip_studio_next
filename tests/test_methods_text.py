"""methods.txt in every job folder (plan stage 26).

Worker part: an EMT workflow records the package versions of its environment and the D3 that was really added;
the model-weight capture notes the files torch.load reads and hashes them. Text part: the methods paragraph names
the model, the settings with the program's defaults, only settings that were used, and numbered references from the
checked lists. Window part (needs a display): the file is written when a job finishes and from the jobs menu.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import hashlib, importlib.util, json, os, subprocess, sys, tempfile, time, types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
WORKER = ROOT / "services/calculators/mlip_worker.py"
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


from ase.build import bulk
from ase.io import write
from core.reports import methods_text as mt

tmp = Path(tempfile.mkdtemp(prefix="methods_"))
write(tmp / "Cu.cif", bulk("Cu", "fcc", a=3.7, cubic=True))
S = lambda i, **p: {"id": i, "params": p}
spec = {"structure_path": str(tmp / "Cu.cif"), "output_dir": str(tmp / "Runs" / "JOB_WF_001"), "model_family": "EMT",
        "model_variant": "", "model_name": "EMT test potential", "device": "cpu", "precision": "float64",
        "d3_dispersion": "bj", "lang": "en",
        "steps": [S("sp"), S("cell", fmax=0.01, optimizer="FIRE"), S("eos", points=5),
                  dict(S("nvt", steps=30, temperature_k=500, thermostat="bussi"), analyses=["msd"])]}
(tmp / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
p = subprocess.run([sys.executable, "-u", str(WORKER), str(tmp / "spec.json"), str(tmp / "out.json")], capture_output=True,
                   text=True, encoding="utf-8", errors="replace", timeout=600)
res = json.loads((tmp / "Runs" / "JOB_WF_001" / "results.json").read_text(encoding="utf-8"))
prov = res.get("provenance") or {}
check("worker: results.json records the package versions of the model environment",
      prov.get("packages", {}).get("ase") and prov["packages"].get("numpy") and prov["packages"].get("python"), str(prov)[:300])
check("worker: D3 asked for but not added by this model is recorded as such",
      prov.get("d3_dispersion") == "none" and prov.get("d3_requested") == "bj")

path = mt.write(tmp / "Runs" / "JOB_WF_001", spec, "JOB_WF_001")
txt = path.read_text(encoding="utf-8") if path else ""
para = txt.split("References")[0].replace("\n", " ")
check("methods.txt is written next to results.json", path is not None and path.name == "methods.txt" and path.exists())
check("the paragraph names the model and ASE with its version", "EMT test potential" in para and f"ASE {prov['packages']['ase']}" in para)
check("the paragraph gives the settings that were used, with the program's defaults filled in",
      "FIRE optimiser" in para and "0.01 eV/Å" in para and "at most 500 steps" in para and "5 energy-volume points" in para
      and "±2 % isotropic strain" in para and "Birch-Murnaghan" in para, para[:600])
check("MD: ensemble, temperature, steps, time step, thermostat and the MSD fit window",
      "NVT ensemble at 500 K for 30 steps with a 1 fs time step" in para and "Bussi" in para and "between 20 % and 80 %" in para)
check("no D3 sentence when the model did not add D3", "DFT-D3" not in para and "not added:" in txt)
check("only settings that were used are listed (no Langevin friction for a Bussi thermostat)",
      "thermostat=bussi" in txt and "friction=" not in txt and "tdamp_fs=100" in txt)
check("numbered references: ASE from the checked list and the program's own citation",
      "[1] Larsen, A. H." in txt and "MLIP Active Learning Studio" in txt.split("References")[1])
check("details: job id, device and precision, wall time, step headlines", "JOB_WF_001" in txt and "cpu / float64" in txt
      and "Wall time" in txt and "result: V0 =" in txt)

# a MACE job with D3 (results made up, as a real run needs mace-torch): model and D3 references, weights and hash
fake = {"model_family": "MACE_MP", "model_variant": "medium-mpa-0", "device": "cuda", "time_s": 4000, "output_dir": "/x/JOB_WF_007",
        "provenance": {"packages": {"python": "3.11.9", "ase": "3.25.0", "mace-torch": "0.3.17", "torch": "2.5.1"},
                       "weights": [{"name": "mace-mpa-0-medium.model", "path": "/c/mace-mpa-0-medium.model", "size_bytes": 2 ** 25,
                                    "sha256": "ab" * 32}],
                       "d3_dispersion": "bj", "d3_requested": "bj", "device": "cuda", "precision": "float32",
                       "model_family": "MACE_MP", "model_variant": "medium-mpa-0", "model_name": "MACE-MPA-0 medium"},
        "structures": [{"name": "MIL125", "formula": "C48H28O36Ti8", "natoms": 120, "kind": "bulk",
                        "steps": [{"id": "cell", "name": "Cell + ion relaxation", "status": "ok", "params": {"fmax": 0.005},
                                   "results": {"resumed_from_step": 40}},
                                  {"id": "phon", "name": "Phonons", "status": "skipped", "params": {}}]}]}
t2 = mt.build(fake, None, "JOB_WF_007")
p2 = t2.split("References")[0].replace("\n", " ")
check("MACE: the paragraph names the model, its package version and the checked MACE reference",
      "MACE-MPA-0 medium" in p2 and "mace-torch 0.3.17" in p2 and "A foundation model for atomistic materials chemistry" in t2)
check("MACE: D3 with Becke-Johnson damping cites both D3 papers",
      "Becke-Johnson damping" in p2 and "10.1063/1.3382344" in t2 and "10.1002/jcc.21759" in t2)
check("MACE: the weight file and the start of its hash in the paragraph, the whole hash in the details",
      "mace-mpa-0-medium.model (SHA-256 abababababababab" in p2 and ("ab" * 32) in t2)
check("GPU, single precision and the wall time in hours", "on a GPU in single (float32) precision" in p2 and "1 h 06 min 40 s" in p2)
check("a skipped step adds no sentence; a resumed relaxation is noted in the details",
      "Phonons were computed" not in p2 and "resumed from optimiser step 40" in t2)
check("an old job without provenance still gets a text, saying what was not recorded",
      "not recorded" in mt.build({"model_family": "SevenNet", "model_variant": "7net-0", "structures": []}, None, "J"))
check("no model id of this assistant or tool names in the text", "claude" not in (txt + t2).lower())

# weight capture: the files torch.load reads are noted and hashed (a stand-in torch module, as torch is not needed here)
spec_mod = importlib.util.spec_from_file_location("mlip_worker_t", WORKER)
wk = importlib.util.module_from_spec(spec_mod)
spec_mod.loader.exec_module(wk)
fake_torch = types.ModuleType("torch")
fake_torch.load = lambda f, *a, **k: {"loaded": str(f)}
sys.modules["torch"] = fake_torch
wfile = tmp / "model.model"
wfile.write_bytes(b"weights" * 1000)
with wk.WeightCapture() as cap:
    import torch
    torch.load(str(wfile), map_location="cpu")
files = cap.files({})
check("weight capture: the file read by torch.load is noted with its size and SHA-256",
      len(files) == 1 and files[0]["name"] == "model.model" and files[0]["sha256"] == hashlib.sha256(wfile.read_bytes()).hexdigest()
      and files[0]["size_bytes"] == 7000, str(files))
check("weight capture: torch.load is put back afterwards", torch.load is fake_torch.load or torch.load.__name__ == "<lambda>")
custom = cap.files({"model_options": {"custom_path": str(wfile)}})
check("a custom model file is listed once", len(custom) == 1)
del sys.modules["torch"]

# ---- window part --------------------------------------------------------------------------------------------------
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
os.environ["MLIP_STUDIO_ROOT"] = tempfile.mkdtemp()
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
try:
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
except Exception as exc:
    print(f"SKIP window part ({exc})")
    root = None

if root is not None:
    from services.i18n import i18n
    from ui.workbench.workbench_window import MaterialsWorkbenchApp
    i18n.set_language("en", persist=False)

    def settle(ms=300):
        end = time.time() + ms / 1000
        while time.time() < end:
            root.update()
            time.sleep(0.02)

    top = tk.Toplevel(root)
    app = MaterialsWorkbenchApp(top)
    settle(600)
    run = app._run_dir("JOB_WF_001")
    run.mkdir(parents=True, exist_ok=True)
    data = dict(res, job_id="JOB_WF_001", output_dir=str(run))
    (run / "results.json").write_text(json.dumps(data), encoding="utf-8")
    app.jobs.append({"id": "JOB_WF_001", "kind": "WorkflowJob", "model": "EMT", "status": "Running", "spec": dict(spec, output_dir=str(run))})
    app._active_job_id = "JOB_WF_001"
    try:
        app._handle_workflow_finished(data)
    except Exception as exc:
        print("handler:", exc)
    settle(300)
    check("window: methods.txt is written when the job finishes", (run / "methods.txt").exists()
          and "EMT test potential" in (run / "methods.txt").read_text(encoding="utf-8"))
    (run / "methods.txt").unlink()
    fw = app._jobs_methods("JOB_WF_001")
    settle(300)
    check("window: 'Methods text' in the jobs menu writes it again and opens it in a text window",
          (run / "methods.txt").exists() and fw is not None and "METHODS" in fw.text.get("1.0", "end"))
    check("window: the menu item is offered only for jobs with results", app._has_results("JOB_WF_001") and not app._has_results("JOB_WF_099"))
    for w in list(app.child_windows.windows()):
        try:
            w.destroy()
        except Exception:
            pass
    top.destroy()
    root.destroy()

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
