"""Elastic values of the Materials Project for the crystal of an elastic step, beside the program's own (stage 90). Optional.

The comparison is between equals: an entry counts only when it is the same crystal (space group, sites, shape of the cell, distances between
the atoms), not when it only has the same formula. The Materials Project's numbers are calculated too (DFT, PBE according to its documentation),
not measured. An entry without elastic data stays empty here; nothing is estimated in its place. Needs the user's own API key (the one of the
search and of the competing phases); only the formula is sent, then the numbers of the entries found. Plain HTTPS, nothing extra to install.

Data: Materials Project, CC BY 4.0. Cite Jain et al. (2013) and, for the elastic constants, de Jong et al. (2015).
"""
from __future__ import annotations

import datetime as _dt
import json
import math
import re
import urllib.parse
from pathlib import Path

import numpy as np

from core.reports import mp_refs
from core.reports.mp_refs import MPError

FILE = "mp_elastic.json"
FIELDS = "material_id,formula_pretty,structure,energy_above_hull,nsites,symmetry,deprecated"
ELASTIC_FIELDS = "material_id,elastic_tensor,bulk_modulus,shear_modulus,state,warnings,deprecated"
CITE = ("Jain, A. et al. Commentary: The Materials Project: A materials genome approach to accelerating materials innovation. APL Mater. 1, 011002 (2013). doi:10.1063/1.4812323",
        "de Jong, M. et al. Charting the complete elastic properties of inorganic crystalline compounds. Sci. Data 2, 150009 (2015). doi:10.1038/sdata.2015.9")
MAX_DVOL = 0.10                    # the same structure at a volume more than 10 % away is not compared
SAME_DISTANCE = 0.08               # in units of (volume per atom)^(1/3), about 0.2 Å
MAX_MODULUS = 800.0                # GPa; above every known solid (diamond: 443), such an entry is an error of the database
# pairs of space groups that are mirror images of each other: the same moduli
_MIRROR = {a: b for p in ((76, 78), (91, 95), (92, 96), (144, 145), (151, 153), (152, 154), (169, 170), (171, 172), (178, 179), (180, 181), (212, 213)) for a, b in (p, p[::-1])}
# independent constants of each crystal system (Voigt numbers)
INDEPENDENT = {"cubic": ("11", "12", "44"), "hexagonal": ("11", "12", "13", "33", "44"), "trigonal": ("11", "12", "13", "14", "15", "33", "44"),
               "tetragonal": ("11", "12", "13", "16", "33", "44", "66"), "orthorhombic": ("11", "22", "33", "12", "13", "23", "44", "55", "66")}


def atoms_of(results: dict):
    """The crystal of an elastic step as ASE atoms; None for a result older than stage 90 or a very large cell."""
    s = (results or {}).get("structure")
    if not s:
        return None
    from ase import Atoms
    return Atoms(symbols=s["symbols"], scaled_positions=s["scaled"], cell=s["cell"], pbc=True)


def formula_of(atoms) -> str:
    """O2Ti: the smallest whole numbers, elements in alphabetical order."""
    n: dict[str, int] = {}
    for x in atoms.get_chemical_symbols():
        n[x] = n.get(x, 0) + 1
    g = math.gcd(*n.values())
    return "".join(f"{e}{k // g if k // g > 1 else ''}" for e, k in sorted(n.items()))


# ------------------------------------------------------------------------------------------------ the same crystal?
def _symmetry(atoms, symprec):
    """(dataset, cell) of spglib for the primitive cell: a supercell or a turned cell gives the same as the small one."""
    import spglib
    prim = spglib.standardize_cell((atoms.cell.array, atoms.get_scaled_positions(), atoms.numbers), to_primitive=True, no_idealize=True, symprec=symprec)
    ds = None if prim is None else spglib.get_symmetry_dataset(prim, symprec=symprec)
    return (None, None) if ds is None else (ds, prim)


def _orbits(ds, prim):
    """[(element, atoms of one site in the primitive cell)]: what stands on how many kinds of places."""
    eq = np.asarray(ds.equivalent_atoms)
    return sorted((int(prim[2][k]), int((eq == k).sum())) for k in np.unique(eq))


