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
import json
import math
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

import numpy as np
from ase import Atoms, units
from ase.constraints import FixAtoms
from ase.io import read, write
from ase.optimize import BFGS, FIRE, LBFGS, MDMin

try:
    from ase.filters import FrechetCellFilter as CellFilter
except ImportError:  # older ASE
    from ase.constraints import ExpCellFilter as CellFilter

LANG = "tr"
EV_A2_TO_J_M2 = 16.021766208
EV_TO_THZ = 241.7989242
EV_TO_CM1 = 8065.543937
OPTIMIZERS = {"BFGS": BFGS, "LBFGS": LBFGS, "FIRE": FIRE, "MDMin": MDMin}


def L(tr, en):
    return tr if LANG == "tr" else en


def log(msg):
    print(msg, flush=True)


# ---------------------------------------------------------------------------
# Calculators
# ---------------------------------------------------------------------------

def _opts(spec):
    return spec.get("model_options") or {}


def _d3_calculator(device, dtype, damping):
    from torch_dftd.torch_dftd3_calculator import TorchDFTD3Calculator
    import torch

    return TorchDFTD3Calculator(
        device=device, damping=damping, xc="pbe",
        dtype=torch.float64 if dtype == "float64" else torch.float32,
    )


def build_calculator(spec):
    family = spec.get("model_family", "MACE_MP")
    variant = spec.get("model_variant", "medium-0b2")
    device = spec.get("device", "cpu")
    dtype = spec.get("precision", "float64")
    d3 = spec.get("d3_dispersion", "none")
    opts = _opts(spec)

    if family == "EMT":  # ASE test potential, used by the test suite only
        from ase.calculators.emt import EMT

        return EMT()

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
            except ImportError:
                print("[WARN] torch-dftd not installed; running without D3.", flush=True)
            return mace_mp(**kwargs)
        calc = mace_mp(**kwargs)
        if head:
            log(f"[INFO] MACE head: {head} (available: {getattr(calc, 'available_heads', '?')})")
        if disp:
            try:
                from ase.calculators.mixing import SumCalculator
                return SumCalculator([calc, _d3_calculator(device, dtype, d3)])
            except ImportError:
                print("[WARN] torch-dftd not installed; running without D3.", flush=True)
        return calc

    if family == "SevenNet":
        try:
            from sevenn.calculator import SevenNetCalculator
        except ImportError:  # sevenn < 0.10
            from sevenn.sevennet_calculator import SevenNetCalculator
        model_arg = variant if variant and variant != "default" else "7net-0"
        # Multi-fidelity models need a fidelity ("modal"): "7net-mf-ompa:mpa" selects
        # MPtrj + sAlex, "7net-mf-ompa:omat24" selects OMat24. Without it SevenNet
        # raises "modal argument missing".
        modal = str(opts.get("modal", "") or "").strip() or None
        if ":" in model_arg:
            model_arg, modal = model_arg.split(":", 1)
        elif model_arg == "7net-mf-ompa" and not modal:
            modal = "mpa"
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
        if family == "ORB_v2" and name == "orb-v2":
            orbff = pretrained.orb_v2(device=device)
            return ORBCalculator(orbff, device=device)
        loader = getattr(pretrained, "ORB_PRETRAINED_MODELS", {}).get(name) or getattr(pretrained, name.replace("-", "_"), None)
        if loader is None:
            raise ValueError(f"Unknown ORB model: {name}")
        precision = "float64" if dtype == "float64" else "float32-high"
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
        return CHGNetCalculator(model=model, use_device=device)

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


def run_optimizer(target, name="BFGS", fmax=0.02, steps=500, logfile=None, callback=None):
    opt = OPTIMIZERS.get(name, BFGS)(target, logfile=logfile)
    if callback is not None:
        opt.attach(callback, interval=1)
    conv = opt.run(fmax=fmax, steps=steps)
    return bool(conv), int(opt.nsteps)


def max_force(atoms):
    f = atoms.get_forces()
    return float(np.sqrt((f ** 2).sum(axis=1)).max()) if len(f) else 0.0


def cell_mask_for_slab(axis):
    pairs = [(0, 0), (1, 1), (2, 2), (1, 2), (0, 2), (0, 1)]
    return [0 if axis in p else 1 for p in pairs]


def spacegroup(atoms):
    if not is_periodic(atoms):
        return "-"
    try:
        import spglib
        cell = (atoms.cell.array, atoms.get_scaled_positions(), atoms.get_atomic_numbers())
        return spglib.get_spacegroup(cell, symprec=1e-3) or "-"
    except Exception:
        return "-"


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

    def _rec():
        if len(frames) < 400:
            frames.append({
                "step": len(frames), "energy_ev": round(float(atoms.get_potential_energy()), 6),
                "fmax_ev_a": round(max_force(atoms), 5),
                "volume_a3": round(float(atoms.get_volume()), 4) if is_periodic(atoms) else 0.0,
                "positions": atoms.get_positions().round(5).tolist(), "cell": atoms.get_cell().round(5).tolist(),
            })

    name = str(p.get("optimizer", "BFGS"))
    fmax = float(p.get("fmax", 0.02))
    steps = int(float(p.get("steps", 500)))
    log(f"[OPT] {name}, fmax={fmax}, steps<={steps}, cell={'yes' if cell else 'no'}, fixed atoms={len(fixed)}")
    conv, n = run_optimizer(target, name, fmax, steps, logfile="-", callback=_rec)
    if not conv:
        warnings.append(L(f"{steps} adımda yakınsamadı.", f"Did not converge in {steps} steps."))
    e1 = float(atoms.get_potential_energy())
    v1 = float(atoms.get_volume()) if is_periodic(atoms) else 0.0
    res = dict(initial_energy_ev=round(e0, 6), final_energy_ev=round(e1, 6), delta_e_ev=round(e1 - e0, 6),
               energy_per_atom_ev=round(e1 / len(atoms), 6), fmax_ev_a=round(max_force(atoms), 5), steps=n,
               converged=conv, n_fixed=len(fixed), opt_steps=frames)
    if is_periodic(atoms):
        res.update(volume_a3=round(v1, 4), delta_vol_pct=round((v1 - v0) / v0 * 100.0, 3) if v0 > 0 else 0.0,
                   cell_lengths_a=np.round(atoms.cell.lengths(), 5).tolist(),
                   cell_angles_deg=np.round(atoms.cell.angles(), 4).tolist(), space_group=spacegroup(atoms))
    files = save_structure(atoms, d, "relaxed" if cell else "optimized")
    return dict(results=res, files=files, out_atoms=atoms, warnings=warnings)


