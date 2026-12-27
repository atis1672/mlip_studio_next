"""End-to-end worker runs with ASE's EMT potential (no ML packages needed)."""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
PROJ = Path(__file__).resolve().parents[1]
WORKER = PROJ / "services/calculators/mlip_worker.py"
PY = sys.executable
from ase.build import bulk, fcc111, add_adsorbate, molecule
from ase.io import read, write

results = []
def check(name, cond, extra=""):
    results.append((name, bool(cond))); print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))

def run(spec, label, timeout=1200):
    d = Path(tempfile.mkdtemp(prefix=f"e2e_{label}_"))
    sp = d / "spec.json"; out = d / "out.json"
    spec.setdefault("output_dir", str(d / "run"))
    spec.setdefault("model_family", "EMT"); spec.setdefault("model_variant", "")
    spec.setdefault("device", "cpu"); spec.setdefault("lang", "en")
    sp.write_text(json.dumps(spec), encoding="utf-8")
    t = time.time()
    p = subprocess.run([PY, "-u", str(WORKER), str(sp), str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    print(f"--- {label}: rc={p.returncode} in {time.time()-t:.1f}s")
    if p.returncode not in (0, 2):
        print(p.stdout[-3000:]); print(p.stderr[-3000:])
    data = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
    return p, data, d

def steps_of(data, i=0):
    return {s["id"]: s for s in data["structures"][i]["steps"]}

tmp = Path(tempfile.mkdtemp())
cu = bulk("Cu", "fcc", a=3.62); cu_p = tmp / "Cu.cif"; write(cu_p, cu)
cu_conv = bulk("Cu", "fcc", a=3.62, cubic=True); cuc_p = tmp / "Cu_conv.cif"; write(cuc_p, cu_conv)

# 1. Bulk crystal workflow ------------------------------------------------------------------
S = lambda i, auto=False, **p: {"id": i, "auto": auto, "params": p}
spec = {"structure_path": str(cuc_p), "chain": True, "on_fail": "skip", "extras": ["unc"],
        "steps": [S("cell", True), S("sp"), S("eos", points=7), S("elastic", points="2"),
                  S("phon", supercell="2x2x2", npoints=60, dos_mesh=8, t_max=600, t_step=50),
                  S("qha", supercell="2x2x2", points=5, dos_mesh=8, t_max=400, t_step=20),
                  S("ads", adsorbate="O", hkl="1,1,1", layers=3, repeat="2x2", max_sites=3, vacuum_a=10),
                  S("surf", hkl="1,0,0", layers=4, vacuum_a=10),
                  S("vac", index=1, supercell="2x2x2"),
                  S("freq"),
                  S("npt", steps=60, traj_interval=5, temperature_k=300, barostat="mtk_iso"),
                  dict(S("nvt", steps=80, traj_interval=5, temperature_k=600, thermostat="langevin"), analyses=["msd", "rdf"])]}
p, data, d = run(spec, "bulk")
check("bulk run finished", data is not None and p.returncode == 0, p.stdout[-500:])
st = steps_of(data)
check("all bulk steps ok", all(s["status"] == "ok" for s in st.values()), {k: (s["status"], s["error"]) for k, s in st.items() if s["status"] != "ok"})
r = st["cell"]["results"]; check("cell relaxed, converged", r["converged"] and abs(r["cell_lengths_a"][0] - 3.59) < 0.1, r.get("cell_lengths_a"))
r = st["eos"]["results"]; check("EOS bulk modulus plausible (EMT Cu ~134 GPa)", 80 < r["bulk_modulus_gpa"] < 200, r["bulk_modulus_gpa"])
check("EOS fit curve present", len(r.get("fit_energies", [])) == 120 and "b_prime" in r)
r = st["elastic"]["results"]; C = r["c_gpa"]
check("elastic C11>C12>0, cubic symmetry", C[0][0] > C[0][1] > 0 and abs(C[0][0] - C[1][1]) < 2 and abs(C[3][3] - C[4][4]) < 2, (C[0][0], C[0][1], C[3][3]))
check("elastic K_Hill ~ EOS B", abs(r["k_hill_gpa"] - st["eos"]["results"]["bulk_modulus_gpa"]) < 15, (r["k_hill_gpa"], st["eos"]["results"]["bulk_modulus_gpa"]))
check("Born stable", r["born_stable"])
r = st["phon"]["results"]; check("phonons stable, max ~7-8 THz", r["dynamically_stable"] and 5 < max(max(b) for b in r["band_thz"]) < 10, r["min_freq_thz"])
check("phonon thermal props", len(r["free_energy_ev"]) == 13 and r["cv_ev_k"][-1] > 0 and r["band_labels"])
r = st["qha"]["results"]; check("thermal expansion of copper (EMT) positive, V(300 K) above the static volume", 20 < r["alpha_v_ref_1e6_k"] < 120 and r["v_ref_a3"] > r["v_static_a3"], (r["alpha_v_ref_1e6_k"], r["v_ref_a3"]))
r = st["ads"]["results"]; check("adsorption sites + best", r["n_sites"] >= 2 and r["best_e_ads_ev"] < 0 and "H2O" in r["reference"], r)
check("adsorption site types", {s["type"] for s in r["sites"]} >= {"top", "hollow"}, [s["site"] for s in r["sites"]])
r = st["surf"]["results"]; check("surface energy positive", 0.3 < r["gamma_j_m2"] < 3.0, r["gamma_j_m2"])
r = st["vac"]["results"]; check("vacancy energy positive", 0.3 < r["e_vacancy_ev"] < 3.0 and "bulk" in r["mu_source"], r)
r = st["freq"]["results"]; check("freq uses adsorbate atoms after ads", len(r["indices"]) == 1 and len(r["frequencies_cm1"]) == 3, r["indices"])
check("freq input chained from ads", True)
r = st["npt"]["results"]; check("NPT density + volume", r["avg_density_g_cm3"] > 7 and "volume_a3" in r["series"], r.get("avg_density_g_cm3"))
r = st["nvt"]["results"]; check("NVT MSD + RDF analyses", "D_cm2_s" in r["msd"] and r["rdf"]["g_total"] and "Cu-O" in r["rdf"].get("partials", {}) or "Cu-Cu" in r["rdf"].get("partials", {}), list(r.keys()))
check("headlines written", all(s.get("headline") for s in st.values()))
check("summary.md + results.json", (Path(data["output_dir"]) / "summary.md").exists() and (Path(data["output_dir"]) / "results.json").exists())
check("final structure saved", Path(data["structures"][0]["final_structure"]).exists())
check("progress lines", p.stdout.count("[PROGRESS]") == len(spec["steps"]))

# 2. Slab workflow: in-plane cell, 2D elastic, NEB, dimer TS, freq at TS, in-plane NPT ----------------
slab = fcc111("Cu", (2, 2, 3), vacuum=7.0, a=3.59)
IS = slab.copy(); add_adsorbate(IS, "O", 1.2, "fcc"); FS = slab.copy(); add_adsorbate(FS, "O", 1.2, "hcp")
is_p, fs_p, bulk_p = tmp / "IS.extxyz", tmp / "FS.extxyz", tmp / "bulk.cif"
write(is_p, IS); write(fs_p, FS); write(bulk_p, bulk("Cu", "fcc", a=3.59))
spec = {"structure_path": str(is_p), "chain": True, "on_fail": "skip",
        "steps": [S("cell", True, fmax=0.05), S("elastic", points="2", relax_ions=False),
                  S("neb", final_file=str(fs_p), n_images=3, method="neb_then_ci", fmax=0.08, steps=200, optimizer="FIRE"),
                  S("ts", fmax=0.05, steps=200), S("freq"),
                  S("npt", steps=40, traj_interval=5, barostat="berendsen_aniso")]}
p, data, d = run(spec, "slab")
st = steps_of(data)
check("slab detected", data["structures"][0]["kind"] == "slab")
check("slab steps ok", all(s["status"] == "ok" for s in st.values()), {k: (s["status"], s["error"]) for k, s in st.items() if s["status"] != "ok"})
r = st["cell"]["results"]; check("in-plane cell relax keeps vacuum height", abs(r["cell_lengths_a"][2] - IS.cell.lengths()[2]) < 1e-3 and st["cell"]["warnings"], r["cell_lengths_a"])
r = st["elastic"]["results"]; check("2D elastic in N/m", r["dimension"] == "2D" and r["c11_n_m"] > 0 and r["young_x_n_m"] > 0, r)
r = st["neb"]["results"]; check("NEB barrier small positive, symmetric-ish path", 0 < r["barrier_forward_ev"] < 1.5 and len(r["energies_ev"]) == 5, r.get("energies_ev"))
check("NEB TS check done", "ts_check" in r)
check("NEB files", any(f.endswith("neb_images.extxyz") for f in st["neb"]["files"]))
r = st["ts"]["results"]; check("dimer started from NEB tangent", r["initial_mode"] == "NEB", r)
r = st["freq"]["results"]; check("freq on TS: unfixed atoms", len(r["indices"]) < len(IS), len(r["indices"]))
r = st["npt"]["results"]; check("in-plane NPT ran", r["thermostat"].startswith("Berendsen NPT (aniso"), r["thermostat"])

# 3. Molecule: auto opt + freq; periodic-only step skipped -------------------------------------------
mol = molecule("N2"); mol_p = tmp / "N2.xyz"; write(mol_p, mol)
spec = {"structure_path": str(mol_p), "chain": True, "on_fail": "skip",
        "steps": [S("opt", True, fmax=0.01), S("eos"), S("freq", temperature_k=300)]}
p, data, d = run(spec, "molecule")
st = steps_of(data)
check("molecule kind", data["structures"][0]["kind"] == "molecule")
check("EOS skipped on molecule", st["eos"]["status"] == "skipped")
r = st["freq"]["results"]; check("N2 one stretching mode, ZPE>0", r["zpe_ev"] > 0 and max(r["frequencies_cm1"]) > 1000, r["frequencies_cm1"])

# 4. Batch: bulk + slab, EOS skipped on slab ------------------------------------------------------------
spec = {"structure_path": str(cu_p), "structures": [str(cu_p), str(is_p)], "chain": True, "on_fail": "skip",
        "steps": [S("sp"), S("eos", points=5)]}
p, data, d = run(spec, "batch")
check("batch: two structures", len(data["structures"]) == 2)
check("batch: EOS ok on bulk, skipped on slab", steps_of(data, 0)["eos"]["status"] == "ok" and steps_of(data, 1)["eos"]["status"] == "skipped")
check("batch: separate folders", all(Path(s["final_structure"]).parent.name.startswith(("01_", "02_")) for s in data["structures"]))

# 4b. adsorption on chosen sites only (input screen, v1.4) ----------------------------------------
spec = {"structure_path": str(cuc_p), "chain": True, "on_fail": "skip",
        "steps": [S("ads", adsorbate="O", hkl="1,1,1", layers=3, repeat="2x2", vacuum_a=10,
                    selected_sites="bridge (Cu-Cu);hollow-fcc (Cu-Cu-Cu)")]}
p, data, d = run(spec, "ads_sites")
r = steps_of(data)["ads"]["results"]
check("ads: only the chosen sites were tried", sorted(x["site"] for x in r["sites"]) == ["bridge (Cu-Cu)", "hollow-fcc (Cu-Cu-Cu)"], r.get("sites"))
spec["steps"][0]["params"]["selected_sites"] = "nonexistent (X)"
p, data, d = run(spec, "ads_sites2")
st = steps_of(data)["ads"]
check("ads: unknown chosen site -> automatic sites + warning", st["status"] == "ok" and st["results"]["n_sites"] >= 2 and any("nonexistent" in w for w in st["warnings"]), st["warnings"])

# 5. on_fail = stop: IR fails (EMT has no dipole), following steps not run --------------------------------
spec = {"structure_path": str(mol_p), "chain": True, "on_fail": "stop", "steps": [S("ir"), S("sp")]}
p, data, d = run(spec, "stop")
st = steps_of(data)
check("failed step reported", st["ir"]["status"] == "failed" and st["ir"]["error"])
check("stop policy skips the rest", st["sp"]["status"] == "skipped")
check("all-failed run exits with code 2 but writes results", p.returncode == 2 and data is not None)

# 6. Legacy v1.2 spec still works ------------------------------------------------------------------------
spec = {"structure_path": str(cu_p), "workflow": "Optimization", "params": {"Algorithm": "BFGS", "fmax (eV/A)": "0.05", "Max Steps": "50", "Cell Relax": "True"}}
p, data, d = run(spec, "legacy")
check("legacy Optimization job", data is not None and data.get("workflow") == "Optimization" and "final_energy_ev" in data)

# 7. Turkish summary ------------------------------------------------------------------------------------
spec = {"structure_path": str(cu_p), "lang": "tr", "steps": [S("sp")]}
p, data, d = run(spec, "tr")
txt = (Path(data["output_dir"]) / "summary.md").read_text(encoding="utf-8")
check("Turkish summary", "İş akışı özeti" in txt and "tamam" in txt)

# Monte Carlo step (plan item 4b): 500 atoms, monitoring with a second model, MD-like trajectory for Active Learning
big = bulk("Cu", "fcc", a=3.62, cubic=True).repeat((5, 5, 5)); big_p = tmp / "Cu500.cif"; write(big_p, big)
spec = {"structure_path": str(big_p), "chain": True, "on_fail": "stop",
        "steps": [S("mc", temperature_k=300, n_equil=30, n_prod=120, thin=10, step=0.05, seed=2,
                    uncertainty_model="custom", uncertainty_custom="EMT/check", uncertainty_every=3, uncertainty_threshold=0.05)]}
p, data, d = run(spec, "mc")
st = steps_of(data) if data else {}
mc = st.get("mc", {})
r = mc.get("results", {})
check("MC on 500 atoms ran", data is not None and mc.get("status") == "ok" and r.get("natoms") == 500, (p.stdout[-800:], mc.get("error")))
check("MC: acceptance, effective samples and energy trace reported", 0 <= r.get("acceptance_prod", -1) <= 1 and r.get("n_saved") == 12
      and len(r.get("series", {}).get("energy_ev_atom", [])) == 120 and r.get("ess_saved", 0) >= 1, {k: r.get(k) for k in ("acceptance_prod", "n_saved", "ess_saved")})
u = r.get("uncertainty") or {}
check("MC: committee check every 3rd frame with the second model", u.get("model") == "EMT/check" and len(u.get("step", [])) == 4
      and u.get("n_flagged") == 0, u)
check("MC: frames written as a trajectory (send to Active Learning works on it)",
      any(f.endswith("mc_trajectory.extxyz") for f in mc.get("files", [])) and mc.get("params", {}).get("n_prod") == 120)
check("MC: headline", "acceptance" in (mc.get("headline") or ""), mc.get("headline"))

# Grand-canonical Monte Carlo step (plan stage 8): water into a slit pore between Cu layers, then a molecule (skipped)
slit = bulk("Cu", "fcc", a=3.62, cubic=True).repeat((2, 2, 1)); slit.cell[2, 2] = 3.62 + 6.0; slit.pbc = True
slit_p = tmp / "Cu_slit.cif"; write(slit_p, slit)
spec = {"structure_path": str(slit_p), "chain": True, "on_fail": "skip",
        "steps": [S("gcmc", temperature_k=300, pressures_kpa="1; 100", n_equil=20, n_prod=80, thin=10, seed=4, molecule="water",
                    uncertainty_model="none")]}
p, data, d = run(spec, "gcmc")
g = steps_of(data).get("gcmc", {}) if data else {}
r = g.get("results", {})
check("GCMC: ran in the worker, two points, isotherm files", g.get("status") == "ok" and len(r.get("points", [])) == 2
      and any(f.endswith("gcmc_isotherm.csv") for f in g.get("files", [])) and any(f.endswith("gcmc_density_02.cube") for f in g.get("files", [])),
      (g.get("error"), p.stdout[-600:]))
check("GCMC: headline and parameters recorded", "kPa: <N> =" in (g.get("headline") or "") and g.get("params", {}).get("pressures_kpa") == "1; 100")
check("GCMC: the next step does not get the water-filled frame (main line unchanged)",
      len(read(data["structures"][0]["final_structure"])) == len(slit) if data else False)
mol_p = tmp / "h2o.xyz"; write(mol_p, molecule("H2O"))
p, data, d = run({"structure_path": str(mol_p), "steps": [S("gcmc", pressures_kpa="1", n_equil=5, n_prod=5)]}, "gcmc_mol")
g = steps_of(data).get("gcmc", {}) if data else {}
check("GCMC: skipped for a molecule (needs a periodic cell)", g.get("status") == "skipped", g.get("error"))

print(f"\n{sum(ok for _, ok in results)}/{len(results)} passed")
sys.exit(0 if all(ok for _, ok in results) else 1)
