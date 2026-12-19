"""VASP input writing and output reading (plan item 6), next to castep_io.

Reading uses ASE's readers (vasprun.xml or OUTCAR, last ionic step) and adds the checks a label needs:
the run ended normally, the electronic loop converged, the cell and atoms are the ones that were written
(same matching as for CASTEP, ``castep_io._match_order``), and the DFT settings agree with the profile
(ENCUT, GGA / METAGGA, ISPIN, PREC, k-point grid). POTCAR titles (TITEL lines) are recorded, never the POTCAR itself.

Energy kinds, as for CASTEP: ``free_energy`` (TOTEN, the default, consistent with the forces) or ``energy``
(energy(sigma->0)).

Writing: POSCAR (elements grouped, as VASP needs; the importer matches atoms back by position), INCAR, KPOINTS,
order.json and the CIF. POTCAR files are licensed by the VASP group and are never written or packed: the needed
POTCAR names are listed in POTCAR_NEEDED.txt.
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from ase import Atoms
from ase.io import read as ase_read, write as ase_write

from active_learning.castep_io import ParseResult, _match_order
from active_learning.fileio import atomic_write
from active_learning.profile import DFTProfile

GGA_TAGS = {"PBE": ("GGA", "PE"), "PBESOL": ("GGA", "PS"), "PW91": ("GGA", "91"), "RPBE": ("GGA", "RP"), "AM05": ("GGA", "AM"),
            "SCAN": ("METAGGA", "SCAN"), "R2SCAN": ("METAGGA", "R2SCAN"), "LDA": (None, None)}


def is_vasp_output(path) -> bool:
    n = Path(path).name.upper()
    return n.startswith("OUTCAR") or (n.endswith(".XML") and "VASPRUN" in n)


def kpoint_grid(atoms: Atoms, spacing: float) -> list[int]:
    """Monkhorst-Pack divisions for a spacing in 1/A (CASTEP definition, without 2*pi), as the CASTEP inputs use."""
    recip = np.linalg.inv(atoms.cell.array).T
    return [max(1, int(np.ceil(np.linalg.norm(b) / float(spacing) - 1e-9))) for b in recip]


# ------------------------------------------------------------------------------------------------ writing
def write_incar(profile: DFTProfile, atoms: Atoms) -> str:
    xc = profile.xc_functional.strip().upper().replace("-", "")
    tag, val = GGA_TAGS.get(xc, ("GGA", profile.xc_functional.strip()))
    lines = ["SYSTEM = MLIP Active Learning Studio single point", "ISTART = 0", "ICHARG = 2",
             f"ENCUT = {profile.cut_off_energy_ev:g}", "PREC = Accurate", "LREAL = .FALSE.",
             f"EDIFF = {profile.elec_energy_tol_ev * len(atoms):.2E}", f"NELM = {int(profile.max_scf_cycles)}",
             "IBRION = -1", "NSW = 0", "ISIF = 2" if profile.calculate_stress else "ISIF = 0",
             "ISMEAR = 0", "SIGMA = 0.05", "LWAVE = .FALSE.", "LCHARG = .FALSE."]
    if tag:
        lines.append(f"{tag} = {val}")
    if profile.spin_polarised:
        lines.append("ISPIN = 2")
        mom = [float(profile.initial_spin.get(s, 0.6)) for s in atoms.get_chemical_symbols()]
        lines.append("MAGMOM = " + " ".join(f"{m:g}" for m in _grouped(atoms, mom)))
    else:
        lines.append("ISPIN = 1")
    for k, v in (profile.extra_param or {}).items():
        lines.append(f"{k} = {v}")
    return "\n".join(lines) + "\n"


def _grouped(atoms: Atoms, values):
    """``values`` (one per atom) in the order POSCAR uses (atoms sorted by element, stable)."""
    order = np.argsort(np.array(atoms.get_chemical_symbols()), kind="stable")
    return [values[i] for i in order]


def write_kpoints(profile: DFTProfile, atoms: Atoms) -> str:
    g = kpoint_grid(atoms, profile.kpoints_mp_spacing)
    return f"spacing {profile.kpoints_mp_spacing:g} 1/A (CASTEP definition)\n0\nMonkhorst-Pack\n{g[0]} {g[1]} {g[2]}\n0 0 0\n"


def potcar_species(atoms: Atoms) -> list[str]:
    seen = []
    for s in np.array(atoms.get_chemical_symbols())[np.argsort(np.array(atoms.get_chemical_symbols()), kind="stable")]:
        if s not in seen:
            seen.append(str(s))
    return seen


def write_job(atoms: Atoms, folder, seed: str, profile: DFTProfile) -> Path:
    """POSCAR, INCAR, KPOINTS, POTCAR_NEEDED.txt, <seed>.cif and order.json into ``folder``."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    ase_write(str(folder / "POSCAR"), atoms, format="vasp", direct=True, sort=True)
    (folder / "INCAR").write_text(write_incar(profile, atoms), encoding="utf-8")
    (folder / "KPOINTS").write_text(write_kpoints(profile, atoms), encoding="utf-8")
    sp = potcar_species(atoms)
    names = [str((profile.species_pot or {}).get(s, s)) for s in sp]
    (folder / "POTCAR_NEEDED.txt").write_text(
        "POTCAR order / POTCAR sırası: " + " ".join(names) + "\n"
        "Example (Linux): cat $POTCAR_DIR/" + "/POTCAR $POTCAR_DIR/".join(names) + "/POTCAR > POTCAR\n", encoding="utf-8")
    ase_write(str(folder / f"{seed}.cif"), atoms, format="cif")
    order = {"seed": seed, "code": "vasp", "symbols": atoms.get_chemical_symbols(),
             "cell": [list(map(float, v)) for v in atoms.cell],
             "scaled_positions": [list(map(float, p)) for p in atoms.get_scaled_positions(wrap=False)]}
    atomic_write(folder / "order.json", json.dumps(order, indent=1))
    return folder


