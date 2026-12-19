"""Quantum ESPRESSO (pw.x) input writing and output reading (plan stage 7), next to castep_io, vasp_io and dmol_io.

Quantum ESPRESSO is free and open source, so a researcher can run it on a university cluster without a licence check, and
its pseudopotentials can travel with the inputs. The program does not run pw.x itself (as for VASP and DMol3): it writes
the inputs, packs them for a cluster and reads the outputs back. pw.x is awkward to install on Windows; there the HPC
package is the way.

Writing (``write_job``): ``<seed>.pwi`` (an scf run with forces and stress, written by ASE's espresso writer), the CIF,
order.json and the list of pseudopotentials with their SHA-256. Cut-offs are given in Ry (``ecutwfc``, ``ecutrho``); the
k-point grid comes from the same spacing as the CASTEP and VASP inputs. ``pseudo_dir`` is not written into the input:
pw.x takes the folder from ``ESPRESSO_PSEUDO`` (run_all.sh and the Slurm script set it), so the same input runs on any
machine. The recommended pseudopotentials are the SSSP library (Prandini et al. 2018); the set's name and the files'
checksums are recorded so the paper can say which were used.

Reading (``parse_qe``): ASE's espresso-out reader plus the checks a label needs: the run ended ("JOB DONE"), SCF converged,
forces are present, the cell and atoms are the ones that were written (``castep_io._match_order``), and the settings agree
with the profile (ecutwfc, ecutrho, exchange-correlation, spin). A relax / md output gives its first step (the structure
the program wrote), with a warning. Energy: the "!" total energy (with smearing the free energy F, consistent with the
forces).
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path

import numpy as np
from ase import Atoms
from ase.io import write as ase_write
from ase.units import create_units

from active_learning.castep_io import ParseResult, _match_order
from active_learning.fileio import atomic_write
from active_learning.profile import DFTProfile
from active_learning.vasp_io import kpoint_grid

RY_EV = 13.605693122994          # CODATA 2018, as ASE
DEFAULT_SET = "SSSP 1.3 efficiency (PBE)"
QE_TESTED = "Quantum ESPRESSO 6.7 (Ubuntu package) with SSSP 1.3 efficiency pseudopotentials"
# functional names in the profile -> input_dft; PBE is what the SSSP files carry, so it is not written (pw.x reads it from them)
INPUT_DFT = {"PBE": None, "PBESOL": "pbesol", "LDA": "pz", "PW91": "pw91", "RPBE": "rpbe", "BLYP": "blyp", "SCAN": "scan"}


def is_qe_output(path) -> bool:
    p = Path(path)
    if p.suffix.lower() in (".pwo",):
        return True
    if p.suffix.lower() in (".castep", ".outmol", ".grad", ".xml", ".cif", ".pwi", ".in") or p.name.upper().startswith("OUTCAR"):
        return False
    try:
        with open(p, "r", encoding="utf-8", errors="replace") as fh:
            head = fh.read(4000)
    except OSError:
        return False
    return "Program PWSCF" in head


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ------------------------------------------------------------------------------------------------ pseudopotentials
def find_pseudos(symbols, pseudo_dir: str = "", chosen: dict | None = None) -> tuple[dict, list]:
    """Element -> UPF file name. ``chosen`` (from the profile) wins; otherwise the file in ``pseudo_dir`` whose name starts
    with the element followed by '.', '_' or '-' (Ti.pbe..., ti_pbe_v1.4...). Returns (map, problems)."""
    chosen = dict(chosen or {})
    out, problems = {}, []
    files = []
    d = Path(pseudo_dir).expanduser() if pseudo_dir else None
    if d and d.is_dir():
        files = sorted(p.name for p in d.iterdir() if p.is_file() and p.suffix.lower() == ".upf")
    for el in dict.fromkeys(symbols):
        if el in chosen and chosen[el]:
            out[el] = str(chosen[el])
            if d and d.is_dir() and not (d / out[el]).is_file():
                problems.append(f"{el}: {out[el]} is not in the pseudopotential folder {d}")
            continue
        hits = [f for f in files if re.match(rf"{re.escape(el)}[._\-]", f, re.IGNORECASE)]
        if len(hits) == 1:
            out[el] = hits[0]
        elif len(hits) > 1:
            problems.append(f"{el}: several pseudopotential files fit ({', '.join(hits)}); choose one in the profile (qe_pseudos)")
        elif d and d.is_dir():
            problems.append(f"{el}: no pseudopotential file in {d}")
        else:
            problems.append(f"{el}: no pseudopotential chosen (give the pseudopotential folder or qe_pseudos)")
    return out, problems


def pseudo_record(pseudos: dict, pseudo_dir: str = "", set_name: str = DEFAULT_SET) -> dict:
    """What goes into order.json and the project: the set's name, every file and its SHA-256 when the file is at hand."""
    d = Path(pseudo_dir).expanduser() if pseudo_dir else None
    files = {}
    for el, name in pseudos.items():
        f = d / name if d else None
        files[el] = {"file": name, "sha256": sha256(f) if f is not None and f.is_file() else None}
    return {"set": set_name or "", "files": files}


