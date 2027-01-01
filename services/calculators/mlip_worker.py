"""MLIP Workbench calculation worker.

Runs inside a model environment (mace, sevenn, orb, mattersim or chgnet) and
needs only ASE, NumPy, SciPy and the model package. It is copied to a
temporary folder and started as ``python -u worker_run.py job_spec.json out.json``.

Two job formats:
* v1.3 workflow jobs (``"steps"`` in the spec): any number of chained steps on
  one or more structures;
* v1.2 single-workflow jobs (``"workflow"`` = Optimization / EOS / MD / RDF / MSD),
  kept for queued jobs saved by older versions.
"""
import contextlib
import json
import math
import os
import re
import sys
import shutil
import tempfile
import threading
import time
import traceback
from pathlib import Path

import numpy as np
from ase import Atoms, units
from ase.constraints import FixAtoms
from ase.io import read, write
from ase.calculators.calculator import Calculator as _AseCalculator, all_changes as _all_changes
from ase.optimize import BFGS, FIRE, LBFGS, MDMin

try:
    from ase.filters import FrechetCellFilter as CellFilter
except ImportError:  # older ASE
    from ase.constraints import ExpCellFilter as CellFilter


# Materials Studio files with a space group: ASE's reader gives a few atoms instead of the cell (see core/structure/ms_files.py,
# where this block comes from; the two copies are kept the same by tests/test_crystal.py).
# --- xsd reader (begin) ---
def read_xsd(fd):
    """Materials Studio .xsd -> Atoms: every atom of the cell, from the asymmetric unit and the file's own operations."""
    import xml.etree.ElementTree as ET

    import numpy as np
    from ase import Atoms
    root = ET.parse(fd).getroot()
    system = root.find(".//SymmetrySystem")
    where = system.find("MappingSet") if system is not None else root
    if where is None:
        raise ValueError(".xsd: no atoms found")

    def atom(e):
        s = (e.get("Components") or "").split(",")[0].strip()
        x = [float(v) for v in (e.get("XYZ") or "0,0,0").split(",")]
        return ("H" if s in ("D", "T") else s), x
    # an atom with ImageOf is a symmetry copy that Materials Studio keeps for the picture; its position is not in the file
    found = [atom(e) for e in where.iter("Atom3d") if e.get("ImageOf") is None and e.get("Components")]
    if not found:
        raise ValueError(".xsd: no atoms found")
    sym, xyz = [s for s, _x in found], np.array([x for _s, x in found], float)
    if system is None:
        return Atoms(sym, positions=xyz, pbc=False)
    group = next(where.iter("SpaceGroup"), None)
    if group is None:
        raise ValueError(".xsd: this system has no 3D cell (a surface without a vacuum slab?); build the slab in Materials Studio first")
    cell = np.array([[float(v) for v in group.get(k).split(",")] for k in ("AVector", "BVector", "CVector")])
    ops = np.array([[float(v) for v in o.split(",")] for o in (group.get("Operators") or "1,0,0,0,0,1,0,0,0,0,1,0").split(":") if o.strip()])
    ops = ops.reshape(-1, 3, 4)
    out_s, out_f = [], []
    for s, f in zip(sym, xyz):
        if len(ops) == 1:                                  # P1: the positions as they are, not wrapped
            out_s.append(s)
            out_f.append(f)
            continue
        mine = []
        for g in ops[:, :, :3] @ f + ops[:, :, 3]:
            g = g - np.floor(g + 1e-9)
            d = np.array(mine) - g if mine else np.zeros((0, 3))
            if not len(d) or np.linalg.norm((d - np.round(d)) @ cell, axis=1).min() > 0.05:
                mine.append(g)
        out_s += [s] * len(mine)
        out_f += mine
    return Atoms(out_s, cell=cell, scaled_positions=np.array(out_f), pbc=True)
# --- xsd reader (end) ---


try:
    import ase.io.xsd as _ase_xsd
    _ase_xsd.read_xsd = read_xsd
except ImportError:
    pass

LANG = "tr"
D3_USED = {"damping": "none", "reason": ""}     # what build_calculator really attached (MACE-MP adds it itself, add_d3 for the others)
EV_A2_TO_J_M2 = 16.021766208
EV_TO_THZ = 241.7989242
EV_TO_CM1 = 8065.543937
OPTIMIZERS = {"BFGS": BFGS, "LBFGS": LBFGS, "FIRE": FIRE, "MDMin": MDMin}


SAID = {}          # every text of this job in its own language -> the same text in the other one


def L(tr, en):
    one, two = (tr, en) if LANG == "tr" else (en, tr)
    if one != two and one:
        SAID[one] = two
    return one


def _pieces(text, other=None):
    """``text`` with the known texts inside it in the other language: a reason or an error that was put into a longer line. With ``other`` (its
    own translation) only the pieces that stand in both, which came in from outside, are changed there."""
    out = text if other is None else other
    for k in sorted((k for k in SAID if len(k) > 5 and k in out and k != text and (other is None or k in text)), key=len, reverse=True):
        before, after = (r"(?<!\w)" if k[0].isalnum() else ""), (r"(?!\w)" if k[-1].isalnum() else "")          # whole words
        out = re.sub(before + re.escape(k) + after, lambda _m, k=k: SAID[k], out)
    return out


def other_language(rec):
    """{language: {text as saved: the same text}} for the finished texts of a step: its warnings, its error and the notes in its results. The
    results window shows them in the language of the window, whatever language the job ran in."""
    found = {}

    def look(x, whole):
        if isinstance(x, str):
            two = _pieces(x, SAID[x]) if x in SAID else (_pieces(x) if whole else x)
            if two != x:
                found[x] = two
        elif isinstance(x, dict):
            for v in x.values():
                look(v, whole)
        elif isinstance(x, (list, tuple)) and not (x and isinstance(x[0], (int, float))):
            for v in x:
                look(v, whole)

    look([rec.get("error") or "", list(rec.get("warnings") or [])], True)
    look(rec.get("results") or {}, False)
    return {"en" if LANG == "tr" else "tr": found} if found else {}


def _decimals():
    """services/i18n/decimals.py by its path: the worker runs in the Python of a model, without the program's packages. None when it is not there."""
    if "mlip_decimals" not in sys.modules:
        import importlib.util
        path = Path(__file__).resolve().parents[1] / "i18n" / "decimals.py"
        spec = importlib.util.spec_from_file_location("mlip_decimals", path) if path.is_file() else None
        if spec is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        sys.modules["mlip_decimals"] = mod
    return sys.modules["mlip_decimals"]


LOG_FH = None      # job.log in the job folder (stage 36): the same lines the program shows, kept with the results


def log(msg):
    print(msg, flush=True)
    if LOG_FH is not None:
        try:
            LOG_FH.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
            LOG_FH.flush()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Calculators
# ---------------------------------------------------------------------------

def _opts(spec):
    return spec.get("model_options") or {}


D3_CUTOFF_BOHR = 40.0   # D3 pair and coordination-number cutoff, in Bohr (as mace-torch uses)


def _d3_calculator(device, dtype, damping):
    from torch_dftd.torch_dftd3_calculator import TorchDFTD3Calculator
    import torch

    from ase.units import Bohr
    # The same cutoffs as the MACE-MP path (mace-torch: 40 Bohr for both). torch-dftd's own default of 95 Bohr (~50 Å)
    # holds about 11 times as many atom pairs: a 500-atom MOF then needs more than 15 GB and the job is killed,
    # while forces and geometries agree with the 40 Bohr result to the fourth decimal.
    return TorchDFTD3Calculator(
        device=device, damping=damping, xc="pbe", cutoff=D3_CUTOFF_BOHR * Bohr, cnthr=D3_CUTOFF_BOHR * Bohr,
        dtype=torch.float64 if dtype == "float64" else torch.float32,
    )


def sevenn_model_arg(variant, opts=None):
    """SevenNet model name (or checkpoint path) and fidelity ("modal").

    Multi-fidelity models need a modal: "7net-mf-ompa:mpa" selects MPtrj + sAlex, "7net-mf-ompa:omat24" OMat24; without
    it SevenNet raises "modal argument missing". A checkpoint path is never split at ':', because a Windows path has
    one after the drive letter ("C:\\...\\sevenn_s1.pth" would become model "C" with a modal of the rest)."""
    opts = opts or {}
    model_arg = str(variant) if variant and variant != "default" else "7net-0"
    modal = str(opts.get("modal", "") or "").strip() or None
    is_path = os.path.isfile(model_arg) or model_arg.lower().endswith((".pth", ".pt")) or "/" in model_arg or "\\" in model_arg
    if ":" in model_arg and not is_path:
        model_arg, modal = model_arg.split(":", 1)
    elif model_arg == "7net-mf-ompa" and not modal:
        modal = "mpa"
    return model_arg, modal


class _TestPotential(_AseCalculator):
    """Analytic potentials with exact canonical averages (test suite only).

    HARMONIC:   E = k/2 sum |r_i - r0_i|^2 (Einstein crystal; r0 = positions at the first call).
                Classical: <E> = 3/2 N kT and configurational heat capacity 3/2 N kB at every T.
    DOUBLEWELL: E = sum h ((x_i - x0_i)^2 / a^2 - 1)^2 + k/2 ((y_i - y0_i)^2 + (z_i - z0_i)^2): two wells at
                x0 +- a with a barrier h; the wells are equally deep, so each is visited half of the time."""

    implemented_properties = ["energy", "free_energy", "forces"]

    def __init__(self, family, opts):
        super().__init__()
        self.family = family
        self.k = float(opts.get("k", 1.0))
        self.h = float(opts.get("h", 0.5))
        self.a = float(opts.get("a", 0.5))
        self.r0 = None

    def calculate(self, atoms=None, properties=("energy",), system_changes=_all_changes):
        super().calculate(atoms, properties, system_changes)
        x = self.atoms.positions
        if self.r0 is None or len(self.r0) != len(x):
            self.r0 = x.copy()
        d = x - self.r0
        if self.family == "HARMONIC":
            e = 0.5 * self.k * float((d * d).sum())
            f = -self.k * d
        else:
            q = d[:, 0] / self.a
            e = float((self.h * (q * q - 1.0) ** 2).sum() + 0.5 * self.k * (d[:, 1:] ** 2).sum())
            f = np.zeros_like(d)
            f[:, 0] = -4.0 * self.h * (q * q - 1.0) * q / self.a
            f[:, 1:] = -self.k * d[:, 1:]
        self.results = {"energy": e, "free_energy": e, "forces": f}


# D3 on top of models other than MACE-MP (stage 26b): the same torch-dftd D3 with PBE parameters as the MACE-MP path,
# added as a SumCalculator, for models trained on PBE(+U) data only.
D3_FAMILIES = {"SevenNet", "ORB", "ORB_v2", "MatterSim", "CHGNet", "Custom"}
D3_PBE_MODALS = {"mpa", "omat24", "matpes_pbe", "oc22"}
D3_MULTI_FIDELITY = ("7net-mf-0", "7net-mf-ompa", "7net-omni")


def d3_blocker(spec):
    """Why D3 must not be added to this model (None: it may). The reasons go into the log and methods.txt."""
    fam = str(spec.get("model_family") or "")
    var = str(spec.get("model_variant") or "").lower()
    if fam not in D3_FAMILIES:
        return L("bu model ailesine D3 eklenmez", "D3 is not added to this model family")
    if fam in ("ORB", "ORB_v2") and "-d3-" in var:
        return L("bu ORB modelinde D3 zaten var", "this ORB model already contains D3")
    if fam in ("ORB", "ORB_v2") and "omol" in var:
        return L("eğitim verisi (ωB97M-V) dağılımı zaten içeriyor", "its training data (ωB97M-V) already hold dispersion")
    if fam == "CHGNet" and var == "r2scan":
        return L("r2SCAN modeline PBE D3 parametreleri uymaz", "PBE D3 parameters do not fit an r2SCAN model")
    if fam == "SevenNet" and var.startswith(D3_MULTI_FIDELITY):
        _model, modal = sevenn_model_arg(spec.get("model_variant"), _opts(spec))
        modal = str(modal or "").strip().lower()
        if modal not in D3_PBE_MODALS:
            return L(f"'{modal or 'auto'}' bir PBE kanalı değil", f"modal '{modal or 'auto'}' is not a PBE fidelity")
    return None


def data_dispersion(spec):
    """The level of theory when the training data of this model (or of the chosen modal or head) already hold dispersion, else "".
    D3 is then not missing, and adding it would count it twice. The window uses the same rule (core/models/model_registry.py,
    dispersion_in_data; tests/test_gcmc.py compares the two)."""
    fam = str(spec.get("model_family") or "")
    var = str(spec.get("model_variant") or "").lower()
    if fam == "MACE_OFF23":
        return "ωB97M-D3(BJ)"
    if fam in ("MACE_POLAR", "MACE_OMOL"):
        return "ωB97M-V"
    if fam in ("ORB", "ORB_v2"):
        return "PBE-D3" if "-d3-" in var else "ωB97M-V" if "omol" in var else ""
    if fam == "MACE_MP" and str(_opts(spec).get("head", "") or "").strip().lower() == "omol":
        return "ωB97M-V"
    if fam == "SevenNet":
        modal = str(sevenn_model_arg(spec.get("model_variant"), _opts(spec))[1] or "").strip().lower()
        return {"odac23": "PBE-D3", "omol25_low": "ωB97M-V", "omol25_high": "ωB97M-V", "spice": "ωB97M-D3(BJ)"}.get(modal, "")
    return ""


def add_d3(calc, spec, make=None):
    """``calc`` plus D3 when the job asks for it and the model may take it; D3 is never added twice."""
    d3 = spec.get("d3_dispersion", "none")
    if d3 not in ("bj", "zero") or D3_USED["damping"] != "none":
        return calc
    if str(spec.get("model_family") or "MACE_MP") == "MACE_MP":
        return calc                      # the MACE-MP path adds D3 itself and records why when it cannot
    why = d3_blocker(spec)
    if why:
        log(f"[WARN] D3 ({d3}) not added: {why}")
        D3_USED["reason"] = why
        return calc
    try:
        from ase.calculators.mixing import SumCalculator
        d3calc = (make or _d3_calculator)(spec.get("device", "cpu"), spec.get("precision", "float64"), d3)
    except ImportError:
        log("[WARN] torch-dftd is not installed in this model environment; running without D3.")
        D3_USED["reason"] = L("torch-dftd bu ortamda kurulu değil", "torch-dftd is not installed in this environment")
        return calc
    D3_USED["damping"] = d3
    log(f"[INFO] D3 ({'Becke-Johnson' if d3 == 'bj' else 'zero'} damping, PBE parameters) added on top of the model.")
    return SumCalculator([calc, d3calc])


def _boxed(base, empty: float = 15.0):
    """CHGNet needs a periodic cell and stops with "Singular matrix" on a molecule without one: such a molecule is calculated in a box with
    at least ``empty`` Å between its images, well beyond the model's 6 Å cutoff, so the energy is that of the free molecule."""
    class Boxed(base):
        def calculate(self, atoms=None, *args, **kwargs):
            if atoms is None or abs(np.linalg.det(np.asarray(atoms.cell.array, float))) > 1e-6:
                return super().calculate(atoms, *args, **kwargs)
            b = atoms.copy()
            b.calc = None
            b.set_cell(np.diag(np.ptp(b.positions, axis=0) + empty))
            b.pbc = True
            b.center()
            super().calculate(b, *args, **kwargs)
            self.atoms = atoms.copy()                                  # so that ASE does not calculate the same geometry again
    return Boxed


def build_calculator(spec):
    return add_d3(_build_model(spec), spec)


def _build_model(spec):
    family = spec.get("model_family", "MACE_MP")
    variant = spec.get("model_variant", "medium-0b2")
    device = spec.get("device", "cpu")
    dtype = spec.get("precision", "float64")
    d3 = spec.get("d3_dispersion", "none")
    opts = _opts(spec)

    if family == "DOWNLOADTEST":  # test suite only: "downloads" a weight file from a local server, then is EMT
        dest_dir = Path(os.environ.get("MLIP_WEIGHT_CACHE_DIRS", "").split(os.pathsep)[0] or tempfile.gettempdir())
        dest = dest_dir / "downloadtest.weights"
        if not dest.exists():
            import urllib.request
            dest_dir.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(str(opts.get("url"))) as r, open(str(dest) + ".part", "wb") as out:
                while True:
                    block = r.read(64 * 1024)
                    if not block:
                        break
                    out.write(block)
                    time.sleep(float(opts.get("delay", 0.0)))
            os.replace(str(dest) + ".part", dest)
        from ase.calculators.emt import EMT
        return EMT()
    if family == "EMT" and str(variant).startswith("scale:"):  # test suite: EMT times a factor (committee tests)
        from ase.calculators.emt import EMT
        from ase.calculators.mixing import LinearCombinationCalculator
        return LinearCombinationCalculator([EMT()], [float(str(variant).split(":", 1)[1])])
    if family == "EMT":  # ASE test potential, used by the test suite only
        from ase.calculators.emt import EMT

        return EMT()

    if family == "LJ":  # ASE Lennard-Jones, used by the test suite only (GCMC is checked against the virial expansion)
        from ase.calculators.lj import LennardJones

        sig = float(opts.get("sigma", 3.4))
        return LennardJones(sigma=sig, epsilon=float(opts.get("epsilon", 0.0104)), rc=float(opts.get("rc", 3.0 * sig)))

    if family in ("HARMONIC", "DOUBLEWELL"):  # analytic test potentials, used by the test suite only (MC observers, tempering)
        return _TestPotential(family, opts)

    if family in ("MACE_MP", "MACE_OFF23", "MACE_POLAR", "MACE_OMOL", "MACE_MDP", "MACE_ANICC"):
        # Import only what this family needs, so an older mace-torch without
        # mace_polar can still run MACE-MP and MACE-OFF jobs.
        if family == "MACE_OFF23":
            from mace.calculators import mace_off
            return mace_off(model=variant or "medium", device=device, default_dtype=dtype)
        if family == "MACE_POLAR":
            try:
                from mace.calculators import mace_polar
            except ImportError as exc:
                raise RuntimeError("MACE-POLAR requires mace-torch >= 0.3.17 in the MACE environment.") from exc
            return mace_polar(model=variant or "polar-1-m", device=device, default_dtype=dtype)
        if family == "MACE_OMOL":
            from mace.calculators import mace_omol
            return mace_omol(model=variant if variant not in ("", "default") else "extra_large", device=device, default_dtype=dtype)
        if family == "MACE_MDP":
            from mace.calculators import mace_mdp
            return mace_mdp(device=device, default_dtype=dtype)
        if family == "MACE_ANICC":
            from mace.calculators import mace_anicc
            return mace_anicc(device=device)
        from mace.calculators import mace_mp
        head = str(opts.get("head", "") or "").strip()
        disp = d3 in ("bj", "zero")
        kwargs = dict(model=variant or "medium", device=device, default_dtype=dtype)
        if head:
            kwargs["head"] = head
        if disp and not head:
            try:
                import torch_dftd  # noqa: F401
                kwargs.update(dispersion=True, damping=d3, dispersion_xc="pbe")
                D3_USED["damping"] = d3
            except ImportError:
                print("[WARN] torch-dftd not installed; running without D3.", flush=True)
                D3_USED["reason"] = L("torch-dftd bu ortamda kurulu değil", "torch-dftd is not installed in this environment")
            return mace_mp(**kwargs)
        calc = mace_mp(**kwargs)
        if head:
            log(f"[INFO] MACE head: {head} (available: {getattr(calc, 'available_heads', '?')})")
        if disp:
            try:
                from ase.calculators.mixing import SumCalculator
                summed = SumCalculator([calc, _d3_calculator(device, dtype, d3)])
                D3_USED["damping"] = d3
                return summed
            except ImportError:
                print("[WARN] torch-dftd not installed; running without D3.", flush=True)
                D3_USED["reason"] = L("torch-dftd bu ortamda kurulu değil", "torch-dftd is not installed in this environment")
        return calc

    if family == "SevenNet":
        try:
            from sevenn.calculator import SevenNetCalculator
        except ImportError:  # sevenn < 0.10
            from sevenn.sevennet_calculator import SevenNetCalculator
        model_arg, modal = sevenn_model_arg(variant, opts)
        if modal == "auto":
            modal = None
            try:
                return SevenNetCalculator(model=model_arg, device=device)
            except ValueError as exc:  # "modal argument missing (avail: [...])"
                import re
                found = re.findall(r"'([^']+)'", str(exc))
                if not found:
                    raise
                modal = found[0]
                log(f"[INFO] SevenNet: modal not given, using the first available one: {modal}")
        print(f"[INFO] SevenNet model: {model_arg}" + (f" (modal={modal})" if modal else ""), flush=True)
        if modal:
            return SevenNetCalculator(model=model_arg, device=device, modal=modal)
        return SevenNetCalculator(model=model_arg, device=device)

    if family in ("ORB_v2", "ORB"):
        from orb_models.forcefield import pretrained
        try:
            from orb_models.forcefield.inference.calculator import ORBCalculator  # orb-models >= 0.6
        except ImportError:
            from orb_models.forcefield.calculator import ORBCalculator  # orb-models <= 0.5
        name = variant or "orb-v2"
        # orb-models compiles its model with torch.compile by default; that needs a C++ compiler
        # (on Windows the Visual Studio Build Tools, "cl"), which most machines do not have.
        # Compilation only saves time, so it is switched off; older orb-models without the option still load.
        if family == "ORB_v2" and name == "orb-v2":
            try:
                orbff = pretrained.orb_v2(device=device, compile=False)
            except TypeError:
                orbff = pretrained.orb_v2(device=device)
            return ORBCalculator(orbff, device=device)
        loader = getattr(pretrained, "ORB_PRETRAINED_MODELS", {}).get(name) or getattr(pretrained, name.replace("-", "_"), None)
        if loader is None:
            raise ValueError(f"Unknown ORB model: {name}")
        precision = "float64" if dtype == "float64" else "float32-high"
        try:
            orbff = loader(device=device, precision=precision, compile=False)
        except TypeError:
            try:
                orbff = loader(device=device, precision=precision)
            except TypeError:
                orbff = loader(device=device)
        return ORBCalculator(orbff, device=device)

    if family == "MatterSim":
        from mattersim.forcefield import MatterSimCalculator
        # Load the checkpoint the user selected (1M or 5M); the bare
        # constructor would silently fall back to the 1M model.
        ckpt = variant if variant and variant.lower().startswith("mattersim-") else "MatterSim-v1.0.0-1M"
        if not ckpt.lower().endswith(".pth"):
            ckpt = ckpt + ".pth"
        print(f"[INFO] MatterSim checkpoint: {ckpt}", flush=True)
        return MatterSimCalculator.from_checkpoint(load_path=ckpt, device=device)

    if family == "CHGNet":
        from chgnet.model import CHGNet
        from chgnet.model.dynamics import CHGNetCalculator
        # Pretrained weights ship with the chgnet package: 0.3.0 (MPtrj, default),
        # r2scan (MP-r2SCAN transfer learning) and 0.2.0 (legacy).
        name = variant if variant in ("0.3.0", "r2scan", "0.2.0") else "0.3.0"
        print(f"[INFO] CHGNet model: {name}", flush=True)
        model = CHGNet.load(model_name=name, use_device=device, verbose=False)
        return _boxed(CHGNetCalculator)(model=model, use_device=device)

    if family == "Custom":
        path = str(opts.get("custom_path", "")).strip()
        ctype = str(opts.get("custom_type", "mace"))
        if not path or not Path(path).exists():
            raise FileNotFoundError(f"Model file not found: {path}")
        log(f"[INFO] Custom model ({ctype}): {path}")
        if ctype == "mace":
            from mace.calculators import MACECalculator
            return MACECalculator(model_paths=path, device=device, default_dtype=dtype)
        if ctype == "sevenn":
            try:
                from sevenn.calculator import SevenNetCalculator
            except ImportError:
                from sevenn.sevennet_calculator import SevenNetCalculator
            modal = str(opts.get("modal", "") or "").strip() or None
            return SevenNetCalculator(model=path, device=device, modal=modal) if modal else SevenNetCalculator(model=path, device=device)
        if ctype == "mattersim":
            from mattersim.forcefield import MatterSimCalculator
            return MatterSimCalculator.from_checkpoint(load_path=path, device=device)
        if ctype == "chgnet":
            from chgnet.model import CHGNet
            from chgnet.model.dynamics import CHGNetCalculator
            return CHGNetCalculator(model=CHGNet.from_file(path), use_device=device)
        raise ValueError(f"Unknown custom model type: {ctype}")

    raise ValueError(f"Unsupported model family: {family}")


# ------------------------------------------------------------------------------------------- provenance (stage 26)
PROVENANCE_PACKAGES = ("ase", "numpy", "scipy", "torch", "mace-torch", "sevenn", "orb-models", "mattersim", "chgnet",
                       "torch-dftd", "phonopy", "phono3py", "spglib", "icet")
WEIGHT_EXT = (".model", ".pt", ".pth", ".ckpt", ".safetensors", ".tar")


def package_versions():
    """Versions of the packages installed in this model environment (the ones not installed are left out)."""
    out = {"python": sys.version.split()[0]}
    try:
        from importlib.metadata import version, PackageNotFoundError
    except ImportError:  # pragma: no cover
        return out
    for name in PROVENANCE_PACKAGES:
        try:
            out[name] = version(name)
        except PackageNotFoundError:
            pass
        except Exception:
            pass
    return out


def file_sha256(path, limit=8 * 1024 ** 3):
    import hashlib
    h = hashlib.sha256()
    try:
        if os.path.getsize(path) > limit:
            return ""
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return ""


class WeightCapture:
    """Notes every model-weight file that the model package reads while the calculator is built (torch.load,
    safetensors), so methods.txt can name the exact file and its SHA-256."""

    def __init__(self):
        self.paths = []
        self._undo = []

    def _note(self, f):
        try:
            p = os.fspath(f)
        except TypeError:
            p = getattr(f, "name", None)
        if isinstance(p, (str, bytes)):
            p = os.path.abspath(p if isinstance(p, str) else p.decode())
            if os.path.isfile(p) and p not in self.paths:
                self.paths.append(p)

    def __enter__(self):
        try:
            import torch
            orig = torch.load

            def load(f, *a, **k):
                self._note(f)
                return orig(f, *a, **k)
            torch.load = load
            self._undo.append(lambda: setattr(torch, "load", orig))
        except Exception:
            pass
        try:
            import safetensors.torch as st
            orig_st = st.load_file

            def load_file(f, *a, **k):
                self._note(f)
                return orig_st(f, *a, **k)
            st.load_file = load_file
            self._undo.append(lambda: setattr(st, "load_file", orig_st))
        except Exception:
            pass
        return self

    def __exit__(self, *exc):
        for u in reversed(self._undo):
            try:
                u()
            except Exception:
                pass
        return False

    def files(self, spec):
        paths = list(self.paths)
        custom = str((_opts(spec) or {}).get("custom_path", "") or "").strip()
        if custom and os.path.isfile(custom) and os.path.abspath(custom) not in paths:
            paths.insert(0, os.path.abspath(custom))
        out = []
        for p in paths[:6]:
            try:
                size = os.path.getsize(p)
            except OSError:
                size = 0
            out.append({"path": p, "name": os.path.basename(p), "size_bytes": size, "sha256": file_sha256(p)})
        return out


# ---------------------------------------------------------------------------
# Model weights: download progress, offline check, pre-download (plan stage 29)
# ---------------------------------------------------------------------------
OFFLINE_MARK = "MLIP-offline-check"


def weight_cache_dirs():
    """Folders where the model packages keep downloaded weights (they create them on first use)."""
    home = Path.home()
    xdg = Path(os.environ.get("XDG_CACHE_HOME") or (home / ".cache"))
    dirs = [xdg / "mace", Path(os.environ.get("CACHED_PATH_CACHE_ROOT") or (home / ".cache" / "cached_path")),
            home / ".local" / "mattersim" / "pretrained_models", home / ".cache" / "sevennet",
            xdg / "torch" / "hub" / "checkpoints"]
    try:
        import importlib.util
        sp = importlib.util.find_spec("sevenn")
        if sp is not None and sp.origin:
            dirs.append(Path(sp.origin).parent / "pretrained_potentials")
    except Exception:
        pass
    extra = os.environ.get("MLIP_WEIGHT_CACHE_DIRS", "")          # tests, or a site-wide cache
    dirs += [Path(x) for x in extra.split(os.pathsep) if x]
    return dirs


def _tree_bytes(dirs):
    total = 0
    for d in dirs:
        if not d.is_dir():
            continue
        for root, _sub, files in os.walk(d):
            for f in files:
                try:
                    total += os.path.getsize(os.path.join(root, f))
                except OSError:
                    pass
    return total


class DownloadWatch:
    """While a model is built, watches the weight caches grow and prints ``[DOWNLOAD] done/total`` (bytes) about once a
    second, so the window can show "downloading model weights: 34 / 120 MB" instead of a silent wait. The total comes
    from the Content-Length of the downloads (urllib and requests are watched); it is 0 when no server sent one."""

    def __init__(self, interval=1.0, emit=None):
        self.interval = interval
        self.dirs = weight_cache_dirs()
        self.totals = {}
        self.downloaded = 0
        self.started = time.time()
        self._stop = threading.Event()
        self._undo = []
        self._emit = emit or (lambda line: print(line, flush=True))

    def _note_response(self, url, headers):
        try:
            n = int(headers.get("Content-Length") or 0)
        except Exception:
            n = 0
        if n > 1_000_000:                       # weight files, not small metadata requests
            self.totals[str(url)] = n

    def _patch(self):
        try:
            import urllib.request as ur
            orig = ur.urlopen

            def urlopen(url, *a, **k):
                r = orig(url, *a, **k)
                self._note_response(getattr(url, "full_url", url), getattr(r, "headers", {}) or {})
                return r
            ur.urlopen = urlopen
            self._undo.append(lambda: setattr(ur, "urlopen", orig))
        except Exception:
            pass
        try:
            import requests
            orig_send = requests.Session.send

            def send(sess, request, **k):
                r = orig_send(sess, request, **k)
                if getattr(request, "method", "GET") == "GET":
                    self._note_response(request.url, r.headers)
                return r
            requests.Session.send = send
            self._undo.append(lambda: setattr(requests.Session, "send", orig_send))
        except Exception:
            pass

    def _run(self):
        last = -1
        while not self._stop.wait(self.interval):
            done = max(0, _tree_bytes(self.dirs) - self.start_bytes)
            if done > 0 and done != last:
                self._emit(f"[DOWNLOAD] {done}/{sum(self.totals.values())}")
                last = done

    def __enter__(self):
        self.start_bytes = _tree_bytes(self.dirs)
        self._patch()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._thread.join(timeout=5)
        for u in reversed(self._undo):
            try:
                u()
            except Exception:
                pass
        self.downloaded = max(0, _tree_bytes(self.dirs) - self.start_bytes)
        if self.downloaded:
            secs = max(0.1, time.time() - self.started)
            self._emit(f"[DOWNLOAD] {self.downloaded}/{max(self.downloaded, sum(self.totals.values()))}")
            log(f"[INFO] Model weights downloaded: {self.downloaded / 1e6:.1f} MB in {secs:.0f} s "
                f"({self.downloaded / 1e6 / secs:.1f} MB/s); later runs use the stored copy.")
        return False


class Offline:
    """Blocks network connections while a model is built, so a check tells whether its weights are already on disk."""

    def __enter__(self):
        import socket
        self._socket = socket
        self._orig = (socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo)

        def refuse(*_a, **_k):
            raise OSError(f"{OFFLINE_MARK}: no network during the offline check")
        socket.socket.connect = refuse
        socket.socket.connect_ex = refuse
        socket.create_connection = refuse
        socket.getaddrinfo = refuse
        return self

    def __exit__(self, *exc):
        s = self._socket
        s.socket.connect, s.socket.connect_ex, s.create_connection, s.getaddrinfo = self._orig
        return False


def fetch_weights(spec, out_path):
    """``weights_mode`` "download": build the model once on the CPU, which downloads its weights the same way a job
    would; "check": build it with the network blocked, which tells whether it can run offline. Writes a small JSON."""
    mode = spec.get("weights_mode", "download")
    spec = dict(spec, device="cpu", d3_dispersion="none")
    res = {"mode": mode, "model_key": spec.get("model_key"), "ok": False, "downloaded_bytes": 0, "weights": [],
           "needs_network": False, "error": ""}
    t0 = time.time()
    try:
        with WeightCapture() as cap, DownloadWatch() as dl:
            if mode == "check":
                with Offline():
                    _build_model(spec)
            else:
                _build_model(spec)
        res.update(ok=True, downloaded_bytes=dl.downloaded, weights=cap.files(spec))
    except BaseException as exc:            # a package may raise anything when the network is blocked
        text = f"{type(exc).__name__}: {exc}"
        chain, e = [text], exc
        while e is not None and len(chain) < 6:
            e = e.__cause__ or e.__context__
            if e is not None:
                chain.append(f"{type(e).__name__}: {e}")
        joined = " | ".join(chain)
        net_words = (OFFLINE_MARK, "URLError", "ConnectionError", "Max retries", "getaddrinfo", "Name or service",
                     "Temporary failure in name resolution", "NewConnectionError", "timed out")
        res.update(error=text[:500], needs_network=mode == "check" and any(w in joined for w in net_words))
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
    res["seconds"] = round(time.time() - t0, 2)
    Path(out_path).write_text(json.dumps(res, indent=2), encoding="utf-8")
    log(f"[INFO] Weights {mode}: {'ok' if res['ok'] else res['error']}")
    return res


def provenance(spec, capture):
    import platform
    return {"packages": package_versions(), "weights": capture.files(spec) if capture is not None else [],
            "platform": f"{platform.system()} {platform.release()} ({platform.machine()})",
            "device": spec.get("device"), "precision": spec.get("precision"),
            "d3_dispersion": D3_USED["damping"], "d3_requested": spec.get("d3_dispersion", "none"),
            "d3_note": D3_USED.get("reason", ""),
            "model_family": spec.get("model_family"),
            "model_variant": spec.get("model_variant"), "model_name": spec.get("model_name"),
            "model_options": dict(_opts(spec) or {}), "started": time.strftime("%Y-%m-%d %H:%M:%S")}


def build_committee(spec):
    """MACE committee (several checkpoints in one MACECalculator) for uncertainty."""
    from mace.calculators import MACECalculator
    from mace.calculators.foundations_models import download_mace_mp_checkpoint

    names = spec.get("committee_variants") or ["small", "medium", "large"]
    paths = [download_mace_mp_checkpoint(n) for n in names]
    log(f"[INFO] Committee models: {', '.join(names)}")
    return MACECalculator(model_paths=paths, device=spec.get("device", "cpu"), default_dtype=spec.get("precision", "float64"))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def to_jsonable(obj):
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return to_jsonable(obj.tolist())
    if isinstance(obj, (np.floating,)):
        v = float(obj)
        return v if math.isfinite(v) else None
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, complex):
        return [obj.real, obj.imag]
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


def axis_heights(cell):
    cell = np.asarray(cell, dtype=float)
    vol = abs(float(np.linalg.det(cell)))
    out = []
    for i in range(3):
        j, k = (i + 1) % 3, (i + 2) % 3
        area = float(np.linalg.norm(np.cross(cell[j], cell[k])))
        out.append(vol / area if area > 1e-12 else 0.0)
    return np.array(out)


def detect_kind(atoms):
    pbc = [bool(x) for x in atoms.pbc]
    if not any(pbc) or atoms.cell.rank < 3:
        return "molecule", None
    frac = atoms.get_scaled_positions(wrap=True)
    heights = axis_heights(atoms.cell.array)
    empty = []
    for ax in range(3):
        if not pbc[ax]:
            empty.append(ax)
            continue
        f = np.sort(frac[:, ax] % 1.0)
        gap = heights[ax] if len(f) == 1 else float(np.diff(np.concatenate([f, [f[0] + 1.0]])).max() * heights[ax])
        if gap > 6.0:
            empty.append(ax)
    if not empty:
        return "bulk", None
    if len(empty) == 1:
        return "slab", empty[0]
    return "molecule", None


def is_periodic(atoms):
    return any(atoms.pbc) and atoms.cell.rank == 3


def parse_supercell(text, dims=3):
    s = str(text or "").strip().lower().replace("×", "x").replace("*", "x").replace(",", "x").replace(" ", "")
    if s in ("", "auto", "otomatik"):
        return "auto"
    nums = [int(p) for p in s.split("x") if p]
    if len(nums) == 1:
        nums = nums * dims
    return tuple(nums)


def parse_hkl(text):
    import re
    s = str(text).strip().replace("(", "").replace(")", "")
    parts = [p for p in re.split(r"[ ,;]+", s) if p]
    if len(parts) == 1 and re.fullmatch(r"-?\d{3}", parts[0]):
        parts = list(parts[0])
    return tuple(int(p) for p in parts)


def parse_index_list(text, n):
    """'1,3,5-8' (1-based) -> sorted 0-based indices."""
    out = set()
    for part in str(text or "").replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            out.update(range(int(a) - 1, int(b)))
        else:
            out.add(int(part) - 1)
    return sorted(i for i in out if 0 <= i < n)


def layer_groups(z, tol=0.7):
    order = np.argsort(z)
    groups, current, last = [], [], None
    for i in order:
        if last is not None and z[i] - last > tol:
            groups.append(current)
            current = []
        current.append(int(i))
        last = z[i]
    if current:
        groups.append(current)
    return groups


def fixed_indices(atoms):
    idx = set()
    for c in atoms.constraints:
        if isinstance(c, FixAtoms):
            idx.update(int(i) for i in c.get_indices())
    return sorted(idx)


def apply_fix(atoms, mode, value, kind, axis=2):
    """Set FixAtoms from the step settings. 'auto' keeps constraints read from
    the file (e.g. POSCAR selective dynamics) or fixes the bottom two layers of a slab."""
    mode = str(mode or "auto")
    if mode == "auto":
        if fixed_indices(atoms):
            return fixed_indices(atoms)
        if kind != "slab":
            return []
        mode, value = "bottom_layers", "2"
    if mode == "none":
        atoms.set_constraint()
        return []
    if mode == "bottom_layers":
        n = max(0, int(float(value or 2)))
        groups = layer_groups(atoms.positions[:, axis])
        n = min(n, max(0, len(groups) - 1))
        idx = [i for g in groups[:n] for i in g]
    elif mode == "z_below":
        idx = [int(i) for i in np.where(atoms.positions[:, axis] < float(value))[0]]
    elif mode == "indices":
        idx = parse_index_list(value, len(atoms))
    else:
        idx = []
    atoms.set_constraint(FixAtoms(indices=idx) if idx else None)
    return idx


# ------------------------------------------------------------------------------------------------ live view (stage 46)
# While the Workbench's "Live view" window is open it keeps a file "live.on" in the job's temporary folder; the worker
# then writes the current atoms to "live.json" there, a few times a second at most. Every frame is a geometry of the
# calculation itself: nothing is interpolated or enlarged. Without the window the cost is one file check every 0.1 s.
LIVE = {"dir": None, "next": 0.0, "phase": 0, "kind": "", "ref": None, "seq": 0, "last": None}
LIVE_SECONDS = 0.1
LIVE_REST = 30.0           # after a frame wait at least this many times what it cost: about 3 % of the time at most


def live_start(kind, atoms):
    """A new motion begins (a relaxation, an MD run, a chain): displacements are measured from here."""
    if LIVE["dir"] is None:
        return
    LIVE.update(phase=LIVE["phase"] + 1, kind=kind, ref=atoms.positions.copy(), next=0.0)


def live_frame(atoms, info=None):
    """Write the present positions for the live view. ``info``: a function returning the numbers to show (called only when a
    frame is written). Never raises: the picture must not harm the calculation."""
    if LIVE["dir"] is None or time.time() < LIVE["next"]:
        return
    t0 = time.time()
    LIVE["next"] = t0 + LIVE_SECONDS
    try:
        if not os.path.exists(os.path.join(LIVE["dir"], "live.on")):
            return
        LIVE["seq"] += 1
        pos, ref = atoms.positions, LIVE["ref"]
        d = {"seq": LIVE["seq"], "phase": LIVE["phase"], "kind": LIVE["kind"], "numbers": atoms.numbers.tolist(), "positions": pos.round(4).tolist(),
             "cell": atoms.cell.array.round(5).tolist(), "pbc": [bool(x) for x in atoms.pbc], "info": info() if info else {}}
        if ref is not None and ref.shape == pos.shape:
            d["displacement_a"] = np.linalg.norm(pos - ref, axis=1).round(4).tolist()
        if LIVE["kind"] == "md":
            d["velocities_m_s"] = (atoms.get_velocities() * units.fs * 1e5).round(1).tolist()
        if LIVE["kind"] in ("md", "opt", "neb", "ts"):
            d["forces_ev_a"] = atoms.get_forces().round(4).tolist()       # already computed for this geometry
        _replace_text(os.path.join(LIVE["dir"], "live.json"), json.dumps(d))
    except Exception:
        pass
    LIVE["next"] = max(LIVE["next"], time.time() + LIVE_REST * (time.time() - t0))


def run_optimizer(target, name="BFGS", fmax=0.02, steps=500, logfile=None, callback=None):
    opt = OPTIMIZERS.get(name, BFGS)(target, logfile=logfile)
    at = getattr(target, "atoms", target)          # a cell filter wraps the atoms
    live_start("opt", at)
    opt.attach(lambda: live_frame(at, lambda: {"step": int(opt.nsteps), "energy_ev": float(at.get_potential_energy()), "fmax_ev_a": max_force(at)}), interval=1)
    if callback is not None:
        opt.attach(callback, interval=1)
    conv = opt.run(fmax=fmax, steps=steps)
    return bool(conv), int(opt.nsteps)


def max_force(atoms):
    f = atoms.get_forces()
    return float(np.sqrt((f ** 2).sum(axis=1)).max()) if len(f) else 0.0


# ---------------------------------------------------------------------------------------------- resume (stage 25)
# A workflow writes <output_dir>/_resume/: progress.json (the steps finished so far, per structure), the structure
# that the next step starts from (sNN_cur.extxyz, sNN_branch.extxyz) and a heartbeat. A geometry / cell
# relaxation also keeps <step folder>/_checkpoint.extxyz every few steps. A job started again with "resume": true
# keeps the finished steps and starts the interrupted relaxation from its last checkpoint. The folder is removed
# when the whole job has finished.
RESUME_DIR = "_resume"
CHECKPOINT = "_checkpoint.extxyz"
CHECKPOINT_EVERY = 5          # optimiser steps
CHECKPOINT_SECONDS = 30.0     # ...or this long, whichever comes first


def _replace_text(path, text):
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(str(tmp), str(path))


def write_atoms_atomic(atoms, path, **info):
    """Write a structure so that a crash in the middle never leaves half a file behind."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    a = atoms.copy()
    a.calc = None
    a.info.update(info)
    tmp = path.with_name(path.name + ".tmp.extxyz")
    write(str(tmp), a, format="extxyz")
    os.replace(str(tmp), str(path))


def read_checkpoint(path):
    """(atoms, optimiser step) of a relaxation checkpoint, or (None, 0)."""
    try:
        a = read(str(path), format="extxyz")
        a = a[-1] if isinstance(a, list) else a
        return a, int(a.info.get("opt_step", 0) or 0)
    except Exception:
        return None, 0


class Heartbeat(threading.Thread):
    """Writes the time every few seconds, so the program can tell a job that is still running from one that died."""

    def __init__(self, folder, every=15.0):
        super().__init__(daemon=True)
        self.path = Path(folder) / "heartbeat.json"
        self.every = every
        self.done = threading.Event()

    def stop(self):
        self.done.set()

    def beat(self):
        if self.done.is_set():
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            _replace_text(self.path, json.dumps({"time": time.time(), "pid": os.getpid()}))
        except Exception:
            pass

    def run(self):
        while not self.done.is_set():
            self.beat()
            self.done.wait(self.every)


def cell_mask_for_slab(axis):
    pairs = [(0, 0), (1, 1), (2, 2), (1, 2), (0, 2), (0, 1)]
    return [0 if axis in p else 1 for p in pairs]


VOIGT_PAIRS = [(0, 0), (1, 1), (2, 2), (1, 2), (0, 2), (0, 1)]
SYMPREC, SYMPREC_TIGHT = 1e-2, 1e-3   # Å; a relaxed structure is symmetric only to about its leftover forces


def spacegroup(atoms, symprec=SYMPREC):
    if not is_periodic(atoms):
        return "-"
    try:
        import spglib
        cell = (atoms.cell.array, atoms.get_scaled_positions(), atoms.get_atomic_numbers())
        return spglib.get_spacegroup(cell, symprec=symprec) or "-"
    except Exception:
        return "-"


def spacegroup_fields(atoms):
    """The space group within 0.01 Å, and the one within 0.001 Å too when it is another (a small distortion is not hidden)."""
    out = {"space_group": spacegroup(atoms), "space_group_symprec_a": SYMPREC}
    tight = spacegroup(atoms, SYMPREC_TIGHT)
    if tight != out["space_group"]:
        out["space_group_tight"] = tight
    return out


def symmetry_dataset(atoms, symprec=SYMPREC):
    """spglib's dataset of a periodic structure; None where spglib is missing or finds nothing."""
    try:
        import spglib
        return spglib.get_symmetry_dataset((atoms.cell.array, atoms.get_scaled_positions(), atoms.get_atomic_numbers()), symprec=symprec)
    except Exception:
        return None


def is_cubic(atoms):
    """Cubic by its space group; without spglib by the cell (cube, or primitive cell of an fcc or bcc lattice)."""
    ds = symmetry_dataset(atoms)
    if ds is not None:
        return int(ds.number) >= 195
    par = np.asarray(atoms.cell.cellpar())
    return bool(np.ptp(par[:3]) < 1e-3 * par[0] and np.ptp(par[3:]) < 0.05 and min(abs(par[3] - a) for a in (90.0, 60.0, 109.4712)) < 0.05)


def _axes_frame(a, c):
    """Right-handed unit vectors (rows) of a cell: z along c, y along c x a, x = y x z (along a where a is normal to c; y along b in a monoclinic cell)."""
    z = c / np.linalg.norm(c)
    y = np.cross(c, a)
    y = y / np.linalg.norm(y)
    return np.array([np.cross(y, z), y, z])


def _right_handed(cell):
    return cell if np.linalg.det(cell) > 0 else -cell        # an inversion: no change for a tensor of rank four


def _along(Q, n):
    """Q (rotation between two frames, z of both on the same line): a turn about z by a multiple of 360/n degrees, z up or down."""
    if abs(abs(Q[2, 2]) - 1) > 1e-3:
        return False
    t = np.degrees(np.arctan2(Q[0, 1], Q[0, 0])) * n / 360.0
    return bool(abs(t - round(t)) * 360.0 / n < 1.0)


def cell_parameters(cell):
    """a, b, c, alpha, beta, gamma of three vectors (rows)."""
    return Atoms(cell=cell, pbc=True).cell.cellpar()


def crystal_axes(atoms):
    """The axes of the crystal's conventional cell in the frame of the loaded cell; None where the symmetry cannot be found.

    ``rotation``: the unit vectors x, y, z (rows; a vector along the crystal axes is rotation @ v). ``cell``: a, b, c, alpha, beta, gamma of the
    cell they belong to; its vectors are basis @ the vectors of the loaded cell, and it is that cell itself where ``own`` is True. ``rule``: what x, y, z are parallel to ("abc", "ac", "bc" or "c"). The conventional cell is the standard one of spglib
    (hexagonal axes for a rhombohedral lattice); a loaded cell that is conventional itself keeps its own setting (Pbnm is not turned to Pnma)."""
    ds = symmetry_dataset(atoms)
    if ds is None:
        return None
    try:
        num, sg = int(ds.number), str(ds.international)
        loaded = _right_handed(np.array(atoms.cell.array, float))
        std = _right_handed(np.linalg.inv(np.asarray(ds.transformation_matrix, float)).T @ np.asarray(atoms.cell.array, float))
        Rl, Rs = _axes_frame(loaded[0], loaded[2]), _axes_frame(std[0], std[2])
        Q = Rl @ Rs.T
        right = bool(np.abs(np.asarray(atoms.cell.cellpar())[3:] - 90.0).max() < 0.5)
        if num <= 2:
            system, own = "triclinic", True
        elif num <= 15:
            b = loaded[1] / np.linalg.norm(loaded[1])
            system, own = "monoclinic", bool(abs(b @ Rs[1]) > 1 - 1e-4)
        elif num <= 74 or num >= 195:
            q = np.abs(Q)                                            # a, b, c along the three axes, in any order
            system, own = "orthorhombic" if num <= 74 else "cubic", right and bool(np.abs(q - np.round(q)).max() < 0.02)
        elif num <= 142:
            system, own = "tetragonal", right and _along(Q, 4)
        else:
            system = "trigonal" if num <= 167 else "hexagonal"
            own = _along(Q, 3 if sg.startswith("R") else 6)          # a turn by 60 degrees would change the sign of C14 of a rhombohedral crystal
        cell, R = (loaded, Rl) if own else (std, Rs)
        if own and abs(np.linalg.det(loaded) / np.linalg.det(std) - 1) > 1e-3:       # a supercell: the axes are those of the crystal's own cell
            if system in ("orthorhombic", "cubic", "tetragonal"):
                cell = np.array([std[int(np.abs(std @ r / np.linalg.norm(std, axis=1)).argmax())] for r in Rl])
                cell = np.abs(cell @ Rl.T) @ Rl
            elif system in ("trigonal", "hexagonal"):
                cell = std
        if np.abs(R - np.eye(3)).max() < 1e-7:
            R = np.eye(3)
        par = [round(float(x), 4) for x in cell_parameters(cell)]
        ac, bc, ab = (abs(par[k] - 90.0) < 0.1 for k in (4, 3, 5))
        rule = "abc" if ac and bc and ab else ("ac" if ac else ("bc" if bc and ab else "c"))
        basis = cell @ np.linalg.inv(np.asarray(atoms.cell.array, float))
        return dict(rotation=R, basis=basis, operations=np.asarray(ds.rotations, float), own=bool(np.abs(np.abs(basis) - np.eye(3)).max() < 1e-6), system=system, number=num, space_group=f"{sg} ({num})", cell=par, rule=rule)
    except Exception:
        return None


def rotate_stiffness(C, R):
    """A stiffness matrix in Voigt notation (xx yy zz yz xz xy, engineering shear strain) in the axes ``R`` (rows: new unit vectors)."""
    full = np.zeros((3, 3, 3, 3))
    for m, (i, j) in enumerate(VOIGT_PAIRS):
        for n, (k, l) in enumerate(VOIGT_PAIRS):
            full[i, j, k, l] = full[j, i, k, l] = full[i, j, l, k] = full[j, i, l, k] = C[m, n]
    full = np.einsum("ia,jb,kc,ld,abcd->ijkl", R, R, R, R, full, optimize=True)
    return np.array([[full[i, j, k, l] for k, l in VOIGT_PAIRS] for i, j in VOIGT_PAIRS])


def rotate_tensor(k, R):
    """Symmetric tensors of rank two, (..., 6) in the order xx yy zz yz xz xy, in the axes ``R`` (rows: new unit vectors)."""
    k = np.asarray(k, float)
    T = k[..., [[0, 5, 4], [5, 1, 3], [4, 3, 2]]]
    T = np.einsum("ia,jb,...ab->...ij", R, R, T)
    return np.stack([T[..., i, j] for i, j in VOIGT_PAIRS], axis=-1)


def axes_fields(axes):
    """What a result says about the axes it is written along."""
    if axes is None:
        return dict(c_axes="cell")
    return dict(c_axes="crystal", c_axes_rule=axes["rule"], c_axes_cell=axes["cell"], c_axes_space_group=axes["space_group"], c_axes_system=axes["system"], c_axes_own=axes["own"],
                c_axes_rotation=np.round(axes["rotation"], 10).tolist())


def axes_ascii(res):
    """The axes of a result for the CSV files."""
    if res.get("c_axes") != "crystal":
        return "x y z of the loaded cell"
    where = {"abc": "x || a; y || b; z || c", "ac": "x || a; z || c; y normal to both", "bc": "y || b; z || c; x normal to both", "c": "z || c; x in the a-c plane"}[res["c_axes_rule"]]
    return f"conventional cell of the crystal ({res['c_axes_space_group']}): {where}"


def equal_planes(axes, hkl):
    """The indices, in the conventional cell, of all planes that the symmetry makes equal to ``hkl`` of the loaded cell; empty when they are no whole numbers.

    A plane, not a reflection: without a common factor, (1 0 0) and not (2 0 0)."""
    same = np.array([np.asarray(hkl, float) @ g for g in axes["operations"]]) @ axes["basis"].T
    for m in range(1, 61):
        h = same / np.abs(same[0]).max() * m
        if np.abs(h - np.round(h)).max() < 0.02:
            return {tuple(int(x) for x in q) for q in np.round(h)}
    return set()


def hkl_note(atoms, hkl):
    """Which plane the indices of a loaded cell mean where that cell is not the conventional one; None where there is nothing to say."""
    axes = crystal_axes(atoms)
    if axes is None or axes["own"]:
        return None, None
    planes, g = equal_planes(axes, hkl), math.gcd(*(int(x) for x in hkl)) or 1
    h = max(planes, default=None)                                # the largest first indices: (1 1 1), not (-1 1 1)
    if h is None or tuple(int(x) // g for x in hkl) in planes:
        return h, None
    s = lambda q: "(" + " ".join(str(int(x)) for x in q) + ")"  # noqa: E731
    return h, L(f"Miller indisleri yüklenen hücreye göredir: {s(hkl)}, kristalin geleneksel hücresinde ({axes['space_group']}) {s(h)} düzlemidir. Yayımlanmış bir yüzeyle karşılaştırırken buna bakın ya da geleneksel hücreyi yükleyin.",
                f"The Miller indices refer to the loaded cell: {s(hkl)} is the plane {s(h)} of the conventional cell of the crystal ({axes['space_group']}). Look at this when you compare with a published surface, or load the conventional cell.")


def save_structure(atoms, folder, stem, poscar=True):
    folder.mkdir(parents=True, exist_ok=True)
    files = []
    p = folder / f"{stem}.extxyz"
    a = atoms.copy()
    a.calc = None
    write(str(p), a)
    files.append(str(p))
    if is_periodic(atoms):
        try:
            c = folder / f"{stem}.cif"
            write(str(c), a)
            files.append(str(c))
        except Exception:
            pass
        if poscar:
            try:
                v = folder / f"POSCAR_{stem}"
                write(str(v), a, format="vasp", direct=True, sort=False)
                files.append(str(v))
            except Exception:
                pass
    return files


def decimate(seq, n=800):
    seq = list(seq)
    if len(seq) <= n:
        return seq
    idx = np.linspace(0, len(seq) - 1, n).round().astype(int)
    return [seq[i] for i in idx]


# ---------------------------------------------------------------------------
# Workflow context
# ---------------------------------------------------------------------------

class Ctx:
    def __init__(self, spec, calc):
        self.spec = spec
        self.calc = calc
        self.caps = dict(energy=True, stress=True, dipole=False, magmom=False, confidence=False,
                         committee=False, charge_spin=False, molecular=False, direct=False)
        self.caps.update(spec.get("model_caps") or {})
        self.extras = list(spec.get("extras") or [])
        self._committee = None
        self.gas_cache = {}
        self.gas_geom = {}          # the relaxed reference molecules / solids behind gas_cache (error bars, stage 30)
        self.eb = ErrBars(self, spec.get("errbar_members") if "unc" in self.extras else [])
        self.reset_structure()

    def reset_structure(self):
        self.ads_indices = None
        self.neb_tangent = None
        self.has_md_velocities = False

    def prep(self, atoms, neutral=False):
        if self.caps.get("charge_spin"):
            opts = _opts(self.spec)
            if neutral:
                atoms.info["charge"], atoms.info["spin"] = 0, 1
            else:
                atoms.info["charge"] = int(round(float(str(opts.get("charge", 0)).replace(",", "."))))
                atoms.info["spin"] = int(round(float(str(opts.get("spin", 1)).replace(",", "."))))
        atoms.calc = self.calc
        return atoms

    def committee(self):
        if self._committee is None:
            self._committee = build_committee(self.spec)
        return self._committee


# ---------------------------------------------------------------------------
# Error bars from a model committee (plan stage 30)
# ---------------------------------------------------------------------------
EB_F_WARN = 0.15     # eV/Å: per-atom force spread over the committee above which the structure looks unfamiliar
EB_E_WARN = 0.025    # eV/atom: energy spread over the committee, same meaning
EB_STEPS = ("sp", "opt", "cell", "eos", "elastic", "ads", "surf", "vac", "hull", "defect")
EB_LABELS = {"energy_per_atom_ev": ("E/atom", "eV"), "pressure_gpa": ("P", "GPa"), "v0_a3": ("V0", "Å³"),
             "bulk_modulus_gpa": ("B", "GPa"), "c11_gpa": ("C11", "GPa"), "c12_gpa": ("C12", "GPa"),
             "c44_gpa": ("C44", "GPa"), "k_hill_gpa": ("K_H", "GPa"), "g_hill_gpa": ("G_H", "GPa"),
             "young_gpa": ("E", "GPa"), "best_e_ads_ev": ("E_ads", "eV"), "gamma_j_m2": ("γ", "J/m²"),
             "e_vacancy_ev": ("E_f", "eV"), "formation_energy_ev_atom": ("ΔH_f", "eV/atom"),
             "e_f_elements_ev": ("E_f(Δμ=0)", "eV")}


class ErrBars:
    """Error bars for the step results from a small committee: the main model and other models of the same family
    (``errbar_members``, chosen by the program). A step notes the geometries its property comes from (``keep``) or the
    energies its property adds up (``term``: property = sum of coefficient x energy + constants). Afterwards every
    member evaluates the same geometries, the property is computed again for each, and the spread (sample standard
    deviation) is the error bar. The geometries are not relaxed again with each member, so the bar is the spread of the
    models' energy surfaces at these geometries: a lower bound of the model error, not a confidence interval.
    D3 is left out of all members (it is the same term for each, so it does not change the spread)."""

    def __init__(self, ctx, variants):
        self.ctx = ctx
        self.variants = [str(v) for v in (variants or []) if str(v) and str(v) != str(ctx.spec.get("model_variant"))]
        self.kept, self.terms = {}, {}
        self._calcs = None

    def active(self):
        return bool(self.variants)

    @staticmethod
    def _clean(atoms):
        a = atoms.copy()
        a.calc = None
        a.set_constraint()
        return a

    def keep(self, sid, key, atoms):
        if self.active():
            self.kept.setdefault(sid, {})[key] = self._clean(atoms)

    def term(self, sid, atoms, coef):
        if self.active() and atoms is not None:
            self.terms.setdefault(sid, []).append((self._clean(atoms), float(coef)))

    def reset(self, sid):
        self.kept.pop(sid, None)
        self.terms.pop(sid, None)

    def calcs(self):
        """[(label, calculator)]: the main model first (without D3 when it had D3), then the members that load."""
        if self._calcs is None:
            spec = self.ctx.spec
            main = f"{spec.get('model_family')}/{spec.get('model_variant')}"
            out = []
            if D3_USED.get("damping", "none") != "none":
                out.append((main, _build_model(dict(spec, d3_dispersion="none"))))
            else:
                out.append((main, self.ctx.calc))
            for v in self.variants:
                try:
                    out.append((f"{spec.get('model_family')}/{v}",
                                _build_model(dict(spec, model_variant=v, d3_dispersion="none", model_options={}))))
                    log(f"[INFO] Error bars: committee member {spec.get('model_family')}/{v} ready")
                except Exception as exc:
                    log(f"[WARN] Error bars: {spec.get('model_family')}/{v} could not be loaded ({exc}); left out")
            self._calcs = out
        return self._calcs

    def evaluate(self, geoms, stress=False):
        """Energies (n_calc, n_geom), forces [n_calc][n_geom] and, if asked, stresses (n_calc, n_geom, 6)."""
        calcs = self.calcs()
        E = np.zeros((len(calcs), len(geoms)))
        S = np.zeros((len(calcs), len(geoms), 6)) if stress else None
        F = []
        for i, (_lab, c) in enumerate(calcs):
            row = []
            for j, g in enumerate(geoms):
                a = g.copy()
                self.ctx.prep(a)
                a.calc = c
                E[i, j] = float(a.get_potential_energy())
                try:
                    row.append(np.asarray(a.get_forces(), dtype=float))
                except Exception:
                    row.append(np.zeros((len(a), 3)))
                if stress:
                    S[i, j] = a.get_stress(voigt=True)
            F.append(row)
        return E, F, S


def _sd(values):
    v = np.asarray(values, dtype=float)
    return float(np.std(v, ddof=1)) if v.size >= 2 else 0.0


def _bar(value, members, labels, nd=4):
    return {"value": value, "std": round(_sd(members), nd), "members": {lab: round(float(x), nd) for lab, x in zip(labels, members)}}


def _ood(E, F, geoms, where):
    """Largest per-atom force spread and energy spread per atom over the committee, and a warning above the limits."""
    fmax_spread, e_spread = 0.0, 0.0
    for j, g in enumerate(geoms):
        fs = np.stack([F[i][j] for i in range(len(F))])                  # (n_calc, n_atoms, 3)
        if fs.shape[0] >= 2:
            per_atom = np.sqrt(np.var(fs, axis=0, ddof=1).sum(axis=1))
            fmax_spread = max(fmax_spread, float(per_atom.max()))
        e_spread = max(e_spread, _sd(E[:, j]) / max(1, len(g)))
    warn = None
    if fmax_spread > EB_F_WARN or e_spread > EB_E_WARN:
        warn = L(f"{where}: modeller bu yapıda birbirinden ayrışıyor (kuvvet farkı {fmax_spread:.2f} eV/Å, enerji farkı "
                 f"{1000 * e_spread:.0f} meV/atom). Yapı eğitim verisinin dışında olabilir; sonucu DFT ile doğrulayın.",
                 f"{where}: the models disagree on this structure (force spread {fmax_spread:.2f} eV/Å, energy spread "
                 f"{1000 * e_spread:.0f} meV/atom). The structure may lie outside the training data; check the result with DFT.")
    return round(fmax_spread, 4), round(1000 * e_spread, 2), warn


def _elastic_from(C, R=None):
    """Voigt / Reuss / Hill moduli (GPa) from the 6x6 stiffness fit (eV/Å³), the same formulas as step_elastic; ``R``: the crystal axes of the step."""
    Cg = 0.5 * (C + C.T) / units.GPa
    if R is not None:
        Cg = rotate_stiffness(Cg, np.asarray(R, float))
    out = {"c11_gpa": Cg[0, 0], "c12_gpa": Cg[0, 1], "c44_gpa": Cg[3, 3]}
    out["k_voigt_gpa"] = (Cg[0, 0] + Cg[1, 1] + Cg[2, 2] + 2 * (Cg[0, 1] + Cg[0, 2] + Cg[1, 2])) / 9.0
    out["g_voigt_gpa"] = (Cg[0, 0] + Cg[1, 1] + Cg[2, 2] - (Cg[0, 1] + Cg[0, 2] + Cg[1, 2]) + 3 * (Cg[3, 3] + Cg[4, 4] + Cg[5, 5])) / 15.0
    try:
        S = np.linalg.inv(Cg)
        kr = 1.0 / (S[0, 0] + S[1, 1] + S[2, 2] + 2 * (S[0, 1] + S[0, 2] + S[1, 2]))
        gr = 15.0 / (4 * (S[0, 0] + S[1, 1] + S[2, 2]) - 4 * (S[0, 1] + S[0, 2] + S[1, 2]) + 3 * (S[3, 3] + S[4, 4] + S[5, 5]))
        kh, gh = (out["k_voigt_gpa"] + kr) / 2, (out["g_voigt_gpa"] + gr) / 2
        out.update(k_hill_gpa=kh, g_hill_gpa=gh, young_gpa=9 * kh * gh / (3 * kh + gh))
    except np.linalg.LinAlgError:
        pass
    return out


def errorbars_for_step(ctx, sid, r, geom):
    """The error bars of one finished step (``r`` is its return value, ``geom`` the structure it ended on)."""
    eb = ctx.eb
    res = r["results"]
    labels = [lab for lab, _c in eb.calcs()]
    if len(labels) < 2:
        return {"error": L("Komitede ikinci model yüklenemedi.", "No second model of the committee could be loaded.")}
    out = {"members": labels, "values": {}, "note": L(
        "Aynı geometrilerde model saçılımı (örneklem standart sapması); geometri her modelle yeniden gevşetilmedi, "
        "bu yüzden gerçek hatanın alt sınırıdır.",
        "Spread of the models at the same geometries (sample standard deviation); the geometry is not relaxed again "
        "with each model, so this is a lower bound of the real error.")}
    warns = []
    if sid in ("sp", "opt", "cell"):
        periodic = is_periodic(geom)
        E, F, S = eb.evaluate([geom], stress=periodic)
        n = len(geom)
        out["values"]["energy_per_atom_ev"] = _bar(round(float(E[0, 0]) / n, 6), E[:, 0] / n, labels, 6)
        if periodic:
            p = -S[:, 0, :3].mean(axis=1) / units.GPa
            out["values"]["pressure_gpa"] = _bar(round(float(p[0]), 4), p, labels, 4)
        fspread, espread, w = _ood(E, F, [geom], L("Son yapı", "Final structure"))
    elif sid == "eos":
        from ase.eos import EquationOfState
        kept = eb.kept.get("eos") or {}
        geoms = [kept[k] for k in sorted(kept)]
        E, F, _S = eb.evaluate(geoms)
        vols = [g.get_volume() for g in geoms]
        v0s, bs = [], []
        for i in range(len(labels)):
            v0, _e0, B = EquationOfState(vols, list(E[i]), eos=str(res.get("eos_type", "birchmurnaghan"))).fit()
            v0s.append(v0)
            bs.append(B / units.GPa)
        out["values"]["v0_a3"] = _bar(res.get("v0_a3"), v0s, labels, 4)
        out["values"]["bulk_modulus_gpa"] = _bar(res.get("bulk_modulus_gpa"), bs, labels, 3)
        fspread, espread, w = _ood(E, F, geoms, "EOS")
    elif sid == "elastic":
        if res.get("dimension") == "2D":
            return None
        kept = eb.kept.get("elastic") or {}
        keys = sorted(kept)
        geoms = [kept[k] for k in keys]
        E, F, S = eb.evaluate(geoms, stress=True)
        comps = sorted({j for j, _e in keys})
        per = []
        for i in range(len(labels)):
            C = np.zeros((6, 6))
            for j in comps:
                idx = [n for n, (jj, _e) in enumerate(keys) if jj == j]
                strains = [keys[n][1] for n in idx]
                for k in range(6):
                    C[k, j] = np.polyfit(strains, S[i, idx, k], 1)[0]
            per.append(_elastic_from(C, res.get("c_axes_rotation")))
        for name in ("c11_gpa", "c12_gpa", "c44_gpa", "k_hill_gpa", "g_hill_gpa", "young_gpa"):
            if all(name in d for d in per):
                main = res.get(name) if name in res else None
                if main is None and name in ("c11_gpa", "c12_gpa", "c44_gpa") and res.get("c_gpa"):
                    a, b = {"c11_gpa": (0, 0), "c12_gpa": (0, 1), "c44_gpa": (3, 3)}[name]
                    main = res["c_gpa"][a][b]
                out["values"][name] = _bar(main, [d[name] for d in per], labels, 2)
        fspread, espread, w = _ood(E, F, geoms, L("Elastik", "Elastic"))
    elif sid in ("ads", "surf", "vac", "hull", "defect"):
        terms = eb.terms.get(sid) or []
        if not terms:
            return None
        geoms = [g for g, _c in terms]
        E, F, _S = eb.evaluate(geoms)
        coef = np.array([c for _g, c in terms])
        vals = E @ coef                                        # the property for each model, without its constants
        name, unit_nd = {"ads": ("best_e_ads_ev", 4), "surf": ("gamma_j_m2", 4), "vac": ("e_vacancy_ev", 4),
                         "hull": ("formation_energy_ev_atom", 4), "defect": ("e_f_elements_ev", 4)}[sid]
        out["values"][name] = _bar(res.get(name), vals - vals[0] + float(res.get(name) or 0.0), labels, unit_nd)
        fspread, espread, w = _ood(E, F, geoms, {"ads": L("Adsorpsiyon", "Adsorption"), "surf": L("Yüzey", "Surface"),
                                                  "vac": L("Boşluk", "Vacancy"), "hull": L("Oluşum", "Formation"),
                                                  "defect": L("Kusur", "Defect")}[sid])
    else:
        return None
    out["force_spread_max_ev_a"] = fspread
    out["energy_spread_mev_atom"] = espread
    out["out_of_distribution"] = bool(w)
    if w:
        warns.append(w)
    out["warnings"] = warns
    out["summary"] = ", ".join(f"{EB_LABELS.get(k, (k, ''))[0]} ±{v['std']:g} {EB_LABELS.get(k, ('', ''))[1]}".rstrip()
                               for k, v in out["values"].items() if v.get("std") is not None)
    return out


def collect_extras(ctx, atoms):
    out = {}
    if not ctx.extras or atoms is None:
        return out
    key = (atoms.get_atomic_numbers().tobytes(), np.round(atoms.positions, 6).tobytes(), np.round(atoms.cell.array, 6).tobytes())
    cached = getattr(ctx, "_extras_cache", None)
    if cached is not None and cached[0] == key:
        return dict(cached[1])
    out = _collect_extras(ctx, atoms)
    ctx._extras_cache = (key, dict(out))
    return out


def _collect_extras(ctx, atoms):
    out = {}
    try:
        at = atoms.copy()
        ctx.prep(at)
        if ctx.caps.get("energy", True):
            at.get_potential_energy()
        res = dict(getattr(at.calc, "results", {}) or {})
    except Exception as exc:
        return {"error": str(exc)}
    if "mag" in ctx.extras:
        m = res.get("magmoms")
        if m is not None:
            m = np.asarray(m, dtype=float).ravel()
            out["magmoms"] = m.round(4).tolist()
            out["total_magmom"] = round(float(m.sum()), 4)
            out["symbols"] = at.get_chemical_symbols()
    if "dip" in ctx.extras:
        dip = res.get("dipole")
        if dip is None:
            try:
                dip = at.calc.get_property("dipole", at)
            except Exception:
                dip = None
        if dip is not None:
            d = np.asarray(dip, dtype=float).ravel()
            out["dipole_eA"] = d.round(5).tolist()
            out["dipole_debye"] = round(float(np.linalg.norm(d) / 0.2081943), 4)
        for key in ("charges", "fukui_functions", "polarizability"):
            if res.get(key) is not None:
                out[key] = np.asarray(res[key], dtype=float).round(5).tolist()
    if "unc" in ctx.extras:
        if ctx.caps.get("confidence") and res.get("confidence") is not None:
            logits = np.asarray(res["confidence"], dtype=float)
            if logits.ndim == 2 and logits.shape[1] > 1:
                p = np.exp(logits - logits.max(axis=1, keepdims=True))
                p /= p.sum(axis=1, keepdims=True)
                edges = None
                try:
                    edges = at.calc.model.heads["confidence"].bin_edges.detach().cpu().numpy()
                except Exception:
                    edges = np.linspace(0.0, 0.3, logits.shape[1] + 1)
                centers = 0.5 * (edges[:-1] + edges[1:])
                err = p @ centers
                out["force_error_est_ev_a"] = err.round(4).tolist()
                out["force_error_est_max"] = round(float(err.max()), 4)
                out["force_error_est_mean"] = round(float(err.mean()), 4)
        elif ctx.caps.get("committee"):
            try:
                cat = atoms.copy()
                cat.calc = ctx.committee()
                cat.get_potential_energy()
                r = cat.calc.results
                if "energy_var" in r:
                    out["committee_energy_std_ev"] = round(float(np.sqrt(r["energy_var"])), 6)
                if "forces_var" in r:
                    fs = np.sqrt(np.asarray(r["forces_var"]).sum(axis=1))
                    out["committee_force_std_max_ev_a"] = round(float(fs.max()), 5)
                    out["committee_force_std_per_atom"] = fs.round(5).tolist()
            except Exception as exc:
                out["committee_error"] = str(exc)
    return out


# ---------------------------------------------------------------------------
# Steps. Each returns dict(results=..., files=[...], out_atoms=Atoms|None, warnings=[...])
# ---------------------------------------------------------------------------

def step_sp(ctx, atoms, p, kind, vac, d):
    ctx.prep(atoms)
    res = {}
    if not ctx.caps.get("energy", True):
        for prop in ("dipole", "charges", "polarizability", "bec"):
            try:
                val = atoms.calc.get_property(prop, atoms)
                res[prop] = np.asarray(val, dtype=float).round(6).tolist()
            except Exception:
                pass
        if "dipole" in res:
            res["dipole_debye"] = round(float(np.linalg.norm(res["dipole"]) / 0.2081943), 4)
        return dict(results=res, files=save_structure(atoms, d, "structure"), out_atoms=None, warnings=[])
    e = float(atoms.get_potential_energy())
    f = atoms.get_forces()
    fn = np.sqrt((f ** 2).sum(axis=1))
    res.update(energy_ev=round(e, 6), energy_per_atom_ev=round(e / len(atoms), 6),
               fmax_ev_a=round(float(fn.max()), 5), fmax_atom=int(fn.argmax()) + 1)
    if is_periodic(atoms) and ctx.caps.get("stress", True):
        try:
            s = atoms.get_stress(voigt=True) / units.GPa
            res["stress_gpa"] = np.round(s, 4).tolist()
            res["pressure_gpa"] = round(float(-s[:3].mean()), 4)
        except Exception:
            pass
    try:
        pe = atoms.get_potential_energies()
        res["per_atom_energies_ev"] = np.round(pe, 5).tolist()
    except Exception:
        pass
    log(f"[SP] E = {e:.6f} eV | fmax = {fn.max():.4f} eV/A")
    return dict(results=res, files=save_structure(atoms, d, "structure"), out_atoms=None, warnings=[])


def step_opt(ctx, atoms, p, kind, vac, d, cell=False):
    ctx.prep(atoms)
    fixed = apply_fix(atoms, p.get("fix", "auto"), p.get("fix_value", "2"), kind, vac if vac is not None else 2)
    warnings = []
    e0 = float(atoms.get_potential_energy())
    v0 = float(atoms.get_volume()) if is_periodic(atoms) else 0.0
    target = atoms
    if cell:
        if not is_periodic(atoms):
            raise ValueError(L("Hücre gevşetme periyodik bir hücre ister.", "Cell relaxation needs a periodic cell."))
        mask = cell_mask_for_slab(vac) if kind == "slab" else None
        press = float(p.get("pressure_gpa", 0.0)) * units.GPa
        try:
            target = CellFilter(atoms, mask=mask, scalar_pressure=press)
        except TypeError:
            target = CellFilter(atoms, mask=mask)
        if kind == "slab":
            warnings.append(L("Hücre yalnızca düzlem içinde gevşetildi.", "Cell relaxed in-plane only."))
    frames = []
    start_step = int(p.get("_resume_step", 0) or 0)       # > 0: this relaxation goes on from a checkpoint
    ck_path = Path(d) / CHECKPOINT
    ck = {"n": 0, "t": time.time()}
    stop_after = int((ctx.spec or {}).get("test_interrupt_after_opt_steps", 0) or 0)   # test hook: die mid-run

    def _rec():
        if len(frames) < 400:
            frames.append({
                "step": start_step + len(frames), "energy_ev": round(float(atoms.get_potential_energy()), 6),
                "fmax_ev_a": round(max_force(atoms), 5),
                "volume_a3": round(float(atoms.get_volume()), 4) if is_periodic(atoms) else 0.0,
                "positions": atoms.get_positions().round(5).tolist(), "cell": atoms.get_cell().round(5).tolist(),
            })
        ck["n"] += 1
        if ck["n"] % CHECKPOINT_EVERY == 0 or time.time() - ck["t"] >= CHECKPOINT_SECONDS:
            try:
                write_atoms_atomic(atoms, ck_path, opt_step=start_step + ck["n"])
                ck["t"] = time.time()
            except Exception:
                pass
        if stop_after and start_step == 0 and ck["n"] >= stop_after:
            log("[TEST] interrupted on purpose")
            sys.stdout.flush()
            os._exit(9)

    name = str(p.get("optimizer", "BFGS"))
    fmax = float(p.get("fmax", 0.02))
    steps = int(float(p.get("steps", 500)))
    budget = max(1, steps - start_step)
    if start_step:
        warnings.append(L(f"Yarıda kalan gevşetme {start_step}. adımdan sürdürüldü.",
                          f"The interrupted relaxation was resumed from step {start_step}."))
    log(f"[OPT] {name}, fmax={fmax}, steps<={budget}, cell={'yes' if cell else 'no'}, fixed atoms={len(fixed)}"
        + (f", resumed from step {start_step}" if start_step else ""))
    conv, n = run_optimizer(target, name, fmax, budget, logfile="-", callback=_rec)
    n += start_step
    try:
        ck_path.unlink()
    except OSError:
        pass
    if not conv:
        warnings.append(L(f"{steps} adımda yakınsamadı.", f"Did not converge in {steps} steps."))
    e1 = float(atoms.get_potential_energy())
    v1 = float(atoms.get_volume()) if is_periodic(atoms) else 0.0
    res = dict(initial_energy_ev=round(e0, 6), final_energy_ev=round(e1, 6), delta_e_ev=round(e1 - e0, 6),
               energy_per_atom_ev=round(e1 / len(atoms), 6), fmax_ev_a=round(max_force(atoms), 5), steps=n,
               converged=conv, n_fixed=len(fixed), opt_steps=frames)
    if start_step:
        res["resumed_from_step"] = start_step
    if is_periodic(atoms):
        res.update(volume_a3=round(v1, 4), delta_vol_pct=round((v1 - v0) / v0 * 100.0, 3) if v0 > 0 else 0.0,
                   cell_lengths_a=np.round(atoms.cell.lengths(), 5).tolist(),
                   cell_angles_deg=np.round(atoms.cell.angles(), 4).tolist(), **spacegroup_fields(atoms))
        axes = crystal_axes(atoms) if kind == "bulk" else None
        if axes is not None and not axes["own"]:
            res.update(conventional_cell=axes["cell"])            # a published lattice constant is that of this cell
    files = save_structure(atoms, d, "relaxed" if cell else "optimized")
    return dict(results=res, files=files, out_atoms=atoms, warnings=warnings)


def step_cell(ctx, atoms, p, kind, vac, d):
    return step_opt(ctx, atoms, p, kind, vac, d, cell=True)


EOS_SHAPE_FMAX = 0.005        # eV/Å; a looser limit leaves part of the shear stress in the cell, and B too high


def _relax_shape(at, fmax, relax_ions=True):
    """The cell shape (and the atoms) of the lowest energy at the volume of ``at``; without ``relax_ions`` the fractional coordinates stay. True when converged."""
    from ase.filters import FrechetCellFilter
    kept = at.constraints
    if not relax_ions:
        at.set_constraint(FixAtoms(indices=list(range(len(at)))))
    ok = run_optimizer(FrechetCellFilter(at, constant_volume=True), "BFGS", fmax, 300)[0]
    at.set_constraint(kept)
    return ok


def step_eos(ctx, atoms, p, kind, vac, d):
    from ase.eos import EquationOfState

    if not is_periodic(atoms):
        raise ValueError(L("EOS periyodik bir hücre ister.", "EOS needs a periodic cell."))
    ctx.prep(atoms)
    amp = float(p.get("strain_pct", 2.0)) / 100.0
    n = max(5, int(float(p.get("points", 9))))
    relax = str(p.get("relax_ions", True)).lower() in ("true", "1")
    fmax = float(p.get("fmax", 0.02))
    shape = str(p.get("eos_shape", "auto"))
    relax_shape = shape == "relax" or (shape == "auto" and kind == "bulk" and not is_cubic(atoms))
    base = atoms.get_cell().copy()
    axes = crystal_axes(atoms) if kind == "bulk" else None
    basis = np.eye(3) if axes is None else axes["basis"]          # a, b, c at each volume: those of the conventional cell
    vols, ens, cells = [], [], []
    n_bad = 0
    for i, s in enumerate(np.linspace(1.0 - amp, 1.0 + amp, n)):
        at = atoms.copy()
        at.set_cell(base * s, scale_atoms=True)
        ctx.prep(at)
        if relax_shape:
            n_bad += not _relax_shape(at, min(fmax, EOS_SHAPE_FMAX), relax)
        elif relax and not run_optimizer(at, "BFGS", fmax, 200)[0]:
            n_bad += 1
        vols.append(float(at.get_volume()))
        ens.append(float(at.get_potential_energy()))
        cells.append(np.round(cell_parameters(basis @ at.cell.array), 4).tolist())
        ctx.eb.keep("eos", i, at)
        log(f"[EOS {i + 1}/{n}] V = {vols[-1]:.3f} A^3 | E = {ens[-1]:.6f} eV")
    eos_type = str(p.get("eos_type", "birchmurnaghan"))
    eos = EquationOfState(vols, ens, eos=eos_type)
    try:
        v0, e0, B = eos.fit()
    except Exception:
        raise ValueError(L("Hal denklemi uyarlanamadı: enerjinin en düşük noktası büyük olasılıkla taranan hacimlerin dışında. Önce hücreyi gevşetin ya da gerinimi artırın.",
                           "The equation of state could not be fitted: the energy minimum is most likely outside the volumes computed. Relax the cell first or use a larger strain."))
    res = dict(eos_type=eos_type, v0_a3=round(float(v0), 4), e0_ev=round(float(e0), 6),
               bulk_modulus_gpa=round(float(B / units.GPa), 3), volumes=np.round(vols, 4).tolist(),
               energies=np.round(ens, 6).tolist(), cell_shape="relaxed" if relax_shape else "scaled", cells=cells, cells_of="loaded" if axes is None else "conventional")
    if relax_shape:
        res["shape_fmax_ev_a"] = min(fmax, EOS_SHAPE_FMAX)
    params = getattr(eos, "eos_parameters", None)
    if params is not None and eos_type in ("birchmurnaghan", "murnaghan", "vinet") and len(params) >= 3:
        res["b_prime"] = round(float(params[2]), 3)
    try:
        vg = np.linspace(min(vols), max(vols), 120)
        res["fit_volumes"] = np.round(vg, 4).tolist()
        res["fit_energies"] = np.round(eos.func(vg, *params), 6).tolist()
    except Exception:
        pass
    res["v0_per_atom_a3"] = round(float(v0) / len(atoms), 4)
    log(f"[EOS] V0 = {v0:.4f} A^3, B = {B / units.GPa:.2f} GPa")
    warnings = []
    if not min(vols) < v0 < max(vols):
        warnings.append(L("V0 taranan hacimlerin dışında: uyarlanan eğri dışa uzatılmış, V0 ve B güvenilmez. Önce hücreyi gevşetin.",
                          "V0 lies outside the volumes computed: the fit is extrapolated and V0 and B cannot be trusted. Relax the cell first."))
    if "b_prime" in res and not 1.5 < res["b_prime"] < 8.5:
        warnings.append(L(f"B' = {res['b_prime']:g} olağan aralığın (2–8, çoğu katıda 4 dolayı) dışında: E(V) eğrisi pürüzlü ya da gerinim aralığı uygun değil. B'ye güvenmeden önce "
                          "daha geniş aralık ve daha çok noktayla yineleyin.",
                          f"B' = {res['b_prime']:g} is outside the usual range (2–8, about 4 for most solids): the E(V) curve is rough or the strain range does not suit. Repeat "
                          "with a wider range and more points before trusting B."))
    if n_bad:
        warnings.append(L(f"{n_bad} hacimde gevşetme yakınsamadı.", f"The relaxation did not converge at {n_bad} volumes."))
    return dict(results=res, files=[], out_atoms=None, warnings=warnings)


ENGINEERING_MAX_ATOMS = 500        # a larger cell is a model of a disordered solid: its atoms are not kept for the comparison with a database


def elastic_engineering(k, g, mass_amu, volume_a3, natoms):
    """Debye temperature and approximate hardness of a polycrystal from K and G (GPa, Hill averages), mass and volume of a cell of ``natoms`` atoms.

    theta_D = (h / k_B) (3 n / (4 pi V))^(1/3) v_m with v_m = [(2 / v_t^3 + 1 / v_l^3) / 3]^(-1/3), v_l = ((K + 4 G / 3) / rho)^(1/2), v_t = (G / rho)^(1/2):
    O. L. Anderson, J. Phys. Chem. Solids 24, 909 (1963). Vickers hardness, k = G / K, GPa: 2 (k^2 G)^0.585 - 3, Chen et al., Intermetallics 19, 1275 (2011);
    0.92 k^1.137 G^0.708, Tian et al., Int. J. Refract. Met. Hard Mater. 33, 93 (2012). The first is negative for a soft crystal: no value then, the
    number of the formula stays in ``hardness_chen_formula``. None where K or G is not positive."""
    if not (k and g and k > 0 and g > 0 and mass_amu > 0 and volume_a3 > 0):
        return None
    rho = mass_amu * units._amu / (volume_a3 * 1e-30)                       # kg/m3
    vl, vt = math.sqrt((k + 4.0 * g / 3.0) * 1e9 / rho), math.sqrt(g * 1e9 / rho)
    vm = ((2.0 / vt ** 3 + 1.0 / vl ** 3) / 3.0) ** (-1.0 / 3.0)
    theta = units._hplanck / units._k * (3.0 * natoms / (4.0 * math.pi * volume_a3 * 1e-30)) ** (1.0 / 3.0) * vm
    q = g / k
    chen, tian = 2.0 * (q * q * g) ** 0.585 - 3.0, 0.92 * q ** 1.137 * g ** 0.708
    return dict(density_g_cm3=round(rho / 1000.0, 4), v_long_m_s=round(vl, 1), v_trans_m_s=round(vt, 1), v_mean_m_s=round(vm, 1), debye_k=round(theta, 1),
                hardness_chen_gpa=round(chen, 2) if chen > 0 else None, hardness_chen_formula=round(chen, 2), hardness_tian_gpa=round(tian, 2))


def step_elastic(ctx, atoms, p, kind, vac, d):
    if not is_periodic(atoms):
        raise ValueError(L("Elastik sabitler periyodik bir hücre ister.", "Elastic constants need a periodic cell."))
    ctx.prep(atoms)
    two_d = kind == "slab"
    ax = vac if vac is not None else 2
    dmax = float(p.get("strain_pct", 1.0)) / 100.0
    npts = int(str(p.get("points", "4")))
    strains = {2: [-dmax, dmax], 4: [-dmax, -dmax / 2, dmax / 2, dmax], 6: list(np.linspace(-dmax, dmax, 7)[[0, 1, 2, 4, 5, 6]])}[npts]
    relax = str(p.get("relax_ions", True)).lower() in ("true", "1")
    fmax = float(p.get("fmax", 0.01))
    comps = [j for j in range(6) if not (two_d and ax in VOIGT_PAIRS[j])]
    fixed = fixed_indices(atoms)
    cell0 = atoms.cell.array.copy()
    C = np.zeros((6, 6))
    n_bad, s0 = 0, []
    total = len(comps) * len(strains)
    k = 0
    for j in comps:
        stresses = []
        for e in strains:
            eps = np.zeros((3, 3))
            a, b = VOIGT_PAIRS[j]
            if a == b:
                eps[a, a] = e
            else:
                eps[a, b] = eps[b, a] = e / 2.0
            at = atoms.copy()
            at.set_cell(cell0 @ (np.eye(3) + eps), scale_atoms=True)
            if fixed:
                at.set_constraint(FixAtoms(indices=fixed))
            ctx.prep(at)
            if relax and not run_optimizer(at, "BFGS", fmax, 300)[0]:
                n_bad += 1
            stresses.append(at.get_stress(voigt=True))
            ctx.eb.keep("elastic", (j, float(e)), at)
            k += 1
            log(f"[ELASTIC {k}/{total}] strain component {j + 1}, e = {e:+.4f}")
        stresses = np.array(stresses)
        for i in range(6):
            C[i, j], c0 = np.polyfit(strains, stresses[:, i], 1)
            s0.append(abs(float(c0)))
    res = {}
    warnings = []
    if n_bad:
        warnings.append(L(f"{n_bad} gerinimde atom gevşetmesi yakınsamadı; Cij etkilenebilir.", f"The ionic relaxation did not converge at {n_bad} strains; Cij may be affected."))
    if not two_d and max(s0) / units.GPa > 0.5:
        warnings.append(L(f"Başlangıç hücresinde {max(s0) / units.GPa:.1f} GPa gerilme var: Cij gerilmesiz yapının değildir. Önce hücreyi gevşetin.",
                          f"The starting cell carries a stress of {max(s0) / units.GPa:.1f} GPa: Cij is not that of the stress-free structure. Relax the cell first."))
    if two_d:
        h = axis_heights(cell0)[ax]
        idx = [j for j in range(6) if ax not in VOIGT_PAIRS[j]]  # e.g. xx, yy, xy
        C2 = C[np.ix_(idx, idx)] * h * EV_A2_TO_J_M2
        C2 = 0.5 * (C2 + C2.T)
        c11, c22, c12, c66 = C2[0, 0], C2[1, 1], C2[0, 1], C2[2, 2]
        stable = bool(c11 > 0 and c66 > 0 and c11 * c22 > c12 ** 2)
        res.update(dimension="2D", c2d_n_m=np.round(C2, 3).tolist(), labels=["xx", "yy", "xy"],
                   c11_n_m=round(c11, 3), c22_n_m=round(c22, 3), c12_n_m=round(c12, 3), c66_n_m=round(c66, 3),
                   young_x_n_m=round((c11 * c22 - c12 ** 2) / c22, 3) if c22 else None,
                   young_y_n_m=round((c11 * c22 - c12 ** 2) / c11, 3) if c11 else None,
                   poisson_xy=round(c12 / c22, 4) if c22 else None, born_stable=stable)
        log(f"[ELASTIC] 2D: C11={c11:.2f} C22={c22:.2f} C12={c12:.2f} C66={c66:.2f} N/m, stable={stable}")
    else:
        Cg = Cc = 0.5 * (C + C.T) / units.GPa
        axes = crystal_axes(atoms)
        res.update(axes_fields(axes))
        if axes is None:
            warnings.append(L("Kristalin simetrisi bulunamadı (spglib yok ya da sonuç vermedi): Cij yüklenen hücrenin x, y, z eksenlerinde yazıldı. İlkel ya da döndürülmüş bir hücrede "
                              "C11, C12, C44 yayımlanmış değerlerle karşılaştırılamaz; K, G, E ve ν eksenlere bağlı değildir.",
                              "The symmetry of the crystal could not be found (spglib is missing or gave no result): Cij is written along the x, y, z axes of the loaded cell. For a primitive or "
                              "rotated cell C11, C12, C44 cannot be compared with published values; K, G, E and ν do not depend on the axes."))
        else:
            Cg = rotate_stiffness(Cc, axes["rotation"])
        res["c_cell_gpa"] = np.round(Cc, 2).tolist()
        eig = np.linalg.eigvalsh(Cg)
        Kv = (Cg[0, 0] + Cg[1, 1] + Cg[2, 2] + 2 * (Cg[0, 1] + Cg[0, 2] + Cg[1, 2])) / 9.0
        Gv = (Cg[0, 0] + Cg[1, 1] + Cg[2, 2] - (Cg[0, 1] + Cg[0, 2] + Cg[1, 2]) + 3 * (Cg[3, 3] + Cg[4, 4] + Cg[5, 5])) / 15.0
        res.update(dimension="3D", c_gpa=np.round(Cg, 2).tolist(), eigenvalues_gpa=np.round(eig, 3).tolist(),
                   born_stable=bool(eig.min() > 0), k_voigt_gpa=round(Kv, 2), g_voigt_gpa=round(Gv, 2))
        try:
            S = np.linalg.inv(Cg)
            Kr = 1.0 / (S[0, 0] + S[1, 1] + S[2, 2] + 2 * (S[0, 1] + S[0, 2] + S[1, 2]))
            Gr = 15.0 / (4 * (S[0, 0] + S[1, 1] + S[2, 2]) - 4 * (S[0, 1] + S[0, 2] + S[1, 2]) + 3 * (S[3, 3] + S[4, 4] + S[5, 5]))
            Kh, Gh = (Kv + Kr) / 2, (Gv + Gr) / 2
            E = 9 * Kh * Gh / (3 * Kh + Gh)
            nu = (3 * Kh - 2 * Gh) / (2 * (3 * Kh + Gh))
            res.update(k_reuss_gpa=round(Kr, 2), g_reuss_gpa=round(Gr, 2), k_hill_gpa=round(Kh, 2), g_hill_gpa=round(Gh, 2),
                       young_gpa=round(E, 2), poisson=round(nu, 4), pugh_ratio=round(Kh / Gh, 3) if Gh else None)
        except np.linalg.LinAlgError:
            warnings.append(L("Cij matrisi tekil; Reuss/Hill değerleri hesaplanamadı.", "Cij is singular; Reuss/Hill values not computed."))
        # Debye temperature, hardness: only for a crystal that withstands every small strain
        if res["born_stable"] and "k_hill_gpa" in res:
            eng = elastic_engineering(Kh, Gh, float(atoms.get_masses().sum()), float(atoms.get_volume()), len(atoms))
            if eng:
                res["engineering"] = eng
        if len(atoms) <= ENGINEERING_MAX_ATOMS:                     # the crystal itself, so that a database entry can be compared with it and not only with its formula
            res["structure"] = dict(symbols=atoms.get_chemical_symbols(), cell=np.round(atoms.cell.array, 6).tolist(), scaled=np.round(atoms.get_scaled_positions(), 6).tolist())
        if not res["born_stable"]:
            warnings.append(L("Born kararlılık ölçütü sağlanmıyor (negatif özdeğer).", "Born stability criterion not met (negative eigenvalue)."))
        log(f"[ELASTIC] K_H={res.get('k_hill_gpa')} GPa, G_H={res.get('g_hill_gpa')} GPa, stable={res['born_stable']}")
    return dict(results=res, files=[], out_atoms=None, warnings=warnings)


def _vib_indices(ctx, atoms, p, kind):
    mode = str(p.get("indices", "auto"))
    n = len(atoms)
    if mode == "list":
        idx = parse_index_list(p.get("index_list", ""), n)
        if not idx:
            raise ValueError(L("Atom listesi boş.", "Atom list is empty."))
        return idx
    if mode == "all":
        return list(range(n))
    fixed = set(fixed_indices(atoms))
    if mode == "adsorbate" or (mode == "auto" and ctx.ads_indices):
        if not ctx.ads_indices:
            raise ValueError(L("Adsorbat atomları bilinmiyor; önce adsorpsiyon adımı gerekir.", "Adsorbate atoms unknown; needs an adsorption step first."))
        return [i for i in ctx.ads_indices if i < n]
    if mode in ("unfixed", "auto"):
        free = [i for i in range(n) if i not in fixed]
        return free or list(range(n))
    return list(range(n))


def _freq_check(ctx, atoms, d, name="ts_vib"):
    from ase.vibrations import Vibrations

    at = atoms.copy()
    ctx.prep(at)
    fixed = set(fixed_indices(at))
    idx = [i for i in range(len(at)) if i not in fixed]
    with tempfile.TemporaryDirectory() as tmp:
        vib = Vibrations(at, indices=idx, name=str(Path(tmp) / name), delta=0.01)
        vib.run()
        f = vib.get_frequencies()
        vib.clean()
    imag = [round(-float(x.imag), 2) for x in f if abs(x.imag) > 1e-6 and abs(x.imag) > 20.0]
    return {"n_imag": len(imag), "imag_cm1": imag}


def rigid_modes(atoms, idx, kind):
    """How many of the 3n modes are rigid motions (frequency zero apart from noise): 6 for a free molecule, 5 for a linear
    one, 3 for an atom or a crystal whose atoms all move, 0 when some atoms are held."""
    if len(idx) != len(atoms) or fixed_indices(atoms):
        return 0
    if kind != "molecule" or len(atoms) == 1:
        return 3
    x = atoms.positions - atoms.positions.mean(0)
    sv = np.linalg.svd(x, compute_uv=False)
    return 5 if sv[1] < 1e-2 * sv[0] else 6


def step_freq(ctx, atoms, p, kind, vac, d):
    from ase.thermochemistry import HarmonicThermo
    from ase.vibrations import Vibrations

    ctx.prep(atoms)
    idx = _vib_indices(ctx, atoms, p, kind)
    log(f"[FREQ] {len(idx)} atoms, {6 * len(idx) if str(p.get('nfree', '2')) == '2' else 12 * len(idx)} displacements")
    with tempfile.TemporaryDirectory() as tmp:
        vib = Vibrations(atoms, indices=idx, name=str(Path(tmp) / "vib"), delta=float(p.get("delta", 0.01)),
                         nfree=int(str(p.get("nfree", "2"))))
        vib.run()
        fr = vib.get_frequencies()
        vib.clean()
    freqs = [(-float(x.imag) if abs(x.imag) > 1e-8 else float(x.real)) for x in fr]
    # rigid translations and rotations come out as small real or imaginary numbers: they are no vibrations
    n_rigid = rigid_modes(atoms, idx, kind)
    rigid = set(int(i) for i in np.argsort(np.abs(freqs))[:n_rigid])
    vib_f = [f for i, f in enumerate(freqs) if i not in rigid]
    imag = [round(f, 2) for f in vib_f if f < -1e-6]
    real_e = sorted(f * units.invcm for f in vib_f if f > 0)
    zpe = 0.5 * float(sum(real_e))
    T = float(p.get("temperature_k", 298.15))
    res = dict(frequencies_cm1=np.round(freqs, 2).tolist(), n_imag=len(imag), imag_cm1=imag, n_rigid=n_rigid,
               rigid_cm1=[round(freqs[i], 2) for i in sorted(rigid)], zpe_ev=round(zpe, 5), indices=[i + 1 for i in idx], temperature_k=T)
    warnings = []
    big = [freqs[i] for i in rigid if abs(freqs[i]) > 50.0]
    if big:
        warnings.append(L(f"Katı cisim (öteleme/dönme) modlarında {max(map(abs, big)):.0f} cm⁻¹ kalıntı var: yapı yeterince gevşememiş. Daha küçük fmax ile gevşetip yineleyin.",
                          f"The rigid (translation/rotation) modes keep up to {max(map(abs, big)):.0f} cm⁻¹: the structure is not relaxed well enough. Relax with a smaller fmax and repeat."))
    real_e = [e for e in real_e if e > 1e-3]
    if real_e:
        th = HarmonicThermo(vib_energies=real_e, potentialenergy=0.0)
        res.update(u_vib_ev=round(float(th.get_internal_energy(T, verbose=False)), 5),
                   s_vib_ev_k=float(f"{th.get_entropy(T, verbose=False):.6e}"),
                   f_vib_ev=round(float(th.get_helmholtz_energy(T, verbose=False)), 5))
    if imag:
        warnings.append(L(f"{len(imag)} sanal frekans var.", f"{len(imag)} imaginary frequencies."))
    log(f"[FREQ] ZPE = {zpe:.4f} eV, imaginary modes = {len(imag)}")
    return dict(results=res, files=[], out_atoms=None, warnings=warnings)


def step_ir(ctx, atoms, p, kind, vac, d):
    from ase.vibrations import Infrared

    ctx.prep(atoms)
    idx = _vib_indices(ctx, atoms, p, kind)
    with tempfile.TemporaryDirectory() as tmp:
        ir = Infrared(atoms, indices=idx, name=str(Path(tmp) / "ir"), delta=float(p.get("delta", 0.01)))
        ir.run()
        fr = ir.get_frequencies()
        inten = np.asarray(ir.intensities, dtype=float)
        ir.clean()
    freqs = np.array([(-float(x.imag) if abs(x.imag) > 1e-8 else float(x.real)) for x in fr])
    w = float(p.get("width_cm1", 10.0))
    grid = np.linspace(0, 4000, 2001)
    spec = np.zeros_like(grid)
    for f, a in zip(freqs, inten):
        if f > 0:
            spec += a * (w / 2) ** 2 / ((grid - f) ** 2 + (w / 2) ** 2)
    res = dict(frequencies_cm1=np.round(freqs, 2).tolist(), intensities=np.round(inten, 5).tolist(),
               spectrum_x=grid.round(1).tolist(), spectrum_y=np.round(spec, 6).tolist(), width_cm1=w,
               intensity_unit="(D/Å)²/amu")
    return dict(results=res, files=[], out_atoms=None, warnings=[])


def _thermal_from_modes(omegas_ev, temps):
    """Harmonic thermodynamics per cell from mode energies on a q-mesh."""
    kB = units.kB
    w = np.asarray(omegas_ev, dtype=float)
    nq = w.shape[0]
    w = w[w > 1e-5]
    zpe = 0.5 * w.sum() / nq
    F, S, Cv = [], [], []
    for T in temps:
        if T < 1e-6:
            F.append(zpe)
            S.append(0.0)
            Cv.append(0.0)
            continue
        x = w / (kB * T)
        x = np.minimum(x, 500.0)
        ex = np.exp(x)
        F.append(zpe + kB * T * np.log(1.0 - np.exp(-x)).sum() / nq)
        S.append(kB * ((x / (ex - 1.0)) - np.log(1.0 - np.exp(-x))).sum() / nq)
        Cv.append(kB * (x ** 2 * ex / (ex - 1.0) ** 2).sum() / nq)
    return zpe, np.array(F), np.array(S), np.array(Cv)


class _PhononBands:
    """Frequencies at any q from the forces of ase.phonons.Phonons (after run()).

    A force constant reaches an atom and all its images in the neighbouring supercells at once. Between the q points that fit the
    supercell the result depends on which image it is given to: the nearest one, shared equally when several are equally near (Parlinski
    1997; phonopy does the same). ASE's plain sum takes one fixed image and showed imaginary modes in anatase that are not there."""

    def __init__(self, ph, atoms, supercell):
        n, nc = len(atoms), int(np.prod(supercell))
        c = ph.read(symmetrize=0, acoustic=False) or ph.get_force_constants()           # a, v, N, b, w
        c = np.array(c).reshape((n, 3) + tuple(supercell) + (n, 3))
        back = [(-np.arange(s)) % s for s in supercell]
        for _ in range(5):                                             # C(a, b, N) = C(b, a, -N) and no force on a rigid shift
            m = c[:, :, back[0]][:, :, :, back[1]][:, :, :, :, back[2]]
            c = 0.5 * (c + m.transpose(5, 6, 2, 3, 4, 0, 1))
            for a in range(n):
                c[a, :, 0, 0, 0, a] -= c[a].sum(axis=(1, 2, 3, 4))
        w = atoms.get_masses() ** -0.5
        self.d = c.reshape(n, 3, nc, n, 3) * w[:, None, None, None, None] * w[None, None, None, :, None]
        cells = np.stack(np.meshgrid(*[np.arange(s) for s in supercell], indexing="ij"), -1).reshape(-1, 3)
        pbc = np.asarray(atoms.pbc, bool)
        r = [np.arange(-2, 3) if b else np.arange(1) for b in pbc]
        shifts = np.stack(np.meshgrid(*r, indexing="ij"), -1).reshape(-1, 3) * np.asarray(supercell)
        f = atoms.get_scaled_positions(wrap=False)
        vec, own, wt = [], [], []
        for a in range(n):
            v = (f[None] + cells[:, None] - f[a]).reshape(-1, 3)       # N, b
            lv = np.linalg.norm((v[:, None] + shifts[None]) @ atoms.cell.array, axis=2)
            i, s = np.nonzero(lv < lv.min(1)[:, None] + 1e-3)
            k = np.bincount(i, minlength=len(v))
            vec.append(v[i] + shifts[s])
            own.append(a * nc * n + i)
            wt.append(1.0 / k[i])
        self.vec, self.wt = np.concatenate(vec), np.concatenate(wt)
        self.start = np.searchsorted(np.concatenate(own), np.arange(n * nc * n))
        self.shape = (n, nc, n)

        self.exact_q = cells / np.asarray(supercell, float)            # q points that fit the supercell: exact, nothing is interpolated

    def omega(self, q) -> np.ndarray:
        """(nq, 3n) frequencies in eV; an imaginary one is negative."""
        q = np.atleast_2d(q)
        n = self.shape[0]
        out = np.empty((len(q), 3 * n))
        step = max(1, int(4e6 / len(self.vec)))
        for i in range(0, len(q), step):
            ph = np.exp(2j * np.pi * (q[i:i + step] @ self.vec.T)) * self.wt
            ph = np.add.reduceat(ph, self.start, axis=1).reshape((-1,) + self.shape)
            m = np.einsum("avNbw,qaNb->qavbw", self.d, ph, optimize=True).reshape(-1, 3 * n, 3 * n)
            e = np.linalg.eigvalsh(0.5 * (m + m.conj().transpose(0, 2, 1)))
            out[i:i + step] = np.sign(e) * np.sqrt(np.abs(e))
        return out * units._hbar * 1e10 / math.sqrt(units._e * units._amu)


def _phonon_supercell(atoms, p, ax=None):
    """The supercell of the settings; "auto": every side at least ``min_length_a`` (``ax``: the vacuum axis of a slab, never repeated)."""
    sc = parse_supercell(p.get("supercell", "auto"))
    if sc == "auto":
        lmin = float(p.get("min_length_a", 10.0))
        h = axis_heights(atoms.cell.array)
        sc = tuple(1 if i == ax else max(1, int(math.ceil(lmin / h[i] - 1e-6))) for i in range(3))
    return sc


def _phonon_run(ctx, at, sc, delta):
    """The displaced calculations of one structure -> its _PhononBands."""
    from ase.phonons import Phonons

    work = Path(tempfile.mkdtemp(prefix="mlip_phon_"))
    try:
        ph = Phonons(at, ctx.calc, supercell=sc, name=str(work / "phonon"), delta=delta, use_mean_minimum_images=False)
    except TypeError:  # older ASE
        ph = Phonons(at, ctx.calc, supercell=sc, name=str(work / "phonon"), delta=delta)
    try:
        ph.run()
        return _PhononBands(ph, at, sc)
    finally:
        try:
            ph.clean()
        except Exception:
            pass
        shutil.rmtree(work, ignore_errors=True)


def is_polar(atoms):
    """More than one element and not an alloy: Born charges, so an LO-TO splitting, are to be expected."""
    syms = set(atoms.get_chemical_symbols())
    return len(syms) > 1 and not syms <= METALS


def polar_note(sid):
    """The missing LO-TO splitting, said where it matters: phonons, thermal expansion, thermal conductivity."""
    head = L("Polar kristallerde LO–TO yarılması yoktur: MLIP uzun erimli dipol etkileşimini (Born yükleri) vermez; ", "No LO-TO splitting in polar crystals: the MLIP gives no long-range dipole interaction (Born charges); ")
    return head + {"phon": L("Γ yakınındaki optik dallar DFT ile kıyaslanmalı.", "compare the optical branches near Γ with DFT."),
                   "qha": L("serbest enerjiye ve α'ya etkisi genellikle küçüktür, ama bu hesapta yoktur.", "its effect on the free energy and on α is usually small, but it is not in this calculation."),
                   "bte": L("boyuna optik dal olması gerekenden alçakta kalır, bu da akustik dalların saçılmasını ve κ'yı değiştirir. DFT'den Born yükleri varsa BORN dosyasını verin.",
                            "the longitudinal optical branch lies too low, which changes the scattering of the acoustic branches and κ. If you have Born charges from DFT, give the BORN file.")}[sid]


def _band_cell(at, pbc):
    """The lattice whose Brillouin zone the labels of the path belong to, and how many primitive cells the loaded one holds (bands folded when more than one)."""
    out = {}
    try:
        out["band_lattice"] = at.cell.get_bravais_lattice(pbc=pbc).longname
        if all(pbc):
            import spglib
            n = len(spglib.find_primitive((at.cell.array, at.get_scaled_positions(), at.get_atomic_numbers()), symprec=SYMPREC)[2])
            out["cells_per_primitive"] = int(round(len(at) / n))
    except Exception:
        pass
    return out


def step_phon(ctx, atoms, p, kind, vac, d):
    from ase.dft.kpoints import monkhorst_pack

    if not is_periodic(atoms):
        raise ValueError(L("Fonon hesabı periyodik bir hücre ister.", "Phonons need a periodic cell."))
    ax = vac if (kind == "slab" and vac is not None) else None
    sc = _phonon_supercell(atoms, p, ax)
    log(f"[PHONON] supercell {sc[0]}x{sc[1]}x{sc[2]} ({len(atoms) * sc[0] * sc[1] * sc[2]} atoms), "
        f"{6 * len(atoms)} displaced calculations")
    at = atoms.copy()
    ctx.prep(at)
    bands = _phonon_run(ctx, at, sc, float(p.get("delta", 0.01)))
    pbc = [i != ax for i in range(3)]
    path = at.cell.bandpath(npoints=int(float(p.get("npoints", 200))), pbc=pbc)
    en = bands.omega(path.kpts)  # (nk, nbranch), eV
    x, X, labels = path.get_linear_kpoint_axis()
    m = int(float(p.get("dos_mesh", 20)))
    mesh = tuple(1 if i == ax else m for i in range(3))
    q = monkhorst_pack(mesh)
    omega = bands.omega(q)  # (nq, nbranch) eV
    exact_thz = float(bands.omega(bands.exact_q).min() * EV_TO_THZ)
    fmin, fmax_ = float(omega.min()), float(omega.max())
    hist_e = np.linspace(min(0.0, fmin), fmax_ * 1.05 + 1e-4, 400)
    sigma = max(1e-4, (fmax_ - min(0.0, fmin)) / 200.0)
    dos = np.exp(-((hist_e[:, None] - omega.ravel()[None, :]) ** 2) / (2 * sigma ** 2)).sum(axis=1)
    dos /= (dos.sum() * (hist_e[1] - hist_e[0])) / (3 * len(at))
    tmax = float(p.get("t_max", 1000.0))
    tstep = float(p.get("t_step", 10.0))
    temps = np.arange(0.0, tmax + 1e-9, tstep)
    zpe, F, S, Cv = _thermal_from_modes(omega, temps)
    min_thz = float(min(en.min(), omega.min()) * EV_TO_THZ)       # the path and the whole mesh
    unstable = min_thz < -0.3
    undecided = unstable and exact_thz > -0.3                     # imaginary only where the result is interpolated
    res = dict(supercell=list(sc), band_x=np.round(x, 5).tolist(), band_special_x=np.round(X, 5).tolist(),
               band_labels=list(labels), band_thz=np.round(en * EV_TO_THZ, 4).tolist(),
               dos_thz=np.round(hist_e * EV_TO_THZ, 4).tolist(), dos=np.round(dos, 5).tolist(),
               min_freq_thz=round(min_thz, 4), min_freq_exact_q_thz=round(exact_thz, 4), dynamically_stable=None if undecided else not unstable,
               zpe_ev_per_cell=round(float(zpe), 5), temperatures_k=temps.round(2).tolist(),
               free_energy_ev=np.round(F, 6).tolist(), entropy_ev_k=[float(f"{v:.6e}") for v in S],
               cv_ev_k=[float(f"{v:.6e}") for v in Cv], natoms_cell=len(at), **_band_cell(at, pbc))
    for T0 in (300.0,):
        if temps[-1] >= T0:
            k = int(np.argmin(abs(temps - T0)))
            res.update(f_300k_ev=round(float(F[k]), 5), s_300k_ev_k=float(f"{S[k]:.6e}"), cv_300k_ev_k=float(f"{Cv[k]:.6e}"))
    warnings = []
    if undecided:
        warnings.append(L(f"Sanal mod ({min_thz:.2f} THz) yalnız ara değerlenen q noktalarında var; süper hücreye tam uyan noktalarda en düşük frekans {exact_thz:.2f} THz. "
                          "Bu genellikle süper hücrenin küçüklüğündendir, kararsızlık kanıtı değildir: her yönde bir büyük süper hücreyle yineleyin. Serbest enerji ve ısı sığası da o hesaptan alınmalı.",
                          f"The imaginary mode ({min_thz:.2f} THz) appears only at interpolated q points; at the points that fit the supercell the lowest frequency is {exact_thz:.2f} THz. "
                          "This usually comes from a small supercell and is no proof of instability: repeat with a supercell one step larger in every direction, and take the free energy and heat capacity from that run."))
    elif unstable:
        warnings.append(L(f"Sanal fonon modu var (en düşük {min_thz:.2f} THz): yapı dinamik olarak kararsız olabilir.",
                          f"Imaginary phonon modes (lowest {min_thz:.2f} THz): the structure may be dynamically unstable."))
        warnings.append(L("Sanal modlar serbest enerji, entropi ve ısı sığasına katılmadı; bu değerler kararsız yapıda anlamlı değildir.",
                          "The imaginary modes were left out of the free energy, entropy and heat capacity; these have no meaning for an unstable structure."))
    if is_polar(at):
        warnings.append(polar_note("phon"))
    log(f"[PHONON] lowest frequency {min_thz:.3f} THz, ZPE {zpe:.4f} eV/cell")
    return dict(results=res, files=[], out_atoms=None, warnings=warnings)


class _FitF:
    """Birch-Murnaghan (third order) fit of F(V): a cubic in x = (V/V1)^(-2/3), so a plain linear least-squares problem."""

    def __init__(self, V, F):
        self.v1 = float(np.mean(V))
        A = np.vander((np.asarray(V) / self.v1) ** (-2.0 / 3.0), 4, increasing=True)
        f0 = float(np.mean(F))
        self.c = np.linalg.lstsq(A, np.asarray(F) - f0, rcond=None)[0]
        self.rms = float(np.sqrt(np.mean((A @ self.c - (np.asarray(F) - f0)) ** 2)))
        self.c[0] += f0

    def __call__(self, v, k=0):
        """F and its first or second derivative with respect to V."""
        c, u = self.c, np.asarray(v, float) / self.v1
        x = u ** (-2.0 / 3.0)
        if k == 0:
            return c[0] + x * (c[1] + x * (c[2] + x * c[3]))
        g1 = c[1] + x * (2 * c[2] + 3 * x * c[3])
        dx = -2.0 / 3.0 * x / u
        if k == 1:
            return g1 * dx / self.v1
        return ((2 * c[2] + 6 * x * c[3]) * dx ** 2 + g1 * 10.0 / 9.0 * x / u ** 2) / self.v1 ** 2

    def volume(self, pressure, lo, hi):
        """The volume where -dF/dV = pressure with a positive bulk modulus, between lo and hi; None when there is none."""
        v = np.linspace(lo, hi, 400)
        g = self(v, 1) + pressure
        k = np.nonzero((g[:-1] < 0) & (g[1:] >= 0))[0]
        if not len(k):
            return None
        a, b = v[k[0]], v[k[0] + 1]
        for _ in range(60):
            m = 0.5 * (a + b)
            a, b = (m, b) if self(m, 1) + pressure < 0 else (a, m)
        return 0.5 * (a + b)


def qha_solve(volumes, e_static, temps, F_vib, S_vib, Cv, pressure=0.0, span=0.02):
    """Quasi-harmonic approximation: at each temperature the volume that minimises E(V) + F_vib(V, T) + pV.

    F_vib, S_vib, Cv: arrays (n_volumes, n_temperatures) per cell. Energies in eV, volumes in Å³, ``pressure`` in eV/Å³. The equilibrium
    volume may lie at most ``span`` (relative) outside the volumes computed; the results end at the first temperature where it does not.
    alpha = (1/V) dV/dT, B_T = V d²F/dV², C_p = C_V + alpha² B_T V T, gamma = alpha B_T V / C_V."""
    V, E, T = np.asarray(volumes, float), np.asarray(e_static, float), np.asarray(temps, float)
    lo, hi = V.min() * (1 - span), V.max() * (1 + span)
    rows, rms = [], 0.0
    for j in range(len(T)):
        fit = _FitF(V, E + F_vib[:, j])
        v = fit.volume(pressure, lo, hi)
        if v is None:
            break
        u = (V - v) / v
        s_v = np.polyval(np.polyfit(u, S_vib[:, j], 2), 0.0)
        c_v = np.polyval(np.polyfit(u, Cv[:, j], 2), 0.0)
        rows.append((v, float(fit(v)) + pressure * v, v * float(fit(v, 2)), s_v, c_v))
        rms = max(rms, fit.rms)
    n = len(rows)
    if n < 3:
        return None
    v, g, b, s, c = np.array(rows).T
    t = T[:n]
    alpha = np.gradient(v, t) / v
    if t[0] < 1e-6:
        alpha[0] = 0.0
    c = np.maximum(c, 0.0)
    cp = c + alpha ** 2 * b * v * t
    with np.errstate(divide="ignore", invalid="ignore"):
        gam = np.where(c > 1e-3 * c.max(), alpha * b * v / c, np.nan)
        bs = np.where(c > 1e-3 * c.max(), b * cp / c, b)
    return dict(t=t, v=v, g=g, b=b, s=s, cv=c, cp=cp, alpha=alpha, gamma=gam, bs=bs, rms=rms)


def step_qha(ctx, atoms, p, kind, vac, d):
    """Thermal expansion: phonons at several volumes, quasi-harmonic approximation."""
    from ase.dft.kpoints import monkhorst_pack

    if not is_periodic(atoms):
        raise ValueError(L("Isıl genleşme periyodik bir hücre ister.", "Thermal expansion needs a periodic cell."))
    base = atoms.copy()
    base.set_constraint()
    n0, warnings = len(base), []
    nv = max(5, int(float(p.get("points", 7))))
    lo, hi = float(p.get("vol_min_pct", -3.0)) / 100.0, float(p.get("vol_max_pct", 6.0)) / 100.0
    if hi - lo < 0.01:
        raise ValueError(L("Hacim aralığı çok dar: en büyük ve en küçük hacim arasında en az %1 olmalı.", "The volume range is too narrow: at least 1 % between the smallest and the largest volume."))
    fmax = float(p.get("fmax", 0.005))
    shape = str(p.get("qha_shape", "auto"))
    relax_shape = shape == "relax" or (shape == "auto" and not is_cubic(base))
    axes = crystal_axes(base)
    basis = np.eye(3) if axes is None else axes["basis"]
    sc = _phonon_supercell(base, p)
    delta = float(p.get("delta", 0.01))
    m = int(float(p.get("dos_mesh", 20)))
    q = monkhorst_pack((m, m, m))
    tmax, tstep = float(p.get("t_max", 1000.0)), float(p.get("t_step", 10.0))
    temps = np.arange(0.0, tmax + 1e-9, tstep)
    P = float(p.get("pressure_gpa", 0.0)) * units.GPa
    natsc = n0 * int(np.prod(sc))
    log(f"[QHA] {nv} volumes ({100 * lo:+g} ... {100 * hi:+g} %), supercell {sc[0]}x{sc[1]}x{sc[2]} ({natsc} atoms), {nv * 6 * n0} displaced calculations")
    if natsc > 1 and min(axis_heights(base.cell.array) * np.array(sc)) < 7.0:
        warnings.append(L("Süper hücrenin bir kenarı 7 Å'den kısa: kuvvet sabitleri kesiliyor, sonuç süper hücreyle değişir. Daha büyük süper hücreyle yineleyin.",
                          "One side of the supercell is shorter than 7 Å: the force constants are cut off and the result changes with the supercell. Repeat with a larger one."))
    pts, structs, n_bad = [], [], 0
    t_all = time.time()
    for i, x in enumerate(np.linspace(lo, hi, nv)):
        at = base.copy()
        at.set_cell(base.cell.array * (1 + x) ** (1 / 3), scale_atoms=True)
        ctx.prep(at)
        ok = True
        if relax_shape:
            ok = _relax_shape(at, fmax)
        elif n0 > 1 and max_force(at) > 1e-4:
            ok = run_optimizer(at, "BFGS", fmax, 300)[0]
        n_bad += not ok
        e = float(at.get_potential_energy())
        bands = _phonon_run(ctx, at, sc, delta)
        w = bands.omega(q)
        zpe, F, S, Cv = _thermal_from_modes(w, temps)
        pts.append(dict(volume=float(at.get_volume()), energy=e, F=F, S=S, Cv=Cv, zpe=float(zpe), min_mesh=float(w.min() * EV_TO_THZ),
                        min_exact=float(bands.omega(bands.exact_q).min() * EV_TO_THZ), cell=at.cell.cellpar().tolist(),
                        conv=cell_parameters(basis @ at.cell.array).tolist()))
        structs.append(at.copy())
        left = (time.time() - t_all) / (i + 1) * (nv - i - 1)
        log(f"[QHA {i + 1}/{nv}] V = {pts[-1]['volume']:.3f} A^3 | E = {e:.6f} eV | lowest frequency {pts[-1]['min_mesh']:.3f} THz | about {left / 60:.1f} min left")
    bad = [k for k, x in enumerate(pts) if x["min_mesh"] < -0.3]
    use = [k for k in range(nv) if k not in bad]
    if bad:
        exact = [k for k in bad if pts[k]["min_exact"] < -0.3]
        vs = ", ".join(f"{pts[k]['volume']:.2f}" for k in bad)
        why = (L("süper hücreye tam uyan q noktalarında da sanal: bu hacimlerde yapı dinamik olarak kararsız", "imaginary also at the q points that fit the supercell: the structure is dynamically unstable at these volumes") if exact else
               L("yalnız ara değerlenen q noktalarında sanal: süper hücre büyük olasılıkla küçük", "imaginary only at interpolated q points: the supercell is probably too small"))
        if len(use) < 5:
            raise ValueError(L(f"{nv} hacmin {len(bad)} tanesinde sanal fonon var ({why}); geriye {len(use)} hacim kaldı, en az 5 gerekir. Yarı harmonik yaklaşım sanal modla anlamlı bir serbest enerji vermez. "
                               "Süper hücreyi büyütün, hacim aralığını daraltın ya da yapının bu sıcaklıkta kararlı faz olduğunu denetleyin.",
                               f"{len(bad)} of the {nv} volumes have imaginary phonons ({why}); {len(use)} volumes are left and at least 5 are needed. With an imaginary mode the quasi-harmonic free energy has no meaning. "
                               "Use a larger supercell, a narrower volume range, or check that the structure is the stable phase."))
        warnings.append(L(f"{len(bad)} hacimde sanal fonon var ve bu hacimler uyarlamaya katılmadı (V = {vs} Å³): {why}.",
                          f"{len(bad)} volumes have imaginary phonons and were left out of the fit (V = {vs} Å³): {why}."))
    V = np.array([pts[k]["volume"] for k in use])
    E = np.array([pts[k]["energy"] for k in use])
    Fm, Sm, Cm = (np.array([pts[k][x] for k in use]) for x in ("F", "S", "Cv"))
    sol = qha_solve(V, E, temps, Fm, Sm, Cm, P)
    if sol is None:
        raise ValueError(L("Serbest enerjinin en düşük noktası taranan hacimlerin dışında: hücre bu basınçta gevşetilmemiş ya da hacim aralığı uygun değil.",
                           "The minimum of the free energy lies outside the volumes computed: the cell is not relaxed at this pressure or the volume range does not suit."))
    static = _FitF(V, E)
    v_st = static.volume(P, V.min() * 0.98, V.max() * 1.02)
    T = sol["t"]
    out_of = np.nonzero(sol["v"] > V.max())[0]
    if len(T) < len(temps) or len(out_of):
        t_ok = float(T[out_of[0] - 1]) if len(out_of) and out_of[0] else float(T[-1])
        warnings.append(L(f"{t_ok:g} K üstünde denge hacmi hesaplanan en büyük hacmin ({V.max():.2f} Å³) dışına çıkıyor: oradaki değerler dışa uzatmadır ya da yoktur. Hacim üst sınırını büyütün.",
                          f"Above {t_ok:g} K the equilibrium volume leaves the largest volume computed ({V.max():.2f} Å³): values there are extrapolated or missing. Raise the upper volume limit."))
    # how much the fit itself decides: again without the smallest and without the largest volume
    spread = None
    if len(V) >= 6:
        alts = [qha_solve(V[k], E[k], temps, Fm[k], Sm[k], Cm[k], P, 0.05) for k in (slice(1, None), slice(None, -1))]
        alts = [a for a in alts if a is not None]
        if alts:
            j = min(len(T), *(len(a["t"]) for a in alts))
            spread = np.max([abs(a["alpha"][:j] - sol["alpha"][:j]) for a in alts], axis=0)
    # lattice parameters along the path of the relaxed cells
    u = V / V.mean() - 1.0
    ut = sol["v"] / V.mean() - 1.0

    def along(which):
        """a, b, c, alpha, beta, gamma against temperature, and the linear expansion of a, b, c."""
        cells = np.array([pts[k][which] for k in use])
        c_t = np.stack([np.polyval(np.polyfit(u, cells[:, k], 3 if len(V) > 5 else 2), ut) for k in range(6)], axis=1) if relax_shape else \
            np.column_stack([np.outer((sol["v"] / V[0]) ** (1 / 3), cells[0, :3]), np.tile(cells[0, 3:], (len(T), 1))])
        al = np.stack([np.gradient(c_t[:, k], T) / c_t[:, k] for k in range(3)], axis=1)
        al[0] = 0.0
        return c_t, al

    cp_t, a_cell = along("cell")                                    # the loaded cell; a, b, c of a primitive cell are no axes of the crystal
    cv_t, a_ax = along("conv")
    if axes is None and relax_shape:
        warnings.append(L("Kristalin simetrisi bulunamadı (spglib yok ya da sonuç vermedi): α_a, α_b, α_c yüklenen hücrenin kenarları içindir.",
                          "The symmetry of the crystal could not be found (spglib is missing or gave no result): α_a, α_b, α_c belong to the edges of the loaded cell."))
    from math import gcd
    cnt = [base.get_chemical_symbols().count(x) for x in dict.fromkeys(base.get_chemical_symbols())]
    nf = 0
    for c_ in cnt:
        nf = gcd(nf, c_)
    kj = units.kJ / units.mol                                       # eV per (kJ/mol)
    Tr = min(float(p.get("temperature_k", 300.0)), float(T[-1]))
    at_t = lambda y: float(np.interp(Tr, T, y))  # noqa: E731
    r6 = lambda y, nd=4: [None if not np.isfinite(z) else round(float(z), nd) for z in y]  # noqa: E731
    res = dict(supercell=list(sc), natoms_cell=n0, formula=base.get_chemical_formula(mode="hill", empirical=True), formula_units=nf, cell_shape="relaxed" if relax_shape else "scaled",
               pressure_gpa=float(p.get("pressure_gpa", 0.0)), n_displaced=nv * 6 * n0, volumes_a3=r6([x["volume"] for x in pts]), energies_ev=r6([x["energy"] for x in pts], 6),
               zpe_ev=r6([x["zpe"] for x in pts], 6), min_freq_thz=r6([x["min_mesh"] for x in pts], 3), used=[k in use for k in range(nv)],
               temperatures_k=r6(T, 3), volume_a3=r6(sol["v"], 5), gibbs_ev=r6(sol["g"], 6), alpha_v_1e6_k=r6(sol["alpha"] * 1e6), alpha_axes_1e6_k=[r6(x) for x in (a_ax * 1e6)],
               cell_t=[r6(x, 5) for x in cp_t], conventional_cell_t=[r6(x, 5) for x in cv_t], alpha_axes_cell_1e6_k=[r6(x) for x in (a_cell * 1e6)], b_t_gpa=r6(sol["b"] / units.GPa, 3), b_s_gpa=r6(sol["bs"] / units.GPa, 3), gruneisen=r6(sol["gamma"]),
               cp_j_mol_k=r6(sol["cp"] / kj * 1000 / nf), cv_j_mol_k=r6(sol["cv"] / kj * 1000 / nf), entropy_j_mol_k=r6(sol["s"] / kj * 1000 / nf),
               alpha_fit_spread_1e6_k=None if spread is None else r6(spread * 1e6), fit_rms_mev_atom=round(1000 * sol["rms"] / n0, 4),
               v_static_a3=None if v_st is None else round(v_st, 5), b_static_gpa=None if v_st is None else round(float(v_st * static(v_st, 2) / units.GPa), 3),
               v_0k_a3=round(float(sol["v"][0]), 5), t_ref_k=Tr, v_ref_a3=round(at_t(sol["v"]), 5), alpha_v_ref_1e6_k=round(at_t(sol["alpha"]) * 1e6, 3),
               alpha_axes_ref_1e6_k=[round(at_t(a_ax[:, k]) * 1e6, 3) for k in range(3)], cell_ref=[round(at_t(cp_t[:, k]), 5) for k in range(6)],
               conventional_cell_ref=[round(at_t(cv_t[:, k]), 5) for k in range(6)], **axes_fields(axes),
               b_t_ref_gpa=round(at_t(sol["b"]) / units.GPa, 2), b_s_ref_gpa=round(at_t(sol["bs"]) / units.GPa, 2), cp_ref_j_mol_k=round(at_t(sol["cp"]) / kj * 1000 / nf, 3),
               gruneisen_ref=round(at_t(np.nan_to_num(sol["gamma"])), 3), alpha_spread_ref_1e6_k=None if spread is None else round(float(np.interp(Tr, T[:len(spread)], spread)) * 1e6, 3))
    step = max(1, len(T) // 6)
    vg = np.linspace(V.min(), V.max(), 60)
    res["fv"] = dict(volumes=r6(vg), curves=[dict(t=float(T[j]), f=r6(_FitF(V, E + Fm[:, j])(vg), 6), points=r6(E + Fm[:, j], 6)) for j in range(0, len(T), step)], point_volumes=r6(V))
    if n_bad:
        warnings.append(L(f"{n_bad} hacimde gevşetme fmax = {fmax:g} eV/Å'ye inmedi.", f"The relaxation did not reach fmax = {fmax:g} eV/Å at {n_bad} volumes."))
    if res["fit_rms_mev_atom"] > 0.5:
        warnings.append(L(f"F(V) uyarlaması {res['fit_rms_mev_atom']:.2f} meV/atom saçılıyor: enerji eğrisi pürüzlü, α güvenilir olmayabilir.",
                          f"The F(V) fit scatters by {res['fit_rms_mev_atom']:.2f} meV/atom: the energy curve is rough and α may not be reliable."))
    sp = res["alpha_spread_ref_1e6_k"]
    if sp is not None and sp > max(1.0, 0.1 * abs(res["alpha_v_ref_1e6_k"])):
        warnings.append(L(f"α uç hacimlere duyarlı: en küçük ya da en büyük hacim çıkınca {Tr:g} K'de {sp:.1f}·10⁻⁶ 1/K değişiyor. Daha çok hacim ya da daha geniş aralık kullanın.",
                          f"α depends on the end volumes: without the smallest or the largest one it changes by {sp:.1f}·10⁻⁶ 1/K at {Tr:g} K. Use more volumes or a wider range."))
    if is_polar(base):
        warnings.append(polar_note("qha"))
    if set(base.get_chemical_symbols()) <= METALS:
        warnings.append(L("Metalde elektronların ısıl payı hesaba girmez: C_p yüksek ve çok düşük sıcaklıkta biraz küçük çıkar.",
                          "The thermal part of the electrons of a metal is not included: C_p comes out somewhat low at high and at very low temperature."))
    files = []
    try:                                                            # the cell at the reference temperature, for MD or DFT
        k = int(np.argmin(abs(np.array([x["volume"] for x in pts]) - res["v_ref_a3"])))
        ex = structs[k].copy()
        ex.set_cell(res["cell_ref"] if relax_shape else base.cell.array * (res["v_ref_a3"] / base.get_volume()) ** (1 / 3), scale_atoms=True)
        files = save_structure(ex, d, f"cell_at_{Tr:.0f}K")
    except Exception as exc:
        log(f"[WARN] expanded structure not written: {exc}")
    log(f"[QHA] {Tr:g} K: V = {res['v_ref_a3']:.4f} A^3, alpha_V = {res['alpha_v_ref_1e6_k']:.2f}e-6 1/K, B_T = {res['b_t_ref_gpa']:.1f} GPa")
    return dict(results=res, files=files, out_atoms=None, warnings=warnings)


# ------------------------------------------------------------------------------------------- lattice thermal conductivity (stage 69)
BTE_DIRECTIONS = np.array([(1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 0), (1, 0, 1), (0, 1, 1), (1, -1, 0), (1, 0, -1), (0, 1, -1), (1, 1, 1), (1, 1, -1), (1, -1, 1), (-1, 1, 1)], float)


def _bte_auto_cell(atoms, lmin):
    h = axis_heights(atoms.cell.array)
    return tuple(max(1, int(math.ceil(lmin / x - 1e-6))) for x in h)


def fc3_displacement_count(atoms, sc, cutoff=0.0, symprec=SYMPREC):
    """How many displaced supercells the third-order force constants need after symmetry: pairs of displaced atoms, one or two signs each.
    The settings screen shows this number; the same rule as phono3py's displacement generator (which makes the real list)."""
    import spglib

    big = atoms.repeat(sc)
    if len(big) > 4000:
        return 6 * len(atoms) * (6 * len(big) + 1)                   # no use of symmetry: the upper limit
    cell, f, z = big.cell.array, big.get_scaled_positions(), big.numbers
    ds = spglib.get_symmetry((cell, f, z), symprec=symprec)
    if ds is None:
        rots, trans, equiv = np.eye(3, dtype=int)[None], np.zeros((1, 3)), np.arange(len(big))
    else:
        rots, trans, equiv = ds["rotations"], ds["translations"], ds["equivalent_atoms"]
    n = len(big)
    n_sites = len(set(int(x) for x in equiv))
    if n_sites * n > 40000:
        return 6 * n_sites * (6 * n + 1)
    dirs = BTE_DIRECTIONS

    def least(group, allowed):                                       # the fewest directions whose images under the group span space
        for d in allowed:
            if np.linalg.matrix_rank(group @ d) == 3:
                return [d]
        for d in allowed:
            if np.linalg.matrix_rank(group @ d) == 2:
                for e in dirs[:3]:
                    if np.linalg.matrix_rank(np.vstack([group @ d, e])) == 3:
                        return [d, e]
        return [dirs[0], dirs[1], dirs[2]]

    signs = lambda group, d: 1 if (np.abs(group @ d + d).sum(axis=1) < 1e-6).any() else 2  # noqa: E731
    total = 0
    for a in sorted(set(int(x) for x in equiv)):
        img = np.einsum("gij,j->gi", rots, f[a]) + trans - f[a]
        img -= np.rint(img)
        keep = np.linalg.norm(img @ cell, axis=1) < max(symprec, 1e-3)
        site = np.unique(rots[keep], axis=0)                         # rotations about atom a
        if cutoff > 0:
            dv = f - f[a]
            dv -= np.rint(dv)
            sh = np.stack(np.meshgrid(*[(-1, 0, 1)] * 3, indexing="ij"), -1).reshape(-1, 3)
            dist = np.linalg.norm((dv[:, None] + sh[None]) @ cell, axis=2).min(axis=1)
        for u in least(site, dirs[:3]):
            red = site[np.abs(site @ u - u).sum(axis=1) < 1e-6]      # those that leave the first displacement as it is
            rel = f - f[a]
            seen = np.zeros(n, bool)
            pairs = 0
            for b in range(n):
                if seen[b]:
                    continue
                r = np.einsum("gij,j->gi", red, rel[b])
                diff = r[:, None] - rel[None]
                diff -= np.rint(diff)
                hit = (np.linalg.norm(diff @ cell, axis=2) < max(symprec, 1e-3)).argmax(axis=1)
                seen[hit] = True
                if cutoff > 0 and dist[b] > cutoff:
                    continue
                bond = red[hit == b]
                pairs += sum(signs(bond, e) for e in least(bond, dirs))
            total += (pairs + 1) * signs(site, u)                    # + 1: the first atom displaced alone
    return total


def bte_accumulation(mfp, weight, n=80):
    """Cumulative conductivity against the mean free path: (paths in nm, share 0..1). ``weight``: the contribution of each mode."""
    o = np.argsort(mfp)
    x, y = mfp[o] / 10.0, np.cumsum(weight[o])
    y = y / y[-1]
    good = (x > 0) & (weight[o] > 0)
    x, y = x[good], y[good]
    lo = x[np.searchsorted(y, 1e-3)] if y[-1] > 1e-3 else x[0]
    g = np.geomspace(max(lo, 1e-3), x[-1], n)
    return g, np.interp(g, x, y), x, y


def step_bte(ctx, atoms, p, kind, vac, d):
    """Lattice thermal conductivity: third-order force constants by finite displacements, phonon Boltzmann equation (phono3py)."""
    if not is_periodic(atoms):
        raise ValueError(L("Isıl iletkenlik periyodik bir hücre ister.", "The thermal conductivity needs a periodic cell."))
    try:
        from phono3py import Phono3py
        from phonopy.structure.atoms import PhonopyAtoms
    except ImportError as exc:
        raise RuntimeError(L(f"Bu model ortamında phono3py yok ({exc}). Install.bat'ı bir kez daha çalıştırın: eksik paketleri (yaklaşık 6 MB) kendisi kurar.",
                             f"phono3py is missing in this model environment ({exc}). Run Install.bat once more: it adds the missing packages (about 6 MB)."))
    d.mkdir(parents=True, exist_ok=True)
    warnings = []
    unit = atoms.copy()
    unit.set_constraint()
    unit.wrap()
    try:                                                             # the leftover noise of the relaxation (< 0.01 Å) would hide the symmetry
        from ase.spacegroup.symmetrize import refine_symmetry
        ref = unit.copy()
        refine_symmetry(ref, SYMPREC, verbose=False)
        dmax = np.linalg.norm(ref.positions - unit.positions, axis=1).max()
        if dmax < 0.05:
            unit = ref
    except Exception as exc:
        log(f"[WARN] symmetry was not refined: {exc}")
    axes = crystal_axes(unit)
    R = np.eye(3) if axes is None else axes["rotation"]
    if axes is None:
        warnings.append(L("Kristalin simetrisi bulunamadı (spglib yok ya da sonuç vermedi): κ yüklenen hücrenin x, y, z eksenlerinde yazıldı. İlkel ya da döndürülmüş bir hücrede κ_xx, κ_yy, κ_zz yayımlanmış "
                          "değerlerle karşılaştırılamaz; üçünün ortalaması eksenlere bağlı değildir.",
                          "The symmetry of the crystal could not be found (spglib is missing or gave no result): κ is written along the x, y, z axes of the loaded cell. For a primitive or rotated cell κ_xx, κ_yy, κ_zz "
                          "cannot be compared with published values; the mean of the three does not depend on the axes."))
    sc = parse_supercell(p.get("supercell", "auto"))
    if sc == "auto":
        sc = _bte_auto_cell(unit, float(p.get("min_length_a", 8.0)))
    sc2 = _bte_auto_cell(unit, float(p.get("fc2_length_a", 12.0) or 0.0) or 0.1)
    sc2 = tuple(max(a, b) for a, b in zip(sc, sc2))
    cut = float(p.get("pair_cutoff_a", 0.0) or 0.0)
    delta = float(p.get("delta", 0.03))
    pa = PhonopyAtoms(symbols=unit.get_chemical_symbols(), cell=unit.cell.array, scaled_positions=unit.get_scaled_positions(), masses=unit.get_masses())
    ph3 = Phono3py(pa, supercell_matrix=np.diag(sc), phonon_supercell_matrix=np.diag(sc2) if sc2 != sc else None, primitive_matrix="auto", log_level=0)
    ph3.generate_displacements(distance=delta, cutoff_pair_distance=cut or None)
    cells3 = ph3.supercells_with_displacements
    cells2 = ph3.phonon_supercells_with_displacements if sc2 != sc else []
    n3, n2 = sum(c is not None for c in cells3), len(cells2)
    nat3, nat2 = len(ph3.supercell), len(unit) * int(np.prod(sc2))
    log(f"[BTE] third order: {n3} displaced supercells of {nat3} atoms ({sc[0]}x{sc[1]}x{sc[2]})"
        + (f"; second order: {n2} of {nat2} atoms ({sc2[0]}x{sc2[1]}x{sc2[2]})" if n2 else ""))
    limit = float(p.get("max_hours", 24.0) or 0.0)

    def forces_of(c):
        a = Atoms(c.symbols, cell=c.cell, scaled_positions=c.scaled_positions, pbc=True)
        ctx.prep(a)
        return np.asarray(a.get_forces(), dtype=float)

    # Forces of a stopped job: kept in the step folder, used again only for exactly the same displaced cells and model
    import hashlib
    sig = hashlib.sha256(repr((ctx.spec.get("model_family"), ctx.spec.get("model_variant"), D3_USED.get("damping", "none"), sc, sc2, cut, delta,
                               np.round(unit.cell.array, 6).tolist(), np.round(unit.positions, 5).tolist(), unit.numbers.tolist())).encode()).hexdigest()
    store = d / "bte_forces.npz"
    todo = [("a", 0, ph3.supercell)] + ([("b", 0, ph3.phonon_supercell)] if n2 else []) + [("2", i, c) for i, c in enumerate(cells2)] + [("3", i, c) for i, c in enumerate(cells3) if c is not None]
    done = {}
    if store.exists():
        try:
            with np.load(store) as z:
                if str(z["sig"]) == sig:
                    done = {k: z[k] for k in z.files if k != "sig"}
                    log(f"[RESUME] {len(done)} force calculations of the stopped job are used again")
        except Exception:
            done = {}
    save = lambda: np.savez(store, sig=np.array(sig), **done)  # noqa: E731
    size = {"a": nat3, "b": nat2, "2": nat2, "3": nat3}
    left0 = sum(size[k] for k, i, _c in todo if f"{k}{i}" not in done)
    t0 = t_save = time.time()
    did, told, n_t, t3_0 = 0, 0.0, 0, 0.0                            # n_t: third-order cells computed in this run
    for m, (k, i, c) in enumerate(todo):
        key = f"{k}{i}"
        if key in done:
            continue
        done[key] = forces_of(c)
        did += size[k]
        el = time.time() - t0
        n_t += k == "3"
        if k == "3" and not told and n_t == 3:                       # the first calls also load the model: judge from the second and third of these cells
            t3 = (time.time() - t3_0) / 2
            told = t3 * sum(1 for kk, ii, _c in todo if kk == "3" and f"{kk}{ii}" not in done)
            log(f"[BTE] estimate: {t3:.1f} s per supercell, about {told / 3600:.2f} h for the {n3} force calculations")
            if limit and told > limit * 3600:
                save()
                raise RuntimeError(L(f"Kuvvet hesapları yaklaşık {told / 3600:.1f} saat sürecek, sınır {limit:g} saat; hesap başlamadan durduruldu. Süper hücreyi küçültün, çift kesmesi verin ya da süre sınırını yükseltin.",
                                     f"The force calculations would take about {told / 3600:.1f} hours and the limit is {limit:g}; stopped before the real work. Use a smaller supercell, set a pair cutoff or raise the time limit."))
        if k == "3" and n_t == 1:
            t3_0 = time.time()
        if m % max(1, len(todo) // 40) == 0 or m == len(todo) - 1:
            log(f"[BTE {m + 1}/{len(todo)}] forces, about {el / max(did, 1) * (left0 - did) / 60:.1f} min left")
        if time.time() - t_save > 120:
            save()
            t_save = time.time()
    save()
    t_forces = time.time() - t0
    base3 = done["a0"]
    F3 = np.array([np.zeros((nat3, 3)) if c is None else done[f"3{i}"] - base3 for i, c in enumerate(cells3)])
    ph3.forces = F3
    if n2:
        ph3.phonon_forces = np.array([done[f"2{i}"] - done["b0"] for i in range(n2)])
    ph3.produce_fc3()
    ph3.symmetrize_fc3()
    ph3.produce_fc2()
    ph3.symmetrize_fc2()
    born = str(p.get("born_file", "") or "").strip()
    nac = False
    if born:
        from phonopy.file_IO import parse_BORN
        ph3.nac_params = parse_BORN(ph3.primitive, filename=born)
        nac = True
    # phonons first: with imaginary modes there is no conductivity to give
    nb = 3 * len(ph3.primitive)
    qlen = float(p.get("q_length_a", 50.0))
    lens = [0.5 * qlen, 0.75 * qlen, qlen]
    temps = np.arange(float(p.get("t_min", 100.0)), float(p.get("t_max", 1000.0)) + 1e-6, float(p.get("t_step", 50.0)))
    Tr = float(p.get("temperature_k", 300.0))
    if not np.any(abs(temps - Tr) < 1e-6):
        temps = np.sort(np.append(temps, Tr))
    jr = int(np.argmin(abs(temps - Tr)))
    iso = str(p.get("isotopes", True)).lower() in ("true", "1")
    grain = float(p.get("grain_um", 0.0) or 0.0)
    want_lbte = str(p.get("bte_solution", "rta")) == "lbte"

    def solve(length, ts, lbte=False):
        ph3.mesh_numbers = float(length)
        ph3.init_phph_interaction()
        t = time.time()
        ph3.run_thermal_conductivity(temperatures=ts, is_LBTE=lbte, is_isotope=iso, boundary_mfp=grain or None)
        c = ph3.thermal_conductivity
        return c, rotate_tensor(np.array(c.kappa)[0], R), time.time() - t          # along the axes of the crystal from here on

    def lowest(length):
        ph3.mesh_numbers = float(length)
        ph3.init_phph_interaction()
        ph3.run_phonon_solver()
        return float(np.min(ph3.get_phonon_data()[0]))

    low = lowest(lens[0])
    if low < -0.3:
        raise ValueError(L(f"Sanal fonon var (en düşük {low:.2f} THz): Boltzmann denklemi kararsız bir örgüde anlamsızdır. Önce fonon hesabıyla bakın: süper hücreyi büyütün ya da kararlı fazı kullanın.",
                           f"Imaginary phonons (lowest {low:.2f} THz): the Boltzmann equation has no meaning for an unstable lattice. Look at the phonons first: use a larger supercell or the stable phase."))
    if low < -0.05:
        warnings.append(L(f"Γ yakınında küçük sanal frekans var ({low:.2f} THz); bu modlar hesaba katılmadı, düşük sıcaklıktaki κ etkilenebilir. İkinci mertebe süper hücreyi büyütün.",
                          f"Small imaginary frequencies near Γ ({low:.2f} THz); these modes were left out and κ at low temperature may be affected. Use a larger second-order supercell."))
    conv, times, res_c, kap = [], [], None, None
    seen_mesh = set()
    for q_l in lens:
        ph3.mesh_numbers = float(q_l)
        mesh = tuple(int(x) for x in ph3.mesh_numbers)
        if mesh in seen_mesh:
            continue
        seen_mesh.add(mesh)
        n_q = int(np.prod(mesh))
        if len(times) >= 1 and limit:
            guess = times[-1][1] * (n_q / times[-1][0]) ** 2
            log(f"[BTE] mesh {mesh[0]}x{mesh[1]}x{mesh[2]}: about {guess / 60:.1f} min")
            if guess > limit * 3600:
                warnings.append(L(f"{mesh[0]}×{mesh[1]}×{mesh[2]} ağı yaklaşık {guess / 3600:.1f} saat sürecekti (sınır {limit:g}); sonuç bir önceki, daha seyrek ağdan.",
                                  f"The mesh {mesh[0]}×{mesh[1]}×{mesh[2]} would have taken about {guess / 3600:.1f} hours (limit {limit:g}); the result is from the coarser mesh before it."))
                break
        res_c, kap, sec = solve(q_l, temps)
        times.append((n_q, sec))
        used_len = q_l
        if not np.mean(kap[jr, :3]) > 0:                             # one or two points per axis: no phonon that carries heat
            continue
        if not conv:
            first_len, first_ir = q_l, len(res_c.grid_weights)
        conv.append(dict(mesh=list(mesh), kappa=[round(float(x), 4) for x in kap[jr]], seconds=round(sec, 1)))
        log(f"[BTE] mesh {mesh[0]}x{mesh[1]}x{mesh[2]}: kappa({Tr:g} K) = {kap[jr, 0]:.3f} {kap[jr, 1]:.3f} {kap[jr, 2]:.3f} W/(m K)  ({sec:.0f} s)")
    avg = lambda k: float(np.mean(np.asarray(k)[..., :3]))  # noqa: E731
    if not conv or not avg(kap[jr]) > 0:
        raise ValueError(L("q-ağı çok seyrek: hiçbir nokta ısı taşımıyor. q-ağı uzunluğunu büyütün.", "The q-mesh is too coarse: no point of it carries heat. Raise the q-mesh length."))
    mesh = conv[-1]["mesh"]
    # where the heat is carried: every mode's share against frequency and mean free path (relaxation-time solution at the reference temperature)
    fr, wq = np.array(res_c.frequencies), np.array(res_c.grid_weights)
    gam = np.array(res_c.gamma)[0, jr] + (np.array(res_c.gamma_isotope)[0] if iso and res_c.gamma_isotope is not None else 0.0)
    gv = np.linalg.norm(np.array(res_c.group_velocities), axis=2)
    mk = np.array(res_c.mode_kappa)[0, jr, :, :, :3].mean(axis=2)
    ok = (gam > 1e-10) & (fr > 0.01) & (mk > 0)
    life = np.where(ok, 1.0 / (4 * np.pi * np.where(ok, gam, 1.0)), 0.0)      # ps
    path = gv * life                                                          # Å
    if grain:
        path = np.where(ok, 1.0 / (1.0 / np.where(path > 0, path, 1e30) + 1.0 / (grain * 1e4)), 0.0)
    gx, gy, fx, fy = bte_accumulation(path[ok], mk[ok])
    half = float(np.interp(0.5, fy, fx))
    edges = np.linspace(0, fr.max() * 1.0001, 41)
    spec = np.histogram(fr[ok], bins=edges, weights=mk[ok])[0] / mk[ok].sum() * avg(kap[jr]) / (edges[1] - edges[0])
    # third-order force constants cut at shorter distances: does the supercell hold all of the interaction?
    cuts = []
    if str(p.get("check_cutoff", True)).lower() in ("true", "1"):
        dv = ph3.supercell.scaled_positions[None] - ph3.supercell.scaled_positions[ph3.primitive.p2s_map][:, None]
        dv = (dv - np.rint(dv)) @ ph3.supercell.cell
        shell = np.unique(np.round(np.linalg.norm(dv, axis=2), 2))
        reach = 0.5 * float(min(axis_heights(ph3.supercell.cell)))
        shell = shell[(shell > 0.5) & (shell <= reach + 0.01)]
        pick = sorted({float(shell[int(round(x * (len(shell) - 1)))]) for x in (0.34, 0.67)} if len(shell) >= 3 else set(map(float, shell[:-1])))
        full = ph3.fc3.copy()
        k_full = conv[0]["kappa"]
        for r_c in pick:
            ph3.fc3 = full.copy()
            ph3.cutoff_fc3_by_zero(r_c + 0.05)
            ph3.symmetrize_fc3()
            cuts.append(dict(cutoff_a=round(r_c, 2), kappa=round(avg(solve(first_len, [Tr])[1][0]), 4)))
            log(f"[BTE] fc3 up to {r_c:.2f} A: kappa({Tr:g} K) = {cuts[-1]['kappa']:.3f} W/(m K) on the first mesh")
        cuts.append(dict(cutoff_a=None, kappa=round(avg(k_full), 4)))
        ph3.fc3 = full
    k_rta, sol = kap, "rta"
    if want_lbte:
        n_mat = len(wq) * nb * 3
        if n_mat ** 2 * 8 > 6e9:
            warnings.append(L(f"Tam çözümün çarpışma matrisi {n_mat ** 2 * 8 / 1e9:.0f} GB bellek isterdi; sonuç durulma süresi yaklaşımındandır (RTA). q-ağını seyreltin.",
                              f"The collision matrix of the full solution would need {n_mat ** 2 * 8 / 1e9:.0f} GB of memory; the result is from the relaxation-time approximation (RTA). Use a coarser q-mesh."))
        else:                                                        # the time grows with about the power 2.5 of the matrix: measured on the first mesh
            guess = 0.0 if len(wq) == first_ir else solve(first_len, temps, True)[2] * (len(wq) / first_ir) ** 2.5
            log(f"[BTE] full solution (collision matrix {n_mat} x {n_mat}) at {len(temps)} temperatures: about {max(guess / 60, 0.1):.1f} min")
            k_l = None
            if limit and guess > limit * 3600:
                warnings.append(L(f"Tam çözüm yaklaşık {guess / 3600:.1f} saat sürecekti (sınır {limit:g}); sonuç durulma süresi yaklaşımındandır (RTA). q-ağını seyreltin ya da sıcaklık sayısını azaltın.",
                                  f"The full solution would have taken about {guess / 3600:.1f} hours (limit {limit:g}); the result is from the relaxation-time approximation (RTA). Use a coarser q-mesh or fewer temperatures."))
            else:
                k_l = solve(used_len, temps, True)[1]
            if k_l is None:
                pass
            elif np.all(np.isfinite(k_l)) and np.all(k_l[:, :3] > 0):
                kap, sol = k_l, "lbte"
            else:
                warnings.append(L("Tam çözüm anlamlı değer vermedi; sonuç durulma süresi yaklaşımındandır (RTA).", "The full solution gave no meaningful values; the result is from the relaxation-time approximation (RTA)."))
    try:
        ph3.save(d / "phono3py_params.yaml")
    except Exception as exc:
        log(f"[WARN] phono3py_params.yaml not written: {exc}")
    r4 = lambda y, nd=4: [round(float(z), nd) for z in y]  # noqa: E731
    pts = np.flatnonzero(ok.ravel())
    pts = pts[:: max(1, len(pts) // 2500)]
    res = dict(supercell=list(sc), fc2_supercell=list(sc2), n_displaced=n3, n_displaced_fc2=n2, natoms_supercell=nat3, pair_cutoff_a=cut, solution=sol, isotopes=iso, grain_um=grain, nac=nac, mesh_final="x".join(map(str, mesh)),
               temperatures_k=r4(temps, 3), kappa_w_mk=[r4(x) for x in kap], kappa_rta_w_mk=[r4(x) for x in k_rta], kappa_cell_w_mk=[r4(x) for x in rotate_tensor(kap, R.T)], **axes_fields(axes), t_ref_k=Tr, kappa_ref_w_mk=round(avg(kap[jr]), 4),
               kappa_xx_ref_w_mk=round(float(kap[jr, 0]), 4), kappa_yy_ref_w_mk=round(float(kap[jr, 1]), 4), kappa_zz_ref_w_mk=round(float(kap[jr, 2]), 4), kappa_rta_ref_w_mk=round(avg(k_rta[jr]), 4),
               mesh_convergence=conv, cutoff_convergence=cuts, mfp_half_nm=round(half, 2), min_freq_thz=round(low, 4), accumulation=dict(mfp_nm=r4(gx, 5), share=r4(gy, 5)),
               spectral=dict(freq_thz=r4(0.5 * (edges[1:] + edges[:-1]), 4), kappa=r4(spec, 5)), modes=dict(freq_thz=r4(fr.ravel()[pts], 4), lifetime_ps=[float(f"{x:.5g}") for x in life.ravel()[pts]]),
               force_time_s=round(t_forces, 1))
    if len(conv) >= 2:
        ch = 100 * (avg(conv[-1]["kappa"]) / avg(conv[-2]["kappa"]) - 1)
        res["mesh_change_pct"] = round(ch, 2)
        if abs(ch) > 5:
            warnings.append(L(f"κ q-ağıyla henüz yerleşmedi: son iki ağ arasında %{abs(ch):.0f} değişti. q-ağı uzunluğunu büyütün.",
                              f"κ is not converged with the q-mesh: it changed by {abs(ch):.0f} % between the last two meshes. Raise the q-mesh length."))
    if len(cuts) >= 2:
        ch = 100 * (cuts[-2]["kappa"] / cuts[-1]["kappa"] - 1)
        res["cutoff_change_pct"] = round(ch, 2)
        if abs(ch) > 15:
            warnings.append(L(f"Üçüncü mertebe etkileşim süper hücrenin sınırına kadar sürüyor: {cuts[-2]['cutoff_a']:g} Å'de kesince κ %{abs(ch):.0f} değişiyor. Daha büyük süper hücreyle yineleyin.",
                              f"The third-order interaction reaches the edge of the supercell: cutting it at {cuts[-2]['cutoff_a']:g} Å changes κ by {abs(ch):.0f} %. Repeat with a larger supercell."))
    syms = set(unit.get_chemical_symbols())
    if is_polar(unit) and not nac:
        warnings.append(polar_note("bte"))
    if syms <= METALS:
        warnings.append(L("Bu yalnız örgünün payıdır: metalde ısının çoğunu elektronlar taşır ve bir MLIP bunu veremez.", "This is the lattice part only: in a metal the electrons carry most of the heat and an MLIP cannot give that."))
    warnings.append(L("κ modelin hatasına çok duyarlıdır (üçüncü türevler): genel amaçlı MLIP'lerde deneyden 2–3 kat sapma görülür. Sayıyı deneyle ya da DFT ile karşılaştırmadan yayımlamayın; eğilimler ve malzeme karşılaştırması daha güvenilirdir.",
                      "κ is very sensitive to the error of the model (third derivatives): general-purpose MLIPs can be off by a factor of 2-3 from experiment. Do not publish the number without a comparison with experiment or DFT; trends and comparisons between materials are more reliable."))
    log(f"[BTE] {Tr:g} K: kappa = {res['kappa_ref_w_mk']:.3f} W/(m K) ({sol.upper()}), half of it from mean free paths below {half:.1f} nm")
    return dict(results=res, files=[str(d / "phono3py_params.yaml")] if (d / "phono3py_params.yaml").exists() else [], out_atoms=None, warnings=warnings)


def _md_dynamics(atoms, ensemble, p, kind, vac):
    from ase.md.verlet import VelocityVerlet

    dt = float(p.get("timestep_fs", 1.0)) * units.fs
    T = float(p.get("temperature_k", 300.0))
    if ensemble == "nve":
        return VelocityVerlet(atoms, timestep=dt), "VelocityVerlet"
    if ensemble == "nvt":
        th = str(p.get("thermostat", "langevin"))
        tdamp = float(p.get("tdamp_fs", 100.0)) * units.fs
        if th == "bussi":
            from ase.md.bussi import Bussi
            return Bussi(atoms, dt, temperature_K=T, taut=tdamp), "Bussi"
        if th == "nose_hoover":
            from ase.md.nose_hoover_chain import NoseHooverChainNVT
            return NoseHooverChainNVT(atoms, dt, temperature_K=T, tdamp=tdamp), "Nose-Hoover chain"
        if th == "berendsen":
            from ase.md.nvtberendsen import NVTBerendsen
            return NVTBerendsen(atoms, dt, temperature_K=T, taut=tdamp), "Berendsen"
        if th == "andersen":
            from ase.md.andersen import Andersen
            return Andersen(atoms, dt, temperature_K=T, andersen_prob=float(p.get("andersen_prob", 0.01))), "Andersen"
        from ase.md.langevin import Langevin
        return Langevin(atoms, dt, temperature_K=T, friction=float(p.get("friction", 0.01)) / units.fs), "Langevin"
    # NPT
    bar = str(p.get("barostat", "mtk_iso"))
    P = float(p.get("pressure_bar", 1.0)) * units.bar
    tdamp = float(p.get("tdamp_fs", 100.0)) * units.fs
    pdamp = float(p.get("pdamp_fs", 1000.0)) * units.fs
    slab = kind == "slab"
    mask3 = tuple(i != (vac if vac is not None else 2) for i in range(3)) if slab else (True, True, True)
    if bar.startswith("berendsen"):
        from ase.md.nptberendsen import Inhomogeneous_NPTBerendsen, NPTBerendsen
        comp = float(p.get("compressibility", 4.57e-5)) / units.bar
        if bar == "berendsen_iso" and not slab:
            return NPTBerendsen(atoms, dt, temperature_K=T, pressure_au=P, taut=tdamp, taup=pdamp,
                                compressibility_au=comp), "Berendsen NPT (isotropic)"
        return Inhomogeneous_NPTBerendsen(atoms, dt, temperature_K=T, pressure_au=P, taut=tdamp, taup=pdamp,
                                          compressibility_au=comp, mask=tuple(int(m) for m in mask3)), "Berendsen NPT (anisotropic)"
    from ase.md import nose_hoover_chain as nhc
    if slab:
        return nhc.MaskedMTKNPT(atoms, dt, temperature_K=T, pressure_au=P, tdamp=tdamp, pdamp=pdamp, mask=mask3), "MTK NPT (in-plane)"
    if bar == "mtk_aniso":
        return nhc.MTKNPT(atoms, dt, temperature_K=T, pressure_au=P, tdamp=tdamp, pdamp=pdamp), "MTK NPT (anisotropic)"
    return nhc.IsotropicMTKNPT(atoms, dt, temperature_K=T, pressure_au=P, tdamp=tdamp, pdamp=pdamp), "MTK NPT (isotropic)"


# Which atoms belong together: guest molecules and the frame that holds them. Bonds: distance below 1.2 x the sum of the covalent radii
# (the same rule as the analysis window).
METALS = set("Li Be Na Mg Al K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi "
             "Po Fr Ra Ac Th Pa U Np Pu Am Cm".split())
# Small molecules that stay molecules when they sit on a metal atom of the frame (Mg-O of an adsorbed CO2 is about 2.3 Å, inside the bond rule).
GUESTS = ("H2O", "CO2", "CH4", "N2", "H2", "O2", "CO", "NO", "NO2", "N2O", "NH3", "H2S", "SO2", "HCl", "C2H2", "C2H4", "C2H6", "C3H6", "C3H8", "CH3OH", "C2H5OH", "C6H6",
          "He", "Ne", "Ar", "Kr", "Xe")
FRAME_WORDS = ("framework", "frame", "çerçeve", "cerceve")
WATER_WORDS = ("water", "su", "w")


class SelectionError(ValueError):
    """An element, a molecule or a pair in the settings that cannot be used. ``kind``: syntax | element | molecule | framework."""

    def __init__(self, kind, what):
        self.kind, self.what = kind, str(what)
        super().__init__({"syntax": L(f"Anlaşılmadı: {what}. Çift böyle yazılır: Mg-O ya da Mg-O(H2O).", f"Not understood: {what}. Write a pair as Mg-O or Mg-O(H2O)."),
                          "element": L(f"Yapıda bu element yok: {what}", f"Not in the structure: {what}"),
                          "molecule": L(f"Yapıda bu molekül yok: {what}", f"No such molecule in the structure: {what}"),
                          "framework": L("Yapıda bağlarla süren bir çerçeve yok.", "The structure has no framework of connected bonds.")}[kind])


def formula_counts(text):
    """'CH3OH' -> {'C': 1, 'H': 4, 'O': 1}; None when the text is not a formula."""
    parts = re.findall(r"([A-Z][a-z]?)(\d*)", str(text))
    if not parts or "".join(a + b for a, b in parts) != str(text):
        return None
    out = {}
    for a, b in parts:
        out[a] = out.get(a, 0) + (int(b) if b else 1)
    return out


def _formula(symbols):
    from ase.formula import Formula

    c = {q: list(symbols).count(q) for q in set(symbols)}
    known = next((g for g in GUESTS if formula_counts(g) == c), None)
    return known or Formula.from_dict(c).format("metal" if set(c) & METALS else "hill")


def _bond_table(atoms, factor=1.2):
    """(i, j, cell shift) of the bonded pairs, both directions."""
    from ase.data import covalent_radii
    from ase.neighborlist import neighbor_list

    sym = np.array(atoms.get_chemical_symbols())
    r = covalent_radii[atoms.numbers]
    i, j, d, S = neighbor_list("ijdS", atoms, 2 * factor * float(r.max()))
    lim = factor * (r[i] + r[j])
    metal = np.isin(sym, list(METALS))
    lim = np.where((sym[i] == "H") & (sym[j] == "H"), np.minimum(lim, 0.9), lim)
    ok = d <= lim
    if not metal.all():
        ok &= ~(metal[i] & metal[j])                                 # metal atoms of a compound are not bonded to each other
    return i[ok], j[ok], S[ok], metal


def _components(n, i, j, S, use):
    """Connected groups among the atoms ``use``: [(indices, endless)]; endless: the group goes on through the periodic boundary."""
    nb = [[] for _ in range(n)]
    for a, b, s_ in zip(i.tolist(), j.tolist(), S.tolist()):
        if use[a] and use[b]:
            nb[a].append((b, tuple(s_)))
    at, out = {}, []
    for start in np.nonzero(use)[0].tolist():
        if start in at:
            continue
        at[start] = (0, 0, 0)
        group, endless, k = [start], False, 0
        while k < len(group):
            a = group[k]
            k += 1
            x, y, z = at[a]
            for b, (u, v, q) in nb[a]:
                image = (x + u, y + v, z + q)
                if b not in at:
                    at[b] = image
                    group.append(b)
                elif at[b] != image:
                    endless = True
        out.append((sorted(group), endless))
    return out


def find_species(atoms, extra=()):
    """({formula: [atom indices of each molecule]}, atom indices of the framework). The framework is what is bonded without an end through the
    periodic boundary (crystal, layer, MOF, zeolite); everything else is a molecule or a free ion. A small known guest (GUESTS, and the formulas
    in ``extra``) also counts as a molecule when it touches a metal atom of the framework."""
    n = len(atoms)
    i, j, S, metal = _bond_table(atoms)
    sym = np.array(atoms.get_chemical_symbols())
    extra = [formula_counts(e) for e in extra]
    names = [formula_counts(g) for g in GUESTS]
    guests, asked = [], []
    if metal.any() and not metal.all():                              # molecules seen without the metal atoms
        for g, endless in _components(n, i, j, S, ~metal):
            c = {q: int((sym[g] == q).sum()) for q in set(sym[g].tolist())}
            if not endless and c in extra:
                asked.append(g)
            elif not endless and c in names:
                guests.append(g)
    species, frame = {}, []

    def add(g):
        species.setdefault(_formula(sym[g].tolist()), []).append(np.array(g))
    for g in asked:
        add(g)
    left = np.ones(n, bool)
    for g in asked:
        left[g] = False
    whole = _components(n, i, j, S, left)
    owner = {a: k for k, (g, _e) in enumerate(whole) for a in g}
    inside = {}
    for g in guests:
        inside.setdefault(owner[g[0]], []).append(g)
    for k, (g, endless) in enumerate(whole):
        mine = inside.get(k, [])
        rest = left & False
        rest[g] = True
        for q in mine:
            rest[q] = False
        parts = _components(n, i, j, S, rest) if mine and rest.any() else []
        if endless and mine and not any(e for _q, e in parts):       # without them nothing holds together: they are part of the crystal (a peroxide)
            mine, parts = [], [(g, True)]
        elif not mine:
            parts = [(g, endless)]
        for q in mine:
            add(q)
        for q, e in parts:
            if e:
                frame += q
            else:
                add(q)
    return species, np.array(sorted(frame), int)


def pick_species(species, text):
    """The molecules to follow: 'auto' (or empty) all of them, otherwise the formulas given ('CO2; H2O')."""
    s = str(text or "").strip()
    if s.lower() in ("", "auto", "otomatik", "hepsi", "all"):
        return dict(species)
    out = {}
    for w in [q.strip() for q in re.split(r"[;,\s]+", s) if q.strip()]:
        want = formula_counts("H2O" if w.lower() in WATER_WORDS else w)
        name = next((k for k in species if want is not None and formula_counts(k) == want), None)
        if name is None:
            raise SelectionError("molecule", w)
        out[name] = species[name]
    return out


def species_asked(*texts):
    """Formulas written in the settings, so that find_species knows them ('CO2; H2O', 'Mg-O(H2O)')."""
    out = []
    for text in texts:
        for w in re.findall(r"[A-Za-z0-9]+", str(text or "")):
            if formula_counts(w) and (any(q.isdigit() for q in w) or len(formula_counts(w)) > 1):
                out.append(w)
    return out


def rdf_groups(atoms, text):
    """'Mg-O(H2O); O-O' -> [(name, atoms of the first group, atoms of the second)]. An element alone means all its atoms, an element with a formula
    in brackets only those of that molecule, with 'framework' only those of the framework."""
    sym = np.array(atoms.get_chemical_symbols())
    found = None

    def group(tok, whole):
        nonlocal found
        m = re.fullmatch(r"([A-Za-z]{1,2})(?:\(([^()]+)\))?", tok)
        if not m:
            raise SelectionError("syntax", whole)
        el, of = m.group(1).capitalize(), (m.group(2) or "").strip()
        if el not in sym:
            raise SelectionError("element", el)
        idx = np.nonzero(sym == el)[0]
        if not of:
            return el, idx
        if found is None:
            found = find_species(atoms, species_asked(re.sub(r"[A-Za-z]+\(|\)", " ", str(text))))
        if of.lower() in FRAME_WORDS:
            name, members = "framework", found[1]
            if not len(members):
                raise SelectionError("framework", of)
        else:
            sel = pick_species(found[0], of)
            name, members = next(iter(sel)), np.concatenate(next(iter(sel.values())))
        idx = np.intersect1d(idx, members)
        if not len(idx):
            raise SelectionError("element", f"{el}({name})")
        return f"{el}({name})", idx
    out = []
    for w in re.split(r"[;,]", str(text or "")):
        w = re.sub(r"[\u2010-\u2015\u2212]", "-", re.sub(r"\s+", "", w))
        if not w:
            continue
        ab = w.split("-")
        if len(ab) != 2:
            raise SelectionError("syntax", w)
        (na, ia), (nb, ib) = group(ab[0], w), group(ab[1], w)
        if f"{na}-{nb}" not in [q[0] for q in out]:
            out.append((f"{na}-{nb}", ia, ib))
    return out


def pair_rdf(atoms, rmax, nbins, ia, ib):
    """g(r) between two groups of atoms, normalised as ASE does it for two elements (number of ordered pairs / N_a N_b)."""
    from ase.neighborlist import neighbor_list

    i, j, d = neighbor_list("ijd", atoms, rmax)
    a, b = np.zeros(len(atoms), bool), np.zeros(len(atoms), bool)
    a[ia], b[ib] = True, True
    h, edge = np.histogram(d[a[i] & b[j]], bins=nbins, range=(0.0, rmax))
    return h * atoms.get_volume() / (len(ia) * len(ib) * 4.0 / 3.0 * np.pi * np.diff(edge ** 3)), 0.5 * (edge[1:] + edge[:-1])


def msd_curve(x, n_lags):
    """Mean square displacement over all time origins and all points, by direction: frames x points x 3 -> lags x 3 (Kneller 1995, by FFT)."""
    n, out = len(x), np.zeros((n_lags, 3))
    x = x - x[:1]
    count = np.arange(n, n - n_lags, -1)[:, None]
    for k in range(0, x.shape[1], 200):
        q = x[:, k:k + 200]
        f = np.fft.rfft(q, 2 * n, axis=0)
        ac = np.fft.irfft((f * f.conj()).real.sum(1), 2 * n, axis=0)[:n_lags]
        c = np.concatenate([np.zeros((1, 3)), np.cumsum((q ** 2).sum(1), axis=0)])
        lag = np.arange(n_lags)
        out += (c[n - lag] + c[n] - c[lag] - 2.0 * ac) / count
    return np.maximum(out / x.shape[1], 0.0)


MSD_POINTS = 1500                                                        # points of a curve kept in results.json


def _msd(frames, times_fs, symbols, p, kind, vac, atoms=None):
    """MSD with multiple time origins; D from a linear fit (cm^2/s): of all atoms, of each element and, when ``atoms`` (the structure the MD
    started from) is given, of the centre of mass of each kind of molecule.

    Displacements are measured from what should stand still. Atoms held fixed do not move, so nothing is subtracted. A framework that is free to
    move drifts and recoils as a whole; a guest diffuses relative to it, so the motion of the framework's centre of mass is subtracted. Without a
    framework the centre of mass of the whole system is."""
    pos = np.asarray(frames, float)  # (nf, N, 3)
    nf = len(pos)
    if nf < 4:
        return {}
    dt = times_fs[1] - times_fs[0] if len(times_fs) > 1 else 1.0
    max_lag = max(2, nf // 2)
    lags = np.arange(max_lag)
    keep = slice(None, None, -(-max_lag // MSD_POINTS))
    syms = np.array(symbols)
    out = {"lag_fs": (lags * dt).round(3)[keep].tolist(), "per_element": {}}
    groups = {("all", "all"): pos}
    if atoms is not None:
        text = p.get("msd_molecules", "auto")
        species, frame = find_species(atoms, species_asked(text))
        m = atoms.get_masses()
        n_mol = sum(len(v) for v in species.values())
        if fixed_indices(atoms):
            ref, idx = "fixed", None
        elif 0 < len(frame) < len(atoms):
            ref, idx = "framework", frame
        elif n_mol == 1 and not len(frame):
            ref, idx = "none", None                                        # one molecule alone: its own motion must stay
        else:
            ref, idx = "all", np.arange(len(atoms))
        out["reference"] = ref
        if idx is not None:
            com = (pos[:, idx] * m[idx][None, :, None]).sum(1) / m[idx].sum()
            shift = com - com[0]
            out["drift_removed_a"] = round(float(np.linalg.norm(shift, axis=1).max()), 4)
            pos = pos - shift[:, None, :]
            groups[("all", "all")] = pos
        if len(frame):
            out["framework_atoms"] = int(len(frame))
        try:
            chosen = pick_species(species, text)
        except SelectionError as exc:
            chosen, out["molecule_error"] = {}, str(exc)
        out["per_molecule"] = {}
        for name, mols in sorted(chosen.items()):
            if len(species) == 1 and not len(frame) and len(mols[0]) == 1:
                continue                                                      # a gas of single atoms: the same as the element
            groups[("mol", name)] = np.stack([(pos[:, g] * m[g][None, :, None]).sum(1) / m[g].sum() for g in mols], 1)
            out["per_molecule"][name] = {"n_molecules": len(mols), "natoms": int(len(mols[0]))}
    for el in sorted(set(symbols)):
        groups[("el", el)] = pos[:, np.where(syms == el)[0]]
    a = float(p.get("msd_fit_start_pct", 20.0)) / 100.0
    b = float(p.get("msd_fit_end_pct", 80.0)) / 100.0
    i0, i1 = int(a * (max_lag - 1)), max(int(a * (max_lag - 1)) + 2, int(b * (max_lag - 1)))
    inplane = [i for i in range(3) if not (kind == "slab" and i == (vac if vac is not None else 2))]
    for (what, name), x in groups.items():
        by_axis = msd_curve(x, max_lag)
        msd = by_axis.sum(1)
        t = lags[i0:i1] * dt
        slope = np.polyfit(t, msd[i0:i1], 1)[0] if len(t) >= 2 else 0.0
        D = slope / 6.0 * 0.1  # A^2/fs -> cm^2/s
        rec = {"msd_a2": msd[keep].round(5).tolist(), "D_cm2_s": float(f"{D:.4e}")}
        if kind == "slab":
            s2 = np.polyfit(t, by_axis[i0:i1, inplane].sum(1), 1)[0] if len(t) >= 2 else 0.0
            rec["D_inplane_cm2_s"] = float(f"{s2 / 4.0 * 0.1:.4e}")
        if what == "all":
            out.update(rec)
        elif what == "mol":
            out["per_molecule"][name].update(rec)
        else:
            out["per_element"][name] = rec
    return out


def msd_main(msd):
    """[(name, D)] to show first: the molecules when there are any, otherwise all atoms (name '')."""
    mol = [(k, v["D_cm2_s"]) for k, v in (msd.get("per_molecule") or {}).items() if v.get("D_cm2_s") is not None]
    return mol or ([("", msd["D_cm2_s"])] if msd.get("D_cm2_s") is not None else [])


def msd_check(msd, p, thermostat="", volumes=None):
    """Reasons not to trust D: the atoms only vibrate, the MSD is not linear in the fit window, the thermostat slows them, or the cell changed."""
    out = []
    t_ = np.asarray(msd.get("lag_fs") or [], float)
    if len(msd.get("msd_a2") or []) < 6:
        return out

    def exponent(y):
        i0 = max(1, int(float(p.get("msd_fit_start_pct", 20.0)) / 100.0 * (len(y) - 1)))
        i1 = max(i0 + 3, int(float(p.get("msd_fit_end_pct", 80.0)) / 100.0 * (len(y) - 1)))
        return round(float(np.polyfit(np.log(t_[i0:i1]), np.log(y[i0:i1]), 1)[0]), 3) if np.all(y[i0:i1] > 0) else None
    m = np.asarray(msd["msd_a2"], float)
    msd["exponent"] = exponent(m)
    mol = msd.get("per_molecule") or {}
    if mol:                                                               # what the run is about: each kind of molecule by itself
        for name, v in mol.items():
            y = np.asarray(v["msd_a2"], float)
            v["exponent"] = exponent(y)
            if y[-1] < 1.0:
                out.append(L(f"{name}: MSD en çok {y[-1]:.2f} Å², molekül yerinden ayrılmadı. D değeri anlamlı değildir; daha uzun MD gerekir.",
                             f"{name}: the MSD reaches only {y[-1]:.2f} Å², the molecule did not leave its place. D has no meaning; a longer MD is needed."))
            elif v["exponent"] is not None and not 0.8 <= v["exponent"] <= 1.2:
                out.append(L(f"{name}: MSD zamanla doğrusal artmıyor (üs {v['exponent']:.2f}, difüzyonda 1): D için daha uzun MD gerekir.",
                             f"{name}: the MSD is not linear in time (exponent {v['exponent']:.2f}, 1 for diffusion): D needs a longer MD."))
    else:
        best = max([m[-1]] + [v["msd_a2"][-1] for v in (msd.get("per_element") or {}).values()])
        if best < 1.0:
            out.append(L(f"MSD en çok {best:.2f} Å²: atomlar yalnız titreşiyor, difüzyon görülmedi. D değeri anlamlı değildir.",
                         f"The MSD reaches only {best:.2f} Å²: the atoms only vibrate and no diffusion was seen. D has no meaning."))
        elif msd["exponent"] is not None and not 0.8 <= msd["exponent"] <= 1.2:
            out.append(L(f"MSD zamanla doğrusal artmıyor (üs {msd['exponent']:.2f}, difüzyonda 1): D için daha uzun MD gerekir.",
                         f"The MSD is not linear in time (exponent {msd['exponent']:.2f}, 1 for diffusion): D needs a longer MD."))
    if msd.get("molecule_error"):
        out.append(msd["molecule_error"])
    if thermostat in ("Langevin", "Andersen"):
        out.append(L(f"{thermostat} termostatı atomların hareketini sürtünme ya da çarpışmayla değiştirir: D olduğundan küçük çıkar. Difüzyon için Bussi, "
                     "Nosé–Hoover ya da NVE kullanın.",
                     f"The {thermostat} thermostat changes the motion by friction or collisions: D comes out too small. For diffusion use Bussi, "
                     "Nosé-Hoover or NVE."))
    if volumes is not None and len(volumes) > 1:
        v = np.asarray(volumes, float)
        out.append(L(f"MSD bir NPT koşusundan alındı: hücre büyüyüp küçüldükçe (hacim ± %{100 * v.std() / v.mean():.2f}) atomlar da ölçeklenir ve bu, yer değiştirmeye karışır. "
                     "D için NPT'nin ortalama hacminde NVT ya da NVE koşun.",
                     f"The MSD comes from an NPT run: the atoms are scaled as the cell breathes (volume ± {100 * v.std() / v.mean():.2f} %), and that mixes into the displacement. "
                     "For D run NVT or NVE at the mean volume of the NPT run."))
    return out


def molecules_intact(atoms, frames, msd):
    """Names of the followed molecules with a bond that opened (longer than 1.6 x the sum of the radii) in one of a few frames."""
    from ase.data import covalent_radii

    if not msd.get("per_molecule"):
        return []
    species, _frame = find_species(atoms, list(msd["per_molecule"]))
    i, j, S, _metal = _bond_table(atoms)
    r = covalent_radii[atoms.numbers]
    bad = []
    for name in msd["per_molecule"]:
        mols = species.get(name, [])
        lab = np.full(len(atoms), -1)
        for k, g in enumerate(mols):
            lab[g] = k
        own = (lab[i] >= 0) & (lab[i] == lab[j]) & (i < j)
        a, b, sh = i[own], j[own], S[own] @ atoms.cell.array
        for f in frames[:: max(1, len(frames) // 10)] + frames[-1:]:
            if len(a) and (np.linalg.norm(f[b] + sh - f[a], axis=1) > 1.6 * (r[a] + r[b])).any():
                bad.append(name)
                break
    return bad


def _rdf(frame_atoms, p, start=None):
    from ase.geometry.rdf import get_rdf

    at0 = frame_atoms[0]
    if not is_periodic(at0):
        return {}
    hmin = min(float(axis_heights(a.cell.array).min()) for a in frame_atoms)      # the cell changes at constant pressure
    rmax = min(float(p.get("rdf_rmax", 6.0)), 0.5 * hmin - 1e-3)
    if rmax < 1.5:
        return {"error": L("Hücre RDF için çok küçük.", "Cell too small for RDF.")}
    nb = int(float(p.get("rdf_nbins", 200)))
    sel = frame_atoms[:: max(1, len(frame_atoms) // 60)]
    g_tot, r = None, None
    for a in sel:
        g, r = get_rdf(a, rmax, nb)
        g_tot = g if g_tot is None else g_tot + g
    out = {"r_a": np.round(r, 4).tolist(), "g_total": np.round(g_tot / len(sel), 5).tolist(), "rmax_a": round(rmax, 3)}
    if not np.any(g_tot):                                              # half the cell is shorter than the first neighbour distance: only zeros
        out["error"] = L("Hücre RDF için çok küçük.", "Cell too small for RDF.")
    if str(p.get("rdf_pairs", True)).lower() in ("true", "1"):
        out["partials"] = {}
        chosen = str(p.get("rdf_pair_list", "") or "").strip()
        if chosen.lower() not in ("", "auto", "otomatik", "hepsi", "all"):
            try:
                groups = rdf_groups(start if start is not None else at0, chosen)
            except SelectionError as exc:
                out["error"] = str(exc)
                return out
            for name, ia, ib in groups:
                out["partials"][name] = np.round(sum(pair_rdf(a, rmax, nb, ia, ib)[0] for a in sel) / len(sel), 5).tolist()
            return out
        nums = sorted(set(at0.get_atomic_numbers()))
        every = [(i, j) for k, i in enumerate(nums) for j in nums[k:]]
        pairs = every[:10]
        from ase.data import chemical_symbols
        if len(every) > len(pairs):
            out["left_out"] = [f"{chemical_symbols[i]}-{chemical_symbols[j]}" for i, j in every[10:]]
        for i, j in pairs:
            gp = None
            for a in sel:
                g, _ = get_rdf(a, rmax, nb, elements=(i, j))
                gp = g if gp is None else gp + g
            out["partials"][f"{chemical_symbols[i]}-{chemical_symbols[j]}"] = np.round(gp / len(sel), 5).tolist()
    return out


def step_md(ctx, atoms, p, kind, vac, d, ensemble="nvt", analyses=()):
    from ase.md.velocitydistribution import MaxwellBoltzmannDistribution, Stationary, ZeroRotation

    sc = parse_supercell(p.get("supercell", "1x1x1"))
    if sc not in ("auto", (1, 1, 1)) and is_periodic(atoms):
        atoms = atoms.repeat(sc)
    ctx.prep(atoms)
    start = atoms.copy()                                                        # molecules and framework are recognised here, before the atoms move
    T = float(p.get("temperature_k", 300.0))
    keep = str(p.get("velocities", "continue")) == "continue" and ctx.has_md_velocities and np.abs(atoms.get_momenta()).sum() > 0
    if not keep:
        MaxwellBoltzmannDistribution(atoms, temperature_K=T)
        Stationary(atoms)
        if kind == "molecule":
            ZeroRotation(atoms)
    md_warnings = []
    try:
        dyn, name = _md_dynamics(atoms, ensemble, p, kind, vac)
    except NotImplementedError:
        # ASE's Nose-Hoover/MTK integrators refuse fixed atoms: fall back to an
        # integrator that accepts constraints, and say so.
        fb = dict(p)
        if ensemble == "npt":
            fb["barostat"] = "berendsen_aniso"
        else:
            fb["thermostat"] = "bussi" if "msd" in analyses else "langevin"           # friction would slow the diffusion
        dyn, name = _md_dynamics(atoms, ensemble, fb, kind, vac)
        md_warnings.append(L(f"Sabit atomlar olduğu için {name} kullanıldı.", f"{name} used because the structure has fixed atoms."))
    steps = int(float(p.get("steps", 2000)))
    every = max(1, int(float(p.get("traj_interval", 10))))
    dt_fs = float(p.get("timestep_fs", 1.0))
    traj = d / f"{ensemble}_trajectory.extxyz"
    d.mkdir(parents=True, exist_ok=True)
    if traj.exists():
        traj.unlink()
    rec = {"time_fs": [], "temperature_k": [], "epot_ev_atom": [], "etot_ev_atom": [], "volume_a3": [], "pressure_bar": []}
    frames, frame_atoms = [], []
    n = len(atoms)
    log_every = max(every, steps // 50)
    periodic = is_periodic(atoms)
    stress_ok = periodic and ctx.caps.get("stress", True)

    def cb():
        step = dyn.nsteps
        if step % every:
            return
        ep = float(atoms.get_potential_energy()) / n
        ek = float(atoms.get_kinetic_energy()) / n
        rec["time_fs"].append(round(step * dt_fs, 3))
        rec["temperature_k"].append(round(float(atoms.get_temperature()), 3))
        rec["epot_ev_atom"].append(round(ep, 7))
        rec["etot_ev_atom"].append(round(ep + ek, 7))
        rec["volume_a3"].append(round(float(atoms.get_volume()), 4) if periodic else 0.0)
        if stress_ok:
            try:
                s = atoms.get_stress(voigt=True, include_ideal_gas=True)
                rec["pressure_bar"].append(round(float(-s[:3].mean() / units.bar), 2))
            except Exception:
                pass
        frames.append(atoms.get_positions().copy())
        a = atoms.copy()
        a.calc = None
        a.info["time_fs"] = round(step * dt_fs, 3)                     # the analysis window reads the time from here
        frame_atoms.append(a)
        write(str(traj), a, append=True)
        if step % log_every == 0:
            log(f"[MD {ensemble.upper()} {step}/{steps}] T={rec['temperature_k'][-1]:.1f} K | Epot={ep:.5f} eV/atom"
                + (f" | V={rec['volume_a3'][-1]:.2f} A^3" if periodic and ensemble == "npt" else ""))

    log(f"[MD] {ensemble.upper()} {name}, T={T} K, {steps} steps x {dt_fs} fs, {n} atoms")
    dyn.attach(cb, interval=1)  # ASE also calls observers at step 0
    live_start("md", atoms)
    dyn.attach(lambda: live_frame(atoms, lambda: {
        "step": int(dyn.nsteps), "steps": steps, "time_fs": dyn.nsteps * dt_fs, "temperature_k": float(atoms.get_temperature()),
        "energy_ev": float(atoms.get_potential_energy())}), interval=1)
    dyn.run(steps)
    ctx.has_md_velocities = True
    nf = len(rec["time_fs"])
    k0 = int(float(p.get("equil_fraction", 0.5)) * nf)
    prod = slice(k0, None)
    T_arr = np.array(rec["temperature_k"][prod]) if nf else np.array([0.0])
    res = {"thermostat": name, "steps": steps, "natoms": n,
           "avg_temperature_k": round(float(T_arr.mean()), 2), "std_temperature_k": round(float(T_arr.std()), 2),
           "avg_epot_ev_atom": round(float(np.mean(rec["epot_ev_atom"][prod])), 6) if nf else None}
    if ensemble == "nve" and not keep and T > 0 and abs(T_arr.mean() / T - 1) > 0.15:
        md_warnings.append(L(f"Ortalama sıcaklık {T_arr.mean():.0f} K, istenen {T:.0f} K: NVE'de sıcaklık denetlenmez; gevşemiş yapıda verilen kinetik enerjinin "
                             "yarısı potansiyel enerjiye geçer. Önce NVT ile dengeleyin.",
                             f"The mean temperature is {T_arr.mean():.0f} K, not {T:.0f} K: NVE does not control it, and in a relaxed structure half of the kinetic "
                             "energy given turns into potential energy. Equilibrate with NVT first."))
    if ensemble == "nve" and nf > 2:
        t_ps = np.array(rec["time_fs"]) / 1000.0
        res["energy_drift_ev_atom_ps"] = float(f"{np.polyfit(t_ps, rec['etot_ev_atom'], 1)[0]:.4e}")
    if periodic:
        V = np.array(rec["volume_a3"][prod])
        mass_g = float(atoms.get_masses().sum()) * 1.66053906660e-24
        res["avg_volume_a3"] = round(float(V.mean()), 4)
        res["avg_density_g_cm3"] = round(mass_g / (float(V.mean()) * 1e-24), 5)
        if rec["pressure_bar"]:
            res["avg_pressure_bar"] = round(float(np.mean(rec["pressure_bar"][prod])), 2)
    series = {k: decimate(v) for k, v in rec.items() if v}
    res["series"] = series
    if "msd" in analyses:
        res["msd"] = _msd(frames[k0:], rec["time_fs"][k0:], atoms.get_chemical_symbols(), p, kind, vac, start)
        md_warnings += msd_check(res["msd"], p, name, rec["volume_a3"][k0:] if ensemble == "npt" else None)
        broken = molecules_intact(start, frames[k0:], res["msd"])
        if broken:
            md_warnings.append(L(f"Koşu sırasında bazı moleküllerin bağı açıldı ({', '.join(broken)}): kütle merkezi MSD'si ve D bu moleküller için anlamlı değildir.",
                                 f"Bonds of some molecules opened during the run ({', '.join(broken)}): the centre-of-mass MSD and D have no meaning for them."))
        for who, D_ in msd_main(res["msd"]):
            log(f"[MSD] D{f' ({who})' if who else ''} = {D_:.3e} cm^2/s")
    if "rdf" in analyses:
        res["rdf"] = _rdf(frame_atoms[k0:] or frame_atoms, p, start)
        if res["rdf"].get("left_out"):
            md_warnings.append(L(f"RDF'te 10 çift hesaplandı, {len(res['rdf']['left_out'])} çift hesaplanmadı ({', '.join(res['rdf']['left_out'])}). İstediğiniz çiftleri MD ayarlarında yazın.",
                                 f"10 pairs were computed for the RDF, {len(res['rdf']['left_out'])} were not ({', '.join(res['rdf']['left_out'])}). Enter the pairs you want in the MD settings."))
    files = [str(traj)] + save_structure(atoms, d, f"{ensemble}_last_frame")
    return dict(results=res, files=files, out_atoms=atoms, warnings=md_warnings)


def fixed_that_move(IS, FS, fixed, tol=0.1):
    """Fixed atoms whose places differ by more than ``tol`` Å between the two ends of a path (nearest image)."""
    if not fixed:
        return []
    dd = FS.positions - IS.positions
    if is_periodic(IS):
        fr = dd @ np.linalg.inv(IS.cell.array)
        dd = (fr - np.round(fr)) @ IS.cell.array
    return [int(i) for i in fixed if np.linalg.norm(dd[i]) > tol]


def step_neb(ctx, atoms, p, kind, vac, d):
    from ase.mep import NEB
    from ase.mep.neb import NEBOptimizer, NEBTools

    fs_path = str(p.get("final_file", "")).strip()
    if not fs_path or not Path(fs_path).exists():
        raise FileNotFoundError(L("Bitiş yapısı (FS) dosyası bulunamadı.", "Final-structure (FS) file not found."))
    is_path = str(p.get("initial_file", "") or "").strip()
    if is_path:                                  # chosen by hand, in place of the loaded / previous structure
        if not Path(is_path).exists():
            raise FileNotFoundError(L("Başlangıç yapısı (IS) dosyası bulunamadı.", "Initial-structure (IS) file not found."))
        IS = read(is_path)
        IS = IS[0] if isinstance(IS, list) else IS
        kind, vac = detect_kind(IS)
        log(L(f"[NEB] Başlangıç yapısı dosyadan: {Path(is_path).name}", f"[NEB] Initial structure from the file {Path(is_path).name}"))
    else:
        IS = atoms.copy()
    FS = read(fs_path)
    FS = FS[0] if isinstance(FS, list) else FS
    if len(FS) != len(IS) or FS.get_chemical_symbols() != IS.get_chemical_symbols():
        raise ValueError(L("Başlangıç ve bitiş yapılarında atom sayısı ya da sırası farklı.",
                           "Initial and final structures differ in atom count or order."))
    if is_periodic(IS):
        FS.set_cell(IS.cell)
        FS.pbc = IS.pbc
    fixed = apply_fix(IS, p.get("fix", "auto"), p.get("fix_value", "2"), kind, vac if vac is not None else 2)
    FS.set_constraint(FixAtoms(indices=fixed) if fixed else None)
    if len(fixed) == len(IS):
        raise ValueError(L("Bütün atomlar sabit: geçiş yolu aranamaz.", "All atoms are fixed: there is no path to look for."))
    moved_fixed = fixed_that_move(IS, FS, fixed)
    ctx.prep(IS)
    ctx.prep(FS)
    if str(p.get("relax_endpoints", True)).lower() in ("true", "1"):
        ef = float(p.get("endpoint_fmax", 0.02))
        log(L("[NEB] Uç yapılar optimize ediliyor...", "[NEB] Optimising endpoints..."))
        run_optimizer(IS, "BFGS", ef, 500)
        run_optimizer(FS, "BFGS", ef, 500)
    dd = FS.positions - IS.positions
    if is_periodic(IS):
        fr = dd @ np.linalg.inv(IS.cell.array)
        dd = (fr - np.round(fr)) @ IS.cell.array
    if float(np.linalg.norm(dd, axis=1).max()) < 0.1:
        raise ValueError(L("Başlangıç ve bitiş yapıları aynı (en büyük fark 0,1 Å'dan küçük): gevşetme ikisini aynı minimuma götürmüş olabilir. NEB yolu yok.",
                           "The initial and final structures are the same (largest difference below 0.1 Å): relaxing may have taken both to one minimum. There is no path."))
    n = int(float(p.get("n_images", 7)))
    guess_path = str(p.get("ts_guess_file", "") or "").strip()
    method = str(p.get("interpolation", "idpp"))
    mic = is_periodic(IS)

    def _copy(a):
        c = a.copy()
        c.set_constraint(FixAtoms(indices=fixed) if fixed else None)
        return c

    if guess_path and Path(guess_path).exists():
        TS0 = read(guess_path)
        TS0 = TS0[0] if isinstance(TS0, list) else TS0
        n1 = max(0, (n - 1) // 2)
        n2 = max(0, n - 1 - n1)
        seg1 = [_copy(IS)] + [_copy(IS) for _ in range(n1)] + [_copy(TS0)]
        seg2 = [_copy(TS0)] + [_copy(IS) for _ in range(n2)] + [_copy(FS)]
        NEB(seg1).interpolate(method=method, mic=mic, apply_constraint=False)
        NEB(seg2).interpolate(method=method, mic=mic, apply_constraint=False)
        images = [IS] + seg1[1:] + seg2[1:-1] + [FS]
    else:
        images = [IS] + [_copy(IS) for _ in range(n)] + [FS]
        NEB(images).interpolate(method=method, mic=mic, apply_constraint=False)
    for im in images:
        ctx.prep(im)
    mode = str(p.get("method", "ci"))
    neb = NEB(images, k=float(p.get("k", 0.1)), climb=(mode == "ci"), method=str(p.get("tangent", "improvedtangent")),
              allow_shared_calculator=True, remove_rotation_and_translation=(kind == "molecule"))
    oname = str(p.get("optimizer", "FIRE"))
    fmax = float(p.get("fmax", 0.05))
    steps = int(float(p.get("steps", 500)))

    def make_opt():
        if oname == "ODE":
            return NEBOptimizer(neb, method="ODE", logfile=None)
        return OPTIMIZERS.get(oname, FIRE)(neb, logfile=None)

    def live_band(opt):
        """The highest image of the band: the path's present guess of the transition state."""
        if LIVE["dir"] is None or time.time() < LIVE["next"]:
            return
        es = [float(im.get_potential_energy()) for im in images]
        k = int(np.argmax(es[1:-1]) + 1) if len(es) > 2 else 0
        live_frame(images[k], lambda: {"step": int(opt.nsteps), "image": k, "images": len(images) - 2, "energy_ev": es[k], "barrier_ev": max(es) - es[0]})

    def progress(opt):
        def _cb():
            live_band(opt)
            if opt.nsteps % 10 == 0:
                try:
                    es = [im.get_potential_energy() for im in images]
                    log(f"[NEB step {opt.nsteps}] barrier ~ {max(es) - es[0]:.3f} eV")
                except Exception:
                    pass
        return _cb

    log(f"[NEB] {len(images) - 2} images, {method} interpolation, method={mode}, optimizer={oname}, fmax={fmax}")
    conv = False
    live_start("neb", images[0])
    if mode == "neb_then_ci":
        opt = make_opt()
        opt.attach(progress(opt), interval=1)
        opt.run(fmax=max(fmax * 3, 0.1), steps=steps)
        neb.climb = True
    opt = make_opt()
    opt.attach(progress(opt), interval=1)
    conv = bool(opt.run(fmax=fmax, steps=steps))
    E = np.array([float(im.get_potential_energy()) for im in images])
    Erel = E - E[0]
    ts = int(np.argmax(Erel[1:-1]) + 1) if len(images) > 2 else 0
    nt = NEBTools(images)
    try:
        s, Ef, sfit, efit, _ = nt.get_fit()
        path = dict(path_a=np.round(s, 4).tolist(), fit_path_a=np.round(sfit, 4).tolist(), fit_energy_ev=np.round(efit, 5).tolist())
    except Exception:
        path = {}
    res = dict(energies_ev=np.round(Erel, 5).tolist(), barrier_forward_ev=round(float(Erel.max()), 4),
               barrier_backward_ev=round(float(Erel.max() - Erel[-1]), 4), reaction_energy_ev=round(float(Erel[-1]), 4),
               ts_image=ts, n_images=len(images) - 2, converged=conv, method=mode, n_fixed=len(fixed), **path)
    if is_path:
        res["initial_file"] = Path(is_path).name
    d.mkdir(parents=True, exist_ok=True)
    band = d / "neb_images.extxyz"
    for i, im in enumerate(images):
        a = im.copy()
        a.calc = None
        write(str(band), a, append=i > 0)
    files = [str(band)] + save_structure(images[ts], d, "transition_state")
    warnings = []
    if not conv:
        warnings.append(L(f"NEB {steps} adımda yakınsamadı.", f"NEB did not converge in {steps} steps."))
    if moved_fixed:
        nos = ", ".join(str(i + 1) for i in moved_fixed[:8])
        warnings.append(L(f"Sabit atomların yeri iki uçta farklı (atom {nos}): ara görüntülerde zorla kaydırıldılar, bariyer yanlış olabilir.",
                          f"Fixed atoms sit in different places at the two ends (atom {nos}): they were pushed along in the images, the barrier can be wrong."))
    if 0 < ts < len(images) - 1:
        tangent = images[ts + 1].get_positions() - images[ts - 1].get_positions()
        nrm = np.linalg.norm(tangent)
        ctx.neb_tangent = tangent / nrm if nrm > 0 else None
    if str(p.get("ts_freq_check", True)).lower() in ("true", "1"):
        chk = _freq_check(ctx, images[ts], d)
        res["ts_check"] = chk
        if chk["n_imag"] != 1:
            warnings.append(L(f"TS'de {chk['n_imag']} sanal frekans var (beklenen 1).",
                              f"{chk['n_imag']} imaginary frequencies at the TS (expected 1)."))
    log(f"[NEB] Ea(forward) = {res['barrier_forward_ev']:.3f} eV, dE = {res['reaction_energy_ev']:.3f} eV, converged={conv}")
    out = images[ts].copy()
    return dict(results=res, files=files, out_atoms=out, warnings=warnings)


def step_ts(ctx, atoms, p, kind, vac, d):
    from ase.mep import DimerControl, MinModeAtoms, MinModeTranslate

    gpath = str(p.get("guess_file", "") or "").strip()
    if gpath and Path(gpath).exists():
        g = read(gpath)
        atoms = g[0] if isinstance(g, list) else g
    ctx.prep(atoms)
    fixed = apply_fix(atoms, p.get("fix", "auto"), p.get("fix_value", "2"), kind, vac if vac is not None else 2)
    mask = [i not in set(fixed) for i in range(len(atoms))]
    disp_len = float(p.get("displacement", 0.05))
    if ctx.neb_tangent is not None and ctx.neb_tangent.shape == atoms.positions.shape:
        vec = ctx.neb_tangent.copy()
        src = "NEB"
    else:
        rng = np.random.default_rng(7)
        vec = rng.normal(size=atoms.positions.shape)
        src = "random"
    vec[~np.array(mask)] = 0.0
    nrm = np.abs(vec).max()
    vec = vec / nrm * disp_len if nrm > 0 else vec
    control = DimerControl(initial_eigenmode_method="displacement", displacement_method="vector", logfile=None, mask=mask)
    dimer = MinModeAtoms(atoms, control)
    dimer.displace(displacement_vector=vec)
    opt = MinModeTranslate(dimer, logfile=None)
    log(f"[TS] dimer search, initial mode from {src}")
    live_start("ts", atoms)
    opt.attach(lambda: live_frame(atoms, lambda: {"step": int(opt.nsteps), "energy_ev": float(atoms.get_potential_energy())}), interval=1)
    conv = bool(opt.run(fmax=float(p.get("fmax", 0.02)), steps=int(float(p.get("steps", 500)))))
    res = dict(energy_ev=round(float(atoms.get_potential_energy()), 6), fmax_ev_a=round(max_force(atoms), 5),
               converged=conv, initial_mode=src)
    try:
        res["curvature"] = round(float(dimer.get_curvature()), 5)
    except Exception:
        pass
    warnings = [] if conv else [L("Dimer araması yakınsamadı.", "Dimer search did not converge.")]
    if str(p.get("ts_freq_check", True)).lower() in ("true", "1"):
        chk = _freq_check(ctx, atoms, d)
        res["ts_check"] = chk
        if chk["n_imag"] != 1:
            warnings.append(L(f"TS'de {chk['n_imag']} sanal frekans var (beklenen 1).",
                              f"{chk['n_imag']} imaginary frequencies at the TS (expected 1)."))
    out = atoms.copy()
    out.set_constraint(FixAtoms(indices=fixed) if fixed else None)
    return dict(results=res, files=save_structure(atoms, d, "transition_state"), out_atoms=out, warnings=warnings)


# ---- surfaces, adsorption, defects ----------------------------------------------------

GAS_BIND = {"CO": "C", "OH": "O", "H2O": "O", "NH3": "N", "CH4": "C", "CO2": "C", "N2": "N", "H2": "H", "O2": "O", "H2S": "S"}
REF_RECIPES = {
    "H": {"H2": 0.5}, "O": {"H2O": 1.0, "H2": -1.0}, "OH": {"H2O": 1.0, "H2": -0.5}, "N": {"N2": 0.5},
    "C": {"CH4": 1.0, "H2": -2.0}, "S": {"H2S": 1.0, "H2": -1.0},
}


def build_slab(bulk_atoms, hkl, layers, vacuum, repeat=(1, 1)):
    from ase.build import surface

    # periodic=False: with periodic=True ASE 3.30 folds an atom at z = -1e-17 to the top of the slab without the sideways part of the
    # stacking vector, so now and then an atom of the bottom layer landed in a wrong place on the top one (stage 70)
    slab = surface(bulk_atoms, tuple(int(x) for x in hkl), int(layers), vacuum=float(vacuum) / 2.0, periodic=False)
    if tuple(repeat) != (1, 1):
        slab = slab.repeat((int(repeat[0]), int(repeat[1]), 1))
    slab.pbc = True
    return slab


def gas_molecule(name):
    from ase.build import molecule

    if name in ("H", "O", "N", "C", "S"):
        a = Atoms(name)
    else:
        a = molecule(name)
    a.center(vacuum=7.5)
    a.pbc = True
    return a


def gas_energy(ctx, name):
    if name in ctx.gas_cache:
        return ctx.gas_cache[name]
    m = gas_molecule(name)
    ctx.prep(m, neutral=True)
    if len(m) > 1:
        run_optimizer(m, "BFGS", 0.01, 300)
    e = float(m.get_potential_energy())
    log(f"[REF] {name}(g): E = {e:.5f} eV")
    ctx.gas_cache[name] = e
    ctx.gas_geom[name] = m.copy()
    return e


def reference_energy(ctx, ads_name, ads_atoms, p):
    if str(p.get("reference", "auto")) == "custom":
        return float(p.get("ref_energy", 0.0)), L("kendi değeriniz", "your value")
    if ads_name in REF_RECIPES:
        recipe = REF_RECIPES[ads_name]
        e = sum(c * gas_energy(ctx, m) for m, c in recipe.items())
        for m, c in recipe.items():
            ctx.eb.term("ads", ctx.gas_geom.get(m), -c)
        txt = " ".join(f"{'+' if c > 0 else '-'} {abs(c):g}·E({m})" for m, c in recipe.items()).lstrip("+ ")
        return e, txt
    if ads_name == "file":
        m = ads_atoms.copy()
        m.center(vacuum=7.5)
        m.pbc = True
        ctx.prep(m, neutral=True)
        run_optimizer(m, "BFGS", 0.01, 300)
        ctx.eb.term("ads", m, -1.0)
        return float(m.get_potential_energy()), L("adsorbat (gaz fazı)", "adsorbate (gas phase)")
    e = gas_energy(ctx, ads_name)
    ctx.eb.term("ads", ctx.gas_geom.get(ads_name), -1.0)
    return e, f"E({ads_name})"


def make_adsorbate(name, p):
    if name == "file":
        a = read(str(p.get("adsorbate_file")))
        a = a[0] if isinstance(a, list) else a
        bind = int(np.argmin(a.positions[:, 2]))
    elif name in ("H", "O", "N", "C", "S"):
        return Atoms(name, positions=[[0, 0, 0]]), 0
    else:
        from ase.build import molecule
        a = molecule(name)
        el = GAS_BIND.get(name)
        bind = a.get_chemical_symbols().index(el) if el in a.get_chemical_symbols() else 0
    a = a.copy()
    a.positions -= a.positions[bind]
    others = [i for i in range(len(a)) if i != bind]
    if others:
        v = a.positions[others].mean(axis=0)
        if name == "CO2":
            axis = a.positions[others[0]] - a.positions[others[-1]]
            if np.linalg.norm(axis) > 1e-6:
                a.rotate(axis, "x", center=(0, 0, 0))
        elif np.linalg.norm(v) > 1e-6:
            a.rotate(v, "z", center=(0, 0, 0))
    a.set_constraint()
    return a, bind


def find_sites(slab, site_types="all", max_sites=6, axis=2):
    from scipy.spatial import Delaunay

    z = slab.positions[:, axis]
    top = np.where(z > z.max() - 1.0)[0]
    groups = layer_groups(z)
    second = groups[-2] if len(groups) >= 2 else []
    cell2 = slab.cell.array[:2, :2]
    inv = np.linalg.inv(cell2.T)
    pts, owner = [], []
    for i in top:
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                pts.append(slab.positions[i, :2] + a * cell2[0] + b * cell2[1])
                owner.append(int(i))
    pts = np.array(pts)
    if len(top) == 1:
        dmin = float(min(np.linalg.norm(cell2[0]), np.linalg.norm(cell2[1])))
    else:
        dd = np.linalg.norm(pts[:, None, :] - pts[None, :, :], axis=2)
        dd[dd < 1e-6] = np.inf
        dmin = float(dd.min())
    cut = 1.25 * dmin
    syms = slab.get_chemical_symbols()

    def inside(xy):
        f = inv @ xy
        return np.all(f >= -1e-6) and np.all(f < 1 - 1e-6)

    def wrap(xy):
        f = (inv @ xy) % 1.0
        return cell2.T @ f

    cands = []
    for i in top:
        cands.append(("top", "", slab.positions[i, :2].copy(), (syms[i],), [int(i)]))
    n_pts = len(pts)
    for u in range(n_pts):
        for v in range(u + 1, n_pts):
            if np.linalg.norm(pts[u] - pts[v]) < cut:
                mid = 0.5 * (pts[u] + pts[v])
                if inside(mid):
                    cands.append(("bridge", "", mid, tuple(sorted((syms[owner[u]], syms[owner[v]]))), [owner[u], owner[v]]))
    if n_pts >= 3:
        try:
            tri = Delaunay(pts)
            for simplex in tri.simplices:
                P = pts[simplex]
                if max(np.linalg.norm(P[0] - P[1]), np.linalg.norm(P[1] - P[2]), np.linalg.norm(P[0] - P[2])) < cut:
                    c = P.mean(axis=0)
                    if inside(c):
                        sub = "fcc"
                        for j in second:
                            for a in (-1, 0, 1):
                                for b in (-1, 0, 1):
                                    if np.linalg.norm(slab.positions[j, :2] + a * cell2[0] + b * cell2[1] - c) < 0.6:
                                        sub = "hcp"
                        cands.append(("hollow", sub, c, tuple(sorted(syms[owner[k]] for k in simplex)), [owner[k] for k in simplex]))
        except Exception:
            pass
    want = ("top", "bridge", "hollow") if site_types == "all" else (site_types,)
    chosen, seen_sig, seen_xy = [], set(), []
    for typ in ("top", "bridge", "hollow"):
        if typ not in want:
            continue
        for t, sub, xy, els, near in cands:
            if t != typ:
                continue
            sig = (t, sub, els)
            if sig in seen_sig:
                continue
            w = wrap(xy)
            if any(np.linalg.norm(w - s) < 0.5 for s in seen_xy):
                continue
            seen_sig.add(sig)
            seen_xy.append(w)
            ztop = float(max(slab.positions[k, axis] for k in near))
            label = f"{t}{('-' + sub) if sub else ''} ({'-'.join(els)})"
            chosen.append({"type": t, "label": label, "xy": w, "z_top": ztop})
            if len(chosen) >= max_sites:
                return chosen
    return chosen


def step_ads(ctx, atoms, p, kind, vac, d):
    hkl_c = hkl_says = None
    if kind == "bulk":
        slab = build_slab(atoms, parse_hkl(p.get("hkl", "1,1,1")), int(float(p.get("layers", 4))),
                          float(p.get("vacuum_a", 12.0)), parse_supercell(p.get("repeat", "2x2"), dims=2))
        log(f"[ADS] slab built from bulk: {len(slab)} atoms")
        hkl_c, hkl_says = hkl_note(atoms, parse_hkl(p.get("hkl", "1,1,1")))
        skind = "slab"
    else:
        slab = atoms.copy()
        skind = kind
    if skind != "slab":
        raise ValueError(L("Adsorpsiyon bir yüzey (slab) ister.", "Adsorption needs a slab."))
    ctx.prep(slab)
    fixed = apply_fix(slab, p.get("fix", "auto"), p.get("fix_value", "2"), "slab", 2)
    fmax = float(p.get("fmax", 0.03))
    steps = int(float(p.get("steps", 400)))
    log(L("[ADS] Temiz yüzey gevşetiliyor...", "[ADS] Relaxing the clean slab..."))
    run_optimizer(slab, "BFGS", fmax, steps)
    e_slab = float(slab.get_potential_energy())
    name = str(p.get("adsorbate", "O"))
    ads, bind = make_adsorbate(name, p)
    e_ref, ref_txt = reference_energy(ctx, name, ads, p)
    wanted = [w.strip() for w in str(p.get("selected_sites", "") or "").split(";") if w.strip()]
    site_warn = []
    if wanted:
        found = find_sites(slab, "all", 200)
        sites = [s for s in found if s["label"] in wanted]
        missing = [w for w in wanted if w not in [s["label"] for s in sites]]
        if missing:
            site_warn.append(L("Seçilen bazı siteler gevşetilmiş yüzeyde bulunamadı: ", "Some chosen sites were not found on the relaxed slab: ")
                             + ", ".join(missing))
        if not sites:
            sites = find_sites(slab, str(p.get("site_types", "all")), int(float(p.get("max_sites", 6))))
    else:
        sites = find_sites(slab, str(p.get("site_types", "all")), int(float(p.get("max_sites", 6))))
    if not sites:
        raise ValueError(L("Yüzeyde site bulunamadı.", "No surface sites found."))
    h = float(p.get("height_a", 2.0))
    rows = []
    best = None
    d.mkdir(parents=True, exist_ok=True)
    for k, s in enumerate(sites):
        conf = slab.copy()
        a = ads.copy()
        a.positions += np.array([s["xy"][0], s["xy"][1], s["z_top"] + h])
        conf += a
        conf.set_constraint(FixAtoms(indices=fixed) if fixed else None)
        ctx.prep(conf)
        conv, n = run_optimizer(conf, "BFGS", fmax, steps)
        e = float(conf.get_potential_energy())
        eads = e - e_slab - e_ref
        bpos = conf.positions[len(slab) + bind]
        moved = float(np.linalg.norm(bpos[:2] - s["xy"]))
        fname = d / f"site_{k + 1:02d}_{s['type']}.extxyz"
        cc = conf.copy()
        cc.calc = None
        write(str(fname), cc)
        row = {"site": s["label"], "type": s["type"], "e_ads_ev": round(eads, 4), "e_total_ev": round(e, 5),
               "height_a": round(float(bpos[2] - s["z_top"]), 3), "lateral_shift_a": round(moved, 3),
               "converged": conv, "file": str(fname)}
        rows.append(row)
        log(f"[ADS {k + 1}/{len(sites)}] {s['label']}: E_ads = {eads:.3f} eV" + (" (moved)" if moved > 1.0 else ""))
        if best is None or eads < best[0]:
            best = (eads, conf, k)
    rows_sorted = sorted(rows, key=lambda r: r["e_ads_ev"])
    eb, conf_b, kb = best
    ctx.eb.term("ads", conf_b, 1.0)
    ctx.eb.term("ads", slab, -1.0)
    ctx.ads_indices = list(range(len(slab), len(conf_b)))
    res = dict(adsorbate=name, reference=ref_txt, e_slab_ev=round(e_slab, 5), e_ref_ev=round(e_ref, 5),
               sites=rows_sorted, best_site=rows[kb]["site"], best_e_ads_ev=round(eb, 4), n_sites=len(rows),
               slab_natoms=len(slab), **({"hkl_conventional": list(hkl_c)} if hkl_c else {}))
    warnings = ([hkl_says] if hkl_says else []) + list(site_warn)
    if any(r["lateral_shift_a"] > 1.0 for r in rows):
        warnings.append(L("Bazı adsorbatlar başka bir siteye kaydı (yanal kayma > 1 Å).",
                          "Some adsorbates moved to another site (lateral shift > 1 Å)."))
    if not rows[kb]["converged"]:
        warnings.append(L("En kararlı sitede gevşetme yakınsamadı; E_ads kesin değil.", "The relaxation of the most stable site did not converge; E_ads is not final."))
    if rows[kb]["height_a"] > 3.5:
        warnings.append(L(f"En kararlı durumda adsorbat yüzeyden {rows[kb]['height_a']:.1f} Å uzakta: tutunmamış olabilir.",
                          f"In the most stable case the adsorbate is {rows[kb]['height_a']:.1f} Å above the surface: it may not be adsorbed."))
    if name == "O2":
        warnings.append(L("O₂ referansı (üçlü durum) MLIP'lerde zayıf tanımlanabilir.", "The O₂ (triplet) reference may be poorly described by MLIPs."))
    files = save_structure(conf_b, d, "best_adsorption") + save_structure(slab, d, "clean_slab", poscar=False)
    out = conf_b.copy()
    return dict(results=res, files=files, out_atoms=out, warnings=warnings)


def _composition(atoms):
    from collections import Counter
    return Counter(atoms.get_chemical_symbols())


def step_surf(ctx, atoms, p, kind, vac, d):
    fmax = float(p.get("fmax", 0.03))
    hkl_c = hkl_says = None
    if kind == "bulk":
        bulk_at = atoms.copy()
        ctx.prep(bulk_at)
        if str(p.get("relax_slab", True)).lower() in ("true", "1"):
            # the slab's atoms are relaxed below: with an unrelaxed bulk part of the bulk's own relaxation would count as surface energy
            run_optimizer(bulk_at, "BFGS", fmax, 500)
        slab = build_slab(bulk_at, parse_hkl(p.get("hkl", "1,1,1")), int(float(p.get("layers", 6))), float(p.get("vacuum_a", 12.0)))
        hkl_c, hkl_says = hkl_note(atoms, parse_hkl(p.get("hkl", "1,1,1")))
    elif kind == "slab":
        bp = str(p.get("bulk_file", "")).strip()
        if not bp or not Path(bp).exists():
            raise FileNotFoundError(L("Kristal (bulk) referans dosyası bulunamadı.", "Bulk reference file not found."))
        b = read(bp)
        bulk_at = b[0] if isinstance(b, list) else b
        ctx.prep(bulk_at)
        log(L("[SURF] Kristal referans gevşetiliyor...", "[SURF] Relaxing the bulk reference..."))
        run_optimizer(CellFilter(bulk_at), "BFGS", fmax, 500)
        slab = atoms.copy()
    else:
        raise ValueError(L("Yüzey enerjisi periyodik bir yapı ister.", "Surface energy needs a periodic structure."))
    e_bulk = float(bulk_at.get_potential_energy())
    cb, cs = _composition(bulk_at), _composition(slab)
    ratios = {el: cs.get(el, 0) / cb[el] for el in cb}
    r = list(ratios.values())[0]
    if set(cs) != set(cb) or any(abs(v - r) > 1e-6 for v in ratios.values()):
        raise ValueError(L("Yüzey stokiyometrik değil; yüzey enerjisi tanımsız.", "The slab is not stoichiometric; surface energy is undefined."))
    ctx.prep(slab)
    slab.set_constraint()
    warnings = [hkl_says] if hkl_says else []
    if str(p.get("relax_slab", True)).lower() in ("true", "1") and not run_optimizer(slab, "BFGS", fmax, 500)[0]:
        warnings.append(L("Yüzey gevşetmesi yakınsamadı; γ kesin değil.", "The slab relaxation did not converge; γ is not final."))
    e_slab = float(slab.get_potential_energy())
    area = float(np.linalg.norm(np.cross(slab.cell[0], slab.cell[1])))
    gamma = (e_slab - r * e_bulk) / (2.0 * area)
    ctx.eb.term("surf", slab, EV_A2_TO_J_M2 / (2.0 * area))
    ctx.eb.term("surf", bulk_at, -r * EV_A2_TO_J_M2 / (2.0 * area))
    res = dict(gamma_j_m2=round(gamma * EV_A2_TO_J_M2, 4), gamma_ev_a2=round(gamma, 6), e_slab_ev=round(e_slab, 5),
               e_bulk_per_atom_ev=round(e_bulk / len(bulk_at), 6), area_a2=round(area, 4), slab_natoms=len(slab),
               n_bulk_units=round(r, 3), **({"hkl_conventional": list(hkl_c)} if hkl_c else {}))
    log(f"[SURF] gamma = {gamma * EV_A2_TO_J_M2:.3f} J/m^2")
    return dict(results=res, files=save_structure(slab, d, "slab"), out_atoms=None, warnings=warnings)


def elemental_mu(ctx, symbol):
    from ase.build import bulk as ase_bulk

    key = f"mu_{symbol}"
    if key in ctx.gas_cache:
        return ctx.gas_cache[key]
    if symbol in ("H", "N", "O", "F", "Cl"):
        m = gas_molecule(symbol + "2")
        ctx.prep(m, neutral=True)
        run_optimizer(m, "BFGS", 0.01, 300)
        mu, src = float(m.get_potential_energy()) / 2.0, f"½ E({symbol}₂)"
        ctx.gas_geom[key] = (m.copy(), 0.5)
    else:
        b = ase_bulk(symbol)
        ctx.prep(b)
        run_optimizer(CellFilter(b), "BFGS", 0.01, 300)
        mu, src = float(b.get_potential_energy()) / len(b), f"E({symbol}, bulk)/atom"
        ctx.gas_geom[key] = (b.copy(), 1.0 / len(b))
    ctx.gas_cache[key] = (mu, src)
    return mu, src


def step_vac(ctx, atoms, p, kind, vac, d):
    sc = parse_supercell(p.get("supercell", "1x1x1"))
    host = atoms.repeat(sc) if (sc not in ("auto", (1, 1, 1)) and is_periodic(atoms)) else atoms.copy()
    idx = int(float(p.get("index", 1))) - 1
    if not 0 <= idx < len(atoms):
        raise ValueError(L("Atom numarası geçersiz.", "Invalid atom number."))
    sym = host[idx].symbol
    relax = str(p.get("relax", True)).lower() in ("true", "1")
    fmax = float(p.get("fmax", 0.03))
    ctx.prep(host)
    if relax:
        run_optimizer(host, "BFGS", fmax, 500)
    e_perf = float(host.get_potential_energy())
    defect = host.copy()
    del defect[idx]
    ctx.prep(defect)
    if relax:
        run_optimizer(defect, "BFGS", fmax, 500)
    e_def = float(defect.get_potential_energy())
    if str(p.get("mu", "auto")) == "custom":
        mu, src = float(p.get("mu_value", 0.0)), L("kendi değeriniz", "your value")
    else:
        mu, src = elemental_mu(ctx, sym)
        g = ctx.gas_geom.get(f"mu_{sym}")
        if g is not None:
            ctx.eb.term("vac", g[0], g[1])
    ef = e_def - e_perf + mu
    ctx.eb.term("vac", defect, 1.0)
    ctx.eb.term("vac", host, -1.0)
    res = dict(removed_element=sym, removed_index=idx + 1, e_perfect_ev=round(e_perf, 5), e_defect_ev=round(e_def, 5),
               mu_ev=round(mu, 5), mu_source=src, e_vacancy_ev=round(ef, 4), host_natoms=len(host))
    log(f"[VAC] E_f({sym}) = {ef:.3f} eV")
    warnings = []
    if is_periodic(host) and kind != "molecule":
        hs = [h for i, h in enumerate(axis_heights(host.cell.array)) if not (kind == "slab" and i == (vac if vac is not None else 2))]
        if min(hs) < 8.0:
            warnings.append(L(f"Boşluğun en yakın görüntüsü {min(hs):.1f} Å uzakta: boşluklar etkileşir. En az 10 Å süper hücre kullanın.",
                              f"The nearest image of the vacancy is {min(hs):.1f} Å away: the vacancies interact. Use a supercell of at least 10 Å."))
    if sym == "O" and "O₂" in str(src):
        warnings.append(L("Oksijen kimyasal potansiyeli modelin ½ E(O₂) değeridir; PBE, O₂'yi fazla bağlar (yaklaşık 0,5 eV/O'ya varan hata). DFT düzeltmesiyle kıyaslayın.",
                          "The oxygen chemical potential is the model's ½ E(O₂); PBE overbinds O₂ (an error of up to about 0.5 eV per O). Compare with a corrected reference."))
    return dict(results=res, files=save_structure(defect, d, "vacancy"), out_atoms=None, warnings=warnings)


# ---------------------------------------------------------------------------
# Formation energy and energy above the convex hull (Workbench step "hull", plan stage 33)
# ---------------------------------------------------------------------------
# Every reference is computed with the same model as the structure, so the energies are on one scale. MLIP energies
# are raw (like the DFT data the model learned from): Materials Project's tabulated formation energies include
# empirical corrections (for O₂, for +U elements ...) and are not on this scale. Gas elements (H, N, O, F, Cl) use
# ½ E(X₂) of a molecule in a box.

HULL_STRUCT_EXT = (".cif", ".vasp", ".poscar", ".xyz", ".extxyz", ".traj", ".json")


def _comp(atoms):
    from collections import Counter
    c = Counter(atoms.get_chemical_symbols())
    n = sum(c.values())
    return {k: v / n for k, v in c.items()}, n


def hull_energy(target_frac, entries, elements):
    """Lowest energy per atom a mixture of ``entries`` reaches at the composition ``target_frac``.
    entries: [(name, {el: fraction}, e_per_atom)]. Returns (energy, [(name, atom fraction)]) or (None, [])."""
    from scipy.optimize import linprog
    if not entries:
        return None, []
    A = np.array([[e[1].get(el, 0.0) for e in entries] for el in elements])
    b = np.array([target_frac.get(el, 0.0) for el in elements])
    c = np.array([e[2] for e in entries])
    res = linprog(c, A_eq=A, b_eq=b, bounds=[(0, None)] * len(entries), method="highs")
    if not res.success:
        return None, []
    mix = [(entries[i][0], float(x)) for i, x in enumerate(res.x) if x > 1e-6]
    return float(res.fun), mix


def _hull_relax(ctx, atoms, fmax, steps, relax):
    ctx.prep(atoms, neutral=True)
    if relax:
        if is_periodic(atoms):
            run_optimizer(CellFilter(atoms), "BFGS", fmax, steps)
        else:
            run_optimizer(atoms, "BFGS", fmax, steps)
    return float(atoms.get_potential_energy())


def read_reference_folder(folder, elements):
    """Structures in ``folder`` whose elements are all in ``elements``. Returns (list of (name, atoms), skipped names)."""
    out, skipped = [], []
    if not folder:
        return out, skipped
    root = Path(folder)
    files = [root] if root.is_file() else sorted(f for f in root.iterdir() if f.is_file() and (
        f.suffix.lower() in HULL_STRUCT_EXT or f.name.upper().startswith(("POSCAR", "CONTCAR"))))
    for f in files:
        try:
            a = read(str(f))
        except Exception:
            skipped.append(f.name)
            continue
        if not set(a.get_chemical_symbols()) <= set(elements) or not is_periodic(a):
            skipped.append(f.name)
            continue
        out.append((f.stem, a))
    return out, skipped


def step_hull(ctx, atoms, p, kind, vac, d):
    fmax = float(p.get("fmax", 0.02))
    nsteps = int(float(p.get("steps", 500)))
    relax = str(p.get("relax", True)).lower() in ("true", "1")
    relax_refs = str(p.get("relax_refs", True)).lower() in ("true", "1")
    warns = []
    target = atoms.copy()
    e_t = _hull_relax(ctx, target, fmax, nsteps, relax)
    frac_t, n_t = _comp(target)
    elements = sorted(frac_t)
    e_t_atom = e_t / n_t
    log(f"[HULL] {target.get_chemical_formula()}: E = {e_t_atom:.5f} eV/atom")

    # references: built-in elements + the user's folder, every one with this model
    refs = []          # dict(name, formula, source, frac, n, e_atom, atoms)
    for el in elements:
        try:
            mu, src = elemental_mu(ctx, el)
            g = ctx.gas_geom.get(f"mu_{el}")
            gas = el in ("H", "N", "O", "F", "Cl")
            refs.append(dict(name=f"{el} (½ {el}₂)" if gas else el, formula=el, source="builtin", frac={el: 1.0},
                             n=len(g[0]) if g else 1, e_atom=float(mu), atoms=g[0] if g else None, gas=gas))
        except Exception as exc:
            log(f"[WARN] {el}: " + L(f"hazır element referansı yok ({exc})", f"no built-in element reference ({exc})"))
    skipped = []
    if str(p.get("refs", "elements")) == "folder":
        found, skipped = read_reference_folder(p.get("ref_dir", ""), elements)
        if not found:
            warns.append(L("Referans klasöründe bu elementlerden oluşan yapı bulunamadı.",
                           "No structure made of these elements was found in the reference folder."))
        for name, a in found:
            try:
                e = _hull_relax(ctx, a, fmax, nsteps, relax_refs)
            except Exception as exc:
                warns.append(L(f"{name} hesaplanamadı: {exc}", f"{name} could not be computed: {exc}"))
                continue
            fr, n = _comp(a)
            refs.append(dict(name=name, formula=a.get_chemical_formula(mode="reduce"), source="folder", frac=fr, n=n,
                             e_atom=e / n, atoms=a, gas=False))
            log(f"[HULL] {name} ({a.get_chemical_formula()}): E = {e / n:.5f} eV/atom")
        if skipped:
            warns.append(L("Başka element içerdiği ya da okunamadığı için atlanan dosyalar: ",
                           "Files skipped (other elements or unreadable): ") + ", ".join(skipped[:12]) + (" …" if len(skipped) > 12 else ""))
    mu = {}
    for el in elements:
        cands = [r for r in refs if r["frac"] == {el: 1.0}]
        if not cands:
            raise ValueError(L(f"{el} için element referansı yok: referans klasörüne {el} kristali koyun.",
                               f"No reference for element {el}: put a {el} crystal in the reference folder."))
        best = min(cands, key=lambda r: r["e_atom"])
        mu[el] = (best["e_atom"], best["name"], best)

    def form(frac, e_atom):
        return e_atom - sum(x * mu[el][0] for el, x in frac.items())

    entries = [(r["name"], r["frac"], r["e_atom"]) for r in refs]
    e_hull, mix = hull_energy(frac_t, entries, elements)
    if e_hull is None:
        raise ValueError(L("Dışbükey zarf kurulamadı.", "The convex hull could not be built."))
    e_decomp = e_t_atom - e_hull
    ref_rows = []
    for r in refs:
        others = [e for e in entries if e[0] != r["name"]] + [("target", frac_t, e_t_atom)]
        eh, _m = hull_energy(r["frac"], others, elements)
        ref_rows.append(dict(name=r["name"], formula=r["formula"], source=r["source"],
                             composition={k: round(v, 6) for k, v in r["frac"].items()},
                             e_per_atom_ev=round(r["e_atom"], 6), formation_energy_ev_atom=round(form(r["frac"], r["e_atom"]), 6),
                             # nothing else reaches this composition: it is a corner of the hull
                             e_above_hull_ev_atom=round(max(0.0, r["e_atom"] - eh), 6) if eh is not None else 0.0))
    ef = form(frac_t, e_t_atom)
    only_elements = not any(r["source"] != "builtin" and len(r["frac"]) > 1 for r in refs) and len(elements) > 1
    if only_elements:
        warns.append(L("Yalnız elementler referans: sonuç yalnız elementlere göre kararlılığı söyler. Rakip bileşikler "
                       "(ör. başka oksitler) için referans klasörü seçin.",
                       "Only the elements are references: the result only says whether it is stable against the "
                       "elements. Choose a reference folder with the competing compounds (e.g. other oxides)."))
    if any(r.get("gas") for r in refs):
        warns.append(L("Gaz elementleri (H, N, O, F, Cl) kutudaki molekülden alındı; Materials Project'in düzeltilmiş "
                       "oluşum enerjileriyle doğrudan karşılaştırmayın (MLIP enerjileri düzeltmesizdir).",
                       "Gas elements (H, N, O, F, Cl) come from a molecule in a box; do not compare directly with "
                       "Materials Project's corrected formation energies (MLIP energies carry no corrections)."))
    # error bars (stage 30): formation energy = E(target)/N - sum x_el E(ref_el)/n_el
    ctx.eb.term("hull", target, 1.0 / n_t)
    for el, x in frac_t.items():
        b = mu[el][2]
        if b.get("atoms") is not None:
            ctx.eb.term("hull", b["atoms"], -x / b["n"])
    res = dict(formula=target.get_chemical_formula(mode="reduce"), natoms=n_t, elements=elements,
               composition={k: round(v, 6) for k, v in frac_t.items()},
               e_per_atom_ev=round(e_t_atom, 6), formation_energy_ev_atom=round(ef, 5),
               e_above_hull_ev_atom=round(max(0.0, e_decomp), 5), decomposition_energy_ev_atom=round(e_decomp, 5),
               stable=bool(e_decomp <= 1e-6), decomposition=[dict(phase=n, fraction=round(x, 4)) for n, x in mix],
               mu={el: dict(e_per_atom_ev=round(v[0], 6), reference=v[1]) for el, v in mu.items()},
               references=ref_rows, n_folder_refs=sum(1 for r in refs if r["source"] == "folder"),
               skipped=skipped, only_elements=only_elements)
    log(f"[HULL] ΔH_f = {ef:.4f} eV/atom, E_hull = {max(0.0, e_decomp):.4f} eV/atom")
    return dict(results=res, files=save_structure(target, d, "hull_relaxed"), out_atoms=None, warnings=warns)


# ---------------------------------------------------------------------------
# Point-defect formation energy with chemical potentials (Workbench step "defect", plan stage 34)
# ---------------------------------------------------------------------------
# E_f = E(defect) − E(host) − Σ n_i μ_i, n_i = atoms of element i added (+) or removed (−), read from the two
# compositions, so vacancies, substitutions, interstitials, antisites and complexes are all the same sum. Neutral
# defects only: an MLIP has no electrons, so charged defects (and their Fermi-level dependence) need DFT.
# μ_i = μ_i° (element, same model) + Δμ_i. The host must be stable: Σ_i x_i Δμ_i = ΔH_f(host) per atom, Δμ_i ≤ 0,
# and, for every competing phase j in the reference folder, Σ_i x_ij Δμ_i ≤ ΔH_f(j). For each element the program
# finds its rich (largest Δμ) and poor (smallest Δμ) end of that region with a linear program.

def parse_mu_text(text):
    out = {}
    for part in str(text or "").replace(";", ",").split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = float(v.strip().replace(" ", ""))
    return out


def mu_limits(elements, host_frac, dh_host, phases):
    """{name: {el: Δμ}} for the rich and poor end of every element. phases: [(frac dict, ΔH_f per atom)]."""
    from scipy.optimize import linprog
    els = list(elements)
    n = len(els)
    if n == 1:
        return {L("saf element", "pure element"): {els[0]: 0.0}}, True
    A_eq = [[host_frac.get(e, 0.0) for e in els]]
    b_eq = [dh_host]
    A_ub = [[fr.get(e, 0.0) for e in els] for fr, _dh in phases]
    b_ub = [dh for _fr, dh in phases]
    bounds = [(None, 0.0)] * n
    out, ok = {}, True
    for i, el in enumerate(els):
        for sign, word in ((-1.0, L("zengin", "rich")), (1.0, L("fakir", "poor"))):
            c = np.zeros(n)
            c[i] = sign
            res = linprog(c, A_ub=A_ub or None, b_ub=b_ub or None, A_eq=A_eq, b_eq=b_eq, bounds=bounds, method="highs")
            if not res.success:
                ok = False
                continue
            point = {e: round(float(x), 6) for e, x in zip(els, res.x)}
            same = next((k for k, v in out.items() if v == point), None)
            if same is not None:                    # in a binary, A-rich is B-poor: one row, both names
                out[f"{same} / {el}-{word}"] = out.pop(same)
            else:
                out[f"{el}-{word}"] = point
    return out, ok


def step_defect(ctx, atoms, p, kind, vac, d):
    fmax = float(p.get("fmax", 0.03))
    nsteps = int(float(p.get("steps", 500)))
    relax = str(p.get("relax", True)).lower() in ("true", "1")
    warns = []
    host_path = str(p.get("host_file", "") or "").strip()
    if not host_path:
        side = Path(str(ctx.spec.get("_current_structure_path", ""))).with_suffix(".defect.json")
        if side.exists():
            info = json.loads(side.read_text(encoding="utf-8"))
            host_path = str(side.parent / info.get("host", ""))
    if not host_path or not Path(host_path).exists():
        raise ValueError(L("Kusursuz (ev sahibi) yapı dosyası seçilmedi ya da bulunamadı.",
                           "The host (perfect) structure file was not chosen or was not found."))
    host = read(host_path)
    defect = atoms.copy()
    lh, ld = host.cell.lengths(), defect.cell.lengths()
    if np.max(np.abs(lh - ld) / lh) > 0.02:
        warns.append(L("Kusurlu yapının hücresi ev sahibinden %2'den fazla farklı; aynı süper hücre olmalı.",
                       "The defect cell differs from the host cell by more than 2 %; they should be the same supercell."))
    from collections import Counter
    ch, cd = Counter(host.get_chemical_symbols()), Counter(defect.get_chemical_symbols())
    dn = {e: cd.get(e, 0) - ch.get(e, 0) for e in set(ch) | set(cd)}
    dn = {e: v for e, v in dn.items() if v}
    if sum(abs(v) for v in dn.values()) > 6:
        warns.append(L("Ev sahibi ile kusurlu yapı arasında 6'dan fazla atom farkı var; doğru dosyalar mı?",
                       "Host and defect differ by more than 6 atoms; are these the right files?"))
    if kind == "slab":                      # a surface defect: positions only, the vacuum must stay
        ctx.prep(host, neutral=True)
        if relax:
            run_optimizer(host, "BFGS", fmax, nsteps)
        e_host = float(host.get_potential_energy())
    else:
        e_host = _hull_relax(ctx, host, fmax, nsteps, relax)
    # the host cell is kept for the defect: relax positions only, so both share one cell
    ctx.prep(defect, neutral=True)
    if relax:
        run_optimizer(defect, "BFGS", fmax, nsteps)
        if np.max(np.abs(host.cell.lengths() - defect.cell.lengths())) > 1e-6:
            defect.set_cell(host.cell, scale_atoms=True)
            run_optimizer(defect, "BFGS", fmax, nsteps)
    e_def = float(defect.get_potential_energy())
    log(f"[DEFECT] E(host) = {e_host:.5f} eV, E(defect) = {e_def:.5f} eV, change " +
        ", ".join(f"{e}{v:+d}" for e, v in sorted(dn.items())))

    host_frac, n_host = _comp(host)
    host_els = sorted(host_frac)
    all_els = sorted(set(host_els) | set(dn))
    mu0, mu_src = {}, {}
    for el in all_els:
        mu, src = elemental_mu(ctx, el)
        mu0[el], mu_src[el] = float(mu), src
    phases = []
    if str(p.get("mu_mode", "elements")) == "folder":
        found, skipped = read_reference_folder(p.get("ref_dir", ""), host_els)
        for name, a in found:
            fr, n = _comp(a)
            if len(fr) < 2 or fr == host_frac:
                continue
            e = _hull_relax(ctx, a, fmax, nsteps, True)
            phases.append((name, fr, e / n - sum(x * mu0[el] for el, x in fr.items())))
        if skipped:
            warns.append(L("Atlanan dosyalar: ", "Skipped files: ") + ", ".join(skipped[:10]))
    e_host_atom = e_host / n_host
    dh_host = e_host_atom - sum(x * mu0[el] for el, x in host_frac.items())
    rows = []
    if str(p.get("mu_mode", "elements")) == "custom":
        mu_abs = parse_mu_text(p.get("mu_text", ""))
        missing = [e for e in dn if e not in mu_abs]
        if missing:
            raise ValueError(L("Şu elementler için μ yazılmadı: ", "No μ given for: ") + ", ".join(missing))
        ef = e_def - e_host - sum(v * mu_abs[e] for e, v in dn.items())
        rows.append(dict(limit=L("kendi μ değerleriniz", "your μ values"), dmu={e: round(mu_abs[e] - mu0[e], 4) for e in dn},
                         e_f_ev=round(ef, 4)))
    else:
        limits, ok = mu_limits(host_els, host_frac, dh_host, [(fr, dh) for _n, fr, dh in phases])
        if not ok:
            warns.append(L("Ev sahibi, verilen rakip fazlara göre kararsız: bazı μ sınırları bulunamadı. Faz kararlılığı adımıyla "
                           "kontrol edin.", "The host is unstable against the given competing phases: some μ limits were "
                           "not found. Check with the hull step."))
        for name, dmu in limits.items():
            full = {e: dmu.get(e, 0.0) for e in all_els}           # an added foreign element sits at its own element
            ef = e_def - e_host - sum(v * (mu0[e] + full[e]) for e, v in dn.items())
            rows.append(dict(limit=name, dmu={e: round(x, 4) for e, x in full.items()}, e_f_ev=round(ef, 4)))
    ef0 = e_def - e_host - sum(v * mu0[e] for e, v in dn.items())
    if any(e not in host_els for e in dn):
        warns.append(L("Ev sahibinde olmayan element(ler) kendi element enerjisinde (Δμ = 0, en zengin uç) alındı.",
                       "Element(s) not in the host are taken at their own element's energy (Δμ = 0, the richest end)."))
    # error bars at Δμ = 0: E(defect) − E(host) − Σ n μ°
    ctx.eb.term("defect", defect, 1.0)
    ctx.eb.term("defect", host, -1.0)
    for e, v in dn.items():
        g = ctx.gas_geom.get(f"mu_{e}")
        if g is not None:
            ctx.eb.term("defect", g[0], -v * g[1])
    efs = [r["e_f_ev"] for r in rows]
    res = dict(change={e: v for e, v in sorted(dn.items())}, host_file=Path(host_path).name, host_natoms=len(host),
               defect_natoms=len(defect), e_host_ev=round(e_host, 5), e_defect_ev=round(e_def, 5),
               host_formation_ev_atom=round(dh_host, 5), mu0={e: dict(e_per_atom_ev=round(mu0[e], 6), source=mu_src[e]) for e in all_els},
               e_f_elements_ev=round(ef0, 4), limits=rows, e_f_min_ev=min(efs) if efs else None, e_f_max_ev=max(efs) if efs else None,
               n_competing=len(phases), neutral_only=True)
    log(f"[DEFECT] E_f = {min(efs):.3f} … {max(efs):.3f} eV" if efs else "[DEFECT] no E_f")
    return dict(results=res, files=save_structure(defect, d, "defect_relaxed"), out_atoms=None, warnings=warns)


# ---------------------------------------------------------------------------
# Monte Carlo (Workbench step "mc", plan item 4b)
# ---------------------------------------------------------------------------
# The chain below makes the same moves, in the same order of random numbers, as Active Learning's chain
# (active_learning/al_worker.py task_mc) when only the default moves are on, so the same seed and settings give the same
# energy trace (tests/test_mc_workbench.py checks it). Two moves are new here: a rigid move of a whole water molecule
# (translation + rotation about its centre of mass, the O-H bonds and the angle are kept) and the exchange of the
# positions of two atoms of different elements (dopant / site disorder). The worker is a standalone script, so the
# small statistics helpers are repeated here (same formulas as active_learning/mcstats.py).

MIN_TAUS = 50      # a series shorter than this many autocorrelation times cannot give a trustworthy tau


def mc_autocorr_time(x, c=5.0):
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 4 or not np.all(np.isfinite(x)):
        return float(max(n, 1)), False
    x = x - x.mean()
    var = float(np.dot(x, x)) / n
    if var <= 1e-300:
        return float(n), False
    f = np.fft.rfft(x, 2 * n)
    acov = np.fft.irfft(f * np.conjugate(f))[:n] / n
    rho = acov / acov[0]
    tau_m = np.concatenate([[1.0], 1.0 + 2.0 * np.cumsum(rho[1:])])
    ok = np.nonzero(np.arange(n) >= c * tau_m)[0]
    if len(ok):
        tau = float(max(tau_m[int(ok[0])], 1.0))
        return tau, bool(n >= MIN_TAUS * tau)      # a shorter series underestimates its own tau
    return float(max(tau_m[-1], 1.0)), False


def mc_equilibration(x, n_grid=20):
    """Start of the equilibrated part of a series: the t0 that leaves the most effective samples, max (n - t0) / tau(t0)
    (Chodera, J. Chem. Theory Comput. 12, 1799 (2016)). It finds a drift at the start; it cannot prove equilibrium."""
    x = np.asarray(x, float)
    n = len(x)
    if n < 40 or not np.all(np.isfinite(x)) or x.std() <= 1e-300:
        return 0
    best, t_best = -1.0, 0
    for t0 in np.linspace(0, 0.8 * n, n_grid, dtype=int):
        ess = (n - t0) / mc_autocorr_time(x[t0:])[0]
        if ess > best * 1.05:
            best, t_best = ess, int(t0)
    return t_best


def split_rhat(chains):
    """Gelman-Rubin R-hat over the two halves of every chain (Gelman & Rubin 1992; split form of Gelman et al., BDA3).
    Close to 1 when all halves sample the same distribution; it also works for one chain (first half against second)."""
    h = min((len(c) // 2 for c in chains), default=0)
    if h < 10:
        return None
    parts = np.array([np.asarray(q, float) for c in chains for q in (c[:h], c[len(c) - h:])])
    W = float(parts.var(axis=1, ddof=1).mean())
    B = float(parts.mean(axis=1).var(ddof=1))
    if W <= 1e-300:
        return 1.0 if B <= 1e-300 else float("inf")
    return float(np.sqrt((h - 1) / h + B / W))


def find_water(atoms, oh_max=1.25):
    """[[O, H, H], ...]: oxygens with exactly two hydrogens within ``oh_max`` A (minimum image), each H used once."""
    sym = atoms.get_chemical_symbols()
    O = [i for i, s in enumerate(sym) if s == "O"]
    H = [i for i, s in enumerate(sym) if s == "H"]
    if not O or len(H) < 2:
        return []
    out, used = [], set()
    for o in O:
        d = atoms.get_distances(o, H, mic=bool(atoms.pbc.any()))
        near = [H[k] for k in np.argsort(d) if d[k] <= oh_max]
        if len(near) == 2 and not (set(near) & used):
            # an O that is also bonded to a metal is still water here; a hydroxyl (one H) is not
            out.append([o, near[0], near[1]])
            used |= set(near)
    return out


def _unwrapped(atoms, idx):
    """Positions of the atoms ``idx`` made whole across the periodic boundary (relative to the first atom)."""
    p = atoms.positions[idx].copy()
    if atoms.pbc.any() and atoms.cell.rank == 3:
        inv = np.linalg.inv(atoms.cell.array)
        d = p - p[0]
        fr = d @ inv
        fr -= np.round(fr)
        p = p[0] + fr @ atoms.cell.array
    return p


def _rotation(axis, angle):
    axis = axis / np.linalg.norm(axis)
    x, y, z = axis
    c, s = np.cos(angle), np.sin(angle)
    C = 1 - c
    return np.array([[c + x * x * C, x * y * C - z * s, x * z * C + y * s],
                     [y * x * C + z * s, c + y * y * C, y * z * C - x * s],
                     [z * x * C - y * s, z * y * C + x * s, c + z * z * C]])


def _mc_pairs(atoms, swap_pairs, fixed=()):
    sym = np.array(atoms.get_chemical_symbols(), dtype=object)
    sym[list(fixed)] = ""          # a fixed atom does not change places
    pairs = []
    for pa in swap_pairs:
        ia, ib = np.where(sym == pa[0])[0], np.where(sym == pa[1])[0]
        if len(ia) and len(ib) and pa[0] != pa[1]:
            pairs.append((ia, ib))
    return pairs


def _mc_propose(a, old, rng, st, p_all, pm, ps, molecules, pairs, rot, free=None):
    """Make one trial move on ``a`` (positions ``old`` before the move). Same random numbers, in the same order, as
    Active Learning's chain when only the default moves are on. ``st`` holds one width per kind of move, ``free`` the atoms
    that may move (None: all). Returns the kind of move."""
    u = rng.random()
    if u < p_all:
        dx = rng.normal(scale=0.3 * st["all"], size=old.shape)
        if free is not None:
            keep = np.zeros(len(old), bool)
            keep[free] = True
            dx[~keep] = 0.0
        a.positions = old + dx
        return "all"
    if pm and u < p_all + pm:
        m = molecules[int(rng.integers(len(molecules)))]
        p = _unwrapped(a, m)
        masses = a.get_masses()[m]
        com = (masses[:, None] * p).sum(0) / masses.sum()
        rr = min(rot * st["molecule"] / st["molecule0"], np.pi)
        R = _rotation(rng.normal(size=3), rng.uniform(-rr, rr))
        pos = old.copy()
        pos[m] = com + (p - com) @ R.T + rng.normal(scale=st["molecule"], size=3)
        a.positions = pos
        return "molecule"
    if ps and u < p_all + pm + ps:
        _mc_swap(a, old, rng, pairs)
        return "swap"
    n_free = len(a) if free is None else len(free)
    j = int(rng.integers(n_free))
    j = j if free is None else int(free[j])
    pos = old.copy()
    pos[j] += rng.normal(scale=st["atom"], size=3)
    a.positions = pos
    return "atom"


def _mc_swap(a, old, rng, pairs):
    ia, ib = pairs[int(rng.integers(len(pairs)))]
    i, j = int(ia[int(rng.integers(len(ia)))]), int(ib[int(rng.integers(len(ib)))])
    pos = old.copy()
    pos[[i, j]] = pos[[j, i]]
    a.positions = pos


def _mc_energy(a):
    try:
        return float(a.get_potential_energy())
    except Exception:
        return float("inf")


TUNE_BLOCK = {"atom": 50, "molecule": 50, "all": 20}


def _mc_widths(step):
    return {"atom": float(step), "all": float(step), "molecule": float(step), "molecule0": float(step)}


def _mc_tune_kind(st, blk, kind, accept):
    """Each kind of move tunes its own width: a shake of N atoms needs a much smaller one than a single-atom move."""
    if kind not in TUNE_BLOCK:
        return
    b = blk.setdefault(kind, [0, 0])
    b[0] += int(accept)
    b[1] += 1
    if b[1] >= TUNE_BLOCK[kind]:
        if b[0] / b[1] < 0.05:
            st[kind] = max(st[kind] * 0.5, 0.0005)
        else:
            st[kind] = _mc_tune(st[kind], b[0], b[1]) if kind != "all" else _mc_tune(st[kind], b[0], b[1], 0.0005)
        blk[kind] = [0, 0]


def _mc_tune(st, n_acc, n, smallest=0.005):
    r = n_acc / n
    if r > 0.5:
        return min(st * 1.2, 0.5)
    if r < 0.3:
        return max(st * 0.8, smallest)
    return st


def _hmc_masses(atoms):
    """Masses of the fictitious dynamics. Averages over positions do not depend on them, so light atoms are made heavier:
    the time step is then not dictated by O-H vibrations."""
    return np.maximum(atoms.get_masses(), 12.0)[:, None]


def _hmc_trajectory(a, rng, kT, dt, n_leap, free_mask, f0):
    """Fresh Gaussian momenta and ``n_leap`` velocity-Verlet steps. Returns (energy, forces, change of kinetic energy).
    Verlet is reversible and keeps phase-space volume for any force field that depends on positions only, so accepting with
    exp(-(dU + dK) / kT) samples the canonical distribution exactly, whatever the time step (also for models whose
    forces are not exact derivatives of the energy; those only lose acceptance)."""
    m = _hmc_masses(a)
    v = rng.normal(size=(len(a), 3)) * np.sqrt(kT / m) * free_mask
    k0 = 0.5 * float((m * v * v).sum())
    f = f0
    e = float("inf")
    for _ in range(n_leap):
        v = v + 0.5 * dt * f / m * free_mask
        a.positions = a.positions + dt * v
        try:
            f = a.get_forces(apply_constraint=False)
            e = float(a.get_potential_energy())
        except Exception:
            return float("inf"), f0, 0.0
        if not (np.isfinite(e) and np.all(np.isfinite(f))):
            return float("inf"), f0, 0.0
        v = v + 0.5 * dt * f / m * free_mask
    return e, f, 0.5 * float((m * v * v).sum()) - k0


def mc_chain(atoms, calc, temperature_k=300.0, n_equil=500, n_prod=2000, thin=20, step=0.05, p_all=0.1, adapt=True, seed=0,
             molecules=(), p_mol=0.0, rot_deg=30.0, swap_pairs=(), p_swap=0.0, on_snapshot=None, progress=None, cancelled=None,
             fixed=(), method="metropolis", timestep_fs=2.0, n_leap=10, pressure_ev_a3=None, p_vol=0.05, vol_step=0.01,
             cell_shape="iso", schedule=None):
    """One Markov chain. Returns energies of every production step, acceptance numbers per move and the final state.

    ``method`` "metropolis": u = random(); u < p_all -> all atoms shaken; then, if molecules are given, u < p_all + p_mol
    -> one molecule moved rigidly; then, if swap pairs are given, u < ... + p_swap -> two atoms of a pair exchange
    positions; otherwise one atom is displaced by a Gaussian. ``method`` "hmc": hybrid (Hamiltonian) Monte Carlo, Duane et
    al. (1987): a short trajectory with fresh momenta moves all atoms at once (or, with probability p_swap, a swap).
    ``fixed`` atoms never move. ``pressure_ev_a3`` (not None) samples NPT: with probability p_vol the volume is changed
    by a uniform step in ln V, accepted with min(1, exp(-(dU + P dV)/kT + (N + 1) ln(V'/V))); ``cell_shape`` "iso" scales the
    cell, "aniso" one cell vector at a time. Widths and time step are tuned in the equilibration phase only and then
    frozen. ``schedule(it)`` gives a temperature per step (simulated annealing: a search, not an ensemble; widths are
    then tuned all the way)."""
    rng = np.random.default_rng(seed)
    a = atoms
    a.calc = calc
    kT = float(temperature_k) * units.kB
    fixed = sorted({int(i) for i in fixed})
    molecules = [list(m) for m in molecules if not set(m) & set(fixed)]
    pairs = _mc_pairs(a, swap_pairs, fixed)
    pm = float(p_mol) if molecules else 0.0
    ps = float(p_swap) if pairs else 0.0
    rot = np.radians(float(rot_deg))
    free = None
    free_mask = np.ones((len(a), 1))
    if fixed:
        free = np.array([i for i in range(len(a)) if i not in set(fixed)], int)
        free_mask[fixed] = 0.0
        if not len(free):
            raise ValueError("every atom is fixed")
    npt = pressure_ev_a3 is not None
    if npt and fixed:
        raise ValueError("a run at constant pressure cannot have fixed atoms")
    hmc = method == "hmc"
    e_cur = float(a.get_potential_energy())
    if not np.isfinite(e_cur):
        raise ValueError("the starting energy is not finite")
    f_cur = a.get_forces(apply_constraint=False) if hmc else None
    calls = 1
    st = _mc_widths(step)
    dt, dlnv = float(timestep_fs) * units.fs, float(vol_step)
    kinds = ("atom", "all", "molecule", "swap") + (("trajectory",) if hmc else ()) + (("volume",) if npt else ())
    moves = {k: [0, 0] for k in kinds}
    energies, volumes, cells = [], [], []
    best = (e_cur, a.positions.copy())
    n_acc_prod = n_acc_eq = 0
    blk = {}
    live_start("mc", a)
    for it in range(n_equil + n_prod):
        if cancelled is not None and cancelled():
            raise RuntimeError("stopped")
        if schedule is not None:
            kT = float(schedule(it)) * units.kB
        old = a.positions.copy()
        f_new = None
        extra = 0.0                     # what the move adds to -beta dU
        old_cell = None
        if npt and rng.random() < p_vol:
            kind = "volume"
            old_cell = a.cell.array.copy()
            v0 = a.get_volume()
            x = rng.uniform(-dlnv, dlnv)
            scale = np.full(3, np.exp(x / 3.0))
            if cell_shape == "aniso":
                scale = np.ones(3)
                scale[int(rng.integers(3))] = np.exp(x)
            a.set_cell(old_cell * scale[:, None], scale_atoms=True)
            extra = -(float(pressure_ev_a3) * (a.get_volume() - v0)) / kT + (len(a) + 1) * x
            e_new = _mc_energy(a)
            calls += 1
        elif hmc and not (ps and rng.random() < ps):
            kind = "trajectory"
            L_ = max(1, int(round(n_leap * rng.uniform(0.5, 1.5))))     # a random length avoids resonance with a vibration
            e_new, f_new, dk = _hmc_trajectory(a, rng, kT, dt, L_, free_mask, f_cur)
            extra = -dk / kT
            calls += L_
        elif hmc:
            kind = "swap"
            _mc_swap(a, old, rng, pairs)
            e_new = _mc_energy(a)
            calls += 1
        else:
            kind = _mc_propose(a, old, rng, st, p_all, pm, ps, molecules, pairs, rot, free)
            e_new = _mc_energy(a)
            calls += 1
        lx = -(e_new - e_cur) / kT + extra if np.isfinite(e_new) else -np.inf
        accept = bool(np.isfinite(e_new) and (lx >= 0 or rng.random() < np.exp(lx)))
        moves[kind][0] += 1
        moves[kind][1] += int(accept)
        if accept:
            e_cur = e_new
            if hmc:
                f_cur = f_new if f_new is not None else a.get_forces(apply_constraint=False)
            if e_cur < best[0]:
                best = (e_cur, a.positions.copy())
        else:
            if old_cell is not None:
                a.set_cell(old_cell, scale_atoms=False)
            a.positions = old
        if it < n_equil or schedule is not None:
            if adapt:
                if kind in ("trajectory", "volume"):
                    b = blk.setdefault(kind, [0, 0])
                    b[0] += int(accept)
                    b[1] += 1
                    if b[1] >= 10:
                        r = b[0] / b[1]
                        if kind == "trajectory":
                            dt = min(dt * (1.4 if r > 0.99 else 1.15), 12.0 * units.fs) if r > 0.85 else (dt * (0.5 if r < 0.2 else 0.85) if r < 0.65 else dt)
                        else:
                            dlnv = min(dlnv * 1.3, 0.3) if r > 0.6 else (max(dlnv * 0.75, 1e-5) if r < 0.35 else dlnv)
                        blk[kind] = [0, 0]
                else:
                    _mc_tune_kind(st, blk, kind, accept)
        if it < n_equil:
            n_acc_eq += int(accept)
        else:
            n_acc_prod += int(accept)
            energies.append(e_cur)
            if npt:
                volumes.append(float(a.get_volume()))
                cells.append(a.cell.lengths())
            if on_snapshot is not None and (it - n_equil + 1) % thin == 0:
                on_snapshot(it - n_equil + 1, e_cur)
        live_frame(a, lambda: {"step": it + 1, "steps": n_equil + n_prod, "equilibration": it < n_equil, "energy_ev": e_cur,
                               "temperature_set_k": kT / units.kB, "accepted": accept})
        if progress is not None and (it + 1) % (10 if hmc else 100) == 0:
            progress(it + 1, n_equil + n_prod)
    return {"energies": energies, "step_final": st["atom"], "widths": {k: v for k, v in st.items() if k != "molecule0"},
            "acceptance_equil": n_acc_eq / max(n_equil, 1), "acceptance_prod": n_acc_prod / max(n_prod, 1), "moves": moves, "energy": e_cur,
            "timestep_fs": dt / units.fs, "vol_step": dlnv, "volumes": volumes, "cell_lengths": cells, "calls": calls, "best": best}


def basin_hopping(atoms, calc, temperature_k=1000.0, n_steps=50, step=0.3, fmax=0.05, relax_steps=100, seed=0, swap_pairs=(),
                  p_swap=0.0, fixed=(), progress=None, cancelled=None, e_tol=1e-3):
    """Basin hopping (Li & Scheraga 1987; Wales & Doye, J. Phys. Chem. A 101, 5111 (1997)): shake (or swap two atoms), relax,
    accept the relaxed energy with the Metropolis rule. A search for low minima, not an ensemble: no averages from it.
    Returns the distinct minima, lowest first (two minima are the same when their energies agree within ``e_tol`` eV)."""
    rng = np.random.default_rng(seed)
    kT = float(temperature_k) * units.kB
    fixed = sorted({int(i) for i in fixed})
    a = atoms
    a.calc = calc
    a.set_constraint(FixAtoms(indices=fixed) if fixed else None)
    mask = np.ones((len(a), 1))
    mask[fixed] = 0.0
    pairs = _mc_pairs(a, swap_pairs, fixed)
    calls = [0]

    def relax():
        try:
            opt = FIRE(a, logfile=None)
            opt.run(fmax=fmax, steps=relax_steps)
            calls[0] += int(opt.nsteps) + 1
            return float(a.get_potential_energy())
        except Exception:
            return float("inf")

    e_cur = relax()
    if not np.isfinite(e_cur):
        raise ValueError("the starting structure could not be relaxed")
    minima = [{"energy": e_cur, "positions": a.positions.copy(), "hits": 1, "first_step": 0}]
    trace, st, acc, blk = [e_cur], float(step), 0, [0, 0]
    live_start("mc", a)
    for it in range(1, n_steps + 1):
        if cancelled is not None and cancelled():
            raise RuntimeError("stopped")
        old = a.positions.copy()
        if pairs and p_swap and rng.random() < p_swap:
            _mc_swap(a, old, rng, pairs)
        else:
            a.positions = old + rng.uniform(-st, st, size=old.shape) * mask
        e_new = relax()
        ok = bool(np.isfinite(e_new) and (e_new <= e_cur or rng.random() < np.exp(-(e_new - e_cur) / kT)))
        blk[0] += int(ok)
        blk[1] += 1
        if blk[1] == 10:
            st = min(st * 1.1, 3.0) if blk[0] > 5 else max(st * 0.9, 0.02)
            blk = [0, 0]
        if np.isfinite(e_new):
            same = next((m for m in minima if abs(m["energy"] - e_new) <= e_tol), None)
            if same is not None:
                same["hits"] += 1
            else:
                minima.append({"energy": e_new, "positions": a.positions.copy(), "hits": 1, "first_step": it})
        if ok:
            e_cur = e_new
            acc += 1
        else:
            a.positions = old
        trace.append(e_cur)
        live_frame(a, lambda: {"step": it, "steps": n_steps, "energy_ev": e_cur, "accepted": ok})
        if progress is not None:
            progress(it, n_steps)
    minima.sort(key=lambda m: m["energy"])
    return {"minima": minima, "trace": trace, "acceptance": acc / max(n_steps, 1), "step_final": st, "calls": calls[0]}


def tempering_temperatures(t_min, t_max, n):
    """Geometric ladder T_i = T_min (T_max/T_min)^(i/(n-1)); geometric spacing gives roughly equal swap acceptance when
    the heat capacity changes little with T."""
    n = max(2, int(n))
    if not t_max > t_min:
        raise ValueError("the highest temperature must be above the lowest")
    return [float(t_min) * (float(t_max) / float(t_min)) ** (i / (n - 1)) for i in range(n)]


def pt_chains(atoms, calc, temperatures, n_equil=500, n_prod=2000, swap_every=10, thin=20, step=0.05, p_all=0.1, adapt=True,
              seed=0, molecules=(), p_mol=0.0, rot_deg=30.0, swap_pairs=(), p_swap=0.0, on_snapshot=None, progress=None,
              cancelled=None, fixed=()):
    """Parallel tempering (replica exchange; Swendsen & Wang 1986, Geyer 1991; Earl & Deem, PCCP 7, 3910 (2005)).

    One Metropolis chain per temperature, all started from ``atoms``; every ``swap_every`` steps neighbouring
    temperatures try to exchange their configurations, accepted with min(1, exp[(1/kT_i - 1/kT_j)(E_i - E_j)]) (even
    pairs and odd pairs in turn). Each temperature keeps its own step width (tuned in equilibration only). ``atoms``
    stays the lowest-temperature replica: snapshots, the final frame and the monitoring are taken from it.
    Every step costs one energy per replica."""
    temps = [float(t) for t in temperatures]
    nrep = len(temps)
    rng = np.random.default_rng(seed)
    reps = [atoms] + [atoms.copy() for _ in range(nrep - 1)]
    for r in reps:
        r.calc = calc
    beta = [1.0 / (t * units.kB) for t in temps]
    fixed = sorted({int(i) for i in fixed})
    free = np.array([i for i in range(len(atoms)) if i not in set(fixed)], int) if fixed else None
    if free is not None and not len(free):
        raise ValueError("every atom is fixed")
    molecules = [list(m) for m in molecules if not set(m) & set(fixed)]
    pairs = _mc_pairs(atoms, swap_pairs, fixed)
    pm = float(p_mol) if molecules else 0.0
    ps = float(p_swap) if pairs else 0.0
    rot = np.radians(float(rot_deg))
    e0 = _mc_energy(atoms)
    if not np.isfinite(e0):
        raise ValueError("the starting energy is not finite")
    e = [e0] * nrep
    st = [_mc_widths(step) for _ in range(nrep)]
    walker = list(range(nrep))          # which starting replica's configuration sits at each temperature now
    moves = [{k: [0, 0] for k in ("atom", "all", "molecule", "swap")} for _ in range(nrep)]
    acc_eq, acc_prod, blk = [0] * nrep, [0] * nrep, [{} for _ in range(nrep)]
    sw_try, sw_acc = [0] * (nrep - 1), [0] * (nrep - 1)
    energies = [[] for _ in range(nrep)]
    trips, last_end = [0] * nrep, [None] * nrep    # round trips of each walker: bottom -> top -> bottom
    n_tot = n_equil + n_prod
    parity = 0
    live_start("mc", reps[0])
    for it in range(n_tot):
        if cancelled is not None and cancelled():
            raise RuntimeError("stopped")
        for k in range(nrep):
            a = reps[k]
            old = a.positions.copy()
            kind = _mc_propose(a, old, rng, st[k], p_all, pm, ps, molecules, pairs, rot, free)
            e_new = _mc_energy(a)
            d = e_new - e[k]
            accept = bool(np.isfinite(e_new) and (d <= 0 or rng.random() < np.exp(-d * beta[k])))
            moves[k][kind][0] += 1
            moves[k][kind][1] += int(accept)
            if accept:
                e[k] = e_new
            else:
                a.positions = old
            if it < n_equil:
                acc_eq[k] += int(accept)
                if adapt:
                    _mc_tune_kind(st[k], blk[k], kind, accept)
            else:
                acc_prod[k] += int(accept)
        if (it + 1) % max(1, int(swap_every)) == 0:
            for i in range(parity, nrep - 1, 2):
                j = i + 1
                x = (beta[i] - beta[j]) * (e[i] - e[j])
                sw_try[i] += 1
                if x >= 0 or rng.random() < np.exp(x):
                    sw_acc[i] += 1
                    pi, pj = reps[i].positions.copy(), reps[j].positions.copy()
                    reps[i].positions, reps[j].positions = pj, pi
                    e[i], e[j] = e[j], e[i]
                    walker[i], walker[j] = walker[j], walker[i]
            parity = 1 - parity
            w_lo, w_hi = walker[0], walker[-1]
            if last_end[w_hi] == "bottom":
                last_end[w_hi] = "top"
            if last_end[w_lo] == "top":
                trips[w_lo] += 1
            if last_end[w_lo] is None or last_end[w_lo] == "top":
                last_end[w_lo] = "bottom"
        if it >= n_equil:
            for k in range(nrep):
                energies[k].append(e[k])
            if on_snapshot is not None and (it - n_equil + 1) % thin == 0:
                on_snapshot(it - n_equil + 1, e[0])
        live_frame(reps[0], lambda: {"step": it + 1, "steps": n_equil + n_prod, "equilibration": it < n_equil, "temperature_set_k": float(temps[0])})
        if progress is not None and (it + 1) % 100 == 0:
            progress(it + 1, n_tot)
    return {"temperatures": temps, "energies": energies, "step_final": [x["atom"] for x in st],
            "acceptance_equil": [x / max(n_equil, 1) for x in acc_eq], "acceptance_prod": [x / max(n_prod, 1) for x in acc_prod],
            "swap_tried": sw_try, "swap_accepted": sw_acc, "round_trips": int(sum(trips)), "moves": moves, "energy": e[0]}


# ── observers: block averages, heat capacity ────────────────────────────────
def block_average(x, min_blocks=16):
    """Mean and its standard error by blocking (Flyvbjerg & Petersen, J. Chem. Phys. 91, 461 (1989)): the series is
    halved into blocks of 1, 2, 4, ... values while at least ``min_blocks`` blocks remain; the error of the mean from
    the block means grows with the block length until the blocks are longer than the correlation time and then levels
    off. The largest estimate over the block lengths is reported (a cautious choice); ``plateau`` says whether the last
    two estimates agree within their own uncertainty, i.e. whether the series was long enough."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 2:
        return {"mean": float(x.mean()) if n else float("nan"), "error": float("nan"), "block": 1, "plateau": False}
    errs = []
    b = 1
    while n // b >= min_blocks:
        m = n // b
        y = x[: m * b].reshape(m, b).mean(1)
        se = float(y.std(ddof=1) / np.sqrt(m))
        errs.append((b, se, se / np.sqrt(2.0 * (m - 1))))
        b *= 2
    if not errs:
        se = float(x.std(ddof=1) / np.sqrt(n))
        return {"mean": float(x.mean()), "error": se, "block": 1, "plateau": False}
    bb, se, _ = max(errs, key=lambda z: z[1])
    plateau = len(errs) >= 3 and abs(errs[-1][1] - errs[-2][1]) <= 2.0 * max(errs[-1][2], errs[-2][2])
    return {"mean": float(x.mean()), "error": se, "block": int(bb), "plateau": bool(plateau)}


def heat_capacity(energies, temperature_k, natoms, tau=1.0, n_blocks=20):
    """Configurational heat capacity from energy fluctuations, C = (<E^2> - <E>^2) / (kB T^2), in kB per atom. The
    error is a jackknife over ``n_blocks`` blocks (each block should be several autocorrelation times long; the result
    says when it is not). MC samples only the potential energy: for the classical total add 3/2 kB per atom of kinetic
    energy; quantum effects (below the Debye temperature) are not included."""
    e = np.asarray(energies, dtype=float)
    n = len(e)
    kT = float(temperature_k) * units.kB
    if n < 4 or not np.all(np.isfinite(e)):
        return {"cv_kb_atom": None, "error": None, "blocks_long_enough": False}
    cv = float(e.var() / (kT * kT) / natoms)
    nb = int(min(n_blocks, n // 2))
    L = n // nb
    e = e[: nb * L]
    jk = []
    for i in range(nb):
        rest = np.concatenate([e[: i * L], e[(i + 1) * L:]])
        jk.append(rest.var() / (kT * kT) / natoms)
    jk = np.asarray(jk)
    err = float(np.sqrt((nb - 1) / nb * ((jk - jk.mean()) ** 2).sum()))
    return {"cv_kb_atom": cv, "error": err, "blocks_long_enough": bool(L >= 5.0 * max(float(tau), 1.0))}


def _uncertainty_member(ctx, choice, custom):
    """Second model for the force-difference check: 'auto' takes another MACE-MP size than the main model."""
    if choice == "none":
        return None, None
    fam, var = ctx.spec.get("model_family", ""), str(ctx.spec.get("model_variant", ""))
    if choice == "custom":
        txt = str(custom or "").strip()
        if "/" not in txt:
            raise ValueError("write the check model as family/variant, for example MACE_MP/small")
        fam2, var2 = [x.strip() for x in txt.split("/", 1)]
    elif fam == "MACE_MP" and var.startswith("small"):
        fam2, var2 = "MACE_MP", "medium"
    else:
        fam2, var2 = "MACE_MP", "small"
    if (fam2, var2) == (fam, var):
        fam2, var2 = "MACE_MP", "medium" if var2 != "medium" else "small"
    spec2 = dict(ctx.spec)
    spec2.update({"model_family": fam2, "model_variant": var2, "d3_dispersion": "none", "model_options": {}})
    return build_calculator(spec2), f"{fam2}/{var2}"


def _check_model_note(ctx, exc):
    """Why the second model does not watch the run. A package missing from this model's environment is no fault: every model
    family has its own environment, and the check is optional."""
    if not isinstance(exc, ImportError):
        return L(f"Belirsizlik modeli kurulamadı, izleme yapılmadı: {exc}", f"The check model could not be built, no monitoring: {exc}")
    fam, var = str(ctx.spec.get("model_family", "")), str(ctx.spec.get("model_variant", ""))
    other = {"ORB": "orb-v3-conservative-20-mpa" if "inf" in var else "orb-v3-conservative-inf-mpa"}.get(fam)
    ex = f"{fam}/{other}" if other else L("aile/sürüm", "family/variant")
    return L(f"Belirsizlik izlemesi yapılmadı: otomatik karşılaştırma modeli MACE-MP'dir ve {fam} ortamında kurulu değildir. Sonucu etkilemez. İzleme "
             f"isterseniz Belirsizlik izleme modelini \"elle\" yapıp bu ortamdaki başka bir modeli yazın ({ex}); istemezseniz \"izleme yok\" seçin.",
             f"No uncertainty monitoring: the automatic check model is MACE-MP, which is not installed in the {fam} environment. The result is not "
             f"affected. For monitoring set the check model to \"custom\" and enter another model of this environment ({ex}); otherwise choose \"no monitoring\".")


def _mc_merge(runs):
    """One summary of several chains: moves added up, rates averaged, the last chain's final state."""
    out = dict(runs[-1])
    out["energies"] = [x for r in runs for x in r["energies"]]
    out["moves"] = {k: [sum(r["moves"][k][0] for r in runs), sum(r["moves"][k][1] for r in runs)] for k in runs[0]["moves"]}
    for k in ("acceptance_equil", "acceptance_prod"):
        out[k] = float(np.mean([r[k] for r in runs]))
    return out


def _step_mc_search(ctx, atoms, p, kind, d, method, fixed, warnings):
    """Simulated annealing or basin hopping: looks for low-energy structures. No averages, no ensemble."""
    T = float(p.get("temperature_k", 300.0))
    n = int(float(p.get("search_steps", 200)))
    n_runs = max(1, int(float(p.get("n_chains", 1))))
    seed = int(float(p.get("seed", 0)))
    fmax = float(p.get("search_fmax", 0.05))
    pairs = _parse_swap_pairs(p.get("swap_pairs", ""))
    p_swap = float(p.get("swap_prob", 0.1))
    nat = len(atoms)
    start = atoms.positions.copy()
    e_start = float(ctx.prep(atoms).get_potential_energy())
    found, traces, calls = [], [], 1
    log(f"[MC] {method}: {n_runs} x {n} steps, {nat} atoms ({len(fixed)} fixed), swap pairs {pairs or '-'}")
    for c in range(n_runs):
        atoms.set_constraint()
        atoms.positions = start
        tick = lambda i, m, _c=c: log(f"[MC run {_c + 1}/{n_runs} {i}/{m}]")  # noqa: E731
        if method == "basin":
            r = basin_hopping(atoms, ctx.calc, T, n, float(p.get("hop_step", 0.3)), fmax, 100, seed + 1009 * c, pairs, p_swap, fixed, tick)
            calls += r["calls"]
            traces.append(r["trace"])
            found += [dict(m, run=c + 1) for m in r["minima"]]
        else:
            t_hi = float(p.get("anneal_t_max_k", 1500.0))
            if t_hi <= T:
                raise ValueError(L("Tavlamanın başlangıç sıcaklığı son sıcaklıktan yüksek olmalı.", "The starting temperature of the annealing must be above the final one."))
            r = mc_chain(atoms, ctx.calc, t_hi, 0, n, max(1, n), seed=seed + 1009 * c, swap_pairs=pairs, p_swap=p_swap, fixed=fixed, method="hmc",
                         timestep_fs=float(p.get("hmc_timestep_fs", 2.0)), n_leap=int(float(p.get("hmc_steps", 10))),
                         schedule=lambda i: t_hi * (T / t_hi) ** (i / max(1, n - 1)), progress=tick)
            calls += r["calls"]
            traces.append(r["energies"])
            for pos in (atoms.positions.copy(), r["best"][1]):       # the end of the cooling, and the lowest point on the way
                b = atoms.copy()
                b.positions = pos
                b.set_constraint(FixAtoms(indices=fixed) if fixed else None)
                ctx.prep(b)
                opt = FIRE(b, logfile=None)
                opt.run(fmax=fmax, steps=300)
                calls += int(opt.nsteps) + 1
                found.append({"energy": float(b.get_potential_energy()), "positions": b.positions.copy(), "hits": 1, "run": c + 1})
    found.sort(key=lambda m: m["energy"])
    minima = []
    for m in found:
        same = next((q for q in minima if abs(q["energy"] - m["energy"]) <= 1e-3), None)
        if same is None:
            minima.append(dict(m, runs={m["run"]}))
        else:
            same["hits"] += m["hits"]
            same["runs"].add(m["run"])
    fmaxes = []
    path = d / "mc_minima.extxyz"
    for i, m in enumerate(minima[:20]):
        b = atoms.copy()
        b.positions = m["positions"]
        b.set_constraint(FixAtoms(indices=fixed) if fixed else None)
        fmaxes.append(max_force(ctx.prep(b)))
        b.calc = None
        b.info.update({"rank": i + 1, "energy_ev": float(m["energy"])})
        write(str(path), b, append=i > 0)
    best = minima[0]
    atoms.positions = best["positions"]
    atoms.set_constraint(FixAtoms(indices=fixed) if fixed else None)
    rows = [{"rank": i + 1, "energy_ev": round(m["energy"], 6), "de_mev_atom": round((m["energy"] - best["energy"]) / nat * 1000.0, 4),
             "hits": int(m["hits"]), "runs": len(m["runs"]), "fmax_ev_a": round(fmaxes[i], 5)} for i, m in enumerate(minima[:20])]
    if fmaxes[0] > 2.0 * fmax:
        warnings.append(L("En düşük yapı tam gevşemedi; Yapı optimizasyonu ile bitirin.", "The lowest structure is not fully relaxed; finish it with a geometry optimisation."))
    if n_runs == 1:
        warnings.append(L("Tek arama yapıldı: aynı en düşük yapının başka başlangıçlardan da bulunup bulunmadığı bilinmiyor. Zincir sayısını 3 ya da daha çok yapın.",
                          "Only one search was made: whether other runs find the same lowest structure is unknown. Use 3 or more chains."))
    elif len(best["runs"]) == 1:
        warnings.append(L(f"En düşük yapı {n_runs} aramanın yalnız birinde bulundu: daha düşüğü olabilir, aramayı uzatın.",
                          f"The lowest structure was found in only one of {n_runs} searches: there may be a lower one, search longer."))
    warnings.append(L("Bu bir aramadır: bulunan yapının en düşük enerjili yapı olduğu kanıtlanmış olmaz ve ortalama değer verilmez.",
                      "This is a search: it does not prove that the structure found is the global minimum, and it gives no averages."))
    tr = [x / nat for q in traces for x in q]
    res = {"method": method, "temperature_k": T, "natoms": nat, "n_fixed": len(fixed), "n_chains": n_runs, "search_steps": n, "energy_calls": calls,
           "start_energy_ev": round(e_start, 6), "final_energy_ev": round(best["energy"], 6), "gain_ev": round(best["energy"] - e_start, 6),
           "found_in_runs": len(best["runs"]), "minima": rows, "n_minima": len(minima), "swap_pairs": ["-".join(x) for x in pairs],
           "series": {"step": decimate(list(range(1, len(tr) + 1))), "energy_ev_atom": decimate([round(x, 7) for x in tr])}}
    return dict(results=res, files=[str(path)] + save_structure(atoms, d, "mc_lowest"), out_atoms=atoms, warnings=warnings)


def _parse_swap_pairs(text):
    out = []
    for tok in str(text or "").replace(";", ",").split(","):
        ab = [x.strip() for x in tok.split("-")]
        if len(ab) == 2 and ab[0] and ab[1]:
            out.append((ab[0], ab[1]))
    return out


def step_mc(ctx, atoms, p, kind, vac, d):
    ctx.prep(atoms)
    d.mkdir(parents=True, exist_ok=True)
    T = float(p.get("temperature_k", 300.0))
    n_eq, n_prod = int(float(p.get("n_equil", 200))), int(float(p.get("n_prod", 1000)))
    thin = max(1, int(float(p.get("thin", 10))))
    warnings = []
    method = str(p.get("method", "metropolis"))
    fixed = [int(i) for i in (apply_fix(atoms, p.get("fix", "auto"), p.get("fix_value", "2"), kind, vac if vac is not None else 2) or [])]
    if len(fixed) >= len(atoms):
        raise ValueError(L("Bütün atomlar sabit: oynatılacak atom yok.", "Every atom is fixed: nothing can move."))
    if method in ("anneal", "basin"):
        return _step_mc_search(ctx, atoms, p, kind, d, method, fixed, warnings)
    if str(p.get("steps_unit", "step")) == "sweep" and method == "metropolis":
        k_sw = len(atoms) - len(fixed)          # one sweep: as many moves as there are free atoms
        n_eq, n_prod, thin = n_eq * k_sw, n_prod * k_sw, thin * k_sw
    npt = str(p.get("ensemble", "nvt")) == "npt"
    if npt and kind != "bulk":
        raise ValueError(L("Sabit basınç (NPT) yalnız kristalde kullanılır; yüzeyde ve molekülde boşluğun hacmi basınçla çöker.",
                           "Constant pressure (NPT) is for crystals only; in a slab or a molecule the vacuum would collapse."))
    water = []
    wm = str(p.get("water_moves", "auto"))
    if wm != "off":
        water = find_water(atoms)
        if wm == "on" and not water:
            warnings.append(L("Su hamlesi açık ama yapıda su molekülü bulunamadı.", "Water moves are on but no water molecule was found."))
    pairs = _parse_swap_pairs(p.get("swap_pairs", ""))
    unc_calc, unc_label = None, None
    try:
        unc_calc, unc_label = _uncertainty_member(ctx, str(p.get("uncertainty_model", "auto")), p.get("uncertainty_custom", ""))
    except Exception as exc:
        warnings.append(_check_model_note(ctx, exc))
    every = max(1, int(float(p.get("uncertainty_every", 5))))
    thr = float(p.get("uncertainty_threshold", 0.3))
    samples_path = d / "mc_trajectory.extxyz"
    flagged_path = d / "mc_flagged_frames.extxyz"
    for f in (samples_path, flagged_path):
        if f.exists():
            f.unlink()
    unc = {"model": unc_label, "step": [], "max_force_diff_ev_a": [], "threshold_ev_a": thr, "n_flagged": 0}
    n_saved = [0]
    cur_chain = [0]

    def snap(k, e):
        s = atoms.copy()
        s.calc = None
        s.info.update({"mc_step": int(k), "mc_energy": float(e), "mc_chain": cur_chain[0]})
        n_saved[0] += 1
        if unc_calc is not None and (n_saved[0] - 1) % every == 0:
            try:
                f_main = atoms.get_forces()
                b = atoms.copy()
                b.calc = unc_calc
                df = float(np.linalg.norm(b.get_forces() - f_main, axis=1).max())
                unc["step"].append(int(k))
                unc["max_force_diff_ev_a"].append(round(df, 5))
                s.info["mc_force_diff"] = df
                if df > thr:
                    unc["n_flagged"] += 1
                    write(str(flagged_path), s, append=True)
            except Exception as exc:
                if not any("izleme" in w or "monitoring" in w for w in warnings):
                    warnings.append(L(f"Belirsizlik izlemesi bir karede başarısız: {exc}", f"Monitoring failed on a frame: {exc}"))
        write(str(samples_path), s, append=True)

    tempering = str(p.get("tempering", "off")) == "on" and method == "metropolis" and not npt
    n_chains = 1 if tempering else max(1, int(float(p.get("n_chains", 1))))
    temps = tempering_temperatures(T, float(p.get("t_max_k", 3.0 * T)), int(float(p.get("n_replicas", 4)))) if tempering else [T]
    frames = []
    want_rdf = str(p.get("rdf", True)).lower() in ("true", "1") and is_periodic(atoms)
    snap0 = snap

    def snap(k, e):  # noqa: F811  (keeps the frames for g(r) too)
        snap0(k, e)
        if want_rdf:
            f = atoms.copy()
            f.calc = None
            frames.append(f)

    log(f"[MC] {method}, T={T} K, {n_chains} x ({n_eq}+{n_prod}) steps, {len(atoms)} atoms ({len(fixed)} fixed), water molecules: {len(water)}, swap pairs: {pairs or '-'}"
        + (f", check model {unc_label}" if unc_label else "")
        + (f", parallel tempering: {len(temps)} replicas {', '.join(f'{t:.0f}' for t in temps)} K" if tempering else ""))
    kw = dict(thin=thin, step=float(p.get("step", 0.05)), p_all=float(p.get("p_all", 0.1)),
              adapt=bool(p.get("adapt", True)) if not isinstance(p.get("adapt"), str) else p.get("adapt") == "True",
              seed=int(float(p.get("seed", 0))), molecules=water, p_mol=float(p.get("water_move_prob", 0.3)),
              rot_deg=float(p.get("rotation_deg", 30.0)), swap_pairs=pairs, p_swap=float(p.get("swap_prob", 0.1)),
              on_snapshot=snap, progress=lambda i, n: log(f"[MC {i}/{n}]"), fixed=fixed)
    pt = None
    runs = []
    if tempering:
        pt = pt_chains(atoms, ctx.calc, temps, n_eq, n_prod, swap_every=int(float(p.get("swap_every", 10))), **kw)
        r = {"energies": pt["energies"][0], "step_final": pt["step_final"][0], "acceptance_equil": pt["acceptance_equil"][0],
             "acceptance_prod": pt["acceptance_prod"][0], "moves": pt["moves"][0], "energy": pt["energy"]}
    else:
        kw.update(method=method, timestep_fs=float(p.get("hmc_timestep_fs", 2.0)), n_leap=int(float(p.get("hmc_steps", 10))),
                  pressure_ev_a3=float(p.get("mc_pressure_gpa", 0.0)) * units.GPa if npt else None, p_vol=float(p.get("volume_move_prob", 0.5)),
                  cell_shape=str(p.get("cell_shape", "iso")))
        start, cell0 = atoms.positions.copy(), atoms.cell.array.copy()
        seed0 = kw.pop("seed")
        for c in range(n_chains):
            if c:
                atoms.set_cell(cell0, scale_atoms=False)
                atoms.positions = start
                log(f"[MC chain {c + 1}/{n_chains}]")
            cur_chain[0] = c + 1
            runs.append(mc_chain(atoms, ctx.calc, T, n_eq, n_prod, seed=seed0 + 1009 * c, **kw))
        r = _mc_merge(runs)
    chains = [np.asarray(x["energies"], float) for x in runs] or [np.asarray(r["energies"], float)]
    # leave out what is still drifting at the start of each production run
    t0s = [mc_equilibration(c) for c in chains]
    cut = max(t0s)
    cut = cut if cut >= 0.05 * len(chains[0]) else 0
    used = [c[cut:] for c in chains]
    rhat = split_rhat(used)
    e = np.concatenate(used)
    stats = [mc_autocorr_time(c) for c in used]
    tau, reliable = float(np.mean([x[0] for x in stats])), all(x[1] for x in stats)
    n_steps = len(e)
    ess_chain = float(sum(min(len(c), max(1.0, len(c) / x[0])) for c, x in zip(used, stats))) if n_steps else 0.0
    nat = len(atoms)
    res = {"temperature_k": T, "n_equil": n_eq, "n_prod": n_prod, "thin": thin, "natoms": nat,
           "acceptance_equil": round(r["acceptance_equil"], 4), "acceptance_prod": round(r["acceptance_prod"], 4),
           "step_final_a": round(r["step_final"], 5), "tau_steps": round(tau, 2), "tau_reliable": bool(reliable),
           "n_saved": n_saved[0], "ess_saved": round(min(n_saved[0], ess_chain), 2),
           "mean_energy_ev_atom": round(float(e.mean()) / nat, 7) if n_steps else None,
           "std_energy_ev_atom": round(float(e.std()) / nat, 7) if n_steps else None,
           "n_water": len(water), "swap_pairs": ["-".join(x) for x in pairs],
           "moves": {k: {"proposed": v[0], "accepted": v[1]} for k, v in r["moves"].items() if v[0]},
           "series": {"step": decimate(list(range(1, sum(map(len, chains)) + 1))),
                      "energy_ev_atom": decimate([round(x / nat, 7) for c in chains for x in c])},
           "method": method, "ensemble": "npt" if npt else "nvt", "n_chains": n_chains, "n_fixed": len(fixed), "discarded_steps": int(cut),
           "rhat": None if rhat is None or not np.isfinite(rhat) else round(rhat, 4),
           "energy_calls": int(sum(x["calls"] for x in runs)) if runs else (n_eq + n_prod) * len(temps) + 1}
    if n_chains > 1:
        res["series"]["chain_starts"] = [1 + i * n_prod for i in range(n_chains)]
        res["chain_means_ev_atom"] = [round(float(c.mean()) / nat, 7) for c in used]
    if method == "hmc":
        res["timestep_fs"] = round(r["timestep_fs"], 3)
        res["step_final_a"] = None        # hybrid MC has a time step, no displacement width
    if rhat is not None and rhat > 1.05:
        warnings.append(L(f"Zincir yakınsamadı: R̂ = {rhat:.2f} (1,05'in altında olmalı). Parçaların ortalamaları birbirini tutmuyor; dengeleme ve "
                          "üretim adımlarını artırın, bu ortalamaları kullanmayın.",
                          f"The chain has not converged: R-hat = {rhat:.2f} (should be below 1.05). Its parts disagree on the mean; use more "
                          "equilibration and production steps and do not use these averages."))
    if cut:
        warnings.append(L(f"Her zincirin ilk {cut} üretim adımı hâlâ dengeye geliyordu ve ortalamalara katılmadı.",
                          f"The first {cut} production steps of every chain were still equilibrating and were left out of the averages."))
    if not reliable:
        warnings.append(L(f"Zincir özilinti süresinin {MIN_TAUS} katından kısa: süre (≈ {tau:.0f} adım) ve hata çubukları olduğundan küçük çıkar.",
                          f"The chain is shorter than {MIN_TAUS} autocorrelation times: that time (≈ {tau:.0f} steps) and the error bars come out too small."))
    if npt:
        vv = [np.asarray(x["volumes"], float)[cut:] for x in runs]
        V = np.concatenate(vv)
        bv = [block_average(x) for x in vv]
        kT_ = T * units.kB
        res["volume"] = {"pressure_gpa": float(p.get("mc_pressure_gpa", 0.0)), "mean_a3": round(float(V.mean()), 4),
                         "error_a3": round(float(np.sqrt(sum(x["error"] ** 2 for x in bv))) / len(bv), 4),
                         "cell_lengths_a": np.round(np.concatenate([np.asarray(x["cell_lengths"])[cut:] for x in runs]).mean(0), 5).tolist(),
                         "density_g_cm3": round(float(atoms.get_masses().sum() / (V.mean() * 0.602214076)), 5),
                         "series": decimate([round(float(x), 4) for x in V]), "shape": str(p.get("cell_shape", "iso"))}
        if V.var() > 0:
            res["volume"]["bulk_modulus_gpa"] = round(float(kT_ * V.mean() / V.var() / units.GPa), 3)
        rv = split_rhat(vv)
        if rv is not None and rv > 1.05:
            warnings.append(L(f"Hacim yakınsamadı: R̂ = {rv:.2f}. Daha uzun çalıştırın.", f"The volume has not converged: R-hat = {rv:.2f}. Run longer."))
        res["volume"]["rhat"] = None if rv is None or not np.isfinite(rv) else round(rv, 4)
    if fixed:
        warnings.append(L(f"{len(fixed)} atom sabit tutuldu; ısı sığası ve atom başına değerler bütün atomlara bölünür.",
                          f"{len(fixed)} atoms were kept fixed; the heat capacity and per-atom values are divided by all atoms."))
    ba = {}
    if n_steps:
        parts = [block_average(c) for c in used]
        ba = {"error": float(np.sqrt(sum(x["error"] ** 2 for x in parts))) / len(parts), "plateau": all(x["plateau"] for x in parts)}
        if len(used) >= 4:          # independent chains: their own spread is a second, assumption-free estimate
            ba["error"] = max(ba["error"], float(np.std([c.mean() for c in used], ddof=1) / np.sqrt(len(used))))
    cv = heat_capacity(e, T, nat, tau=tau)
    res["energy_error_ev_atom"] = round(ba["error"] / nat, 7) if ba and np.isfinite(ba.get("error", np.nan)) else None
    res["energy_error_plateau"] = bool(ba.get("plateau")) if ba else False
    res["cv_kb_atom"] = round(cv["cv_kb_atom"], 4) if cv["cv_kb_atom"] is not None else None
    res["cv_error_kb_atom"] = round(cv["error"], 4) if cv["error"] is not None else None
    if n_steps and not res["energy_error_plateau"]:
        warnings.append(L("Enerjinin hata çubuğu blok uzunluğuyla hâlâ büyüyor: zincir özilinti süresine göre kısa, hata olduğundan küçük görünebilir.",
                          "The energy error bar still grows with the block length: the chain is short for its correlation time and the error may be underestimated."))
    if npt:
        res["cv_kb_atom"] = res["cv_error_kb_atom"] = None      # energy fluctuations give Cv only at constant volume
        cv = {"cv_kb_atom": None, "blocks_long_enough": True}
    if cv["cv_kb_atom"] is not None and not cv["blocks_long_enough"]:
        warnings.append(L("Isı sığasının hata çubuğu için bloklar özilinti süresine göre kısa: hata olduğundan küçük olabilir; zinciri uzatın.",
                          "The heat-capacity blocks are short compared with the correlation time: the error may be underestimated; run longer."))
    if pt is not None:
        rows = []
        for k, (tk, ek) in enumerate(zip(pt["temperatures"], pt["energies"])):
            ek = np.asarray(ek, float)
            tk_tau = mc_autocorr_time(ek)[0]
            bk = block_average(ek)
            ck = heat_capacity(ek, tk, nat, tau=tk_tau)
            rows.append({"temperature_k": round(tk, 2), "mean_energy_ev_atom": round(float(ek.mean()) / nat, 7),
                         "energy_error_ev_atom": round(bk["error"] / nat, 7) if np.isfinite(bk["error"]) else None,
                         "cv_kb_atom": round(ck["cv_kb_atom"], 4) if ck["cv_kb_atom"] is not None else None,
                         "cv_error_kb_atom": round(ck["error"], 4) if ck["error"] is not None else None,
                         "acceptance": round(pt["acceptance_prod"][k], 4), "step_final_a": round(pt["step_final"][k], 5)})
        swaps = [{"pair": f"{pt['temperatures'][i]:.0f}-{pt['temperatures'][i + 1]:.0f}", "tried": pt["swap_tried"][i],
                  "accepted": pt["swap_accepted"][i],
                  "rate": round(pt["swap_accepted"][i] / pt["swap_tried"][i], 4) if pt["swap_tried"][i] else None}
                 for i in range(len(pt["swap_tried"]))]
        res["tempering"] = {"temperatures_k": [round(x, 2) for x in pt["temperatures"]], "replicas": rows, "swaps": swaps,
                            "swap_every": int(float(p.get("swap_every", 10))), "round_trips": pt["round_trips"]}
        low = [w for w in swaps if w["rate"] is not None and w["rate"] < 0.1]
        if low:
            warnings.append(L(f"Paralel tavlama: {', '.join(w['pair'] for w in low)} K arasında yer değiştirme oranı %10'un altında; "
                              "sıcaklıkları sıklaştırın (daha çok kopya) ya da en yüksek sıcaklığı düşürün.",
                              f"Parallel tempering: swap rate below 10% between {', '.join(w['pair'] for w in low)} K; "
                              "use more replicas or a lower top temperature."))
        if pt["round_trips"] == 0:
            warnings.append(L("Paralel tavlama: hiçbir yapı en düşükten en yükseğe gidip geri dönmedi; sıcaklıklar arasında bilgi taşınmadı, zinciri uzatın.",
                              "Parallel tempering: no configuration travelled from the lowest to the highest temperature and back; run longer."))
        warnings.append(L(f"Paralel tavlama her adımda {len(temps)} enerji hesabı yapar (kopya başına bir).",
                          f"Parallel tempering costs {len(temps)} energy evaluations per step (one per replica)."))
    if frames:
        try:
            rd = _rdf(frames, {"rdf_rmax": p.get("rdf_rmax", 6.0), "rdf_nbins": 200, "rdf_pairs": True})
            if rd:
                res["rdf"] = rd
        except Exception as exc:
            res["rdf"] = {"error": str(exc)}
    if unc_label:
        res["uncertainty"] = unc
        if unc["n_flagged"]:
            warnings.append(L(f"{unc['n_flagged']} karede iki model arasındaki kuvvet farkı {str(thr).replace('.', ',')} eV/Å eşiğini aştı: model bu bölgede güvenilmez olabilir. "
                              "Bu kareler mc_flagged_frames.extxyz dosyasında; Aktif Öğrenme'ye aday olarak gönderilebilir.",
                              f"On {unc['n_flagged']} frames the force difference between the two models exceeded {thr} eV/Å: the model may be "
                              "unreliable there. These frames are in mc_flagged_frames.extxyz and can be sent to Active Learning as candidates."))
    low_acc = {k: v[1] / v[0] for k, v in r["moves"].items() if v[0] >= 50 and v[1] / v[0] < 0.01}
    if low_acc:
        nm = {"atom": L("tek atom", "single atom"), "all": L("tüm atomları sarsma", "shaking all atoms"), "molecule": L("su molekülü", "water molecule"),
              "swap": L("değiş tokuş", "swap"), "trajectory": L("kısa MD", "short MD"), "volume": L("hacim", "volume")}
        warnings.append(L(f"Neredeyse hiç kabul edilmeyen hamle: {', '.join(nm[k] for k in low_acc)}. Bu hamle zincire katkı vermiyor.",
                          f"Moves almost never accepted: {', '.join(nm[k] for k in low_acc)}. They add nothing to the chain."))
    if r["acceptance_prod"] < 0.10:
        warnings.append(L("Kabul oranı çok düşük: adım çok büyük, zincir takılıyor.", "Acceptance very low: step too large, the chain sticks."))
    elif r["acceptance_prod"] > 0.70 and method != "hmc":
        warnings.append(L("Kabul oranı çok yüksek: adım çok küçük, yapı uzayı yavaş taranıyor.", "Acceptance very high: step too small, slow exploration."))
    if n_saved[0] and res["ess_saved"] < 0.5 * n_saved[0]:
        warnings.append(L("Kareler hâlâ ilişkili: daha seyrek kare alın ya da zinciri uzatın.", "Snapshots are still correlated: thin more or run longer."))
    warnings.append(L("Zincir modele güvenir: model yanlışsa yanlış bölgeleri tarar.", "The chain trusts the model: where it is wrong, the chain visits wrong regions."))
    files = ([str(samples_path)] if samples_path.exists() else []) + ([str(flagged_path)] if flagged_path.exists() else [])
    files += save_structure(atoms, d, "mc_last_frame")
    return dict(results=res, files=files, out_atoms=atoms, warnings=warnings)


# ---------------------------------------------------------------------------
# Grand-canonical Monte Carlo (Workbench step "gcmc", plan stage 8)
# ---------------------------------------------------------------------------
# Rigid guest molecules (water by default) are inserted, deleted, moved and turned inside a host structure at fixed
# temperature T, volume V and chemical potential mu. mu is set by the fugacity f of an ideal reservoir of the same rigid
# molecule: f = P for an ideal gas, or a fugacity the user enters. Acceptance (Frenkel & Smit, Understanding Molecular
# Simulation, 2nd ed., ch. 5.6 and 11; rigid molecule, orientation drawn uniformly):
#   insertion  min(1, beta f V / (N + 1) * exp(-beta (U_new - U_old - E_mol)))
#   deletion   min(1, N / (beta f V) * exp(-beta (U_new + E_mol - U_old)))
# E_mol is the energy of one isolated molecule from the same model (relaxed with it), so the model's total energies give
# the guest-host and guest-guest interaction. Configurations in which a guest atom is closer than d_min to any other
# atom have zero weight (hard core): insertions, moves and deletions that would need one are refused without an energy
# call, which keeps detailed balance and saves time (deletions need no check: from an allowed state the removed guest
# is far enough by construction). With an insertion region (a fractional z range), V is the region
# volume and N counts the guests whose centre of mass is inside it. The step is kept apart from "mc" so that chain
# stays identical to Active Learning's.

# Insertion, deletion and rigid moves need energies only, but the model calculators also work out forces and stress at every
# call, which costs more than the energy itself. EnergyOnly asks the same calculator for the energy alone. The energy is the
# same number: the force pass comes after it and does not change it. Everything that needs forces (relaxing the molecule, the
# check model) still gets them, from the unchanged calculator.

@contextlib.contextmanager
def _set_for_now(obj, name, value):
    """Set an attribute on this one object and undo it afterwards, also after an error."""
    d = vars(obj)
    had, old = name in d, d.get(name)
    setattr(obj, name, value)
    try:
        yield
    finally:
        if had:
            setattr(obj, name, old)
        else:
            delattr(obj, name)


@contextlib.contextmanager
def _forces_off_sevenn(calc):
    import torch
    import sevenn._keys as KEY

    class NoForce(torch.nn.Module):
        def get_grad_key(self):
            return KEY.EDGE_VEC

        def forward(self, data):
            e = data[KEY.PRED_TOTAL_ENERGY]
            data[KEY.PRED_FORCE] = torch.zeros(int(data[KEY.NUM_ATOMS].sum()), 3, dtype=e.dtype, device=e.device)
            data[KEY.PRED_STRESS] = torch.zeros(6, dtype=e.dtype, device=e.device)
            return data
    mods = calc.model._modules
    old = mods["force_output"]            # KeyError: a model built differently, the caller goes back to the full calculation
    mods["force_output"] = NoForce()
    try:
        with torch.no_grad():
            yield
    finally:
        mods["force_output"] = old


@contextlib.contextmanager
def _forces_off_mace(calc):
    import torch

    with contextlib.ExitStack() as st:
        for m in calc.models:
            full = m.forward

            def energy_forward(data, *a, _full=full, **k):
                k.update(compute_force=False, compute_stress=False, training=False)
                return _full(data, *a, **k)
            st.enter_context(_set_for_now(m, "forward", energy_forward))
        st.enter_context(torch.no_grad())
        yield


@contextlib.contextmanager
def _forces_off_orb(calc):
    import torch

    mod = sys.modules[type(calc.model).__module__]
    if not hasattr(mod, "compute_gradient_forces_and_stress"):
        raise NotImplementedError("this version of orb-models is built differently")

    def none(energy=None, positions=None, compute_stress=True, **_k):
        return torch.zeros_like(positions), torch.zeros(1, 6) if compute_stress else None, torch.zeros(1, 3, 3)
    with _set_for_now(mod, "compute_gradient_forces_and_stress", none), torch.no_grad():
        yield


@contextlib.contextmanager
def _forces_off_mattersim(calc):
    import torch

    full = calc.potential.forward

    def energy_forward(inp, *a, **k):
        k.update(include_forces=False, include_stresses=False)
        out = full(inp, **k)
        out["forces"], out["stresses"] = torch.zeros_like(inp["atom_pos"]), torch.zeros(1, 3, 3)
        return out
    with _set_for_now(calc.potential, "forward", energy_forward), torch.no_grad():
        yield


@contextlib.contextmanager
def _forces_off_chgnet(calc):
    import torch

    full = calc.calculate
    with _set_for_now(calc, "calculate", lambda *a, **k: full(*a, **dict(k, task="e"))), torch.no_grad():
        yield


FORCES_OFF = {"SevenNetCalculator": _forces_off_sevenn, "MACECalculator": _forces_off_mace, "ORBCalculator": _forces_off_orb,
              "MatterSimCalculator": _forces_off_mattersim, "CHGNetCalculator": _forces_off_chgnet}


def _forces_off_for(calc):
    """The way to leave out the forces for this calculator (its class or a class it is made from), or None. A direct ORB model
    gives the forces in the same pass as the energy: there is nothing to leave out."""
    if getattr(calc, "conservative", None) is False:
        return None
    return next((FORCES_OFF[c.__name__] for c in type(calc).__mro__ if c.__name__ in FORCES_OFF), None)


class EnergyOnly:
    """The model's energy without its forces; get_forces still gives them, from the full calculation. Made by energy_only()."""

    def __init__(self, calc):
        self.calc, self.on, self.reason = calc, True, None
        self.parts = [(float(q), c) for q, c in zip(calc.mixer.weights, calc.mixer.calcs)] if hasattr(calc, "mixer") else [(None, calc)]
        self.ways = [_forces_off_for(c) for _q, c in self.parts]

    def set_atoms(self, atoms):                                     # ASE calls this at ``atoms.calc = ...`` when it exists
        f = getattr(self.calc, "set_atoms", None)
        if f is not None:
            f(atoms)

    def _energy(self, atoms):
        es = []
        for (_q, c), way in zip(self.parts, self.ways):
            if way is None:                                         # D3: torch-dftd works out only what is asked for
                es.append(c.get_property("energy", atoms))
                continue
            try:
                with way(c):
                    es.append(c.get_property("energy", atoms))
            finally:                                                # the zeros in place of the forces must never be read later
                c.results = {k: v for k, v in c.results.items() if k in ("energy", "free_energy")}
        return es[0] if self.parts[0][0] is None else sum(q * e for (q, _c), e in zip(self.parts, es))

    def forget(self):
        """Drop what the calculators remember of the last geometry."""
        for c in [self.calc] + [c for _q, c in self.parts]:
            c.atoms, c.results = None, {}

    def get_potential_energy(self, atoms=None, force_consistent=False):
        if self.on:
            try:
                return self._energy(atoms)
            except Exception as exc:
                self.on, self.reason = False, f"{type(exc).__name__}: {exc}"
                self.forget()
                log(f"[WARN] energy-only calculation failed ({self.reason}); going on with the full calculation")
        return self.calc.get_potential_energy(atoms)

    def get_forces(self, atoms=None):
        return self.calc.get_forces(atoms)


def energy_only(calc, atoms, e_full):
    """``calc`` giving energies without forces, or ``calc`` itself when that is not possible for this model. ``atoms`` and its
    energy ``e_full`` from the full calculation: the short way must give the same energy there before it is used."""
    if os.environ.get("MLIP_GCMC_FULL") == "1":                     # to compare the two ways
        log("[GCMC] full calculation at every step (MLIP_GCMC_FULL=1)")
        return calc
    eo = EnergyOnly(calc)
    if not any(eo.ways):
        return calc
    try:
        eo.forget()
        t = atoms.copy()
        eo.set_atoms(t)
        e = float(eo._energy(t))
        why = None if abs(e - e_full) <= 1e-5 + 1e-6 * abs(e_full) else f"energy differs by {e - e_full:+.2e} eV"
    except Exception as exc:
        why = f"{type(exc).__name__}: {exc}"
    eo.forget()
    if why:
        log(f"[GCMC] energy-only calculation is not used for this model ({why}); forces are calculated at every step")
        return calc
    log("[GCMC] energies are calculated without forces (same energies, less time)")
    return eo


EV_A3_PER_PA = 6.241509074e-12  # 1 Pa = 1 J/m^3 in eV/A^3
GCMC_MOLECULES = {"water": "H2O", "co2": "CO2", "ch4": "CH4", "n2": "N2", "h2": "H2", "ar": "Ar"}


def parse_numlist(text):
    """'0,1; 1; 3' or '0.1 1 3' -> [0.1, 1.0, 3.0]. ';' and spaces separate values and a comma is a decimal point;
    a comma right after a value is dropped, so '0.1, 1, 3' works too. Raises ValueError on anything else."""
    import re as _re

    out = []
    for tok in _re.split(r"[;\s]+", str(text or "").strip()):
        tok = tok.strip().rstrip(",")
        if tok:
            out.append(float(tok.replace(",", ".")))
    return out


def gcmc_template(p):
    """The guest molecule (no cell, no pbc) and its label."""
    name = str(p.get("molecule", "water"))
    if name == "file":
        path = str(p.get("molecule_file", "") or "").strip()
        if not path:
            raise ValueError(L("Molekül dosyası seçilmedi.", "No molecule file was chosen."))
        m = read(path)
        m = m[0] if isinstance(m, list) else m
        label = Path(path).stem
    elif name == "ar":
        m, label = Atoms("Ar"), "Ar"
    elif name in GCMC_MOLECULES:
        from ase.build import molecule as _molecule

        m, label = _molecule(GCMC_MOLECULES[name]), GCMC_MOLECULES[name]
    else:
        raise ValueError(f"unknown molecule '{name}'")
    if len(m) > 20:
        raise ValueError(L("Molekül şablonu 20 atomdan büyük olamaz.", "The molecule template cannot have more than 20 atoms."))
    return Atoms(m.get_chemical_symbols(), positions=m.positions), label


def gcmc_reference(ctx, calc, mol, relax=True):
    """Energy of one isolated guest with the same model (after a relaxation, unless switched off).
    Returns (positions relative to the centre of mass, energy, relaxed molecule)."""
    m = mol.copy()
    ext = float(np.ptp(m.positions, axis=0).max()) if len(m) > 1 else 0.0
    box = max(20.0, ext + 16.0)
    m.set_cell([box, box, box])
    m.center()
    if ctx.caps.get("charge_spin"):
        m.info["charge"], m.info["spin"] = 0, 1
    e, err, calls = None, None, 0
    for pbc in (False, True):  # some models want a periodic cell; a 20 A box keeps images out of the cutoff
        try:
            m.pbc = pbc
            m.calc = calc
            if relax and len(m) > 1:
                opt = BFGS(m, logfile=None)
                opt.run(fmax=0.02, steps=300)
                calls += int(opt.nsteps) + 1
            e = float(m.get_potential_energy())
            calls += 1
            if np.isfinite(e):
                break
            e = None
        except Exception as exc:
            err, e = exc, None
    if e is None:
        raise RuntimeError(L(f"Tek molekülün enerjisi hesaplanamadı: {err}", f"The energy of the single molecule could not be computed: {err}"))
    w = m.get_masses()
    com = (w[:, None] * m.positions).sum(0) / w.sum()
    m.info["energy_calls"] = calls
    return m.positions - com, e, m


# critical temperature (K), critical pressure (Pa), acentric factor (NIST reference equations of state)
PR_GASES = {"water": (647.096, 22.064e6, 0.3443), "co2": (304.128, 7.3773e6, 0.22394), "ch4": (190.564, 4.5992e6, 0.01142),
            "n2": (126.192, 3.3958e6, 0.0372), "h2": (33.145, 1.2964e6, -0.219), "ar": (150.687, 4.863e6, -0.00219)}


def peng_robinson_fugacity(gas, temperature_k, pressure_pa):
    """(fugacity in Pa, True when the stable phase at this T and P is the liquid) from the Peng-Robinson equation of state
    (Ind. Eng. Chem. Fundam. 15, 59 (1976)); of several roots the one with the lowest fugacity is the stable phase."""
    tc, pc, om = PR_GASES[gas]
    T, P = float(temperature_k), float(pressure_pa)
    kappa = 0.37464 + 1.54226 * om - 0.26992 * om * om
    alpha = (1.0 + kappa * (1.0 - np.sqrt(T / tc))) ** 2
    A = 0.45724 * alpha * (P / pc) / (T / tc) ** 2
    B = 0.07780 * (P / pc) / (T / tc)
    z = np.roots([1.0, B - 1.0, A - 3.0 * B * B - 2.0 * B, -(A * B - B * B - B ** 3)])
    z = sorted(float(x.real) for x in z if abs(x.imag) < 1e-9 and x.real > B)
    r2 = np.sqrt(2.0)
    ln_phi = [x - 1.0 - np.log(x - B) - A / (2.0 * r2 * B) * np.log((x + (1.0 + r2) * B) / (x + (1.0 - r2) * B)) for x in z]
    k = int(np.argmin(ln_phi))
    return P * float(np.exp(ln_phi[k])), bool(len(z) > 1 and k == 0 and z[-1] - z[0] > 1e-6)


def peng_robinson_mixture(gases, y, temperature_k, pressure_pa, kij=None, root=None):
    """(ln of the fugacity coefficients, True when the stable phase is a liquid, root used: "gas" or "liquid") of a mixture with
    the van der Waals mixing rules: a = sum y_i y_j sqrt(a_i a_j) (1 - k_ij), b = sum y_i b_i. ``kij``: {(i, j): value}, 0 when
    not given. For one gas it is peng_robinson_fugacity. ``root`` keeps a chosen root (for derivatives)."""
    T, P = float(temperature_k), float(pressure_pa)
    y = np.asarray(y, float)
    tc, pc, om = (np.array([PR_GASES[g][k] for g in gases], float) for k in range(3))
    kappa = 0.37464 + 1.54226 * om - 0.26992 * om * om
    alpha = (1.0 + kappa * (1.0 - np.sqrt(T / tc))) ** 2
    a = 0.45724 * alpha * (P / pc) / (T / tc) ** 2              # A_i and B_i, already dimensionless
    b = 0.07780 * (P / pc) / (T / tc)
    k = np.zeros((len(y), len(y)))
    for (i, j), v in (kij or {}).items():
        k[i, j] = k[j, i] = float(v)
    aij = np.sqrt(np.outer(a, a)) * (1.0 - k)
    A, B, s_ = float(y @ aij @ y), float(y @ b), aij @ y
    z = np.roots([1.0, B - 1.0, A - 3.0 * B * B - 2.0 * B, -(A * B - B * B - B ** 3)])
    z = sorted(float(x.real) for x in z if abs(x.imag) < 1e-9 and x.real > B)
    r2 = np.sqrt(2.0)

    def ln_phi(x):
        return (b / B * (x - 1.0) - np.log(x - B)
                - A / (2.0 * r2 * B) * (2.0 * s_ / A - b / B) * np.log((x + (1.0 + r2) * B) / (x + (1.0 - r2) * B)))
    if root is not None:
        return ln_phi(z[-1] if root == "gas" else z[0]), root == "liquid", root
    g = [float(y @ ln_phi(x)) for x in z]                          # the stable phase has the lowest Gibbs energy
    n = int(np.argmin(g))
    liquid = bool(len(z) > 1 and n == 0 and z[-1] - z[0] > 1e-6)
    return ln_phi(z[n]), liquid, "liquid" if liquid else "gas"


def pr_residual_enthalpy(gases, y, temperature_k, pressure_pa, kij=None):
    """Partial molar residual enthalpy (eV per molecule) of each gas: -k T^2 d(ln phi_i)/dT at constant P and y. The heat given
    off on adsorption is counted from the enthalpy of the gas, which for a real gas is lower than the ideal-gas value."""
    T, h = float(temperature_k), 0.05
    root = peng_robinson_mixture(gases, y, T, pressure_pa, kij)[2]
    up, dn = (peng_robinson_mixture(gases, y, T + x, pressure_pa, kij, root)[0] for x in (h, -h))
    return -units.kB * T * T * (up - dn) / (2.0 * h)


GCMC_MAX_GASES = 4


def gcmc_gases(p):
    """The gases of the reservoir: [{"name", "file", "y"}]. One gas: y = 1. In a mixture the amounts are entered in mole per cent
    for all but the last gas, which is the rest."""
    n = max(1, min(GCMC_MAX_GASES, int(float(p.get("n_gases", 1) or 1))))
    if str(p.get("gcmc_mode", "isotherm")) == "widom":
        n = 1
    out = []
    for k in range(1, n + 1):
        tail = "" if k == 1 else f"_{k}"
        default = ("water", "n2", "ch4", "h2")[k - 1]
        out.append({"name": str(p.get("molecule" + tail, default)), "file": str(p.get("molecule_file" + tail, "") or "").strip()})
    if n == 1:
        out[0]["y"] = 1.0
        return out
    pct = [float(str(p.get(f"y_{k}", 0) or 0).replace(",", ".")) for k in range(1, n)]
    if any(v <= 0 for v in pct) or sum(pct) >= 100.0:
        raise ValueError(L("Karışım: her gazın payı sıfırdan büyük, toplamı %100'den küçük olmalı (kalan son gazındır).",
                           "Mixture: every share must be above zero and their sum below 100 % (the rest is the last gas)."))
    for g, v in zip(out, pct + [100.0 - sum(pct)]):
        g["y"] = v / 100.0
    keys = [(g["name"], g["file"] if g["name"] == "file" else "") for g in out]
    if len(set(keys)) < len(keys):
        raise ValueError(L("Karışımda aynı gaz iki kez var.", "The same gas is in the mixture twice."))
    return out


def parse_kij(text, names):
    """'co2-n2: -0,02; co2-ch4: 0.09' -> {(i, j): value} for the gases of the mixture. Unknown names raise ValueError."""
    out = {}
    low = [str(x).lower() for x in names]
    alias = {v.lower(): k for k, v in GCMC_MOLECULES.items()}
    for part in str(text or "").split(";"):
        if not part.strip():
            continue
        pair, _, val = part.partition(":")
        ends = [alias.get(x.strip().lower(), x.strip().lower()) for x in pair.split("-")]
        if len(ends) != 2 or not val.strip() or any(x not in low for x in ends) or ends[0] == ends[1]:
            raise ValueError(L(f"k_ij anlaşılmadı: '{part.strip()}'. Örnek: co2-n2: -0,02", f"k_ij not understood: '{part.strip()}'. Example: co2-n2: -0.02"))
        i, j = sorted(low.index(x) for x in ends)
        out[(i, j)] = float(val.strip().replace(",", "."))
    return out


# Lowest interaction energy of two guest molecules (electronic, kJ/mol): ab initio values at or near the complete basis set limit.
# They are compared with the lowest pair energy of the chosen model before an isotherm (stage 51).
PAIR_REFERENCES = {
    "water": (-21.0, "Klopper et al., Phys. Chem. Chem. Phys. 2, 2227 (2000)"),              # De = 21.0 +- 0.2 kJ/mol
    "co2": (-6.02, "Hellmann, Chem. Phys. Lett. 613, 133 (2014)"),                           # 723.5 K, slipped parallel
    "ch4": (-2.28, "Hellmann et al., J. Chem. Phys. 128, 214303 (2008)"),                    # 273.9 K, the surface without the zero-point correction
    "n2": (-1.31, "Hellmann, Mol. Phys. 111, 387 (2013)"),                                   # 157.14 K
    "h2": (-0.475, "Patkowski et al., J. Chem. Phys. 129, 094304 (2008)"),                   # 57.12 K, T-shaped
    "ar": (-1.19, "Patkowski and Szalewicz, J. Chem. Phys. 133, 094304 (2010)"),             # 99.351 cm-1 at 3.762 A
}
# ... and of two different molecules, for mixtures
CROSS_REFERENCES = {
    ("co2", "n2"): (-3.96, "Crusius et al., J. Chem. Phys. 148, 214306 (2018)"),              # 475.76 K at 3.677 A
    ("ch4", "co2"): (-4.16, "Hellmann et al., J. Chem. Thermodyn. (2016), doi 10.1016/j.jct.2016.07.034"),   # 500.0 K, the surface as calculated
}


def guest_pair_minimum(energy, energy_forces, rel, d_min=1.5, n_orient=40, n_refine=4, rel2=None):
    """Lowest interaction energy of two rigid molecules (``rel``: positions about the centre of mass; ``rel2``: of the second one when
    it is another molecule) and the curve along the line between them. ``energy(pos)`` and ``energy_forces(pos)`` take the positions of both molecules and give eV (above two separate
    molecules) and eV/A. Orientations are tried at several closest contacts, the best ones are refined with all six rigid degrees
    of freedom. Contacts below ``d_min`` do not count: GCMC never makes them either. Own random numbers: the chain is not affected."""
    from scipy.optimize import minimize
    from scipy.spatial.transform import Rotation

    rel = np.asarray(rel, float)
    other = rel if rel2 is None else np.asarray(rel2, float)
    n, n2, rng, calls = len(rel), len(other), np.random.default_rng(0), [0]
    atoms_only = n == 1 and n2 == 1
    best = {"e": np.inf, "pos": None, "contact": None}

    def contact(b):
        return float(np.linalg.norm(rel[:, None] - b[None], axis=2).min())

    def keep(e, b):
        if np.isfinite(e) and e < best["e"] and contact(b) >= d_min:
            best.update(e=float(e), pos=b.copy(), contact=contact(b))

    def at_contact(rb, u, c):
        """Second molecule moved along u to the largest distance at which the closest contact is c."""
        far = 0.0
        for a in rel:
            dv = rb - a
            q = dv @ u
            disc = q * q - (dv * dv).sum(1) + c * c
            if (disc >= 0).any():
                far = max(far, float((-q + np.sqrt(np.where(disc >= 0, disc, np.nan)))[disc >= 0].max()))
        return rb + far * u

    starts = []
    contacts = [c for c in (np.arange(3.0, 5.01, 0.1) if atoms_only else (1.9, 2.3, 2.7, 3.1, 3.5, 4.0)) if c >= d_min]
    for _ in range(1 if atoms_only else n_orient):
        rb = other @ (_random_rotation(rng).T if n2 > 1 else np.eye(3))
        u = rng.normal(size=3)
        u /= np.linalg.norm(u)
        es = []
        for c in contacts:
            b = at_contact(rb, u, c)
            calls[0] += 1
            e = float(energy(np.vstack([rel, b])))
            keep(e, b)
            es.append((e if np.isfinite(e) else np.inf, len(starts), b))
        starts.append(min(es, key=lambda x: x[0]))
    starts.sort(key=lambda x: x[0])
    h = 1e-5
    for _e, _i, b0 in starts[:n_refine]:
        com = b0.mean(0)
        r0 = b0 - com

        def place(x):
            return com + x[:3] + Rotation.from_rotvec(x[3:]).apply(r0)

        def fun(x):
            b = place(x)
            c = contact(b)
            if c < d_min:                                           # a wall: the search turns back, the model is not asked
                gw = np.zeros(6)
                for k in range(6 if n2 > 1 else 3):
                    dx = np.zeros(6)
                    dx[k] = h
                    gw[k] = -1e3 * (contact(place(x + dx)) - contact(place(x - dx))) / (2 * h)
                return 1e3 * (1.0 + d_min - c), gw
            calls[0] += 1
            e, f = energy_forces(np.vstack([rel, b]))
            keep(e, b)
            fb = np.asarray(f)[n:]
            g = np.zeros(6)
            g[:3] = -fb.sum(0)
            for k in range(3, 6) if n2 > 1 else ():
                dx = np.zeros(6)
                dx[k] = h
                g[k] = -(fb * (place(x + dx) - place(x - dx))).sum() / (2 * h)
            return e * 96.485332, g * 96.485332
        minimize(fun, np.zeros(6), jac=True, method="L-BFGS-B", bounds=[(-4.0, 4.0)] * 3 + [(None, None)] * 3, options={"maxiter": 40, "maxfun": 60, "gtol": 0.05, "ftol": 1e-6})
    if best["pos"] is None:
        raise ValueError("no finite pair energy")
    p0 = best["pos"].copy()
    sep = p0.mean(0) - rel.mean(0)
    r = float(np.linalg.norm(sep))
    ds, es = [], []
    for s in (-0.4, -0.2, 0.0, 0.2, 0.4, 0.7, 1.0, 1.5, 2.0, 3.0, 4.0) if r > 1e-6 else ():
        b = p0 + s * sep / r
        if contact(b) >= d_min:
            calls[0] += 1
            e = float(energy(np.vstack([rel, b])))
            keep(e, b)                                              # direct forces need not lead to the lowest energy (ORB-v2)
            if np.isfinite(e):
                ds.append(round(r + s, 4))
                es.append(round(e * 96.485332, 4))
    r = float(np.linalg.norm(best["pos"].mean(0) - rel.mean(0)))
    return {"e_kj_mol": best["e"] * 96.485332, "distance_a": r, "contact_a": best["contact"], "positions": np.vstack([rel, best["pos"]]),
            "curve_a": ds, "curve_kj_mol": es, "calls": calls[0]}


def guest_pair_check(ctx, calc, rel, symbols, e_mol, mol, name, label, temperature_k, d_min, second=None):
    """Does the model attract two guests to each other as strongly as it should? (result for the record, warning text or None).
    ``second``: {"rel", "symbols", "e_mol", "name", "label"} of another molecule: the pair of the two different ones.
    The limit is RT, not a fitted number: beyond it the Boltzmann weight of a pair in contact is wrong by more than a factor e."""
    t0 = time.time()
    s2 = second or {"rel": rel, "symbols": symbols, "e_mol": e_mol, "name": name, "label": label}
    pair_symbols, e_two = list(symbols) + list(s2["symbols"]), e_mol + s2["e_mol"]
    ext = max(float(np.ptp(x, axis=0).max()) if len(x) > 1 else 0.0 for x in (rel, s2["rel"]))
    box = max(30.0, 3.0 * ext + 20.0) if len(rel) > 1 or len(s2["rel"]) > 1 else 30.0

    def dimer(pos, c):
        a = Atoms(pair_symbols, positions=pos + box / 2, cell=[box] * 3, pbc=mol.pbc)      # as for the single molecule
        if ctx.caps.get("charge_spin"):
            a.info["charge"], a.info["spin"] = 0, 1
        a.calc = c
        return a

    def energy(pos):
        return float(dimer(pos, calc).get_potential_energy()) - e_two

    def energy_forces(pos):
        a = dimer(pos, ctx.calc)
        f = a.get_forces()
        return float(a.get_potential_energy()) - e_two, f

    m = guest_pair_minimum(energy, energy_forces, rel, d_min, rel2=None if second is None else s2["rel"])
    e, rt = m["e_kj_mol"], 8.314462618e-3 * float(temperature_k)
    if second is None:
        ref, src = PAIR_REFERENCES.get(name, (None, None))
        two_tr, two_en = f"iki {label} molekülünü", f"two {label} molecules"
    else:
        ref, src = CROSS_REFERENCES.get(tuple(sorted((name, s2["name"]))), (None, None))
        two_tr, two_en = f"{label} ile {s2['label']} moleküllerini", f"{label} and {s2['label']}"
        label = f"{label}-{s2['label']}"
    diff = None if ref is None else e - ref
    status = "no_reference" if ref is None else "too_strong" if diff < -rt else "too_weak" if diff > rt else "ok"
    out = {"molecules": label, "e_min_kj_mol": round(e, 3), "distance_a": round(m["distance_a"], 3), "contact_a": round(m["contact_a"], 3), "reference_kj_mol": ref,
           "reference": src, "difference_kj_mol": None if diff is None else round(diff, 3), "limit_kj_mol": round(rt, 3), "status": status,
           "curve": {"distance_a": m["curve_a"], "e_kj_mol": m["curve_kj_mol"]}, "energy_calls": m["calls"], "seconds": round(time.time() - t0, 1)}
    log(f"[GCMC] guest-guest check ({m['calls']} small calculations, {out['seconds']} s): lowest pair energy {e:.2f} kJ/mol, "
        + (f"no reference for {label}" if ref is None else f"reference {ref:g} kJ/mol ({src}), limit RT = {rt:.2f} kJ/mol: {status}"))

    def tr(x, k=1):
        return f"{x:.{k}f}".replace(".", ",")
    note = None
    no_d3 = (ctx.spec.get("d3_dispersion", "none") or "none") == "none" and not data_dispersion(ctx.spec) and not d3_blocker(ctx.spec)
    if status in ("too_strong", "too_weak"):
        fac = float(np.exp(min(abs(diff) / rt, 50.0)))
        fs = f"{fac:.0f}" if fac < 1e4 else f"{fac:.0e}"
        fs1, fs2 = (fs, fs) if fac >= 10 else (tr(fac), f"{fac:.1f}")
        if status == "too_strong":
            note = L(f"Ön sınama: model {two_tr} birbirine fazla çekiyor. En düşük çift enerjisi {tr(e)} kJ/mol, referans {tr(ref)} kJ/mol "
                     f"({src}). Fark RT'yi ({tr(rt)} kJ/mol) aşıyor: {temperature_k:g} K'de değen iki molekülün ağırlığı yaklaşık {fs1} kat büyük çıkar, "
                     "yükleme fazla ve gözenek erken dolabilir. İzotermi kullanmadan önce başka bir modelle kıyaslayın. Sıfır yüklemedeki Henry sabiti "
                     "(Widom) bu hatadan etkilenmez.",
                     f"Pre-check: the model attracts {two_en} too strongly. The lowest pair energy is {e:.1f} kJ/mol, the reference {ref:.1f} kJ/mol "
                     f"({src}). The difference exceeds RT ({rt:.1f} kJ/mol): at {temperature_k:g} K two molecules in contact get a weight about {fs2} times too "
                     "large, so the loading can come out high and the pores fill too early. Compare with another model before using the isotherm. The Henry "
                     "constant at zero loading (Widom) is not affected by this error.")
        else:
            note = L(f"Ön sınama: model {two_tr} birbirine az çekiyor. En düşük çift enerjisi {tr(e)} kJ/mol, referans {tr(ref)} kJ/mol "
                     f"({src}). Fark RT'yi ({tr(rt)} kJ/mol) aşıyor: {temperature_k:g} K'de değen iki molekülün ağırlığı yaklaşık {fs1} kat küçük çıkar, "
                     "yüksek basınçta yükleme düşük olabilir. " + ("Dispersiyonu (D3) açıp kıyaslayın." if no_d3 else "Başka bir modelle kıyaslayın."),
                     f"Pre-check: the model attracts {two_en} too weakly. The lowest pair energy is {e:.1f} kJ/mol, the reference {ref:.1f} kJ/mol "
                     f"({src}). The difference exceeds RT ({rt:.1f} kJ/mol): at {temperature_k:g} K two molecules in contact get a weight about {fs2} times too "
                     "small, so the loading at higher pressure can come out low. "
                     + ("Turn dispersion (D3) on and compare." if no_d3 else "Compare with another model."))
        log("[WARN] " + note)
    return out, note


def jackknife_qst(u, n, kT, tau, n_blocks=20):
    """Isosteric heat kT - cov(U, N) / var(N) in kJ/mol and its jackknife error over blocks."""
    u, n = np.asarray(u, float), np.asarray(n, float)

    def q(a, b):
        v = b.var()
        return (kT - (np.mean(a * b) - a.mean() * b.mean()) / v) * 96.485332 if v > 1e-12 else np.nan
    nb = int(min(n_blocks, max(2, len(n) // max(1, int(5 * tau)))))
    L_ = len(n) // nb
    jk = np.array([q(np.concatenate([u[: i * L_], u[(i + 1) * L_:]]), np.concatenate([n[: i * L_], n[(i + 1) * L_:]])) for i in range(nb)])
    err = float(np.sqrt((nb - 1) / nb * ((jk - jk.mean()) ** 2).sum())) if nb >= 5 and np.all(np.isfinite(jk)) else None
    return float(q(u, n)), err


def _count_blocks(n_steps, tau, n_blocks=20):
    """Number of blocks and their length for a jackknife: at least 5 correlation times each."""
    nb = int(min(n_blocks, max(2, n_steps // max(1, int(5 * tau)))))
    return nb, n_steps // nb


def mixture_heats(u, n, kT, tau, h_res=None):
    """Isosteric heat of each gas of a mixture (kJ/mol) and its jackknife error, from the fluctuations of one chain:
    q_i = kT + h_res,i - sum_j cov(U, N_j) [cov(N, N)^-1]_ji. ``u``: energy of the cell without the energies of the isolated
    molecules, U - E_host - sum_j N_j e_j; ``n``: counts, one column per gas; ``h_res``: residual enthalpy of the gas (0: ideal)."""
    u, n = np.asarray(u, float), np.asarray(n, float)
    c = n.shape[1]
    h = np.zeros(c) if h_res is None else np.asarray(h_res, float)

    def q(a, b):
        out = np.full(c, np.nan)
        live = np.where(b.var(0) > 1e-12)[0]
        if len(live):
            d = b[:, live] - b[:, live].mean(0)
            cov = d.T @ d / len(b)
            if np.linalg.cond(cov) < 1e10:
                out[live] = (kT + h[live] - np.linalg.solve(cov, d.T @ (a - a.mean()) / len(b))) * 96.485332
        return out
    nb, L_ = _count_blocks(len(u), tau)
    jk = np.array([q(np.concatenate([u[: i * L_], u[(i + 1) * L_:]]), np.concatenate([n[: i * L_], n[(i + 1) * L_:]])) for i in range(nb)])
    err = np.sqrt((nb - 1) / nb * ((jk - jk.mean(0)) ** 2).sum(0)) if nb >= 5 else np.full(c, np.nan)
    clean = lambda v: [None if not np.isfinite(x) else float(x) for x in v]  # noqa: E731
    return clean(q(u, n)), clean(err)


def selectivity(n, y, i, j, tau):
    """S_ij = (N_i / N_j) / (y_i / y_j) with its jackknife error. A gas that was never there gives no number but a bound:
    0 molecules in n_eff independent looks mean fewer than 3 / n_eff on average (95 %)."""
    n = np.asarray(n, float)
    m, r = n.mean(0), y[j] / y[i]
    out = {"i": i, "j": j, "value": None, "err": None, "above": None, "below": None}
    few = 3.0 * max(float(tau), 1.0) / len(n)
    if m[i] <= 0 and m[j] <= 0:
        return out
    if m[j] <= 0:
        return {**out, "above": float(m[i] / few * r)}
    if m[i] <= 0:
        return {**out, "below": float(few / m[j] * r)}
    out["value"] = float(m[i] / m[j] * r)
    nb, L_ = _count_blocks(len(n), tau)
    jk = []
    for k in range(nb):
        rest = (n[: k * L_].sum(0) + n[(k + 1) * L_:].sum(0))
        jk.append(rest[i] / rest[j] * r if rest[j] > 0 else np.nan)
    if nb >= 5 and np.all(np.isfinite(jk)):
        out["err"] = float(np.sqrt((nb - 1) / nb * ((np.array(jk) - np.mean(jk)) ** 2).sum()))
    return out


def widom_insertion(atoms, calc, rel, symbols, e_mol, e_host, temperature_k, n_trials, d_min=1.5, zrange=(0.0, 1.0), rng=None, prep=None,
                    progress=None):
    """Widom test-particle insertion into the empty host: the Boltzmann factor of every random insertion (0 when an atom is
    closer than d_min) and its interaction energy. Exact in the limit of zero loading, and every insertion is independent."""
    rng = rng if rng is not None else np.random.default_rng(0)
    cell, pbc = atoms.cell.array, atoms.pbc
    kT = float(temperature_k) * units.kB
    z0, z1 = zrange
    w, du, calls = np.zeros(n_trials), np.zeros(n_trials), 0
    for i in range(n_trials):
        R = _random_rotation(rng) if len(symbols) > 1 else np.eye(3)
        pos = np.array([rng.random(), rng.random(), z0 + (z1 - z0) * rng.random()]) @ cell + rel @ R.T
        if not _too_close(pos, atoms.positions, cell, pbc, d_min):
            t = atoms + Atoms(symbols, positions=pos)
            t.set_constraint()
            if prep is not None:
                prep(t)
            t.calc = calc
            calls += 1
            try:
                e = float(t.get_potential_energy()) - e_host - e_mol
            except Exception:
                e = np.inf
            if np.isfinite(e):
                w[i], du[i] = np.exp(min(-e / kT, 700.0)), e
        if progress is not None and (i + 1) % 100 == 0:
            progress(i + 1, n_trials)
    return {"w": w, "du": du, "calls": calls}


def _random_rotation(rng):
    """Rotation matrix drawn uniformly over all orientations (Shoemake's random unit quaternion)."""
    u1, u2, u3 = rng.random(3)
    a, b = np.sqrt(1.0 - u1), np.sqrt(u1)
    x, y, z, w = a * np.sin(2 * np.pi * u2), a * np.cos(2 * np.pi * u2), b * np.sin(2 * np.pi * u3), b * np.cos(2 * np.pi * u3)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def _too_close(pos, others, cell, pbc, d_min):
    if d_min <= 0 or len(others) == 0 or len(pos) == 0:
        return False
    from ase.geometry import get_distances

    _, dist = get_distances(np.asarray(pos), np.asarray(others), cell=cell, pbc=pbc)
    return bool(dist.min() < d_min)


def gcmc_chain(atoms, calc, n_fw, rel, symbols, e_mol, e_host, temperature_k, fugacity_pa, n_equil, n_prod, thin=10,
               zrange=(0.0, 1.0), d_min=1.5, p_exchange=0.5, p_fw=0.0, step_mol=0.3, rot_deg=30.0, step_fw=0.03,
               adapt=True, rng=None, max_guests=500, prep=None, on_snapshot=None, progress=None, cancelled=None, fixed_fw=()):
    """One grand-canonical chain of one gas at one fugacity: gcmc_mixture_chain with a single species. ``atoms``: host atoms first
    (``n_fw`` of them), then the guests as consecutive blocks in the order of ``symbols``. Returns the guest count and the
    interaction energy (U - E_host - N E_mol) of every production step, the move counts, the final atoms and the number of
    energy calls."""
    gas = [{"rel": rel, "symbols": symbols, "e_mol": e_mol, "fugacity_pa": fugacity_pa}]
    snap = None if on_snapshot is None else (lambda k, a, kinds, keep: on_snapshot(k, a, len(kinds), keep))
    r = gcmc_mixture_chain(atoms, calc, n_fw, gas, e_host, temperature_k, n_equil, n_prod, thin, zrange, d_min, p_exchange, p_fw, 0.0, step_mol,
                           rot_deg, step_fw, adapt, rng, max_guests, prep, snap, progress, cancelled, fixed_fw,
                           [0] * ((len(atoms) - n_fw) // len(symbols)))
    return {**r, "n": [int(x[0]) for x in r["n"]], "beta_f_v": r["beta_f_v"][0]}


def gcmc_mixture_chain(atoms, calc, n_fw, gases, e_host, temperature_k, n_equil, n_prod, thin=10, zrange=(0.0, 1.0), d_min=1.5, p_exchange=0.5,
                       p_fw=0.0, p_swap=0.15, step_mol=0.3, rot_deg=30.0, step_fw=0.03, adapt=True, rng=None, max_guests=500, prep=None,
                       on_snapshot=None, progress=None, cancelled=None, fixed_fw=(), kinds=()):
    """One grand-canonical chain of a gas mixture. ``gases``: [{"rel", "symbols", "e_mol", "fugacity_pa"}]; ``kinds``: the gas number of
    each guest already in ``atoms`` (host first, then the guests as blocks in that order).

    Move choice per step: u < p_exchange -> insertion or deletion (half each) of a gas picked with equal chance; then one host
    atom (p_fw); then, in a mixture, one guest turned into another gas (p_swap); else one guest moved and turned rigidly.
        insertion of i      min[1, beta f_i V / (N_i + 1) exp(-beta (dU - e_i))]
        deletion of i       min[1, N_i / (beta f_i V) exp(-beta (dU + e_i))]
        identity i -> j     min[1, f_j N_i / (f_i (N_j + 1)) exp(-beta (dU - e_j + e_i))], same centre of mass, new uniform orientation
    With one gas nothing but the first three kinds of moves is done and the random numbers are used in the same order as before,
    so earlier results are reproduced. Steps are tuned in equilibration only."""
    rng = rng if rng is not None else np.random.default_rng(0)
    c_ = len(gases)
    sizes = [len(g["symbols"]) for g in gases]
    cell = atoms.cell.array
    pbc = atoms.pbc
    inv = np.linalg.inv(cell)
    kT = float(temperature_k) * units.kB
    beta = 1.0 / kT
    z0, z1 = float(zrange[0]), float(zrange[1])
    full = z0 <= 0.0 and z1 >= 1.0
    vol = abs(float(np.linalg.det(cell))) * (z1 - z0)
    bfv = [beta * float(g["fugacity_pa"]) * EV_A3_PER_PA * vol for g in gases]
    log_bfv = [np.log(x) if x > 0 else -np.inf for x in bfv]
    e_mol = [float(g["e_mol"]) for g in gases]
    rels = [np.asarray(g["rel"], float).reshape(-1, 3) for g in gases]
    masses = [Atoms(g["symbols"]).get_masses() for g in gases]
    rot = np.radians(float(rot_deg))
    calls = [0]
    fw_free = [i for i in range(n_fw) if i not in set(fixed_fw)]
    p_fw = p_fw if fw_free else 0.0
    p_swap = float(p_swap) if c_ > 1 else 0.0
    kinds = list(kinds)
    if n_fw + sum(sizes[k] for k in kinds) != len(atoms):
        raise ValueError("the guests do not match the list of their kinds")

    def in_region(c):
        fz = (c @ inv)[2]
        fz -= np.floor(fz)
        return z0 <= fz < z1

    def block(k):
        i0 = n_fw + sum(sizes[x] for x in kinds[:k])
        return list(range(i0, i0 + sizes[kinds[k]]))

    def com(a, k):
        idx, w = block(k), masses[kinds[k]]
        pp = _unwrapped(a, idx) if len(idx) > 1 else a.positions[idx]
        return (w[:, None] * pp).sum(0) / w.sum(), pp

    def region(a, gas):
        """Guests of one gas inside the insertion region."""
        own = [k for k, x in enumerate(kinds) if x == gas]
        return own if full else [k for k in own if in_region(com(a, k)[0])]

    def energy(a):
        calls[0] += 1
        if prep is not None:
            prep(a)
        a.calc = calc
        try:
            e = float(a.get_potential_energy())
        except Exception:
            return float("inf")
        return e if np.isfinite(e) else float("inf")

    e_cur = energy(atoms)
    if not np.isfinite(e_cur):
        raise ValueError("the starting energy is not finite")
    moves = {k: [0, 0] for k in ("insert", "delete", "move", "framework") + (("identity",) if c_ > 1 else ())}
    by_gas = [{"insert": [0, 0], "delete": [0, 0]} for _ in gases]
    st, sf = float(step_mol), float(step_fw)
    blk = {"move": [0, 0], "framework": [0, 0]}
    n_tr, u_tr = [], []
    live_start("mc", atoms)
    for it in range(n_equil + n_prod):
        if cancelled is not None and cancelled():
            raise RuntimeError("stopped")
        n = len(kinds)
        u = rng.random()
        trial, log_acc, kind, new_kinds, gas = None, None, None, None, 0
        if u < p_exchange:
            up = rng.random() < 0.5
            gas = int(rng.integers(c_)) if c_ > 1 else 0
            if up:
                kind = "insert"
                if n < max_guests:
                    R = _random_rotation(rng) if sizes[gas] > 1 else np.eye(3)
                    fr = np.array([rng.random(), rng.random(), z0 + (z1 - z0) * rng.random()])
                    pos = fr @ cell + rels[gas] @ R.T
                    if not _too_close(pos, atoms.positions, cell, pbc, d_min):
                        nreg = len(region(atoms, gas))
                        trial = atoms + Atoms(gases[gas]["symbols"], positions=pos)
                        new_kinds = kinds + [gas]
                        e_new = energy(trial)
                        if np.isfinite(e_new):
                            log_acc = log_bfv[gas] - np.log(nreg + 1) - beta * (e_new - e_cur - e_mol[gas])
            else:
                kind = "delete"
                reg = region(atoms, gas)
                if reg:
                    # no distance check: from an allowed state the removed guest is far enough by construction, and a
                    # start structure with a too-close guest must be able to lose it
                    k = reg[int(rng.integers(len(reg)))]
                    trial = atoms.copy()
                    del trial[block(k)]
                    new_kinds = kinds[:k] + kinds[k + 1:]
                    e_new = energy(trial)
                    if np.isfinite(e_new):
                        log_acc = np.log(len(reg)) - log_bfv[gas] - beta * (e_new + e_mol[gas] - e_cur)
        elif p_fw and u < p_exchange + p_fw:
            kind = "framework"
            j = fw_free[int(rng.integers(len(fw_free)))]
            new = atoms.positions[j] + rng.normal(scale=sf, size=3)
            if not (n and _too_close(new[None, :], atoms.positions[n_fw:], cell, pbc, d_min)):
                trial = atoms.copy()
                trial.positions[j] = new
                e_new = energy(trial)
                if np.isfinite(e_new):
                    log_acc = -beta * (e_new - e_cur)
        elif p_swap and u < p_exchange + p_fw + p_swap:
            kind = "identity"                       # an ordered pair of gases, then one guest of the first
            old = int(rng.integers(c_))
            gas = int((old + 1 + rng.integers(c_ - 1)) % c_)
            reg = region(atoms, old)
            if reg and np.isfinite(log_bfv[gas]):
                k = reg[int(rng.integers(len(reg)))]
                c = com(atoms, k)[0]
                R = _random_rotation(rng) if sizes[gas] > 1 else np.eye(3)
                pos = c + rels[gas] @ R.T
                rest = atoms.copy()
                del rest[block(k)]
                if not _too_close(pos, rest.positions, cell, pbc, d_min):
                    n_to = len(region(atoms, gas))
                    trial = rest + Atoms(gases[gas]["symbols"], positions=pos)
                    new_kinds = kinds[:k] + kinds[k + 1:] + [gas]
                    e_new = energy(trial)
                    if np.isfinite(e_new):
                        log_acc = (log_bfv[gas] - log_bfv[old] + np.log(len(reg)) - np.log(n_to + 1)
                                   - beta * (e_new - e_cur - e_mol[gas] + e_mol[old]))
        elif n:
            kind = "move"
            k = int(rng.integers(n))
            idx = block(k)
            c, pp = com(atoms, k)
            R = _rotation(rng.normal(size=3), rng.uniform(-rot, rot)) if len(idx) > 1 else np.eye(3)
            shift = rng.normal(scale=st, size=3)
            new = c + (pp - c) @ R.T + shift
            rest = np.delete(atoms.positions, idx, axis=0)
            # with an insertion region no guest may cross its border: otherwise the guests leak into the rest of the cell
            crosses = not full and in_region(c) != in_region(c + shift)
            if not crosses and not _too_close(new, rest, cell, pbc, d_min):
                trial = atoms.copy()
                trial.positions[idx] = new
                e_new = energy(trial)
                if np.isfinite(e_new):
                    log_acc = -beta * (e_new - e_cur)
        accept = bool(log_acc is not None and (log_acc >= 0 or np.log(rng.random()) < log_acc))
        if kind is not None:
            moves[kind][0] += 1
            moves[kind][1] += int(accept)
            if kind in by_gas[gas]:
                by_gas[gas][kind][0] += 1
                by_gas[gas][kind][1] += int(accept)
        if accept:
            atoms, e_cur = trial, e_new
            kinds = new_kinds if new_kinds is not None else kinds
        if it < n_equil:
            if adapt and kind in blk:
                b = blk[kind]
                b[0] += 1
                b[1] += int(accept)
                if b[0] == 50:
                    r = b[1] / 50.0
                    if kind == "move":
                        st = min(st * 1.2, 3.0) if r > 0.5 else (max(st * 0.8, 0.02) if r < 0.3 else st)
                    else:
                        sf = min(sf * 1.2, 0.5) if r > 0.5 else (max(sf * 0.8, 0.002) if r < 0.3 else sf)
                    blk[kind] = [0, 0]
        else:
            counts = [kinds.count(x) for x in range(c_)]
            n_tr.append(counts)
            u_tr.append(e_cur - e_host - sum(m * e for m, e in zip(counts, e_mol)))
            if on_snapshot is not None:
                on_snapshot(it - n_equil + 1, atoms, kinds, (it - n_equil + 1) % thin == 0)
        live_frame(atoms, lambda: {"step": it + 1, "steps": n_equil + n_prod, "equilibration": it < n_equil, "molecules": len(kinds),
                                   "temperature_set_k": float(temperature_k)})
        if progress is not None and (it + 1) % 100 == 0:
            progress(it + 1, n_equil + n_prod)
    return {"n": n_tr, "u_int": u_tr, "moves": moves, "by_gas": by_gas, "atoms": atoms, "kinds": kinds, "energy": e_cur, "calls": calls[0],
            "step_mol": st, "step_fw": sf, "volume_a3": vol, "beta_f_v": bfv}


def _gcmc_density_grid(atoms, n_fw, spacing=0.5):
    L_ = atoms.cell.lengths()
    return tuple(int(min(60, max(8, round(x / spacing)))) for x in L_)


def _step_widom(host, calc, rel, symbols, label, e_mol, e_host, T, p, d, d_min, zr, rng, prep, m_host, warnings, d3, n_removed, kind):
    """Henry constant and isosteric heat at zero loading from Widom insertion."""
    n = int(float(p.get("n_insertions", 5000)))
    kT = T * units.kB
    r = widom_insertion(host, calc, rel, symbols, e_mol, e_host, T, n, d_min, zr, rng, prep, lambda i, m: log(f"[WIDOM {i}/{m}]"))
    w, du = r["w"], r["du"]
    vol = abs(float(np.linalg.det(host.cell.array))) * (zr[1] - zr[0])
    mean = float(w.mean())
    err = float(w.std(ddof=1) / np.sqrt(n))
    conv = vol * EV_A3_PER_PA / kT * 1000.0 / m_host      # molecules per cell and Pa -> mol/(kg Pa)
    kh, kh_err = mean * conv, err * conv
    qst = qerr = None
    if mean > 0:
        qst = (kT - float((w * du).mean()) / mean) * 96.485332
        nb = 20
        L_ = n // nb
        if L_ >= 5:
            jk = []
            for i in range(nb):
                k = np.r_[0:i * L_, (i + 1) * L_:n]
                jk.append((kT - (w[k] * du[k]).mean() / w[k].mean()) * 96.485332 if w[k].mean() > 0 else np.nan)
            jk = np.array(jk)
            qerr = float(np.sqrt((nb - 1) / nb * ((jk - jk.mean()) ** 2).sum())) if np.all(np.isfinite(jk)) else None
    top = float(w.max() / w.sum()) if w.sum() > 0 else 1.0
    n_eff = float(w.sum() ** 2 / (w * w).sum()) if w.sum() > 0 else 0.0
    if n_removed:
        warnings.append(L(f"Yapıdaki {n_removed} su çıkarıldı: Henry sabiti boş konak içindir.", f"The {n_removed} waters of the structure were removed: the Henry constant is for the empty host."))
    if n_eff < 30:
        warnings.append(L(f"Sonuç yalnızca {n_eff:.0f} etkin yerleştirmeye dayanıyor (tek bir yerleştirmenin payı %{100 * top:.0f}): yerleştirme sayısını artırın.",
                          f"The result rests on only {n_eff:.0f} effective insertions (a single one carries {100 * top:.0f} %): use more insertions."))
    if d3 == "none":
        warnings.append(L("Dispersiyon (D3) kapalı: fiziksel tutunma eksik kalabilir, Henry sabiti düşük çıkabilir.", "Dispersion (D3) is off: physisorption may be missing and the Henry constant too low."))
    warnings.append(L("Henry sabiti sıfır yüklemede geçerlidir: konak sabit, moleküller birbirini görmez. Düşük basınçta yükleme = K_H · P.",
                      "The Henry constant holds at zero loading: rigid host, no guest-guest interaction. At low pressure the loading is K_H * P."))
    res = {"mode": "widom", "temperature_k": T, "molecule": label, "e_mol_ev": round(e_mol, 6), "n_insertions": n, "energy_calls": r["calls"],
           "henry_mol_kg_pa": float(f"{kh:.6g}"), "henry_err_mol_kg_pa": float(f"{kh_err:.3g}"),
           "q_st0_kj_mol": None if qst is None else round(qst, 3), "q_st0_err_kj_mol": None if qerr is None else round(qerr, 3),
           "mean_boltzmann": float(f"{mean:.6g}"), "effective_insertions": round(n_eff, 1), "host_atoms": len(host), "host_mass_g_mol": round(m_host, 4),
           "min_distance_a": d_min, "region_z": list(zr), "natoms": len(host), "kind": kind, "energy_only": bool(getattr(calc, "on", False))}
    return dict(results=res, files=[], out_atoms=None, warnings=warnings)


def step_gcmc(ctx, atoms, p, kind, vac, d):
    ctx.prep(atoms)
    d.mkdir(parents=True, exist_ok=True)
    warnings = []
    T = float(p.get("temperature_k", 298.15))
    vals = parse_numlist(p.get("pressures_kpa", "1"))
    if not vals or any(v <= 0 for v in vals):
        raise ValueError(L("Basınç listesi boş ya da sıfırdan küçük değer içeriyor.", "The pressure list is empty or has a value that is not positive."))
    if str(p.get("gcmc_mode", "isotherm")) == "widom":
        p = dict(p, uncertainty_model="none")
    p_kind = str(p.get("pressure_kind", "ideal"))
    as_fug = p_kind == "fugacity"
    gases = gcmc_gases(p)
    mix, y = len(gases) > 1, [g["y"] for g in gases]
    kij = {}
    if p_kind == "pr" and any(g["name"] not in PR_GASES for g in gases):
        raise ValueError(L("Peng–Robinson yalnız listedeki gazlar için var; dosyadan alınan molekülde fugasiteyi kendiniz girin.",
                           "Peng-Robinson is available for the listed gases only; for a molecule from a file enter the fugacity yourself."))
    if p_kind == "pr" and mix:
        kij = parse_kij(p.get("pr_kij", ""), [g["name"] for g in gases])
    n_eq, n_prod = int(float(p.get("n_equil", 500))), int(float(p.get("n_prod", 2000)))
    thin = max(1, int(float(p.get("thin", 20))))
    d_min = float(p.get("min_distance_a", 1.5))
    # the region is a setting for surfaces: in a porous crystal the gas can go everywhere, and the window does not show it there
    z0, z1 = (float(p.get("region_z_min", 0.0)), float(p.get("region_z_max", 1.0))) if kind == "slab" else (0.0, 1.0)
    if not 0.0 <= z0 < z1 <= 1.0:
        raise ValueError(L("Yerleştirme bölgesi 0 ≤ z_min < z_max ≤ 1 olmalı.", "The insertion region must satisfy 0 <= z_min < z_max <= 1."))
    p_ex = float(p.get("exchange_prob", 0.5))
    framework_free = str(p.get("framework", "fixed")) == "free"
    p_fw = float(p.get("framework_move_prob", 0.1)) if framework_free else 0.0
    p_id = float(p.get("identity_prob", 0.15)) if mix else 0.0
    if p_ex + p_fw + p_id > 1.0 + 1e-9:
        raise ValueError(L("Ekleme/çıkarma, tür değiştirme ve konak hamlesi olasılıklarının toplamı 1'i aşamaz.",
                           "The exchange, identity-change and host-move probabilities cannot add up to more than 1."))
    seed = int(float(p.get("seed", 0)))
    rng = np.random.default_rng(seed)
    # only a guard against a run that never ends: more than a molecule per 12 A^3 fits nowhere (liquid water: 30 A^3)
    max_guests = int(float(p.get("max_molecules", 0) or 0)) or int(abs(float(np.linalg.det(atoms.cell.array))) * (z1 - z0) / 12.0) + 50

    relax = p.get("relax_template", True)
    relax = relax if isinstance(relax, bool) else str(relax) == "True"
    calc = ctx.calc
    for g in gases:
        g["tmpl"], g["label"] = gcmc_template({"molecule": g["name"], "molecule_file": g["file"]})
        g["rel"], g["e_mol"], g["mol"] = gcmc_reference(ctx, calc, g["tmpl"], relax)
        g["symbols"] = g["mol"].get_chemical_symbols()
        log(f"[GCMC] guest {g['label']}: E_mol = {g['e_mol']:.5f} eV (same model" + (", relaxed)" if relax and len(g["symbols"]) > 1 else ")"))
    labels = [g["label"] for g in gases]
    label = " + ".join(labels)
    rel, e_mol, mol_relaxed, symbols = gases[0]["rel"], gases[0]["e_mol"], gases[0]["mol"], gases[0]["symbols"]

    # host atoms first, then the guests already present (water only) as consecutive blocks
    host = list(range(len(atoms)))
    guests0 = []
    i_water = next((i for i, g in enumerate(gases) if g["name"] == "water"), None)
    if "H2O" in labels and i_water is None:                         # water given as a file
        i_water = labels.index("H2O")
    if i_water is not None and gases[i_water]["symbols"] == ["O", "H", "H"] and str(p.get("existing", "exchangeable")) == "exchangeable":
        guests0 = find_water(atoms)
        if guests0:
            host = [i for i in range(len(atoms)) if i not in {j for g in guests0 for j in g}]
            warnings.append(L(f"Yapıdaki {len(guests0)} su molekülü değiştirilebilir sayıldı (çıkarılabilir, rijit taşınır); iç geometrileri "
                              "şablondan biraz farklı olabilir. Atom sırası: önce konak, sonra sular.",
                              f"The {len(guests0)} water molecules already in the structure are treated as guests (they can be removed and move "
                              "rigidly); their internal geometry may differ slightly from the template. Atom order: host first, then the waters."))
    order = host + [j for g in guests0 for j in g]
    a = atoms[order]
    a.calc = None
    n_fw = len(host)
    if n_fw == 0:
        raise ValueError(L("Konak yapı boş: yapıda değiştirilebilir moleküllerden başka atom yok.", "The host is empty: the structure has only guest molecules."))
    for k in range(len(guests0)):
        idx = list(range(n_fw + 3 * k, n_fw + 3 * k + 3))
        if _too_close(a.positions[idx], np.delete(a.positions, idx, axis=0), a.cell.array, a.pbc, d_min):
            warnings.append(L(f"Başlangıç yapısındaki bir su molekülünün atomu başka bir atoma {d_min} Å'dan yakın: zincir bu durumu "
                              "ancak o molekülü taşıyarak ya da çıkararak terk eder. En kısa mesafeyi düşürmeyi düşünün.",
                              f"An atom of a water molecule in the start structure is closer than {d_min} A to another atom: the chain "
                              "leaves that state only by moving or removing the molecule. Consider a smaller shortest distance."))
            break
    host_atoms = a[:n_fw]
    host_atoms.calc = None
    m_host = float(host_atoms.get_masses().sum())  # g/mol per cell
    prep = (lambda x: x.info.update(charge=atoms.info.get("charge", 0), spin=atoms.info.get("spin", 1))) if ctx.caps.get("charge_spin") else None
    hh = host_atoms.copy()
    if prep:
        prep(hh)
    hh.calc = calc
    e_host = float(hh.get_potential_energy())
    calc = energy_only(calc, hh, e_host)          # from here on: energies; the check model below asks for forces and gets them
    if kind == "slab" and z0 <= 0.0 and z1 >= 1.0:
        warnings.append(L("Yüzey yapısında yerleştirme bölgesi tüm hücre: boşluk bölgesi gaz fazı gibi dolar, sayılan molekül hem yüzeyde "
                          "hem gazda olanlardır. Yalnızca yüzeye yakın bölge için z_min/z_max girin.",
                          "Slab with the whole cell as insertion region: the vacuum fills like a gas phase, and the count includes molecules "
                          "both on the surface and in the gas. Set z_min/z_max for the region near the surface only."))

    unc_calc, unc_label = None, None
    try:
        unc_calc, unc_label = _uncertainty_member(ctx, str(p.get("uncertainty_model", "auto")), p.get("uncertainty_custom", ""))
    except Exception as exc:
        warnings.append(_check_model_note(ctx, exc))
    every = max(1, int(float(p.get("uncertainty_every", 5))))
    thr = float(p.get("uncertainty_threshold", 0.3))
    unc = {"model": unc_label, "step": [], "max_force_diff_ev_a": [], "threshold_ev_a": thr, "n_flagged": 0}

    frames_path, flagged_path = d / "gcmc_frames.extxyz", d / "gcmc_flagged_frames.extxyz"
    for f in list(d.glob("gcmc_*")):
        if f.is_file():
            f.unlink()
    grid = _gcmc_density_grid(a, n_fw)
    inv = np.linalg.inv(a.cell.array)
    wmols = [Atoms(g["symbols"]).get_masses() for g in gases]
    kT = T * units.kB
    area_ab = float(np.linalg.norm(np.cross(a.cell.array[0], a.cell.array[1])))  # A^2, for loadings on a surface
    if str(p.get("gcmc_mode", "isotherm")) == "widom":
        return _step_widom(host_atoms, calc, rel, symbols, label, e_mol, e_host, T, p, d, d_min, (z0, z1), rng, prep, m_host, warnings,
                           ctx.spec.get("d3_dispersion", "none") if not data_dispersion(ctx.spec) else "data", len(guests0), kind)
    # two molecules of each gas, and of each pair of gases with a published value: the model must attract them as it should
    pairs = []
    todo = [(i, i) for i in range(len(gases))] + [(i, j) for i in range(len(gases)) for j in range(i + 1, len(gases))
                                                   if tuple(sorted((gases[i]["name"], gases[j]["name"]))) in CROSS_REFERENCES]
    for i, j in todo if str(p.get("pair_check", True)) != "False" else ():
        gi, gj = gases[i], gases[j]
        try:
            c, note = guest_pair_check(ctx, calc, gi["rel"], gi["symbols"], gi["e_mol"], gi["mol"], gi["name"], gi["label"], T, d_min,
                                       None if i == j else gj)
            pairs.append(c)
            if note:
                warnings.append(note)
        except Exception as exc:                                    # a check, never a reason to stop the isotherm
            log(f"[WARN] guest-guest check failed: {type(exc).__name__}: {exc}")
            warnings.append(L(f"Konuk–konuk ön sınaması yapılamadı: {exc}", f"The guest-guest pre-check could not be done: {exc}"))
        getattr(calc, "forget", lambda: None)()
    points, series_step, series_n, files = [], [], [], []
    moves_total = {k: [0, 0] for k in ("insert", "delete", "move", "framework", "identity")}
    n_calls = 1 + 1 + sum(int(g["mol"].info.get("energy_calls", 1)) for g in gases)  # host + start + single molecules
    kinds = [i_water] * len(guests0)
    series_g = [[] for _ in gases]
    counts_all = []
    st_mol, st_fw = float(p.get("step", 0.3)), 0.03
    n_saved = [0]
    gstep = [0]
    log(f"[GCMC] T={T} K, {len(vals)} point(s), {n_eq}+{n_prod} steps each, host {n_fw} atoms, guests at start {len(guests0)}, "
        f"region z {z0}-{z1}, d_min {d_min} A" + (f", check model {unc_label}" if unc_label else ""))
    for ip, val in enumerate(vals):
        f_gas, h_res = [yi * val * 1000.0 for yi in y], np.zeros(len(gases))
        if p_kind == "pr":
            names = [g["name"] for g in gases]
            if mix:
                ln_phi, liquid, _root = peng_robinson_mixture(names, y, T, val * 1000.0, kij)
                f_gas = [yi * val * 1000.0 * float(np.exp(x)) for yi, x in zip(y, ln_phi)]
            else:
                f1, liquid = peng_robinson_fugacity(names[0], T, val * 1000.0)
                f_gas = [f1]
            if liquid:
                warnings.append(L(f"{val} kPa: bu sıcaklıkta gaz sıvılaşır (Peng–Robinson). Fugasite sıvınınkidir; gözenek dışı da dolu olur.",
                                  f"{val} kPa: at this temperature the gas condenses (Peng-Robinson). The fugacity is the liquid's."))
            else:
                h_res = pr_residual_enthalpy(names, y, T, val * 1000.0, kij)
        f_pa = float(sum(f_gas))
        hist_g = [np.zeros(grid) for _ in gases]

        def snap(k, at, kinds_, keep, _hist=hist_g, _val=val):
            gstep[0] += 1
            i0 = n_fw
            for ik in kinds_:
                idx, wmol = list(range(i0, i0 + len(wmols[ik]))), wmols[ik]
                i0 += len(wmol)
                pp = _unwrapped(at, idx) if len(idx) > 1 else at.positions[idx]
                fr = ((wmol[:, None] * pp).sum(0) / wmol.sum()) @ inv
                fr -= np.floor(fr)
                ijk = tuple(min(g - 1, int(x * g)) for x, g in zip(fr, grid))
                _hist[ik][ijk] += 1
            if not keep:
                return
            s = at.copy()
            s.calc = None
            s.info.update({"gcmc_point": ip + 1, "pressure_kpa": _val, "n_guests": len(kinds_), "gcmc_step": int(k)})
            if mix:
                s.info.update({f"n_{x}": kinds_.count(i) for i, x in enumerate(labels)})
            n_saved[0] += 1
            if unc_calc is not None and (n_saved[0] - 1) % every == 0:
                try:
                    f_main = at.get_forces()
                    b = at.copy()
                    if prep:
                        prep(b)
                    b.calc = unc_calc
                    df = float(np.linalg.norm(b.get_forces() - f_main, axis=1).max())
                    unc["step"].append(int(gstep[0]))
                    unc["max_force_diff_ev_a"].append(round(df, 5))
                    s.info["gcmc_force_diff"] = df
                    if df > thr:
                        unc["n_flagged"] += 1
                        write(str(flagged_path), s, append=True)
                except Exception as exc:
                    if not any("izleme" in x or "monitoring" in x for x in warnings):
                        warnings.append(L(f"Belirsizlik izlemesi bir karede başarısız: {exc}", f"Monitoring failed on a frame: {exc}"))
            write(str(frames_path), s, append=True)

        log(f"[GCMC point {ip + 1}/{len(vals)}] {'f' if as_fug else 'P'} = {val} kPa")
        r = gcmc_mixture_chain(a, calc, n_fw, [{"rel": g["rel"], "symbols": g["symbols"], "e_mol": g["e_mol"], "fugacity_pa": fi}
                                               for g, fi in zip(gases, f_gas)], e_host, T, n_eq, n_prod, thin, (z0, z1), d_min, p_ex, p_fw, p_id,
                               st_mol, float(p.get("rotation_deg", 30.0)), st_fw, True, rng, max_guests, prep, snap,
                               lambda i, n: log(f"[GCMC {ip + 1}/{len(vals)} {i}/{n}]"), fixed_fw=fixed_indices(host_atoms), kinds=kinds)
        a, kinds, st_mol, st_fw = r["atoms"], r["kinds"], r["step_mol"], r["step_fw"]
        hist = sum(hist_g)
        n_calls += r["calls"]
        ng = np.asarray(r["n"], float).reshape(-1, len(gases))      # one column per gas
        nn = ng.sum(1)
        uu = np.asarray(r["u_int"], float)
        mean_n = float(nn.mean())
        var_n = float(nn.var())
        tau, reliable = mc_autocorr_time(nn)
        err = float(np.sqrt(var_n * tau / max(len(nn), 1)))
        exchanged = r["moves"]["insert"][1] + r["moves"]["delete"][1]
        rhat = split_rhat([nn]) if var_n > 0 else None
        qst, qst_err = jackknife_qst(uu, nn, kT, tau) if var_n > 1e-12 and not mix else (None, None)
        if qst is not None:
            qst += float(h_res[0]) * 96.485332                      # the heat is counted from the enthalpy of the real gas
        u_per = float(uu.mean() / mean_n) if mean_n > 1e-9 else None
        mv = {k: {"proposed": v[0], "accepted": v[1]} for k, v in r["moves"].items() if v[0]}
        for k, v in r["moves"].items():
            moves_total[k][0] += v[0]
            moves_total[k][1] += v[1]
        acc = {k: (round(v["accepted"] / v["proposed"], 4) if v["proposed"] else None) for k, v in mv.items()}
        try:
            for tail, h in [("", hist)] + ([(f"_{x}", h_) for x, h_ in zip(labels, hist_g)] if mix else []):
                cube = d / f"gcmc_density_{ip + 1:02d}{tail}.cube"
                write(str(cube), host_atoms, format="cube", data=h / max(len(nn), 1) / (abs(np.linalg.det(a.cell.array)) / h.size))  # molecules per A^3
                files.append(str(cube))
        except Exception as exc:
            warnings.append(L(f"Yoğunluk haritası yazılamadı: {exc}", f"The density map could not be written: {exc}"))
        proj = None
        if grid[0] * grid[1] <= 3600:
            area = float(np.linalg.norm(np.cross(a.cell.array[0], a.cell.array[1])))
            proj = np.round(hist.sum(2) / max(len(nn), 1) / (area / (grid[0] * grid[1])), 6).tolist()  # molecules per A^2
        points.append({"value_kpa": val, "fugacity_kpa": round(f_pa / 1000.0, 6), "pressure_kind": p_kind,
                       "mean_n": round(mean_n, 4), "std_n": round(float(np.sqrt(var_n)), 4), "err_n": round(err, 4),
                       "tau_steps": round(tau, 2), "tau_reliable": bool(reliable), "exchanges": int(exchanged),
                       "rhat": None if rhat is None or not np.isfinite(rhat) else round(rhat, 4),
                       "q_st_err_kj_mol": None if qst_err is None else round(qst_err, 3),
                       "mmol_g": round(1000.0 * mean_n / m_host, 5), "per_nm2": round(100.0 * mean_n / area_ab, 5),
                       "u_int_per_molecule_ev": None if u_per is None else round(u_per, 5),
                       "q_st_kj_mol": None if qst is None else round(qst, 3),
                       "acceptance": acc, "moves": mv, "beta_f_v": round(sum(r["beta_f_v"]), 6), "n_final": int(nn[-1]) if len(nn) else 0,
                       "density_xy": proj})
        if mix:
            taus = [mc_autocorr_time(ng[:, i])[0] if ng[:, i].var() > 0 else 1.0 for i in range(len(gases))]
            tau_m = max(taus + [tau if var_n > 0 else 1.0])
            q_g, q_e = mixture_heats(uu, ng, kT, tau_m, h_res) if exchanged else ([None] * len(gases),) * 2
            rh = [split_rhat([ng[:, i]]) if ng[:, i].var() > 0 else None for i in range(len(gases))]
            rh = [x for x in rh + [rhat] if x is not None and np.isfinite(x)]
            rhat = max(rh) if rh else None                          # the total can be steady while the composition still drifts
            points[-1]["rhat"] = None if rhat is None else round(rhat, 4)
            rows = []
            for i, g in enumerate(gases):
                m_i = float(ng[:, i].mean())
                e_i = float(np.sqrt(ng[:, i].var() * taus[i] / max(len(ng), 1))) if exchanged and m_i > 0 else None
                bg = r["by_gas"][i]["insert"]
                rows.append({"label": g["label"], "y": round(y[i], 6), "fugacity_kpa": round(f_gas[i] / 1000.0, 6), "mean_n": round(m_i, 4),
                             "err_n": None if e_i is None else round(e_i, 4), "x": round(m_i / mean_n, 5) if mean_n > 0 else None,
                             "mmol_g": round(1000.0 * m_i / m_host, 5), "per_nm2": round(100.0 * m_i / area_ab, 5),
                             "q_st_kj_mol": None if q_g[i] is None else round(q_g[i], 3), "q_st_err_kj_mol": None if q_e[i] is None else round(q_e[i], 3),
                             "acc_insert": round(bg[1] / bg[0], 4) if bg[0] else None})
            points[-1]["gases"] = rows
            counts_all.append((ng, tau_m, bool(exchanged)))
            poor = [f"{g['label']} (%{100 * q_['err_n'] / q_['mean_n']:.0f})" for g, q_ in zip(gases, rows)
                    if q_["err_n"] is not None and q_["mean_n"] > 0 and q_["err_n"] / q_["mean_n"] > 0.2]
            none = [q_["label"] for q_ in rows if q_["mean_n"] <= 0] if mean_n > 0 else []
            if poor:
                warnings.append(L(f"{val} kPa: şu gazların ortalama molekül sayısı belirsiz: {', '.join(poor)}. Seçicilik de o kadar belirsizdir; üretim adımını artırın.",
                                  f"{val} kPa: the mean count of these gases is uncertain: {', '.join(poor)}. So is the selectivity; run more production steps."))
            if none:
                warnings.append(L(f"{val} kPa: {', '.join(none)} üretim boyunca hiç tutunmadı: seçicilik için bir değer değil, yalnızca bir sınır verilir.",
                                  f"{val} kPa: {', '.join(none)} was never adsorbed during production: the selectivity is given as a bound only, not as a value."))
        off = len(series_n)
        for i in range(len(gases) if mix else 0):
            series_g[i].extend(int(x) for x in ng[:, i])
        series_step.extend(range(off + 1, off + len(nn) + 1))
        series_n.extend(int(x) for x in nn)
        if exchanged == 0:
            points[-1]["err_n"] = None         # no exchange: the count is the starting value, its error is unknown, not zero
            if mean_n >= 1:
                warnings.append(L(f"{val} kPa: üretimde hiçbir ekleme ya da çıkarma kabul edilmedi. Molekül sayısı ({mean_n:.0f}) başlangıç değeridir, denge değeri "
                                  "değildir; hatası bilinmiyor. Bu noktayı kullanmayın.",
                                  f"{val} kPa: no insertion or removal was accepted in production. The count ({mean_n:.0f}) is the starting value, not an "
                                  "equilibrium one, and its error is unknown. Do not use this point."))
        elif rhat is not None and rhat > 1.05:
            warnings.append(L(f"{val} kPa: molekül sayısı yakınsamadı (R̂ = {rhat:.2f}); dengeleme ve üretim adımlarını artırın.",
                              f"{val} kPa: the molecule count has not converged (R-hat = {rhat:.2f}); use more equilibration and production steps."))
        if acc.get("insert") is not None and acc["insert"] < 0.001 and mean_n < 1:
            warnings.append(L(f"{val} kPa: hiçbir ekleme kabul edilmedi. Gözenek çok dar, en kısa mesafe çok büyük ya da basınç çok düşük olabilir.",
                              f"{val} kPa: no insertion was accepted. The pores may be too narrow, the minimum distance too large or the pressure too low."))
        if not mix and mean_n > 0 and err / mean_n > 0.2:
            warnings.append(L(f"{val} kPa: ortalama molekül sayısının istatistik hatası %{100 * err / mean_n:.0f}; üretim adımını artırın.",
                              f"{val} kPa: the statistical error of the mean molecule count is {100 * err / mean_n:.0f} %; run more production steps."))
        if int(nn.max(initial=0)) >= max_guests:
            warnings.append(L(f"{val} kPa: molekül sayısı üst sınıra ({max_guests}) dayandı.", f"{val} kPa: the molecule count reached the upper limit ({max_guests})."))

    if mix:                                                         # one direction for the whole isotherm: the gas that is held more, first
        for i in range(len(gases)):
            for j in range(i + 1, len(gases)):
                hi, lo = (sum(float(c[:, k].mean()) for c, _t, _e in counts_all) / y[k] for k in (i, j))
                i1, j1 = (i, j) if hi >= lo else (j, i)
                for q, (c, tau_m, moved) in zip(points, counts_all):
                    sel = selectivity(c, y, i1, j1, tau_m) if moved else {"value": None, "err": None, "above": None, "below": None}
                    q.setdefault("selectivity", []).append({"of": labels[i1], "over": labels[j1],
                                                            **{k: None if sel[k] is None else float(f"{sel[k]:.4g}") for k in ("value", "err", "above", "below")}})
    # isotherm table, and the figure when matplotlib is there
    csv_path = d / "gcmc_isotherm.csv"
    head = ["pressure_kPa" if not as_fug else "fugacity_kPa", "mean_N", "std_N", "err_N", "tau_steps", "mmol_per_g",
            "u_int_per_molecule_eV", "q_st_kJ_per_mol", "acc_insert", "acc_delete", "acc_move", "molecules_per_nm2_ab", "fugacity_used_kPa",
            "q_st_err_kJ_per_mol", "R_hat"]
    if mix:                                                         # columns 2-15 are the sums over the gases; then each gas, then the selectivities
        for x in labels:
            head += [f"{k}_{x}" for k in ("y", "fugacity_kPa", "mean_N", "err_N", "mmol_per_g", "q_st_kJ_per_mol", "q_st_err_kJ_per_mol")]
        for c in points[0]["selectivity"]:
            head += [f"S_{c['of']}/{c['over']}", f"S_err_{c['of']}/{c['over']}", f"S_above_{c['of']}/{c['over']}", f"S_below_{c['of']}/{c['over']}"]
    lines = [",".join(head)]
    for q in points:
        ac = q["acceptance"]
        row = [q["value_kpa"], q["mean_n"], q["std_n"], q["err_n"], q["tau_steps"], q["mmol_g"], q["u_int_per_molecule_ev"],
               q["q_st_kj_mol"], ac.get("insert"), ac.get("delete"), ac.get("move"), q["per_nm2"], q["fugacity_kpa"],
               q["q_st_err_kj_mol"], q["rhat"]]
        for g in q.get("gases", ()):
            row += [g[k] for k in ("y", "fugacity_kpa", "mean_n", "err_n", "mmol_g", "q_st_kj_mol", "q_st_err_kj_mol")]
        for c in q.get("selectivity", ()):
            row += [c["value"], c["err"], c["above"], c["below"]]
        lines.append(",".join("" if x is None else str(x) for x in row))
    csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    files.append(str(csv_path))
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots(figsize=(5.2, 3.6))
        xs = [q["value_kpa"] for q in points]
        for i, x in enumerate(labels if mix else ()):
            ax.errorbar(xs, [q["gases"][i]["mmol_g"] for q in points], yerr=[1000.0 * (q["gases"][i]["err_n"] or 0.0) / m_host for q in points],
                        marker="osD^"[i], capsize=3, label=f"{x} (y = {y[i]:g})")
        if mix:
            ax.legend(fontsize=8, frameon=False)
        else:
            ax.errorbar(xs, [q["mmol_g"] for q in points], yerr=[1000.0 * (q["err_n"] or 0.0) / m_host for q in points], marker="o", capsize=3)
        if len(xs) > 1 and max(xs) / min(xs) > 50:
            ax.set_xscale("log")
        ax.set_xlabel(("f" if as_fug else "P") + " (kPa)")
        ax.set_ylabel("mmol/g" if mix else f"{label} (mmol/g)")
        ax.set_title(f"GCMC {T:g} K")
        fig.tight_layout()
        for ext in ("png", "svg"):
            fp = d / f"gcmc_isotherm.{ext}"
            fig.savefig(fp, dpi=300 if ext == "png" else None)
            files.append(str(fp))
        plt.close(fig)
    except Exception:
        pass
    if unc_label:
        if unc["n_flagged"]:
            warnings.append(L(f"{unc['n_flagged']} karede iki model arasındaki kuvvet farkı {str(thr).replace('.', ',')} eV/Å eşiğini aştı: model bu "
                              "bölgede güvenilmez olabilir. Bu kareler gcmc_flagged_frames.extxyz dosyasında; Aktif Öğrenme'ye aday olarak gönderilebilir.",
                              f"On {unc['n_flagged']} frames the force difference between the two models exceeded {thr} eV/Å: the model may be "
                              "unreliable there. These frames are in gcmc_flagged_frames.extxyz and can be sent to Active Learning as candidates."))
    if ctx.spec.get("d3_dispersion", "none") == "none" and not data_dispersion(ctx.spec):
        warnings.append(L("Dispersiyon (D3) kapalı: PBE verisiyle eğitilmiş modeller fiziksel tutunmayı (van der Waals) eksik verir, "
                          "yükleme düşük çıkabilir. Model D3 destekliyorsa açıp kıyaslayın.",
                          "Dispersion (D3) is off: models trained on PBE data miss physisorption (van der Waals), so the loading can come out "
                          "low. If the model supports D3, turn it on and compare."))
    kij_tr = kij_en = ""
    if mix and p_kind == "pr":
        given = {(i, j): kij.get((i, j), 0.0) for i in range(len(gases)) for j in range(i + 1, len(gases))}
        shown = ", ".join(f"{labels[i]}–{labels[j]} {v:g}" for (i, j), v in given.items())
        kij_tr = f" İkili etkileşim katsayıları (k_ij): {shown.replace('.', ',')}" + ("." if kij else "; hepsi 0, çünkü değer girilmedi.")
        kij_en = f" Binary interaction coefficients (k_ij): {shown}" + ("." if kij else "; all 0, because none were given.")
    reservoir = {"pr": L("Fugasite, girilen basınçtan Peng–Robinson denklemiyle (gerçek gaz) hesaplandı; izosterik ısı da gerçek gazın entalpisine göredir." + kij_tr,
                         "The fugacity was calculated from the pressure with the Peng-Robinson equation (real gas); the isosteric heat is counted from the "
                         "enthalpy of the real gas too." + kij_en),
                 "fugacity": L("Rezervuar için girilen fugasite kullanıldı; izosterik ısıda gaz fazı ideal sayıldı.",
                               "The reservoir uses the fugacity entered; the isosteric heat takes the gas phase as ideal."),
                 }.get(p_kind, L("Rezervuar ideal gazdır (f = P" + (" · y_i" if mix else "") + "), izosterik ısıda da; doymaya yakın basınçlarda Peng–Robinson'u seçin ya da fugasite girin.",
                                 "The reservoir is an ideal gas (f = P" + (" * y_i" if mix else "") + "), in the isosteric heat too; near saturation, choose Peng-Robinson or enter fugacities."))
    warnings.append(L("Sonuç mutlak yüklemedir (gözenekteki tüm moleküller), deneysel aşırı (excess) yükleme değildir. ",
                      "The result is the absolute loading (all molecules in the pores), not the experimental excess loading. ") + reservoir)
    files = ([str(frames_path)] if frames_path.exists() else []) + ([str(flagged_path)] if flagged_path.exists() else []) + files
    last = a.copy()
    last.calc = None
    files += save_structure(last, d, "gcmc_last_frame")
    w_ = gases[0]["tmpl"].get_masses()
    res = {"temperature_k": T, "molecule": label, "e_mol_ev": round(e_mol, 6), "template_relaxed": bool(relax and len(symbols) > 1),
           "pressure_kind": p_kind, "n_equil": n_eq, "n_prod": n_prod, "thin": thin,
           "host_atoms": n_fw, "host_mass_g_mol": round(m_host, 4), "host_energy_ev": round(e_host, 6),
           "cell_volume_a3": round(abs(float(np.linalg.det(a.cell.array))), 4),
           "region_z": [z0, z1], "region_volume_a3": round(abs(float(np.linalg.det(a.cell.array))) * (z1 - z0), 4),
           "min_distance_a": d_min, "guests_at_start": len(guests0), "n_saved": n_saved[0], "energy_calls": n_calls,
           "density_grid": list(grid), "points": points,
           "moves": {k: {"proposed": v[0], "accepted": v[1]} for k, v in moves_total.items() if v[0]},
           "series": {"step": decimate(series_step), "n": decimate(series_n),
                      "point_starts": [1 + i * n_prod for i in range(len(vals))]},
           "natoms": len(atoms), "molecule_mass_g_mol": round(float(w_.sum()), 4), "area_ab_a2": round(area_ab, 4), "kind": kind,
           "energy_only": bool(getattr(calc, "on", False))}
    if unc_label:
        res["uncertainty"] = unc
    if mix:
        res["gases"] = [{"label": g["label"], "name": g["name"], "y": round(g["y"], 6), "e_mol_ev": round(g["e_mol"], 6),
                         "mass_g_mol": round(float(g["tmpl"].get_masses().sum()), 4)} for g in gases]
        res["series"].update({f"n_{x}": decimate(z) for x, z in zip(labels, series_g)})
        if p_kind == "pr":
            res["pr_kij"] = [{"pair": f"{labels[i]}-{labels[j]}", "k": kij.get((i, j), 0.0)} for i in range(len(gases)) for j in range(i + 1, len(gases))]
        if pairs:
            res["pair_checks"] = pairs
    elif pairs:
        res["pair_check"] = pairs[0]
    return dict(results=res, files=files, out_atoms=None, warnings=warnings)


# ---------------------------------------------------------------------------
# Cluster expansion + Monte Carlo with icet (Workbench step "ce", plan stage 10c)
# ---------------------------------------------------------------------------
# icet is optional and usually lives in its own environment ("icet", made by the installer on request), because it
# needs a C++ compiler on Windows and pulls numba and pandas, which the model environments do not need. The worker
# runs in the model environment and does the part that needs the model: the energies of the training structures.
# Enumeration, fitting and the Monte Carlo run in services/calculators/ce_icet.py, imported directly when icet is
# importable here, otherwise started with the icet environment's Python.

def _parse_species_map(txt):
    """'Cu: Cu, Au; O: O, X' -> {'Cu': ['Cu', 'Au'], 'O': ['O', 'X']}."""
    out = {}
    for part in str(txt or "").split(";"):
        if ":" not in part:
            continue
        k, v = part.split(":", 1)
        k = k.strip()
        vals = [x.strip() for x in v.replace(" ", ",").split(",") if x.strip()]
        if k and vals:
            out[k] = vals
    return out


def _parse_value_map(txt):
    """'Au: 0,25; Zr: 0.1' -> {'Au': 0.25, 'Zr': 0.1} (decimal comma allowed)."""
    out = {}
    for part in str(txt or "").split(";"):
        if ":" not in part:
            continue
        k, v = part.split(":", 1)
        k, v = k.strip(), v.strip().replace(",", ".")
        if k and v:
            out[k] = float(v)
    return out


def icet_python():
    """Interpreter of the icet environment: MLIP_ICET_PYTHON, else <envs>/icet (same folders as core/env_registry.py)."""
    exp = os.environ.get("MLIP_ICET_PYTHON")
    if exp:
        return Path(exp).expanduser()
    root = os.environ.get("MLIP_STUDIO_ENVS")
    if root:
        base = Path(root).expanduser()
    elif os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")) / "MLIPStudioNext" / "envs"
    else:
        base = Path.home() / ".local" / "share" / "mlip_studio_next" / "envs"
    return base / "icet" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def _icet_here():
    try:
        import icet  # noqa: F401
        import mchammer  # noqa: F401
        return True
    except Exception:
        return False


def _icet_call(phase, job, d):
    """Run one phase of ce_icet.py; returns its result dict or raises RuntimeError with the helper's message."""
    import subprocess

    d.mkdir(parents=True, exist_ok=True)
    jf, of = d / f"ce_{phase}_job.json", d / f"ce_{phase}_out.json"
    jf.write_text(json.dumps(job, indent=1), encoding="utf-8")
    here = Path(__file__).resolve().parent
    if _icet_here() and os.environ.get("MLIP_ICET_SUBPROCESS") != "1":
        sys.path.insert(0, str(here))
        import ce_icet

        ce_icet.main(["ce_icet.py", phase, str(jf), str(of)])
    else:
        py = icet_python()
        if not py.exists():
            raise RuntimeError(L(
                f"icet kurulu değil. Küme açılımı isteğe bağlı 'icet' ortamını ister: Install.bat'ı yeniden çalıştırıp icet sorusuna "
                f"'e' deyin (Windows'ta Microsoft C++ Build Tools gerekir) ya da MLIP_ICET_PYTHON ile icet kurulu bir Python gösterin. "
                f"Aranan yer: {py}",
                f"icet is not installed. The cluster expansion needs the optional 'icet' environment: run Install.bat again and "
                f"answer 'y' to the icet question (Windows needs the Microsoft C++ Build Tools), or point MLIP_ICET_PYTHON to a "
                f"Python with icet. Looked in: {py}"))
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        flags = 0x08000000 if os.name == "nt" else 0
        proc = subprocess.Popen([str(py), "-u", str(here / "ce_icet.py"), phase, str(jf), str(of)], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=env, creationflags=flags)
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                log(line)
        proc.wait()
    if not of.exists():
        raise RuntimeError(L("icet yardımcısı sonuç yazmadı.", "The icet helper wrote no result."))
    res = json.loads(of.read_text(encoding="utf-8"))
    if not res.get("ok"):
        raise RuntimeError(L("icet: ", "icet: ") + str(res.get("error")))
    return res


def step_ce(ctx, atoms, p, kind, vac, d):
    d.mkdir(parents=True, exist_ok=True)
    warnings = []
    subs = _parse_species_map(p.get("substitutions", ""))
    if not subs:
        raise ValueError(L("Yer değiştirmeleri yazın, ör. 'Cu: Cu, Au' ya da 'Ti: Ti, Zr; O: O, X' (X = boşluk).",
                           "Write the substitutions, e.g. 'Cu: Cu, Au' or 'Ti: Ti, Zr; O: O, X' (X = vacancy)."))
    cutoffs = parse_numlist(str(p.get("cutoffs", "6; 4,5"))) or [6.0, 4.5]
    seed = int(float(p.get("seed", 0)))
    parent = atoms.copy()
    parent.calc = None
    parent.constraints = []
    pf = d / "ce_parent.extxyz"
    write(str(pf), parent)
    job = {"parent": str(pf), "out_dir": str(d), "substitutions": subs, "seed": seed, "to_primitive": True,
           "n_train": int(float(p.get("n_train", 60))), "enum_max_size": int(float(p.get("enum_max_size", 4))),
           "random_max_sites": int(float(p.get("random_max_sites", 64)))}
    log(f"[CE] substitutions {subs}, cutoffs {cutoffs}, {job['n_train']} training structures")
    prep = _icet_call("prepare", job, d)
    cands = read(prep["candidates"], index=":")
    relax = str(p.get("train_relax", "none"))
    fmax = float(p.get("fmax", 0.05))
    tr_path = d / "ce_training.extxyz"
    if tr_path.exists():
        tr_path.unlink()
    n_fail = 0
    t0 = time.time()
    for k, a in enumerate(cands):
        n_sites = len(a)
        b = a.copy()
        del b[[x.index for x in b if x.symbol == "X"]]
        e = float("nan")
        if len(b):
            b.calc = ctx.calc
            try:
                if relax == "positions":
                    opt = BFGS(b, logfile=None)
                    opt.run(fmax=fmax, steps=int(float(p.get("relax_steps", 100))))
                e = float(b.get_potential_energy())
            except Exception as exc:
                n_fail += 1
                log(f"[CE] structure {k + 1}: {exc}")
        out = a.copy()
        out.info["ce_energy_per_site"] = e / n_sites if np.isfinite(e) else None
        out.info["ce_energy_total"] = e if np.isfinite(e) else None
        write(str(tr_path), out, append=k > 0)
        if (k + 1) % 10 == 0 or k + 1 == len(cands):
            log(f"[CE] energies {k + 1}/{len(cands)} ({time.time() - t0:.0f} s)")
    if n_fail:
        warnings.append(L(f"{n_fail} eğitim yapısında model enerjisi alınamadı; bunlar uyarlamaya girmedi.",
                          f"No model energy for {n_fail} training structures; they were left out of the fit."))
    mode = str(p.get("mc_mode", "canonical"))
    sc = parse_supercell(str(p.get("mc_supercell", "auto")))
    if sc in ("auto", None):
        from ase.io import read as _r

        nprim = len(_r(prep["primitive"]))
        n = max(2, int(round((float(p.get("mc_sites", 500)) / nprim) ** (1.0 / 3.0))))
        sc = (n, n, n)
    temps = parse_numlist(str(p.get("mc_temperatures", "1500; 1000; 800; 600; 400; 200"))) or [1000.0, 600.0, 300.0]
    job2 = {"primitive": prep["primitive"], "out_dir": str(d), "substitutions": subs, "seed": seed, "cutoffs": cutoffs,
            "training": str(tr_path), "fit_method": str(p.get("fit_method", "ardr")),
            "mc": {"enabled": mode != "off", "mode": "canonical" if mode == "canonical" else "sgc", "supercell": list(sc),
                   "temperatures": sorted(temps, reverse=True), "sweeps": int(float(p.get("mc_sweeps", 200))),
                   "concentration": _parse_value_map(p.get("mc_composition", "")),
                   "dmu": _parse_value_map(p.get("mc_dmu", ""))}}
    if mode == "canonical" and not job2["mc"]["concentration"]:
        raise ValueError(L("Kanonik MC için bileşim yazın, ör. 'Au: 0,25' (yer değiştirilebilen yerlerin oranı).",
                           "Canonical MC needs a composition, e.g. 'Au: 0.25' (fraction of the substitutable sites)."))
    fit = _icet_call("fit_mc", job2, d)
    f = fit["fit"]
    res = {"substitutions": {k: v for k, v in subs.items()}, "cutoffs_a": cutoffs, "n_primitive_sites": prep["n_primitive_sites"],
           "n_enumerated": prep["n_enumerated"], "n_enumerated_total": prep["n_enumerated_total"], "n_random": prep["n_random"],
           "relax": relax, "fit": f}
    if fit.get("mc"):
        res["mc"] = fit["mc"]
    rmse = f["rmse_cv_mev"]
    spread = float(np.std(f["y_mlip_ev"])) * 1000.0 if f["y_mlip_ev"] else 0.0
    if rmse > 10.0:
        warnings.append(L(f"Çapraz doğrulama hatası yüksek ({rmse:.1f} meV/yer): kesme yarıçaplarını ya da eğitim yapı sayısını artırın; "
                          "MC sonuçları bu hatadan daha ince ayrımlara güvenmemeli.",
                          f"Cross-validation error is high ({rmse:.1f} meV/site): increase the cutoffs or the number of training "
                          "structures; do not trust MC results for differences finer than this error."))
    if spread and rmse > 0.25 * spread:
        warnings.append(L("Küme açılımı eğitim enerjilerinin yayılımının dörtte birinden fazla hata yapıyor; model enerjileri iyi yakalamıyor.",
                          "The cluster expansion error is more than a quarter of the spread of the training energies; it does not capture them well."))
    if f["n_skipped"]:
        warnings.append(L(f"{f['n_skipped']} yapı uyarlamaya girmedi.", f"{f['n_skipped']} structures were not used in the fit."))
    if relax == "none":
        warnings.append(L("Eğitim yapıları gevşetilmedi: küme açılımı sabit örgüdeki enerjileri öğrenir; büyük boyut farkı olan "
                          "elementlerde (ör. Au–Cu) gevşetme ('konumlar') sonucu değiştirebilir.",
                          "Training structures were not relaxed: the expansion learns energies on the fixed lattice; with a large size "
                          "mismatch (e.g. Au–Cu) relaxing the positions can change the result."))
    warnings.append(L("Küme açılımı modele güvenir: MLIP'in alaşım/katkı enerjilerini doğru verdiği birkaç DFT hesabıyla denetlenmeli. "
                      "Hücre boyutu sabit olduğundan hacim değişimi ve titreşim entropisi yoktur.",
                      "The cluster expansion trusts the model: check with a few DFT calculations that the MLIP gets the mixing "
                      "energies right. The cell is fixed, so there is no volume change and no vibrational entropy."))
    m = fit.get("mc") or {}
    short = [f"{x['temperature_k']:g}" for x in m.get("rows", []) if x.get("tau_reliable") is False]
    if short:
        warnings.append(L(f"{', '.join(short)} K: MC, enerjinin özilinti süresinin {MIN_TAUS} katından kısa; hata çubukları olduğundan küçük çıkar. Tur sayısını artırın.",
                          f"{', '.join(short)} K: the MC run is shorter than {MIN_TAUS} autocorrelation times of the energy; the error bars come out too small. Use more sweeps."))
    if m.get("enlarged"):
        warnings.append(L(f"MC süper hücresi kesme yarıçapının iki katından geniş olacak biçimde {'x'.join(str(x) for x in m['supercell'])} yapıldı "
                          "(daha küçük hücrede küme kendi görüntüsüyle etkileşir).",
                          f"The MC supercell was enlarged to {'x'.join(str(x) for x in m['supercell'])} so that it is wider than twice the "
                          "cutoff (in a smaller cell a cluster meets its own periodic image)."))
    files = [str(tr_path), str(d / "model.ce")]
    if m.get("frames_file"):
        files.append(m["frames_file"])
    out_atoms = None
    if m.get("lowest_t_file") and Path(m["lowest_t_file"]).exists():
        low = read(m["lowest_t_file"])
        files += save_structure(low, d, "ce_mc_lowest_T")
    return dict(results=res, files=files, out_atoms=out_atoms, warnings=warnings)


STEP_FUNCS = {
    "sp": step_sp, "opt": step_opt, "cell": step_cell, "eos": step_eos, "elastic": step_elastic,
    "freq": step_freq, "ir": step_ir, "phon": step_phon, "qha": step_qha, "bte": step_bte, "neb": step_neb, "ts": step_ts,
    "ads": step_ads, "surf": step_surf, "vac": step_vac,
    "nve": lambda c, a, p, k, v, d, an=(): step_md(c, a, p, k, v, d, "nve", an),
    "nvt": lambda c, a, p, k, v, d, an=(): step_md(c, a, p, k, v, d, "nvt", an),
    "npt": lambda c, a, p, k, v, d, an=(): step_md(c, a, p, k, v, d, "npt", an),
    "mc": step_mc, "gcmc": step_gcmc, "ce": step_ce, "hull": step_hull, "defect": step_defect,
}
STRUCTURE_STEPS = {"cell", "opt", "ads", "neb", "ts", "npt", "nvt", "nve"}
BRANCH_STEPS = {"ads", "neb", "ts"}  # their structure feeds only freq / IR / TS, not the main line
PERIODIC_STEPS = {"cell", "eos", "elastic", "phon", "qha", "bte", "npt", "ads", "surf", "vac", "gcmc", "ce", "hull", "defect"}
STEP_NAMES = {
    "sp": ("Tek nokta enerji", "Single point"), "opt": ("Yapı optimizasyonu", "Geometry optimisation"),
    "cell": ("Hücre + iyon gevşetme", "Cell + ion relaxation"), "eos": ("EOS", "EOS"),
    "elastic": ("Elastik sabitler", "Elastic constants"), "freq": ("Titreşim / ZPE", "Vibrations / ZPE"),
    "ir": ("IR spektrumu", "IR spectrum"), "phon": ("Fonon", "Phonons"), "qha": ("Isıl genleşme (QHA)", "Thermal expansion (QHA)"),
    "bte": ("Isıl iletkenlik (BTE)", "Thermal conductivity (BTE)"), "neb": ("NEB / CI-NEB", "NEB / CI-NEB"),
    "ts": ("TS arama (dimer)", "TS search (dimer)"), "ads": ("Adsorpsiyon", "Adsorption"),
    "surf": ("Yüzey enerjisi", "Surface energy"), "vac": ("Boşluk oluşumu", "Vacancy formation"),
    "nve": ("MD · NVE", "MD · NVE"), "nvt": ("MD · NVT", "MD · NVT"), "npt": ("MD · NPT", "MD · NPT"),
    "mc": ("Monte Carlo", "Monte Carlo"),
    "gcmc": ("Büyük kanonik Monte Carlo (GCMC)", "Grand-canonical Monte Carlo (GCMC)"),
    "ce": ("Küme açılımı + MC (icet)", "Cluster expansion + MC (icet)"),
    "hull": ("Faz kararlılığı (E_hull)", "Phase stability (E_hull)"),
    "defect": ("Kusur oluşum enerjisi (μ)", "Defect formation energy (μ)"),
}


def incompatible(sid, kind):
    if kind == "molecule" and sid in PERIODIC_STEPS:
        return L("periyodik hücre gerekir; yapı molekül", "needs a periodic cell; structure is a molecule")
    if kind == "slab" and sid == "eos":
        return L("yüzeyde EOS yapılmaz", "no EOS for slabs")
    if kind == "slab" and sid == "qha":
        return L("ısıl genleşme yüzeyde değil, yığın kristalde hesaplanır", "thermal expansion is computed for a bulk crystal, not for a slab")
    if kind == "slab" and sid == "bte":
        return L("ısıl iletkenlik yüzeyde değil, yığın kristalde hesaplanır", "the thermal conductivity is computed for a bulk crystal, not for a slab")
    return None


def _yn(v):
    return L("evet", "yes") if v else L("hayır", "no")


def said_in(lang, step, text):
    """A finished text of a saved step (warning, error, note) in ``lang``; as saved in jobs older than stage 87, which kept only one language."""
    return ((step.get("said") or {}).get(lang) or {}).get(text, text)


def headline_in(lang, step):
    """A saved step's line in another language than the job's; the saved line where the numbers for it are missing."""
    global LANG
    old, LANG = LANG, lang
    try:
        return (headline(step.get("id"), step.get("results") or {}, step.get("kind") or "") if step.get("headline") and step.get("results") else "") or str(step.get("headline") or "")
    finally:
        LANG = old


def headline(sid, r, kind=""):
    """One line per step for the summary, in the job language. ``kind`` "molecule": the box volume is left out."""
    try:
        if sid == "sp":
            if "energy_ev" in r:
                return f"E = {r['energy_ev']:.5f} eV ({r['energy_per_atom_ev']:.5f} eV/atom)"
            return f"μ = {r.get('dipole_debye', '-')} D"
        if sid in ("opt", "cell"):
            s = f"E = {r['final_energy_ev']:.5f} eV, fmax = {r['fmax_ev_a']:.4f} eV/Å, {r['steps']} " + L("adım", "steps")
            if "volume_a3" in r and kind != "molecule":
                s += f", V = {r['volume_a3']:.3f} Å³ ({r['delta_vol_pct']:+.2f}%)"
            return s
        if sid == "eos":
            return f"V0 = {r['v0_a3']:.3f} Å³, B = {r['bulk_modulus_gpa']:.2f} GPa" + (f", B' = {r['b_prime']}" if "b_prime" in r else "")
        if sid == "elastic":
            if r.get("dimension") == "2D":
                return f"C11 = {r['c11_n_m']} N/m, C12 = {r['c12_n_m']} N/m, Y = {r['young_x_n_m']} N/m, " + L("kararlı", "stable") + f": {_yn(r['born_stable'])}"
            return f"K_H = {r.get('k_hill_gpa')} GPa, G_H = {r.get('g_hill_gpa')} GPa, E = {r.get('young_gpa')} GPa, " + L("kararlı", "stable") + f": {_yn(r['born_stable'])}"
        if sid == "freq":
            return f"ZPE = {r['zpe_ev']:.4f} eV, " + L("sanal frekans", "imaginary modes") + f": {r['n_imag']}"
        if sid == "ir":
            return L(f"{len(r['frequencies_cm1'])} mod", f"{len(r['frequencies_cm1'])} modes")
        if sid == "phon":
            return L("en düşük frekans", "lowest frequency") + f" {round(r['min_freq_thz'], 3) + 0.0:.3f} THz, " + L("kararlı", "stable") + ": " + (L("belirsiz (süper hücre küçük)", "undecided (small supercell)") if r["dynamically_stable"] is None else _yn(r["dynamically_stable"]))
        if sid == "qha":
            return (f"{r['t_ref_k']:g} K: V = {r['v_ref_a3']:.3f} Å³, α_V = {r['alpha_v_ref_1e6_k']:.2f}·10⁻⁶ 1/K, B_T = {r['b_t_ref_gpa']:.1f} GPa, "
                    f"C_p = {r['cp_ref_j_mol_k']:.2f} J/(mol·K)")
        if sid == "bte":
            k = [r["kappa_xx_ref_w_mk"], r["kappa_yy_ref_w_mk"], r["kappa_zz_ref_w_mk"]]
            one = max(k) - min(k) < 0.005 * max(k)
            return f"κ({r['t_ref_k']:g} K) = " + (f"{r['kappa_ref_w_mk']:.2f}" if one else " / ".join(f"{x:.2f}" for x in k)) + f" W/(m·K) ({r['solution'].upper()})"
        if sid == "neb":
            return f"Ea = {r['barrier_forward_ev']:.3f} eV, ΔE = {r['reaction_energy_ev']:.3f} eV, " + L("yakınsadı", "converged") + f": {_yn(r['converged'])}"
        if sid == "ts":
            return f"E = {r['energy_ev']:.5f} eV, fmax = {r['fmax_ev_a']:.4f} eV/Å"
        if sid == "ads":
            return f"{r['best_site']}: E_ads = {r['best_e_ads_ev']:.3f} eV"
        if sid == "surf":
            return f"γ = {r['gamma_j_m2']:.3f} J/m²"
        if sid == "vac":
            return f"E_f({r['removed_element']}) = {r['e_vacancy_ev']:.3f} eV"
        if sid == "defect":
            ch = " ".join(f"{e}{v:+d}" for e, v in r["change"].items())
            return f"{ch}: E_f = {r['e_f_min_ev']:.3f} … {r['e_f_max_ev']:.3f} eV"
        if sid == "hull":
            return (f"ΔH_f = {round(r['formation_energy_ev_atom'], 3) + 0.0:.3f} eV/atom, E_hull = {round(r['e_above_hull_ev_atom'], 3) + 0.0:.3f} eV/atom"
                    + (", " + L("kararlı", "stable") if r.get("stable") else ""))
        if sid == "mc" and r.get("minima"):
            return (L("en düşük", "lowest") + f" E = {r['final_energy_ev']:.5f} eV ({r['gain_ev']:+.4f}), " + L("bulan arama", "found in")
                    + f" {r['found_in_runs']}/{r['n_chains']}")
        if sid == "mc":
            s = L("kabul", "acceptance") + f" {r['acceptance_prod']:.2f}, " + L("etkin örnek", "effective samples") + f" {r['ess_saved']:.1f}/{r['n_saved']}"
            if r.get("rhat") is not None:
                s += f", R̂ = {r['rhat']:.3f}"
            if r.get("volume"):
                s += f", V = {r['volume']['mean_a3']:.2f} ± {r['volume']['error_a3']:.2f} Å³"
            if r.get("uncertainty"):
                s += ", " + L("eşik üstü kare", "frames above threshold") + f" {r['uncertainty']['n_flagged']}"
            return s
        if sid == "gcmc" and r.get("mode") == "widom":
            return f"K_H = {r['henry_mol_kg_pa']:.3g} ± {r['henry_err_mol_kg_pa']:.1g} mol/(kg·Pa)" + (
                f", q_st⁰ = {r['q_st0_kj_mol']:.1f} kJ/mol" if r.get("q_st0_kj_mol") is not None else "")
        if sid == "gcmc":
            pts = r.get("points") or []
            s = ", ".join(f"{q['value_kpa']:g} kPa: <N> = " + (" + ".join(f"{g['mean_n']:.2f} {g['label']}" for g in q["gases"]) if q.get("gases")
                                                                else f"{q['mean_n']:.2f}") for q in pts[:4]) + (" …" if len(pts) > 4 else "")
            sel = [c for q in pts[-1:] for c in q.get("selectivity", []) if c["value"] is not None]
            if sel:
                s += "; " + ", ".join(f"S({c['of']}/{c['over']}) = {c['value']:.3g}" for c in sel[:3])
            if r.get("uncertainty"):
                s += "; " + L("eşik üstü kare", "frames above threshold") + f" {r['uncertainty']['n_flagged']}"
            return s
        if sid == "ce":
            f = r.get("fit") or {}
            s = L("CV hatası", "CV error") + f" {f.get('rmse_cv_mev', float('nan')):.2f} meV/" + L("yer", "site") + f", {f.get('n_nonzero')}/{f.get('n_parameters')} " + L("parametre", "parameters")
            rows = (r.get("mc") or {}).get("rows") or []
            if rows:
                s += f"; MC {rows[0]['temperature_k']:g}→{rows[-1]['temperature_k']:g} K"
            return s
        if sid in ("nve", "nvt", "npt"):
            s = f"<T> = {r['avg_temperature_k']:.1f} K"
            if "avg_density_g_cm3" in r and sid == "npt":
                s += f", ρ = {r['avg_density_g_cm3']:.4f} g/cm³"
            for who, D_ in msd_main(r.get("msd") or {})[:3]:
                s += f", D{f'({who})' if who else ''} = {D_:.2e} cm²/s"
            return s
    except Exception:
        pass
    return ""


def run_workflow(spec, out_path):
    global LANG, LOG_FH
    LANG = spec.get("lang", "tr") if spec.get("lang") in ("tr", "en") else "tr"
    out_root = Path(spec.get("output_dir") or Path(spec["structure_path"]).parent)
    out_root.mkdir(parents=True, exist_ok=True)
    # stage 36: the job keeps its own settings and log, so the folder alone shows what was run and how it went
    try:
        (out_root / "job_spec.json").write_text(json.dumps({k: v for k, v in spec.items() if not str(k).startswith("_")},
                                                           indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        LOG_FH = open(out_root / "job.log", "a", encoding="utf-8")
        LOG_FH.write(f"===== {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
    except Exception:
        LOG_FH = None
    structures = spec.get("structures") or [spec["structure_path"]]
    steps = spec.get("steps") or []
    chain = bool(spec.get("chain", True))
    on_fail = spec.get("on_fail", "stop")
    log(f"[INFO] Model: {spec.get('model_family')} / {spec.get('model_variant')} on {spec.get('device')} ({spec.get('precision')})")
    with WeightCapture() as cap, DownloadWatch():
        calc = build_calculator(spec)
    ctx = Ctx(spec, calc)
    log("[INFO] Calculator ready.")
    prov = provenance(spec, cap)
    prov["said"] = other_language({"error": prov.get("d3_note")})
    for w in prov["weights"]:
        log(f"[INFO] Model weights: {w['name']} (SHA-256 {w['sha256'][:16]}…)")
    total = max(1, len(structures) * len(steps))
    done = 0
    abort = False
    res_dir = out_root / RESUME_DIR
    prior = load_progress(res_dir, structures, steps) if spec.get("resume") else None
    if spec.get("resume"):
        log("[RESUME] " + (f"{sum(len(x['srec']['steps']) for x in prior['structures'])} finished step(s) kept"
                           if prior else "nothing saved to resume from; starting from the beginning"))
    hb = Heartbeat(res_dir)
    hb.beat()
    hb.start()
    saved = []                       # progress.json: one entry per structure started
    out = {"workflow": "Workflow", "model_family": spec.get("model_family"), "model_variant": spec.get("model_variant"),
           "model_key": spec.get("model_key"), "device": spec.get("device"), "lang": LANG, "output_dir": str(out_root),
           "provenance": prov, "structures": []}
    t_job = time.time()
    for s_i, path in enumerate(structures):
        a0 = read(path)
        a0 = a0[0] if isinstance(a0, list) else a0
        kind, vac = detect_kind(a0)
        override = spec.get("structure_kind")
        if override in ("bulk", "slab", "molecule"):
            kind = override
            if kind == "slab" and vac is None:
                vac = 2
        stem = Path(path).stem
        sdir = out_root / (f"{s_i + 1:02d}_{stem}" if len(structures) > 1 else "")
        srec = {"name": stem, "path": str(path), "kind": kind, "formula": a0.get_chemical_formula(), "natoms": len(a0), "steps": []}
        log(f"[STRUCTURE {s_i + 1}/{len(structures)}] {stem} ({a0.get_chemical_formula()}, {len(a0)} atoms, {kind})")
        ctx.reset_structure()
        ctx.spec["_current_structure_path"] = str(path)     # the defect step looks for its host beside this file
        cur = a0.copy()  # main line: cell/opt/MD results
        branch = None  # adsorption configuration or transition state, used by freq/IR/TS
        broken = False
        branch_broken = False
        old_s = prior["structures"][s_i] if prior and s_i < len(prior["structures"]) else None
        if old_s and old_s.get("complete"):
            srec = old_s["srec"]
            log(f"[RESUME] structure {s_i + 1}: all steps were finished before, kept")
            for _st in steps:
                done += 1
                log(f"[PROGRESS] {done}/{total}")
            out["structures"].append(srec)
            saved.append(old_s)
            save_progress(res_dir, saved, abort)
            continue
        start_k = 0
        if old_s:
            srec = old_s["srec"]
            start_k = len(srec["steps"])
            stt = old_s.get("state") or {}
            broken, branch_broken = bool(stt.get("broken")), bool(stt.get("branch_broken"))
            abort = abort or bool(prior.get("abort"))
            ctx.ads_indices = stt.get("ads_indices")
            if stt.get("neb_tangent") is not None:
                ctx.neb_tangent = np.array(stt["neb_tangent"], dtype=float)
            for nm_, var in (("cur", "cur"), ("branch", "branch")):
                f_ = res_dir / f"s{s_i:02d}_{nm_}.extxyz"
                if f_.exists():
                    try:
                        a_ = read(str(f_), format="extxyz")
                        a_ = a_[-1] if isinstance(a_, list) else a_
                        if var == "cur":
                            cur = a_
                        else:
                            branch = a_
                    except Exception:
                        pass
            log(f"[RESUME] structure {s_i + 1}: {start_k} of {len(steps)} step(s) kept")
        saved.append({"srec": srec, "complete": False, "state": {}})
        for k, st in enumerate(steps):
            if k < start_k:
                done += 1
                log(f"[PROGRESS] {done}/{total}")
                continue
            sid = st["id"]
            nm = STEP_NAMES.get(sid, (sid, sid))
            rec = {"id": sid, "name": L(*nm), "auto": bool(st.get("auto")), "status": "ok", "files": [], "kind": "",
                   "results": {}, "warnings": [], "error": "", "time_s": 0.0,
                   "params": dict(st.get("params") or {}), "analyses": list(st.get("analyses") or ())}
            src = cur
            if chain and sid in ("freq", "ir", "ts") and branch is not None:
                src = branch
            inp = (src if chain else a0).copy()
            if override in ("bulk", "slab", "molecule"):
                kind_i, vac_i = kind, vac
            else:  # the chained structure can change type (e.g. a slab built for adsorption)
                kind_i, vac_i = detect_kind(inp)
            reason = incompatible(sid, kind_i)
            rec["kind"] = kind_i
            if abort:
                rec.update(status="skipped", error=L("iş durduruldu", "job stopped"))
            elif reason:
                rec.update(status="skipped", error=reason)
            elif chain and (broken or (branch_broken and sid in ("freq", "ir", "ts"))):
                rec.update(status="skipped", error=L("önceki yapı adımı başarısız", "previous structure step failed"))
            else:
                log(f"[STEP {k + 1}/{len(steps)}] {L(*nm)}")
                d = sdir / f"{k + 1:02d}_{sid}"
                if sid in ("nvt", "nve", "npt") and chain and cur.get_momenta().any():
                    inp.set_momenta(cur.get_momenta())
                params = dict(st.get("params") or {})
                if old_s and k == start_k and sid in ("opt", "cell"):
                    ck_atoms, ck_step = read_checkpoint(d / CHECKPOINT)
                    if ck_atoms is not None and len(ck_atoms) == len(inp):
                        inp.set_cell(ck_atoms.get_cell())
                        inp.set_positions(ck_atoms.get_positions())
                        params["_resume_step"] = ck_step
                        log(f"[RESUME] {L(*nm)}: going on from optimiser step {ck_step}")
                elif old_s and k == start_k:
                    log(f"[RESUME] {L(*nm)}: this step starts again from its beginning")
                t0 = time.time()
                try:
                    r = STEP_FUNCS[sid](ctx, inp, params, kind_i, vac_i, d, *((tuple(st.get("analyses") or ()),) if sid in ("nve", "nvt", "npt") else ()))
                    rec["results"] = r["results"]
                    rec["files"] = r.get("files", [])
                    rec["warnings"] = r.get("warnings", [])
                    if r.get("out_atoms") is not None and chain:
                        if sid in BRANCH_STEPS:
                            branch = r["out_atoms"]
                        else:
                            cur = r["out_atoms"]
                    if ctx.eb.active() and sid in EB_STEPS:
                        try:
                            ebr = errorbars_for_step(ctx, sid, r, r.get("out_atoms") if r.get("out_atoms") is not None else inp)
                            if ebr:
                                rec["results"]["errorbars"] = ebr
                                rec["warnings"] = list(rec["warnings"]) + list(ebr.get("warnings") or [])
                                log(f"[INFO] Error bars ({L(*nm)}): {ebr.get('summary', '')}")
                        except Exception as exc:
                            rec["warnings"] = list(rec["warnings"]) + [L(f"Hata çubukları hesaplanamadı: {exc}",
                                                                         f"Error bars could not be computed: {exc}")]
                        finally:
                            ctx.eb.reset(sid)
                    extra = collect_extras(ctx, r.get("out_atoms") if r.get("out_atoms") is not None else inp)
                    if extra:
                        rec["results"]["extras"] = extra
                    rec["headline"] = headline(sid, rec["results"], rec["kind"])
                    rec["files"] = list(rec["files"]) + write_step_data(sid, rec["results"], d)
                    for w in rec["warnings"]:
                        log(f"[WARN] {w}")
                except Exception as exc:
                    traceback.print_exc()
                    rec.update(status="failed", error=f"{type(exc).__name__}: {exc}")
                    log(f"[STEP FAILED] {L(*nm)}: {exc}")
                    if on_fail == "stop":
                        abort = True
                    elif sid in BRANCH_STEPS:
                        branch_broken = True
                    elif sid in STRUCTURE_STEPS:
                        broken = True
                rec["time_s"] = round(time.time() - t0, 2)
            done += 1
            log(f"[PROGRESS] {done}/{total}")
            try:
                rec["said"] = other_language(rec)
            except Exception as exc:                           # a finished step is never lost to its translation
                log(f"[WARN] translation of the messages: {exc}")
            srec["steps"].append(rec)
            # what a later "resume" needs: the finished steps, the structures the next step starts from, the flags
            try:
                write_atoms_atomic(cur, res_dir / f"s{s_i:02d}_cur.extxyz")
                if branch is not None:
                    write_atoms_atomic(branch, res_dir / f"s{s_i:02d}_branch.extxyz")
            except Exception:
                pass
            tang = getattr(ctx, "neb_tangent", None)
            saved[-1]["state"] = {"broken": broken, "branch_broken": branch_broken,
                                  "ads_indices": list(ctx.ads_indices) if ctx.ads_indices is not None else None,
                                  "neb_tangent": np.asarray(tang).tolist() if tang is not None else None}
            save_progress(res_dir, saved, abort)
        try:
            final = save_structure(cur, sdir, "final_structure", poscar=True)
            srec["final_structure"] = final[0]
            srec["final_structure_files"] = final
        except Exception:
            pass
        out["structures"].append(srec)
        saved[-1]["complete"] = True
        save_progress(res_dir, saved, abort)
    out["time_s"] = round(time.time() - t_job, 1)
    counts = {"ok": 0, "failed": 0, "skipped": 0}
    for s in out["structures"]:
        for r in s["steps"]:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
    out["counts"] = counts
    write_summary(out, out_root)
    Path(out_path).write_text(json.dumps(to_jsonable(out), indent=1), encoding="utf-8")
    (out_root / "results.json").write_text(json.dumps(to_jsonable(out), indent=1), encoding="utf-8")
    hb.stop()
    shutil.rmtree(res_dir, ignore_errors=True)        # finished: nothing left to resume
    log(f"[DONE] {counts['ok']} ok, {counts['failed']} failed, {counts['skipped']} skipped -> {out_root}")
    if counts["ok"] == 0 and counts["failed"] > 0:
        sys.exit(2)


def save_progress(res_dir, saved, abort):
    try:
        Path(res_dir).mkdir(parents=True, exist_ok=True)
        _replace_text(Path(res_dir) / "progress.json",
                      json.dumps(to_jsonable({"version": 1, "abort": bool(abort), "structures": saved}), indent=1))
    except Exception as exc:
        log(f"[WARN] could not save the resume point: {exc}")


def load_progress(res_dir, structures, steps):
    """The saved progress of this job, or None when there is none or it belongs to other structures or steps."""
    try:
        data = json.loads((Path(res_dir) / "progress.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    ids = [st["id"] for st in steps]
    olds = data.get("structures") or []
    if not olds or len(olds) > len(structures):
        return None
    for s_i, o in enumerate(olds):
        recs = (o.get("srec") or {}).get("steps") or []
        if str((o.get("srec") or {}).get("path")) != str(structures[s_i]) or [r.get("id") for r in recs] != ids[:len(recs)]:
            log("[RESUME] the saved progress is for other structures or steps; starting from the beginning")
            return None
    return data


# ---------------------------------------------------------------------------
# Data and plot files in each step folder (stage 36): what the results window draws, also as CSV + PNG files,
# so the job folder holds its curves like a Materials Studio job (Energies, Convergence ...)
# ---------------------------------------------------------------------------

def _csv(path, cols):
    """cols: [(name, list)] of equal length (shorter lists are padded with blanks)."""
    n = max((len(v) for _k, v in cols), default=0)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(",".join(k for k, _v in cols) + "\n")
        for i in range(n):
            fh.write(",".join("" if i >= len(v) or v[i] is None else str(v[i]) for _k, v in cols) + "\n")
    return str(path)


def _png(path, panels, title=""):
    """panels: [(xlabel, ylabel, [(x, y, label)])], side by side. Needs matplotlib (it comes with ASE)."""
    try:
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure
    except Exception:
        return None
    fig = Figure(figsize=(5.2 * len(panels), 3.6), dpi=110, layout="constrained")
    FigureCanvasAgg(fig)
    for i, (xl, yl, lines) in enumerate(panels):
        ax = fig.add_subplot(1, len(panels), i + 1)
        for x, y, lab in lines:
            ax.plot(x, y, "-o" if len(x) < 30 else "-", ms=3, lw=1.2, label=lab)
        ax.set_xlabel(xl)
        ax.set_ylabel(yl)
        if any(lab for _x, _y, lab in lines):
            ax.legend(fontsize=7)
    if title:
        fig.suptitle(title, fontsize=10)
    if _decimals():
        _decimals().figure(fig, LANG)
    fig.savefig(path)
    return str(path)


def write_step_data(sid, res, d):
    """CSV + PNG of a step's curves in its folder; returns the files written."""
    files = []
    try:
        Path(d).mkdir(parents=True, exist_ok=True)
        if sid in ("opt", "cell") and res.get("opt_steps"):
            fr = res["opt_steps"]
            st = [f["step"] for f in fr]
            cols = [("step", st), ("energy_ev", [f["energy_ev"] for f in fr]), ("fmax_ev_a", [f["fmax_ev_a"] for f in fr])]
            if any(f.get("volume_a3") for f in fr):
                cols.append(("volume_a3", [f["volume_a3"] for f in fr]))
            files.append(_csv(Path(d) / "convergence.csv", cols))
            files.append(_png(Path(d) / "convergence.png", [(L("adım", "step"), "E (eV)", [(st, cols[1][1], "")]),
                                                            (L("adım", "step"), "fmax (eV/Å)", [(st, cols[2][1], "")])],
                              L("Yakınsama", "Convergence")))
        elif sid == "eos" and res.get("volumes"):
            v, e = res["volumes"], res["energies"]
            cel = list(zip(*res["cells"])) if res.get("cells") else []
            files.append(_csv(Path(d) / "eos_curve.csv", [("volume_a3", v), ("energy_ev", e)] + [(n, list(c)) for n, c in zip(("a", "b", "c", "alpha", "beta", "gamma"), cel)]))
            files.append(_png(Path(d) / "eos_curve.png", [("V (Å³)", "E (eV)", [(v, e, f"V0 = {res.get('v0_a3')} Å³, B = {res.get('bulk_modulus_gpa')} GPa")])],
                              "EOS"))
        elif sid == "elastic" and (res.get("c_gpa") or res.get("c2d_n_m")):
            two = res.get("dimension") == "2D"
            names = res.get("labels") if two else ["xx", "yy", "zz", "yz", "xz", "xy"]
            if res.get("c_axes") == "crystal":
                blocks = [(axes_ascii(res), res["c_gpa"]), (axes_ascii({}), res["c_cell_gpa"])]
            else:
                blocks = [(axes_ascii({}), res["c2d_n_m"] if two else res["c_gpa"])]
            files.append(_csv(Path(d) / "elastic_constants.csv", [("axes", [w for w, m in blocks for _ in m]), ("C_N_m" if two else "C_GPa", names * len(blocks))]
                              + [(n, [row[k] for _w, m in blocks for row in m]) for k, n in enumerate(names)]))
            g = res.get("engineering")
            if g:
                rows = [("density", g["density_g_cm3"], "g/cm3", "mass / volume of the cell"), ("v_longitudinal", g["v_long_m_s"], "m/s", "((K_H + 4/3 G_H) / density)^(1/2)"),
                        ("v_transverse", g["v_trans_m_s"], "m/s", "(G_H / density)^(1/2)"), ("v_mean", g["v_mean_m_s"], "m/s", "((2 / v_t^3 + 1 / v_l^3) / 3)^(-1/3)"),
                        ("Debye_temperature", g["debye_k"], "K", "elastic; Anderson 1963"), ("Vickers_hardness_Chen", g["hardness_chen_gpa"], "GPa", "empirical; 2 (k^2 G)^0.585 - 3; k = G/K; blank where negative"),
                        ("Vickers_hardness_Tian", g["hardness_tian_gpa"], "GPa", "empirical; 0.92 k^1.137 G^0.708; k = G/K")]
                files.append(_csv(Path(d) / "engineering_summary.csv", [(n, [r[i] for r in rows]) for i, n in enumerate(("property", "value", "unit", "how"))]))
        elif sid == "qha" and res.get("volume_a3"):
            T = res["temperatures_k"]
            ax3 = list(zip(*res["alpha_axes_1e6_k"]))
            cel = list(zip(*(res.get("conventional_cell_t") or res["cell_t"])))
            files.append(_csv(Path(d) / "qha.csv", [("T_K", T), ("V_A3", res["volume_a3"]), ("alpha_V_1e-6_per_K", res["alpha_v_1e6_k"])]
                              + [(f"alpha_{n}_1e-6_per_K", list(ax3[k])) for k, n in enumerate("abc")] + [(f"{n}_A", list(cel[k])) for k, n in enumerate("abc")]
                              + [("Cp_J_molK", res["cp_j_mol_k"]), ("Cv_J_molK", res["cv_j_mol_k"]), ("S_J_molK", res["entropy_j_mol_k"]), ("B_T_GPa", res["b_t_gpa"]),
                                 ("B_S_GPa", res["b_s_gpa"]), ("Grueneisen", res["gruneisen"]), ("G_eV_cell", res["gibbs_ev"])]))
            files.append(_csv(Path(d) / "qha_volumes.csv", [("V_A3", res["volumes_a3"]), ("E_eV", res["energies_ev"]), ("ZPE_eV", res["zpe_ev"]), ("lowest_THz", res["min_freq_thz"]),
                                                           ("used", [int(x) for x in res["used"]])]))
            files.append(_png(Path(d) / "qha.png", [("T (K)", "α_V (10⁻⁶ 1/K)", [(T, res["alpha_v_1e6_k"], "")]), ("T (K)", "V (Å³)", [(T, res["volume_a3"], "")]),
                                                    ("T (K)", "C_p (J/(mol·K))", [(T, res["cp_j_mol_k"], "C_p"), (T, res["cv_j_mol_k"], "C_V")])], L("Isıl genleşme (QHA)", "Thermal expansion (QHA)")))
        elif sid == "bte" and res.get("kappa_w_mk"):
            T = res["temperatures_k"]
            k, kr = list(zip(*res["kappa_w_mk"])), list(zip(*res["kappa_rta_w_mk"]))
            files.append(_csv(Path(d) / "kappa.csv", [("T_K", T)] + [(f"kappa_{n}_W_mK", list(k[i])) for i, n in enumerate(("xx", "yy", "zz", "yz", "xz", "xy"))]
                              + [(f"kappa_RTA_{n}_W_mK", list(kr[i])) for i, n in enumerate(("xx", "yy", "zz"))]
                              + ([(f"kappa_loaded_cell_{n}_W_mK", list(c)) for n, c in zip(("xx", "yy", "zz", "yz", "xz", "xy"), zip(*res["kappa_cell_w_mk"]))] if res.get("kappa_cell_w_mk") else [])
                              + [("axes", [axes_ascii(res)] * len(T))]))
            acc, sp, mo = res["accumulation"], res["spectral"], res["modes"]
            files.append(_csv(Path(d) / "kappa_mean_free_path.csv", [("mean_free_path_nm", acc["mfp_nm"]), ("share_of_kappa", acc["share"])]))
            files.append(_csv(Path(d) / "kappa_spectrum.csv", [("nu_THz", sp["freq_thz"]), ("kappa_W_mK_THz", sp["kappa"])]))
            files.append(_csv(Path(d) / "phonon_lifetimes.csv", [("nu_THz", mo["freq_thz"]), ("lifetime_ps", mo["lifetime_ps"])]))
            files.append(_csv(Path(d) / "kappa_convergence.csv", [("mesh", ["x".join(map(str, c["mesh"])) for c in res["mesh_convergence"]]), ("kappa_W_mK", [round(sum(c["kappa"][:3]) / 3, 4) for c in res["mesh_convergence"]]),
                                                                 ("fc3_cutoff_A", [c["cutoff_a"] or "full" for c in res["cutoff_convergence"]]), ("kappa_first_mesh_W_mK", [c["kappa"] for c in res["cutoff_convergence"]])]))
            files.append(_png(Path(d) / "kappa.png", [("T (K)", "κ (W/(m·K))", [(T, k[i], n) for i, n in enumerate(("xx", "yy", "zz"))]),
                                                      ("ν (THz)", "κ(ν) (W/(m·K·THz))", [(sp["freq_thz"], sp["kappa"], "")])], L("Isıl iletkenlik", "Thermal conductivity")))
        elif sid in ("nve", "nvt", "npt") and res.get("series"):
            ser = res["series"]
            t = ser.get("time_fs") or list(range(len(next(iter(ser.values())))))
            files.append(_csv(Path(d) / "md_series.csv", [(k, v) for k, v in ser.items() if isinstance(v, list)]))
            pans = []
            if ser.get("temperature_k"):
                pans.append(("t (fs)", "T (K)", [(t, ser["temperature_k"], "")]))
            ens = [(t, ser[k], k) for k in ("epot_ev_atom", "etot_ev_atom") if ser.get(k)]
            if ens:
                pans.append(("t (fs)", "E (eV/atom)", ens))
            if pans:
                files.append(_png(Path(d) / "md_series.png", pans, sid.upper()))
            msd = res.get("msd") or {}
            if msd.get("lag_fs") and msd.get("msd_a2"):
                cols = [("lag_fs", msd["lag_fs"]), ("msd_all_a2", msd["msd_a2"])] + \
                       [(f"msd_{el}_a2", v.get("msd_a2", [])) for part in ("per_molecule", "per_element") for el, v in (msd.get(part) or {}).items()]
                files.append(_csv(Path(d) / "msd.csv", cols))
                files.append(_png(Path(d) / "msd.png", [("t (fs)", "MSD (Å²)", [(msd["lag_fs"], c[1], c[0]) for c in cols[1:]])],
                                  ", ".join(f"D{f'({who})' if who else ''} = {D_} cm²/s" for who, D_ in msd_main(msd)[:3])))
            rdf = res.get("rdf") or {}
            if rdf.get("r_a") and rdf.get("g_total"):
                cols = [("r_a", rdf["r_a"]), ("g_total", rdf["g_total"])] + [(f"g_{k}", v) for k, v in (rdf.get("partials") or {}).items()]
                files.append(_csv(Path(d) / "rdf.csv", cols))
                files.append(_png(Path(d) / "rdf.png", [("r (Å)", "g(r)", [(rdf["r_a"], c[1], c[0]) for c in cols[1:]])], "RDF"))
        elif isinstance(res.get("series"), dict) and res["series"]:
            ser = {k: v for k, v in res["series"].items() if isinstance(v, list) and v}
            if ser:
                files.append(_csv(Path(d) / f"{sid}_series.csv", list(ser.items())))
                keys = list(ser)
                if len(keys) >= 2:
                    files.append(_png(Path(d) / f"{sid}_series.png", [(keys[0], k, [(ser[keys[0]], ser[k], "")]) for k in keys[1:3] if len(ser[k]) == len(ser[keys[0]])], sid.upper()))
    except Exception as exc:
        log(f"[WARN] {L('Veri/grafik dosyası yazılamadı', 'Data/plot file not written')}: {exc}")
    return [f for f in files if f]


def write_summary(out, root):
    lines = [f"# {L('İş akışı özeti', 'Workflow summary')}", "",
             f"- {L('Model', 'Model')}: {out.get('model_family')} / {out.get('model_variant')}",
             f"- {L('Cihaz', 'Device')}: {out.get('device')}",
             f"- {L('Süre', 'Time')}: {out.get('time_s')} s", ""]
    status = {"ok": L("tamam", "done"), "failed": L("başarısız", "failed"), "skipped": L("atlandı", "skipped")}
    for s in out["structures"]:
        lines += [f"## {s['name']} ({s['formula']}, {s['natoms']} {L('atom', 'atoms')}, {s['kind']})", "",
                  f"| # | {L('Adım', 'Step')} | {L('Durum', 'Status')} | {L('Sonuç', 'Result')} | {L('Süre', 'Time')} |",
                  "|---|---|---|---|---|"]
        for i, r in enumerate(s["steps"]):
            note = r.get("headline") or r.get("error") or ""
            auto = L(" (otomatik)", " (auto)") if r.get("auto") else ""
            lines.append(f"| {i + 1} | {r['name']}{auto} | {status.get(r['status'], r['status'])} | {note} | {r['time_s']} s |")
            for w in r.get("warnings", []):
                lines.append(f"|  |  |  | ⚠ {w} |  |")
        lines.append("")
    lines.append(L("Not: MLIP sonuçları, özellikle bariyerler ve adsorpsiyon enerjileri, DFT ile doğrulanmalıdır.",
                   "Note: MLIP results, especially barriers and adsorption energies, should be validated with DFT."))
    if _decimals():                                            # a page to read; the numbers for other programs are in results.json and the CSV files
        lines = [_decimals().shown(x, LANG) for x in lines]
    (Path(root) / "summary.md").write_text("\n".join(lines), encoding="utf-8")


# ---------------------------------------------------------------------------
# v1.2 single-workflow jobs (kept for queued jobs saved by older versions)
# ---------------------------------------------------------------------------

def get_spacegroup_name(atoms):
    if atoms.cell.volume <= 0:
        return "Non-periodic"
    try:
        import spglib
        cell = (atoms.cell.array, atoms.get_scaled_positions(), atoms.get_atomic_numbers())
        return spglib.get_spacegroup(cell, symprec=SYMPREC) or "-"
    except Exception:
        return "-"


def run_job(spec_path: str, out_path: str) -> None:
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    struct_path = spec["structure_path"]
    workflow = spec.get("workflow", "Optimization")
    params = spec.get("params", {})
    out_dir = Path(spec.get("output_dir", Path(struct_path).parent))
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(struct_path).stem

    print(f"[INFO] Reading structure: {struct_path}", flush=True)
    atoms = read(struct_path)
    print(f"[INFO] Formula: {atoms.get_chemical_formula()} ({len(atoms)} atoms)", flush=True)
    print(f"[INFO] Loading model {spec.get('model_family')} / {spec.get('model_variant')} on {spec.get('device')} ({spec.get('precision')})...", flush=True)

    with DownloadWatch():
        calc = build_calculator(spec)
    atoms.calc = calc
    print("[INFO] Calculator ready.", flush=True)

    result = {
        "workflow": workflow,
        "structure": stem,
        "formula": atoms.get_chemical_formula(),
        "num_atoms": len(atoms),
        "model_family": spec.get("model_family"),
        "model_variant": spec.get("model_variant"),
        "device": spec.get("device"),
    }

    if workflow == "Optimization":
        alg_name = str(params.get("Algorithm", "BFGS")).strip()
        fmax = float(params.get("fmax (eV/A)", params.get("fmax (eV/Å)", 0.01)))
        max_steps = int(float(params.get("Max Steps", 200)))
        relax_cell = str(params.get("Cell Relax", "True")).strip().lower() in ("true", "1", "yes", "evet")
        do_vib = str(params.get("Vibrations/ZPE", "False")).strip().lower() in ("true", "1", "yes", "evet")

        e0 = float(atoms.get_potential_energy())
        v0 = float(atoms.get_volume()) if atoms.cell.volume > 0 else 0.0
        target = CellFilter(atoms) if (relax_cell and atoms.cell.volume > 0) else atoms
        opt_cls = {"BFGS": BFGS, "LBFGS": LBFGS, "FIRE": FIRE}.get(alg_name, BFGS)
        opt = opt_cls(target, logfile="-")
        opt_steps = []

        def _record_opt_step():
            f_now = float(np.abs(atoms.get_forces()).max())
            e_now = float(atoms.get_potential_energy())
            v_now = float(atoms.get_volume()) if atoms.cell.volume > 0 else 0.0
            opt_steps.append({
                "step": int(opt.nsteps),
                "energy_ev": round(e_now, 6),
                "fmax_ev_a": round(f_now, 6),
                "volume_a3": round(v_now, 4),
                "positions": atoms.get_positions().round(6).tolist(),
                "cell": atoms.get_cell().round(6).tolist(),
            })

        opt.attach(_record_opt_step, interval=1)
        print(f"[INFO] Running {alg_name} optimization (fmax={fmax}, max_steps={max_steps}, cell_relax={relax_cell})...", flush=True)
        opt.run(fmax=fmax, steps=max_steps)
        if not opt_steps:
            _record_opt_step()

        e1 = float(atoms.get_potential_energy())
        f1 = float(np.abs(atoms.get_forces()).max())
        v1 = float(atoms.get_volume()) if atoms.cell.volume > 0 else 0.0
        opt_file = out_dir / f"{stem}_opt.cif"
        write(str(opt_file), atoms)

        result.update({
            "initial_energy_ev": round(e0, 6),
            "final_energy_ev": round(e1, 6),
            "delta_e_ev": round(e1 - e0, 6),
            "fmax_ev_a": round(f1, 6),
            "steps": int(opt.nsteps),
            "volume_a3": round(v1, 4),
            "delta_vol_pct": round(((v1 - v0) / v0) * 100.0, 3) if v0 > 0 else 0.0,
            "space_group": get_spacegroup_name(atoms),
            "output_file": str(opt_file),
            "opt_steps": opt_steps,
        })

        if do_vib:
            from ase.vibrations import Vibrations
            print("[INFO] Running harmonic Vibrations / ZPE analysis...", flush=True)
            with tempfile.TemporaryDirectory() as tmpd:
                vib = Vibrations(atoms, name=str(Path(tmpd) / "vib"), delta=0.01)
                vib.run()
                freqs = vib.get_frequencies()
                zpe = float(vib.get_zero_point_energy())
                vib.clean()
            imag_cnt = sum(1 for f in freqs if np.imag(f) >= 1e-3)
            result["zpe_ev"] = round(zpe, 6)
            result["imag_modes"] = int(imag_cnt)

    elif workflow == "EOS":
        from ase.eos import EquationOfState
        strain_raw = str(params.get("Strain Range", "0.03")).replace("±", "").replace("%", "").strip()
        try:
            strain_pct = float(strain_raw.split()[0].replace("(", ""))
            strain_amp = strain_pct / 100.0 if strain_pct > 0.5 else strain_pct
        except Exception:
            strain_amp = 0.04
        n_pts = max(5, int(float(params.get("Points", 7))))
        relax_ions = str(params.get("Relax Ions/Cell", "True")).strip().lower() in ("true", "1", "yes", "evet")
        fmax = float(params.get("fmax (eV/A)", params.get("fmax (eV/Å)", 0.02)))

        if atoms.cell.volume <= 0:
            raise ValueError("EOS requires a periodic unit cell.")

        # Quick pre-relax of reference cell if requested
        if relax_ions:
            print("[INFO] Pre-relaxing equilibrium cell before EOS scan...", flush=True)
            BFGS(CellFilter(atoms), logfile=None).run(fmax=fmax, steps=80)

        base_cell = atoms.get_cell().copy()
        scales = np.linspace(1.0 - strain_amp, 1.0 + strain_amp, n_pts)
        volumes, energies = [], []
        print(f"[INFO] Scanning {n_pts} volume points (linear strain +/-{strain_amp*100:.1f}%)...", flush=True)
        for i, s in enumerate(scales):
            at_i = atoms.copy()
            at_i.set_cell(base_cell * s, scale_atoms=True)
            at_i.calc = calc
            if relax_ions:
                BFGS(at_i, logfile=None).run(fmax=fmax, steps=60)
            vol_i = float(at_i.get_volume())
            e_i = float(at_i.get_potential_energy())
            volumes.append(round(vol_i, 4))
            energies.append(round(e_i, 6))
            print(f"[EOS {i+1}/{n_pts}] V = {vol_i:.3f} A^3 | E = {e_i:.6f} eV", flush=True)

        eos = EquationOfState(volumes, energies, eos="birchmurnaghan")
        v0, e0, B = eos.fit()
        b0_gpa = float(B / units.kJ * 1.0e24)
        result.update({
            "v0_a3": round(float(v0), 4),
            "e0_ev": round(float(e0), 6),
            "bulk_modulus_gpa": round(b0_gpa, 2),
            "volumes": volumes,
            "energies": energies,
        })

    elif workflow in ("MD", "MSD"):
        from ase.md.velocitydistribution import MaxwellBoltzmannDistribution
        from ase.md.langevin import Langevin
        from ase.md.nvtberendsen import NVTBerendsen
        from ase.md.verlet import VelocityVerlet

        thermostat = str(params.get("Thermostat", "Langevin")).strip()
        temp_k = float(params.get("Temp (K)", 300))
        steps = max(10, int(float(params.get("Steps", 200))))
        dt_fs = float(params.get("dt (fs)", 1.0))
        sc_raw = str(params.get("Supercell", "1")).strip().lower().split("x")[0]
        sc = max(1, int(float(sc_raw)))

        md_atoms = atoms.repeat((sc, sc, sc)) if (atoms.cell.volume > 0 and sc > 1) else atoms.copy()
        md_atoms.calc = calc
        MaxwellBoltzmannDistribution(md_atoms, temperature_K=temp_k)
        pos0 = md_atoms.get_positions().copy()

        if thermostat == "NVT-Berendsen":
            dyn = NVTBerendsen(md_atoms, timestep=dt_fs * units.fs, temperature_K=temp_k, taut=100.0 * units.fs)
        elif thermostat == "NVE-VelocityVerlet":
            dyn = VelocityVerlet(md_atoms, timestep=dt_fs * units.fs)
        else:
            dyn = Langevin(md_atoms, timestep=dt_fs * units.fs, temperature_K=temp_k, friction=0.01 / units.fs)

        traj_file = out_dir / f"{stem}_{workflow.lower()}.xyz"
        if traj_file.exists():
            traj_file.unlink()

        times, temps, epots, msds = [], [], [], []
        stride = max(1, steps // 40)
        print(f"[INFO] Starting {workflow} ({thermostat}, T={temp_k} K, steps={steps}, dt={dt_fs} fs, atoms={len(md_atoms)})...", flush=True)

        def _cb():
            nstep = dyn.nsteps
            if nstep % stride == 0 or nstep == steps:
                t_now = float(md_atoms.get_temperature())
                ep_now = float(md_atoms.get_potential_energy()) / len(md_atoms)
                disp = md_atoms.get_positions() - pos0
                msd_now = float(np.mean(np.sum(disp ** 2, axis=1)))
                times.append(round(nstep * dt_fs, 2))
                temps.append(round(t_now, 2))
                epots.append(round(ep_now, 6))
                msds.append(round(msd_now, 5))
                md_atoms.info["time_fs"] = round(nstep * dt_fs, 3)
                write(str(traj_file), md_atoms, append=True)
                print(f"[{workflow} {nstep}/{steps}] T={t_now:.1f} K | Epot={ep_now:.5f} eV/atom | MSD={msd_now:.4f} A^2", flush=True)

        dyn.attach(_cb, interval=1)
        dyn.run(steps)

        half_t = temps[len(temps) // 2:] or temps
        half_e = epots[len(epots) // 2:] or epots
        drift = float(np.std(half_e)) if len(half_e) > 1 else 0.0
        final_msd = msds[-1] if msds else 0.0
        total_time_s = (steps * dt_fs) * 1e-15
        diff_cm2_s = ((final_msd * 1e-16) / (6.0 * total_time_s)) if total_time_s > 0 else 0.0

        result.update({
            "avg_temp_k": round(float(np.mean(half_t)), 2),
            "energy_drift_ev_per_atom": round(drift, 6),
            "final_msd_a2": round(final_msd, 4),
            "diffusion_coeff_cm2_s": float(f"{diff_cm2_s:.3e}"),
            "times": times,
            "temps": temps,
            "epots": epots,
            "msds": msds,
            "output_file": str(traj_file),
        })

    elif workflow == "RDF":
        from ase.geometry.rdf import get_rdf
        rmax = float(params.get("rmax (A)", 6.5))
        nbins = max(30, int(float(params.get("nbins", 120))))
        if atoms.cell.volume <= 0:
            raise ValueError("RDF requires a periodic unit cell or bounding box.")
        sc_atoms = atoms.repeat((2, 2, 2)) if min(atoms.cell.lengths()) < 2.0 * rmax else atoms
        if min(sc_atoms.cell.lengths()) < 2.0 * rmax:
            sc_atoms = sc_atoms.repeat((2, 2, 2))
        print(f"[INFO] Computing RDF (rmax={rmax} A, nbins={nbins}, atoms={len(sc_atoms)})...", flush=True)
        rdf_vals, r_vals = get_rdf(sc_atoms, rmax=rmax, nbins=nbins)
        rdf_arr = np.asarray(rdf_vals, dtype=float)
        r_arr = np.asarray(r_vals, dtype=float)
        peak_idx = int(np.argmax(rdf_arr)) if len(rdf_arr) else 0
        peak_r = float(r_arr[peak_idx]) if len(r_arr) else 0.0
        peak_h = float(rdf_arr[peak_idx]) if len(rdf_arr) else 0.0
        rho = len(sc_atoms) / float(sc_atoms.get_volume())
        dr = float(r_arr[1] - r_arr[0]) if len(r_arr) > 1 else rmax / nbins
        mask = r_arr <= (peak_r + 0.45)
        coord_num = float(np.sum(4.0 * np.pi * (r_arr[mask] ** 2) * rdf_arr[mask] * rho * dr))
        result.update({
            "rmax_a": round(rmax, 3),
            "peak_position_a": round(peak_r, 3),
            "peak_height": round(peak_h, 3),
            "coordination_number": round(coord_num, 2),
            "r_vals": [round(float(x), 4) for x in r_arr],
            "g_vals": [round(float(y), 4) for y in rdf_arr],
        })

    Path(out_path).write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"[DONE] Saved result JSON -> {out_path}", flush=True)



if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):                                # a Windows console (cp1254) cannot show R̂ or ≈: "?" instead of a failed step
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(errors="replace") if _s.isatty() else _s.reconfigure(encoding="utf-8", errors="replace")     # a pipe or a log file: UTF-8, as the program reads it
    try:
        _spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        LIVE["dir"] = str(Path(sys.argv[1]).resolve().parent)
        if _spec.get("weights_mode"):
            fetch_weights(_spec, sys.argv[2])
        elif _spec.get("steps"):
            run_workflow(_spec, sys.argv[2])
        else:
            run_job(sys.argv[1], sys.argv[2])
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        sys.exit(1)