STEPS_TR = """MLIP Active Learning Studio - VASP adımları
1. Her alt klasör bir yapıdır: POSCAR, INCAR, KPOINTS (ve CIF) içerir.
2. POTCAR lisans gereği pakete konmaz. Her klasördeki POTCAR_NEEDED.txt dosyasındaki sırayla POTCAR'ı kendiniz oluşturun.
3. VASP'ı her klasörde çalıştırın ({cmd}; toplu çalıştırma için run_all.sh ya da HPC paketi).
4. Her klasörde vasprun.xml (ya da OUTCAR) oluşmalı. Klasör adlarını değiştirmeyin.
5. Programa dönün, DFT sekmesinde "VASP çıktılarını yükle…" ile vasprun.xml / OUTCAR dosyalarını seçin.
6. Elektronik döngüsü yakınsamayan ya da yarım kalan hesaplar etiket olarak alınmaz; nedeniyle listelenir.
"""
STEPS_EN = """MLIP Active Learning Studio - VASP steps
1. Every sub-folder is one structure: it holds POSCAR, INCAR, KPOINTS (and a CIF).
2. POTCAR is licensed and never packed. Build POTCAR yourself in the order given in each folder's POTCAR_NEEDED.txt.
3. Run VASP in every folder ({cmd}; run_all.sh or the HPC package for batches).
4. Every folder should end up with vasprun.xml (or OUTCAR). Do not rename the folders.
5. Go back to the program and choose the vasprun.xml / OUTCAR files with "Load VASP outputs…" on the DFT tab.
6. Runs whose electronic loop did not converge or that stopped early are not accepted; the reason is listed.
"""


def write_batch_files(root, seeds, profile: DFTProfile) -> None:
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    (root / "ADIMLAR.txt").write_text(STEPS_TR.format(cmd=profile.vasp_command), encoding="utf-8")
    (root / "STEPS.txt").write_text(STEPS_EN.format(cmd=profile.vasp_command), encoding="utf-8")
    sh = ["#!/bin/sh", f'VASP_CMD="${{VASP_CMD:-{profile.vasp_command}}}"', 'HERE="$(cd "$(dirname "$0")" && pwd)"']
    sh += [f'cd "$HERE/{s}" && [ -f POTCAR ] && $VASP_CMD > vasp.out' for s in seeds]
    (root / "run_all.sh").write_bytes(("\n".join(sh) + "\n").encode("utf-8"))