def _distances(cell, scaled, numbers, scale, near=10):
    """For each atom of a primitive cell the distances to its nearest neighbours of every element, in units of (volume per atom)^(1/3)."""
    from ase import Atoms
    from ase.neighborlist import neighbor_list
    a = Atoms(numbers=numbers, scaled_positions=scaled, cell=np.asarray(cell) / scale, pbc=True)
    i, j, d = neighbor_list("ijd", a, 3.0)
    kinds = sorted(set(int(z) for z in numbers))
    out = np.full((len(a), len(kinds), near), 3.0)
    for k in range(len(a)):
        for m, z in enumerate(kinds):
            x = np.sort(d[(i == k) & (a.numbers[j] == z)])[:near]
            out[k, m, :len(x)] = x
    return out


def compare_crystals(ours, other, seen: dict | None = None) -> dict:
    """{"same": bool, "why": key, "dvol": relative volume difference per atom}. ``why``: "sg" another space group, "sites" other sites,
    "cell" another shape of the cell, "distances" atoms elsewhere, "volume" the same structure at a very different volume. ``seen``: a dictionary that keeps the
    symmetry of ours while one formula's entries are gone through."""
    seen = {} if seen is None else seen
    dvol = float((ours.get_volume() / len(ours)) / (other.get_volume() / len(other)) - 1.0)
    out = {"same": False, "why": "sg", "dvol": dvol}
    for tol in (0.01, 0.1):                                        # a relaxed structure of ours; the looser one is the Materials Project's own
        if tol not in seen:
            seen[tol] = _symmetry(ours, tol)
        (a, pa), (b, pb) = seen[tol], _symmetry(other, tol)
        if a is None or b is None or int(b.number) not in (int(a.number), _MIRROR.get(int(a.number))):
            continue
        if _orbits(a, pa) != _orbits(b, pb):
            out["why"] = "sites"
            continue
        la, lb = (abs(np.linalg.det(p[0]) / len(p[2])) ** (1.0 / 3.0) for p in (pa, pb))
        if int(a.number) > 15:                                     # a, b, c of the standard conventional cell at equal volume
            from ase.geometry import cell_to_cellpar
            ca, cb = (cell_to_cellpar(np.linalg.inv(np.asarray(ds.transformation_matrix, float)).T @ np.asarray(x[0], float)) for ds, x in ((a, pa), (b, pb)))
            x, y = np.array(ca[:3]) / la, np.array(cb[:3]) / lb
            if int(a.number) <= 74:                                # the order of the axes may differ between two settings
                x, y = np.sort(x), np.sort(y)
            if np.abs(x / y - 1.0).max() > 0.05:
                out["why"] = "cell"
                continue
        from scipy.optimize import linear_sum_assignment
        da, db = _distances(pa[0], pa[1], pa[2], la), _distances(pb[0], pb[1], pb[2], lb)
        cost = np.abs(da[:, None] - db[None]).max(axis=(2, 3)) + 10.0 * (np.asarray(pa[2])[:, None] != np.asarray(pb[2])[None])
        r, c = linear_sum_assignment(cost)
        if cost[r, c].max() > SAME_DISTANCE:
            out["why"] = "distances"
            continue
        out.update(same=abs(dvol) <= MAX_DVOL, why="" if abs(dvol) <= MAX_DVOL else "volume")
        return out
    return out


