"""Molecule sketcher: a drawing of atoms and bonds (or a SMILES line) becomes a 3D molecule, and the molecule is put into an
empty box, onto a surface or into the void of a crystal.

``Sketch`` is the drawing: atoms with 2D positions, bonds with an order, undo. RDKit (BSD-3-Clause) checks the valences, adds the
hydrogens, reads SMILES, lays rings out and makes the 3D geometry (ETKDG distance geometry, then the MMFF94 force field; UFF where
MMFF94 has no parameters). It is imported only when needed: without it the module still loads and ``MoleculeError("mb_e_rdkit")``
says so. No tkinter here; texts are keys of services.i18n.
"""
from __future__ import annotations

import copy
import itertools
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

BOND = 1.5                      # length of a drawn bond, in the unit of the drawing
MAX_ATOMS = 200                 # with hydrogens
SEED = 7                        # the same drawing gives the same geometry every time
ORDERS = (1, 2, 3, 1.5)         # 1.5: aromatic


class MoleculeError(ValueError):
    """Input that gives no molecule: ``key`` is a text key, ``kw`` its values, ``atoms`` the atoms of the drawing at fault."""

    def __init__(self, key: str, atoms=(), **kw) -> None:
        super().__init__(f"{key} {kw}" if kw else key)
        self.key, self.kw, self.atoms = key, kw, tuple(atoms)


def _rdkit():
    try:
        from rdkit import Chem, rdBase
    except ImportError:
        raise MoleculeError("mb_e_rdkit") from None
    rdBase.DisableLog("rdApp.*")          # its messages go to a console nobody sees; the program words its own
    return Chem


def available() -> bool:
    try:
        _rdkit()
        return True
    except MoleculeError:
        return False


# ------------------------------------------------------------------------------------------------ ready-made pieces
# SMILES with "*" where the piece is bonded to the drawing; without "*" the piece is a whole molecule.
RINGS = {"benzene": "*c1ccccc1", "cyclohexane": "*C1CCCCC1", "cyclopentane": "*C1CCCC1", "pyridine": "*c1ccncc1", "imidazole": "*n1ccnc1",
         "pyrrole": "*n1cccc1", "thiophene": "*c1cccs1", "furan": "*c1ccco1"}
GROUPS = {"cooh": "*C(=O)O", "coo": "*C(=O)[O-]", "nh2": "*N", "oh": "*O", "sh": "*S", "ch3": "*C", "cho": "*C=O", "no2": "*[N+](=O)[O-]", "cn": "*C#N",
          "och3": "*OC", "cf3": "*C(F)(F)F", "vinyl": "*C=C", "ethynyl": "*C#C", "so3h": "*S(=O)(=O)O", "po3h2": "*P(=O)(O)O"}
MOLECULES = {"bdc": "OC(=O)c1ccc(cc1)C(=O)O", "nh2bdc": "Nc1cc(ccc1C(=O)O)C(=O)O", "dobdc": "OC(=O)c1cc(O)c(cc1O)C(=O)O", "btc": "OC(=O)c1cc(cc(c1)C(=O)O)C(=O)O",
             "bpdc": "OC(=O)c1ccc(cc1)c1ccc(cc1)C(=O)O", "mim": "Cc1ncc[nH]1", "water": "O", "co2": "O=C=O", "co": "[C-]#[O+]", "n2": "N#N", "h2": "[H][H]",
             "ch4": "C", "nh3": "N", "ch3oh": "CO", "c2h5oh": "CCO", "hcooh": "OC=O", "acetone": "CC(C)=O", "catechol": "Oc1ccccc1O"}
PIECES = {**RINGS, **GROUPS, **MOLECULES}


# ------------------------------------------------------------------------------------------------ the drawing
@dataclass
class SAtom:
    el: str
    x: float
    y: float
    charge: int = 0
    h: int | None = None        # number of hydrogens; None: filled up to the normal valence


@dataclass
class SBond:
    a: int
    b: int
    order: float = 1
    wedge: int = 0              # 1: towards the viewer, -1: away (seen from atom a)


@dataclass
class Checked:
    """What RDKit says about the drawing."""
    mol: object                 # RDKit molecule, atom i = atom i of the drawing
    hydrogens: list[int]        # added hydrogens per drawn atom
    formula: str
    mass: float
    charge: int
    unpaired: int
    smiles: str
    open_centres: list[int]     # stereocentres whose hand the drawing leaves open


