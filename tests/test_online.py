"""Finding structures online (stage 49), against a local server that answers in the format of COD and of the Materials Project (no internet).
The COD fields and their form ("- O2 Ti -", "has coordinates", numbers as text, null) were taken from a real answer on 2026-12-22."""
import json, os, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
tmp = Path(tempfile.mkdtemp(prefix="online_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
if hasattr(sys.stdout, "reconfigure"):                             # output sent to a file or a pipe on Windows
    sys.stdout.reconfigure(errors="replace")
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (not cond and str(extra)) else ""))


from ase import Atoms
from ase.build import bulk, molecule
from ase.io import read
from ase.spacegroup import crystal
from core.structure import online
from core.structure.online import OnlineError, check_structure, hill, parse_query


def cif(occ_ti="1", extra=""):
    return f"""data_1010942
_cell_length_a 3.785
_cell_length_b 3.785
_cell_length_c 9.514
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_symmetry_space_group_name_H-M 'I 41/a m d :1'
_symmetry_Int_Tables_number 141
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
Ti1 Ti 0 0 0 {occ_ti}
O1 O 0 0 0.208 1
{extra}"""


ENT = [{"file": "1010942", "formula": "- O2 Ti -", "mineral": "Anatase", "sg": "I 41/a m d :1", "celltemp": None, "cellpressure": None, "status": None, "flags": "has coordinates", "vol": "136.3",
        "a": "3.785", "b": "3.785", "c": "9.514", "alpha": "90", "beta": "90", "gamma": "90", "year": "1924", "authors": "Parker, L.", "title": "Anatase", "journal": "Z. Krist.", "volume": "59", "firstpage": "1"},
       {"file": "1234567", "formula": "- O2 Ti -", "mineral": None, "chemname": "titania", "sg": "P 42/m n m", "celltemp": "100(2)", "cellpressure": "5000000", "status": None, "flags": "has coordinates,has disorder",
        "vol": "62.3", "a": "4.59", "b": "4.59", "c": "2.96", "alpha": "90", "beta": "90", "gamma": "90", "year": "2015"},
       {"file": "7654321", "formula": "- O2 Ti -", "status": "retracted", "flags": "has coordinates", "year": "2016"}]
seen = []


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        seen.append((u.path, q, self.headers.get("x-api-key")))
        code, body = 200, b""
        if u.path == "/cod/result":
            body = json.dumps([] if q.get("text") == "nothing" else ENT).encode() if q.get("text") != "broken" else b"<html>busy</html>"
        elif u.path == "/cod/1010942.cif":
            body = cif().encode()
        elif u.path == "/cod/1234567.cif":
            body = cif("0.6", "Fe1 Fe 0 0 0 0.4\n").encode()
        elif u.path == "/mp/":
            if self.headers.get("x-api-key") != "k" * 32:
                code = 403
            a = bulk("Si")
            body = json.dumps({"data": [{"material_id": "mp-149", "formula_pretty": "Si", "energy_above_hull": 0.0, "symmetry": {"symbol": "Fd-3m"}, "nsites": 2,
                                        "structure": {"lattice": {"matrix": a.cell.tolist()}, "sites": [{"species": [{"element": "Si", "occu": 1}], "abc": p.tolist()} for p in a.get_scaled_positions()]}}]}).encode()
        else:
            code = 404
        self.send_response(code)
        self.end_headers()
        self.wfile.write(body)


srv = HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
root_url = f"http://127.0.0.1:{srv.server_port}"
B, MP = root_url + "/cod/", root_url + "/mp/"


def fails(fn):
    try:
        fn()
    except OnlineError as exc:
        return str(exc)
    return ""


check("formula in Hill notation", hill("TiO2") == "O2 Ti" and hill("CH3CH2OH") == "C2 H6 O" and hill("SrTiO3") == "O3 Sr Ti" and hill("anatase") is None, (hill("TiO2"), hill("CH3CH2OH")))
want = {"TiO2": "formula", "BaTiO3": "formula", "Ba Ti O": "elements", "Ti-O": "elements", "anatase": "text", "1010942": "id", "NaCl": "formula", "Cu": "formula", "Ice": "text", "Quartz low": "text"}
got = {k: parse_query(k)[0] for k in want}
check("what was typed is understood", got == want, got)
r = online.search_cod("TiO2", B)
check("COD: formula sent in Hill notation; a retracted entry is left out; ordered ones come first", seen[-1][1].get("formula") == "O2 Ti" and [e.id for e in r] == ["1010942", "1234567"], (seen[-1], [e.id for e in r]))
check("COD: fields read", r[0].formula == "O2 Ti" and r[0].name == "Anatase" and r[0].cell[2] == 9.514 and r[1].disordered and "100 K" in r[1].note and "5 GPa" in r[1].note and "Parker" in r[0].reference, r)
online.search_cod("Ba Ti O", B, True, "221")
check("COD: elements, only these, space group number", seen[-1][1].get("el3") == "O" and seen[-1][1].get("strictmax") == "3" and seen[-1][1].get("space_group_number") == "221", seen[-1])
online.search_cod("Ba Ti O", B, False, "P m -3 m")
check("COD: other elements allowed, space group symbol", "strictmax" not in seen[-1][1] and seen[-1][1].get("spacegroup") == "P m -3 m", seen[-1])
check("nothing found is an empty list", online.search_cod("nothing", B) == [])
check("errors are explained", fails(lambda: online.search_cod("broken", B)) == "on_answer" and fails(lambda: online.search_cod("", B)) == "on_empty"
      and fails(lambda: online.search_cod("TiO2", "http://127.0.0.1:9/")) == "on_offline" and fails(lambda: online.search_mp("Si", "wrong", MP)) == "on_key" and fails(lambda: online.search_mp("quartz", "k", MP)) == "on_mp_text")
