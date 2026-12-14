"""Round manifest: everything needed to repeat or check one active-learning round.

``rounds/round_NNN/manifest.json`` is written after every step of a round (committee, selection, CASTEP inputs, import, fine-tune,
close) and always describes the whole round as it stands. It records

  * the program, Python and package versions (this program's, and those of every model environment that was used),
  * SHA-256 checksums of the pool, the committee result, the selection, the CASTEP input files, the imported ``.castep`` outputs,
    the labelled data, the training files and the model files,
  * the committee members, selection parameters and thresholds, the validation seed, the DFT profile and the fine-tune settings.

Every file is written as ``{"path": ..., "sha256": ...}``; ``verify`` walks the manifest and reports files that changed or
disappeared since it was written. The methods text of the report is generated from the same facts.
"""
from __future__ import annotations

import hashlib
import json
import platform
import sys
from datetime import datetime
from pathlib import Path

MANIFEST_SCHEMA = 1
APP_PACKAGES = ("ase", "numpy", "scipy", "matplotlib")


def sha256_file(path, chunk: int = 1 << 20) -> str | None:
    try:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for block in iter(lambda: fh.read(chunk), b""):
                h.update(block)
        return h.hexdigest()
    except OSError:
        return None


def package_versions(names=APP_PACKAGES) -> dict:
    """Versions of the named packages in THIS Python (missing ones are left out)."""
    from importlib import metadata
    out = {}
    for n in names:
        try:
            out[n] = metadata.version(n)
        except Exception:
            pass
    return out


def program_info() -> dict:
    try:
        from core.version import __version__, RELEASE_DATE
        version, date = __version__, RELEASE_DATE
    except Exception:
        version, date = "unknown", ""
    from active_learning.constants import APP_NAME
    return {"name": APP_NAME, "version": version, "release_date": date, "python": sys.version.split()[0],
            "platform": platform.platform(), "packages": package_versions(),
            "frozen": bool(getattr(sys, "frozen", False))}


def _entry(root: Path, path) -> dict | None:
    """{"path", "sha256"} for an existing file; the path is relative to the project folder when it lies inside it."""
    p = Path(path)
    if not p.exists() or not p.is_file():
        return None
    try:
        shown = p.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        shown = str(p)
    return {"path": shown, "sha256": sha256_file(p)}


def _entries(root: Path, paths) -> list:
    return [e for e in (_entry(root, p) for p in paths) if e]


def member_license(member: dict) -> dict | None:
    """Licence of one committee member as the model registry knows it (None for the Demo model or an unknown family).
    A model loaded from a file is the user's own or a fine-tuned one: its licence follows the base model and the
    training data, so only a reminder is returned, never a verdict."""
    if member.get("family") == "Demo":
        return None
    if member.get("model_path"):
        return {"key": "custom", "commercial_allowed": None,
                "note": "fine-tuned or custom model: the licence depends on the base model and the training data; check before commercial use"}
    try:
        from core.models.model_catalog import variant_license
        lic = variant_license(str(member.get("family", "")), member.get("variant"))
    except Exception:
        return None
    return {"key": lic.key, "commercial_allowed": bool(lic.commercial_allowed), "url": lic.url}


def license_warnings(committee: list) -> list:
    out = []
    for m in committee:
        lic = m.get("license") or {}
        if lic.get("commercial_allowed") is False:
            out.append(f"{m.get('label', m.get('family'))}: licence {lic.get('key')} allows academic non-commercial use only")
        elif lic.get("key") == "custom":
            out.append(f"{m.get('label', m.get('family'))}: {lic.get('note')}")
    return out