# ------------------------------------------------------------------------------------------------ writing
def input_data(profile: DFTProfile, atoms: Atoms, seed: str) -> dict:
    nat = len(atoms)
    system = {"ecutwfc": float(profile.qe_ecutwfc_ry), "ecutrho": float(profile.qe_ecutrho_ry),
              "occupations": "smearing", "smearing": profile.qe_smearing or "mv", "degauss": float(profile.qe_degauss_ry)}
    xc = profile.xc_functional.strip().upper().replace("-", "")
    dft = INPUT_DFT.get(xc, profile.xc_functional.strip().lower())
    if dft:
        system["input_dft"] = dft
    if profile.spin_polarised:
        system["nspin"] = 2              # starting_magnetization is added by write_job, in the order of ATOMIC_SPECIES
    control = {"calculation": "scf", "prefix": seed, "outdir": "./tmp", "tprnfor": True,
               "tstress": bool(profile.calculate_stress), "disk_io": "low"}
    electrons = {"conv_thr": float(f"{profile.elec_energy_tol_ev * nat / RY_EV:.2e}"),
                 "electron_maxstep": int(profile.max_scf_cycles), "mixing_beta": 0.4}
    data = {"control": control, "system": system, "electrons": electrons}
    for k, v in (profile.extra_param or {}).items():    # "system.nbnd": 40 style keys go to their namelist
        sec, _, key = str(k).partition(".")
        if key and sec.lower() in ("control", "system", "electrons"):
            data[sec.lower()][key] = v
    return data


def write_job(atoms: Atoms, folder, seed: str, profile: DFTProfile, pseudos: dict, pseudo_set: dict | None = None) -> Path:
    """<seed>.pwi, <seed>.cif and order.json into ``folder``."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    grid = kpoint_grid(atoms, profile.kpoints_mp_spacing)
    a = atoms.copy()
    a.calc = None
    if profile.spin_polarised:
        a.set_initial_magnetic_moments(None)
    missing = [el for el in dict.fromkeys(atoms.get_chemical_symbols()) if el not in pseudos]
    if missing:
        raise ValueError("no pseudopotential for " + ", ".join(missing))
    import io
    buf = io.StringIO()
    ase_write(buf, a, format="espresso-in", input_data=input_data(profile, atoms, seed), pseudopotentials=pseudos,
              kpts=tuple(grid))
    # an scf run needs only CONTROL, SYSTEM and ELECTRONS; newer ASE also writes empty &FCP / &RISM, which older pw.x refuses
    text = re.sub(r"&(IONS|CELL|FCP|RISM)\s*\n/\n", "", buf.getvalue())
    if profile.spin_polarised:          # one starting magnetisation per species, in ATOMIC_SPECIES order (pw.x needs one for LSDA)
        text = re.sub(r"^\s*starting_magnetization\(\d+\)\s*=.*\n", "", text, flags=re.M)   # ASE's own zeros; ours follow
        block = text[text.index("ATOMIC_SPECIES"):].splitlines()[1:]
        species = [ln.split()[0] for ln in block if ln.strip()][:len(set(atoms.get_chemical_symbols()))]
        mags = "".join(f"   starting_magnetization({k}) = {float(profile.initial_spin.get(sp, 0.2)):g}\n" for k, sp in enumerate(species, start=1))
        i = text.index("&SYSTEM")
        j = text.index("\n/", i)
        text = text[:j + 1] + mags + text[j + 1:]
    (folder / f"{seed}.pwi").write_text(text, encoding="utf-8")
    ase_write(str(folder / f"{seed}.cif"), atoms, format="cif")
    order = {"seed": seed, "code": "qe", "symbols": atoms.get_chemical_symbols(),
             "cell": [list(map(float, v)) for v in atoms.cell],
             "scaled_positions": [list(map(float, p)) for p in atoms.get_scaled_positions(wrap=False)],
             "kpoint_grid": grid, "ecutwfc_ry": float(profile.qe_ecutwfc_ry), "ecutrho_ry": float(profile.qe_ecutrho_ry),
             "pseudopotentials": pseudo_set or {"set": profile.qe_pseudo_set, "files": {k: {"file": v} for k, v in pseudos.items()}}}
    atomic_write(folder / "order.json", json.dumps(order, indent=1))
    return folder


STEPS_TR = """MLIP Active Learning Studio - Quantum ESPRESSO adımları
1. Her alt klasör bir yapıdır: <kod>.pwi (pw.x girdisi, scf, kuvvet ve gerilme açık) ve CIF içerir.
2. Psödopotansiyeller: {set}. Gereken dosyalar PSEUDOPOTENTIALS.txt dosyasında (SHA-256 ile). Program pseudo_dir yazmaz;
   pw.x klasörü ESPRESSO_PSEUDO değişkeninden alır. {pseudo_note_tr}
