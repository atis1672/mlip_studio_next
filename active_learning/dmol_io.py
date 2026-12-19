"""DMol³ input writing and output reading (plan item 10), next to castep_io and vasp_io.

Checked against real DMol³ 2017 outputs (19 December 2026): an energy job (settings, energy with DFT-D, refusal
for missing forces) and a geometry optimisation of benzene in a periodic box (first step's energy and forces; the
forces point the way the optimiser then moved the atoms), and a geometry optimisation of TiO2 anatase with a 5x5x2
k-point grid (same checks). Not yet checked: spin-polarised runs, a job run with Symmetry on, the .grad file. The
reader follows the .outmol layout that ASE's DMol³ interface
(``ase.calculators.dmol``) reads: the last ``Ef ...Ha`` line is the total energy, the last ``df ATOMIC COORDINATES``
block holds the positions (bohr) and, when DMol³ printed them, the energy derivatives (Ha/bohr) in the same lines;
``translation vector [a0]`` lines hold the cell; "Message: DMol3 job finished successfully" marks a normal end. When
the .outmol has no derivatives, forces come from the ``.grad`` file next to it (``$gradients`` block, Ha/bohr), as ASE
reads them. Force = minus the gradient. Units: 1 Ha = 27.211... eV, 1 bohr = 0.529... Å (``ase.units``).

DMol³ prints no stress tensor for a single point, so its labels have no stress; fine-tuning then leaves the stress
term out (``has_stress`` in the engine). Atoms are matched back to the written structure by position, with the same
matching as for CASTEP (``castep_io._match_order``), so a rotated or re-ordered cell is handled.

Writing: ``<id>.car`` (the structure for Materials Studio), ``<id>.cif``, ``<id>.input`` (DMol³ keywords: energy and
gradient, functional, basis, spin, no symmetry) and ``order.json``. The k-point spacing and the other settings are
listed in DMOL3_AYARLAR.txt / DMOL3_SETTINGS.txt for the Materials Studio window.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
from ase import Atoms
from ase.io import write as ase_write
from ase.units import Bohr, Hartree

from active_learning.castep_io import ParseResult, _match_order
from active_learning.fileio import atomic_write
from active_learning.profile import DFTProfile

UNTESTED_NOTE = ("DMol3 reading is experimental: it was checked on real DMol3 2017 optimisations (a molecule in a box, TiO2 "
                 "anatase with k-points), not yet on spin-polarised runs; check the first labels of a new system against Materials Studio")

_FUNCTIONALS = {"PBE": "pbe", "PW91": "pw91", "RPBE": "rpbe", "PBESOL": "pbesol", "BLYP": "blyp", "BP": "bp",
                "PWC": "pwc", "VWN": "vwn", "HCTH": "hcth", "M06L": "m06-l", "SCAN": "scan"}


def is_dmol_output(path) -> bool:
    n = Path(path).name.lower()
    return n.endswith(".outmol") or n.endswith(".grad")


def functional_keyword(xc: str) -> str:
    key = str(xc).strip().upper().replace("-", "").replace("_", "")
    return _FUNCTIONALS.get(key, str(xc).strip().lower())


# ------------------------------------------------------------------------------------------------ writing
def write_input(profile: DFTProfile, atoms: Atoms) -> str:
    lines = [("Calculate", "gradient"), ("Print", "eigval_last_it"),
             ("Functional", functional_keyword(profile.xc_functional)), ("Basis", profile.dmol_basis or "dnp"),
             ("Symmetry", "off"),                           # no reorientation: forces stay in the written frame
             ("Spin_polarization", "unrestricted" if profile.spin_polarised else "restricted"),
             ("SCF_Density_Convergence", "1.0e-6"), ("SCF_Iterations", str(int(profile.max_scf_cycles)))]
    if np.all(atoms.pbc):
        lines.append(("Kpoints", "on"))
    lines += [(str(k), str(v)) for k, v in (profile.extra_param or {}).items()]
    return "".join(f"{k:<32s}{v}\n" for k, v in lines)


def write_job(atoms: Atoms, folder, seed: str, profile: DFTProfile) -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    a = atoms.copy()
    if np.any(a.pbc):
        a.pbc = True                                       # DMol3 takes fully periodic or fully isolated systems
    ase_write(str(folder / f"{seed}.car"), a, format="dmol-car")
    ase_write(str(folder / f"{seed}.cif"), atoms, format="cif")
    (folder / f"{seed}.input").write_text(write_input(profile, a), encoding="utf-8")
    order = {"seed": seed, "code": "dmol3", "symbols": atoms.get_chemical_symbols(),
             "cell": [list(map(float, v)) for v in atoms.cell],
             "scaled_positions": [list(map(float, p)) for p in atoms.get_scaled_positions(wrap=False)]}
    atomic_write(folder / "order.json", json.dumps(order, indent=1))
    return folder


SETTINGS_TR = """MLIP Active Learning Studio - DMol3 adımları (DENEYSEL: gerçek DMol3 çıktısıyla henüz sınanmadı)
1. Her alt klasör bir yapıdır: <kod>.car (Materials Studio'ya açın), <kod>.cif ve <kod>.input (DMol3 anahtar kelimeleri).
2. Materials Studio'da: Modules > DMol3 > Calculation. Task: Energy. Properties/Job: kuvvetleri hesaplatın (gradient).
   Fonksiyonel: {xc}   Temel küme (basis): {basis}   Spin: {spin}   Symmetry: kapalı (off)
   k-noktası: aralık {kp} 1/Å (periyodik yapılar için).
3. Hücreyi ve atomları DEĞİŞTİRMEYİN. Tüm yapılar aynı ayarlarla hesaplanmalı.
4. Her klasörde <kod>.outmol (ve varsa <kod>.grad) oluşmalı. Dosya adlarını değiştirmeyin.
5. Programa dönün, DFT sekmesinde "DMol3 çıktılarını yükle" ile .outmol dosyalarını seçin.
6. DMol3 tek nokta hesabında gerilme (stress) vermez: bu projede ince ayar gerilmesiz yapılır.
"""
SETTINGS_EN = """MLIP Active Learning Studio - DMol3 steps (EXPERIMENTAL: not yet tested with a real DMol3 output)
1. Every sub-folder is one structure: <id>.car (open it in Materials Studio), <id>.cif and <id>.input (DMol3 keywords).
2. In Materials Studio: Modules > DMol3 > Calculation. Task: Energy. Have the forces (gradient) calculated.
   Functional: {xc}   Basis: {basis}   Spin: {spin}   Symmetry: off
   k-points: spacing {kp} 1/A (periodic structures).
3. Do NOT change the cell or the atoms. Every structure must use the same settings.
4. Every folder should end up with <id>.outmol (and <id>.grad if written). Do not rename the files.
5. Go back to the program and choose the .outmol files with "Load DMol3 outputs" on the DFT tab.
6. DMol3 gives no stress for a single point: fine-tuning in this project runs without the stress term.
"""


def write_batch_files(root, seeds, profile: DFTProfile) -> None:
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    kw = dict(xc=functional_keyword(profile.xc_functional), basis=profile.dmol_basis or "dnp",
              spin="unrestricted" if profile.spin_polarised else "restricted", kp=f"{profile.kpoints_mp_spacing:g}")
    (root / "DMOL3_AYARLAR.txt").write_text(SETTINGS_TR.format(**kw), encoding="utf-8")
    (root / "DMOL3_SETTINGS.txt").write_text(SETTINGS_EN.format(**kw), encoding="utf-8")
    sh = ["#!/bin/sh", f'DMOL_CMD="${{DMOL_CMD:-{profile.dmol_command}}}"', 'HERE="$(cd "$(dirname "$0")" && pwd)"']
    sh += [f'cd "$HERE/{s}" && $DMOL_CMD {s}' for s in seeds]
    (root / "run_all.sh").write_bytes(("\n".join(sh) + "\n").encode("utf-8"))


# ------------------------------------------------------------------------------------------------ reading
_RX_EF = re.compile(r"^\s*Ef\s+(-?\d+\.\d+(?:[EeDd][-+]?\d+)?)\s*Ha", re.M)
_RX_TV = re.compile(r"^\s*translation\s+vector\s*\[a0\]\s+(\d)\s+(\S+)\s+(\S+)\s+(\S+)", re.M | re.I)
_RX_DF = re.compile(r"^\s*df\s+ATOMIC\s+COORDINATES", re.I)
_SETTING_KEYS = ("calculate", "symmetry", "functional", "basis", "spin_polarization", "dftd", "kpoints", "pseudopotential",
                 "integration_grid", "charge")
_RX_SETTING = re.compile(r"^\s*([A-Za-z_]+)\s+(.*?)\s*(?:<--)?\s*$")


def _float(s: str) -> float:
    return float(s.replace("D", "E").replace("d", "e"))


def scan_outmol(text: str) -> dict:
    info = {"code": "dmol3", "finished": "DMol3 job finished successfully" in text,
            "errors": [ln.strip() for ln in text.splitlines() if ln.startswith("Error")][:5]}
    ef = _RX_EF.findall(text)
    info["n_ef"] = len(ef)
    info["energy_ha"] = _float(ef[-1]) if ef else None
    # the echoed input: "INPUT_DMOL keywords (for archive):" up to the next ">8" rule (real DMol3 2017 marks each line with "<--")
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if "INPUT_DMOL keywords" in ln), None)
    block = lines
    if start is not None:
        end = next((j for j in range(start + 2, len(lines)) if lines[j].rstrip().endswith(">8")), len(lines))
        block = lines[start + 1:end]
    settings = {}
    for ln in block:
        m = _RX_SETTING.match(ln)
        if m and m.group(1).lower() in _SETTING_KEYS and m.group(1).lower() not in settings and m.group(2):
            settings[m.group(1).lower()] = m.group(2).strip()
    info["settings"] = settings
    m = re.search(r"N_atoms\s*=\s*(\d+)", text)
    info["n_atoms"] = int(m.group(1)) if m else None
    info["scf_converged"] = "Message: SCF converged" in text
    info["scf_not_converged"] = bool(re.search(r"SCF\s+(not\s+converged|did\s+not\s+converge)", text, re.I))
    m = re.search(r"Total DFT-D energy\s*=\s*(-?\d+\.\d+)\s*Ha", text)
    info["dftd_energy_ha"] = _float(m.group(1)) if m else None
    info["dispersion"] = settings.get("dftd") if (settings.get("dftd") or "").lower() not in ("", "none", "off") else None
    return info


def energies_before_blocks(text: str) -> list:
    """For every 'df ATOMIC COORDINATES' block, the last 'Ef' energy (Ha) printed before it: the converged energy of that
    geometry (in a real DMol3 2017 .outmol the final 'Ef' line of a step comes right before its 'df' lines)."""
    lines = text.splitlines()
    out, last = [], None
    for ln in lines:
        m = _RX_EF.match(ln)
        if m:
            last = _float(m.group(1))
        elif _RX_DF.match(ln):
            out.append(last)
    return out


def read_all_blocks(text: str, n_atoms: int | None = None) -> list:
    """Every 'df ATOMIC COORDINATES' block, in file order: [(symbols, positions in bohr, gradients in Ha/bohr or None)].
    A single point has one; a geometry optimisation has one per step (the first is the starting geometry)."""
    lines = text.splitlines()
    starts = [i for i, ln in enumerate(lines) if _RX_DF.match(ln)]
    return [_block_at(lines, s, n_atoms) for s in starts]


def read_blocks(text: str, n_atoms: int | None = None):
    """The last 'df ATOMIC COORDINATES' block: (symbols, positions in bohr, gradients or None, number of blocks)."""
    blocks = read_all_blocks(text, n_atoms)
    if not blocks:
        return None, None, None, 0
    return (*blocks[-1], len(blocks))


def _block_at(lines, start, n_atoms):
    i = start + 2                                         # header line, then the x y z line
    syms, pos, grad = [], [], []
    while i < len(lines):
        f = lines[i].split()
        if len(f) < 5 or f[0] != "df" or not re.match(r"^[A-Z][a-z]?\d*$", f[1]):
            break
        try:
            p = [_float(x) for x in f[2:5]]
            g = [_float(x) for x in f[5:8]] if len(f) >= 8 else None
        except ValueError:
            break
        syms.append(re.sub(r"\d+$", "", f[1])); pos.append(p); grad.append(g)
        i += 1
        if n_atoms and len(syms) == n_atoms:
            break
    g = None if any(x is None for x in grad) else np.array(grad, float)
    return syms, np.array(pos, float), g


def read_grad_file(path, n_atoms: int):
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    out = None
    for i, ln in enumerate(lines):
        if ln.strip().lower().startswith("$gradients"):
            try:
                out = np.array([[_float(x) for x in lines[j].split()[1:4]] for j in range(i + 1, i + 1 + n_atoms)], float)
            except (ValueError, IndexError):
                out = None
    return out


def profile_mismatch(info: dict, profile: dict | None) -> list[str]:
    out = []
    if not profile:
        return out
    s = info.get("settings") or {}
    want = functional_keyword(profile.get("xc_functional", ""))
    got = str(s.get("functional", "")).lower()
    if got and want and got != want:
        out.append(f"functional in the file ({got}) differs from the profile's {want}")
    basis = str(profile.get("dmol_basis") or "dnp").lower()
    if s.get("basis") and str(s["basis"]).lower() != basis:
        out.append(f"basis in the file ({s['basis']}) differs from the profile's {basis}")
    sp = str(s.get("spin_polarization", "")).lower()
    if sp and (sp == "unrestricted") != bool(profile.get("spin_polarised")):
        out.append(f"spin in the file is {sp}, the profile is {'spin-polarised' if profile.get('spin_polarised') else 'not spin-polarised'}")
    return out


def parse_dmol(path, original: Atoms | None = None, seed: str = "") -> ParseResult:
    """Read a single-point DMol³ result (.outmol, with .grad next to it if the .outmol has no derivatives)."""
    path = Path(path)
    if path.suffix.lower() == ".grad":
        path = path.with_suffix(".outmol")
    res = ParseResult(ok=False, seed=seed or path.stem, energy_kind="energy")
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        res.reasons.append(f"file cannot be read: {exc}")
        return res
    info = scan_outmol(text)
    res.castep_info = info
    if not info["finished"]:
        res.reasons.append("calculation did not finish normally (no 'DMol3 job finished successfully' line)"
                           + (f": {info['errors'][0]}" if info["errors"] else ""))
        return res
    if info["scf_not_converged"]:
        res.reasons.append("the SCF did not converge")
        return res
    if info["energy_ha"] is None:
        res.reasons.append("no 'Ef ... Ha' energy line found in the .outmol")
        return res
    n = len(original) if original is not None else None
    calc = str(info["settings"].get("calculate", "")).lower()
    sym = str(info["settings"].get("symmetry", "")).lower()
    blocks = read_all_blocks(text, n)
    n_blocks = len(blocks)
    syms, pos, grad = blocks[-1] if blocks else (None, None, None)
    if not syms:
        if calc == "energy":
            res.reasons.append("this DMol3 job calculated the energy only ('Calculate energy'), so the .outmol has no forces; a label "
                               "needs forces: run the .input this program wrote ('Calculate gradient'), or a task that calculates the gradient")
        else:
            res.reasons.append("no 'df ATOMIC COORDINATES' block found in the .outmol")
        return res
    if sym and sym != "off":
        res.warnings.append(f"DMol3 ran with 'Symmetry {sym}'; the input this program writes sets it off so that every atom is listed in the written frame")
    if info.get("n_atoms") and len(syms) != info["n_atoms"]:
        res.reasons.append(f"the forces block lists {len(syms)} atoms but the job has {info['n_atoms']}"
                           + (" (with Symmetry on DMol3 may list only the symmetry-unique atoms; run with Symmetry off)" if sym and sym != "off" else ""))
        return res
    use_first = False
    if n_blocks > 1 and original is not None:
        # a geometry optimisation: its first step is the structure this program wrote, so that step is the label
        s0, p0, g0 = blocks[0]
        if len(s0) == len(original):
            syms, pos, grad = s0, p0, g0
            use_first = True
            e_steps = energies_before_blocks(text)
            if not e_steps or e_steps[0] is None:
                res.reasons.append("no 'Ef' energy line before the first optimisation step")
                return res
            info["energy_ha"] = e_steps[0]
            res.warnings.append(f"geometry optimisation with {n_blocks} steps: the first step (the written structure) is used as the label")
    if n_blocks > 1 and not use_first:
        res.warnings.append(f"{n_blocks} geometry blocks in the file: the last one is used; a label should come from a single point")
    if grad is None and use_first:
        res.reasons.append("the first optimisation step has no derivatives in the .outmol (a .grad file holds the last step only)")
        return res
    if grad is None:
        gfile = path.with_suffix(".grad")
        grad = read_grad_file(gfile, len(syms)) if gfile.exists() else None
        if grad is None:
            res.reasons.append("no forces: the .outmol has no derivatives and no .grad file with a $gradients block is next to it "
                               "(have DMol3 calculate the gradient)")
            return res
    cell = np.zeros((3, 3))
    tv = _RX_TV.findall(text)
    for k, x, y, z in tv[-3:]:
        cell[int(k) - 1] = [_float(x), _float(y), _float(z)]
    periodic = bool(tv)
    parsed = Atoms(symbols=syms, positions=pos * Bohr, cell=cell * Bohr if periodic else None, pbc=periodic)
    forces = -np.asarray(grad, float) * Hartree / Bohr
    energy = float(info["energy_ha"]) * Hartree       # single point: the last 'Ef'; optimisation: the first step's (set above)
    res.warnings.append(UNTESTED_NOTE)
    if info.get("dispersion"):
        res.warnings.append(f"the energy includes the DFT-D dispersion correction ({info['dispersion']}); every structure of the project "
                            "must use the same dispersion setting")
    res.warnings.append("DMol3 gives no stress for a single point: this structure has no stress label")
    if original is not None:
        if periodic:
            idx, why, R = _match_order(parsed, original)
        else:
            idx, why, R = _match_isolated(parsed, original)
        if idx is None:
            res.reasons.append(str(why).replace(".castep", ".outmol"))
            return res
        f_orig = np.zeros_like(forces)
        f_orig[idx] = forces
        forces = f_orig @ R.T
        out = original.copy()
    else:
        out = parsed
    if not np.isfinite(forces).all() or not np.isfinite(energy):
        res.reasons.append("energy or forces are not finite numbers")
        return res
    res.ok, res.atoms, res.energy, res.forces, res.stress = True, out, energy, forces, None
    return res


def _match_isolated(parsed: Atoms, original: Atoms, tol_ang: float = 0.01):
    """Molecule (no cell): same element counts and positions within ``tol_ang`` after removing a shift. No rotation
    (the input asks for Symmetry off, so DMol3 keeps the frame)."""
    if len(parsed) != len(original):
        return None, f"atom count differs ({len(parsed)} in .outmol, {len(original)} expected)", None
    from scipy.optimize import linear_sum_assignment
    shift = original.positions.mean(axis=0) - parsed.positions.mean(axis=0)
    pp = parsed.positions + shift
    idx = np.full(len(parsed), -1, dtype=int)
    sp, so = np.array(parsed.get_chemical_symbols()), np.array(original.get_chemical_symbols())
    for s in sorted(set(so)):
        a, b = np.where(sp == s)[0], np.where(so == s)[0]
        if len(a) != len(b):
            return None, f"number of {s} atoms differs", None
        d = np.linalg.norm(pp[a][:, None, :] - original.positions[b][None, :, :], axis=2)
        r, c = linear_sum_assignment(d)
        if d[r, c].max() > tol_ang:
            return None, f"atom positions differ from the written structure by up to {d[r, c].max():.3f} A (was the structure changed or rotated?)", None
        idx[a[r]] = b[c]
    return idx, "", np.eye(3)
