"""Compare two periodic structures: a reference (for example a VASP result) and a test (for example an MLIP result).

What it reports
  * cell lengths, angles and volume of both, with the difference;
  * a PBC-aware displacement RMSD of the atoms (overall translation removed);
  * bond lengths per element pair (for example Ti-O, C-N, O-H), measured on the SAME bonds in both structures.

Bonds are found in the reference structure (covalent radii x ``cutoff_scale``) and then followed by atom number and
periodic image, so a bond is never swapped for another one in the test structure.

The two structures must list the same atoms in the same order (this is what an optimisation keeps). If only the order
differs, ``match_order=True`` pairs atoms of each element by minimum-image distance. This is a convenience; check the
result when you use it. Nothing here needs a GUI or a model.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from ase import Atoms
from ase.data import covalent_radii
from ase.io import read
from ase.neighborlist import neighbor_list


class GeometryCompareError(ValueError):
    """Why two structures cannot be compared. ``code`` and ``values`` let ``error_text`` say it in Turkish or English."""

    def __init__(self, message: str, code: str = "", **values):
        super().__init__(message)
        self.code, self.values = code, values


# Errors and report notes in both languages; the English text is also the exception message (``str(exc)``).
_TEXTS = {
    "atoms_differ": ("İki yapıda aynı atomlar yok.", "The two structures do not contain the same atoms."),
    "count": ("Atom sayıları farklı: referans {ref}, test {test}.", "Different atom counts: reference {ref}, test {test}."),
    "cell": ("İki yapının da tam periyodik hücresi olmalı.", "Both structures need a full periodic cell."),
    "order": ("Atom sırası iki yapıda farklı. Atomları konumdan eşlemek için pencerede \"Atom sırası farklıysa sırayı "
              "konumdan eşle\" kutusunu işaretleyin (komut satırında --match-order).",
              "The atom order differs between the two structures. To pair atoms by position, tick \"If the atom order "
              "differs, pair atoms by position\" in the window (command line: --match-order)."),
    "paired": ("Atom sırası farklıydı; atomlar konumdan eşlendi. Eşlemeyi kontrol edin.",
               "Atoms were paired by position (the order differed); check the pairing."),
    "no_bonds": ("Bu eşikle referans yapıda bağ bulunamadı.", "No bonds were found in the reference structure with this cutoff."),
}


def _text(code: str, lang: str = "en", **values) -> str:
    tr, en = _TEXTS[code]
    return (tr if lang == "tr" else en).format(**values)


def _error(code: str, **values) -> GeometryCompareError:
    return GeometryCompareError(_text(code, "en", **values), code, **values)


def error_text(exc: Exception, lang: str = "en") -> str:
    """The message of a comparison error in Turkish (``tr``) or English; other errors keep their own text."""
    code = getattr(exc, "code", "")
    return _text(code, lang, **getattr(exc, "values", {})) if code in _TEXTS else str(exc)


def _cell_params(atoms: Atoms) -> dict:
    a, b, c, al, be, ga = atoms.cell.cellpar()
    return {"a": a, "b": b, "c": c, "alpha": al, "beta": be, "gamma": ga, "volume": atoms.get_volume()}


def _min_image(delta_frac: np.ndarray) -> np.ndarray:
    return delta_frac - np.round(delta_frac)


def match_atom_order(ref: Atoms, test: Atoms) -> np.ndarray:
    """Return ``perm`` such that ``test[perm]`` lines up with ``ref`` (same element, nearest by minimum image)."""
    from scipy.optimize import linear_sum_assignment
    if sorted(ref.get_chemical_symbols()) != sorted(test.get_chemical_symbols()):
        raise _error("atoms_differ")
    fr, ft = ref.get_scaled_positions(wrap=True), test.get_scaled_positions(wrap=True)
    sr, st = np.array(ref.get_chemical_symbols()), np.array(test.get_chemical_symbols())
    perm = np.empty(len(ref), dtype=int)
    for el in sorted(set(sr)):
        ir, it = np.where(sr == el)[0], np.where(st == el)[0]
        d = _min_image(fr[ir][:, None, :] - ft[it][None, :, :]) @ ref.cell.array
        cost = np.linalg.norm(d, axis=2)
        rows, cols = linear_sum_assignment(cost)
        perm[ir[rows]] = it[cols]
    return perm


def compare_structures(ref: Atoms, test: Atoms, cutoff_scale: float = 1.25, match_order: bool = False) -> dict:
    """Compare ``test`` with ``ref``. Differences are always test minus reference."""
    if len(ref) != len(test):
        raise _error("count", ref=len(ref), test=len(test))
    if not (ref.pbc.all() and test.pbc.all()) or ref.cell.rank < 3 or test.cell.rank < 3:
        raise _error("cell")
    notes = []
    if ref.get_chemical_symbols() != test.get_chemical_symbols():
        if not match_order:
            raise _error("order")
        perm = match_atom_order(ref, test)
        test = test[perm]
        notes.append(_text("paired"))

    cr, ct = _cell_params(ref), _cell_params(test)
    cell = {k: {"ref": cr[k], "test": ct[k], "diff": ct[k] - cr[k],
                "pct": 100.0 * (ct[k] - cr[k]) / cr[k] if cr[k] else float("nan")} for k in cr}

    # displacement in the reference cell, overall translation removed
    d_frac = _min_image(test.get_scaled_positions(wrap=False) - ref.get_scaled_positions(wrap=False))
    disp = d_frac @ ref.cell.array
    disp -= disp.mean(axis=0)
    norms = np.linalg.norm(disp, axis=1)
    sym = np.array(ref.get_chemical_symbols())
    per_el = {el: float(np.sqrt(np.mean(norms[sym == el] ** 2))) for el in sorted(set(sym))}
    disp_out = {"rmsd": float(np.sqrt(np.mean(norms ** 2))), "max": float(norms.max()),
                "max_atom": int(norms.argmax()), "max_symbol": str(sym[norms.argmax()]), "per_element_rmsd": per_el}

    # same bonds in both structures
    cut = covalent_radii[ref.numbers] * cutoff_scale
    i, j, S = neighbor_list("ijS", ref, cut)
    keep = i < j
    keep |= (i == j)  # self-image bonds cannot occur with sensible cutoffs, kept for completeness
    i, j, S = i[keep], j[keep], S[keep]
    # put every test atom in the same periodic image as its reference atom, so the bond follows the SAME bond
    f_ref = ref.get_scaled_positions(wrap=False)
    f_aligned = f_ref + _min_image(test.get_scaled_positions(wrap=False) - f_ref)
    pr, pt = ref.get_positions(), f_aligned @ test.cell.array
    d_ref = np.linalg.norm(pr[j] + S @ ref.cell.array - pr[i], axis=1)
    d_test = np.linalg.norm(pt[j] + S @ test.cell.array - pt[i], axis=1)
    pair_names = np.array(["-".join(sorted((sym[a], sym[b]))) for a, b in zip(i, j)])
    bonds = {}
    for name in sorted(str(x) for x in set(pair_names)):
        m = pair_names == name
        diff = d_test[m] - d_ref[m]
        bonds[name] = {"n": int(m.sum()), "ref_mean": float(d_ref[m].mean()), "test_mean": float(d_test[m].mean()),
                       "mean_diff": float(diff.mean()), "rms_diff": float(np.sqrt(np.mean(diff ** 2))),
                       "max_abs_diff": float(np.abs(diff).max())}
    if not bonds:
        notes.append(_text("no_bonds"))
    return {"n_atoms": len(ref), "formula": ref.get_chemical_formula(), "cell": cell, "displacement": disp_out,
            "bonds": bonds, "cutoff_scale": cutoff_scale, "notes": notes}


def format_report(res: dict, ref_name: str = "reference", test_name: str = "test", lang: str = "en") -> str:
    tr = lang == "tr"
    L = {
        "title": "Geometri karşılaştırması" if tr else "Geometry comparison",
        "cell": "Hücre" if tr else "Cell",
        "vol": "hacim" if tr else "volume",
        "disp": "Atom yer değiştirmesi (öteleme çıkarıldı)" if tr else "Atom displacement (translation removed)",
        "bonds": "Bağ uzunlukları (aynı bağlar iki yapıda)" if tr else "Bond lengths (the same bonds in both)",
        "diff": "fark" if tr else "diff", "pair": "çift" if tr else "pair",
        "maxat": "en büyük" if tr else "largest",
    }
    out = [f"# {L['title']}", "", f"- {'Referans' if tr else 'Reference'}: {ref_name}",
           f"- {'Test'}: {test_name}", f"- {'Atom sayısı' if tr else 'Atoms'}: {res['n_atoms']} ({res['formula']})", "",
           f"## {L['cell']}", "", f"| | {ref_name} | {test_name} | {L['diff']} | % |", "|---|---|---|---|---|"]
    for k, unit in (("a", "Å"), ("b", "Å"), ("c", "Å"), ("alpha", "°"), ("beta", "°"), ("gamma", "°"), ("volume", "Å³")):
        v = res["cell"][k]
        label = L["vol"] if k == "volume" else k
        out.append(f"| {label} ({unit}) | {v['ref']:.4f} | {v['test']:.4f} | {v['diff']:+.4f} | {v['pct']:+.2f} |")
    d = res["displacement"]
    out += ["", f"## {L['disp']}", "",
            f"- RMSD: {d['rmsd']:.4f} Å", f"- {L['maxat']}: {d['max']:.4f} Å ({d['max_symbol']}, atom {d['max_atom'] + 1})"]
    out += [f"- RMSD {el}: {v:.4f} Å" for el, v in d["per_element_rmsd"].items()]
    out += ["", f"## {L['bonds']}", "",
            f"| {L['pair']} | n | {ref_name} (Å) | {test_name} (Å) | {'ort. fark' if tr else 'mean diff'} (Å) | RMS (Å) | max |Δ| (Å) |",
            "|---|---|---|---|---|---|---|"]
    for name, b in res["bonds"].items():
        out.append(f"| {name} | {b['n']} | {b['ref_mean']:.4f} | {b['test_mean']:.4f} | {b['mean_diff']:+.4f} | "
                   f"{b['rms_diff']:.4f} | {b['max_abs_diff']:.4f} |")
    out += ["", f"{'Bağ eşiği' if tr else 'Bond cutoff'}: {res['cutoff_scale']} × {'kovalent yarıçap toplamı' if tr else 'sum of covalent radii'}."]
    en_to_code = {_TEXTS[c][1]: c for c in _TEXTS}            # notes are stored in English; show them in the report's language
    out += [f"\n> {_text(en_to_code[n], lang) if n in en_to_code else n}" for n in res["notes"]]
    from services.i18n.decimals import shown
    out = [shown(x, lang) for x in out]
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    import argparse
    p = argparse.ArgumentParser(description="Compare a reference structure with a test structure (periodic).")
    p.add_argument("reference"); p.add_argument("test")
    p.add_argument("-o", "--out", help="write the Markdown report here")
    p.add_argument("--lang", choices=("tr", "en"), default="tr")
    p.add_argument("--match-order", action="store_true", help="pair atoms by position if the order differs")
    p.add_argument("--cutoff-scale", type=float, default=1.25)
    a = p.parse_args(argv)
    try:
        res = compare_structures(read(a.reference), read(a.test), a.cutoff_scale, a.match_order)
    except GeometryCompareError as e:
        _print_safe(("HATA: " if a.lang == "tr" else "ERROR: ") + error_text(e, a.lang)); return 2
    text = format_report(res, Path(a.reference).name, Path(a.test).name, a.lang)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    _print_safe(text)
    return 0


def _print_safe(text: str) -> None:
    """Print to a console that may not take every character (Windows cp1254/cp1252 when the output is piped):
    characters such as Δ or Å are replaced there instead of stopping the program. The -o file is always UTF-8."""
    try:
        print(text)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "ascii"
        sys.stdout.write(text.encode(enc, errors="replace").decode(enc) + "\n")


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):                                # a Windows console (cp1254) cannot show R̂ or ≈: "?" instead of a failed step
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(errors="replace")
    sys.exit(main())