f = online.download(r[0], tmp / "S", B)
a = read(f)
check("COD: the file is saved and read as anatase", len(a) == 12 and "COD_1010942" in f.name and not check_structure(a), (f.name, len(a), check_structure(a)))
m = online.search_mp("Si", "k" * 32, MP)
check("Materials Project: structure, energy above hull, file", m[0].id == "mp-149" and "0.000" in m[0].note and len(read(online.download(m[0], tmp / "S"))) == 2, m)
check("only the key of the user goes to the Materials Project, never to COD", all(k is None for p, _q, k in seen if p.startswith("/cod")))

d = read(online.download(r[1], tmp / "S", B))
check("a partly filled site is noticed", any(k == "on_occ" and "Fe 0.40" in kw["s"] for k, kw in check_structure(d)), check_structure(d))
two = Atoms("O2", positions=[[0, 0, 0], [0, 0, 0.4]], cell=[5] * 3, pbc=True)
check("overlapping atoms are noticed; normal molecules, H2 and crystals are not", [k for k, _ in check_structure(two)] == ["on_close"]
      and not any(check_structure(x) for x in (molecule("H2O"), molecule("H2"), molecule("CO"), bulk("Cu"), crystal("C", [(0, 0, 0)], spacegroup=227, cellpar=[3.567] * 3 + [90] * 3))))
from core.structure.prototypes import prototypes, write_prototypes
from ase.neighborlist import neighbor_list as _nl
_p = prototypes("Pt")
_cn = {k: len(_nl("i", a_, 1.05 * min(_nl("d", a_, 4.0)))) / len(a_) for k, a_ in _p.items()}
check("structures of an element: neighbours 6, 8, 12, 12, 4", _cn == {"sc": 6, "bcc": 8, "fcc": 12, "hcp": 12, "diamond": 4}, _cn)
check("structures of an element: five files", len(list(write_prototypes("pt", tmp).glob("Pt_*.cif"))) == 5)
src = (ROOT / "core/workflow/preflight.py").read_text(encoding="utf-8")
check("the check before a run asks about such structures", '("on_occ", "on_close")' in src)

if os.environ.get("DISPLAY") or sys.platform in ("win32", "darwin"):
    import tkinter as tk
    try:
        root = tk.Tk()
    except tk.TclError:
        root = None
    if root is not None:
        from services.i18n import i18n
        from ui.workbench.workbench_window import MaterialsWorkbenchApp
        i18n.set_language("en", persist=False)
        app = MaterialsWorkbenchApp(tk.Toplevel(root))

        def settle(sec=0.4):
            end = time.time() + sec
            while time.time() < end:
                root.update()
                time.sleep(0.02)
        settle()
        win = app.open_online()
        win.base, win.mp_endpoint = B, MP
        win.q_var.set("TiO2")
        win.search(wait=True)
        settle(0.2)
        check("window: ordered entry shown, the disordered one hidden and counted", len(win.shown) == 1 and "1 disordered" in win.status.get(), win.status.get())
        win.get(True, wait=True)
        settle(0.3)
        check("window: downloaded into the project and loaded", "COD_1010942" in str(app.active_structure_id) and win.file.parent.name == "Structures" and win.file.exists(), app.active_structure_id)
        win.ord_var.set(False)
        win._fill()
        win.tree.selection_set("1")
        settle(0.1)
        win.get(True, wait=True)
        check("window: a disordered structure is loaded with a warning", "partly filled" in win.status.get(), win.status.get())
        win.q_var.set("nothing")
        win.search(wait=True)
        check("window: nothing found is said", "Nothing found" in win.status.get())
        win.destroy()
        root.destroy()
srv.shutdown()
bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
