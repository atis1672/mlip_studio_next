"""Interface builder (stage 71): the common cells against a separate search and against published angles, the structure against the two crystals
it is made of, gap, vacuum, stack, strain sharing, cuts and the window (Turkish and English). Needs ase, numpy, spglib; the window a display."""
import itertools, math, os, sys, tempfile
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
sys.path.insert(0, str(ROOT))
_tmp = Path(tempfile.mkdtemp(prefix="iface_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(_tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(_tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
from ase import Atoms
from ase.build import bulk
from ase.neighborlist import neighbor_list
from ase.spacegroup import crystal
from core.structure import interface as it

results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (str(extra) and not cond) else ""), flush=True)


def distances(a, reach=4.0):
    i, j, d = neighbor_list("ijd", a, reach)
    return {tuple(sorted((a.numbers[p], a.numbers[q]))) + (round(float(x), 3),) for p, q, x in zip(i, j, d)}


def is_piece(part, whole, tol=2e-3):
    """Every neighbour distance of the part is one of the crystal."""
    known = {}
    for p, q, d in distances(whole, 4.1):
        known.setdefault((p, q), []).append(d)
    return all((p, q) in known and min(abs(x - d) for x in known[(p, q)]) < tol for p, q, d in distances(part, 4.0))


graphite = Atoms("C2", scaled_positions=[(0, 0, .5), (1 / 3, 2 / 3, .5)], cell=[[2.46, 0, 0], [-1.23, 2.46 * np.sqrt(3) / 2, 0], [0, 0, 6.7]], pbc=True)
cu, ni, ag, si, mgo = bulk("Cu", cubic=True), bulk("Ni", cubic=True), bulk("Ag", cubic=True), bulk("Si", cubic=True), bulk("MgO", "rocksalt", a=4.21, cubic=True)
anatase = crystal(["Ti", "O"], [(0, 0, 0), (0, 0, .208)], spacegroup=141, cellpar=[3.785, 3.785, 9.514, 90, 90, 90])
sto = crystal(["Sr", "Ti", "O"], [(0, 0, 0), (.5, .5, .5), (.5, .5, 0)], spacegroup=221, cellpar=[3.905] * 3 + [90] * 3)

# ---- symmetry of a surface --------------------------------------------------------------------------------------------------------------
ord_ = {n: it.surface(a, h).order for n, a, h in (("Cu 111", cu, (1, 1, 1)), ("Cu 001", cu, (0, 0, 1)), ("Cu 110", cu, (1, 1, 0)), ("Si 001", si, (0, 0, 1)), ("anatase 001", anatase, (0, 0, 1)), ("anatase 101", anatase, (1, 0, 1)), ("graphite", graphite, (0, 0, 1)))}
check("rotations that a surface itself has (Si (001) and anatase (001): the fourfold axis is a screw axis, two remain)",
      ord_ == {"Cu 111": 3, "Cu 001": 4, "Cu 110": 2, "Si 001": 2, "anatase 001": 2, "anatase 101": 1, "graphite": 6}, ord_)
prim, conv = it.surface(bulk("Cu"), (1, 1, 1)), it.surface(cu, (1, 1, 1))
check("a primitive cell in the file: the indices are those of the conventional cell", prim.converted and not conv.converted and np.allclose(np.linalg.norm(prim.plane, axis=1), 3.61 / np.sqrt(2)) and np.allclose(abs(np.linalg.det(prim.plane)), abs(np.linalg.det(conv.plane))))

# ---- published: the commensurate angles of twisted bilayer graphene: 21.8 degrees with 28 atoms (7 cells per layer) and 13.2 with 76 (19 cells),
# Cocemasov, Nika, Balandin, Phys. Rev. B 88, 035428 (2013); all of them from cos θ = (m² + 4mn + n²) / 2(m² + mn + n²) ----------------------
g = it.surface(graphite, (0, 0, 1))
m = it.search(g, g, 1e-5, 5.3 * 20)
got = [(x.n_sub, round(x.twist, 2)) for x in m]
check("two graphene layers: the commensurate angles and cell sizes known from the literature", got == [(1, 0.0), (7, 21.79), (13, 27.8), (19, 13.17)], got)
f = lambda a, b: math.degrees(math.acos((a * a + 4 * a * b + b * b) / 2 / (a * a + a * b + b * b)))  # noqa: E731
check("the same from the formula", abs(m[1].twist - f(1, 2)) < 1e-3 and abs(60 - m[2].twist - f(1, 3)) < 1e-3 and abs(m[3].twist - f(2, 3)) < 1e-3)