def step_cell(ctx, atoms, p, kind, vac, d):
    return step_opt(ctx, atoms, p, kind, vac, d, cell=True)


def step_eos(ctx, atoms, p, kind, vac, d):
    from ase.eos import EquationOfState

    if not is_periodic(atoms):
        raise ValueError(L("EOS periyodik bir hücre ister.", "EOS needs a periodic cell."))
    ctx.prep(atoms)
    amp = float(p.get("strain_pct", 2.0)) / 100.0
    n = max(5, int(float(p.get("points", 9))))
    relax = str(p.get("relax_ions", True)).lower() in ("true", "1")
    fmax = float(p.get("fmax", 0.02))
    base = atoms.get_cell().copy()
    vols, ens = [], []
    for i, s in enumerate(np.linspace(1.0 - amp, 1.0 + amp, n)):
        at = atoms.copy()
        at.set_cell(base * s, scale_atoms=True)
        ctx.prep(at)
        if relax:
            run_optimizer(at, "BFGS", fmax, 200)
        vols.append(float(at.get_volume()))
        ens.append(float(at.get_potential_energy()))
        log(f"[EOS {i + 1}/{n}] V = {vols[-1]:.3f} A^3 | E = {ens[-1]:.6f} eV")
    eos_type = str(p.get("eos_type", "birchmurnaghan"))
    eos = EquationOfState(vols, ens, eos=eos_type)
    v0, e0, B = eos.fit()
    res = dict(eos_type=eos_type, v0_a3=round(float(v0), 4), e0_ev=round(float(e0), 6),
               bulk_modulus_gpa=round(float(B / units.GPa), 3), volumes=np.round(vols, 4).tolist(),
               energies=np.round(ens, 6).tolist())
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
    return dict(results=res, files=[], out_atoms=None, warnings=[])


VOIGT_PAIRS = [(0, 0), (1, 1), (2, 2), (1, 2), (0, 2), (0, 1)]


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
            if relax:
                run_optimizer(at, "BFGS", fmax, 300)
            stresses.append(at.get_stress(voigt=True))
            k += 1
            log(f"[ELASTIC {k}/{total}] strain component {j + 1}, e = {e:+.4f}")
        stresses = np.array(stresses)
        for i in range(6):
            C[i, j] = np.polyfit(strains, stresses[:, i], 1)[0]
    res = {}
    warnings = []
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
        Cg = 0.5 * (C + C.T) / units.GPa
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
        en = vib.get_energies()
        fr = vib.get_frequencies()
        zpe = float(vib.get_zero_point_energy())
        vib.clean()
    freqs = [(-float(x.imag) if abs(x.imag) > 1e-8 else float(x.real)) for x in fr]
    imag = [round(f, 2) for f in freqs if f < 0 and abs(f) > 1e-6]
    real_e = sorted(float(e.real) for e in en if abs(e.imag) < 1e-8 and e.real > 0)
    if kind == "molecule" and len(idx) == len(atoms) and len(real_e) > 6:
        real_e = real_e[6:]  # drop translations / rotations
    real_e = [e for e in real_e if e > 1e-3]
    T = float(p.get("temperature_k", 298.15))
    res = dict(frequencies_cm1=np.round(freqs, 2).tolist(), n_imag=len(imag), imag_cm1=imag,
               zpe_ev=round(zpe, 5), indices=[i + 1 for i in idx], temperature_k=T)
    warnings = []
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