3. pw.x'i her klasörde çalıştırın: {cmd} -in <kod>.pwi > <kod>.pwo (toplu: run_all.sh ya da HPC paketi).
   Windows'ta pw.x kurmak zahmetlidir; Windows'ta HPC paketini kullanın ve hesabı Linux makinede ya da kümede yapın.
4. Her klasörde <kod>.pwo oluşmalı. Klasör ve dosya adlarını, girdi dosyasını değiştirmeyin.
5. Programa dönün, DFT sekmesinde "QE çıktılarını yükle…" ile .pwo dosyalarını seçin.
6. Yarım kalan ya da SCF'si yakınsamayan hesaplar etiket olarak alınmaz; nedeniyle listelenir.
"""
STEPS_EN = """MLIP Active Learning Studio - Quantum ESPRESSO steps
1. Every sub-folder is one structure: it holds <code>.pwi (pw.x input, scf with forces and stress) and a CIF.
2. Pseudopotentials: {set}. The files needed are listed in PSEUDOPOTENTIALS.txt (with SHA-256). The program does not write
   pseudo_dir; pw.x takes the folder from the ESPRESSO_PSEUDO variable. {pseudo_note_en}
3. Run pw.x in every folder: {cmd} -in <code>.pwi > <code>.pwo (batches: run_all.sh or the HPC package).
   pw.x is awkward to install on Windows; on Windows use the HPC package and run on a Linux machine or a cluster.
4. Every folder should end up with <code>.pwo. Do not rename folders or files and do not edit the input.
5. Go back to the program and choose the .pwo files with "Load QE outputs…" on the DFT tab.
6. Runs that stopped early or whose SCF did not converge are not accepted; the reason is listed.
"""


def write_batch_files(root, seeds, profile: DFTProfile, pseudo_set: dict) -> None:
    """Step files, run_all.sh, PSEUDOPOTENTIALS.txt and, when the files are at hand, a pseudo/ folder with them."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    src = Path(profile.qe_pseudo_dir).expanduser() if profile.qe_pseudo_dir else None
    copied = []
    if src and src.is_dir():
        (root / "pseudo").mkdir(exist_ok=True)
        for el, rec in pseudo_set.get("files", {}).items():
            f = src / rec["file"]
            if f.is_file():
                shutil.copy2(f, root / "pseudo" / rec["file"])
                copied.append(rec["file"])
    note_tr = "Dosyalar pseudo/ klasörüne kopyalandı; run_all.sh onu kullanır." if copied else \
        "Dosyaları pseudo/ klasörüne koyun ya da ESPRESSO_PSEUDO'yu kendi klasörünüze ayarlayın."
    note_en = "The files were copied into pseudo/; run_all.sh uses it." if copied else \
        "Put the files into pseudo/ or set ESPRESSO_PSEUDO to your own folder."
    set_name = pseudo_set.get("set") or profile.qe_pseudo_set or "?"
    (root / "ADIMLAR.txt").write_text(STEPS_TR.format(set=set_name, cmd=profile.qe_command, pseudo_note_tr=note_tr), encoding="utf-8")
    (root / "STEPS.txt").write_text(STEPS_EN.format(set=set_name, cmd=profile.qe_command, pseudo_note_en=note_en), encoding="utf-8")
    lines = [f"# Pseudopotential set / psödopotansiyel seti: {set_name}", "# element  file  sha256"]
    lines += [f"{el}  {r['file']}  {r.get('sha256') or '-'}" for el, r in pseudo_set.get("files", {}).items()]
    (root / "PSEUDOPOTENTIALS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    sh = ["#!/bin/sh", f'QE_CMD="${{QE_CMD:-{profile.qe_command}}}"', 'HERE="$(cd "$(dirname "$0")" && pwd)"',
          'export ESPRESSO_PSEUDO="${ESPRESSO_PSEUDO:-$HERE/pseudo}"']
    sh += [f'cd "$HERE/{s}" && $QE_CMD -in {s}.pwi > {s}.pwo' for s in seeds]
    (root / "run_all.sh").write_bytes(("\n".join(sh) + "\n").encode("utf-8"))