@dataclass
class Sketch:
    atoms: list[SAtom] = field(default_factory=list)
    bonds: list[SBond] = field(default_factory=list)
    _undo: list = field(default_factory=list, repr=False)
    _redo: list = field(default_factory=list, repr=False)

    # -------------------------------------------------------------------------------- undo
    def _state(self):
        return copy.deepcopy((self.atoms, self.bonds))

    def mark(self) -> None:
        """Remember the drawing before a change."""
        self._undo.append(self._state())
        del self._undo[:-100]
        self._redo.clear()

    def undo(self) -> bool:
        if not self._undo:
            return False
        self._redo.append(self._state())
        self.atoms, self.bonds = self._undo.pop()
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        self._undo.append(self._state())
        self.atoms, self.bonds = self._redo.pop()
        return True

    # -------------------------------------------------------------------------------- looking up
    def neighbours(self, i: int) -> list[tuple[int, SBond]]:
        return [(b.b if b.a == i else b.a, b) for b in self.bonds if i in (b.a, b.b)]

    def bond(self, i: int, j: int) -> SBond | None:
        return next((b for b in self.bonds if {b.a, b.b} == {i, j}), None)

    def xy(self) -> np.ndarray:
        return np.array([[a.x, a.y] for a in self.atoms], dtype=float).reshape(-1, 2)

    def fragments(self) -> list[list[int]]:
        left, out = set(range(len(self.atoms))), []
        while left:
            todo, part = [min(left)], set()
            while todo:
                i = todo.pop()
                if i not in part:
                    part.add(i)
                    todo += [j for j, _b in self.neighbours(i)]
            left -= part
            out.append(sorted(part))
        return out

    def free_angle(self, i: int, order: float = 1) -> float:
        """Direction (radians) for a new bond at atom i: 120 degrees from a single neighbour (a zigzag chain), straight on at a
        triple bond, otherwise the middle of the widest gap."""
        p = self.xy()
        nb = [(math.atan2(p[j][1] - p[i][1], p[j][0] - p[i][0]), b.order) for j, b in self.neighbours(i)]
        if not nb:
            return math.radians(30)
        if len(nb) == 1:
            ang, o = nb[0]
            if o == 3 or order == 3 or (o == 2 and order == 2):
                return ang + math.pi
            best, far = ang + 2 * math.pi / 3, -1.0
            for cand in (ang + 2 * math.pi / 3, ang - 2 * math.pi / 3):
                q = p[i] + BOND * np.array([math.cos(cand), math.sin(cand)])
                others = np.delete(p, i, axis=0)
                d = np.linalg.norm(others - q, axis=1)
                score = float(np.sort(d)[: 4].sum()) if len(d) else 0.0
                if score > far + 1e-6:
                    best, far = cand, score
            return best
        a = sorted(x for x, _o in nb)
        gaps = [((a[(k + 1) % len(a)] - a[k]) % (2 * math.pi) or 2 * math.pi, a[k]) for k in range(len(a))]
        g, start = max(gaps)
        return start + g / 2

    # -------------------------------------------------------------------------------- changing
    def add_atom(self, el: str, x: float, y: float) -> int:
        self.mark()
        self.atoms.append(SAtom(el, float(x), float(y)))
        return len(self.atoms) - 1

    def grow(self, i: int, el: str, order: float = 1, angle: float | None = None) -> int:
        """A new atom bonded to atom i."""
        self.mark()
        ang = self.free_angle(i, order) if angle is None else angle
        a = self.atoms[i]
        self.atoms.append(SAtom(el, a.x + BOND * math.cos(ang), a.y + BOND * math.sin(ang)))
        self.bonds.append(SBond(i, len(self.atoms) - 1, order))
        return len(self.atoms) - 1

    def connect(self, i: int, j: int, order: float = 1) -> None:
        if i == j:
            return
        self.mark()
        b = self.bond(i, j)
        if b is None:
            self.bonds.append(SBond(i, j, order))
        else:
            b.order, b.wedge = order, 0

    def click_bond(self, b: SBond, order: float) -> None:
        """The chosen order; a bond that already has it goes on to the next one (single, double, triple, single)."""
        self.mark()
        b.order = {1: 2, 2: 3, 3: 1, 1.5: 1}[b.order] if b.order == order else order
        b.wedge = 0

    def set_wedge(self, b: SBond, wedge: int, start: int | None = None) -> None:
        self.mark()
        if start == b.b:
            b.a, b.b = b.b, b.a
        b.order, b.wedge = 1, wedge

    def set_element(self, i: int, el: str) -> None:
        self.mark()
        self.atoms[i].el, self.atoms[i].charge, self.atoms[i].h = el, 0, None

    def set_charge(self, i: int, charge: int) -> None:
        self.mark()
        self.atoms[i].charge = max(-4, min(4, int(charge)))

    def set_hydrogens(self, i: int, h: int | None) -> None:
        self.mark()
        self.atoms[i].h = h

    def move(self, i: int, x: float, y: float) -> None:
        self.atoms[i].x, self.atoms[i].y = float(x), float(y)

    def delete_atom(self, i: int) -> None:
        self.mark()
        self.bonds = [b for b in self.bonds if i not in (b.a, b.b)]
        del self.atoms[i]
        for b in self.bonds:
            b.a -= b.a > i
            b.b -= b.b > i

    def delete_bond(self, b: SBond) -> None:
        self.mark()
        self.bonds = [x for x in self.bonds if x is not b]

    def clear(self) -> None:
        self.mark()
        self.atoms, self.bonds = [], []

    def _append(self, other: "Sketch", skip: int | None = None) -> dict[int, int]:
        where = {}
        for k, a in enumerate(other.atoms):
            if k != skip:
                where[k] = len(self.atoms)
                self.atoms.append(copy.copy(a))
        self.bonds += [SBond(where[b.a], where[b.b], b.order, b.wedge) for b in other.bonds if skip not in (b.a, b.b)]
        return where

    def add_piece(self, key: str, x: float = 0.0, y: float = 0.0, atom: int | None = None) -> list[int]:
        """A ready-made piece on its own at (x, y), or bonded to an atom of the drawing. Returns the new atoms."""
        s = from_smiles(PIECES[key])
        star = next((k for k, a in enumerate(s.atoms) if a.el == "*"), None)
        p = s.xy()
        if atom is not None and star is None:
            raise MoleculeError("mb_e_whole", atoms=(atom,))
        self.mark()
        if atom is None:
            keep = [k for k in range(len(p)) if k != star]
            move = np.array([x, y]) - (p[keep].min(axis=0) + p[keep].max(axis=0)) / 2
            for a in s.atoms:
                a.x, a.y = a.x + move[0], a.y + move[1]
            return list(self._append(s, skip=star).values())
        root = next(j for j, _b in s.neighbours(star))
        v = p[root] - p[star]
        turn = self.free_angle(atom) - math.atan2(v[1], v[0])
        rot = np.array([[math.cos(turn), -math.sin(turn)], [math.sin(turn), math.cos(turn)]])
        q = (p - p[star]) @ rot.T + np.array([self.atoms[atom].x, self.atoms[atom].y])
        for a, (qx, qy) in zip(s.atoms, q):
            a.x, a.y = float(qx), float(qy)
        where = self._append(s, skip=star)
        self.bonds.append(SBond(atom, where[root], 1))
        return list(where.values())

    def fuse(self, key: str, b: SBond) -> list[int]:
        """A ring that shares the clicked bond (naphthalene from benzene), on the emptier side of it."""
        ring = from_smiles(PIECES[key])
        star = next(k for k, a in enumerate(ring.atoms) if a.el == "*")
        ring.delete_atom(star)
        chem = _rdkit()
        aromatic = "c" in PIECES[key] or "n" in PIECES[key]
        p = ring.xy()
        # the ring's own bond that is laid onto the clicked one: between two carbons
        e = next(x for x in ring.bonds if ring.atoms[x.a].el == ring.atoms[x.b].el == "C")
        i, j = b.a, b.b
        pi, pj = np.array([self.atoms[i].x, self.atoms[i].y]), np.array([self.atoms[j].x, self.atoms[j].y])
        best, room = None, -1.0
        others = np.array([[a.x, a.y] for k, a in enumerate(self.atoms) if k not in (i, j)]).reshape(-1, 2)
        for flip in (1, -1):
            q = (p - p[e.a]) * np.array([1, flip])
            v, w = q[e.b], pj - pi
            turn = math.atan2(w[1], w[0]) - math.atan2(v[1], v[0])
            k = np.linalg.norm(w) / np.linalg.norm(v)
            rot = np.array([[math.cos(turn), -math.sin(turn)], [math.sin(turn), math.cos(turn)]])
            q = k * (q @ rot.T) + pi
            new = np.delete(q, [e.a, e.b], axis=0)
            d = float(np.min(np.linalg.norm(others[:, None] - new[None], axis=2))) if len(others) else 1.0
            if d > room + 1e-6:
                best, room = q, d
        before = self._state()
        old_aromatic = []
        if aromatic:
            try:
                m = check(self).mol
                old_aromatic = [k for k, x in enumerate(self.bonds) if m.GetBondBetweenAtoms(x.a, x.b).GetIsAromatic()]
            except MoleculeError:
                pass
        self.mark()
        for k in old_aromatic:
            self.bonds[k].order = 1.5
        where = {e.a: i, e.b: j}
        for k, a in enumerate(ring.atoms):
            if k not in where:
                where[k] = len(self.atoms)
                self.atoms.append(SAtom(a.el, float(best[k][0]), float(best[k][1]), a.charge, a.h))
        for x in ring.bonds:
            if x is not e:
                self.bonds.append(SBond(where[x.a], where[x.b], 1.5 if aromatic else x.order))
        if aromatic:
            b2 = self.bond(i, j)
            b2.order, b2.wedge = 1.5, 0
            try:
                m = chem.Mol(check(self, whole=False).mol)
                chem.Kekulize(m, clearAromaticFlags=True)
                for x in self.bonds:                          # back to single and double bonds, so it can be drawn on
                    x.order = {chem.BondType.SINGLE: 1, chem.BondType.DOUBLE: 2, chem.BondType.TRIPLE: 3}.get(m.GetBondBetweenAtoms(x.a, x.b).GetBondType(), 1.5)
            except MoleculeError:
                self.atoms, self.bonds = before
                self._undo.pop()
                raise MoleculeError("mb_e_fuse", atoms=(i, j)) from None
        return [v for k, v in where.items() if k not in (e.a, e.b)]

    def tidy(self) -> None:
        """Lay the drawing out again: even bond lengths and angles, the same molecule."""
        if not self.atoms:
            return
        chem = _rdkit()
        from rdkit.Chem import rdDepictor
        m = chem.Mol(check(self, whole=False).mol)
        mid = self.xy().mean(axis=0)
        rdDepictor.Compute2DCoords(m)
        rdDepictor.StraightenDepiction(m)
        self.mark()
        p = m.GetConformer().GetPositions()[:, :2]
        p += mid - p.mean(axis=0)
        for a, (x, y) in zip(self.atoms, p):
            a.x, a.y = float(x), float(y)
        _take_wedges(self, m)


