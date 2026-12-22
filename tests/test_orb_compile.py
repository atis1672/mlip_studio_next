"""ORB models are loaded with torch.compile switched off (it needs a C++ compiler that most Windows machines lack).
Checked with a stand-in for orb_models: no real model or GPU is needed."""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import importlib.util, sys, types
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJ))

ok = True


def check(name, cond):
    global ok
    ok = ok and bool(cond)
    print(("PASS " if cond else "FAIL ") + name)


calls = []


def make_loader(label, accepts_compile=True, accepts_precision=True):
    def loader(device=None, precision=None, compile=None):
        calls.append((label, device, precision, compile))
        return object()

    def no_compile(device=None, precision=None):
        calls.append((label, device, precision, "n/a"))
        return object()

    def bare(device=None):
        calls.append((label, device, None, "n/a"))
        return object()

    return loader if accepts_compile else (no_compile if accepts_precision else bare)


def install(pretrained_attrs):
    for n in list(sys.modules):
        if n.startswith("orb_models"):
            del sys.modules[n]
    pkg = types.ModuleType("orb_models")
    ff = types.ModuleType("orb_models.forcefield")
    pre = types.ModuleType("orb_models.forcefield.pretrained")
    for k, v in pretrained_attrs.items():
        setattr(pre, k, v)
    inf = types.ModuleType("orb_models.forcefield.inference")
    calc = types.ModuleType("orb_models.forcefield.inference.calculator")
    calc.ORBCalculator = lambda model, device=None: ("calc", model, device)
    sys.modules.update({"orb_models": pkg, "orb_models.forcefield": ff, "orb_models.forcefield.pretrained": pre,
                        "orb_models.forcefield.inference": inf, "orb_models.forcefield.inference.calculator": calc})
    ff.pretrained = pre
    pkg.forcefield = ff
    return pre


spec_ = importlib.util.spec_from_file_location("mlip_worker_under_test", PROJ / "services/calculators/mlip_worker.py")
w = importlib.util.module_from_spec(spec_)
spec_.loader.exec_module(w)

job = {"model_family": "ORB", "model_variant": "orb-v3-conservative-inf-mpa", "device": "cpu", "precision": "float64"}

calls.clear()
install({"orb_v3_conservative_inf_mpa": make_loader("v3")})
w.build_calculator(job)
check("ORB v3 loaded with compile=False", len(calls) == 1 and calls[0][0] == "v3" and calls[0][3] is False)

calls.clear()
install({"orb_v3_conservative_inf_mpa": make_loader("old", accepts_compile=False)})
w.build_calculator(job)
check("loader without the compile option still works", len(calls) == 1 and calls[0][0] == "old")

calls.clear()
install({"orb_v3_conservative_inf_mpa": make_loader("bare", accepts_compile=False, accepts_precision=False)})
w.build_calculator(job)
check("loader with only a device argument still works", len(calls) == 1 and calls[0][0] == "bare")

calls.clear()
install({"orb_v2": make_loader("v2")})
w.build_calculator({"model_family": "ORB_v2", "model_variant": "orb-v2", "device": "cpu", "precision": "float32"})
check("ORB v2 loaded with compile=False", calls and calls[0][0] == "v2" and calls[0][3] is False)

install({})
try:
    w.build_calculator({"model_family": "ORB", "model_variant": "no-such-orb", "device": "cpu"})
    check("unknown ORB model is refused", False)
except ValueError as exc:
    check("unknown ORB model is refused", "no-such-orb" in str(exc))
sys.exit(0 if ok else 1)