def build(project, n: int, env_versions: dict | None = None, warnings: list | None = None) -> dict:
    """The manifest of round ``n`` as it stands now. Never raises for a missing file: what is absent is simply not listed."""
    root = project.root
    rec = project.data["rounds"][n - 1]
    rd = project.round_dir(n)
    d = project.data
    sel = {}
    try:
        sel = json.loads((rd / "selection.json").read_text(encoding="utf-8"))
    except Exception:
        pass
    ft = rec.get("finetune") or {}
    castep_dir = rd / "castep"
    inputs = []
    for al_id in rec.get("castep_ids", []):
        inputs += _entries(root, sorted(p for p in (castep_dir / al_id).glob("*") if p.suffix.lower() in (".cell", ".param")))
    outputs = []
    for al_id, info in sorted((rec.get("castep_files") or {}).items()):
        e = {"path": str(info["path"]), "sha256": info["sha256"], "id": al_id}
        try:
            e["path"] = Path(info["path"]).resolve().relative_to(root.resolve()).as_posix()
        except (ValueError, OSError):
            pass
        outputs.append(e)
    committee = []
    for m in rec.get("committee_spec", []):
        item = {k: v for k, v in m.items() if k in ("label", "family", "variant", "options", "model_path", "model_sha256")}
        lic = member_license(m)
        if lic:
            item["license"] = lic
        committee.append(item)
    models = []
    for item in ft.get("models", []):
        e = _entry(root, item) if isinstance(item, str) else None
        if e:
            models.append(e)
    manifest = {
        "schema": MANIFEST_SCHEMA,
        "written": datetime.now().isoformat(timespec="seconds"),
        "round": n,
        "stage": rec.get("stage"),
        "started": rec.get("started"),
        "project": {"name": d.get("name"), "created": d.get("created"), "schema_version": d.get("schema_version")},
        "program": program_info(),
        "model_environments": env_versions or {},
        "pool": {"file": _entry(root, project.pool_file), "n_structures": len(d.get("pool_status", {}))},
        "committee": {"members": committee, "result": _entry(root, rd / "committee.json")},
        "selection": {
            "params": sel.get("params"), "lo": rec.get("lo"), "hi": rec.get("hi"), "cold_start": sel.get("cold_start"),
            "selected_ids": rec.get("selected_ids", []), "validation_ids": rec.get("valid_ids", []),
            "validation_seed": rec.get("valid_seed"), "result": _entry(root, rd / "selection.json"),
        },
        "dft": {"profile": rec.get("profile"), "profile_file": _entry(root, project.profile_file), "inputs": inputs,
                "outputs_imported": outputs, "energy_kind": next((x for x in [rec.get("energy_kind")] if x), None)},
        "labels": {"file": _entry(root, project.labeled_file)},
        "finetune": {
            "config": ft.get("config"), "n_train": ft.get("n_train"), "n_valid": ft.get("n_valid"),
            "training_files": _entries(root, sorted((rd / "training").glob("*.extxyz"))) if (rd / "training").exists() else [],
            "models": models, "metrics": ft.get("metrics"), "symmetry": ft.get("symmetry"), "conservation": ft.get("conservation"), "notes": ft.get("notes", []),
        } if ft else None,
        "warnings": list(warnings or []) + license_warnings(committee),
    }
    return manifest


def _walk(node, found: list) -> None:
    if isinstance(node, dict):
        if "path" in node and "sha256" in node and isinstance(node["path"], str):
            found.append(node)
        for v in node.values():
            _walk(v, found)
    elif isinstance(node, list):
        for v in node:
            _walk(v, found)


def verify(project, manifest: dict) -> list[str]:
    """Files listed in the manifest that are missing or changed since it was written. An empty list means everything matches."""
    problems = []
    found: list = []
    _walk(manifest, found)
    for e in found:
        p = Path(e["path"])
        full = p if p.is_absolute() else project.root / p
        if not full.exists():
            problems.append(f"missing: {e['path']}")
        elif sha256_file(full) != e["sha256"]:
            problems.append(f"changed: {e['path']}")
    return problems


def summary_lines(manifest: dict, lang: str = "en") -> list[str]:
    """A few plain lines about what a manifest records (for the report and the log)."""
    tr = lang == "tr"
    prog = manifest.get("program", {})
    pk = prog.get("packages", {})
    found: list = []
    _walk(manifest, found)
    lines = [(f"Program: {prog.get('name', '')} {prog.get('version', '')}, Python {prog.get('python', '')}"
              + (", " + ", ".join(f"{k} {v}" for k, v in pk.items()) if pk else ""))]
    for key, vers in (manifest.get("model_environments") or {}).items():
        if vers:
            lines.append((f"Model ortamı {key}: " if tr else f"Model environment {key}: ") + ", ".join(f"{k} {v}" for k, v in vers.items()))
    lines.append((f"{len(found)} dosyanın SHA-256 değeri kayıtlı (rounds/round_{manifest.get('round', 0):03d}/manifest.json)."
                  if tr else f"{len(found)} files have a recorded SHA-256 (rounds/round_{manifest.get('round', 0):03d}/manifest.json)."))
    return lines
