"""``"MLIP Workbench (console)" --bundletest``: do the compiled libraries inside the built program really run? A module can be in the
package and still fail to load because a DLL beside it was left out, so each library does a small piece of real work here."""
from __future__ import annotations

import tempfile
import traceback
from pathlib import Path


def _spglib() -> None:
    from core.structure import crystal as cr
    e = cr.EXAMPLES[0]
    c = cr.build(cr.example_setting(e), e.cell, [cr.Site(el, *[cr.number(q) for q in xyz]) for el, *xyz in e.sites])
    assert cr.found_group(c.atoms)[1] == c.setting.number


def _rdkit() -> None:
    from core.structure import molecule as mo
    s = mo.Sketch()
    s.add_piece("benzene")
    s.add_piece("cooh", atom=0)
    s.tidy()
    m = mo.to_3d(mo.check(s))
    assert len(m.atoms) == 15 and m.field == "MMFF94" and m.converged
    assert mo.to_3d(mo.check(mo.from_smiles("O=C=O"))).field == "G2"          # ASE's data file of the G2 set is in the package
    p = mo.save(mo.in_box(m.atoms), tempfile.mkdtemp(prefix="bundletest_"), "benzoic")
    from ase.io import read
    assert len(read(str(p))) == 15
    Path(p).unlink()


def run() -> int:
    bad = 0
    for name, fn in (("spglib (Crystal Builder)", _spglib), ("RDKit (Molecule Sketcher)", _rdkit)):
        try:
            fn()
            print("PASS", name)
        except Exception:
            bad += 1
            print("FAIL", name)
            traceback.print_exc()
    return 1 if bad else 0
