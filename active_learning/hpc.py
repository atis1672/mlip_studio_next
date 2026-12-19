"""HPC package and the waiting round (plan item 7). No tkinter: used by the window and by ``active_learning.cli``.

``make_package`` puts the DFT inputs of the current round (CASTEP .cell/.param, VASP INCAR/POSCAR/KPOINTS but never a
POTCAR, DMol3 .car/.input, Quantum ESPRESSO .pwi with the pseudopotential files) into one zip with a manifest, a SHA-256 list, a Slurm array script and a README. The round is then marked as
waiting for the external run (date and package summary are kept in project.json), so the program can be closed for days.

``import_results`` takes what came back (a zip or a folder, all or part of it): every result file is matched to its job,
the input files that came back with it are compared with the package's checksums (a result from a changed input is
refused), the results are copied into the round folder and imported with the normal checks (normal end, SCF, cell and
atoms, profile). The round stays waiting until every job has a label.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

INPUT_NAMES = {"castep": lambda seed: [f"{seed}.cell", f"{seed}.param"],
               "vasp": lambda seed: ["INCAR", "POSCAR", "KPOINTS"],
               "dmol3": lambda seed: [f"{seed}.car", f"{seed}.input"],
               "qe": lambda seed: [f"{seed}.pwi"]}

SLURM = """#!/bin/bash
# Slurm array job: one DFT run per line of jobs.txt. Edit the #SBATCH lines for your cluster (partition, account,
# nodes, tasks, time); the program does not know them. Submit with:  sbatch --array=1-{n} submit_slurm.sh
#SBATCH --job-name=mlip-al-{tag}
#SBATCH --nodes=1
#SBATCH --ntasks={ntasks}
#SBATCH --time=24:00:00
#SBATCH --output=logs/%x_%A_%a.out
##SBATCH --partition=EDIT_ME
##SBATCH --account=EDIT_ME
set -e
# sbatch runs a copy of this script from its spool folder, so the package folder is the submit folder (run sbatch inside it)
HERE="${{SLURM_SUBMIT_DIR:-$(cd "$(dirname "$0")" && pwd)}}"
JOB="$(sed -n "${{SLURM_ARRAY_TASK_ID}}p" "$HERE/jobs.txt")"
cd "$HERE/jobs/$JOB"
{run}
"""
RUN = {"castep": 'srun ${{CASTEP_CMD:-castep.mpi}} "$JOB"',
       "vasp": '[ -f POTCAR ] || {{ echo "POTCAR missing in $PWD (see POTCAR_NEEDED.txt)"; exit 2; }}\nsrun ${{VASP_CMD:-vasp_std}} > vasp.out',
       "dmol3": '${{DMOL_CMD:-RunDMol3.sh}} "$JOB"',
       "qe": 'export ESPRESSO_PSEUDO="${{ESPRESSO_PSEUDO:-$HERE/pseudo}}"\nsrun ${{QE_CMD:-pw.x}} -in "$JOB.pwi" > "$JOB.pwo"'}

README = """MLIP Active Learning Studio - HPC paketi / HPC package
TR:
  jobs/<kod>/      her yapının DFT girdileri ({code})          jobs.txt      iş listesi (dizi işinin her satırı bir yapı)
  manifest.json    proje, tur, DFT profili, yapı listesi       SHA256SUMS    girdi dosyalarının özetleri (sha256sum -c SHA256SUMS)
  submit_slurm.sh  örnek Slurm dizi betiği: #SBATCH satırlarını kümenize göre düzenleyin, sonra: sbatch --array=1-{n} submit_slurm.sh
{potcar_tr}  Girdi dosyalarını DEĞİŞTİRMEYİN: değişen girdiden gelen sonuç geri alınırken reddedilir.
  Bitince her iş klasörünü (girdiler ve çıktılar birlikte) zip'leyin ya da klasörü kopyalayın; programda "Dış sonuçları içe al".
  Kısmi sonuç da alınır; tur, eksikler gelene kadar bekler. Komut satırı: python -m active_learning.cli import <proje> <zip|klasör>
EN:
  jobs/<code>/     DFT inputs of every structure ({code})       jobs.txt      job list (one structure per array task)
  manifest.json    project, round, DFT profile, structures      SHA256SUMS    checksums of the input files (sha256sum -c SHA256SUMS)
  submit_slurm.sh  example Slurm array script: edit the #SBATCH lines for your cluster, then: sbatch --array=1-{n} submit_slurm.sh
{potcar_en}  Do NOT change the input files: a result from a changed input is refused when it comes back.
  When done, zip the job folders (inputs and outputs together) or copy the folder; in the program use "Import external results".
  Partial results are accepted; the round waits until the rest arrives. Command line: python -m active_learning.cli import <project> <zip|folder>