def step_phon(ctx, atoms, p, kind, vac, d):
    from ase.dft.kpoints import monkhorst_pack
    from ase.phonons import Phonons

    if not is_periodic(atoms):
        raise ValueError(L("Fonon hesabı periyodik bir hücre ister.", "Phonons need a periodic cell."))
    ax = vac if (kind == "slab" and vac is not None) else None
    sc = parse_supercell(p.get("supercell", "auto"))
    if sc == "auto":
        lmin = float(p.get("min_length_a", 10.0))
        h = axis_heights(atoms.cell.array)
        sc = tuple(1 if i == ax else max(1, int(math.ceil(lmin / h[i] - 1e-6))) for i in range(3))
    log(f"[PHONON] supercell {sc[0]}x{sc[1]}x{sc[2]} ({len(atoms) * sc[0] * sc[1] * sc[2]} atoms), "
        f"{6 * len(atoms)} displaced calculations")
    at = atoms.copy()
    ctx.prep(at)
    work = Path(tempfile.mkdtemp(prefix="mlip_phon_"))
    try:
        ph = Phonons(at, ctx.calc, supercell=sc, name=str(work / "phonon"), delta=float(p.get("delta", 0.01)),
                     use_mean_minimum_images=False)
    except TypeError:  # older ASE
        ph = Phonons(at, ctx.calc, supercell=sc, name=str(work / "phonon"), delta=float(p.get("delta", 0.01)))
    try:
        ph.run()
        ph.read(acoustic=True)
        pbc = [i != ax for i in range(3)]
        path = at.cell.bandpath(npoints=int(float(p.get("npoints", 200))), pbc=pbc)
        bs = ph.get_band_structure(path, verbose=False)
        en = np.asarray(bs.energies)[0]  # (nk, nbranch), eV
        x, X, labels = path.get_linear_kpoint_axis()
        m = int(float(p.get("dos_mesh", 20)))
        mesh = tuple(1 if i == ax else m for i in range(3))
        q = monkhorst_pack(mesh)
        omega = np.asarray(ph.band_structure(q, verbose=False))  # (nq, nbranch) eV
        fmin, fmax_ = float(omega.min()), float(omega.max())
        hist_e = np.linspace(min(0.0, fmin), fmax_ * 1.05 + 1e-4, 400)
        sigma = max(1e-4, (fmax_ - min(0.0, fmin)) / 200.0)
        dos = np.exp(-((hist_e[:, None] - omega.ravel()[None, :]) ** 2) / (2 * sigma ** 2)).sum(axis=1)
        dos /= (dos.sum() * (hist_e[1] - hist_e[0])) / (3 * len(at))
        tmax = float(p.get("t_max", 1000.0))
        tstep = float(p.get("t_step", 10.0))
        temps = np.arange(0.0, tmax + 1e-9, tstep)
        zpe, F, S, Cv = _thermal_from_modes(omega, temps)
    finally:
        try:
            ph.clean()
        except Exception:
            pass
    min_thz = float(en.min() * EV_TO_THZ)
    unstable = min_thz < -0.3
    res = dict(supercell=list(sc), band_x=np.round(x, 5).tolist(), band_special_x=np.round(X, 5).tolist(),
               band_labels=list(labels), band_thz=np.round(en * EV_TO_THZ, 4).tolist(),
               dos_thz=np.round(hist_e * EV_TO_THZ, 4).tolist(), dos=np.round(dos, 5).tolist(),
               min_freq_thz=round(min_thz, 4), dynamically_stable=not unstable,
               zpe_ev_per_cell=round(float(zpe), 5), temperatures_k=temps.round(2).tolist(),
               free_energy_ev=np.round(F, 6).tolist(), entropy_ev_k=[float(f"{v:.6e}") for v in S],
               cv_ev_k=[float(f"{v:.6e}") for v in Cv], natoms_cell=len(at))
    for T0 in (300.0,):
        if temps[-1] >= T0:
            k = int(np.argmin(abs(temps - T0)))
            res.update(f_300k_ev=round(float(F[k]), 5), s_300k_ev_k=float(f"{S[k]:.6e}"), cv_300k_ev_k=float(f"{Cv[k]:.6e}"))
    warnings = []
    if unstable:
        warnings.append(L(f"Sanal fonon modu var (en düşük {min_thz:.2f} THz): yapı dinamik olarak kararsız olabilir.",
                          f"Imaginary phonon modes (lowest {min_thz:.2f} THz): the structure may be dynamically unstable."))
    log(f"[PHONON] lowest frequency {min_thz:.3f} THz, ZPE {zpe:.4f} eV/cell")
    return dict(results=res, files=[], out_atoms=None, warnings=warnings)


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


