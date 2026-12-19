"""Read the two structures of a geometry comparison and save the report (Markdown + CSV).

This sits next to ``geometry_compare`` and does not change it: the numbers are computed there; this module only
reads the files (the last frame of an OUTCAR, vasprun.xml or trajectory) and writes the outputs. No GUI needed.
"""
from __future__ import annotations

import csv
from pathlib import Path

from ase.io import read

from core.reports.geometry_compare import compare_structures, format_report

VASP_NAMES = ("OUTCAR", "CONTCAR", "POSCAR", "XDATCAR")


def read_structure(path) -> "object":
    """Read the structure to compare. Multi-frame files (OUTCAR, vasprun.xml, extxyz, traj) give their LAST frame,
    which is the final geometry of an optimisation."""
    p = Path(path)
    name = p.name.upper()
    fmt = None
    if name.startswith("OUTCAR"):
        fmt = "vasp-out"
    elif name.endswith(".XML") and "VASPRUN" in name:
        fmt = "vasp-xml"
    elif name.startswith(("CONTCAR", "POSCAR")):
        fmt = "vasp"
    atoms = read(str(p), index=-1, format=fmt) if fmt else read(str(p), index=-1)
    atoms = atoms.copy()
    atoms.calc = None
    return atoms


def run_compare(ref_path, test_path, match_order: bool = False, cutoff_scale: float = 1.25) -> dict:
    return compare_structures(read_structure(ref_path), read_structure(test_path), cutoff_scale, match_order)


def csv_rows(res: dict) -> list[list]:
    """One flat table: section, quantity, reference, test, difference, percent / extra."""
    rows: list[list] = [["section", "quantity", "reference", "test", "diff", "pct_or_extra"]]
    for k in ("a", "b", "c", "alpha", "beta", "gamma", "volume"):
        v = res["cell"][k]
        rows.append(["cell", k, f"{v['ref']:.6f}", f"{v['test']:.6f}", f"{v['diff']:+.6f}", f"{v['pct']:+.4f}"])
    d = res["displacement"]
    rows.append(["displacement", "rmsd_A", "", "", f"{d['rmsd']:.6f}", ""])
    rows.append(["displacement", "max_A", "", "", f"{d['max']:.6f}", f"{d['max_symbol']}{d['max_atom'] + 1}"])
    for el, v in d["per_element_rmsd"].items():
        rows.append(["displacement", f"rmsd_{el}_A", "", "", f"{v:.6f}", ""])
    for name, b in res["bonds"].items():
        rows.append(["bond", f"{name} (n={b['n']})", f"{b['ref_mean']:.6f}", f"{b['test_mean']:.6f}", f"{b['mean_diff']:+.6f}",
                     f"rms={b['rms_diff']:.6f};max_abs={b['max_abs_diff']:.6f}"])
    return rows


def save_report(res: dict, out_md, ref_name: str, test_name: str, lang: str = "tr") -> tuple[Path, Path]:
    """Write ``out_md`` (Markdown) and the CSV next to it (same name, .csv). Returns both paths."""
    md = Path(out_md)
    if md.suffix.lower() != ".md":
        md = md.with_suffix(".md")
    md.parent.mkdir(parents=True, exist_ok=True)
    md.write_text(format_report(res, ref_name, test_name, lang), encoding="utf-8")
    cs = md.with_suffix(".csv")
    with open(cs, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(csv_rows(res))
    return md, cs