# ------------------------------------------------------------------------------------------------ the elastic matrix along the same axes
def to_our_axes(c_ieee, ours: dict, operations_of=None):
    """The Materials Project's matrix (IEEE axes) along the axes of our result ``ours``: (matrix or None, why not).

    IEEE 176 as the Materials Project applies it: cubic, tetragonal, hexagonal and trigonal crystals x along a, z along c, as in our result;
    an orthorhombic crystal z along the shortest, x along the middle and y along the longest edge, so its axes are exchanged here. In the monoclinic and the
    triclinic system the cell itself can be chosen in several ways: no comparison there. What is left free by the convention (the sign of C14 and C15
    of a trigonal, of C16 of a tetragonal crystal) is taken as in our result. A matrix that does not have the symmetry of our crystal in these axes is refused."""
    from services.calculators.mlip_worker import rotate_stiffness
    system = ours.get("c_axes_system")
    if ours.get("c_axes") != "crystal" or system not in INDEPENDENT:
        return None, "system"
    C, own = np.asarray(c_ieee, float), np.asarray(ours["c_gpa"], float)
    if C.shape != (6, 6) or not np.isfinite(C).all():
        return None, "matrix"
    if system == "orthorhombic":
        edge = np.asarray(ours["c_axes_cell"][:3], float)
        order = np.argsort(edge)                                   # shortest, middle, longest
        if min(np.diff(edge[order]) / edge[order][:2]) < 0.02:      # two edges almost equal: which is which cannot be told
            return None, "edges"
        R = np.zeros((3, 3))                                       # rows: our x, y, z in the IEEE axes
        for ieee_axis, our_axis in ((2, order[0]), (0, order[1]), (1, order[2])):
            R[our_axis, ieee_axis] = 1.0
        C = rotate_stiffness(C, R * np.linalg.det(R))
    big = float(np.abs(C).max())

    def symmetric(m):
        return all(np.abs(rotate_stiffness(m, op) - m).max() <= max(6.0, 0.05 * big) for op in operations_of or ())
    ways = [C]
    if system == "tetragonal" and not symmetric(C):                # entries made with an older pymatgen: with c < a the fourfold axis was left along x
        P = np.eye(3)[[1, 2, 0]]
        ways = [rotate_stiffness(C, P), rotate_stiffness(C, P @ P)]
    turn = {"trigonal": np.diag([-1.0, -1.0, 1.0]), "tetragonal": np.diag([1.0, -1.0, -1.0])}.get(system)
    if turn is not None:
        ways += [rotate_stiffness(m, turn) for m in ways]
    ways = [m for m in ways if symmetric(m)]
    return (min(ways, key=lambda m: float(np.abs(m - own).sum())), "") if ways else (None, "matrix")


def point_group(atoms) -> list:
    """The rotations of the crystal along the axes of its elastic result (Cartesian)."""
    from services.calculators.mlip_worker import crystal_axes
    ax = crystal_axes(atoms)
    if ax is None:
        return []
    M, R = atoms.cell.array.T, np.asarray(ax["rotation"], float)
    return [R @ M @ w @ np.linalg.inv(M) @ R.T for w in ax["operations"]]


# ------------------------------------------------------------------------------------------------ fetching
def _base(endpoint: str) -> str:
    return re.sub(r"materials/summary/?$", "", endpoint)


def _answer(url: str, key: str) -> dict:
    try:
        return mp_refs._get(url, key)
    except ValueError:
        raise MPError("the answer could not be read") from None


def _number(x):
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None


def _moduli(doc: dict) -> dict:
    out = {}
    for name, short in (("bulk_modulus", "k"), ("shear_modulus", "g")):
        m = doc.get(name)
        for avg, tail in (("voigt", "voigt"), ("reuss", "reuss"), ("vrh", "hill")):
            out[f"{short}_{tail}_gpa"] = _number(m.get(avg)) if isinstance(m, dict) else None
    return out


def _record_fault(doc: dict, m: dict) -> str:
    """Why an elastic entry cannot be used; "" when it can."""
    if m["k_hill_gpa"] is None or m["g_hill_gpa"] is None:
        return "no_data"
    if doc.get("deprecated") or str(doc.get("state") or "successful").lower().split(".")[-1] not in ("successful", "success"):
        return "deprecated"
    if not (0 < m["k_hill_gpa"] <= MAX_MODULUS and 0 < m["g_hill_gpa"] <= MAX_MODULUS):
        return "range"
    for s in "kg":
        v, r, h = (m[f"{s}_{x}_gpa"] for x in ("voigt", "reuss", "hill"))
        if v is not None and r is not None and not (r - 0.5 <= h <= v + 0.5):
            return "range"
    c = (doc.get("elastic_tensor") or {}).get("ieee_format")
    if c is not None and np.shape(c) == (6, 6) and np.linalg.eigvalsh((np.asarray(c, float) + np.asarray(c, float).T) / 2).min() <= -1.0:      # whole GPa in the database
        return "unstable"
    return ""


