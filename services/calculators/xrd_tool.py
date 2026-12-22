"""Powder X-ray pattern of one structure with pymatgen's XRDCalculator (plan stage 31).

A standalone script like mlip_worker.py: it is run with the Python of a model environment that has pymatgen (the
interface itself does not need it). Usage:  python xrd_tool.py spec.json out.json
spec: {"structure": path, "wavelength": "CuKa" or a number in Å, "two_theta": [min, max], "symprec": 0.01}
out:  {"ok": true, "two_theta": [...], "intensity": [...] (largest = 100), "hkl": ["(1 1 1)", ...], "d": [...],
       "multiplicity": [...], "wavelength_a": 1.54184, "formula": "...", "spacegroup": "..."} or {"ok": false, "error": "..."}
"""
import json
import sys


def pattern(spec):
    from ase.io import read
    from pymatgen.analysis.diffraction.xrd import XRDCalculator, WAVELENGTHS
    from pymatgen.io.ase import AseAtomsAdaptor
    from pymatgen.symmetry.analyzer import SpacegroupAnalyzer

    atoms = read(spec["structure"])
    if not atoms.pbc.all() or atoms.cell.volume < 1e-6:
        raise ValueError("a powder pattern needs a periodic crystal (a cell in all three directions)")
    st = AseAtomsAdaptor.get_structure(atoms)
    wl = spec.get("wavelength", "CuKa")
    try:
        wl = float(wl)
    except (TypeError, ValueError):
        pass
    calc = XRDCalculator(wavelength=wl, symprec=float(spec.get("symprec", 0.01)))
    lo, hi = spec.get("two_theta") or (5.0, 90.0)
    p = calc.get_pattern(st, scaled=True, two_theta_range=(float(lo), float(hi)))
    hkls, mult = [], []
    for fam in p.hkls:
        hkls.append(" / ".join("(" + " ".join(str(int(i)) for i in h["hkl"]) + ")" for h in fam[:3]))
        mult.append(int(sum(h.get("multiplicity", 1) for h in fam)))
    try:
        sg = SpacegroupAnalyzer(st, symprec=float(spec.get("symprec", 0.01))).get_space_group_symbol()
    except Exception:
        sg = ""
    return {"ok": True, "two_theta": [float(x) for x in p.x], "intensity": [float(y) for y in p.y], "hkl": hkls,
            "d": [float(d) for d in p.d_hkls], "multiplicity": mult,
            "wavelength_a": float(wl if isinstance(wl, float) else WAVELENGTHS[wl]),
            "formula": st.composition.reduced_formula, "spacegroup": sg, "natoms": len(st)}


def main(argv):
    spec = json.loads(open(argv[1], encoding="utf-8").read())
    try:
        out = pattern(spec)
    except Exception as exc:
        out = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    with open(argv[2], "w", encoding="utf-8") as f:
        json.dump(out, f)
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):                                # a Windows console (cp1254) cannot show R̂ or ≈: "?" instead of a failed step
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(errors="replace") if _s.isatty() else _s.reconfigure(encoding="utf-8", errors="replace")     # a pipe or a log file: UTF-8, as the program reads it
    sys.exit(main(sys.argv))
