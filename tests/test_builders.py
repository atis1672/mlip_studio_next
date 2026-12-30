"""Slab and defect builders and the defect formation energy with chemical potentials (plan stage 34).

Builders (ASE only): MgO (100) and (110) have one non-polar termination; (111) has an Mg and an O termination and is
polar (Tasker III); anatase (101) and (001) list several terminations, the chosen layer is on top, the thickness and
vacuum are as asked, a non-stoichiometric slab is reported; bottom layers can be fixed. Defects: the supercell is at
least the asked size, the site classes of anatase are Ti and O, vacancy / substitution / interstitial / antisite change
the right atoms, and the host is saved beside the defect with a note that names it.
Worker part (EMT stands in for a model): Cu3Au; the chemical-potential limits follow from the host formation energy
(Cu-rich: Δμ_Cu = 0, Δμ_Au = ΔH_f / x_Au), each limit is one row, the vacancy energy follows E_f = E_d − E_h + μ, an
antisite does not depend on μ, a dopant sits at its own element, own μ values work, and the host is found from the note.
Window part (needs a display): Structure > Slab and Defect Builder, a slab and a defect saved and loaded.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
WORKER = ROOT / "services/calculators/mlip_worker.py"
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


from ase import Atoms
from ase.build import bulk
from ase.io import read, write
from ase.spacegroup import crystal
from core.structure import builders as bd

tmp = Path(tempfile.mkdtemp(prefix="builders_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"

mgo = bulk("MgO", "rocksalt", a=4.21, cubic=True)
t100, t111 = bd.terminations(mgo, (1, 0, 0)), bd.terminations(mgo, (1, 1, 1))
s100 = bd.build_slab(mgo, (1, 0, 0), 3, 15.0)
r100 = bd.slab_report(s100, mgo)
check("MgO (100): one mixed termination, symmetric, stoichiometric, not polar",
      len(t100) == 1 and r100["symmetric"] and r100["stoichiometric"] and not r100["polar"], (t100, r100))
check("MgO (111): an Mg and an O termination, each polar (Tasker III)",
      sorted(x["label"] for x in t111) == ["Mg4", "O4"]
      and all(bd.slab_report(bd.build_slab(mgo, (1, 1, 1), 3, 15.0, termination=x["index"]), mgo)["polar"] for x in t111))
check("MgO (110): not polar", not bd.slab_report(bd.build_slab(mgo, (1, 1, 0), 3, 15.0), mgo)["polar"])
anat = crystal(["Ti", "O"], basis=[(0, 0, 0), (0, 0, 0.208)], spacegroup=141, cellpar=[3.785, 3.785, 9.514, 90, 90, 90])
ok_top = True
for hkl in ((1, 0, 1), (0, 0, 1)):
    for x in bd.terminations(anat, hkl):
        r = bd.slab_report(bd.build_slab(anat, hkl, 2, 15.0, termination=x["index"]), anat)
        ok_top &= (r["top"] == x["label"])
check("anatase (101) and (001): several terminations, the chosen layer is on top",
      ok_top and len(bd.terminations(anat, (1, 0, 1))) >= 2 and len(bd.terminations(anat, (0, 0, 1))) >= 2)
s = bd.build_slab(anat, (1, 0, 1), 1, 20.0, repeat=(2, 1), min_thickness=12.0)
r = bd.slab_report(s, anat)
check("thickness at least as asked (units added), vacuum as asked, in-plane repeat",
      r["thickness_a"] >= 12.0 - 3.6 and abs(r["vacuum_a"] - 20.0) < 1.0 and abs(s.cell.lengths()[0] - 2 * bd.oriented_unit(anat, (1, 0, 1)).cell.lengths()[0]) < 1e-6
      and s.info["slab"]["repeat_units"] >= 3, (r["thickness_a"], r["vacuum_a"], s.info["slab"]))
cut = s.copy()
del cut[[a.index for a in cut if a.symbol == "O"][:1]]
check("a slab with an atom less is reported as not stoichiometric", not bd.slab_report(cut, anat)["stoichiometric"])
fixed = bd.bottom_fixed_layers(s, 2)
check("bottom layers fixed", len(fixed) > 0 and max(s.positions[fixed, 2]) < s.positions[:, 2].mean())

sc = bd.auto_supercell(anat, 10.0)
check("supercell: plane spacings at least 10 Å (anatase 3x3x2)", sc == (3, 3, 2), sc)
cls = bd.site_classes(anat)
check("site classes of anatase: one Ti and one O class", [(c["element"], len(c["indices"])) for c in cls] == [("Ti", 4), ("O", 8)], cls)
host = anat.repeat(sc)
host.info["supercell"] = "3x3x2"
v, dv = bd.make_defect(host, "vacancy", 0)
sb, ds = bd.make_defect(host, "substitution", 0, "Nb")
it, di = bd.make_defect(host, "interstitial", 0, "H")
o = bd.nearest_other(host, 0)
an, da = bd.make_defect(host, "antisite", 0, other=o)
d_min = min(it.get_distances(len(it) - 1, range(len(host)), mic=True))
check("defects: vacancy, substitution, interstitial in the largest void, antisite with the nearest O",
      len(v) == len(host) - 1 and dv == "V_Ti" and sb[0].symbol == "Nb" and ds == "Nb_Ti" and len(it) == len(host) + 1
      and di == "H_i" and d_min > 1.5 and an[0].symbol == "O" and an[o].symbol == "Ti" and da == "O_Ti+Ti_O", (d_min, da))
files = bd.save_defect(tmp / "proj" / "Structures", "anatase", host, v, dv)
note = json.loads(files["json"].read_text(encoding="utf-8"))
check("saved: defect, host supercell and a note that names the host",
      files["defect"].exists() and files["host"].exists() and note["host"] == files["host"].name and note["supercell"] == "3x3x2"
      and len(read(files["host"])) == len(host))

# ---- worker part ---------------------------------------------------------------------------------------------------
cu3au = Atoms("Cu3Au", scaled_positions=[[0, .5, .5], [.5, 0, .5], [.5, .5, 0], [0, 0, 0]], cell=[3.75] * 3, pbc=True)
h = cu3au.repeat((2, 2, 2))
h.info["supercell"] = "2x2x2"
au = [a.index for a in h if a.symbol == "Au"][0]
made = {}
for kind, kw in (("vacancy", {}), ("antisite", {"other": bd.nearest_other(h, au)}), ("substitution", {"element": "Ag"})):
    d, desc = bd.make_defect(h, kind, au, **kw)
    made[kind] = bd.save_defect(tmp / "cuau", "Cu3Au", h, d, desc)


def run(structure, params, name):
    out = tmp / name
    spec = {"structure_path": str(structure), "model_family": "EMT", "model_variant": "", "model_name": "EMT", "device": "cpu",
            "lang": "en", "extras": [], "output_dir": str(out), "steps": [{"id": "defect", "params": params}]}
    (tmp / f"{name}.json").write_text(json.dumps(spec), encoding="utf-8")
    p = subprocess.run([sys.executable, "-u", str(WORKER), str(tmp / f"{name}.json"), str(tmp / f"{name}_o.json")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    st = json.loads((out / "results.json").read_text(encoding="utf-8"))["structures"][0]["steps"][0]
    return p, st, st.get("results") or {}


p, st, r = run(made["vacancy"]["defect"], {}, "vac")
lim = {x["limit"]: x for x in r.get("limits", [])}
check("vacancy: the host is found from the note; two limits for a binary (each named both ways)",
      st.get("status") == "ok" and r["host_file"] == made["vacancy"]["host"].name and len(lim) == 2
      and all(" / " in k for k in lim), (p.stdout + p.stderr)[-700:])
dh = r.get("host_formation_ev_atom", 0)
curich = next((x for k, x in lim.items() if "Cu-rich" in k), {})
check("limits: Cu-rich has Δμ_Cu = 0 and Δμ_Au = ΔH_f / x_Au", curich and abs(curich["dmu"]["Cu"]) < 1e-6
      and abs(curich["dmu"]["Au"] - dh / 0.25) < 2e-4, (curich, dh))
mu_au = r["mu0"]["Au"]["e_per_atom_ev"]
check("vacancy: E_f = E_d − E_h + μ_Au at every limit",
      all(abs(x["e_f_ev"] - (r["e_defect_ev"] - r["e_host_ev"] + mu_au + x["dmu"]["Au"])) < 2e-4 for x in lim.values())
      and r["change"] == {"Au": -1})
p, st, r = run(made["antisite"]["defect"], {}, "anti")
check("antisite: no atoms change, E_f the same at every limit", st.get("status") == "ok" and r["change"] == {}
      and len({x["e_f_ev"] for x in r["limits"]}) == 1)
p, st, r = run(made["substitution"]["defect"], {}, "sub")
check("dopant: Ag at its own element (Δμ = 0), with a warning", st.get("status") == "ok" and r["change"] == {"Ag": 1, "Au": -1}
      and all(x["dmu"]["Ag"] == 0 for x in r["limits"]) and any("not in the host" in w for w in st.get("warnings", [])))
p, st, r = run(made["vacancy"]["defect"], {"mu_mode": "custom", "mu_text": "Au=-1.5, Cu=-1.0",
                                            "host_file": str(made["vacancy"]["host"])}, "custom")
check("own μ values: one row, E_f = E_d − E_h + μ_Au(own)", st.get("status") == "ok" and len(r["limits"]) == 1
      and abs(r["limits"][0]["e_f_ev"] - (r["e_defect_ev"] - r["e_host_ev"] - 1.5)) < 2e-4)
p, st, r = run(made["vacancy"]["defect"], {"mu_mode": "custom", "mu_text": "Cu=-1.0"}, "custom_missing")
check("own μ values missing for a changed element: a clear error", st.get("status") == "failed" and "No μ given for: Au" in st.get("error", ""),
      st.get("error", ""))

from core.workflow.step_params import defaults_for, validate_params
from core.workflow.capability import capability, OK, NO
from core.models.model_registry import get_model
check("settings validate; bulk and slab allowed, molecule not",
      not validate_params("defect", defaults_for("defect"), "bulk")
      and capability("defect", get_model("MACE_MP:medium"), "bulk").status == OK
      and capability("defect", get_model("MACE_MP:medium"), "slab").status != NO
      and capability("defect", get_model("MACE_MP:medium"), "molecule").status == NO)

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
    from services.i18n.i18n import t
    from ui.workbench.workbench_window import MaterialsWorkbenchApp
    i18n.set_language("en", persist=False)

    def settle(ms=300):
        end = time.time() + ms / 1000
        while time.time() < end:
            root.update()
            time.sleep(0.02)
    write(tmp / "MgO.cif", mgo)
    top = tk.Toplevel(root)
    app = MaterialsWorkbenchApp(top)
    settle(500)
    app.load_structure(str(tmp / "MgO.cif"))
    w = app.open_builder()
    settle(200)
    w.hkl_var.set("111")
    settle(100)
    check("window: (111) lists two terminations", len(w.term_cb.cget("values")) == 2, w.term_cb.cget("values"))
    w.build_slab()
    check("window: slab built, reported polar", w.slab is not None and "POLAR" in w.slab_info.get(), w.slab_info.get())
    p_slab = w.save_slab()
    settle(200)
    check("window: slab saved in Structures and loaded", p_slab and p_slab.exists() and p_slab.parent.name == "Structures"
          and any(str(v.get("path")) == str(p_slab) for v in app.structures.values()))
    w.kind_var.set(t("bd_kind_substitution"))
    w.el_var.set("Ca")
    w.site_cb.current(0)
    w.build_defect()
    f = w.save_defect()
    settle(200)
    check("window: substitution in a ≥10 Å supercell saved with its host",
          f and f["defect"].exists() and f["host"].exists() and "Ca_Mg" in f["defect"].name and len(read(f["defect"])) == 216,
          w.defect_info.get())
    w.destroy()
    top.destroy()
    root.destroy()

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