def _take_wedges(s: Sketch, m) -> None:
    chem = _rdkit()
    chem.WedgeMolBonds(m, m.GetConformer())
    for b in s.bonds:
        x = m.GetBondBetweenAtoms(b.a, b.b)
        b.wedge = {chem.BondDir.BEGINWEDGE: 1, chem.BondDir.BEGINDASH: -1}.get(x.GetBondDir(), 0)
        if b.wedge:
            b.a, b.b = x.GetBeginAtomIdx(), x.GetEndAtomIdx()


def from_smiles(text: str) -> Sketch:
    """The drawing of a SMILES line, with its stereo centres as wedges."""
    chem = _rdkit()
    from rdkit.Chem import rdDepictor
    text = str(text).strip()
    if not text:
        raise MoleculeError("mb_e_smiles_empty")
    m = chem.MolFromSmiles(text.split()[0], sanitize=False)
    if m is None:
        raise MoleculeError("mb_e_smiles", s=text.split()[0][:60])
    try:
        chem.SanitizeMol(m)
        chem.AssignStereochemistry(m, cleanIt=True, force=True)
    except Exception:
        raise MoleculeError("mb_e_smiles_valence", s=text.split()[0][:60]) from None
    if m.GetNumAtoms() > MAX_ATOMS:
        raise MoleculeError("mb_e_big", n=m.GetNumAtoms(), m=MAX_ATOMS)
    want = [a.GetTotalNumHs() for a in m.GetAtoms()]
    chem.Kekulize(m, clearAromaticFlags=True)
    rdDepictor.Compute2DCoords(m)
    rdDepictor.StraightenDepiction(m)
    p = m.GetConformer().GetPositions()
    s = Sketch([SAtom(a.GetSymbol(), float(x), float(y), a.GetFormalCharge()) for a, (x, y, _z) in zip(m.GetAtoms(), p)],
               [SBond(b.GetBeginAtomIdx(), b.GetEndAtomIdx(), float(b.GetBondTypeAsDouble())) for b in m.GetBonds()])
    for b in s.bonds:
        b.order = int(b.order) if b.order != 1.5 else 1.5
    _take_wedges(s, m)
    if any(a.GetSymbol() == "*" for a in m.GetAtoms()) and len(s.atoms) > 1:
        return s                                              # a piece: its open end is filled when it is attached
    try:
        have = check(s, whole=False).hydrogens
    except MoleculeError:
        have = [-1] * len(want)
    for a, h, n in zip(s.atoms, have, want):                  # radicals and bare atoms keep the count of the text
        if h != n:
            a.h = n
    return s