def _msd(frames, times_fs, symbols, p, kind, vac):
    """MSD with multiple time origins; D from a linear fit (cm^2/s)."""
    pos = np.asarray(frames)  # (nf, N, 3)
    nf = len(pos)
    if nf < 4:
        return {}
    dt = times_fs[1] - times_fs[0] if len(times_fs) > 1 else 1.0
    max_lag = max(2, nf // 2)
    lags = np.arange(max_lag)
    syms = np.array(symbols)
    out = {"lag_fs": (lags * dt).round(3).tolist(), "per_element": {}}
    groups = {"all": np.arange(pos.shape[1])}
    for el in sorted(set(symbols)):
        groups[el] = np.where(syms == el)[0]
    a = float(p.get("msd_fit_start_pct", 20.0)) / 100.0
    b = float(p.get("msd_fit_end_pct", 80.0)) / 100.0
    i0, i1 = int(a * (max_lag - 1)), max(int(a * (max_lag - 1)) + 2, int(b * (max_lag - 1)))
    for name, idx in groups.items():
        msd = np.zeros(max_lag)
        msd_xy = np.zeros(max_lag)
        for lag in range(1, max_lag):
            disp = pos[lag:, idx, :] - pos[:-lag, idx, :]
            sq = (disp ** 2)
            msd[lag] = sq.sum(axis=2).mean()
            inplane = [i for i in range(3) if not (kind == "slab" and i == (vac if vac is not None else 2))]
            msd_xy[lag] = sq[:, :, inplane].sum(axis=2).mean()
        t = lags[i0:i1] * dt
        slope = np.polyfit(t, msd[i0:i1], 1)[0] if len(t) >= 2 else 0.0
        D = slope / 6.0 * 0.1  # A^2/fs -> cm^2/s
        rec = {"msd_a2": msd.round(5).tolist(), "D_cm2_s": float(f"{D:.4e}")}
        if kind == "slab":
            s2 = np.polyfit(t, msd_xy[i0:i1], 1)[0] if len(t) >= 2 else 0.0
            rec["D_inplane_cm2_s"] = float(f"{s2 / 4.0 * 0.1:.4e}")
        if name == "all":
            out.update(rec)
        else:
            out["per_element"][name] = rec
    return out


def _rdf(frame_atoms, p):
    from ase.geometry.rdf import get_rdf

    at0 = frame_atoms[0]
    if not is_periodic(at0):
        return {}
    hmin = float(axis_heights(at0.cell.array).min())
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
    if str(p.get("rdf_pairs", True)).lower() in ("true", "1"):
        nums = sorted(set(at0.get_atomic_numbers()))
        pairs = [(i, j) for k, i in enumerate(nums) for j in nums[k:]][:10]
        from ase.data import chemical_symbols
        out["partials"] = {}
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
            fb["thermostat"] = "langevin"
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
        frame_atoms.append(a)
        write(str(traj), a, append=True)
        if step % log_every == 0:
            log(f"[MD {ensemble.upper()} {step}/{steps}] T={rec['temperature_k'][-1]:.1f} K | Epot={ep:.5f} eV/atom"
                + (f" | V={rec['volume_a3'][-1]:.2f} A^3" if periodic and ensemble == "npt" else ""))

    log(f"[MD] {ensemble.upper()} {name}, T={T} K, {steps} steps x {dt_fs} fs, {n} atoms")
    dyn.attach(cb, interval=1)  # ASE also calls observers at step 0
    dyn.run(steps)
    ctx.has_md_velocities = True
    nf = len(rec["time_fs"])
    k0 = int(float(p.get("equil_fraction", 0.5)) * nf)
    prod = slice(k0, None)
    T_arr = np.array(rec["temperature_k"][prod]) if nf else np.array([0.0])
    res = {"thermostat": name, "steps": steps, "natoms": n,
           "avg_temperature_k": round(float(T_arr.mean()), 2), "std_temperature_k": round(float(T_arr.std()), 2),
           "avg_epot_ev_atom": round(float(np.mean(rec["epot_ev_atom"][prod])), 6) if nf else None}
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
        res["msd"] = _msd(frames[k0:], rec["time_fs"][k0:], atoms.get_chemical_symbols(), p, kind, vac)
        if res["msd"].get("D_cm2_s") is not None:
            log(f"[MSD] D = {res['msd']['D_cm2_s']:.3e} cm^2/s")
    if "rdf" in analyses:
        res["rdf"] = _rdf(frame_atoms[k0:] or frame_atoms, p)
    files = [str(traj)] + save_structure(atoms, d, f"{ensemble}_last_frame")
    return dict(results=res, files=files, out_atoms=atoms, warnings=md_warnings)


def step_neb(ctx, atoms, p, kind, vac, d):
    from ase.mep import NEB
    from ase.mep.neb import NEBOptimizer, NEBTools

    fs_path = str(p.get("final_file", "")).strip()
    if not fs_path or not Path(fs_path).exists():
        raise FileNotFoundError(L("Bitiş yapısı (FS) dosyası bulunamadı.", "Final-structure (FS) file not found."))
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
    ctx.prep(IS)
    ctx.prep(FS)
    if str(p.get("relax_endpoints", True)).lower() in ("true", "1"):
        ef = float(p.get("endpoint_fmax", 0.02))
        log(L("[NEB] Uç yapılar optimize ediliyor...", "[NEB] Optimising endpoints..."))
        run_optimizer(IS, "BFGS", ef, 500)
        run_optimizer(FS, "BFGS", ef, 500)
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

    def progress(opt):
        def _cb():
            if opt.nsteps % 10 == 0:
                try:
                    es = [im.get_potential_energy() for im in images]
                    log(f"[NEB step {opt.nsteps}] barrier ~ {max(es) - es[0]:.3f} eV")
                except Exception:
                    pass
        return _cb

    log(f"[NEB] {len(images) - 2} images, {method} interpolation, method={mode}, optimizer={oname}, fmax={fmax}")
    conv = False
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
               ts_image=ts, n_images=len(images) - 2, converged=conv, method=mode, **path)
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

    slab = surface(bulk_atoms, tuple(hkl), int(layers), vacuum=float(vacuum) / 2.0, periodic=True)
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
    return e


