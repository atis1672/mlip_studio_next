"""Formation energy and energy above the convex hull with references from the same model (plan stage 33), and the
optional download of competing phases from the Materials Project.

Worker part (EMT stands in for a model): Cu3Au against Cu, Au and CuAu (L1₀) from a reference folder; a file with
other elements is skipped; the formation energy adds up from the reported energies; the hull, the decomposition and
the error bars (committee EMT × 1.02 / × 0.98: the spread is 2 % of ΔH_f). A strained CuAu sits above the hull by
exactly its strain energy and decomposes into the relaxed CuAu. Elements only: a warning says so.
Program part: the linear-programming hull on a made-up system, settings, capability, methods.txt, the Materials Project
client against a local server (sub-systems, key header, paging, a refused key without the key in the message, files).
Window part (needs a display): the results page with the hull plot, Analysis menu entry, the download window.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import json, os, subprocess, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
WORKER = ROOT / "services/calculators/mlip_worker.py"
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


from ase import Atoms
from ase.build import bulk
from ase.io import write

tmp = Path(tempfile.mkdtemp(prefix="hull_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
refs = tmp / "refs"
refs.mkdir()
cu3au = Atoms("Cu3Au", scaled_positions=[[0, .5, .5], [.5, 0, .5], [.5, .5, 0], [0, 0, 0]], cell=[3.75] * 3, pbc=True)
write(tmp / "Cu3Au.cif", cu3au)
cuau = Atoms("Cu2Au2", scaled_positions=[[0, .5, .5], [.5, 0, .5], [0, 0, 0], [.5, .5, 0]], cell=[3.9] * 3, pbc=True)
write(refs / "CuAu_L10.cif", cuau)
write(refs / "Au_fcc.cif", bulk("Au", "fcc", a=4.08, cubic=True))
write(refs / "NaCl.cif", bulk("NaCl", "rocksalt", a=5.6))
(refs / "notes.txt").write_text("not a structure", encoding="utf-8")
S = lambda i, **p: {"id": i, "params": p}


def run(spec, name):
    d = tmp / name
    spec = dict(spec, output_dir=str(d))
    (tmp / f"{name}.json").write_text(json.dumps(spec), encoding="utf-8")
    p = subprocess.run([sys.executable, "-u", str(WORKER), str(tmp / f"{name}.json"), str(tmp / f"{name}_out.json")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    res = json.loads((d / "results.json").read_text(encoding="utf-8"))
    return p, res, res["structures"][0]["steps"][0]


base = {"structure_path": str(tmp / "Cu3Au.cif"), "model_family": "EMT", "model_variant": "", "model_name": "EMT",
        "device": "cpu", "lang": "en", "extras": ["unc"], "errbar_members": ["scale:1.02", "scale:0.98"]}
p, res, st = run(dict(base, steps=[S("hull", refs="folder", ref_dir=str(refs))]), "run1")
r = st.get("results") or {}
check("hull step finished with the folder references; the NaCl file is skipped with a warning",
      st.get("status") == "ok" and r.get("n_folder_refs") == 2 and r.get("skipped") == ["NaCl.cif"]
      and any("NaCl.cif" in w for w in st.get("warnings", [])), (p.stdout + p.stderr)[-800:])
mu = {k: v["e_per_atom_ev"] for k, v in r.get("mu", {}).items()}
check("ΔH_f = E/atom − Σ x·μ with μ the lowest elemental energy per atom",
      abs(r["formation_energy_ev_atom"] - (r["e_per_atom_ev"] - 0.75 * mu["Cu"] - 0.25 * mu["Au"])) < 2e-5
      and mu["Au"] <= min(x["e_per_atom_ev"] for x in r["references"] if x["composition"] == {"Au": 1.0}) + 1e-9)
check("Cu3Au is below the hull of Cu + CuAu (EMT): stable, negative decomposition energy, E_hull 0",
      r["stable"] and r["decomposition_energy_ev_atom"] < 0 and r["e_above_hull_ev_atom"] == 0
      and {d["phase"] for d in r["decomposition"]} == {"CuAu_L10", next(x["name"] for x in r["references"] if x["formula"] == "Cu")})
check("references: each has ΔH_f and its own E_hull; the elements are corners of the hull (0)",
      all(x["e_above_hull_ev_atom"] is not None for x in r["references"])
      and all(x["e_above_hull_ev_atom"] == 0 for x in r["references"] if x["source"] == "builtin"))
eb = (r.get("errorbars") or {}).get("values", {}).get("formation_energy_ev_atom") or {}
check("error bar of ΔH_f from the committee: 2 % of ΔH_f", eb and abs(eb["std"] - 0.02 * abs(r["formation_energy_ev_atom"])) < 2e-4, str(eb))
check("headline and the log", "ΔH_f = " in p.stdout and "E_hull = 0.000" in p.stdout, p.stdout[-400:])

# strained CuAu (no relaxation) against the relaxed CuAu in the folder
strained = cuau.copy()
strained.set_cell(cuau.cell * 1.06, scale_atoms=True)
write(tmp / "CuAu_strained.cif", strained)
p2, res2, st2 = run(dict(base, extras=[], structure_path=str(tmp / "CuAu_strained.cif"),
                         steps=[S("hull", refs="folder", ref_dir=str(refs), relax=False)]), "run2")
r2 = st2.get("results") or {}
ref_l10 = next(x for x in r2.get("references", []) if x["name"] == "CuAu_L10")
check("strained CuAu: above the hull by its strain energy, decomposes into the relaxed CuAu",
      st2.get("status") == "ok" and abs(r2["e_above_hull_ev_atom"] - (r2["e_per_atom_ev"] - ref_l10["e_per_atom_ev"])) < 1e-5
      and r2["e_above_hull_ev_atom"] > 0.01 and not r2["stable"] and [d["phase"] for d in r2["decomposition"]] == ["CuAu_L10"],
      (p2.stdout + p2.stderr)[-500:])
p3, res3, st3 = run(dict(base, extras=[], steps=[S("hull")]), "run3")
r3 = st3.get("results") or {}
check("elements only: result against the elements, with a warning that says so",
      st3.get("status") == "ok" and r3.get("only_elements") and any("Only the elements" in w for w in st3.get("warnings", []))
      and abs(r3["e_above_hull_ev_atom"] - max(0.0, r3["formation_energy_ev_atom"])) < 1e-6)

# ---- program part ----------------------------------------------------------------------------------------------------
import importlib.util
spec_w = importlib.util.spec_from_file_location("mlip_worker_t", WORKER)
w = importlib.util.module_from_spec(spec_w)
spec_w.loader.exec_module(w)
ents = [("A", {"A": 1.0}, 0.0), ("B", {"B": 1.0}, 0.0), ("AB", {"A": .5, "B": .5}, -1.0), ("A3B", {"A": .75, "B": .25}, -0.3)]
eh, mix = w.hull_energy({"A": .75, "B": .25}, [e for e in ents if e[0] != "A3B"], ["A", "B"])
check("linear-programming hull: A3B against A + AB is −0.5 eV/atom, a half-half mixture",
      abs(eh + 0.5) < 1e-9 and {n: round(x, 6) for n, x in mix} == {"A": 0.5, "AB": 0.5}, (eh, mix))
from core.workflow.step_params import defaults_for, validate_params
from core.workflow.calc_catalog import CALC_BY_ID, RUN_ORDER
from core.workflow.capability import capability, OK, NO
from core.models.model_registry import get_model
d = defaults_for("hull")
check("settings: defaults validate; a folder that does not exist is refused",
      not validate_params("hull", d, "bulk") and validate_params("hull", dict(d, refs="folder", ref_dir=str(tmp / "nope")), "bulk"))
mp = get_model("MACE_MP:medium")
check("catalog and capability: runs after the relaxation; bulk yes, slab and molecule no",
      CALC_BY_ID["hull"].category == "basic" and RUN_ORDER.index("hull") > RUN_ORDER.index("cell")
      and capability("hull", mp, "bulk").status == OK and capability("hull", mp, "slab").status == NO
      and capability("hull", mp, "molecule").status == NO)
from core.reports import methods_text as mt
txt = " ".join(mt.build(res, dict(base, steps=[S("hull")]), "JOB_WF_001").split())
check("methods.txt: same model for every reference, no empirical corrections", "same model" in txt and "no empirical energy corrections" in txt, txt[:600])

from core.reports import mp_refs
check("Materials Project: every sub-system, alphabetical", mp_refs.chemsystems(["Ti", "O"]) == ["O", "Ti", "O-Ti"])
seen = []
ti = {"lattice": {"matrix": [[2.95, 0, 0], [-1.475, 2.555, 0], [0, 0, 4.68]]},
      "sites": [{"species": [{"element": "Ti", "occu": 1}], "abc": [1 / 3, 2 / 3, 0.25]},
                {"species": [{"element": "Ti", "occu": 1}], "abc": [2 / 3, 1 / 3, 0.75]}]}
o2 = {"lattice": {"matrix": [[5, 0, 0], [0, 5, 0], [0, 0, 5]]},
      "sites": [{"species": [{"element": "O", "occu": 1}], "abc": [0, 0, 0]}, {"species": [{"element": "O", "occu": 1}], "abc": [0, 0, 0.24]}]}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        q = parse_qs(urlparse(self.path).query)
        seen.append((self.headers.get("x-api-key"), q))
        if self.headers.get("x-api-key") != "GOODKEY":
            self.send_response(403)
            self.end_headers()
            return
        cs, skip = q["chemsys"][0], int(q["_skip"][0])
        data = []
        if cs == "Ti":
            data = [{"material_id": f"mp-{i}", "formula_pretty": "Ti", "structure": ti, "energy_above_hull": 0.0,
                     "formation_energy_per_atom": 0.0, "nsites": 2} for i in range(skip, min(skip + 100, 130))]
        elif cs == "O":
            data = [{"material_id": "mp-12957", "formula_pretty": "O2", "structure": o2, "energy_above_hull": 0.0,
                     "formation_energy_per_atom": 0.0, "nsites": 2}]
        body = json.dumps({"data": data, "meta": {}}).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(body)


srv = HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_address[1]}/materials/summary/"
docs = mp_refs.fetch(["Ti", "O"], "GOODKEY", 0.05, endpoint=url)
qs = [q for _k, q in seen]
check("Materials Project: key in the x-api-key header, E_hull limits and fields asked, paging over 100",
      len(docs) == 131 and all(k == "GOODKEY" for k, _q in seen) and qs[0]["energy_above_hull_max"] == ["0.05"]
      and "structure" in qs[0]["_fields"][0] and any(q["_skip"] == ["100"] for q in qs))
tid = next(x for x in docs if x["formula"] == "Ti")
check("Materials Project: structures rebuilt without pymatgen", tid["atoms"].get_chemical_formula() == "Ti2"
      and abs(tid["atoms"].cell.volume - 2.95 * 2.555 * 4.68) < 1e-3 and abs(tid["atoms"].get_scaled_positions()[0][2] - 0.25) < 1e-9)
try:
    mp_refs.fetch(["Ti"], "WRONG-SECRET", endpoint=url)
    check("Materials Project: a refused key gives a plain message without the key", False)
except mp_refs.MPError as exc:
    check("Materials Project: a refused key gives a plain message without the key", "not accepted" in str(exc) and "WRONG" not in str(exc))
files = mp_refs.save(tmp / "mpref", docs[:2] + docs[-1:], ["Ti", "O"])
check("Materials Project: CIF files and a README with MP's own numbers", len(files) == 3 and all(f.exists() for f in files)
      and "Cite the Materials Project" in (tmp / "mpref" / "README_MP.md").read_text(encoding="utf-8"))

# ---- window part --------------------------------------------------------------------------------------------------
try:
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
except Exception as exc:
    print(f"SKIP window part ({exc})")
    root = None
if root is not None:
    import time
    from services.i18n import i18n
    from ui.workbench.results_window import WorkflowResultsWindow
    i18n.set_language("en", persist=False)
    win = WorkflowResultsWindow(root, res)
    root.update()
    win.tree.selection_set("s0_0")
    win._show()
    root.update()
    nb = win.page.notebook()
    tabs = [nb.tab(i, "text") for i in nb.tabs()]
    check("results window: hull page with the reference table and, for two elements, the hull plot",
          "Stability plot (convex hull)" in tabs and any(n == "hull_references" for n, _c, _r in win.page.tables)
          and any(n == "hull" for n, _f in win.page.figures), str(tabs))
    win.close()

    def settle(ms=300):
        end = time.time() + ms / 1000
        while time.time() < end:
            root.update()
            time.sleep(0.02)
    from ui.workbench.workbench_window import MaterialsWorkbenchApp
    top = tk.Toplevel(root)
    app = MaterialsWorkbenchApp(top)
    settle(500)
    app.load_structure(str(tmp / "Cu3Au.cif"))
    labels = []
    mb = app._menubar
    for j in range(mb.index("end") + 1):
        if mb.type(j) == "cascade" and mb.entrycget(j, "label") == "Analysis":
            m = mb.nametowidget(mb.entrycget(j, "menu"))
            labels = [m.entrycget(k, "label") for k in range(m.index("end") + 1) if m.type(k) == "command"]
    check("Analysis menu: Competing Phases (Materials Project)...", "Competing Phases (Materials Project)..." in labels)
    mw = app.open_mp_refs()
    settle(200)
    check("the download window starts with the elements of the loaded structure", mw.el_var.get() == "Au Cu", mw.el_var.get())
    mw.endpoint = url
    mw.el_var.set("Ti O")
    mw.key_var.set("GOODKEY")
    mw.fetch(wait=True)
    settle(200)
    check("download window: files under References/mp_O-Ti, listed in the table, key saved for next time",
          mw.folder and mw.folder.name == "mp_O-Ti" and mw.folder.parent.name == "References" and len(mw.tree.get_children()) == 131
          and mp_refs.load_key() == "GOODKEY", mw.status.get())
    mw.destroy()
    top.destroy()
    root.destroy()
srv.shutdown()

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