def fetch(results: dict, key: str, endpoint: str = mp_refs.ENDPOINT) -> dict:
    """What the Materials Project says about the crystal of an elastic step (results of step "elastic", 3D). See ``status``:

    "ok" the same crystal with elastic data; "no_data" the same crystal, no elastic data in the database; "bad" its entry is marked as faulty or
    impossible (``fault``); "no_match" other crystals of this formula only; "none" nothing with this formula."""
    from services.calculators.mlip_worker import elastic_engineering
    if not key.strip():
        raise MPError("no API key")
    ours = atoms_of(results)
    if ours is None:
        raise MPError("no structure")
    try:
        import spglib  # noqa: F401
    except ImportError:
        raise MPError("spglib is missing") from None
    key, formula = key.strip(), formula_of(ours)
    docs, skip = [], 0
    while True:
        q = {"formula": formula, "_fields": FIELDS, "_limit": 100, "_skip": skip}
        batch = _answer(endpoint + "?" + urllib.parse.urlencode(q), key).get("data") or []
        docs += batch
        if len(batch) < 100 or skip >= 900:
            break
        skip += 100
    found, seen = [], {}
    for d in docs:
        try:
            a = mp_refs.structure_from_dict(d["structure"])
            c = compare_crystals(ours, a, seen)
        except Exception:                                          # an entry that cannot be read is no match
            continue
        found.append(dict(id=str(d.get("material_id")), formula=str(d.get("formula_pretty") or formula), space_group=str((d.get("symmetry") or {}).get("symbol") or ""), natoms=len(a),
                          e_hull=_number(d.get("energy_above_hull")), dvol=round(c["dvol"], 4), same=c["same"], why=c["why"], gone=bool(d.get("deprecated")), _atoms=a))
    found.sort(key=lambda x: (not x["same"], x["gone"], x["e_hull"] if x["e_hull"] is not None else 9e9))
    out = dict(schema=1, fetched=f"{_dt.datetime.now():%Y-%m-%d %H:%M}", formula=formula, status="none" if not found else "no_match", db_version=_db_version(endpoint, key), entries=[])
    same = [x for x in found if x["same"]]
    elastic: dict[str, dict] = {}
    if same:
        q = {"material_ids": ",".join(x["id"] for x in same[:20]), "_fields": ELASTIC_FIELDS, "_limit": 100}
        for d in _answer(_base(endpoint) + "materials/elasticity/?" + urllib.parse.urlencode(q), key).get("data") or []:
            elastic.setdefault(str(d.get("material_id")), d)
        out["status"] = "no_data"
    best = None
    for x in same:                                                 # the most stable entry with usable elastic data
        doc = elastic.get(x["id"])
        if doc is None:
            continue
        m = _moduli(doc)
        fault = _record_fault(doc, m)
        x["elastic"] = not fault
        if fault and fault != "no_data" and out["status"] == "no_data":
            out.update(status="bad", fault=fault, match=x["id"], bad_moduli=m)
        if not fault and best is None:
            best = (x, doc, m)
    if best:
        x, doc, m = best
        a = x["_atoms"]
        out.pop("fault", None), out.pop("bad_moduli", None)
        k, g = m["k_hill_gpa"], m["g_hill_gpa"]
        out.update(status="ok", match=x["id"], moduli=m, young_gpa=round(9 * k * g / (3 * k + g), 2), poisson=round((3 * k - 2 * g) / (2 * (3 * k + g)), 4), pugh_ratio=round(k / g, 3),
                   engineering=elastic_engineering(k, g, float(a.get_masses().sum()), float(a.get_volume()), len(a)), warnings=[str(w) for w in doc.get("warnings") or []][:6])
        c = (doc.get("elastic_tensor") or {}).get("ieee_format")
        if c is None:
            out["c_why"] = "matrix"
        else:
            C, why = to_our_axes(c, results, point_group(ours))
            out["c_ieee_gpa"] = c
            if C is None:
                out["c_why"] = why
            else:
                out["c_gpa"] = np.round(C, 1).tolist()
    elif same:
        out.setdefault("match", same[0]["id"])
    out["entries"] = [{k: v for k, v in x.items() if k != "_atoms"} for x in found[:40]]
    out["n_entries"] = len(found)
    return out


