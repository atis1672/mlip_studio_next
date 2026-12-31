"""Batch screening (plan stage 35): many structures through one workflow, one row per structure in one CSV.

The rows come from a finished workflow's results.json: every scalar result of every step becomes a column named
"<step>.<quantity>" (e.g. "eos.bulk_modulus_gpa", "hull.e_above_hull_ev_atom"), with the committee error bar as
"<step>.<quantity>±" when uncertainty was on. Lists and long texts stay in the step folders. The CSV is written next
to results.json when a job with more than one structure finishes, and again from Calculation > Batch Screening for any job.
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

STRUCT_EXT = (".cif", ".vasp", ".poscar", ".xyz", ".extxyz", ".traj", ".pdb", ".res", ".json", ".xsd", ".car")
BASE_COLS = ["structure", "formula", "natoms", "kind", "steps_ok", "steps_failed", "error"]
SKIP_KEYS = {"natoms", "formula"}


def find_structures(folder, recursive: bool = False) -> list[Path]:
    """Structure files in a folder, sorted (POSCAR/CONTCAR without extension included)."""
    root = Path(folder)
    it = root.rglob("*") if recursive else root.iterdir()
    out = []
    for f in it:
        if not f.is_file() or f.name.startswith("."):
            continue
        if f.name.endswith(".defect.json") or f.name in ("results.json", "progress.json", "spec.json"):
            continue
        if f.suffix.lower() in STRUCT_EXT or f.name.upper().startswith(("POSCAR", "CONTCAR")):
            out.append(f)
    return sorted(out, key=lambda p: str(p).lower())


def _scalar(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return None if (isinstance(v, float) and not math.isfinite(v)) else v
    if isinstance(v, str) and len(v) <= 60:
        return v
    return None


def rows_from_results(res: dict, lang: str = "") -> tuple[list[str], list[dict]]:
    """(columns, rows) for every structure of a results.json. ``lang``: the language of the errors (as the job wrote them when it is left out)."""
    cols = list(BASE_COLS)
    seen = set(cols)
    rows = []
    for s in res.get("structures", []):
        row = {"structure": s.get("name", ""), "formula": s.get("formula", ""), "natoms": s.get("natoms", ""),
               "kind": s.get("kind", ""), "steps_ok": 0, "steps_failed": 0, "error": ""}
        for st in s.get("steps", []):
            sid = st.get("id", "?")
            if st.get("status") == "ok":
                row["steps_ok"] += 1
            elif st.get("status") == "failed":
                row["steps_failed"] += 1
                row["error"] = (row["error"] + "; " if row["error"] else "") + f"{sid}: {(((st.get('said') or {}).get(lang) or {}).get(st.get('error'), None) or str(st.get('error', '')))[:80]}"
            r = st.get("results") or {}
            for k, v in r.items():
                if k in SKIP_KEYS:
                    continue
                sv = _scalar(v)
                if sv is None:
                    continue
                c = f"{sid}.{k}"
                row[c] = sv
                if c not in seen:
                    seen.add(c)
                    cols.append(c)
            for k, bar in ((r.get("errorbars") or {}).get("values") or {}).items():
                if isinstance(bar, dict) and bar.get("std") is not None:
                    c = f"{sid}.{k}±"
                    row[c] = bar["std"]
                    if c not in seen:
                        seen.add(c)
                        cols.append(c)
        rows.append(row)
    return cols, rows


def sort_rows(rows: list[dict], column: str, descending: bool = False) -> list[dict]:
    """Rows with a number in ``column`` first, sorted; the others after, in their order."""
    has = [r for r in rows if isinstance(r.get(column), (int, float)) and not isinstance(r.get(column), bool)]
    rest = [r for r in rows if r not in has]
    return sorted(has, key=lambda r: r[column], reverse=descending) + rest


def numeric_columns(cols: list[str], rows: list[dict]) -> list[str]:
    return [c for c in cols if c not in BASE_COLS[:4] and any(isinstance(r.get(c), (int, float)) and not isinstance(r.get(c), bool) for r in rows)]


def write_csv(path, cols: list[str], rows: list[dict]) -> Path:
    path = Path(path)
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:     # BOM: Excel opens Turkish letters right
        w = csv.writer(fh)
        w.writerow(cols)
        for r in rows:
            w.writerow(["" if r.get(c) is None else r.get(c) for c in cols])
    return path


def from_job_dir(job_dir, lang: str = "") -> tuple[list[str], list[dict], Path]:
    p = Path(job_dir)
    rj = p / "results.json" if p.is_dir() else p
    res = json.loads(rj.read_text(encoding="utf-8"))
    cols, rows = rows_from_results(res, lang)
    return cols, rows, rj.parent


def write_for_results(res: dict, out_dir) -> Path | None:
    """The CSV next to results.json; only for jobs with more than one structure."""
    if len(res.get("structures") or []) < 2:
        return None
    cols, rows = rows_from_results(res)
    return write_csv(Path(out_dir) / "screening.csv", cols, rows)
