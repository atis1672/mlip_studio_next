"""One reference structure against the results of several models (plan stage 27).

The reference is usually a DFT result: VASP (POSCAR, CONTCAR, OUTCAR, vasprun.xml) or Quantum ESPRESSO (a pw.x output,
``*.out`` / ``*.pwo``, or its XML, ``data-file-schema.xml`` / ``<prefix>.xml``); any structure file ASE reads also works.
Multi-frame files give their LAST structure, the end of the relaxation.

Every model's structure is compared with ``core.reports.geometry_compare.compare_structures`` (cell, PBC-aware RMSD,
the same bonds in both). When the atom order differs the atoms are paired by position, and the report says so.
The report is one Markdown file, one CSV (one row per model) and one picture (cell-volume error and RMSD per model).
No GUI needed.
"""
from __future__ import annotations

import csv
import json
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from ase import Atoms
from ase.units import Bohr

from core.reports.geometry_compare import GeometryCompareError, compare_structures, error_text
from services.i18n import decimals
from services.i18n.decimals import shown

_NUM = r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eEdD][-+]?\d+)?"


def _f(x: str) -> float:
    return float(x.replace("D", "E").replace("d", "e"))


# --------------------------------------------------------------------------------------------- reading the reference
def is_qe_xml(path) -> bool:
    p = Path(path)
    if p.suffix.lower() != ".xml":
        return False
    try:
        head = p.read_text(encoding="utf-8", errors="replace")[:4000]
    except OSError:
        return False
    return "qes:espresso" in head or ("<espresso" in head and "atomic_structure" in p.read_text(encoding="utf-8", errors="replace"))


def read_qe_xml(path) -> Atoms:
    """The structure in a Quantum ESPRESSO XML file (the output section; the input section when there is no output)."""
    root = ET.parse(str(path)).getroot()

    def strip(tag: str) -> str:
        return tag.split("}", 1)[-1]

    def find(node, name):
        for ch in node.iter():
            if strip(ch.tag) == name:
                return ch
        return None

    sec = None
    for ch in root:
        if strip(ch.tag) == "output":
            sec = ch
    sec = sec if sec is not None else next((ch for ch in root if strip(ch.tag) == "input"), root)
    st = find(sec, "atomic_structure")
    if st is None:
        raise ValueError("no atomic_structure in the XML file")
    cell_node = find(st, "cell")
    cell = np.array([[_f(v) for v in find(cell_node, f"a{k}").text.split()] for k in (1, 2, 3)]) * Bohr
    pos_node = find(st, "atomic_positions")
    crystal = False
    if pos_node is None:
        pos_node = find(st, "crystal_positions")
        crystal = True
    if pos_node is None:
        raise ValueError("no atomic positions in the XML file")
    from active_learning.qe_io import _element
    syms, pos = [], []
    for at in pos_node:
        if strip(at.tag) != "atom":
            continue
        syms.append(_element(at.get("name", "X")))
        pos.append([_f(v) for v in at.text.split()])
    pos = np.array(pos, dtype=float)
    atoms = Atoms(syms, cell=cell, pbc=True)
    if crystal:
        atoms.set_scaled_positions(pos)
    else:
        atoms.set_positions(pos * Bohr)
    return atoms