"""


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class HPCError(RuntimeError):
    pass


def _round_and_code(session):
    rec = session.project.current()
    if not rec or rec.get("stage") not in ("inputs", "labeled") or not rec.get("castep_ids"):
        raise HPCError("Önce DFT girdilerini hazırlayın." if session.lang == "tr" else "Prepare the DFT inputs first.")
    code = rec.get("dft_code") or (rec.get("profile") or {}).get("code") or "castep"
    return rec, code


def make_package(session, out_zip=None) -> dict:
    rec, code = _round_and_code(session)
    src = session.project.round_dir(rec["n"]) / (code if code in ("vasp", "dmol3", "qe") else "castep")
    have = {a.info.get("al_id") for a in __import__("active_learning.labeled", fromlist=["x"]).load_labeled(session.project.labeled_file)}
    ids = [i for i in rec["castep_ids"] if i not in have]
    if not ids:
        raise HPCError("Bu turdaki bütün yapıların etiketi var." if session.lang == "tr" else "Every structure of this round is labelled already.")
    by_id = session.pool_by_id()
    tag = f"r{rec['n']:03d}"
    out_zip = Path(out_zip) if out_zip else session.project.round_dir(rec["n"]) / f"hpc_package_{tag}.zip"
    sums, jobs = {}, []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / f"mlip_al_{tag}"
        for i in ids:
            jd = root / "jobs" / i
            jd.mkdir(parents=True)
            names = INPUT_NAMES[code](i) + (["POTCAR_NEEDED.txt"] if code == "vasp" else [])
            for nm in names + ["order.json", f"{i}.cif"]:
                f = src / i / nm
                if not f.exists():
                    if nm in INPUT_NAMES[code](i):
                        raise HPCError(f"missing input file {f}")
                    continue
                shutil.copy2(f, jd / nm)
                if nm in INPUT_NAMES[code](i):
                    sums[f"jobs/{i}/{nm}"] = sha256(jd / nm)
            jobs.append({"id": i, "n_atoms": len(by_id[i]) if i in by_id else None,
                         "external_only": bool(by_id[i].info.get("al_external_only")) if i in by_id else False})
        if code == "qe":                    # pseudopotentials travel with the inputs (SSSP files are freely redistributable)
            if (src / "pseudo").is_dir():
                shutil.copytree(src / "pseudo", root / "pseudo")
                for p in sorted((root / "pseudo").iterdir()):
                    sums[f"pseudo/{p.name}"] = sha256(p)
            if (src / "PSEUDOPOTENTIALS.txt").exists():
                shutil.copy2(src / "PSEUDOPOTENTIALS.txt", root / "PSEUDOPOTENTIALS.txt")
        (root / "logs").mkdir()
        (root / "jobs.txt").write_text("\n".join(ids) + "\n", encoding="utf-8")
        (root / "SHA256SUMS").write_text("".join(f"{h}  {p}\n" for p, h in sums.items()), encoding="utf-8")
        manifest = {"program": "MLIP Active Learning Studio", "project": session.project.data.get("name", ""), "round": rec["n"],
                    "code": code, "profile": rec.get("profile"), "created": datetime.now().isoformat(timespec="seconds"),
                    "jobs": jobs, "inputs_sha256": sums}
        try:
            from core.version import __version__
            manifest["program_version"] = __version__
        except Exception:
            pass
        (root / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
        ntasks = 32 if code == "castep" else 64
        (root / "submit_slurm.sh").write_bytes(SLURM.format(n=len(ids), tag=tag, ntasks=ntasks, run=RUN[code].format()).encode("utf-8"))
        pot_tr = "  POTCAR pakette YOK (lisans): her iş klasöründe POTCAR_NEEDED.txt sırasıyla POTCAR'ı oluşturun.\n" if code == "vasp" else ""
        pot_en = "  POTCAR is NOT in the package (licence): build POTCAR in each job folder in the order of POTCAR_NEEDED.txt.\n" if code == "vasp" else ""
        if code == "qe":
            has_pp = (root / "pseudo").is_dir()
            pot_tr = ("  pseudo/          psödopotansiyeller (PSEUDOPOTENTIALS.txt: set ve SHA-256); betik ESPRESSO_PSEUDO'yu buraya ayarlar.\n" if has_pp else
                      "  Psödopotansiyeller pakette yok: PSEUDOPOTENTIALS.txt'deki dosyaları pseudo/ klasörüne koyun ya da ESPRESSO_PSEUDO'yu ayarlayın.\n")
            pot_en = ("  pseudo/          pseudopotentials (PSEUDOPOTENTIALS.txt: set and SHA-256); the script points ESPRESSO_PSEUDO here.\n" if has_pp else
                      "  Pseudopotentials are not in the package: put the files listed in PSEUDOPOTENTIALS.txt into pseudo/ or set ESPRESSO_PSEUDO.\n")
        (root / "README.txt").write_text(README.format(code=code.upper(), n=len(ids), potcar_tr=pot_tr, potcar_en=pot_en), encoding="utf-8")
        out_zip.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as z:
            for p in sorted(root.rglob("*")):
                if p.is_file():
                    z.write(p, p.relative_to(root.parent).as_posix())
    rec["external"] = {"sent": datetime.now().isoformat(timespec="seconds"), "zip": str(out_zip), "zip_sha256": sha256(out_zip),
                       "ids": ids, "code": code, "inputs_sha256": sums}
    session.project.save()
    session.write_manifest()
    return {"zip": str(out_zip), "n_jobs": len(ids), "code": code, "sha256": rec["external"]["zip_sha256"]}


def _safe_extract(zpath: Path, dest: Path) -> None:
    with zipfile.ZipFile(zpath) as z:
        for m in z.infolist():
            target = (dest / m.filename).resolve()
            if not str(target).startswith(str(dest.resolve())):
                raise HPCError(f"unsafe path in the zip: {m.filename}")
        z.extractall(dest)


def _find_result(base: Path, i: str, code: str) -> Path | None:
    if code == "castep":
        hits = sorted(base.rglob(f"{i}.castep"))
        return hits[0] if hits else None
    if code == "dmol3":
        hits = sorted(base.rglob(f"{i}.outmol"))
        return hits[0] if hits else None
    if code == "qe":
        hits = sorted(base.rglob(f"{i}.pwo")) or sorted(p for p in base.rglob("*.out") if p.parent.name == i)
        return hits[0] if hits else None
    for name in ("vasprun.xml", "OUTCAR"):
        hits = sorted(p for p in base.rglob(name) if p.parent.name == i)
        if hits:
            return hits[0]
    hits = sorted(p for p in base.rglob("*") if p.is_file() and p.name.startswith(i) and ("vasprun" in p.name.lower() or "OUTCAR" in p.name))
    return hits[0] if hits else None


def import_results(session, source, energy_kind: str = "free_energy") -> dict:
    """Import external results from a zip or a folder. Returns {"imported": [...], "refused": [(id, reason)], "missing": [...],
    "status": external_status, "results": [ParseResult]}."""
    rec, code = _round_and_code(session)
    ext = rec.get("external") or {}
    sums = ext.get("inputs_sha256") or {}
    source = Path(source)
    refused, take, warn = [], [], []
    with tempfile.TemporaryDirectory() as tmp:
        base = source
        if source.is_file() and zipfile.is_zipfile(source):
            base = Path(tmp) / "in"
            base.mkdir()
            _safe_extract(source, base)
        elif not source.is_dir():
            raise HPCError(f"not a zip or a folder: {source}")
        have = {a.info.get("al_id") for a in __import__("active_learning.labeled", fromlist=["x"]).load_labeled(session.project.labeled_file)}
        dest_root = session.project.round_dir(rec["n"]) / "external_results"
        for i in rec.get("castep_ids", []):
            if i in have:
                continue
            f = _find_result(base, i, code)
            if f is None:
                continue
            bad = []
            for nm in INPUT_NAMES[code](i):
                came = f.parent / nm
                want = sums.get(f"jobs/{i}/{nm}")
                if came.exists() and want and sha256(came) != want:
                    bad.append(nm)
            if bad:
                refused.append((i, ("girdi dosyası pakettekinden farklı: " if session.lang == "tr" else "input file differs from the package: ")
                                + ", ".join(bad)))
                continue
            if sums and not any((f.parent / nm).exists() for nm in INPUT_NAMES[code](i)):
                warn.append((i, "girdi dosyaları sonuçla birlikte gelmedi, denetlenemedi" if session.lang == "tr" else
                             "the input files did not come back with the result, so they could not be checked"))
            d = dest_root / i
            d.mkdir(parents=True, exist_ok=True)
            target = d / (f"{i}.castep" if code == "castep" else f.name)
            shutil.copy2(f, target)
            if code == "dmol3" and f.with_suffix(".grad").exists():      # forces may be only in the .grad file
                shutil.copy2(f.with_suffix(".grad"), target.with_suffix(".grad"))
            take.append(target)
        results = session.import_dft(take, energy_kind) if take else []
    for i, why in refused:
        rec.setdefault("import_log", []).append({"id": i, "ok": False, "reasons": [why], "warnings": []})
    session.project.save()
    st = session.external_status()
    return {"imported": [r.seed for r in results if r.ok], "refused": refused + [(r.seed, "; ".join(r.reasons)) for r in results if not r.ok],
            "warnings": warn + [(r.seed, w) for r in results for w in r.warnings], "missing": st["missing"], "status": st, "results": results}
