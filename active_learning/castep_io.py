"""CASTEP input writing and .castep parsing.

The program never runs CASTEP. It writes one folder per selected structure with a
``.cell``, a ``.param`` and a ``.cif`` file plus an ``order.json`` that remembers the atom
order, and later reads the ``.castep`` files the user produced.

Parsing uses ASE's maintained CASTEP reader and adds its own checks (normal end, SCF
convergence, single point, cell and atom matching). CASTEP lists atoms grouped by
species (ascending atomic number), so forces are mapped back to the original atom order
by species and fractional position; a file that cannot be mapped is rejected.
"""
from __future__ import annotations

import json
import re
import warnings
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from ase import Atoms
from ase.io import read as ase_read, write as ase_write

from active_learning.fileio import atomic_write
from active_learning.profile import DFTProfile

_NEGATIVE = ("not converged", "has not converged", "did not converge", "convergence failure",
             "failed to converge", "not reached the groundstate", "scf cycles performed but")


def _fmt(x: float) -> str:
    return f"{x:.10f}"


def write_cell(atoms: Atoms, profile: DFTProfile) -> str:
    lines = ["%BLOCK LATTICE_CART", "ANG"]
    for v in atoms.cell:
        lines.append("  " + "  ".join(_fmt(c) for c in v))
    lines += ["%ENDBLOCK LATTICE_CART", "", "%BLOCK POSITIONS_FRAC"]
    for s, p in zip(atoms.get_chemical_symbols(), atoms.get_scaled_positions(wrap=False)):
        spin = ""
        if profile.spin_polarised and s in profile.initial_spin:
            spin = f"  SPIN={float(profile.initial_spin[s]):g}"
        lines.append(f"{s:<3s}" + "  ".join(_fmt(c) for c in p) + spin)
    lines += ["%ENDBLOCK POSITIONS_FRAC", "", f"KPOINTS_MP_SPACING : {profile.kpoints_mp_spacing:g}"]
    if profile.species_pot:
        lines += ["", "%BLOCK SPECIES_POT"] + [f"{el}  {pot}" for el, pot in profile.species_pot.items()] + ["%ENDBLOCK SPECIES_POT"]
    for k, v in profile.extra_cell.items():
        lines.append(f"{k} : {v}")
    return "\n".join(lines) + "\n"


def write_param(profile: DFTProfile) -> str:
    lines = [
        "TASK : SinglePoint",
        f"XC_FUNCTIONAL : {profile.xc_functional}",
        f"CUT_OFF_ENERGY : {profile.cut_off_energy_ev:g} eV",
        f"SPIN_POLARISED : {'TRUE' if profile.spin_polarised else 'FALSE'}",
        f"ELEC_ENERGY_TOL : {profile.elec_energy_tol_ev:g} eV",
        f"MAX_SCF_CYCLES : {int(profile.max_scf_cycles)}",
        f"CALCULATE_STRESS : {'TRUE' if profile.calculate_stress else 'FALSE'}",
    ]
    for k, v in profile.extra_param.items():
        lines.append(f"{k} : {v}")
    return "\n".join(lines) + "\n"


def write_job(atoms: Atoms, folder, seed: str, profile: DFTProfile) -> Path:
    """Write seed.cell, seed.param, seed.cif and order.json into ``folder``."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{seed}.cell").write_text(write_cell(atoms, profile), encoding="utf-8")
    (folder / f"{seed}.param").write_text(write_param(profile), encoding="utf-8")
    ase_write(str(folder / f"{seed}.cif"), atoms, format="cif")
    order = {"seed": seed, "symbols": atoms.get_chemical_symbols(),
             "cell": [list(map(float, v)) for v in atoms.cell],
             "scaled_positions": [list(map(float, p)) for p in atoms.get_scaled_positions(wrap=False)]}
    atomic_write(folder / "order.json", json.dumps(order, indent=1))
    return folder


STEPS_TR = """MLIP Active Learning Studio - DFT adımları
1. Bu klasördeki her alt klasör bir yapıdır (.cell, .param ve .cif dosyaları içerir).
2. CASTEP'i her yapı için çalıştırın (Materials Studio'dan veya "{cmd} <ad>" komutuyla; toplu çalıştırma için run_all dosyası var).
3. Sonuçta her klasörde <ad>.castep dosyası oluşmalı. Dosyaları klasörlerinden çıkarmayın.
4. Programa dönün, "DFT" sekmesinde "CASTEP çıktılarını yükle…" düğmesine basın.
5. SCF'si yakınsamayan hesaplar etiket olarak alınmaz; nedeniyle birlikte listelenir.
"""
STEPS_EN = """MLIP Active Learning Studio - DFT steps
1. Every sub-folder here is one structure (it holds .cell, .param and .cif files).
2. Run CASTEP for each structure (from Materials Studio or with "{cmd} <name>"; run_all does it in batch).
3. Every folder should end up with a <name>.castep file. Do not move the files out of their folders.
4. Go back to the program and press "Load CASTEP outputs…" on the DFT tab.
5. Calculations whose SCF did not converge are not accepted as labels; they are listed with the reason.
"""


MS_TR = """Materials Studio ile DFT (her yapı için)

