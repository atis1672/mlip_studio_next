"""Finding a structure on the internet: the Crystallography Open Database (measured structures, public domain, no account) and the
Materials Project (calculated structures, the user's own API key). Only the search words are sent. AMCSD's entries are in COD too."""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

COD = "https://www.crystallography.net/cod/"
AMCSD_PAGE = "https://www.rruff.net/amcsd/"
TIMEOUT_S = 60
LIMIT = 500


class OnlineError(Exception):
    """A search or download that failed; the message is one of the keys below or plain text."""


@dataclass
class Entry:
    source: str                        # "COD" | "MP"
    id: str
    formula: str = ""
    name: str = ""
    spacegroup: str = ""
    cell: tuple = ()                   # a, b, c, alpha, beta, gamma
    volume: float | None = None
    year: str = ""
    note: str = ""                     # disorder, temperature, energy above hull
    disordered: bool = False
    reference: str = ""
    url: str = ""
    atoms: object = field(default=None, repr=False)


def _symbols():
    from ase.data import chemical_symbols
    return set(chemical_symbols[1:])


def hill(formula: str) -> str | None:
    """'TiO2' -> 'O2 Ti' (Hill notation with spaces, as COD wants it); None if it is not a formula."""
    s = re.sub(r"\s+", "", formula)
    if not re.fullmatch(r"(?:[A-Z][a-z]?(?:\d+(?:\.\d+)?)?)+", s):
        return None
    n: dict[str, float] = {}
    for el, k in re.findall(r"([A-Z][a-z]?)(\d+(?:\.\d+)?)?", s):
        if el not in _symbols():
            return None
        n[el] = n.get(el, 0) + float(k or 1)
    order = (["C"] + (["H"] if "H" in n else []) + sorted(e for e in n if e not in ("C", "H"))) if "C" in n else sorted(n)
    return " ".join(e if n[e] == 1 else f"{e}{n[e]:g}" for e in order)


def parse_query(text: str) -> tuple[str, object]:
    """What was typed: ('id', '1010942'), ('elements', ['Ti', 'O']), ('formula', 'O2 Ti') or ('text', 'anatase')."""
    s = text.strip()
    if not s:
        raise OnlineError("on_empty")
    if re.fullmatch(r"\d{7}", s):
        return "id", s
    parts = [p for p in re.split(r"[\s,;\-–]+", s) if p]
    if all(p in _symbols() for p in parts) and (len(parts) > 1 or re.search(r"[,;\-–]", s)):
        return "elements", list(dict.fromkeys(parts))
    h = hill(s)
    if h and (any(c.isdigit() for c in s) or sum(c.isupper() for c in s) > 1 or s in _symbols()):
        return "formula", h
    return "text", s