# ------------------------------------------------------------------------------------------------ reading
def _num(x):
    try:
        return float(str(x).split()[0])
    except (ValueError, IndexError):
        return None


def scan_vasprun(path) -> dict:
    info = {"code": "vasp", "file": "vasprun.xml", "finished": False}
    try:
        root = ET.parse(str(path)).getroot()
    except ET.ParseError:
        return info                       # a vasprun.xml that stops in the middle is not valid XML: the run did not finish
    info["finished"] = True
    params = {}
    for el in list(root.iter("i")):
        name = el.get("name")
        if name in ("ENCUT", "GGA", "METAGGA", "ISPIN", "PREC", "NELM", "NSW", "LREAL", "ISMEAR", "SIGMA") and name not in params:
            params[name] = (el.text or "").strip()
    par = root.find("parameters")         # the full parameter list wins over the INCAR echo
    if par is not None:
        for el in par.iter("i"):
            if el.get("name") in params:
                params[el.get("name")] = (el.text or "").strip()
    info["params"] = params
    div = root.find("kpoints/generation/v[@name='divisions']")
    if div is not None and div.text:
        info["kpoint_grid"] = [int(float(x)) for x in div.text.split()]
    titles = []
    for rc in root.findall("atominfo/array[@name='atomtypes']/set/rc"):
        cs = rc.findall("c")
        if len(cs) >= 5:
            titles.append((cs[4].text or "").strip())
    info["potcar_titles"] = titles
    calcs = root.findall("calculation")
    info["n_ionic"] = len(calcs)
    if calcs:
        n_sc = len(calcs[-1].findall("scstep"))
        nelm = _num(params.get("NELM")) or 60
        info["scf_steps_last"] = n_sc
        info["converged"] = n_sc < nelm
    else:
        info["converged"] = False
    return info


def scan_outcar(path) -> dict:
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    info = {"code": "vasp", "file": "OUTCAR", "finished": "General timing and accounting" in text}
    params = {}
    for name, pat in (("ENCUT", r"ENCUT\s*=\s*([-\d.]+)"), ("GGA", r"\bGGA\s*=\s*(\S+)"), ("METAGGA", r"METAGGA\s*=\s*(\S+)"),
                      ("ISPIN", r"ISPIN\s*=\s*(\d+)"), ("PREC", r"PREC\s*=\s*(\S+)"), ("NELM", r"NELM\s*=\s*(\d+)"),
                      ("NSW", r"NSW\s*=\s*(\d+)")):
        m = re.search(pat, text)
        if m:
            params[name] = m.group(1).rstrip(";,")
    info["params"] = params
    info["potcar_titles"] = list(dict.fromkeys(m.group(1).strip() for m in re.finditer(r"TITEL\s*=\s*(.+)", text)))
    loops = re.findall(r"aborting loop (because EDIFF is reached|EDIFF was not reached \(unconverged\))", text)
    info["n_ionic"] = len(loops)
    info["converged"] = bool(loops) and loops[-1].startswith("because")
    return info


def scan(path) -> dict:
    n = Path(path).name.upper()
    return scan_outcar(path) if n.startswith("OUTCAR") else scan_vasprun(path)


_XC_FROM_TAGS = {("GGA", "PE"): "PBE", ("GGA", "PS"): "PBESOL", ("GGA", "91"): "PW91", ("GGA", "RP"): "RPBE", ("GGA", "AM"): "AM05"}


def functional_of(params: dict) -> str:
    mg = str(params.get("METAGGA", "")).strip().upper()
    if mg and mg not in ("--", "NONE", "F", ".FALSE."):
        return mg
    g = str(params.get("GGA", "")).strip().upper()
    return _XC_FROM_TAGS.get(("GGA", g), g or "?")