Önemli: Hücreyi ve atom konumlarını DEĞİŞTİRMEYİN. Primitif hücreye çevirmeyin, simetri uygulamayın,
geometri optimizasyonu yapmayın. Program, .castep içindeki hücre ve atomları yazdığı yapıyla karşılaştırır;
uyuşmazsa dosyayı reddeder (yanlış etikete karşı koruma).

1. File > Import ile ilgili klasördeki <kod>.cif dosyasını açın (kod = s000123 gibi).
2. Modules > CASTEP > Calculation:
   - Task: Energy (tek nokta)
   - Functional: {xc}
   - Energy cut-off: {cut} eV (More... > Basis set / Custom)
   - K-point separation: {kpt} 1/Å (Electronic sekmesi)
   - SCF yakınsama: "Fine" veya daha sıkı; spin-polarized: {spin}
   - Properties sekmesinde Stress İŞARETLİ olsun (kuvvetler zaten yazılır).
   - Zaman kazanmak için: Hirshfeld/Mulliken analizlerini kapatın; "finite basis set correction" kapalı olsun
     (açıkken hesap ~1,5 kat uzar; program zaten düzeltmesiz enerjiyi kullanır, kuvvetlerle tutarlıdır).
3. Run. Bitince sonuç klasöründeki <kod>.castep dosyasını bulun
   (Project Explorer > sonuç klasörü > sağ tık > Show in Explorer; "Files" altında).
4. Tüm .castep dosyalarını bir klasörde toplayıp programda "CASTEP çıktılarını yükle" ile seçin.
   Dosya adı yapının kodu ile başlamalı (örn. s000123.castep); gerekirse yeniden adlandırın.
Menü adları Materials Studio sürümüne göre biraz değişebilir.
"""

MS_EN = """DFT with Materials Studio (for every structure)

Important: do NOT change the cell or the atom positions. No primitive-cell conversion, no symmetry,
no geometry optimisation. The program compares the cell and atoms in the .castep file with what it wrote
and rejects the file if they differ (protection against wrong labels).

1. File > Import the <code>.cif file from the folder (code = e.g. s000123).
2. Modules > CASTEP > Calculation:
   - Task: Energy (single point)
   - Functional: {xc}
   - Energy cut-off: {cut} eV (More... > Basis set / Custom)
   - K-point separation: {kpt} 1/A (Electronic tab)
   - SCF convergence: "Fine" or tighter; spin-polarised: {spin}
   - Tick Stress on the Properties tab (forces are always written).
   - To save time: switch off Hirshfeld/Mulliken analyses and the finite basis set correction
     (it makes the run ~1.5x longer; the program uses the uncorrected energy, which matches the forces).
3. Run. When finished, find <code>.castep in the results folder
   (Project Explorer > results folder > right click > Show in Explorer; under "Files").
4. Collect all .castep files in one folder and choose them with "Load CASTEP outputs" in the program.
   The file name must start with the structure code (e.g. s000123.castep); rename if needed.
