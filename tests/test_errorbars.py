"""Error bars from a model committee and the out-of-distribution warning (plan stage 30).

Worker part: with "uncertainty" ticked, other models of the same family evaluate the geometries each step's property
came from, and the property gets the spread over the models as an error bar. The test committee is EMT times 1.02 and
times 0.98, so the expected spreads are known exactly: energies, bulk modulus, elastic constants and the vacancy energy
scale with the factor (spread = 2 % of the value), the equilibrium volume does not move. A rattled structure with a
committee that disagrees strongly gives the out-of-distribution warning. Program part: which models make a committee,
the capability text, methods.txt. Window part (needs a display): the "Error bars" tab of the results window.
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


from ase.build import bulk
from ase.io import write

tmp = Path(tempfile.mkdtemp(prefix="errbars_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
write(tmp / "Cu.cif", bulk("Cu", "fcc", a=3.62, cubic=True))
S = lambda i, **p: {"id": i, "params": p}


def run(spec, name):
    d = tmp / name
    spec = dict(spec, output_dir=str(d))
    (tmp / f"{name}.json").write_text(json.dumps(spec), encoding="utf-8")
    p = subprocess.run([sys.executable, "-u", str(WORKER), str(tmp / f"{name}.json"), str(tmp / f"{name}_out.json")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    res = json.loads((d / "results.json").read_text(encoding="utf-8"))
    return p, res, {s["id"]: s for s in res["structures"][0]["steps"]}


base = {"structure_path": str(tmp / "Cu.cif"), "model_family": "EMT", "model_variant": "", "model_name": "EMT",
        "device": "cpu", "lang": "en", "extras": ["unc"], "errbar_members": ["scale:1.02", "scale:0.98"]}
p, res, st = run(dict(base, steps=[S("cell", fmax=0.01), S("eos", points=7), S("elastic", points="2"),
                                   S("vac", index=1, supercell="2x2x2")]), "run1")
eb = {k: (v.get("results") or {}).get("errorbars") or {} for k, v in st.items()}
check("every step finished and has error bars from 3 models (main + 2)",
      all(v["status"] == "ok" for v in st.values()) and all(len(e.get("members", [])) == 3 for e in eb.values()),
      (p.stdout + p.stderr)[-600:])
bv = eb["eos"]["values"]
B = st["eos"]["results"]["bulk_modulus_gpa"]
check("EOS: B ± equals 2 % of B (energies scaled by 1.02 / 0.98), V0 does not move",
      abs(bv["bulk_modulus_gpa"]["std"] - 0.02 * B) < 0.01 * B * 0.02 + 1e-3 and bv["v0_a3"]["std"] < 1e-6, str(bv))
ev = eb["elastic"]["values"]
check("elastic: C11, K_H, G_H, E get ± of 2 % of their values",
      all(abs(ev[k]["std"] - 0.02 * abs(ev[k]["value"])) < 0.02 for k in ("c11_gpa", "k_hill_gpa", "g_hill_gpa", "young_gpa")), str(ev)[:400])
vv = eb["vac"]["values"]["e_vacancy_ev"]
check("vacancy: E_f ± is 2 % of E_f, the main model's value is the reported one",
      abs(vv["std"] - 0.02 * vv["value"]) < 1e-3 and vv["value"] == st["vac"]["results"]["e_vacancy_ev"], str(vv))
cv = eb["cell"]["values"]
check("relaxed cell: energy per atom and pressure get error bars; no out-of-distribution warning for bulk Cu",
      "energy_per_atom_ev" in cv and "pressure_gpa" in cv and not any(e.get("out_of_distribution") for e in eb.values()))
check("each error bar keeps the members' own values", set(bv["bulk_modulus_gpa"]["members"]) == set(eb["eos"]["members"]))
check("the log names the members and the error bars", "committee member EMT/scale:1.02 ready" in p.stdout
      and "Error bars (EOS): V0 ±0 Å³, B ±" in p.stdout, p.stdout[-800:])

rat = bulk("Cu", "fcc", a=3.62, cubic=True).repeat((2, 2, 2))
rat.rattle(0.15, seed=3)
write(tmp / "rattled.cif", rat)
p2, res2, st2 = run(dict(base, structure_path=str(tmp / "rattled.cif"), errbar_members=["scale:1.6", "scale:0.5"],
                         steps=[S("sp")]), "run2")
e2 = st2["sp"]["results"]["errorbars"]
check("out of distribution: when the models disagree on the forces, the step warns and says to check with DFT",
      e2["out_of_distribution"] and e2["force_spread_max_ev_a"] > 0.15 and any("outside the training data" in w for w in st2["sp"]["warnings"]),
      str(e2)[:300])
p3, res3, st3 = run(dict(base, extras=[], steps=[S("sp")]), "run3")
check("without 'uncertainty' ticked there are no error bars (nothing extra is computed)",
      "errorbars" not in st3["sp"]["results"])
p4, res4, st4 = run(dict(base, errbar_members=["scale:1.02", "scale:broken"], steps=[S("sp")]), "run4")
check("a member that does not load is left out with a warning; the others still give error bars",
      len(st4["sp"]["results"]["errorbars"]["members"]) == 2 and "could not be loaded" in p4.stdout)

# ---- program part ----------------------------------------------------------------------------------------------------
from core.models.model_registry import get_model, spread_members
from core.workflow.capability import capability, OK
from core.reports import methods_text as mt
check("committee members: SevenNet, ORB, MatterSim, CHGNet get other models of their own family",
      spread_members(get_model("SevenNet:7net-0")) == ["7net-0_22may2024", "7net-l3i5"]
      and spread_members(get_model("MatterSim:MatterSim-v1.0.0-1M")) == ["MatterSim-v1.0.0-5M"]
      and spread_members(get_model("CHGNet:0.3.0")) == ["0.2.0"]
      and all(v.startswith("orb-v3") and "omol" not in v for v in spread_members(get_model("ORB:orb-v3-conservative-inf-omat"))))
check("committee members: MACE-MP takes its committee checkpoints; no licence that needs accepting is added unasked",
      spread_members(get_model("MACE_MP:medium")) == ["small", "large"]
      and "small-omat-0" not in spread_members(get_model("MACE_MP:medium-mpa-0"))
      and "medium-omat-0" in spread_members(get_model("MACE_MP:small-omat-0")))
check("committee members: no r2SCAN, built-in D3, multi-fidelity or molecular model is mixed in",
      spread_members(get_model("CHGNet:r2scan")) == [] and spread_members(get_model("ORB:orb-d3-v2")) == []
      and spread_members(get_model("SevenNet:7net-omni")) == [] and spread_members(get_model("ORB:orb-v3-conservative-omol")) == ["orb-v3-direct-omol"])
check("capability: 'uncertainty' is now available for SevenNet, MatterSim and CHGNet",
      all(capability("unc", get_model(k), "bulk").status == OK for k in ("SevenNet:7net-0", "MatterSim:MatterSim-v1.0.0-1M", "CHGNet:0.3.0")))
txt = " ".join(mt.build(res, dict(base, steps=[]), "JOB_WF_001").split())
check("methods.txt explains the error bars and that they are a lower bound", "sample standard deviation" in txt
      and "lower bound" in txt and "scale:1.02" in txt, txt[:900])
txt2 = " ".join(mt.build(res2, dict(base, steps=[]), "JOB_WF_002").split())
check("methods.txt mentions the out-of-distribution finding", "outside the training data" in txt2)

# ---- window part --------------------------------------------------------------------------------------------------
try:
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
except Exception as exc:
    print(f"SKIP window part ({exc})")
    root = None
if root is not None:
    from services.i18n import i18n
    from ui.workbench.results_window import WorkflowResultsWindow
    i18n.set_language("en", persist=False)
    win = WorkflowResultsWindow(root, res)
    root.update()
    win.tree.selection_set("s0_1")
    win._show()
    root.update()
    nb = win.page.notebook()
    tabs = [nb.tab(i, "text") for i in nb.tabs()]
    check("results window: the EOS page has an 'Error bars' tab with the property table",
          "Error bars" in tabs and any(n == "errorbars" for n, _c, _r in win.page.tables), str(tabs))
    rows = next(r for n, _c, r in win.page.tables if n == "errorbars")
    check("results window: B row shows the value, ± and each model", any(r[0].startswith("B") and r[2].startswith("± ") and len(r) == 6 for r in rows), str(rows))
    win.close()
    win2 = WorkflowResultsWindow(root, res2)
    root.update()
    win2.tree.selection_set("s0_0")
    win2._show()
    root.update()
    texts = []

    def walk(w):
        for c in w.winfo_children():
            try:
                texts.append(str(c.cget("text")))
            except Exception:
                pass
            walk(c)
    walk(win2)
    check("results window: the out-of-distribution warning is shown", any("outside the training data" in x for x in texts))
    win2.close()
    root.destroy()

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