# ---- a separate search: every pair of lattice vectors, no reduced cells ------------------------------------------------------------------
def by_hand(A, B, max_strain, max_area):
    """{(cells of A, cells of B): smallest possible worst strain} from all vector pairs."""
    r = 1.3 * max_area / min(np.linalg.norm(A, axis=1).min(), np.linalg.norm(B, axis=1).min())   # the longest side a cell of this area can have
    pts = lambda L: np.array([(i, j) for i in range(-16, 17) for j in range(-16, 17) if (i, j) != (0, 0) and np.linalg.norm(np.array([i, j]) @ L) <= r])  # noqa: E731
    pa, pb = pts(A), pts(B)
    va, vb = pa @ A, pb @ B
    la, lb = np.linalg.norm(va, axis=1), np.linalg.norm(vb, axis=1)
    out = {}
    half = [k for k in range(len(pa)) if pa[k][0] > 0 or (pa[k][0] == 0 and pa[k][1] > 0)]
    for k in half:
        for q in range(len(pa)):
            n = pa[k][0] * pa[q][1] - pa[k][1] * pa[q][0]
            area = n * abs(np.linalg.det(A))
            if n * np.linalg.det(A) <= 0 or abs(n) * abs(np.linalg.det(A)) > max_area + 1e-6 or la[q] < la[k] - 1e-9 or abs(va[k] @ va[q]) > 0.5 * la[k] ** 2 + 1e-6:
                continue
            c1 = np.flatnonzero(np.abs(la[k] / lb - 1) <= max_strain)
            c2 = np.flatnonzero(np.abs(la[q] / lb - 1) <= max_strain)
            for u, v in itertools.product(c1, c2):
                b = np.array([vb[u], vb[v]])
                if np.linalg.det(b) * np.linalg.det(np.array([va[k], va[q]])) <= 0:
                    continue
                s = np.linalg.svd(np.linalg.solve(b, np.array([va[k], va[q]])), compute_uv=False) - 1
                if np.abs(s).max() <= max_strain:
                    key = (abs(int(n)), abs(int(round(np.linalg.det(np.array([pb[u], pb[v]]))))))
                    out[key] = min(out.get(key, 9.0), float(np.abs(s).max()))
    return out