# ------------------------------------------------------------------------------------------------ reading
def scan_text(text: str) -> dict:
    """What a label needs to know about a pw.x output, without reading the structures."""
    info = {"code": "qe", "finished": "JOB DONE" in text}
    m = re.search(r"Program PWSCF v\.?\s*([\w.\-]+)", text)
    info["version"] = m.group(1) if m else ""
    info["n_scf_converged"] = len(re.findall(r"convergence has been achieved in", text))
    info["not_converged"] = bool(re.search(r"convergence NOT achieved", text))
    info["n_forces"] = len(re.findall(r"Forces acting on atoms", text))
    info["n_energies"] = len(re.findall(r"^!!?\s+total energy\s+=", text, re.M))
    info["has_stress"] = bool(re.search(r"total\s+stress", text))
    # pw.x does not echo the input; the run type shows in its headers
    if re.search(r"Molecular Dynamics Calculation|Ions are moved with Verlet|NEW-OLD atomic charge density approx. for the potential", text):
        info["calculation"] = "md" if "Molecular Dynamics" in text else ("relax" if info["n_forces"] > 1 else "scf")
    elif re.search(r"BFGS Geometry Optimization|Damped Dynamics Calculation|FIRE|Wentzcovitch Damped Cell", text):
        info["calculation"] = "vc-relax" if re.search(r"new unit-cell volume", text) else "relax"
    else:
        info["calculation"] = "scf" if info["n_forces"] <= 1 else "relax"
    st = {}
    for key, pat in (("ecutwfc", r"kinetic-energy cutoff\s*=\s*([\d.]+)\s*Ry"), ("ecutrho", r"charge density cutoff\s*=\s*([\d.]+)\s*Ry"),
                     ("xc", r"Exchange-correlation\s*=\s*(\S+)"), ("nks", r"number of k points\s*=\s*(\d+)"),
                     ("smearing", r"smearing,\s*width \(Ry\)\s*=\s*([\d.Ee+\-]+)")):
        m = re.search(pat, text)
        if m:
            st[key] = m.group(1)
    if re.search(r"Noncollinear calculation", text):
        st["spin"] = "noncollinear"
    elif re.search(r"Starting magnetic structure|total magnetization\s*=|SPIN UP", text):
        st["spin"] = "lsda"
    else:
        st["spin"] = "none"
    st["pseudopotentials"] = re.findall(r"PseudoPot\.\s*#\s*\d+\s+for\s+(\w+)\s+read from file:\s*\n\s*(\S+)", text)
    info["settings"] = st
    info["errors"] = [" ".join(m) for m in re.findall(r"Error in routine\s+(\S+\s*\([-\d]+\)):\s*\n\s*(.+)", text)]
    return info


XC_OUT = {"PBE": "PBE", "SLA PW PBE PBE": "PBE", "SLA-PW-PBE-PBE": "PBE", "PBESOL": "PBESOL", "SLA-PW-PSX-PSC": "PBESOL",
          "SLA PW PSX PSC": "PBESOL", "PZ": "LDA", "SLA-PZ-NOGX-NOGC": "LDA", "SLA PZ NOGX NOGC": "LDA"}