# ------------------------------------------------------------------------------------------------ chemistry check
def _build(s: Sketch, extra_h=()):
    chem = _rdkit()
    from rdkit.Geometry import Point3D
    m = chem.RWMol()
    for k, a in enumerate(s.atoms):
        x = chem.Atom(a.el)
        x.SetFormalCharge(a.charge)
        if a.h is not None:
            x.SetNoImplicit(True)
            x.SetNumExplicitHs(a.h)
        elif k in extra_h:
            x.SetNumExplicitHs(1)
        m.AddAtom(x)
    kind = {1: chem.BondType.SINGLE, 2: chem.BondType.DOUBLE, 3: chem.BondType.TRIPLE, 1.5: chem.BondType.AROMATIC}
    conf = chem.Conformer(len(s.atoms))
    conf.Set3D(False)
    for k, a in enumerate(s.atoms):
        conf.SetAtomPosition(k, Point3D(a.x, a.y, 0.0))
    for b in s.bonds:
        n = m.AddBond(b.a, b.b, kind[b.order]) - 1
        x = m.GetBondWithIdx(n)
        if b.order == 1.5:
            x.SetIsAromatic(True)
            m.GetAtomWithIdx(b.a).SetIsAromatic(True)
            m.GetAtomWithIdx(b.b).SetIsAromatic(True)
        elif b.wedge:
            x.SetBondDir(chem.BondDir.BEGINWEDGE if b.wedge > 0 else chem.BondDir.BEGINDASH)
    m.AddConformer(conf)
    return m