Menu names may differ slightly between Materials Studio versions.
"""


def write_batch_files(round_castep_dir, seeds, profile: DFTProfile) -> None:
    root = Path(round_castep_dir)
    root.mkdir(parents=True, exist_ok=True)
    (root / "ADIMLAR.txt").write_text(STEPS_TR.format(cmd=profile.castep_command), encoding="utf-8")
    (root / "STEPS.txt").write_text(STEPS_EN.format(cmd=profile.castep_command), encoding="utf-8")
    sub = dict(xc=profile.xc_functional, cut=profile.cut_off_energy_ev, kpt=profile.kpoints_mp_spacing,
               spin="yes" if profile.spin_polarised else "no")
    (root / "MATERIALS_STUDIO_ADIMLAR.txt").write_text(MS_TR.format(**sub), encoding="utf-8")
    (root / "MATERIALS_STUDIO_STEPS.txt").write_text(MS_EN.format(**sub), encoding="utf-8")
    bat = ["@echo off", f"set CASTEP_CMD={profile.castep_command}", "set HERE=%~dp0"]
    sh = ["#!/bin/sh", f'CASTEP_CMD="${{CASTEP_CMD:-{profile.castep_command}}}"', 'HERE="$(cd "$(dirname "$0")" && pwd)"']
    for s in seeds:
        bat += [f'cd /d "%HERE%{s}"', f"%CASTEP_CMD% {s}"]
        sh += [f'cd "$HERE/{s}" && $CASTEP_CMD {s}']
    (root / "run_all.bat").write_bytes(("\r\n".join(bat) + "\r\n").encode("utf-8"))
    (root / "run_all.sh").write_bytes(("\n".join(sh) + "\n").encode("utf-8"))


@dataclass
class ParseResult:
    ok: bool
    seed: str
    reasons: list = field(default_factory=list)     # why the file was rejected
    warnings: list = field(default_factory=list)
    atoms: Atoms | None = None                      # original order, results attached
    energy: float | None = None
    forces: np.ndarray | None = None
    stress: np.ndarray | None = None                # 3x3, eV/A^3 (ASE convention)
    energy_kind: str = "free_energy"
    castep_info: dict = field(default_factory=dict)


def scan_text(text: str) -> dict:
    """Plain-text checks that do not depend on ASE."""
    low = text.lower()
    info = {
        "normal_end": "finalisation time" in low,
        "has_final_energy": "final energy" in low or "final free energy" in low,
        "has_forces": bool(re.search(r"\*+\s*(symmetrised |unconstrained |constrained )?forces\s*\*+", low)),
        "negative_flags": [n for n in _NEGATIVE if n in low],
        "task_single_point": True,
        "version": None,
    }
    m = re.search(r"CASTEP version\s*[:=]?\s*([0-9][0-9.]*)", text, re.I) or re.search(r"version\s+([0-9]+\.[0-9]+(?:\.[0-9]+)?)", text, re.I)
    if m:
        info["version"] = m.group(1)
    c = re.search(r"plane wave basis set cut-off\s*:\s*([0-9.]+)\s*eV", text, re.I)
    if c:
        info["cut_off_ev"] = float(c.group(1))
    g = re.search(r"MP grid size for SCF calculation is\s+(\d+)\s+(\d+)\s+(\d+)", text, re.I)
    if g:
        info["mp_grid"] = [int(g.group(1)), int(g.group(2)), int(g.group(3))]
    x = re.search(r"using functional\s*:\s*(.+)", text, re.I)
    if x:
        info["functional_text"] = x.group(1).strip()
    t = re.search(r"type of calculation\s*:\s*(.+)", text, re.I)
    if t:
        info["task"] = t.group(1).strip()
        info["task_single_point"] = "single point" in t.group(1).lower()
    return info


def _cell_abc(cell) -> list:
    """a, b, c (A) and alpha, beta, gamma (deg) of a 3x3 cell."""
    v = np.asarray(cell, float)
    L = np.linalg.norm(v, axis=1)
    ang = []
    for i, j in ((1, 2), (0, 2), (0, 1)):
        c = float(np.dot(v[i], v[j]) / (L[i] * L[j]))
        ang.append(float(np.degrees(np.arccos(max(-1.0, min(1.0, c))))))
    return [*L.tolist(), *ang]


def _cell_mismatch_message(parsed_cell, expected_cell, atol: float = 2e-3) -> str:
    """Say WHICH cell parameters differ, by how much, and what that usually means."""
    p, e = _cell_abc(parsed_cell), _cell_abc(expected_cell)
    names = ("a", "b", "c", "alpha", "beta", "gamma")
    units = ("A", "A", "A", "deg", "deg", "deg")
    rows = [f"{n}: file {x:.4f} / expected {y:.4f} {u} (diff {x - y:+.4f})" for n, x, y, u in zip(names, p, e, units)]
    diffs = [abs(x - y) for x, y in zip(p, e)]
    big = max(diffs[:3]) > 0.05 or max(diffs[3:]) > 0.5
    hint = ("The difference is large: this is probably the .castep of another structure or another round, "
            "or the cell was changed (symmetrisation, supercell, cell optimisation) in Materials Studio."
            if big else
            "The difference is small: likely rounding or a slightly re-built cell; check that the cell was not symmetrised or optimised.")
    return ("unit cell in .castep differs from the one that was written (metric tensor tolerance "
            f"{atol:g}). " + "; ".join(rows) + ". " + hint)


def _match_order(parsed: Atoms, original: Atoms, tol_ang: float = 0.01):
    """Match the atoms of a .castep file to the written structure.

    Returns (idx, why, R): parsed atom k is original atom idx[k]; ``R`` is the rotation (3x3) with
    ``parsed_cell = original_cell @ R``. A CIF carries only lengths and angles, so Materials Studio
    writes the cell in its standard orientation: vectors in the file (forces, stress) are rotated
    against the original and are rotated back by the caller. idx is None when matching is impossible.
    """
    from scipy.optimize import linear_sum_assignment

    if len(parsed) != len(original):
        return None, f"atom count differs ({len(parsed)} in .castep, {len(original)} expected)", None
    cp, co = np.asarray(parsed.cell.array, float), np.asarray(original.cell.array, float)
    if not np.allclose(cp @ cp.T, co @ co.T, atol=2e-3):          # metric tensor: independent of orientation
        return None, _cell_mismatch_message(cp, co), None
    R = np.linalg.solve(co, cp)
    if not np.allclose(R @ R.T, np.eye(3), atol=2e-3) or np.linalg.det(R) < 0:
        return None, "the cell in the .castep file is a mirrored or distorted version of the written cell", None
    idx = np.full(len(parsed), -1, dtype=int)
    sp, so = np.array(parsed.get_chemical_symbols()), np.array(original.get_chemical_symbols())
    fp, fo = parsed.get_scaled_positions(wrap=False), original.get_scaled_positions(wrap=False)
    cell = original.cell.array
    worst = 0.0
    for s in sorted(set(so)):
        a, b = np.where(sp == s)[0], np.where(so == s)[0]
        if len(a) != len(b):
            return None, f"number of {s} atoms differs", None
        diff = fp[a][:, None, :] - fo[b][None, :, :]
        diff -= np.round(diff)
        cart = diff @ cell
        dist = np.linalg.norm(cart, axis=2)
        r, c = linear_sum_assignment(dist)
        worst = max(worst, float(dist[r, c].max()))
        idx[a[r]] = b[c]
    if worst > tol_ang:
        return None, f"atoms could not be matched to the written positions (largest gap {worst:.3f} A)", None
    return idx, "", R


_F = r"([-+]?\d+\.\d+(?:[eEdD][-+]?\d+)?)"
_GPA_TO_EV_A3 = 1.0 / 160.21766208


def read_castep_text(text: str):
    """Own reader for the .castep layout (Materials Studio 2017 and the open CASTEP releases).

    Returns (atoms, results). Atoms are in the file's order (grouped by species). ``results`` holds
    energy / free_energy (eV), forces (eV/A), stress (3x3, eV/A^3, only when the file has it).
    Raises ValueError with a readable message when a needed part is missing.
    """
    lines = text.splitlines()
    cell = None
    for k, ln in enumerate(lines):
        if "Real Lattice" in ln:
            rows = []
            for row in lines[k + 1:k + 4]:
                nums = re.findall(_F, row)
                if len(nums) < 3:
                    break
                rows.append([float(x) for x in nums[:3]])
            if len(rows) == 3:
                cell = np.array(rows)
            break
    if cell is None:
        raise ValueError("unit cell ('Real Lattice') not found")
    sym, frac = [], []
    pat = re.compile(r"^\s*x\s+([A-Z][a-z]?)\s+(\d+)\s+" + _F + r"\s+" + _F + r"\s+" + _F + r"\s+x")
    started = False
    for ln in lines:
        m = pat.match(ln)
        if m:
            started = True
            sym.append(m.group(1))
            frac.append([float(m.group(3)), float(m.group(4)), float(m.group(5))])
        elif started:
            break
    if not sym:
        raise ValueError("atom positions (fractional coordinates table) not found")
    atoms = Atoms(sym, scaled_positions=np.array(frac), cell=cell, pbc=True)
    res = {}
    for key, rx in (("energy", r"^\s*Final energy, E\s*=\s*" + _F), ("free_energy", r"^\s*Final free energy \(E-TS\)\s*=\s*" + _F)):
        found = [float(m.group(1).replace("D", "E").replace("d", "e")) for m in (re.match(rx, ln) for ln in lines) if m]
        if found:
            res[key] = found[-1]
    fpat = re.compile(r"^\s*\*\s*([A-Z][a-z]?)\s+(\d+)\s+" + _F + r"\s+" + _F + r"\s+" + _F + r"\s*\*")
    blocks, k = [], 0
    while k < len(lines):
        if re.search(r"\*+\s*(Symmetrised |Unconstrained |Constrained )?Forces\s*\*+", lines[k], re.I):
            blk, j = [], k + 1
            while j < len(lines) and not re.fullmatch(r"\s*\*+\s*", lines[j]):
                m = fpat.match(lines[j])
                if m:
                    blk.append((m.group(1), int(m.group(2)), [float(m.group(3)), float(m.group(4)), float(m.group(5))]))
                j += 1
            if blk:
                blocks.append(blk)
            k = j
        k += 1
    if blocks:
        blk = blocks[-1]
        if [b[0] for b in blk] != sym:
            raise ValueError("forces are listed for different atoms than the cell contents")
        res["forces"] = np.array([b[2] for b in blk])
    spat = re.compile(r"^\s*\*\s*([xyz])\s+" + _F + r"\s+" + _F + r"\s+" + _F + r"\s*\*")
    for k, ln in enumerate(lines):
        if re.search(r"\*+\s*Stress Tensor\s*\*+", ln, re.I):
            rows = []
            for row in lines[k + 1:k + 14]:
                m = spat.match(row)
                if m:
                    rows.append([float(m.group(2)), float(m.group(3)), float(m.group(4))])
            if len(rows) == 3:
                res["stress"] = np.array(rows) * _GPA_TO_EV_A3
    return atoms, res


def parse_castep(path, original: Atoms | None = None, energy_kind: str = "free_energy") -> ParseResult:
    path = Path(path)
    seed = path.stem
    res = ParseResult(ok=False, seed=seed, energy_kind=energy_kind)
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        res.reasons.append(f"file cannot be read: {exc}")
        return res
    info = scan_text(text)
    res.castep_info = {k: v for k, v in info.items() if k != "negative_flags"}
    if not info["normal_end"]:
        res.reasons.append("calculation did not finish normally (no 'Finalisation time' line)")
    if info["negative_flags"]:
        res.reasons.append("SCF did not converge: " + "; ".join(info["negative_flags"]))
    if not info["task_single_point"]:
        res.reasons.append(f"not a single point calculation ({info.get('task')}); use TASK : SinglePoint")
    if res.reasons:
        return res
    try:
        parsed, results = read_castep_text(text)
    except ValueError as exc:
        res.reasons.append(f"the .castep file could not be read: {exc}")
        return res
    if "forces" not in results:
        res.reasons.append("no forces found in the .castep file (tick 'Calculate forces' / use a single point energy task)")
    if energy_kind not in results and "energy" not in results:
        res.reasons.append("no final energy found in the .castep file")
    if res.reasons:
        return res
    energy = float(results.get(energy_kind, results.get("energy")))
    forces = np.asarray(results["forces"], dtype=float)
    stress = results.get("stress")
    if stress is None:
        res.warnings.append("no stress tensor in the file (stress calculation was off): this structure has no stress label")
    if original is not None:
        idx, why, R = _match_order(parsed, original)
        if idx is None:
            res.reasons.append(why)
            return res
        f_orig = np.zeros_like(forces)
        f_orig[idx] = forces
        forces = f_orig @ R.T                       # back into the frame of the written structure
        if stress is not None:
            stress = R @ stress @ R.T
        out = original.copy()
    else:
        out = parsed.copy()
    if not np.isfinite(forces).all() or not np.isfinite(energy):
        res.reasons.append("energy or forces are not finite numbers")
        return res
    res.ok, res.atoms, res.energy, res.forces, res.stress = True, out, energy, forces, stress
    return res
