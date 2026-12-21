"""Competing phases from the Materials Project, as structures for the hull step (plan stage 33). Optional.

Only the structures are taken: the hull step relaxes every one with the same model as the structure under study, so
all energies share one scale. Materials Project's own energies (with their empirical corrections) are kept in the
README for reference, never mixed into the hull. Needs the user's own API key (free account at materialsproject.org);
the request sends only the element names. Plain HTTPS, nothing extra to install.
"""
from __future__ import annotations

import datetime as _dt
import itertools
import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

ENDPOINT = "https://api.materialsproject.org/materials/summary/"
FIELDS = "material_id,formula_pretty,structure,energy_above_hull,formation_energy_per_atom,nsites"
MAX_ELEMENTS = 6
TIMEOUT_S = 60


class MPError(Exception):
    """A request that failed; the message never contains the key."""


def settings_file() -> Path:
    from services.i18n import i18n
    return i18n.settings_path().parent / "mp_settings.json"


def load_key() -> str:
    try:
        data = json.loads(settings_file().read_text(encoding="utf-8"))
        return str(data.get("api_key", "")) if isinstance(data, dict) else ""
    except (OSError, ValueError):
        return ""


def save_key(key: str) -> None:
    p = settings_file()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"api_key": key.strip()}, indent=2), encoding="utf-8")
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass


def chemsystems(elements) -> list[str]:
    """Every sub-system: Ti, O, O-Ti (alphabetical, as the Materials Project writes them)."""
    els = sorted(set(elements))
    if not els:
        raise MPError("no elements")
    if len(els) > MAX_ELEMENTS:
        raise MPError(f"at most {MAX_ELEMENTS} elements")
    return ["-".join(c) for n in range(1, len(els) + 1) for c in itertools.combinations(els, n)]


def structure_from_dict(d: dict):
    """ASE Atoms from a pymatgen Structure dictionary (no pymatgen needed). Disordered sites take the main species."""
    from ase import Atoms
    cell = d["lattice"]["matrix"]
    symbols, frac = [], []
    for s in d["sites"]:
        sp = max(s["species"], key=lambda x: float(x.get("occu", 1.0)))
        symbols.append(re.sub(r"[^A-Za-z]", "", sp["element"]))
        frac.append(s["abc"])
    return Atoms(symbols=symbols, scaled_positions=frac, cell=cell, pbc=True)


def _get(url: str, key: str, opener=None) -> dict:
    req = urllib.request.Request(url, headers={"x-api-key": key, "accept": "application/json",
                                               "user-agent": "mlip-studio-hull"})
    try:
        with (opener or urllib.request.urlopen)(req, timeout=TIMEOUT_S) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise MPError("the API key was not accepted (401/403)") from None
        raise MPError(f"HTTP {exc.code}") from None
    except urllib.error.URLError as exc:
        raise MPError(f"no connection ({exc.reason})") from None


def fetch(elements, key: str, e_hull_max: float = 0.05, endpoint: str = ENDPOINT, max_sites: int = 200,
          progress=None) -> list[dict]:
    """Structures of every sub-system with energy above hull <= e_hull_max (eV/atom, MP's own hull)."""
    if not key.strip():
        raise MPError("no API key")
    docs = []
    for cs in chemsystems(elements):
        if progress:
            progress(cs)
        skip = 0
        while True:
            q = {"chemsys": cs, "energy_above_hull_min": 0, "energy_above_hull_max": e_hull_max,
                 "_fields": FIELDS, "_limit": 100, "_skip": skip}
            data = _get(endpoint + "?" + urllib.parse.urlencode(q), key.strip())
            batch = data.get("data") or []
            for d in batch:
                if int(d.get("nsites") or 0) > max_sites:
                    continue
                try:
                    atoms = structure_from_dict(d["structure"])
                except Exception:
                    continue
                docs.append(dict(material_id=str(d.get("material_id")), formula=str(d.get("formula_pretty")),
                                 e_above_hull_mp=d.get("energy_above_hull"), formation_mp=d.get("formation_energy_per_atom"),
                                 atoms=atoms))
            if len(batch) < 100:
                break
            skip += 100
    return docs


def save(folder, docs: list[dict], elements) -> list[Path]:
    from ase.io import write
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    lines = ["# Materials Project structures for the hull step", "",
             f"Elements: {'-'.join(sorted(set(elements)))} · fetched {_dt.datetime.now():%Y-%m-%d %H:%M}", "",
             "The hull step relaxes every structure here with your model. The MP values below are MP's own "
             "(corrected) numbers, for reference only. Cite the Materials Project when you publish.", "",
             "| file | material | MP E_hull (eV/atom) | MP ΔH_f (eV/atom) |", "|---|---|---|---|"]
    for d in docs:
        name = re.sub(r"[^A-Za-z0-9_.-]", "_", f"{d['formula']}_{d['material_id']}") + ".cif"
        write(folder / name, d["atoms"])
        out.append(folder / name)
        f = lambda v: f"{v:.3f}" if isinstance(v, (int, float)) else "—"
        lines.append(f"| {name} | {d['material_id']} | {f(d['e_above_hull_mp'])} | {f(d['formation_mp'])} |")
    (folder / "README_MP.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def default_folder(project_dir, elements) -> Path:
    return Path(project_dir) / "References" / ("mp_" + "-".join(sorted(set(elements))))
