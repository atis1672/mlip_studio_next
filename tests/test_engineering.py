"""Engineering summary of the elastic step (Debye temperature, hardness) and the Materials Project column (stage 90).

The formulas against published numbers, the same crystal against other ones, the matrix along the same axes, and the results window against a local
server that answers in the form of the Materials Project (tests/fixtures/mp_elastic_cu.json, written by its own document model; no internet).
The window part needs a display and is left out without one."""
import json, math, os, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "services" / "calculators")]
TMP = Path(tempfile.mkdtemp(prefix="engineering_"))
os.environ.update(MLIP_STUDIO_SETTINGS_DIR=str(TMP / "settings"), MLIP_STUDIO_ROOT=str(TMP / "root"), MLIP_NO_UPDATE_CHECK="1")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{str(extra)[:1500]}]" if (not cond and str(extra)) else ""), flush=True)


import numpy as np
from ase import Atoms, units
from ase.build import bulk
from ase.io import write
from ase.spacegroup import crystal
from core.reports import methods_text, mp_elastic as me, mp_refs
from services.calculators import mlip_worker as w
from services.i18n import i18n

# ---- the formulas --------------------------------------------------------------------------------------------------------
AMU = units._amu


def from_density(k, g, rho, mass, n):
    return w.elastic_engineering(k, g, mass, mass * AMU / (rho * 1000.0) * 1e30, n)


# K, G (GPa), density (g/cm3) -> v_l, v_t, v_m (m/s), theta_D (K), Chen, Tian (GPa): arXiv:2209.11551, tables 2 and 3
for name, k, g, rho, mass, want in (("TiC", 251.03, 180.83, 4.90, 59.878, (10021.78, 6074.87, 6713.49, 924.07, 25.50, 25.12)), ("NbC", 301.65, 228.94, 7.76, 104.917, (8843.49, 5431.55, 5994.50, 797.83, 31.78, 31.50)),
                                    ("TaC", 367.59, 265.88, 14.49, 192.959, (7059.33, 4283.59, 4733.41, 634.22, 32.88, 33.15))):
    e = from_density(k, g, rho, mass, 2)
    got = tuple(e[x] for x in ("v_long_m_s", "v_trans_m_s", "v_mean_m_s", "debye_k", "hardness_chen_gpa", "hardness_tian_gpa"))
    check(f"{name}: sound velocities, Debye temperature and both hardnesses as published", all(abs(a / b - 1) < 0.003 for a, b in zip(got, want)), (got, want))
# the values of the formula in Chen's own table: arXiv:1102.4063 (G, K -> GPa)
for name, g, k, want in (("diamond", 535.5, 442.3, 95.7), ("c-BN", 405.4, 400.0, 65.2), ("SiC", 191.4, 224.7, 32.8), ("Si", 66.6, 97.9, 11.8), ("TiC", 182.2, 242.0, 27.1), ("TiN", 187.2, 318.3, 20.0), ("WC", 301.8, 438.9, 33.4)):
    got = w.elastic_engineering(k, g, 1.0, 1.0, 1)["hardness_chen_gpa"]
    check(f"{name}: hardness as in Chen's table", abs(got - want) < 0.12, (got, want))
soft = w.elastic_engineering(15.0, 7.0, 119.0, 71.0, 2)
check("a soft crystal: no Chen hardness below zero, the number of the formula is kept", soft["hardness_chen_gpa"] is None and soft["hardness_chen_formula"] < 0 < soft["hardness_tian_gpa"], soft)
check("no numbers for K or G that are not positive", w.elastic_engineering(100.0, -5.0, 60.0, 11.0, 1) is None and w.elastic_engineering(0.0, 5.0, 60.0, 11.0, 1) is None)
FIX = json.loads((ROOT / "tests" / "fixtures" / "mp_elastic_cu.json").read_text(encoding="utf-8"))
m, a = FIX["elasticity"][0], mp_refs.structure_from_dict(FIX["summary"][0]["structure"])
e = w.elastic_engineering(m["bulk_modulus"]["vrh"], m["shear_modulus"]["vrh"], a.get_masses().sum(), a.get_volume(), len(a))
check("the same Debye temperature and velocities as the Materials Project's own code", abs(e["debye_k"] - FIX["emmet"]["debye_temperature"]) < 0.1
      and abs(e["v_long_m_s"] - FIX["emmet"]["sound_velocity"]["longitudinal"]) < 0.2 and abs(e["v_trans_m_s"] - FIX["emmet"]["sound_velocity"]["transverse"]) < 0.2, (e, FIX["emmet"]))


