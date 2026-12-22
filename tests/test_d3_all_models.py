"""D3 for every PBE-trained model (plan stage 26b).

Before this stage only the MACE-MP path added Grimme's D3; the registry kept the D3 choice off for SevenNet, ORB,
MatterSim and CHGNet. Now the worker adds the same torch-dftd D3 (PBE parameters) on top of those models as a
SumCalculator, exactly once, and skips models whose training data are not PBE or already hold dispersion. These checks
use stand-in calculators, so neither torch nor torch-dftd is needed.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import importlib.util, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


from ase.build import bulk
from ase.calculators.calculator import Calculator, all_changes
from core.models import model_registry as reg
from core.reports import methods_text as mt

sp = importlib.util.spec_from_file_location("mlip_worker_d3", ROOT / "services/calculators/mlip_worker.py")
W = importlib.util.module_from_spec(sp)
sp.loader.exec_module(W)


class Const(Calculator):
    implemented_properties = ["energy", "forces", "stress"]

    def __init__(self, e, **kw):
        super().__init__(**kw)
        self.e = e

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        import numpy as np
        self.results = {"energy": self.e, "forces": np.zeros((len(atoms), 3)), "stress": np.zeros(6)}


made = []


def fake_d3(device, dtype, damping):
    made.append(damping)
    return Const(-0.75)


def run(spec, make=fake_d3):
    W.D3_USED.clear()
    W.D3_USED.update(damping="none", reason="")
    made.clear()
    return W.add_d3(Const(-10.0), spec, make=make)


atoms = bulk("Cu", "fcc", a=3.6)
for fam, var in (("SevenNet", "7net-0"), ("ORB", "orb-v3-conservative-inf-omat"), ("MatterSim", "MatterSim-v1.0.0-5M"),
                 ("CHGNet", "0.3.0")):
    calc = run({"model_family": fam, "model_variant": var, "d3_dispersion": "bj"})
    atoms.calc = calc
    e = atoms.get_potential_energy()
    check(f"{fam}: D3(BJ) is added on top of the model, energy = model + D3", abs(e - (-10.75)) < 1e-9, str(e))
    check(f"{fam}: D3 is built once and recorded as used", made == ["bj"] and W.D3_USED["damping"] == "bj", str(made))

calc = run({"model_family": "SevenNet", "model_variant": "7net-0", "d3_dispersion": "zero"})
again = W.add_d3(calc, {"model_family": "SevenNet", "model_variant": "7net-0", "d3_dispersion": "zero"}, make=fake_d3)
atoms.calc = again
check("D3 is never added a second time to a model that already has it", again is calc and made == ["zero"]
      and abs(atoms.get_potential_energy() - (-10.75)) < 1e-9)

for spec, why in (({"model_family": "ORB", "model_variant": "orb-d3-v2"}, "ORB orb-d3-v2 (already has D3)"),
                  ({"model_family": "ORB", "model_variant": "orb-v3-conservative-omol"}, "ORB omol (ωB97M-V data)"),
                  ({"model_family": "CHGNet", "model_variant": "r2scan"}, "CHGNet r2scan"),
                  ({"model_family": "SevenNet", "model_variant": "7net-omni", "model_options": {"modal": "omol25_low"}},
                   "SevenNet omni with a molecular fidelity"),
                  ({"model_family": "SevenNet", "model_variant": "7net-mf-0", "model_options": {"modal": "auto"}},
                   "SevenNet mf-0 with an unknown (auto) fidelity"),
                  ({"model_family": "MACE_OFF23", "model_variant": "medium"}, "MACE-OFF (molecular family)"),
                  ({"model_family": "EMT", "model_variant": ""}, "test potential")):
    base = Const(-10.0)
    W.D3_USED.clear(); W.D3_USED.update(damping="none", reason=""); made.clear()
    out = W.add_d3(base, dict(spec, d3_dispersion="bj"), make=fake_d3)
    check(f"no D3 for {why}; the reason is recorded", out is base and not made and W.D3_USED["damping"] == "none"
          and W.D3_USED["reason"], str(W.D3_USED))

for spec, why in (({"model_family": "SevenNet", "model_variant": "7net-mf-ompa"}, "7net-mf-ompa (default mpa fidelity)"),
                  ({"model_family": "SevenNet", "model_variant": "7net-omni", "model_options": {"modal": "matpes_pbe"}},
                   "7net-omni with the MatPES-PBE fidelity"),
                  ({"model_family": "SevenNet", "model_variant": "7net-mf-ompa:omat24"}, "7net-mf-ompa:omat24")):
    run(dict(spec, d3_dispersion="bj"))
    check(f"D3 is added for {why}", made == ["bj"], str(W.D3_USED))

calc = run({"model_family": "MACE_MP", "model_variant": "medium", "d3_dispersion": "bj"})
check("MACE-MP is left to its own D3 path (no second D3 from the wrapper)", not made and W.D3_USED["damping"] == "none")
run({"model_family": "SevenNet", "model_variant": "7net-0", "d3_dispersion": "none"})
check("no D3 when the job does not ask for it", not made and W.D3_USED["damping"] == "none")


def no_torch_dftd(*a):
    raise ImportError("No module named 'torch_dftd'")


base = Const(-10.0)
W.D3_USED.clear(); W.D3_USED.update(damping="none", reason="")
out = W.add_d3(base, {"model_family": "CHGNet", "model_variant": "0.3.0", "d3_dispersion": "bj"}, make=no_torch_dftd)
check("without torch-dftd the job runs on the model alone and says why", out is base and W.D3_USED["damping"] == "none"
      and "torch-dftd" in W.D3_USED["reason"])

d3 = {m.key: m.d3 for m in reg.MODELS}
check("registry: the D3 choice is open for PBE-trained SevenNet, ORB, MatterSim and CHGNet models",
      d3.get("SevenNet:7net-0") == "optional" and d3.get("CHGNet:0.3.0") == "optional"
      and any(k.startswith("MatterSim:") and v == "optional" for k, v in d3.items())
      and any(k.startswith("ORB:") and "-d3" not in k and v == "optional" for k, v in d3.items()), str(d3)[:400])
check("registry: CHGNet r2scan and ORB -d3- models keep their own setting",
      d3.get("CHGNet:r2scan") == "none" and all(v == "builtin" for k, v in d3.items() if k.startswith("ORB:") and "-d3" in k))
check("registry: molecular MACE families are unchanged",
      all(m.d3 == "none" for m in reg.MODELS if m.family in ("MACE_OFF23", "MACE_OMOL")))

res = {"provenance": {"d3_dispersion": "bj", "d3_requested": "bj", "packages": {"torch-dftd": "0.5.1"}},
       "summary": {}, "steps": [{"id": "opt"}]}
spec = {"model_family": "SevenNet", "model_variant": "7net-0", "model_name": "SevenNet 7net-0", "d3_dispersion": "bj",
        "steps": [{"id": "opt", "params": {}}]}
txt = mt.build(res, spec, "JOB_001")
check("methods.txt names D3(BJ) with PBE parameters for a SevenNet job", "DFT-D3" in txt and "Becke-Johnson" in txt
      and "PBE parameters" in txt, txt[:500])
res["provenance"].update(d3_dispersion="none", d3_note="this ORB model already contains D3")
txt = mt.build(res, dict(spec, model_family="ORB"), "JOB_002")
check("methods.txt says why D3 was not added", "not added: this ORB model already contains D3" in txt, txt[-600:])

n_fail = sum(1 for _, ok in results if not ok)
print(f"\n{len(results) - n_fail}/{len(results)} passed")
sys.exit(1 if n_fail else 0)