def reference_energy(ctx, ads_name, ads_atoms, p):
    if str(p.get("reference", "auto")) == "custom":
        return float(p.get("ref_energy", 0.0)), L("kendi değerin", "your value")
    if ads_name in REF_RECIPES:
        recipe = REF_RECIPES[ads_name]
        e = sum(c * gas_energy(ctx, m) for m, c in recipe.items())
        txt = " ".join(f"{'+' if c > 0 else '-'} {abs(c):g}·E({m})" for m, c in recipe.items()).lstrip("+ ")
        return e, txt
    if ads_name == "file":
        m = ads_atoms.copy()
        m.center(vacuum=7.5)
        m.pbc = True
        ctx.prep(m, neutral=True)
        run_optimizer(m, "BFGS", 0.01, 300)
        return float(m.get_potential_energy()), L("adsorbat (gaz fazı)", "adsorbate (gas phase)")
    return gas_energy(ctx, ads_name), f"E({ads_name})"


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
    if kind == "bulk":
        slab = build_slab(atoms, parse_hkl(p.get("hkl", "1,1,1")), int(float(p.get("layers", 4))),
                          float(p.get("vacuum_a", 12.0)), parse_supercell(p.get("repeat", "2x2"), dims=2))
        log(f"[ADS] slab built from bulk: {len(slab)} atoms")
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
    ctx.ads_indices = list(range(len(slab), len(conf_b)))
    res = dict(adsorbate=name, reference=ref_txt, e_slab_ev=round(e_slab, 5), e_ref_ev=round(e_ref, 5),
               sites=rows_sorted, best_site=rows[kb]["site"], best_e_ads_ev=round(eb, 4), n_sites=len(rows),
               slab_natoms=len(slab))
    warnings = list(site_warn)
    if any(r["lateral_shift_a"] > 1.0 for r in rows):
        warnings.append(L("Bazı adsorbatlar başka bir siteye kaydı (yanal kayma > 1 Å).",
                          "Some adsorbates moved to another site (lateral shift > 1 Å)."))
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
    if kind == "bulk":
        bulk_at = atoms.copy()
        ctx.prep(bulk_at)
        slab = build_slab(bulk_at, parse_hkl(p.get("hkl", "1,1,1")), int(float(p.get("layers", 6))), float(p.get("vacuum_a", 12.0)))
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
    if str(p.get("relax_slab", True)).lower() in ("true", "1"):
        run_optimizer(slab, "BFGS", fmax, 500)
    e_slab = float(slab.get_potential_energy())
    area = float(np.linalg.norm(np.cross(slab.cell[0], slab.cell[1])))
    gamma = (e_slab - r * e_bulk) / (2.0 * area)
    res = dict(gamma_j_m2=round(gamma * EV_A2_TO_J_M2, 4), gamma_ev_a2=round(gamma, 6), e_slab_ev=round(e_slab, 5),
               e_bulk_per_atom_ev=round(e_bulk / len(bulk_at), 6), area_a2=round(area, 4), slab_natoms=len(slab),
               n_bulk_units=round(r, 3))
    log(f"[SURF] gamma = {gamma * EV_A2_TO_J_M2:.3f} J/m^2")
    return dict(results=res, files=save_structure(slab, d, "slab"), out_atoms=None, warnings=[])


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
    else:
        b = ase_bulk(symbol)
        ctx.prep(b)
        run_optimizer(CellFilter(b), "BFGS", 0.01, 300)
        mu, src = float(b.get_potential_energy()) / len(b), f"E({symbol}, bulk)/atom"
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
        mu, src = float(p.get("mu_value", 0.0)), L("kendi değerin", "your value")
    else:
        mu, src = elemental_mu(ctx, sym)
    ef = e_def - e_perf + mu
    res = dict(removed_element=sym, removed_index=idx + 1, e_perfect_ev=round(e_perf, 5), e_defect_ev=round(e_def, 5),
               mu_ev=round(mu, 5), mu_source=src, e_vacancy_ev=round(ef, 4), host_natoms=len(host))
    log(f"[VAC] E_f({sym}) = {ef:.3f} eV")
    return dict(results=res, files=save_structure(defect, d, "vacancy"), out_atoms=None, warnings=[])


# ---------------------------------------------------------------------------
# Monte Carlo (Workbench step "mc", plan item 4b)
# ---------------------------------------------------------------------------
# The chain below makes the same moves, in the same order of random numbers, as Active Learning's chain
# (active_learning/al_worker.py task_mc) when only the default moves are on, so the same seed and settings give the same
# energy trace (tests/test_mc_workbench.py checks it). Two moves are new here: a rigid move of a whole water molecule
# (translation + rotation about its centre of mass, the O-H bonds and the angle are kept) and the exchange of the
# positions of two atoms of different elements (dopant / site disorder). The worker is a standalone script, so the
# small statistics helpers are repeated here (same formulas as active_learning/mcstats.py).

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
        return float(max(tau_m[int(ok[0])], 1.0)), True
    return float(max(tau_m[-1], 1.0)), False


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