def _db_version(endpoint: str, key: str) -> str:
    """The version of the database, which the Materials Project asks to be cited; "" when it does not say."""
    try:
        v = mp_refs._get(_base(endpoint) + "heartbeat", key).get("db_version")
        return str(v).replace("_", ".") if v else ""
    except Exception:
        return ""


# ------------------------------------------------------------------------------------------------ keeping, showing
def file_of(step: dict) -> Path | None:
    """Where the answer is kept: in the folder of the step."""
    f = next((x for x in step.get("files") or []), None)
    return Path(f).parent / FILE if f else None


def load(step: dict) -> dict | None:
    f = file_of(step)
    try:
        d = json.loads(f.read_text(encoding="utf-8")) if f else None
        return d if isinstance(d, dict) and d.get("schema") == 1 else None
    except (OSError, ValueError):
        return None


def save(step: dict, found: dict) -> bool:
    f = file_of(step)
    try:
        f.write_text(json.dumps(found, ensure_ascii=False, indent=1), encoding="utf-8")
        return True
    except (OSError, AttributeError):
        return False


def rows(results: dict, found: dict | None = None) -> list[tuple[str, str, float | None, float | None, float | None, int]]:
    """[(text key, unit, ours, theirs, difference in %, decimals)]: the engineering summary with the Materials Project's column. E, ν and K/G of an entry come from
    its K and G, density, velocities, Debye temperature and hardness from its K, G and structure with the same formulas as ours."""
    g = results.get("engineering") or {}
    ok = bool(found) and found.get("status") == "ok"
    m, e = (found["moduli"], found.get("engineering") or {}) if ok else ({}, {})
    table = [("en_k", "GPa", results.get("k_hill_gpa"), m.get("k_hill_gpa"), 1), ("en_g", "GPa", results.get("g_hill_gpa"), m.get("g_hill_gpa"), 1),
             ("en_e", "GPa", results.get("young_gpa"), found.get("young_gpa") if ok else None, 1), ("en_nu", "", results.get("poisson"), found.get("poisson") if ok else None, 3),
             ("en_pugh", "", results.get("pugh_ratio"), found.get("pugh_ratio") if ok else None, 2), ("en_rho", "g/cm³", g.get("density_g_cm3"), e.get("density_g_cm3"), 3),
             ("en_vl", "m/s", g.get("v_long_m_s"), e.get("v_long_m_s"), 0), ("en_vt", "m/s", g.get("v_trans_m_s"), e.get("v_trans_m_s"), 0), ("en_vm", "m/s", g.get("v_mean_m_s"), e.get("v_mean_m_s"), 0),
             ("en_theta", "K", g.get("debye_k"), e.get("debye_k"), 0), ("en_chen", "GPa", g.get("hardness_chen_gpa"), e.get("hardness_chen_gpa"), 1), ("en_tian", "GPa", g.get("hardness_tian_gpa"), e.get("hardness_tian_gpa"), 1)]
    return [(k, u, a, b, percent(a, b), nd) for k, u, a, b, nd in table]


def percent(ours, theirs) -> float | None:
    """Ours minus theirs, in % of theirs."""
    return None if ours is None or theirs is None or abs(theirs) < 1e-9 else 100.0 * (ours - theirs) / theirs


def constants(results: dict, found: dict | None) -> list[tuple[str, float, float, float | None]]:
    """[(C11, ours, theirs, difference in %)]: the independent constants of the crystal system, along the same axes."""
    if not found or not found.get("c_gpa"):
        return []
    A, B = np.asarray(results["c_gpa"], float), np.asarray(found["c_gpa"], float)
    out = []
    for name in INDEPENDENT[results["c_axes_system"]]:
        i, j = int(name[0]) - 1, int(name[1]) - 1
        if name in ("14", "15", "16") and max(abs(A[i, j]), abs(B[i, j])) < 1.0:
            continue
        out.append((f"C{name}", float(A[i, j]), float(B[i, j]), percent(float(A[i, j]), float(B[i, j])) if abs(B[i, j]) >= 1.0 else None))
    return out
