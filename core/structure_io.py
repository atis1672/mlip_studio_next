from collections import Counter
from pathlib import Path
from ase.data import atomic_masses
from ase.io import read

def load_first_structure(file_path: str | Path):
    p = Path(file_path)
    if not p.exists():
        raise FileNotFoundError(f"Structure file not found: {p}")
    atoms = read(str(p))
    if isinstance(atoms, list):
        if not atoms:
            raise ValueError("Empty structure list.")
        atoms = atoms[0]
    return atoms

def summarize_structure(atoms, file_path: str | Path | None = None) -> dict:
    if atoms is None or len(atoms) == 0:
        return {
            "name": Path(file_path).name if file_path else "-",
            "formula": "-",
            "natoms": 0,
            "elements": "-",
            "volume_a3": 0.0,
            "density_gcm3": None,
        }
    counts = Counter(atoms.get_chemical_symbols())
    elements_str = ", ".join(f"{sym} x{cnt}" for sym, cnt in counts.items())
    vol = float(atoms.get_volume())
    mass_u = sum(float(atomic_masses[z]) for z in atoms.get_atomic_numbers())
    density = (mass_u * 1.66053906660) / vol if vol > 1e-12 else None
    return {
        "name": Path(file_path).name if file_path else "Atoms",
        "formula": atoms.get_chemical_formula(),
        "natoms": len(atoms),
        "elements": elements_str,
        "volume_a3": vol,
        "density_gcm3": density,
    }