def functional_of(xc: str) -> str:
    x = str(xc or "").strip().upper()
    return XC_OUT.get(x, x or "?")


def profile_mismatch(info: dict, profile: dict | None) -> list[str]:
    """Warnings when pw.x ran with other settings than the profile (labels would be mixed)."""
    out = []
    if not profile:
        return out
    s = info.get("settings") or {}
    for key, name in (("ecutwfc", "qe_ecutwfc_ry"), ("ecutrho", "qe_ecutrho_ry")):
        if s.get(key) and profile.get(name) is not None and abs(float(s[key]) - float(profile[name])) > 0.01:
            out.append(f"{key} in the file is {float(s[key]):g} Ry, the profile says {float(profile[name]):g} Ry")
    want = str(profile.get("xc_functional", "")).upper().replace("-", "")
    got = functional_of(s.get("xc", ""))
    if want and got != "?" and got != want:
        out.append(f"functional in the file ({got}) differs from the profile's {want}")
    spin = s.get("spin") in ("lsda", "noncollinear")
    if spin != bool(profile.get("spin_polarised")):
        out.append(f"the file is {'spin-polarised' if spin else 'not spin-polarised'}, the profile is "
                   f"{'spin-polarised' if profile.get('spin_polarised') else 'not spin-polarised'}")
    used = dict(s.get("pseudopotentials") or [])
    want_files = {el: (r.get("file") if isinstance(r, dict) else r) for el, r in
                  ((profile.get("qe_pseudo_record") or {}).get("files") or {}).items()}
    for el, f in used.items():
        if el in want_files and Path(f).name != want_files[el]:
            out.append(f"pseudopotential for {el} in the file is {Path(f).name}, the inputs named {want_files[el]}")
    return out


_U = create_units("2006")         # the constants ASE's own espresso reader uses (QE prints Ry and bohr)
_NUM = r"[-+]?\d*\.\d+(?:[EeDd][-+]?\d+)?"


def _element(label: str) -> str:
    """QE species labels are an element symbol, optionally followed by a number, a letter, '_' or '-' (Fe1, Ti_d, o)."""
    from ase.data import chemical_symbols
    lab = re.sub(r"[^A-Za-z].*$", "", label)
    two, one = lab[:2].capitalize(), lab[:1].upper()
    if len(lab) >= 2 and two in chemical_symbols and not (lab[:2].isupper() and one in chemical_symbols):
        return two
    if one in chemical_symbols:
        return one
    raise ValueError(f"species label {label!r} does not start with an element symbol")