def check(s: Sketch, whole: bool = True) -> Checked:
    """Valences, hydrogens, formula. ``whole``: the drawing has to be one connected molecule."""
    chem = _rdkit()
    from ase.data import atomic_masses
    from rdkit.Chem import rdMolDescriptors
    if not s.atoms:
        raise MoleculeError("mb_e_empty")
    if whole:
        parts = s.fragments()
        if len(parts) > 1:
            raise MoleculeError("mb_e_parts", atoms=min(parts, key=len), n=len(parts))
    m = _build(s)
    bad = chem.DetectChemistryProblems(m)
    kek = [p for p in bad if p.GetType() == "KekulizeException"]
    if bad and len(kek) == len(bad):
        # an aromatic N that carries a hydrogen (pyrrole, imidazole) cannot be told from the bonds alone: try where it fits
        ns = [k for k, a in enumerate(s.atoms) if a.el == "N" and a.h is None and not a.charge and len(s.neighbours(k)) == 2
              and any(b.order == 1.5 for _j, b in s.neighbours(k))]
        for r in range(1, min(4, len(ns)) + 1):
            hit = next((c for c in itertools.combinations(ns, r) if not chem.DetectChemistryProblems(_build(s, c))), None) if len(ns) <= 12 else None
            if hit:
                m, bad = _build(s, hit), []
                break
    for p in bad:
        kind = p.GetType()
        if kind == "AtomValenceException":
            k = p.GetAtomIdx()
            v = sum(b.order for _j, b in s.neighbours(k)) + (s.atoms[k].h or 0)
            raise MoleculeError("mb_e_valence", atoms=(k,), el=s.atoms[k].el, n=f"{v:g}")
        at = tuple(p.GetAtomIndices()) if kind == "KekulizeException" else ((p.GetAtomIdx(),) if hasattr(p, "GetAtomIdx") else ())
        raise MoleculeError("mb_e_aromatic", atoms=at)
    chem.SanitizeMol(m)
    conf = m.GetConformer()
    chem.AssignChiralTypesFromBondDirs(m)
    chem.SetDoubleBondNeighborDirections(m, conf)
    chem.SetBondStereoFromDirections(m)
    chem.AssignStereochemistry(m, cleanIt=True, force=True)
    open_c = [i for i, tag in chem.FindMolChiralCenters(m, includeUnassigned=True, useLegacyImplementation=False) if tag == "?"]
    mol = m.GetMol()
    try:
        smiles = chem.MolToSmiles(chem.RemoveHs(mol))
    except Exception:
        smiles = chem.MolToSmiles(mol)
    return Checked(mol, [a.GetTotalNumHs() for a in mol.GetAtoms()], rdMolDescriptors.CalcMolFormula(mol), float(sum(atomic_masses[a.GetAtomicNum()] + a.GetTotalNumHs() * atomic_masses[1] for a in mol.GetAtoms())),
                   chem.GetFormalCharge(mol), sum(a.GetNumRadicalElectrons() for a in mol.GetAtoms()), smiles, open_c)


# ------------------------------------------------------------------------------------------------ 3D geometry
# Small molecules the force fields get wrong (MMFF94 has no parameter for the bond and falls back on a single-bond length: CO2
# 1.41 instead of 1.16 Å, N2 1.46 instead of 1.10). Their geometry comes from the G2 set that ships with ASE (MP2/6-31G*).
G2 = {"O=C=O": "CO2", "N#N": "N2", "[C-]#[O+]": "CO", "[H][H]": "H2", "O=S=O": "SO2", "O=O": "O2", "S=C=S": "CS2", "O=C=S": "OCS", "[N-]=[N+]=O": "N2O",
      "FF": "F2", "FB(F)F": "BF3", "[Li][F]": "LiF", "[N]=O": "NO", "O=[O+][O-]": "O3"}


def _g2(m, smiles: str):
    """Positions of the G2 geometry in the atom order of the RDKit molecule, or None."""
    from ase.build import molecule
    if smiles not in G2:
        return None
    a = molecule(G2[smiles])
    want, bonds = [x.GetSymbol() for x in m.GetAtoms()], [(b.GetBeginAtomIdx(), b.GetEndAtomIdx()) for b in m.GetBonds()]
    d, sym = a.get_all_distances(), a.get_chemical_symbols()
    order = [p for p in itertools.permutations(range(len(a))) if [sym[k] for k in p] == want] if len(a) == len(want) else []
    if not order:
        return None
    return a.positions[list(min(order, key=lambda p: sum(d[p[i], p[j]] for i, j in bonds)))]


def _guessed(m, props) -> bool:
    """Has MMFF94 no tabulated stretch for a multiple bond or one at an sp atom? RDKit then uses a rule of thumb made for single
    bonds without saying so; the tabulated force constants have three decimals, the guessed ones do not."""
    sp = _rdkit().HybridizationType.SP
    for b in m.GetBonds():
        ends = (b.GetBeginAtom(), b.GetEndAtom())
        if any(x.GetAtomicNum() == 1 for x in ends) or (b.GetBondTypeAsDouble() == 1 and not any(x.GetHybridization() == sp and x.GetDegree() > 1 for x in ends)):
            continue
        q = props.GetMMFFBondStretchParams(m, b.GetBeginAtomIdx(), b.GetEndAtomIdx())
        if q is None or abs(q[1] * 1000 - round(q[1] * 1000)) > 1e-6:
            return True
    return False


@dataclass
class Molecule:
    atoms: object               # ASE Atoms, no cell; atom i < drawn = atom i of the drawing, hydrogens after them
    drawn: int
    checked: Checked
    field: str                  # "MMFF94" | "UFF" | "G2" (quantum-chemical, small molecules) | "" (no force field knows the elements)
    converged: bool
    conformers: int             # how many shapes were tried; the one of lowest energy is kept