def read_qe_final(text: str) -> Atoms:
    """The last structure of a pw.x output: the last CELL_PARAMETERS and ATOMIC_POSITIONS blocks of a relax / vc-relax
    run, or the starting structure of an scf run."""
    from active_learning.qe_io import _element, read_first_step
    try:
        start, _e, _f_, _s = read_first_step(text)
    except Exception:
        start = None
    alat_m = re.search(r"lattice parameter \(alat\)\s*=\s*(" + _NUM + r")\s*a\.u\.", text)
    alat = _f(alat_m.group(1)) * Bohr if alat_m else None
    cell = start.cell.array.copy() if start is not None else None
    blocks_c = list(re.finditer(r"^CELL_PARAMETERS\s*\(?\s*(alat\s*=\s*(" + _NUM + r")|alat|bohr|angstrom)?\s*\)?\s*\n((?:\s*" + _NUM
                                + r"\s+" + _NUM + r"\s+" + _NUM + r"\s*\n){3})", text, re.M | re.I))
    if blocks_c:
        b = blocks_c[-1]
        unit = (b.group(1) or "alat").lower()
        rows = np.array([[_f(v) for v in ln.split()[:3]] for ln in b.group(3).strip().splitlines()])
        if unit.startswith("alat"):
            a_val = _f(b.group(2)) * Bohr if b.group(2) else alat
            cell = rows * a_val
        elif unit == "bohr":
            cell = rows * Bohr
        else:
            cell = rows
    blocks_p = list(re.finditer(r"^ATOMIC_POSITIONS\s*\(?\s*(crystal|alat|bohr|angstrom)?\s*\)?\s*\n", text, re.M | re.I))
    if not blocks_p:
        if start is None:
            raise ValueError("no structure found in the pw.x output")
        return start
    b = blocks_p[-1]
    unit = (b.group(1) or "alat").lower()
    syms, pos = [], []
    for ln in text[b.end():].splitlines():
        parts = ln.split()
        if len(parts) < 4 or not re.match(r"^[A-Za-z]", parts[0]):
            break
        try:
            xyz = [_f(v) for v in parts[1:4]]
        except ValueError:
            break
        syms.append(_element(parts[0]))
        pos.append(xyz)
    if cell is None:
        raise ValueError("no cell found in the pw.x output")
    pos = np.array(pos, dtype=float)
    atoms = Atoms(syms, cell=cell, pbc=True)
    if unit == "crystal":
        atoms.set_scaled_positions(pos)
    elif unit == "bohr":
        atoms.set_positions(pos * Bohr)
    elif unit == "angstrom":
        atoms.set_positions(pos)
    else:
        atoms.set_positions(pos * (alat or 1.0))
    return atoms


def reference_kind(path) -> str:
    """'vasp', 'qe' or 'structure' (any other file ASE reads)."""
    p = Path(path)
    name = p.name.upper()
    if name.startswith(("OUTCAR", "CONTCAR", "POSCAR", "XDATCAR")) or (name.endswith(".XML") and "VASPRUN" in name):
        return "vasp"
    if is_qe_xml(p):
        return "qe"
    try:
        from active_learning.qe_io import is_qe_output
        if is_qe_output(p):
            return "qe"
    except Exception:
        pass
    return "structure"


def read_reference(path) -> Atoms:
    """The reference structure (the last frame of a multi-frame file)."""
    p = Path(path)
    kind = reference_kind(p)
    if kind == "qe":
        atoms = read_qe_xml(p) if p.suffix.lower() == ".xml" else read_qe_final(p.read_text(encoding="utf-8", errors="replace"))
    else:
        from core.reports.geometry_export import read_structure
        atoms = read_structure(p)
    atoms = atoms.copy()
    atoms.calc = None
    return atoms