for name, a, h, b, k, lim, area in (("Cu (111) / Ag (111)", cu, (1, 1, 1), ag, (1, 1, 1), 0.02, 60), ("Si (111) / anatase (101)", si, (1, 1, 1), anatase, (1, 0, 1), 0.03, 145), ("MgO (110) / Ag (001)", mgo, (1, 1, 0), ag, (0, 0, 1), 0.04, 70)):
    A, B = it.surface(a, h), it.surface(b, k)
    ref = by_hand(A.plane, B.plane, lim, area)
    mine = {}
    for x in it.search(A, B, lim, area, limit=10 ** 6):
        mine[(x.n_sub, x.n_film)] = min(mine.get((x.n_sub, x.n_film), 9.0), x.worst)
    ok = all(any(abs(mine.get((n // q, l // q), 9) - e) < 2e-5 for q in range(1, n + 1) if n % q == 0 and l % q == 0) for (n, l), e in ref.items()) and all(k in ref and ref[k] <= e + 2e-5 for k, e in mine.items())
    check(f"{name}: the same cells and smallest strains as a search over all vector pairs", ref and ok, (len(ref), {q: (e, mine.get(q)) for q, e in ref.items() if abs(mine.get(q, 9) - e) > 2e-5}))

# ---- known misfits ----------------------------------------------------------------------------------------------------------------------
m = it.search(it.surface(cu, (1, 1, 1)), it.surface(ni, (1, 1, 1)), 0.03, 6)
check("Cu / Ni (111) 1x1: the strain is a_Cu / a_Ni - 1; two stackings, 0 and 60 degrees", [round(x.twist) for x in m] == [0, 60] and all(abs(x.strain[0] - (3.61 / 3.52 - 1)) < 1e-9 for x in m), m)
A, B = it.surface(mgo, (0, 0, 1)), it.surface(ag, (0, 0, 1))
m = it.search(A, B, 0.04, 10)
check("Ag on MgO (001): cube on cube, 2.9 %", len(m) == 1 and it.relation(A, B, m[0].twist) == ("[1 0 0] ∥ [1 0 0]", 0.0) and abs(m[0].strain[0] - (4.21 / 4.09 - 1)) < 1e-9, (m, it.relation(A, B, m[0].twist)))

# ---- the structure ----------------------------------------------------------------------------------------------------------------------
for name, a, h, b, k, lim, area, which in (("Cu (111) / Ag (111), 9:7", cu, (1, 1, 1), ag, (1, 1, 1), .02, 60, 1), ("Si (111) / anatase (101)", si, (1, 1, 1), anatase, (1, 0, 1), .03, 90, 0), ("SrTiO3 (001) / anatase (001)", sto, (0, 0, 1), anatase, (0, 0, 1), .05, 20, 0),
                                           ("twisted graphene, 21.79 degrees", graphite, (0, 0, 1), graphite, (0, 0, 1), 1e-5, 40, 1)):
    A, B = it.surface(a, h), it.surface(b, k)
    q = it.search(A, B, lim, area)[which]
    k1, k2 = it.units_for(A, 9), it.units_for(B, 9)
    for ta, tb in itertools.product(it.terminations(A, "top"), it.terminations(B, "bottom")):
        x, sa, sb, r = it.build(A, B, q, k1, k2, ta["shift"], tb["shift"])
        free = sb.copy()                                             # the film without its strain is a piece of its own crystal
        _an, U = it.polar(np.linalg.inv(q.film @ B.plane) @ (q.sub @ A.plane))
        s2 = np.linalg.svd(U, compute_uv=False)
        lat = q.film @ B.plane
        cell = np.zeros((3, 3)); cell[:2, :2] = lat; cell[2, 2] = x.cell[2, 2]
        free.set_cell(cell, scale_atoms=True)
        top = sorted(sa.get_chemical_symbols()[i] for i in np.flatnonzero(sa.positions[:, 2] > sa.positions[:, 2].max() - 0.3))
        ok = is_piece(sa, a) and is_piece(free, b) and len(x) == it.count_atoms(q, A, B, k1, k2) == r["natoms"] and abs(r["vacuum"] - 15) < 1e-9
        ok &= {e for e in top} == set(__import__("re").findall("[A-Z][a-z]?", ta["label"]))
        z1, z2 = sa.positions[:, 2].max(), sb.positions[:, 2].min()
        ok &= abs(z2 - z1 - r["gap"]) < 1e-9 and np.allclose(sorted(1 + e for e in r["strain_film"]), sorted(s2)) and max(map(abs, r["strain_sub"])) < 1e-9
        if not ok:
            break
    check(f"{name}: both sides are pieces of their crystals (film without its strain), the chosen cut on top, gap, vacuum and strain as reported", ok, (ta, tb, r))
A, B = it.surface(cu, (1, 1, 1)), it.surface(ag, (1, 1, 1))
q = it.search(A, B, .02, 60)[1]
x, sa, sb, r = it.build(A, B, q, 4, 4)
from ase.data import covalent_radii as cr
check("no gap given: the closest pair touches by the covalent radii", abs(r["closest"] - (cr[29] + cr[47])) < 1e-6, r["closest"])
r2 = it.build(A, B, q, 4, 4, gap=3.0, vacuum=0.0, share="both")[3]
check("no vacuum: a stack with two interfaces; the strain halved between the two", r2["gap2"] == 3.0 and abs(r2["c"] - (r2["thick_sub"] + r2["thick_film"] + 6.0)) < 1e-9
      and abs(r2["strain_film"][0] + r2["strain_sub"][0]) < 1e-5 and abs(r2["strain_film"][0] - r["strain_film"][0] / 2) < 1e-5, r2)
r3 = it.build(A, B, q, 4, 4, shift=(0.5, 0.25))
moved = (r3[2].get_scaled_positions()[:, :2] - sb.get_scaled_positions()[:, :2] - [0.5, 0.25]) % 1.0
check("a shift moves the film only", np.allclose(np.minimum(moved, 1 - moved), 0, atol=1e-9) and np.allclose(r3[1].positions[:, :2], sa.positions[:, :2]))
P = it.surface(mgo, (1, 1, 1))
N = it.surface(mgo, (0, 0, 1))
check("polar cuts: MgO (111) yes, MgO (001) no, a metal: no statement", it.polar_cut(P, it.terminations(P)[0]["shift"]) is True and it.polar_cut(N, it.terminations(N)[0]["shift"]) is False and it.polar_cut(A, 0.1) is None)

# ---- the window --------------------------------------------------------------------------------------------------------------------------
try:
    import tkinter as tk
    root = tk.Tk()
except Exception as exc:
    print("window part skipped:", exc)
else:
    from ase.io import read, write
    from tkinter import ttk
    from services.i18n import i18n
    from ui.workbench.interface_window import InterfaceWindow
    write(str(_tmp / "Cu.cif"), cu)
    write(str(_tmp / "Ag.cif"), ag)
    seen = []

    class App:
        def load_structure(self, p):
            seen.append(p)

    for lang in ("tr", "en"):
        i18n.set_language(lang, persist=False)
        win = InterfaceWindow(root, _tmp, str(_tmp / "Cu.cif"), app=App())
        root.update()
        check(f"window ({lang}): asks for the film first", win.info.get() == i18n.t("if_no_film") and str(win.b_build.cget("state")) == "disabled")
        win.load("film", str(_tmp / "Ag.cif"))
        win.hkl_vars["sub"].set("111")
        win.hkl_vars["film"].set("1 1 1")
        win.strain_var.set("0,5" if lang == "tr" else "0.5")
        win.area_var.set("60")
        win.find(wait=True)
        root.update()
        n = len(win.matches)
        row = [str(v) for v in win.tree.item("0", "values")]
        check(f"window ({lang}): the matches with atoms, area, strain, angle and directions before anything is built", n == 2 and row[4] == "9 : 7" and "∥" in row[5] and ("," in row[1]) == (lang == "tr"), (n, row))
        before = int(row[0])
        win.thick_vars["film"].set("20")
        root.update()
        check(f"window ({lang}): the number of atoms follows the thickness", int(win.tree.item("0", "values")[0]) > before)
        win.build()
        root.update()
        total = int(win.tree.item("0", "values")[0])
        check(f"window ({lang}): the built cell has the atoms of the table, all numbers are written out", win.result[3]["natoms"] == total and str(total) in win.info.get() and win.info.get().count("•") >= 6, win.info.get())
        win.parts_var.set(True)
        p = win.save()
        both = read(str(p))
        parts = [read(str(p.with_name(p.stem + e))) for e in ("_substrate.cif", "_film.cif")]
        check(f"window ({lang}): saved and loaded, the two sides alone beside it", seen[-1] == str(p) and len(both) == total == len(parts[0]) + len(parts[1]) and len(set(seen)) == len(seen))
        note = p.with_name(p.stem + "_methods.txt").read_text(encoding="utf-8")
        check(f"window ({lang}): a methods text with cells, strain and the reference beside it", all(x in note for x in ("Cu (1 1 1)", "Ag (1 1 1)", "9 surface cells", "7 of", "10.1063/1.333084", "+0.08 %")), note)
        win.hkl_vars["film"].set("1 0 0")
        root.update()
        check(f"window ({lang}): another plane empties the list, nothing old can be saved", not win.matches and win.result is None and str(win.b_save.cget("state")) == "disabled" and str(win.b_build.cget("state")) == "disabled")
        cut = []

        def walk(q):
            for c in q.winfo_children():
                if isinstance(c, (ttk.Label, ttk.Button, ttk.Checkbutton, ttk.Entry, ttk.Combobox)) and c.winfo_ismapped():
                    if c.winfo_rootx() + c.winfo_width() > win.winfo_rootx() + win.winfo_width() + 1 or c.winfo_rooty() + c.winfo_height() > win.winfo_rooty() + win.winfo_height() + 1 or (not isinstance(c, (ttk.Entry, ttk.Combobox)) and c.winfo_width() < c.winfo_reqwidth() - 1):
                        cut.append((str(c.winfo_class()), c.cget("text")))
                walk(c)
        walk(win)
        check(f"window ({lang}): nothing is cut off", not cut, cut)
        win.destroy()
    root.destroy()

print(f"\n{sum(ok for _, ok in results)}/{len(results)} passed")
sys.exit(0 if all(ok for _, ok in results) else 1)