def to_3d(c: Checked) -> Molecule:
    """Hydrogens as atoms, a 3D geometry, cleaned with a force field. A flexible molecule is tried in several shapes."""
    chem = _rdkit()
    from ase import Atoms
    from rdkit.Chem import rdDistGeom, rdForceFieldHelpers as ff, rdMolDescriptors
    m = chem.AddHs(chem.Mol(c.mol))
    n = m.GetNumAtoms()
    if n > MAX_ATOMS:
        raise MoleculeError("mb_e_big", n=n, m=MAX_ATOMS)
    if n == 1:
        return Molecule(Atoms(m.GetAtomWithIdx(0).GetSymbol(), positions=[[0.0, 0.0, 0.0]]), 1, c, "", True, 1)
    known = _g2(m, c.smiles)
    if known is not None:
        return Molecule(Atoms([a.GetSymbol() for a in m.GetAtoms()], positions=known - known.mean(axis=0)), len(c.hydrogens), c, "G2", True, 1)
    rot = rdMolDescriptors.CalcNumRotatableBonds(m)
    tries = 1 if rot == 0 else max(3, min(12, 3 * rot) if n <= 80 else 3)
    p = rdDistGeom.ETKDGv3()
    p.randomSeed, p.timeout = SEED, 10
    ids = list(rdDistGeom.EmbedMultipleConfs(m, tries, p))
    if not ids:                                               # cages and strained rings
        p.useRandomCoords, p.ignoreSmoothingFailures = True, True
        ids = list(rdDistGeom.EmbedMultipleConfs(m, 1, p))
    if not ids:
        raise MoleculeError("mb_e_3d")
    if ff.MMFFHasAllMoleculeParams(m) and not _guessed(m, ff.MMFFGetMoleculeProperties(m)):
        name, res = "MMFF94", ff.MMFFOptimizeMoleculeConfs(m, maxIters=5000)
    elif ff.UFFHasAllMoleculeParams(m):
        name, res = "UFF", ff.UFFOptimizeMoleculeConfs(m, maxIters=5000)
    else:
        name, res = "", [(0, 0.0)] * len(ids)
    k = min(range(len(ids)), key=lambda q: res[q][1])
    pos = np.array(m.GetConformer(ids[k]).GetPositions())
    return Molecule(Atoms([a.GetSymbol() for a in m.GetAtoms()], positions=pos - pos.mean(axis=0)), len(c.hydrogens), c, name, res[k][0] == 0, len(ids))


# ------------------------------------------------------------------------------------------------ putting it somewhere
@dataclass
class Placed:
    atoms: object               # what is saved
    n_host: int                 # atoms before the molecule
    contact: tuple | None       # (host element, molecule element, Å): the shortest distance to the host
    image: float | None         # shortest distance of the molecule to its own periodic copy
    void: float | None = None   # radius of the void, Å
    gap: float | None = None    # empty space above the molecule, Å


def _rotation(u, v) -> np.ndarray:
    """The rotation that turns unit vector u into v."""
    u, v = np.asarray(u, float) / np.linalg.norm(u), np.asarray(v, float) / np.linalg.norm(v)
    c = float(u @ v)
    if c > 1 - 1e-12:
        return np.eye(3)
    if c < -1 + 1e-12:
        w = np.cross(u, [1.0, 0, 0] if abs(u[0]) < 0.9 else [0, 1.0, 0])
        w /= np.linalg.norm(w)
        return 2 * np.outer(w, w) - np.eye(3)
    w = np.cross(u, v)
    k = np.array([[0, -w[2], w[1]], [w[2], 0, -w[0]], [-w[1], w[0], 0]])
    return np.eye(3) + k + k @ k / (1 + c)


def _about(axis, deg: float) -> np.ndarray:
    a, w = math.radians(deg), np.asarray(axis, float) / np.linalg.norm(axis)
    k = np.array([[0, -w[2], w[1]], [w[2], 0, -w[0]], [-w[1], w[0], 0]])
    return np.eye(3) + math.sin(a) * k + (1 - math.cos(a)) * (k @ k)


def in_box(mol, vacuum: float = 15.0) -> Placed:
    """An empty box: on every axis the size of the molecule plus ``vacuum``, so copies are ``vacuum`` apart."""
    if not 1.0 <= vacuum <= 100.0:
        raise MoleculeError("mb_e_vacuum")
    a = mol.copy()
    size = np.ptp(a.positions, axis=0) if len(a) else np.zeros(3)
    a.set_cell(np.diag(size + vacuum))
    a.positions += np.diag(a.cell.array) / 2 - (a.positions.min(axis=0) + a.positions.max(axis=0)) / 2
    a.pbc = True
    return Placed(a, 0, None, float(vacuum))