def mc_chain(atoms, calc, temperature_k=300.0, n_equil=500, n_prod=2000, thin=20, step=0.05, p_all=0.1, adapt=True, seed=0,
             molecules=(), p_mol=0.0, rot_deg=30.0, swap_pairs=(), p_swap=0.0, on_snapshot=None, progress=None, cancelled=None):
    """One Metropolis chain. Returns energies of every production step, acceptance numbers per move and the final state.

    Move choice per step: u = random(); u < p_all -> all atoms shaken by 0.3*step; then, if molecules are given,
    u < p_all + p_mol -> one molecule moved rigidly; then, if swap pairs are given, u < ... + p_swap -> two atoms of a
    pair exchange positions; otherwise one atom is displaced by a Gaussian of width ``step``. The step width is tuned
    in the equilibration phase only (as in Active Learning) and then frozen."""
    rng = np.random.default_rng(seed)
    a = atoms
    a.calc = calc
    kT = float(temperature_k) * units.kB
    sym = np.array(a.get_chemical_symbols())
    molecules = [list(m) for m in molecules]
    pairs = []
    for pa in swap_pairs:
        ia, ib = np.where(sym == pa[0])[0], np.where(sym == pa[1])[0]
        if len(ia) and len(ib) and pa[0] != pa[1]:
            pairs.append((ia, ib))
    pm = float(p_mol) if molecules else 0.0
    ps = float(p_swap) if pairs else 0.0
    rot = np.radians(float(rot_deg))
    e_cur = float(a.get_potential_energy())
    if not np.isfinite(e_cur):
        raise ValueError("the starting energy is not finite")
    st = float(step)
    moves = {k: [0, 0] for k in ("atom", "all", "molecule", "swap")}
    energies = []
    n_acc_prod = n_acc_blk = n_blk = n_acc_eq = 0
    for it in range(n_equil + n_prod):
        if cancelled is not None and cancelled():
            raise RuntimeError("stopped")
        old = a.positions.copy()
        u = rng.random()
        if u < p_all:
            kind = "all"
            a.positions = old + rng.normal(scale=0.3 * st, size=old.shape)
        elif pm and u < p_all + pm:
            kind = "molecule"
            m = molecules[int(rng.integers(len(molecules)))]
            p = _unwrapped(a, m)
            masses = a.get_masses()[m]
            com = (masses[:, None] * p).sum(0) / masses.sum()
            R = _rotation(rng.normal(size=3), rng.uniform(-rot, rot))
            pos = old.copy()
            pos[m] = com + (p - com) @ R.T + rng.normal(scale=st, size=3)
            a.positions = pos
        elif ps and u < p_all + pm + ps:
            kind = "swap"
            ia, ib = pairs[int(rng.integers(len(pairs)))]
            i, j = int(ia[int(rng.integers(len(ia)))]), int(ib[int(rng.integers(len(ib)))])
            pos = old.copy()
            pos[[i, j]] = pos[[j, i]]
            a.positions = pos
        else:
            kind = "atom"
            j = int(rng.integers(len(a)))
            pos = old.copy()
            pos[j] += rng.normal(scale=st, size=3)
            a.positions = pos
        try:
            e_new = float(a.get_potential_energy())
        except Exception:
            e_new = float("inf")
        d = e_new - e_cur
        accept = bool(np.isfinite(e_new) and (d <= 0 or rng.random() < np.exp(-d / kT)))
        moves[kind][0] += 1
        moves[kind][1] += int(accept)
        if accept:
            e_cur = e_new
        else:
            a.positions = old
        if it < n_equil:
            n_acc_eq += int(accept)
            n_acc_blk += int(accept)
            n_blk += 1
            if adapt and n_blk == 50:
                r = n_acc_blk / n_blk
                if r > 0.5:
                    st = min(st * 1.2, 0.5)
                elif r < 0.3:
                    st = max(st * 0.8, 0.005)
                n_acc_blk, n_blk = 0, 0
        else:
            n_acc_prod += int(accept)
            energies.append(e_cur)
            if on_snapshot is not None and (it - n_equil + 1) % thin == 0:
                on_snapshot(it - n_equil + 1, e_cur)
        if progress is not None and (it + 1) % 100 == 0:
            progress(it + 1, n_equil + n_prod)
    return {"energies": energies, "step_final": st, "acceptance_equil": n_acc_eq / max(n_equil, 1),
            "acceptance_prod": n_acc_prod / max(n_prod, 1), "moves": moves, "energy": e_cur}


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


