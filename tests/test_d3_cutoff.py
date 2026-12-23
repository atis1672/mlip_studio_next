"""D3 added on top of SevenNet, ORB, MatterSim and CHGNet uses the same 40 Bohr cutoffs as the MACE-MP path.
torch-dftd's own default (95 Bohr) filled 15 GB on a 502-atom MOF. Checked with a stand-in for torch_dftd."""
import importlib.util, sys, types
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
ok = True


def check(name, cond):
    global ok
    ok = ok and bool(cond)
    print(("PASS " if cond else "FAIL ") + name)


seen = {}


class FakeD3:
    def __init__(self, **kw):
        seen.update(kw)


pkg = types.ModuleType("torch_dftd")
mod = types.ModuleType("torch_dftd.torch_dftd3_calculator")
mod.TorchDFTD3Calculator = FakeD3
sys.modules.update({"torch_dftd": pkg, "torch_dftd.torch_dftd3_calculator": mod})
if "torch" not in sys.modules:
    try:
        import torch  # noqa: F401
    except Exception:
        t = types.ModuleType("torch")
        t.float64, t.float32 = "float64", "float32"
        sys.modules["torch"] = t

spec_ = importlib.util.spec_from_file_location("mlip_worker_d3", PROJ / "services/calculators/mlip_worker.py")
w = importlib.util.module_from_spec(spec_)
spec_.loader.exec_module(w)

from ase.units import Bohr  # noqa: E402

w._d3_calculator("cpu", "float64", "bj")
check("pair cutoff is 40 Bohr", abs(seen.get("cutoff", 0) - 40.0 * Bohr) < 1e-9)
check("coordination cutoff is 40 Bohr", abs(seen.get("cnthr", 0) - 40.0 * Bohr) < 1e-9)
check("damping and functional passed on", seen.get("damping") == "bj" and seen.get("xc") == "pbe")
check("the MACE-MP path uses the same value", w.D3_CUTOFF_BOHR == 40.0)
sys.exit(0 if ok else 1)