def _shifts(cell, reach: float) -> np.ndarray:
    h = [abs(np.linalg.det(cell)) / np.linalg.norm(np.cross(cell[(i + 1) % 3], cell[(i + 2) % 3])) for i in range(3)]
    r = [range(-int(math.ceil(reach / x)), int(math.ceil(reach / x)) + 1) for x in h]
    return np.array([s for s in itertools.product(*r)], dtype=float) @ cell


def _image_distance(pos, cell) -> float:
    size = float(np.max(np.linalg.norm(pos[:, None] - pos[None], axis=2)))
    sh = _shifts(cell, size + 6.0)
    sh = sh[np.linalg.norm(sh, axis=1) > 1e-6]
    sh = sh[np.linalg.norm(sh, axis=1) < size + 12.0] if len(sh) > 27 else sh
    d = pos[None, :, None] - pos[None, None] + sh[:, None, None]
    return float(np.sqrt((d ** 2).sum(-1)).min())


def _nearest(host, pos, symbols) -> tuple[str, str, float]:
    from ase.geometry import get_distances
    d = get_distances(pos, host.positions, cell=host.cell, pbc=host.pbc)[1]
    i, j = np.unravel_index(int(np.argmin(d)), d.shape)
    return host.get_chemical_symbols()[j], symbols[i], float(d[i, j])


def touching(contact) -> bool:
    """Is the shortest distance shorter than a chemical bond would be?"""
    from core.structure.editor import rcov
    return contact is not None and contact[2] < 0.85 * (rcov(contact[0]) + rcov(contact[1]))


def tight(contact) -> bool:
    """Closer than 70 % of the van der Waals distance: too little room for a molecule that only sits in a void."""
    from core.reports.pores import radii_for
    from ase.data import atomic_numbers
    return contact is not None and contact[2] < 0.7 * float(radii_for([atomic_numbers[contact[0]], atomic_numbers[contact[1]]]).sum())


def _repeated(host, repeat):
    r = [int(x) for x in repeat]
    if min(r) < 1 or max(r) > 20:
        raise MoleculeError("cb_e_repeat")
    h = host.copy()
    h.set_constraint()
    h.calc = None
    for k in list(h.arrays):
        if k not in ("numbers", "positions"):
            del h.arrays[k]
    if len(h) * r[0] * r[1] * r[2] > 5000:
        raise MoleculeError("mb_e_host_big", n=len(h) * r[0] * r[1] * r[2], m=5000)
    return h.repeat(r)


def surface(host, repeat=(1, 1)):
    """The slab (repeated in a and b) with its top layer just below the vacuum, the surface normal and the height of its top atom."""
    from core.workflow.structure_kind import detect_structure_kind
    if host is None:
        raise MoleculeError("mb_e_no_host")
    kind, axis = detect_structure_kind(host)
    if kind != "slab" or axis != 2:
        raise MoleculeError("mb_e_not_slab")
    h = _repeated(host, (*repeat, 1))
    cell = h.cell.array
    f = h.get_scaled_positions(wrap=True)
    z = np.sort(f[:, 2])
    gaps = np.diff(np.append(z, z[0] + 1))
    k = int(np.argmax(gaps))
    cut = (z[k] + gaps[k] / 2) % 1.0                          # the middle of the vacuum becomes the cell's top
    f[:, 2] = (f[:, 2] - cut) % 1.0 + cut
    if f[:, 2].mean() > 1:
        f[:, 2] -= 1
    h.positions = f @ cell
    n = np.cross(cell[0], cell[1])
    n = n / np.linalg.norm(n) * (1 if n @ cell[2] > 0 else -1)
    return h, n, float((h.positions @ n).max())


def on_surface(host, mol, height: float = 2.5, site=(), anchor: int | None = None, spin: float = 0.0, repeat=(1, 1)) -> Placed:
    """The molecule above the slab. ``height``: from the topmost slab atom up to the lowest atom of the molecule. ``anchor``: this atom
    points down and stands over the site; without it the molecule lies flat with its middle there. ``site``: slab atoms of the repeated
    cell (their middle: one atom top, two bridge, three hollow); empty: the middle of the cell. ``spin``: degrees about the normal."""
    if not 0.5 <= height <= 20.0:
        raise MoleculeError("mb_e_height")
    h, n, top = surface(host, repeat)
    cell = h.cell.array
    p = mol.positions - mol.positions.mean(axis=0)
    if anchor is not None and np.linalg.norm(p[anchor]) > 0.05:
        p = p @ _rotation(-p[anchor], n).T
    elif len(p) > 1:
        _u, _s, vt = np.linalg.svd(p, full_matrices=True)
        p = p @ _rotation(vt[2], n).T
    p = p @ _about(n, spin).T
    ref = p[anchor] if anchor is not None else np.zeros(3)
    if len(site):
        idx = [int(i) for i in site if 0 <= int(i) < len(h)]
        if not idx:
            raise MoleculeError("mb_e_site")
        first = h.positions[idx[0]]
        from ase.geometry import find_mic
        spot = first + find_mic(h.positions[idx] - first, h.cell, pbc=(True, True, False))[0].mean(axis=0)
    else:
        spot = (cell[0] + cell[1]) / 2
    move = spot - ref
    p = p + move - n * ((p + move) @ n).min() + n * (top + height)
    out = h.copy()
    from ase import Atoms
    out += Atoms(mol.get_chemical_symbols(), positions=p)
    out.pbc = True
    c_h = abs(float(cell[2] @ n))
    gap = c_h - (float((p @ n).max()) - float((h.positions @ n).min()))
    return Placed(out, len(h), _nearest(h, p, mol.get_chemical_symbols()), _image_distance(p, cell), gap=gap)