def step_mc(ctx, atoms, p, kind, vac, d):
    ctx.prep(atoms)
    d.mkdir(parents=True, exist_ok=True)
    T = float(p.get("temperature_k", 300.0))
    n_eq, n_prod = int(float(p.get("n_equil", 200))), int(float(p.get("n_prod", 1000)))
    thin = max(1, int(float(p.get("thin", 10))))
    warnings = []
    water = []
    wm = str(p.get("water_moves", "auto"))
    if wm != "off":
        water = find_water(atoms)
        if wm == "on" and not water:
            warnings.append(L("Su hamlesi açık ama yapıda su molekülü bulunamadı.", "Water moves are on but no water molecule was found."))
    pairs = []
    for tok in str(p.get("swap_pairs", "") or "").replace(";", ",").split(","):
        tok = tok.strip()
        if tok:
            ab = [x.strip() for x in tok.split("-")]
            if len(ab) == 2 and ab[0] and ab[1]:
                pairs.append((ab[0], ab[1]))
    unc_calc, unc_label = None, None
    try:
        unc_calc, unc_label = _uncertainty_member(ctx, str(p.get("uncertainty_model", "auto")), p.get("uncertainty_custom", ""))
    except Exception as exc:
        warnings.append(L(f"Belirsizlik modeli kurulamadı, izleme yapılmadı: {exc}", f"The check model could not be built, no monitoring: {exc}"))
    every = max(1, int(float(p.get("uncertainty_every", 5))))
    thr = float(p.get("uncertainty_threshold", 0.3))
    samples_path = d / "mc_trajectory.extxyz"
    flagged_path = d / "mc_flagged_frames.extxyz"
    for f in (samples_path, flagged_path):
        if f.exists():
            f.unlink()
    unc = {"model": unc_label, "step": [], "max_force_diff_ev_a": [], "threshold_ev_a": thr, "n_flagged": 0}
    n_saved = [0]

    def snap(k, e):
        s = atoms.copy()
        s.calc = None
        s.info.update({"mc_step": int(k), "mc_energy": float(e)})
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

    log(f"[MC] T={T} K, {n_eq}+{n_prod} steps, {len(atoms)} atoms, water molecules: {len(water)}, swap pairs: {pairs or '-'}"
        + (f", check model {unc_label}" if unc_label else ""))
    r = mc_chain(atoms, ctx.calc, T, n_eq, n_prod, thin, float(p.get("step", 0.05)), float(p.get("p_all", 0.1)),
                 bool(p.get("adapt", True)) if not isinstance(p.get("adapt"), str) else p.get("adapt") == "True",
                 int(float(p.get("seed", 0))), molecules=water, p_mol=float(p.get("water_move_prob", 0.3)),
                 rot_deg=float(p.get("rotation_deg", 30.0)), swap_pairs=pairs, p_swap=float(p.get("swap_prob", 0.1)),
                 on_snapshot=snap, progress=lambda i, n: log(f"[MC {i}/{n}]"))
    e = np.asarray(r["energies"], float)
    tau, reliable = mc_autocorr_time(e)
    n_steps = len(e)
    ess_chain = float(min(n_steps, max(1.0, n_steps / max(tau, 1.0)))) if n_steps else 0.0
    nat = len(atoms)
    res = {"temperature_k": T, "n_equil": n_eq, "n_prod": n_prod, "thin": thin, "natoms": nat,
           "acceptance_equil": round(r["acceptance_equil"], 4), "acceptance_prod": round(r["acceptance_prod"], 4),
           "step_final_a": round(r["step_final"], 5), "tau_steps": round(tau, 2), "tau_reliable": bool(reliable),
           "n_saved": n_saved[0], "ess_saved": round(min(n_saved[0], ess_chain), 2),
           "mean_energy_ev_atom": round(float(e.mean()) / nat, 7) if n_steps else None,
           "std_energy_ev_atom": round(float(e.std()) / nat, 7) if n_steps else None,
           "n_water": len(water), "swap_pairs": ["-".join(x) for x in pairs],
           "moves": {k: {"proposed": v[0], "accepted": v[1]} for k, v in r["moves"].items() if v[0]},
           "series": {"step": decimate(list(range(1, n_steps + 1))), "energy_ev_atom": decimate([round(x / nat, 7) for x in e])}}
    if unc_label:
        res["uncertainty"] = unc
        if unc["n_flagged"]:
            warnings.append(L(f"{unc['n_flagged']} karede iki model arasındaki kuvvet farkı {str(thr).replace('.', ',')} eV/Å eşiğini aştı: model bu bölgede güvenilmez olabilir. "
                              "Bu kareler mc_flagged_frames.extxyz dosyasında; Aktif Öğrenme'ye aday olarak gönderilebilir.",
                              f"On {unc['n_flagged']} frames the force difference between the two models exceeded {thr} eV/Å: the model may be "
                              "unreliable there. These frames are in mc_flagged_frames.extxyz and can be sent to Active Learning as candidates."))
    if r["acceptance_prod"] < 0.10:
        warnings.append(L("Kabul oranı çok düşük: adım çok büyük, zincir takılıyor.", "Acceptance very low: step too large, the chain sticks."))
    elif r["acceptance_prod"] > 0.70:
        warnings.append(L("Kabul oranı çok yüksek: adım çok küçük, yapı uzayı yavaş taranıyor.", "Acceptance very high: step too small, slow exploration."))
    if n_saved[0] and res["ess_saved"] < 0.5 * n_saved[0]:
        warnings.append(L("Kareler hâlâ ilişkili: daha seyrek kare alın ya da zinciri uzatın.", "Snapshots are still correlated: thin more or run longer."))
    warnings.append(L("Zincir modele güvenir: model yanlışsa yanlış bölgeleri tarar.", "The chain trusts the model: where it is wrong, the chain visits wrong regions."))
    files = ([str(samples_path)] if samples_path.exists() else []) + ([str(flagged_path)] if flagged_path.exists() else [])
    files += save_structure(atoms, d, "mc_last_frame")
    return dict(results=res, files=files, out_atoms=atoms, warnings=warnings)


STEP_FUNCS = {
    "sp": step_sp, "opt": step_opt, "cell": step_cell, "eos": step_eos, "elastic": step_elastic,
    "freq": step_freq, "ir": step_ir, "phon": step_phon, "neb": step_neb, "ts": step_ts,
    "ads": step_ads, "surf": step_surf, "vac": step_vac,
    "nve": lambda c, a, p, k, v, d, an=(): step_md(c, a, p, k, v, d, "nve", an),
    "nvt": lambda c, a, p, k, v, d, an=(): step_md(c, a, p, k, v, d, "nvt", an),
    "npt": lambda c, a, p, k, v, d, an=(): step_md(c, a, p, k, v, d, "npt", an),
    "mc": step_mc,
}
STRUCTURE_STEPS = {"cell", "opt", "ads", "neb", "ts", "npt", "nvt", "nve"}
BRANCH_STEPS = {"ads", "neb", "ts"}  # their structure feeds only freq / IR / TS, not the main line
PERIODIC_STEPS = {"cell", "eos", "elastic", "phon", "npt", "ads", "surf", "vac"}
STEP_NAMES = {
    "sp": ("Tek nokta enerji", "Single point"), "opt": ("Yapı optimizasyonu", "Geometry optimisation"),
    "cell": ("Hücre + iyon gevşetme", "Cell + ion relaxation"), "eos": ("EOS", "EOS"),
    "elastic": ("Elastik sabitler", "Elastic constants"), "freq": ("Titreşim / ZPE", "Vibrations / ZPE"),
    "ir": ("IR spektrumu", "IR spectrum"), "phon": ("Fonon", "Phonons"), "neb": ("NEB / CI-NEB", "NEB / CI-NEB"),
    "ts": ("TS arama (dimer)", "TS search (dimer)"), "ads": ("Adsorpsiyon", "Adsorption"),
    "surf": ("Yüzey enerjisi", "Surface energy"), "vac": ("Boşluk oluşumu", "Vacancy formation"),
    "nve": ("MD · NVE", "MD · NVE"), "nvt": ("MD · NVT", "MD · NVT"), "npt": ("MD · NPT", "MD · NPT"),
    "mc": ("Monte Carlo", "Monte Carlo"),
}