def profile_mismatch(info: dict, profile: dict | None, atoms: Atoms | None = None) -> list[str]:
    """Warnings when the VASP run used other settings than the DFT profile (labels would be mixed)."""
    out = []
    if not profile:
        return out
    p = info.get("params") or {}
    enc = _num(p.get("ENCUT"))
    if enc is not None and abs(enc - float(profile.get("cut_off_energy_ev", enc))) > 1.0:
        out.append(f"ENCUT in the file is {enc:g} eV, the profile says {float(profile['cut_off_energy_ev']):g} eV")
    want = str(profile.get("xc_functional", "")).upper().replace("-", "")
    got = functional_of(p)
    if want and got != "?" and got != want:
        out.append(f"functional in the file ({got}) differs from the profile's {want}")
    isp = _num(p.get("ISPIN"))
    if isp is not None and (int(isp) == 2) != bool(profile.get("spin_polarised")):
        out.append(f"ISPIN in the file is {int(isp)}, the profile is {'spin-polarised' if profile.get('spin_polarised') else 'not spin-polarised'}")
    if info.get("kpoint_grid") and atoms is not None and profile.get("kpoints_mp_spacing"):
        want_g = kpoint_grid(atoms, float(profile["kpoints_mp_spacing"]))
        if list(info["kpoint_grid"]) != want_g:
            out.append(f"k-point grid in the file is {'x'.join(map(str, info['kpoint_grid']))}, the profile spacing gives {'x'.join(map(str, want_g))}")
    return out


def parse_vasp(path, original: Atoms | None = None, energy_kind: str = "free_energy", seed: str = "") -> ParseResult:
    """Read a single-point VASP result (vasprun.xml or OUTCAR) as a label for ``original``."""
    path = Path(path)
    res = ParseResult(ok=False, seed=seed or path.parent.name, energy_kind=energy_kind)
    try:
        info = scan(path)
    except OSError as exc:
        res.reasons.append(f"file cannot be read: {exc}")
        return res
    res.castep_info = info
    if not info.get("finished"):
        res.reasons.append("calculation did not finish normally (vasprun.xml incomplete / no timing block in OUTCAR)")
        return res
    if not info.get("converged"):
        res.reasons.append("electronic loop did not converge (NELM reached) in the last ionic step")
        return res
    if (info.get("n_ionic") or 0) > 1:
        res.warnings.append(f"{info['n_ionic']} ionic steps in the file: the last one is used; a label should come from a single point (NSW = 0)")
    fmt = "vasp-out" if path.name.upper().startswith("OUTCAR") else "vasp-xml"
    try:
        parsed = ase_read(str(path), index=-1, format=fmt)
    except Exception as exc:
        res.reasons.append(f"the VASP file could not be read: {exc}")
        return res
    results = getattr(parsed.calc, "results", {}) or {}
    if "forces" not in results:
        res.reasons.append("no forces found in the file")
        return res
    key = "free_energy" if energy_kind == "free_energy" else "energy"
    energy = results.get(key, results.get("energy"))
    if energy is None:
        res.reasons.append("no final energy found in the file")
        return res
    forces = np.asarray(results["forces"], dtype=float)
    stress = results.get("stress")
    if stress is not None:
        s = np.asarray(stress, float)
        stress = s if s.shape == (3, 3) else np.array([[s[0], s[5], s[4]], [s[5], s[1], s[3]], [s[4], s[3], s[2]]])
    else:
        res.warnings.append("no stress tensor in the file (ISIF = 0): this structure has no stress label")
    if original is not None:
        idx, why, R = _match_order(parsed, original)
        if idx is None:
            res.reasons.append(why.replace(".castep", "VASP file"))
            return res
        f_orig = np.zeros_like(forces)
        f_orig[idx] = forces
        forces = f_orig @ R.T
        if stress is not None:
            stress = R @ stress @ R.T
        out = original.copy()
    else:
        out = parsed.copy()
        out.calc = None
    if not np.isfinite(forces).all() or not np.isfinite(float(energy)):
        res.reasons.append("energy or forces are not finite numbers")
        return res
    res.ok, res.atoms, res.energy, res.forces, res.stress = True, out, float(energy), forces, stress
    return res