def read_first_step(text: str) -> tuple[Atoms, float, np.ndarray, np.ndarray | None]:
    """The structure pw.x started from, with the energy, forces and stress of its first SCF.

    Our own small reader instead of ASE's: ASE also reads band energies and stops on some valid outputs (DFT+U, for
    example). A label needs only the first step: in an scf run it is the run; in a relax or md run it is the structure
    the program wrote. Units: Ry, bohr (CODATA 2006, as ASE) -> eV, Angstrom; stress sign as in ASE (QE's is opposite)."""
    m = re.search(r"lattice parameter \(alat\)\s*=\s*(" + _NUM + r")\s*a\.u\.", text)
    if not m:
        raise ValueError("lattice parameter (alat) not found")
    alat = float(m.group(1)) * _U["Bohr"]
    nat = int(re.search(r"number of atoms/cell\s*=\s*(\d+)", text).group(1))
    axes = re.findall(r"a\((\d)\)\s*=\s*\(\s*(" + _NUM + r")\s+(" + _NUM + r")\s+(" + _NUM + r")\s*\)", text)
    if len(axes) < 3:
        raise ValueError("crystal axes not found")
    cell = np.array([[float(x) for x in ax[1:]] for ax in axes[:3]]) * alat
    i0 = text.find("positions (alat units)")
    if i0 < 0:
        raise ValueError("atom positions (alat units) not found")
    pos_lines = re.findall(r"^\s*\d+\s+([A-Za-z][A-Za-z0-9_\-]*)\s+tau\(\s*\d+\)\s*=\s*\(\s*(" + _NUM + r")\s+(" + _NUM + r")\s+("
                           + _NUM + r")\s*\)", text[i0:], re.M)[:nat]
    if len(pos_lines) != nat:
        raise ValueError(f"{len(pos_lines)} atom positions found, {nat} expected")
    labels = [p[0] for p in pos_lines]
    symbols = [_element(lab) for lab in labels]
    pos = np.array([[float(x) for x in p[1:]] for p in pos_lines]) * alat
    jf = text.find("Forces acting on atoms")
    if jf < 0:
        raise ValueError("no forces")
    # the energy of the first step is the last "!" (or "!!", hybrid functionals) total energy printed before its forces
    es = list(re.finditer(r"^!!?\s+total energy\s*=\s*(" + _NUM + r")\s*Ry", text[:jf], re.M))
    if not es:
        raise ValueError("no '!' total energy before the first forces")
    energy = float(es[-1].group(1)) * _U["Ry"]
    nxt = re.search(r"^!!?\s+total energy", text[jf:], re.M)
    end1 = jf + nxt.start() if nxt else len(text)                 # the first step ends where the next energy starts
    fl = re.findall(r"^\s*atom\s+(\d+)\s+type\s+\d+\s+force\s*=\s*(" + _NUM + r")\s+(" + _NUM + r")\s+(" + _NUM + r")", text[jf:], re.M)[:nat]
    if len(fl) != nat or [int(x[0]) for x in fl] != list(range(1, nat + 1)):
        raise ValueError("the force block does not list every atom once")
    forces = np.array([[float(v) for v in x[1:]] for x in fl]) * _U["Ry"] / _U["Bohr"]
    stress = None
    js = text.find("total   stress")
    if 0 <= js < end1:
        rows = text[js:].splitlines()[1:4]
        vals = np.array([[float(v) for v in r.split()[:3]] for r in rows])
        stress = -vals * _U["Ry"] / _U["Bohr"] ** 3
    atoms = Atoms(symbols=symbols, positions=pos, cell=cell, pbc=True)
    return atoms, energy, forces, stress


def parse_qe(path, original: Atoms | None = None, seed: str = "") -> ParseResult:
    """Read a pw.x output as a label for ``original`` (the structure the program wrote)."""
    path = Path(path)
    res = ParseResult(ok=False, seed=seed or path.parent.name, energy_kind="free_energy")
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        res.reasons.append(f"file cannot be read: {exc}")
        return res
    info = scan_text(text)
    res.castep_info = info
    if "Program PWSCF" not in text:
        res.reasons.append("not a pw.x (PWSCF) output")
        return res
    if info["errors"]:
        res.reasons.append("pw.x stopped with an error: " + " | ".join(info["errors"])[:300])
        return res
    first_bad, first_ok = text.find("convergence NOT achieved"), text.find("convergence has been achieved in")
    if first_ok < 0 or (0 <= first_bad < first_ok):
        res.reasons.append("SCF did not converge (\"convergence NOT achieved\" or no converged SCF in the file)")
        return res
    if info["not_converged"]:
        res.warnings.append("a later SCF of this run did not converge; the first step converged and is used")
    if not info["n_forces"]:
        res.reasons.append("no forces in the file: set tprnfor = .true. (the inputs this program writes do)")
        return res
    if not info["finished"] and info["n_forces"] <= 1:
        res.reasons.append("calculation did not finish normally (no 'JOB DONE' line)")
        return res
    try:
        parsed, energy, forces, stress = read_first_step(text)
    except (ValueError, AttributeError, IndexError) as exc:
        res.reasons.append(f"the pw.x output could not be read: {exc}")
        return res
    if info["n_forces"] > 1 or info["calculation"] != "scf":
        res.warnings.append(f"{info['calculation']} run with {info['n_forces']} steps: the first step (the structure the program wrote) "
                            "is the label; a label should come from an scf run")
    if not info["finished"]:
        res.warnings.append("the run did not reach 'JOB DONE'; the first step is complete and is used")
    if stress is None:
        res.warnings.append("no stress in the file (tstress = .false.): this structure has no stress label")
    if original is not None:
        if len(parsed) != len(original):
            res.reasons.append(f"the file has {len(parsed)} atoms, the structure that was written has {len(original)}")
            return res
        idx, why, R = _match_order(parsed, original)
        if idx is None:
            res.reasons.append(why.replace(".castep", "pw.x output"))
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