def incompatible(sid, kind):
    if kind == "molecule" and sid in PERIODIC_STEPS:
        return L("periyodik hücre gerekir; yapı molekül", "needs a periodic cell; structure is a molecule")
    if kind == "slab" and sid == "eos":
        return L("yüzeyde EOS yapılmaz", "no EOS for slabs")
    return None


def _yn(v):
    return L("evet", "yes") if v else L("hayır", "no")


def headline(sid, r):
    """One line per step for the summary, in the job language."""
    try:
        if sid == "sp":
            if "energy_ev" in r:
                return f"E = {r['energy_ev']:.5f} eV ({r['energy_per_atom_ev']:.5f} eV/atom)"
            return f"μ = {r.get('dipole_debye', '-')} D"
        if sid in ("opt", "cell"):
            s = f"E = {r['final_energy_ev']:.5f} eV, fmax = {r['fmax_ev_a']:.4f} eV/Å, {r['steps']} " + L("adım", "steps")
            if "volume_a3" in r:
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
            return L("en düşük frekans", "lowest frequency") + f" {r['min_freq_thz']:.3f} THz, " + L("kararlı", "stable") + f": {_yn(r['dynamically_stable'])}"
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
        if sid == "mc":
            s = L("kabul", "acceptance") + f" {r['acceptance_prod']:.2f}, " + L("etkin örnek", "effective samples") + f" {r['ess_saved']:.1f}/{r['n_saved']}"
            if r.get("uncertainty"):
                s += ", " + L("eşik üstü kare", "frames above threshold") + f" {r['uncertainty']['n_flagged']}"
            return s
        if sid in ("nve", "nvt", "npt"):
            s = f"<T> = {r['avg_temperature_k']:.1f} K"
            if "avg_density_g_cm3" in r and sid == "npt":
                s += f", ρ = {r['avg_density_g_cm3']:.4f} g/cm³"
            if r.get("msd", {}).get("D_cm2_s") is not None:
                s += f", D = {r['msd']['D_cm2_s']:.2e} cm²/s"
            return s
    except Exception:
        pass
    return ""


def run_workflow(spec, out_path):
    global LANG
    LANG = spec.get("lang", "tr") if spec.get("lang") in ("tr", "en") else "tr"
    out_root = Path(spec.get("output_dir") or Path(spec["structure_path"]).parent)
    out_root.mkdir(parents=True, exist_ok=True)
    structures = spec.get("structures") or [spec["structure_path"]]
    steps = spec.get("steps") or []
    chain = bool(spec.get("chain", True))
    on_fail = spec.get("on_fail", "stop")
    log(f"[INFO] Model: {spec.get('model_family')} / {spec.get('model_variant')} on {spec.get('device')} ({spec.get('precision')})")
    calc = build_calculator(spec)
    ctx = Ctx(spec, calc)
    log("[INFO] Calculator ready.")
    total = max(1, len(structures) * len(steps))
    done = 0
    abort = False
    out = {"workflow": "Workflow", "model_family": spec.get("model_family"), "model_variant": spec.get("model_variant"),
           "model_key": spec.get("model_key"), "device": spec.get("device"), "lang": LANG, "output_dir": str(out_root),
           "structures": []}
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
        cur = a0.copy()  # main line: cell/opt/MD results
        branch = None  # adsorption configuration or transition state, used by freq/IR/TS
        broken = False
        branch_broken = False
        for k, st in enumerate(steps):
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
                t0 = time.time()
                try:
                    r = STEP_FUNCS[sid](ctx, inp, st.get("params") or {}, kind_i, vac_i, d, *((tuple(st.get("analyses") or ()),) if sid in ("nve", "nvt", "npt") else ()))
                    rec["results"] = r["results"]
                    rec["files"] = r.get("files", [])
                    rec["warnings"] = r.get("warnings", [])
                    if r.get("out_atoms") is not None and chain:
                        if sid in BRANCH_STEPS:
                            branch = r["out_atoms"]
                        else:
                            cur = r["out_atoms"]
                    extra = collect_extras(ctx, r.get("out_atoms") if r.get("out_atoms") is not None else inp)
                    if extra:
                        rec["results"]["extras"] = extra
                    rec["headline"] = headline(sid, rec["results"])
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
            srec["steps"].append(rec)
        try:
            final = save_structure(cur, sdir, "final_structure", poscar=True)
            srec["final_structure"] = final[0]
            srec["final_structure_files"] = final
        except Exception:
            pass
        out["structures"].append(srec)
    out["time_s"] = round(time.time() - t_job, 1)
    counts = {"ok": 0, "failed": 0, "skipped": 0}
    for s in out["structures"]:
        for r in s["steps"]:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
    out["counts"] = counts
    write_summary(out, out_root)
    Path(out_path).write_text(json.dumps(to_jsonable(out), indent=1), encoding="utf-8")
    (out_root / "results.json").write_text(json.dumps(to_jsonable(out), indent=1), encoding="utf-8")
    log(f"[DONE] {counts['ok']} ok, {counts['failed']} failed, {counts['skipped']} skipped -> {out_root}")
    if counts["ok"] == 0 and counts["failed"] > 0:
        sys.exit(2)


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
        return spglib.get_spacegroup(cell, symprec=1e-3) or "-"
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
    try:
        _spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        if _spec.get("steps"):
            run_workflow(_spec, sys.argv[2])
        else:
            run_job(sys.argv[1], sys.argv[2])
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        sys.exit(1)