def in_void(host, mol, repeat=(1, 1, 1), tries: int = 300) -> Placed:
    """The molecule in the crystal's void, at the place and in the direction with the most room (distance minus van der Waals radii)."""
    from scipy.spatial import cKDTree
    from core.reports import pores
    from core.workflow.structure_kind import detect_structure_kind
    if host is None:
        raise MoleculeError("mb_e_no_host")
    if not all(host.pbc) or host.cell.rank < 3:
        raise MoleculeError("mb_e_not_crystal")
    if detect_structure_kind(host)[0] != "bulk":
        raise MoleculeError("mb_e_use_surface")
    h = _repeated(host, repeat)
    cell = h.cell.array
    p0 = mol.positions - (mol.positions.min(axis=0) + mol.positions.max(axis=0)) / 2
    size = float(np.max(np.linalg.norm(p0, axis=1)))
    vol = abs(np.linalg.det(cell))
    shape = pores.grid_shape(cell, max(0.3, (vol / 60000) ** (1 / 3)))
    d = pores.distance_field(h, shape, reach=min(12.0, 6.0 + size)).ravel()
    frac = pores.grid_frac(shape)
    # candidate places: the widest points, each a little apart from the ones before
    places, order = [], np.argsort(-d)
    for k in order[: 20000]:
        if d[k] < 0.5 * d[order[0]] or len(places) >= 12:
            break
        df = np.array([frac[k] - f for f in places]).reshape(-1, 3)
        df -= np.round(df)
        if not len(df) or np.linalg.norm(df @ cell, axis=1).min() > 1.0:
            places.append(frac[k])
    sh = _shifts(cell, size + 8.0)
    sym_h, sym_m = np.array(h.get_chemical_symbols()), np.array(mol.get_chemical_symbols())
    r_h, r_m = pores.radii_for(h.numbers), pores.radii_for(mol.numbers)
    trees = []
    allp = (h.get_scaled_positions(wrap=True) @ cell)[None] + sh[:, None]
    lo, hi = -(size + 7.0), size + 7.0
    corners = np.array(list(itertools.product((0, 1), repeat=3)), float) @ cell
    keep = np.all((allp > corners.min(axis=0) + lo) & (allp < corners.max(axis=0) + hi), axis=2)
    for r in sorted(set(r_h.tolist())):
        q = allp[keep & (r_h == r)[None]]
        trees.append((r, cKDTree(q)))
    rng = np.random.default_rng(SEED)
    turns = [np.eye(3)] + ([] if len(p0) == 1 else [_random_rotation(rng) for _ in range(tries)])

    def room(points):                                         # (n, m, 3) -> smallest clearance of each placing
        flat = points.reshape(-1, 3)
        best = np.full(len(flat), np.inf)
        for r, tree in trees:
            best = np.minimum(best, tree.query(flat, distance_upper_bound=20.0)[0] - r)
        return (best.reshape(points.shape[:2]) - r_m[None]).min(axis=1)

    best_v, best_p = -np.inf, None
    base = np.array([p0 @ t.T for t in turns])
    for f in places:
        v = room(base + f @ cell)
        k = int(np.argmax(v))
        if v[k] > best_v:
            best_v, best_p = float(v[k]), base[k] + f @ cell
    step = 0.4
    while step > 0.02:                                        # small moves and turns around the best one
        mid = best_p.mean(axis=0)
        cand = np.array([(best_p - mid) @ _about(rng.normal(size=3), float(rng.normal() * 40 * step)).T + mid + rng.normal(size=3) * step for _ in range(80)])
        v = room(cand)
        k = int(np.argmax(v))
        if v[k] > best_v + 1e-4:
            best_v, best_p = float(v[k]), cand[k]
        else:
            step /= 2
    from ase import Atoms
    near = _nearest(h, best_p, sym_m.tolist())
    image = _image_distance(best_p, cell)
    radius = float(d.max())
    if image < 1.5:
        raise MoleculeError("mb_e_copy", d=image)
    if touching(near):
        raise MoleculeError("mb_e_nofit", d=2 * radius, a=near[0], b=near[1], c=near[2])
    out = h.copy()
    out += Atoms(sym_m.tolist(), positions=best_p)
    out.pbc = True
    return Placed(out, len(h), near, image, void=radius)


def _random_rotation(rng) -> np.ndarray:
    q = rng.normal(size=4)
    w, x, y, z = q / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def save(placed: Placed, folder, stem: str) -> Path:
    """A new CIF; an existing file is never written over."""
    from ase.io import write
    from core.structure.crystal import new_path
    p = new_path(folder, stem)
    p.parent.mkdir(parents=True, exist_ok=True)
    write(str(p), placed.atoms)
    return p