# -------------------------------------------------------------------------------------------- the model structures
def candidates(project_dir) -> list[dict]:
    """The final structures of the project's finished jobs: one entry per job and structure, newest job first."""
    runs = Path(project_dir) / "Runs"
    out = []
    try:
        dirs = sorted((d for d in runs.iterdir() if d.is_dir()), key=lambda d: -d.stat().st_mtime)
    except OSError:
        return out
    for d in dirs:
        try:
            res = json.loads((d / "results.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        prov = res.get("provenance") or {}
        model = prov.get("model_name") or " ".join(x for x in (str(res.get("model_family") or ""), str(res.get("model_variant") or "")) if x)
        for s in res.get("structures") or []:
            f = s.get("final_structure")
            if not f:
                continue
            fp = Path(f)
            if not fp.exists():           # the project folder may have moved: look in this job folder
                alt = list(d.rglob(fp.name))
                if not alt:
                    continue
                fp = alt[0]
            out.append({"label": f"{model} ({d.name})", "model": model, "job": d.name, "structure": s.get("name", ""),
                        "formula": s.get("formula", ""), "natoms": s.get("natoms"), "path": str(fp)})
    return out


def _read(path) -> Atoms:
    from core.reports.geometry_export import read_structure
    return read_structure(path)


def compare_many(ref: Atoms, models: list[dict], cutoff_scale: float = 1.25, lang: str = "en") -> list[dict]:
    """Compare every entry of ``models`` (dicts with 'label' and 'path', or 'atoms') with ``ref``. Each returned row has
    'label' and either 'res' (the comparison) or 'error'."""
    rows = []
    for m in models:
        row = {"label": m.get("label") or Path(str(m.get("path", ""))).name, "path": m.get("path", "")}
        try:
            atoms = m.get("atoms") if m.get("atoms") is not None else _read(m["path"])
            try:
                row["res"] = compare_structures(ref, atoms, cutoff_scale, match_order=False)
            except GeometryCompareError as exc:
                if getattr(exc, "code", "") != "order":
                    raise
                row["res"] = compare_structures(ref, atoms, cutoff_scale, match_order=True)
        except Exception as exc:  # one model that cannot be compared must not stop the others
            row["error"] = error_text(exc, lang)
        rows.append(row)
    return rows


def summary(res: dict) -> dict:
    """The few numbers a reader compares models by."""
    c, b = res["cell"], res["bonds"]
    diffs = [v["mean_diff"] for v in b.values()]
    n = [v["n"] for v in b.values()]
    return {"da_pct": c["a"]["pct"], "db_pct": c["b"]["pct"], "dc_pct": c["c"]["pct"], "dv_pct": c["volume"]["pct"],
            "dangle_max": max(abs(c[k]["diff"]) for k in ("alpha", "beta", "gamma")),
            "rmsd": res["displacement"]["rmsd"], "max_disp": res["displacement"]["max"],
            "bond_mae": float(np.average(np.abs(diffs), weights=n)) if diffs else float("nan"),
            "bond_max": max((v["max_abs_diff"] for v in b.values()), default=float("nan")),
            "paired": bool(res.get("notes"))}


def format_multi(rows: list[dict], ref_name: str, ref_atoms: Atoms, lang: str = "en") -> str:
    tr = lang == "tr"
    ok = [r for r in rows if "res" in r]
    out = [f"# {'Referansla kıyas' if tr else 'Comparison with the reference'}", "",
           f"- {'Referans' if tr else 'Reference'}: {ref_name} ({ref_atoms.get_chemical_formula()}, {len(ref_atoms)} "
           f"{'atom' if tr else 'atoms'})",
           f"- {'Tarih' if tr else 'Date'}: {time.strftime('%Y-%m-%d %H:%M')}",
           f"- {'Farklar her zaman model eksi referans.' if tr else 'Differences are always model minus reference.'}", ""]
    if ok:
        out += [f"## {'Özet' if tr else 'Summary'}", "",
                "| " + " | ".join(["Model", "Δa %", "Δb %", "Δc %", "ΔV %", "en büyük açı farkı (°)" if tr else "largest angle diff (°)",
                                    "RMSD (Å)", "en büyük kayma (Å)" if tr else "largest shift (Å)",
                                    "bağ MAE (Å)" if tr else "bond MAE (Å)", "en büyük bağ farkı (Å)" if tr else "largest bond diff (Å)"]) + " |",
                "|" + "---|" * 10]
        best = min(ok, key=lambda r: abs(summary(r["res"])["dv_pct"]))
        for r in ok:
            s = summary(r["res"])
            mark = " ★" if r is best and len(ok) > 1 else ""
            out.append(f"| {r['label']}{mark} | {s['da_pct']:+.2f} | {s['db_pct']:+.2f} | {s['dc_pct']:+.2f} | {s['dv_pct']:+.2f} | "
                       f"{s['dangle_max']:.2f} | {s['rmsd']:.3f} | {s['max_disp']:.3f} | {s['bond_mae']:.4f} | {s['bond_max']:.4f} |")
        if len(ok) > 1:
            out += ["", "★ " + ("hacmi referansa en yakın model." if tr else "the model closest to the reference volume.")]
        # bond lengths: one row per pair, the reference and every model
        pairs = sorted({p for r in ok for p in r["res"]["bonds"]})
        if pairs:
            out += ["", f"## {'Ortalama bağ uzunlukları (Å)' if tr else 'Mean bond lengths (Å)'}", "",
                    "| " + " | ".join([("çift" if tr else "pair"), "n", ("referans" if tr else "reference")] + [r["label"] for r in ok]) + " |",
                    "|" + "---|" * (3 + len(ok))]
            for p in pairs:
                first = next(r["res"]["bonds"][p] for r in ok if p in r["res"]["bonds"])
                cells = []
                for r in ok:
                    b = r["res"]["bonds"].get(p)
                    cells.append(f"{b['test_mean']:.4f} ({b['mean_diff']:+.4f})" if b else "–")
                out.append(f"| {p} | {first['n']} | {first['ref_mean']:.4f} | " + " | ".join(cells) + " |")
        # cells
        out += ["", f"## {'Hücre' if tr else 'Cell'}", "",
                "| | " + ("referans" if tr else "reference") + " | " + " | ".join(r["label"] for r in ok) + " |",
                "|" + "---|" * (2 + len(ok))]
        c0 = ok[0]["res"]["cell"]
        for k, unit in (("a", "Å"), ("b", "Å"), ("c", "Å"), ("alpha", "°"), ("beta", "°"), ("gamma", "°"), ("volume", "Å³")):
            out.append(f"| {k} ({unit}) | {c0[k]['ref']:.4f} | " + " | ".join(f"{r['res']['cell'][k]['test']:.4f}" for r in ok) + " |")
        paired = [r["label"] for r in ok if r["res"].get("notes")]
        if paired:
            out += ["", "> " + ("Atom sırası farklıydı; atomlar konumdan eşlendi: " if tr else
                                "The atom order differed; atoms were paired by position for: ") + ", ".join(paired)
                    + (". Eşlemeyi kontrol edin." if tr else ". Check the pairing.")]
    bad = [r for r in rows if "error" in r]
    if bad:
        out += ["", f"## {'Kıyaslanamayanlar' if tr else 'Not compared'}", ""]
        out += [f"- {r['label']}: {r['error']}" for r in bad]
    cut = ok[0]["res"]["cutoff_scale"] if ok else 1.25
    out += ["", f"{'Bağ eşiği' if tr else 'Bond cutoff'}: {cut} × {'kovalent yarıçap toplamı; bağlar referansta bulunur ve her modelde aynı bağlar ölçülür.' if tr else 'sum of covalent radii; bonds are found in the reference and the same bonds are measured in every model.'}"]
    return "\n".join(shown(x, lang) for x in out) + "\n"


def csv_rows(rows: list[dict]) -> list[list]:
    head = ["model", "path", "da_pct", "db_pct", "dc_pct", "dv_pct", "dangle_max_deg", "rmsd_A", "max_disp_A", "bond_mae_A",
            "bond_max_A", "paired_by_position", "error"]
    out = [head]
    for r in rows:
        if "res" in r:
            s = summary(r["res"])
            out.append([r["label"], r.get("path", ""), *(f"{s[k]:.6f}" for k in ("da_pct", "db_pct", "dc_pct", "dv_pct", "dangle_max",
                                                                                  "rmsd", "max_disp", "bond_mae", "bond_max")),
                        "yes" if s["paired"] else "no", ""])
        else:
            out.append([r["label"], r.get("path", "")] + [""] * 10 + [r.get("error", "")])
    return out


def plot(rows: list[dict], path, lang: str = "en") -> Path | None:
    ok = [r for r in rows if "res" in r]
    if not ok:
        return None
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return None
    tr = lang == "tr"
    labels = [r["label"].split(" (")[0] for r in ok]
    dv = [summary(r["res"])["dv_pct"] for r in ok]
    rm = [summary(r["res"])["rmsd"] for r in ok]
    fig, ax = plt.subplots(1, 2, figsize=(max(6.5, 1.3 * len(ok) + 3), 3.4), dpi=150)
    x = np.arange(len(ok))
    ax[0].bar(x, dv, color=["#2563EB" if v >= 0 else "#D97706" for v in dv])
    ax[0].axhline(0, color="#555", lw=0.8)
    ax[0].set_ylabel("ΔV (%)")
    ax[0].set_title("Hacim farkı" if tr else "Volume error")
    ax[1].bar(x, rm, color="#0F766E")
    ax[1].set_ylabel("RMSD (Å)")
    ax[1].set_title("Atom konumu RMSD" if tr else "Atomic-position RMSD")
    for a in ax:
        a.set_xticks(x)
        a.set_xticklabels(labels, rotation=25, ha="right", fontsize=8)
    decimals.figure(fig, lang)
    fig.tight_layout()
    path = Path(path)
    fig.savefig(path)
    plt.close(fig)
    return path


def save(rows: list[dict], ref_name: str, ref_atoms: Atoms, out_dir, lang: str = "en") -> dict:
    """Write reference_compare.md, .csv and .png into ``out_dir``. Returns their paths."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    md = out_dir / "reference_compare.md"
    md.write_text(format_multi(rows, ref_name, ref_atoms, lang), encoding="utf-8")
    cs = out_dir / "reference_compare.csv"
    with open(cs, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(csv_rows(rows))
    png = plot(rows, out_dir / "reference_compare.png", lang)
    return {"md": md, "csv": cs, "png": png}