def _get(url: str, headers: dict | None = None) -> bytes:
    req = urllib.request.Request(url, headers={"user-agent": "mlip-active-learning-studio", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            return r.read()
    except urllib.error.HTTPError as exc:
        raise OnlineError("on_key" if exc.code in (401, 403) and headers else f"HTTP {exc.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise OnlineError("on_offline") from None


def _num(v):
    try:
        return float(str(v).split("(")[0])
    except (TypeError, ValueError):
        return None


def search_cod(text: str, base: str = COD, only_these: bool = True, spacegroup: str = "") -> list[Entry]:
    kind, val = parse_query(text)
    q: dict[str, object] = {"format": "json"}
    if kind == "elements":
        if len(val) > 8:
            raise OnlineError("on_many_elements")
        q.update({f"el{i}": e for i, e in enumerate(val, 1)})
        if only_these:
            q.update(strictmin=len(val), strictmax=len(val))
    else:
        q[{"id": "id", "formula": "formula", "text": "text"}[kind]] = val
    sg = spacegroup.strip()
    if sg:
        q["space_group_number" if sg.isdigit() else "spacegroup"] = sg
    raw = _get(base + "result?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)).decode("utf-8", "replace").strip()
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except ValueError:
        raise OnlineError("on_answer") from None
    out = []
    for d in (data if isinstance(data, list) else [])[:LIMIT]:
        flags = str(d.get("flags") or "").lower()
        if str(d.get("status") or "").lower() in ("errors", "retracted"):
            continue
        t = d.get("celltemp") or d.get("diffrtemp")
        p = _num(d.get("cellpressure") or d.get("diffrpressure"))
        bits = [f"{_num(t):.0f} K"] if _num(t) else []
        if p and p > 1000:                                             # kPa
            bits.append(f"{p / 1e6:.3g} GPa")
        i = str(d.get("file") or "")
        if not re.fullmatch(r"\d{7}", i):
            continue
        ref = ", ".join(str(x).strip() for x in (d.get("authors"), d.get("title"), d.get("journal"), d.get("volume"), d.get("firstpage"), d.get("year")) if x)
        out.append(Entry("COD", i, str(d.get("formula") or "").strip("- ").replace("  ", " "), str(d.get("mineral") or d.get("commonname") or d.get("chemname") or ""),
                         str(d.get("sg") or ""), tuple(_num(d.get(k)) for k in ("a", "b", "c", "alpha", "beta", "gamma")), _num(d.get("vol")), str(d.get("year") or ""),
                         ", ".join(bits), "disorder" in flags, ref, f"{base}{i}.html"))
    out.sort(key=lambda e: (e.disordered, -(int(e.year) if e.year.isdigit() else 0)))
    return out


def search_mp(text: str, key: str, endpoint: str | None = None) -> list[Entry]:
    from core.reports import mp_refs
    if not key.strip():
        raise OnlineError("on_key")
    kind, val = parse_query(text)
    q: dict[str, object] = {"_fields": mp_refs.FIELDS + ",symmetry", "_limit": 200}
    if kind == "elements":
        q["chemsys"] = "-".join(sorted(val))
    elif kind == "formula":
        q["formula"] = val.replace(" ", "")
    elif re.fullmatch(r"mp-\d+", str(val)):
        q["material_ids"] = val
    else:
        raise OnlineError("on_mp_text")
    raw = _get((endpoint or mp_refs.ENDPOINT) + "?" + urllib.parse.urlencode(q), {"x-api-key": key.strip(), "accept": "application/json"})
    try:
        data = json.loads(raw.decode("utf-8")).get("data") or []
    except (ValueError, AttributeError):
        raise OnlineError("on_answer") from None
    out = []
    for d in data:
        try:
            a = mp_refs.structure_from_dict(d["structure"])
        except Exception:
            continue
        eh = d.get("energy_above_hull")
        out.append(Entry("MP", str(d.get("material_id")), str(d.get("formula_pretty")), "", str((d.get("symmetry") or {}).get("symbol") or ""), tuple(float(x) for x in a.cell.cellpar()),
                         float(a.get_volume()), "", f"E_hull {eh:.3f} eV/atom" if isinstance(eh, (int, float)) else "", False,
                         f"Materials Project, {d.get('material_id')}", f"https://next-gen.materialsproject.org/materials/{d.get('material_id')}", a))
    out.sort(key=lambda e: e.note or "~")
    return out


def download(e: Entry, folder, base: str = COD) -> Path:
    """The entry as a CIF file in the folder. COD's file is kept byte for byte: it carries the reference to cite."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / (re.sub(r"[^A-Za-z0-9.-]+", "_", f"{e.name or e.formula.replace(' ', '')}_{e.source}_{e.id}").strip("_")[:90] + ".cif")
    if e.source == "MP":
        from ase.io import write
        write(f, e.atoms)
        return f
    raw = _get(f"{base}{e.id}.cif")
    if b"data_" not in raw or b"_cell_length_a" not in raw:
        raise OnlineError("on_answer")
    f.write_bytes(raw)
    return f


def check_structure(atoms) -> list[tuple[str, dict]]:
    """What an experimental file often has and a calculation cannot take: [(text key, values)]. 'on_occ' partly filled sites, 'on_close' atoms
    on top of each other, 'on_no_h' C/N compound without hydrogen."""
    import numpy as np
    out = []
    occ = atoms.info.get("occupancy") or {}
    bad = set()
    if isinstance(occ, dict):
        for site in occ.values():
            if isinstance(site, dict) and (len(site) > 1 or any(float(v) < 0.99 for v in site.values())):
                bad.add("+".join(f"{k} {float(v):.2f}" for k, v in sorted(site.items())))
    if bad:
        out.append(("on_occ", {"s": "; ".join(sorted(bad)[:4])}))
    if 1 < len(atoms) <= 5000:
        from ase.neighborlist import neighbor_list
        from ase.data import covalent_radii
        i, j, d = neighbor_list("ijd", atoms, 1.6)
        if len(i):
            r = covalent_radii[atoms.numbers]
            k = d < np.maximum(0.55 * (r[i] + r[j]), 0.55)
            if k.any():
                m = np.nonzero(k)[0][d[k].argmin()]
                out.append(("on_close", {"a": f"{atoms[int(i[m])].symbol}{int(i[m]) + 1}", "b": f"{atoms[int(j[m])].symbol}{int(j[m]) + 1}", "d": f"{d[m]:.2f}"}))
    s = set(atoms.get_chemical_symbols())
    if "C" in s and "H" not in s and atoms.pbc.all() and s & {"N", "O"} and atoms.get_chemical_symbols().count("C") >= 6:
        out.append(("on_no_h", {}))
    return out