# ---- a real elastic step -------------------------------------------------------------------------------------------------
def job(name, atoms, lang="tr", **p):
    f = TMP / f"{name}.cif"
    write(f, atoms)
    spec = dict(structure_path=str(f), model_family="EMT", model_variant="", model_name="EMT", lang=lang, device="cpu", mode="workflow", output_dir=str(TMP / f"job_{name}"),
                steps=[{"id": "elastic", "auto": False, "params": {"points": "2", "relax_ions": False, **p}, "analyses": []}])
    (TMP / f"{name}.json").write_text(json.dumps(spec), encoding="utf-8")
    import subprocess
    out = TMP / f"{name}_out.json"
    q = subprocess.run([sys.executable, str(ROOT / "services" / "calculators" / "mlip_worker.py"), str(TMP / f"{name}.json"), str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if not out.exists():
        print(q.stdout[-1500:], q.stderr[-1500:])
    return json.loads(out.read_text(encoding="utf-8"))


cu = job("Cu", bulk("Cu", "fcc", a=3.59))
step = cu["structures"][0]["steps"][0]
r = step["results"]
g = r["engineering"]
back = me.atoms_of(r)
check("the step gives the summary and keeps the crystal", abs(g["density_g_cm3"] - 9.122) < 0.01 and len(back) == 1 and abs(back.get_volume() - 3.59 ** 3 / 4) < 1e-3, g)
c = np.array(r["c_gpa"])


def christoffel(C, rho, n_per_a3, k=24):
    """Debye temperature from the sound velocities in all directions: an independent way, without averaged moduli."""
    z, wz = np.polynomial.legendre.leggauss(k)
    ph = (np.arange(2 * k) + 0.5) * math.pi / k
    full = np.zeros((3, 3, 3, 3))
    for a_, (i, j) in enumerate(w.VOIGT_PAIRS):
        for b_, (p, q) in enumerate(w.VOIGT_PAIRS):
            full[i, j, p, q] = full[j, i, p, q] = full[i, j, q, p] = full[j, i, q, p] = C[a_, b_]
    tot = 0.0
    for zz, ww in zip(z, wz):
        for f in ph:
            s = math.sqrt(1 - zz * zz)
            d = np.array([s * math.cos(f), s * math.sin(f), zz])
            v = np.sqrt(np.linalg.eigvalsh(np.einsum("ijkl,j,l->ik", full, d, d)) * 1e9 / rho)
            tot += ww * (v ** -3.0).sum() / (2 * len(ph))
    return units._hplanck / units._k * (3 * n_per_a3 * 1e30 / (4 * math.pi)) ** (1 / 3) * (tot / 3) ** (-1 / 3)


exact = christoffel(c, g["density_g_cm3"] * 1000, 1 / back.get_volume())
check(f"copper: the averaged moduli give the Debye temperature of all directions within 6 % ({g['debye_k']:.0f} and {exact:.0f} K)", abs(g["debye_k"] / exact - 1) < 0.06, exact)
# constants measured at low temperature (docs/accuracy/published.json) against the Debye temperature from the heat capacity at low temperature (Chen and Sundman, Acta Mater. 49, 947 (2001), table 3)
PUB = {(x["material"], x["key"]): x["exp"] for x in json.loads((ROOT / "docs" / "accuracy" / "published.json").read_text(encoding="utf-8"))["rows"]}
for name, n_, want in (("Cu", 4, 343), ("Al", 4, 428), ("Si", 8, 645)):
    C_, V_ = np.diag([0.0, 0, 0, 1, 1, 1]) * PUB[name, "C44"], PUB[name, "a"] ** 3
    C_[:3, :3] = PUB[name, "C12"] + np.eye(3) * (PUB[name, "C11"] - PUB[name, "C12"])
    h_, mass_ = w._elastic_from(C_ * units.GPa), n_ * Atoms(name).get_masses()[0]
    e = w.elastic_engineering(h_["k_hill_gpa"], h_["g_hill_gpa"], mass_, V_, n_)
    all_ = christoffel(C_, mass_ * AMU / (V_ * 1e-30), n_ / V_)
    check(f"{name}: Debye temperature from the measured constants {e['debye_k']:.0f} K (all directions {all_:.0f} K), measured {want} K", abs(e["debye_k"] / want - 1) < 0.035 and abs(all_ / want - 1) < 0.015, (e, all_))
iso = np.diag([0, 0, 0, 50.0, 50.0, 50.0]) + np.pad(np.full((3, 3), 60.0) + np.eye(3) * 100.0, ((0, 3), (0, 3)))       # lambda 60, mu 50
e = from_density(60 + 100 / 3, 50.0, 5.0, 60.0, 2)
check("an isotropic solid: both ways give the same", abs(e["debye_k"] / christoffel(iso, 5000.0, 2 * 5000.0 / (60.0 * AMU) * 1e-30) - 1) < 1e-3, e)
f = Path(step["files"][-1])
table = [x.split(",") for x in f.read_text(encoding="utf-8").splitlines()]
check("engineering_summary.csv: seven values, four columns", f.name == "engineering_summary.csv" and len(table) == 8 and {len(x) for x in table} == {4} and float(table[5][1]) == g["debye_k"], table)
bcc = job("Cu_bcc", bulk("Cu", "bcc", a=2.855, cubic=True))["structures"][0]["steps"][0]
check("a mechanically unstable crystal: no Debye temperature, no hardness, no file", not bcc["results"]["born_stable"] and "engineering" not in bcc["results"] and len(bcc["files"]) == 1, bcc["results"])
refs = methods_text._Refs()
s = methods_text.step_sentence(step, None, refs)
check("paper text: Debye temperature and hardness with their sources", "Debye temperature" in s and "not a measurement" in s and [x.split(",")[0] for x in refs.items] == ["Chen", "Tian", "Anderson"], (s, refs.items))
refs = methods_text._Refs()
s = methods_text.step_sentence({**step, "results": {**r, "engineering": {**g, "hardness_chen_gpa": None}}}, None, refs)
check("paper text: a formula that gave no value is not named", "Chen" not in s and "Tian" in s, s)
check("paper text: nothing for an unstable crystal", "Debye" not in methods_text.step_sentence(bcc, None, methods_text._Refs()))

# ---- the same crystal? ---------------------------------------------------------------------------------------------------
if w.symmetry_dataset(bulk("Cu")) is None:
    print("SKIP: spglib is not installed in this Python, the comparison is not tested")
    sys.exit(0 if all(ok for _n, ok in results) else 1)


def plain(a):
    return Atoms(a.get_chemical_symbols(), positions=a.positions, cell=a.cell, pbc=True)


def turned(a, scale=1.0, shift=0.137):
    """The primitive cell, turned, moved and scaled: how another program may write the same crystal."""
    import spglib
    cell, s, z = spglib.find_primitive((a.cell.array, a.get_scaled_positions(), a.numbers))
    t, u = 0.7, 1.1
    Q = np.array([[math.cos(t), -math.sin(t), 0], [math.sin(t), math.cos(t), 0], [0, 0, 1]]) @ np.array([[1, 0, 0], [0, math.cos(u), -math.sin(u)], [0, math.sin(u), math.cos(u)]])
    return Atoms(numbers=z, scaled_positions=s + shift, cell=cell @ Q.T * scale, pbc=True)


CRYSTALS = {
    "anatase": plain(crystal(["Ti", "O"], [(0, 0, 0), (0, 0, .208)], spacegroup=141, cellpar=[3.785, 3.785, 9.51, 90, 90, 90])),
    "rutile": plain(crystal(["Ti", "O"], [(0, 0, 0), (.305, .305, 0)], spacegroup=136, cellpar=[4.594, 4.594, 2.959, 90, 90, 90])),
    "brookite": plain(crystal(["Ti", "O", "O"], [(.1289, .0972, .8628), (.0095, .1491, .1835), (.2314, .1110, .5366)], spacegroup=61, cellpar=[9.174, 5.449, 5.138, 90, 90, 90])),
    "corundum": plain(crystal(["Al", "O"], [(0, 0, .3523), (.3064, 0, .25)], spacegroup=167, cellpar=[4.759, 4.759, 12.991, 90, 90, 120])),
    "quartz": plain(crystal(["Si", "O"], [(.4697, 0, 0), (.4135, .2669, .1191)], spacegroup=154, cellpar=[4.913, 4.913, 5.405, 90, 90, 120])),
    "baddeleyite": plain(crystal(["Zr", "O", "O"], [(.2754, .0395, .2083), (.07, .3317, .3447), (.4496, .7569, .4792)], spacegroup=14, cellpar=[5.15, 5.21, 5.32, 90, 99.2, 90]))}
for name, a in CRYSTALS.items():
    got = [me.compare_crystals(a, turned(a)), me.compare_crystals(turned(a, 1.015), a), me.compare_crystals(a.repeat((2, 1, 1)), turned(a)), me.compare_crystals(a, turned(a, 1.05))]
    check(f"{name}: recognised in another cell, 4.6 % larger, as a supercell; not at a volume 16 % away", [x["same"] for x in got] == [True, True, True, False] and got[3]["why"] == "volume", got)
A, R, B, Q = (CRYSTALS[k] for k in ("anatase", "rutile", "brookite", "quartz"))
check("anatase, rutile and brookite are three crystals", [me.compare_crystals(x, y)["same"] for x, y in ((A, R), (R, B), (B, A))] == [False] * 3)
other_u = plain(crystal(["Ti", "O"], [(0, 0, 0), (0, 0, .16)], spacegroup=141, cellpar=[3.785, 3.785, 9.51, 90, 90, 90]))
other_c = plain(crystal(["Ti", "O"], [(0, 0, 0), (0, 0, .208)], spacegroup=141, cellpar=[4.2, 4.2, 7.72, 90, 90, 90]))
check("the same space group is not enough: atoms elsewhere, another c/a", (me.compare_crystals(A, other_u)["why"], me.compare_crystals(A, other_c)["why"]) == ("distances", "cell"))
left = Q.copy()
left.set_scaled_positions(-Q.get_scaled_positions())
check("left and right quartz count as the same", me.compare_crystals(Q, left)["same"])
check("formula: the smallest whole numbers", me.formula_of(A) == "O2Ti" and me.formula_of(bulk("Cu", cubic=True)) == "Cu")


# ---- the matrix along the same axes --------------------------------------------------------------------------------------
def result_of(atoms, C):
    """An elastic result with the matrix C along the axes of the crystal."""
    return {**w.axes_fields(w.crystal_axes(atoms)), "c_gpa": np.asarray(C, float).tolist()}


def matrix(**c):
    M = np.zeros((6, 6))
    for k, v in c.items():
        i, j = int(k[1]) - 1, int(k[2]) - 1
        M[i, j] = M[j, i] = v
    return M


P = matrix(c11=270, c22=270, c33=480, c12=178, c13=146, c23=146, c44=123, c55=123, c66=193)                # rutile-like: c < a
ops = me.point_group(R)
got, why = me.to_our_axes(P, result_of(R, P), ops)
check("tetragonal: the IEEE axes are ours", why == "" and np.abs(got - P).max() < 1e-6, why)
old = w.rotate_stiffness(P, np.eye(3)[[2, 0, 1]])
got, why = me.to_our_axes(old, result_of(R, P), ops)
check("tetragonal entry with the fourfold axis left along x: put right", abs(old[0, 0] - 480) < 1e-6 and why == "" and np.abs(got - P).max() < 1e-6, (why, got))
bad = P.copy()
bad[0, 0] = 400
check("a matrix without the symmetry of the crystal is refused", me.to_our_axes(bad, result_of(R, P), ops) == (None, "matrix"))
O = matrix(c11=300, c22=250, c33=220, c12=110, c13=100, c23=90, c44=60, c55=70, c66=80)                       # a 9.17, b 5.45, c 5.14: IEEE z along c, x along b, y along a
ieee = matrix(c11=250, c22=300, c33=220, c12=110, c13=90, c23=100, c44=70, c55=60, c66=80)
got, why = me.to_our_axes(ieee, result_of(B, O), me.point_group(B))
check("orthorhombic: the axes are exchanged (z the shortest, x the middle, y the longest edge)", why == "" and np.abs(got - O).max() < 1e-6, (why, got))
near = B.copy()
near.set_cell([9.174, 5.16, 5.138], scale_atoms=True)
check("orthorhombic with two edges almost equal: no comparison of Cij", me.to_our_axes(ieee, result_of(near, O), [])[1] == "edges")
T = matrix(c11=497, c22=497, c33=501, c12=163, c13=116, c23=116, c44=147, c55=147, c66=167, c14=22, c24=-22, c56=22)
AL = CRYSTALS["corundum"]
flip = w.rotate_stiffness(T, np.diag([-1.0, -1.0, 1.0]))
got, why = me.to_our_axes(flip, result_of(AL, T), me.point_group(AL))
check("trigonal: the sign of C14 as in our result", abs(flip[0, 3] + 22) < 1e-6 and why == "" and np.abs(got - T).max() < 1e-6, (why, got))
Z = CRYSTALS["baddeleyite"]
check("monoclinic: only the moduli", me.to_our_axes(O, result_of(Z, O), [])[1] == "system")


# ---- the answers of the Materials Project --------------------------------------------------------------------------------
ASKED, MODE = [], {"v": "ok"}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        ASKED.append((u.path, q, self.headers.get("x-api-key")))
        v, code = MODE["v"], 200
        el = json.loads(json.dumps(FIX["elasticity"]))
        if v == "impossible":
            el[0]["bulk_modulus"] = {"voigt": 12364.0, "reuss": 12364.0, "vrh": 12364.0}
        if v == "deprecated":
            el[0].update(deprecated=True)
        if u.path.endswith("/heartbeat"):
            body = {"db_version": "2026_04_13"}
        elif u.path.endswith("/elasticity/"):
            body = {"data": [] if v == "no_data" else el}
        else:
            body = {"data": {"no_match": FIX["summary"][1:], "none": []}.get(v, FIX["summary"])}
        if self.headers.get("x-api-key") != "k" * 32 or v == "key":
            code = 403
        raw = b"<html>busy</html>" if v == "broken" else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("content-length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


srv = HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL, KEY = f"http://127.0.0.1:{srv.server_port}/materials/summary/", "k" * 32


def ask(v, key=KEY, res=None):
    MODE["v"] = v
    ASKED.clear()
    return me.fetch(res or r, key, endpoint=URL)


ok = ask("ok")
rows = {k: (x, y, d) for k, _u, x, y, d, _n in me.rows(r, ok)}
check("the same crystal is found, K and G are those of the entry", ok["status"] == "ok" and ok["match"] == "mp-30" and rows["en_k"][:2] == (r["k_hill_gpa"], 130.096) and abs(rows["en_k"][2] - 100 * (r["k_hill_gpa"] / 130.096 - 1)) < 1e-6, ok)
check("its Debye temperature is the one of the Materials Project's code", abs(rows["en_theta"][1] - FIX["emmet"]["debye_temperature"]) < 0.1, rows)
check("C11, C12, C44 side by side", [x[0] for x in me.constants(r, ok)] == ["C11", "C12", "C44"] and [x[2] for x in me.constants(r, ok)] == [166.0, 112.0, 85.0], me.constants(r, ok))
check("the version of the database is kept", ok["db_version"] == "2026.04.13")
check("sent: only the formula and the numbers of the entries found", [sorted(q) for _p, q, _k in ASKED] == [["_fields", "_limit", "_skip", "formula"], [], ["_fields", "_limit", "material_ids"]]
      and ASKED[0][1]["formula"] == "Cu" and ASKED[2][1]["material_ids"] == "mp-30", ASKED)
for v, st in (("no_data", "no_data"), ("no_match", "no_match"), ("none", "none"), ("impossible", "bad"), ("deprecated", "bad")):
    x = ask(v)
    check(f"{v}: no column, nothing filled in", x["status"] == st and "moduli" not in x and all(y is None and d is None for _k, _u, _o, y, d, _n in me.rows(r, x)) and me.constants(r, x) == [], x)
for v, key, word in (("key", KEY, "401"), ("ok", "wrong", "401"), ("broken", KEY, "could not be read"), ("ok", " ", "no API key")):
    try:
        ask(v, key)
        said = ""
    except mp_refs.MPError as exc:
        said = str(exc)
    check(f"an error that says what is wrong, without the key ({word})", word in said and KEY not in said and "wrong" not in said, said)
try:
    me.fetch(r, KEY, endpoint="http://127.0.0.1:9/materials/summary/")
    said = ""
except mp_refs.MPError as exc:
    said = str(exc)
check("no connection: an error, not a crash", "no connection" in said, said)
check("kept in the folder of the step and read again", me.load(step) is None and me.save(step, ok) and me.load(step) == json.loads(json.dumps(ok)) and me.file_of(step).parent == f.parent)
me.file_of(step).unlink()

# ---- the window ----------------------------------------------------------------------------------------------------------
try:
    import tkinter as tk
    from tkinter import ttk
    root = tk.Tk()
except Exception as exc:                                                 # no Tk or no display
    print(f"SKIP: the window part ({type(exc).__name__})")
else:
    from ui import theme
    from ui.workbench import results_window as rw
    root.withdraw()
    theme.apply_ttk(root)
    texts = lambda x: ([str(x.cget("text"))] if isinstance(x, (tk.Label, ttk.Button)) else []) + [s for c_ in x.winfo_children() for s in texts(c_)]  # noqa: E731
    entries = lambda x: ([x] if isinstance(x, ttk.Entry) else []) + [s for c_ in x.winfo_children() for s in entries(c_)]  # noqa: E731

    def settle(win, until=lambda: False, n=12):
        t0 = time.time()
        while time.time() - t0 < 20 and not until():
            win.update()
            time.sleep(0.02)
            n -= 1
            if n < 0 and until() is False and not win.mp_busy:
                break

    def opened(data, lang):
        i18n.set_language(lang)
        win = rw.WorkflowResultsWindow(root, data)
        win.mp_endpoint = URL
        win.geometry("1000x700")
        settle(win)
        tab = next((k for k in win.page.nb.tabs() if win.page.nb.tab(k, "text") in ("Mühendislik özeti", "Engineering summary")), None)
        if tab:
            win.page.nb.select(tab)
        settle(win)
        return win, (win.page.nb.nametowidget(tab) if tab else None)

    def tab_of(win):
        return win.page.nb.nametowidget(win.page.nb.select())

    def table(win, name):
        return next(((c_, x) for n, c_, x in win.page.tables if n == name), (None, None))

    for lang, ductile, label_ in (("tr", "sünek davranış", "Değerleri getir"), ("en", "ductile behaviour", "Get the values")):
        step.pop("_mp_elastic", None)
        me.file_of(step).unlink(missing_ok=True)
        mp_refs.save_key("")
        win, tab = opened(cu, lang)
        said = " ".join(texts(tab))
        cols, rows_ = table(win, "engineering")
        check(f"{lang}: the summary before asking: two columns, a warning for a ductile metal, a field for the key", len(cols) == 2 and len(rows_) == 12 and ductile in said and len(entries(tab)) == 1 and label_ in said, (cols, said))
        MODE["v"] = "ok"
        win.fetch_elastic(step, r, KEY)
        settle(win, lambda: not win.mp_busy)
        settle(win)
        cols, rows_ = table(win, "engineering")
        said = " ".join(texts(tab_of(win)))
        check(f"{lang}: the column beside ours names the entry and the method; the tab stays open, the key is kept", len(cols) == 4 and cols[2] == "Materials Project mp-30 (DFT, PBE)" and all(len(x) == 4 for x in rows_)
              and "mp-30 (Cu, Fm-3m)" in said and mp_refs.load_key() == KEY and not entries(tab_of(win)), (cols, said))
        check(f"{lang}: Cij and the list of the entries", len(table(win, "mp_constants")[1]) == 3 and len(table(win, "mp_entries")[1]) == 3 and me.file_of(step).exists())
        win.close()
        step.pop("_mp_elastic")
        win, tab = opened(cu, lang)
        check(f"{lang}: opened again, the column is there without asking", len(table(win, "engineering")[0]) == 4)
        MODE["v"] = "key"
        win.fetch_elastic(step, r, "wrong")
        settle(win, lambda: not win.mp_busy)
        settle(win)
        said = " ".join(texts(tab_of(win)))
        check(f"{lang}: a refused key: said, the field is back, the column stays", ("kabul edilmedi" in said or "not accepted" in said) and len(entries(tab_of(win))) == 1 and len(table(win, "engineering")[0]) == 4 and mp_refs.load_key() == KEY, said)
        step.pop("_mp_error", None)
        for v, words in (("no_data", ("elastik verisi yok", "no elastic data")), ("no_match", ("hiçbiri sizin kristaliniz değil", "none is your crystal")), ("none", ("formüllü kayıt yok", "no entry with the formula")),
                         ("impossible", ("K = 12364 GPa", "K = 12364 GPa"))):
            MODE["v"] = v
            win.fetch_elastic(step, r, KEY)
            settle(win, lambda: not win.mp_busy)
            settle(win)
            said = " ".join(texts(tab_of(win)))
            check(f"{lang}: {v}: said plainly, no column", words[lang == "en"] in said and len(table(win, "engineering")[0]) == 2, said)
        win.close()
        x, tab = opened({"structures": [{"name": "bcc", "formula": "Cu2", "steps": [bcc]}]}, lang)
        said = " ".join(texts(tab))
        check(f"{lang}: an unstable crystal: a message, no numbers", ("mekanik olarak kararsız" in said or "mechanically unstable" in said) and table(x, "engineering") == (None, None) and not entries(tab), said)
        x.close()
        older = json.loads(json.dumps(step))
        for k in ("engineering", "structure"):
            older["results"].pop(k)
        x, tab = opened({"structures": [{"name": "Cu", "formula": "Cu", "steps": [older]}]}, lang)
        said = " ".join(texts(tab))
        check(f"{lang}: a result of an older version asks to run the step again", "yeniden çalıştırın" in said or "Run the elastic step again" in said, said)
        x.close()
    root.destroy()

srv.shutdown()
n_bad = sum(not ok_ for _n, ok_ in results)
print(f"{len(results) - n_bad}/{len(results)} passed")
sys.exit(1 if n_bad else 0)
