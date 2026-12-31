"""Workbench result -> paper package of an Active Learning project (plan item 4).

"Add to paper package" in the Workbench results window writes one folder per result into
``<Active Learning project>/report/paper_package/workbench/<structure>_<step>_<n>/``:
  figure_<name>.png (300 dpi) and .svg   every plot of the result page
  <table>.csv                            every table of the result page
  settings.json / settings.md            model, device, step, its parameters, time, headline, warnings
"Prepare paper package" in Active Learning then puts the folder into the zip and lists it in README.txt.
No GUI needed here; the window passes the figures and tables it shows.
"""
from __future__ import annotations

import csv
import json
import re
from datetime import datetime
from pathlib import Path


def _safe(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(name)).strip("_")
    return s[:60] or "result"


def package_dir(al_project_root) -> Path:
    return Path(al_project_root) / "report" / "paper_package" / "workbench"


def _scalars(d: dict, prefix: str = "", depth: int = 0) -> dict:
    """Flat numbers/strings of a results dict (lists and arrays are left out: they are in the CSV tables)."""
    out = {}
    for k, v in (d or {}).items():
        key = f"{prefix}{k}"
        if isinstance(v, (int, float, str, bool)) or v is None:
            out[key] = v
        elif isinstance(v, dict) and depth < 2 and k != "extras":
            out.update(_scalars(v, key + ".", depth + 1))
    return out


def add_result(al_project_root, run: dict, structure: dict, step: dict | None, figures=(), tables=()) -> Path:
    """Write one Workbench result. ``figures``: [(name, matplotlib Figure)]; ``tables``: [(name, columns, rows)].
    ``run`` is the job's results.json, ``structure`` and ``step`` the selected entries of it. Returns the folder."""
    root = package_dir(al_project_root)
    sid = step["id"] if step else "summary"
    base = f"{_safe(structure.get('name', 'structure'))}_{_safe(sid)}"
    k = 1
    while (root / f"{base}_{k}").exists():
        k += 1
    folder = root / f"{base}_{k}"
    folder.mkdir(parents=True)
    for name, fig in figures:
        for ext in ("png", "svg"):
            fig.savefig(folder / f"figure_{_safe(name)}.{ext}", dpi=300 if ext == "png" else None, bbox_inches="tight")
    for name, cols, rows in tables:
        with open(folder / f"{_safe(name)}.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(cols)
            w.writerows(rows)
    settings = {
        "added": datetime.now().isoformat(timespec="seconds"),
        "structure": {k2: structure.get(k2) for k2 in ("name", "formula", "natoms", "kind", "path")},
        "model": {"family": run.get("model_family"), "variant": run.get("model_variant"), "key": run.get("model_key"),
                  "device": run.get("device")},
        "job_folder": run.get("output_dir"),
    }
    if step:
        settings["step"] = {"id": step.get("id"), "name": step.get("name"), "status": step.get("status"),
                            "time_s": step.get("time_s"), "params": step.get("params") or {},
                            "analyses": step.get("analyses") or [], "headline": step.get("headline"),
                            "warnings": step.get("warnings") or []}
        settings["results"] = _scalars(step.get("results") or {})
        if not step.get("params"):
            settings["note"] = ("step parameters were not recorded by this job (older version); the defaults of that "
                                "version applied unless you changed them in the settings window")
    (folder / "settings.json").write_text(json.dumps(settings, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    # the readable page is in English, whatever language the job ran in; settings.json keeps what the job wrote
    from services.calculators.mlip_worker import STEP_NAMES, headline_in, said_in
    title = STEP_NAMES[step["id"]][1] if step and step.get("id") in STEP_NAMES else settings.get("step", {}).get("name")
    md = [f"# {structure.get('name')} · {title or sid}", "",
          f"- Model: {settings['model']['family']} / {settings['model']['variant']} ({settings['model']['device']})",
          f"- Structure: {structure.get('formula')}, {structure.get('natoms')} atoms ({structure.get('kind')})"]
    if step:
        md.append(f"- Time: {step.get('time_s')} s")
        if step.get("headline"):
            md.append(f"- Result: {headline_in('en', step)}")
        for pk, pv in (step.get("params") or {}).items():
            md.append(f"- {pk}: {pv}")
        for w in step.get("warnings") or []:
            md.append(f"- ⚠ {said_in('en', step, w)}")
    if settings.get("note"):
        md.append(f"- Note: {settings['note']}")
    (folder / "settings.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return folder
