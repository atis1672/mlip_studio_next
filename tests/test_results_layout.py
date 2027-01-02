"""Results window on a small work area (Serdar's screen: 1536x864 at 125 %): nothing is cut and charts stay readable.

Every kind of results page, both themes and languages: the buttons under the page wrap instead of being cut, each chart keeps its axis
titles inside the picture and off the chart beside it also after the window changed size, a table that does not show all rows has a
scroll bar, a page that needs more height scrolls. Many warnings fold to a few lines. The volume of the empty box around a molecule is
not shown as a result. The "Temizle" button of the project explorer is wide enough for its text.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import math, os, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (not cond and str(extra)) else ""))


def finish():
    bad = [n for n, ok in results if not ok]
    print(f"\n{len(results) - len(bad)}/{len(results)} checks passed")
    sys.exit(1 if bad else 0)


tmp = Path(tempfile.mkdtemp(prefix="layout_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
os.environ["HOME"] = str(tmp / "home")

from services.calculators import mlip_worker as worker
OPT = {"final_energy_ev": -46.24493, "energy_per_atom_ev": -5.13833, "delta_e_ev": -0.0355, "fmax_ev_a": 0.0185, "converged": True, "steps": 15, "n_fixed": 0, "volume_a3": 5424.9727,
       "delta_vol_pct": 0.0, "cell_lengths_a": [18.2574, 17.42706, 17.05039], "cell_angles_deg": [90, 90, 90], "space_group": "P1 (1)",
       "opt_steps": [{"step": i, "energy_ev": -46.21 - 0.035 * (1 - math.exp(-i / 2)), "fmax_ev_a": math.exp(-i / 4)} for i in range(16)]}
line = worker.headline("opt", OPT), worker.headline("opt", OPT, "molecule")
check("job summary: the volume for a crystal, none for a molecule in a box", "V = 5424.973" in line[0] and "V =" not in line[1] and "fmax" in line[1], line)

try:
    import tkinter as tk
    root = tk.Tk()
    root.tk.call("tk", "scaling", 1.3333 * 1.25)
except Exception as exc:
    print(f"SKIP window checks: no display ({exc})")
    finish()
try:
    import matplotlib  # noqa: F401
except ImportError:
    print("SKIP window checks: matplotlib is not installed in this Python")
    finish()
from tkinter import font as tkfont
from tkinter import ttk

from services.i18n import i18n
from ui import theme
from ui.workbench import results_window as rw
from ui.workbench.ui_kit import FONT
from ui.workbench.workbench_window import MaterialsWorkbenchApp
from ui_audit import audit, dark_patches, light_patches


def settle(ms=150):
    end = time.time() + ms / 1000
    while time.time() < end:
        root.update()
        time.sleep(0.01)


LONG = "Ön sınama: model iki molekülü birbirine fazla çekiyor; yükleme fazla ve gözenek erken dolabilir. İzotermi kullanmadan önce başka bir modelle kıyaslayın."


def step(sid, res, kind="bulk", warnings=(), headline="", files=("a.json",)):
    return {"id": sid, "status": "ok", "time_s": 3.2, "kind": kind, "results": res, "warnings": list(warnings), "headline": headline, "files": list(files), "params": {}}


def qha_result():
    """A real thermal expansion result: hexagonal copper with EMT (a and c expand separately, so every chart has its curves)."""
    sys.path.insert(0, str(ROOT / "services" / "calculators"))
    import mlip_worker as mw
    from ase.build import bulk
    from ase.calculators.emt import EMT

    mw.log = lambda *a, **k: None
    return mw.step_qha(mw.Ctx({"model_family": "TEST"}, EMT()), bulk("Cu", "hcp", a=2.544, c=4.156), {"supercell": "2x2x2", "dos_mesh": 5, "points": 6, "t_max": 500}, "bulk", None, tmp / "qha")["results"]


def bte_result():
    """The shape of a thermal conductivity result of a crystal with three different axes (made-up numbers: phono3py is not needed here)."""
    ts = [100.0 * k for k in range(1, 11)]
    ks = [[12.4e3 / x, 9.1e3 / x, 4.3e3 / x, 0.0, 0.0, 0.0] for x in ts]
    nu = [0.2 * k for k in range(1, 41)]
    return dict(supercell=[2, 2, 1], fc2_supercell=[3, 3, 2], n_displaced=1482, n_displaced_fc2=12, natoms_supercell=96, pair_cutoff_a=0.0, solution="lbte", isotopes=True, grain_um=0.0, nac=False, mesh_final="13x13x7",
                temperatures_k=ts, kappa_w_mk=ks, kappa_rta_w_mk=[[0.9 * y for y in row] for row in ks], t_ref_k=300.0, kappa_ref_w_mk=28.67, kappa_xx_ref_w_mk=41.33, kappa_yy_ref_w_mk=30.33, kappa_zz_ref_w_mk=14.33,
                kappa_rta_ref_w_mk=25.8, mesh_convergence=[dict(mesh=[a, a, b], kappa=[37.0 + a / 3, 27.0 + a / 4, 13.0, 0, 0, 0], seconds=12.5 * a) for a, b in ((7, 3), (10, 5), (13, 7))],
                cutoff_convergence=[dict(cutoff_a=3.87, kappa=31.2), dict(cutoff_a=4.53, kappa=29.4), dict(cutoff_a=None, kappa=24.1)], mfp_half_nm=48.3, min_freq_thz=-0.0123, mesh_change_pct=3.1, cutoff_change_pct=22.0,
                accumulation=dict(mfp_nm=[10 ** (k / 10) for k in range(30)], share=[k / 29 for k in range(30)]), spectral=dict(freq_thz=nu, kappa=[3 * math.exp(-x) for x in nu]),
                modes=dict(freq_thz=nu, lifetime_ps=[200 / x ** 2 for x in nu]), force_time_s=5321.4, c_axes="crystal", c_axes_rule="bc", c_axes_cell=[5.1505, 5.2116, 15.3173, 90.0, 99.23, 90.0], c_axes_space_group="P2_1/c (14)")


f = [-120.0, 52.3, 110.2, 315.8, 640.1, 812.7, 1102.9, 1385.2, 1450.6, 2980.4, 3055.1, 3620.7]
x = list(range(0, 4000, 40))
t_fs = list(range(0, 200, 10))
wave = [math.sin(i / 3) for i in range(20)]
E = [0, .12, .41, .78, .66, .2, -.15]
T = list(range(0, 1001, 100))
mc_rep = [{"temperature_k": k, "mean_energy_ev_atom": -3 + k / 1e4, "energy_error_ev_atom": .001, "cv_kb_atom": 1.5, "cv_error_kb_atom": .1, "acceptance": .4, "step_final_a": .1} for k in (300, 500, 900)]
points = [{"value_kpa": p, "mean_n": n, "err_n": .1, "per_nm2": n, "mmol_g": n, "u_int_per_molecule_ev": -.2, "q_st_kj_mol": 20.0, "acceptance": {"insert": .1}} for p, n in ((1, .5), (100, 3.2))]
ELASTIC = {"dimension": "3D", "c_gpa": [[1287.0, 160.2, 137.0, -10.5, 0.0, 0.0]] * 6, "c_cell_gpa": [[1215.6, 135.7, 142.0, 0.0, 0.0, -21.8]] * 6, "born_stable": True, "eigenvalues_gpa": [53.165, 53.197, 65.493, 86.59, 126.849, 551.207],
           "k_voigt_gpa": 181.42, "g_voigt_gpa": 56.41, "k_reuss_gpa": 170.1, "g_reuss_gpa": 54.67, "k_hill_gpa": 175.76, "g_hill_gpa": 55.54, "young_gpa": 150.75, "poisson": 0.3571, "pugh_ratio": 3.164,
           "c_axes": "crystal", "c_axes_rule": "bc", "c_axes_cell": [5.1505, 5.2116, 15.3173, 90.0, 99.23, 90.0], "c_axes_space_group": "P2_1/c (14)"}
STEPS = [
    step("opt", OPT, "molecule", headline=line[0]),
    step("cell", dict(OPT, conventional_cell=[5.1505, 5.2116, 15.3173, 90.0, 99.23, 90.0]), headline=line[0]),
    step("sp", {"energy_ev": -3.2, "energy_per_atom_ev": -.8, "fmax_ev_a": .01, "fmax_atom": 1, "pressure_gpa": 1.2, "stress_gpa": [1, 2, 3, 0, 0, 0], "per_atom_energies_ev": [-1, -.9, -.8, -.7]}),
    step("sp", {"energy_ev": -3.2, "energy_per_atom_ev": -.8, "fmax_ev_a": .01, "fmax_atom": 1, "pressure_gpa": 1.2, "stress_gpa": [1, 2, 3, 0, 0, 0], "per_atom_energies_ev": [-1, -.9, -.8, -.7]}, "molecule"),
    step("eos", {"v0_a3": 46.2, "v0_per_atom_a3": 11.5, "bulk_modulus_gpa": 134.4, "b_prime": 4.2, "e0_ev": -.03, "eos_type": "birchmurnaghan", "volumes": [44, 45, 46, 47, 48, 49, 50, 51, 52], "energies": [.1, .05, 0, .01, .03, .06, .1, .15, .2]}),
    step("eos", {"v0_a3": 141.718, "v0_per_atom_a3": 11.81, "bulk_modulus_gpa": 170.93, "b_prime": 2.58, "e0_ev": -107.58, "eos_type": "birchmurnaghan", "cell_shape": "relaxed", "volumes": [133, 139, 142, 145, 150], "energies": [.2, .05, 0, .05, .2],
                 "cells": [[3.785 + k / 50, 3.785 + k / 50, 9.309 + k / 6, 90.0, 90.0, 90.0] for k in range(5)]}),
    step("elastic", ELASTIC, warnings=[LONG]),
    step("phon", {"dynamically_stable": True, "min_freq_thz": 0.0, "zpe_ev_per_cell": .125, "f_300k_ev": -.07, "cv_300k_ev_k": .001, "supercell": [2, 2, 2], "band_lattice": "base-centred monoclinic", "cells_per_primitive": 4, "band_x": [0, .5, 1], "band_thz": [[0, 1], [3, 4], [5, 7]],
                  "band_special_x": [0, 1], "band_labels": ["G", "X"], "dos_thz": [0, 2, 4, 6], "dos": [0, 5, 9, 1], "temperatures_k": T, "free_energy_ev": [-k / 1e3 for k in T], "entropy_ev_k": [k / 1e6 for k in T],
                  "cv_ev_k": [k / 1e6 for k in T]}),
    step("qha", qha_result(), warnings=[LONG] * 2),
    step("bte", bte_result(), warnings=[LONG] * 3),
    step("freq", {"frequencies_cm1": f, "n_imag": 1, "imag_cm1": [-120.0], "indices": [0, 1, 2, 3], "zpe_ev": 1.2, "u_vib_ev": 1.3, "s_vib_ev_k": 1e-4, "f_vib_ev": 1.2, "temperature_k": 298.15}, "molecule", ["bir", "iki"]),
    step("ir", {"frequencies_cm1": f, "intensities": [1.0] * 12, "intensity_unit": "(D/Å)² amu⁻¹", "width_cm1": 20, "spectrum_x": x, "spectrum_y": [1 + math.sin(v / 300) for v in x]}, "molecule"),
    step("neb", {"barrier_forward_ev": .78, "barrier_backward_ev": .93, "reaction_energy_ev": -.15, "ts_image": 3, "energies_ev": E, "path_a": [0, .5, 1, 1.5, 2, 2.5, 3], "ts_check": {"n_imag": 1}, "converged": True, "method": "CI-NEB"}),
    step("ads", {"best_site": "hollow-hcp (Cu-Cu-Cu)", "best_e_ads_ev": -.49, "n_sites": 4, "reference": "0.5·E(H2)", "adsorbate": "H", "e_ref_ev": .5, "slab_natoms": 12, "e_slab_ev": 2.8,
                 "sites": [{"site": n, "e_ads_ev": e, "height_a": 1.7, "lateral_shift_a": 0.0, "converged": True} for n, e in (("hollow-hcp (Cu-Cu-Cu)", -.49), ("bridge (Cu-Cu)", -.48), ("top (Cu)", -.43))]}, "slab"),
    step("nvt", {"avg_temperature_k": 300, "std_temperature_k": 9, "avg_epot_ev_atom": .03, "thermostat": "Langevin", "avg_volume_a3": 379.5, "avg_density_g_cm3": 8.9, "avg_pressure_bar": -100, "steps": 200, "natoms": 32,
                 "series": {"time_fs": t_fs, "temperature_k": wave, "epot_ev_atom": wave, "etot_ev_atom": wave, "volume_a3": wave, "pressure_bar": wave}}),
    step("gcmc", {"temperature_k": 300, "molecule": "CO2 + N2", "e_mol_ev": 1.88, "host_mass_g_mol": 500, "gases": [{"label": "CO2", "y": .15}, {"label": "N2", "y": .85}],
                  "points": [dict(q, gases=[{"label": n, "y": y, "x": .5, "mean_n": 1.5, "err_n": .1, "mmol_g": 3.0 + k, "per_nm2": 1.0, "q_st_kj_mol": 40.0 - 20 * k, "q_st_err_kj_mol": None if k else 1.2, "acc_insert": .1}
                                            for k, (n, y) in enumerate((("CO2", .15), ("N2", .85)))],
                                  selectivity=[{"of": "CO2", "over": "N2", "value": None if i else 41.2, "err": None if i else 1.3, "above": 120.0 if i else None, "below": None}]) for i, q in enumerate(points)],
                  "series": {"step": t_fs, "n": [1, 2] * 10, "n_CO2": [1, 1] * 10, "n_N2": [0, 1] * 10}, "moves": {"insert": {"proposed": 9, "accepted": 4}, "identity": {"proposed": 5, "accepted": 1}},
                  "pair_checks": [{"molecules": "CO2", "status": "ok", "e_min_kj_mol": -6}, {"molecules": "CO2-N2", "status": "too_strong", "e_min_kj_mol": -20, "reference_kj_mol": -4, "reference": "Crusius et al. (2018)",
                                                                                            "difference_kj_mol": -16, "limit_kj_mol": 2.5, "distance_a": 2.9, "curve": {"distance_a": [2.5, 3, 4], "e_kj_mol": [5, -20, -8]}}]}),
    step("mc", {"acceptance_prod": .4, "step_final_a": .05, "ess_saved": 12, "n_saved": 12, "tau_steps": 8.9, "mean_energy_ev_atom": .02, "energy_error_ev_atom": 2e-4, "rhat": 1.16, "cv_kb_atom": .1, "cv_error_kb_atom": .02,
                "n_equil": 20, "n_prod": 100, "natoms": 32, "series": {"step": t_fs, "energy_ev_atom": wave}, "tempering": {"replicas": mc_rep, "swaps": [{"pair": "1-2", "tried": 5, "accepted": 2, "rate": .4}], "round_trips": 1},
                "moves": {"atom": {"proposed": 89, "accepted": 48}}}, warnings=[LONG] * 5),
    step("gcmc", {"temperature_k": 300, "molecule": "H2O", "e_mol_ev": 1.88, "points": points, "host_mass_g_mol": 500, "series": {"step": t_fs, "n": [1, 2] * 10}, "moves": {"insert": {"proposed": 9, "accepted": 4}},
                  "pair_check": {"status": "ok", "e_min_kj_mol": -20, "reference_kj_mol": -21, "reference": "Klopper et al., Phys. Chem. Chem. Phys. 2, 2227 (2000)", "difference_kj_mol": 1, "limit_kj_mol": 2.5, "distance_a": 2.9,
                                 "curve": {"distance_a": [2.5, 3, 4], "e_kj_mol": [5, -20, -8]}}}, warnings=[LONG] * 7, headline="1 kPa: <N> = 0.50, 100 kPa: <N> = 3.20; eşik üstü kare 0 " * 2),
]
DATA = {"model_family": "MACE_MP", "model_variant": "medium-mpa-0", "counts": {"ok": len(STEPS)}, "time_s": 4.3, "output_dir": str(tmp),
        "structures": [{"name": "C2H6O", "formula": "C2H6O", "natoms": 9, "kind": "molecule", "steps": STEPS}]}


def chart_faults(page) -> list[str]:
    """Axis titles that leave the picture or lie over the plot area of the chart beside them (visible tab only)."""
    out = []
    for name, fig in page.figures:
        w = fig.canvas.get_tk_widget()
        if not w.winfo_ismapped():
            continue
        fig.canvas.draw()
        r = fig.canvas.get_renderer()
        width, height = fig.canvas.get_width_height(physical=True)
        for ax in fig.axes:
            for lab in (ax.xaxis.label, ax.yaxis.label):
                if not lab.get_text():
                    continue
                b = lab.get_window_extent(r)
                if b.x0 < -1 or b.y0 < -1 or b.x1 > width + 1 or b.y1 > height + 1:
                    out.append(f"{name}: '{lab.get_text()}' outside ({b.x0:.0f} {b.y0:.0f} {b.x1:.0f} {b.y1:.0f} / {width} {height})")
                out += [f"{name}: '{lab.get_text()}' over the next chart" for o in fig.axes if o is not ax and b.overlaps(o.get_window_extent(r))]
        if w.winfo_height() < 0.95 * rw.CHART_MIN * 1.25:
            out.append(f"{name}: only {w.winfo_height()} px high")
    return out


def table_faults(w) -> list[str]:
    out = []
    if isinstance(w, ttk.Treeview) and w.winfo_ismapped() and w is not win.tree:
        lo, hi = w.yview()
        bar = any(isinstance(c, ttk.Scrollbar) and str(c.cget("orient")) == "vertical" and c.winfo_ismapped() for c in w.master.winfo_children())
        if (lo > 0 or hi < 1) and not bar:
            out.append("rows out of view without a scroll bar")
        side = any(isinstance(c, ttk.Scrollbar) and str(c.cget("orient")) == "horizontal" and c.winfo_ismapped() for c in w.master.winfo_children())
        if sum(int(w.column(c, "width")) for c in w["columns"]) > w.winfo_width() + 2 and not side:
            out.append("a column outside the table")
        head = tkfont.Font(root=root, family=FONT, size=9, weight="bold")
        out += [f"heading cut: {w.heading(c, 'text')} ({head.measure(w.heading(c, 'text'))} in {w.column(c, 'width')})" for c in w["columns"]
                if head.measure(w.heading(c, "text")) > int(w.column(c, "width"))]
    for c in w.winfo_children():
        out += table_faults(c)
    return out


def short_text(b) -> bool:
    """Is a button narrower than its text? (A fixed ``width`` hides that from its requested size.)"""
    name = ttk.Style(root).lookup(b.cget("style") or "TButton", "font") or "TkDefaultFont"
    try:
        fnt = tkfont.Font(root=root, font=name)
    except tk.TclError:
        fnt = tkfont.nametofont("TkDefaultFont")
    return b.winfo_width() < fnt.measure(b.cget("text")) + 4


def buttons(w):
    for c in w.winfo_children():
        if isinstance(c, ttk.Button):
            yield c
        yield from buttons(c)


root.geometry("1900x1000+0+0")
app = MaterialsWorkbenchApp(root)

# A saved result of anatase (cell, EOS, elastic constants): its chart and its table went on changing each other's width before the
# window came on the screen, and the program stood still. Opened as the program opens it; the timer ends a test that stands still.
import json
import threading
i18n.set_language("tr", persist=False)
root.geometry("1536x864+0+0")
settle(300)
stuck = threading.Timer(150, lambda: (print("FAIL opening the saved anatase result, or the adsorption page at some width, never ended", flush=True), os._exit(1)))
stuck.daemon = True
stuck.start()
app.open_workflow_results(json.loads((ROOT / "tests/fixtures/results/anatase_elastic.json").read_text(encoding="utf-8")))
settle(400)
win = next(w for w in root.winfo_children() if isinstance(w, rw.WorkflowResultsWindow))
check("a saved result of anatase opens, its page no wider than the window", win.page_scroll.inner.winfo_width() <= win.winfo_width(), (win.page_scroll.inner.winfo_width(), win.winfo_width()))
# The adsorption page (a table over a chart) at many widths: at some of them the two scroll bars of the table called and dismissed each
# other for ever, and the program stood still (seen on a 1024x768 screen: this test also runs on one on GitHub).
win.destroy()
win = rw.WorkflowResultsWindow(root, DATA, on_load_structure=lambda p: None)
win.geometry("1180x560+10+10")
settle(200)
ads = [st["id"] for st in STEPS].index("ads")
moves, busy = [0], []
win.bind("<Configure>", lambda _e: moves.__setitem__(0, moves[0] + 1), add="+")
for w_ in range(1060, 1240, 6):
    win.geometry(f"{w_}x560+10+10")
    win.tree.selection_set(f"s0_{ads - 1}")
    settle(40)
    win.tree.selection_set(f"s0_{ads}")                           # the page is built at this width
    settle(60)
    moves[0] = 0
    settle(40)
    if moves[0] > 40:
        busy.append((w_, win.page.winfo_width(), moves[0]))
check("the adsorption page at rest at every width", not busy, busy[:5])
stuck.cancel()
win.destroy()
root.geometry("1900x1000+0+0")
settle(200)
for mode in ("light", "dark"):
    theme.set_mode(mode)
    app.set_theme(mode)
    theme.apply_ttk(root)
    for lang in ("tr", "en"):
        i18n.set_language(lang, persist=False)
        app.lang_var.set(lang)
        settle(250)
        app._tree_search_var.set("a")
        settle(120)
        clear = app.btn_clear_search
        check(f"[{mode}, {lang}] project explorer: the button that clears the search is there and not cut", clear.winfo_ismapped() and clear.winfo_width() >= clear.winfo_reqwidth(), clear.winfo_width())
        app._tree_search_var.set("")
        win = rw.WorkflowResultsWindow(root, DATA, on_load_structure=lambda p: None, on_send_md=lambda p: None, on_paper_project=lambda p: None, on_analyse=lambda p: None)
        out = []
        for size in ("1500x640+10+10", "1180x560+10+10"):
            win.geometry(size)
            settle(200)
            for i, st in enumerate(STEPS):
                win.tree.selection_set(f"s0_{i}")
                settle(60)
                for tab in win.page.nb.tabs():
                    win.page.nb.select(tab)
                    settle(60)
                    out += [(size, st["id"], e) for e in chart_faults(win.page) + table_faults(win.page)]
                out += [(size, st["id"], e) for e in audit(win)[:3]]
                foot = [b for b in (win.btn_load, win.btn_csv, win.btn_fig, win.btn_folder, win.btn_analyse, win.btn_md, win.btn_paper)]
                right = win.winfo_rootx() + win.winfo_width()
                out += [(size, st["id"], "button cut", b.cget("text")) for b in foot if not b.winfo_ismapped() or b.winfo_width() < b.winfo_reqwidth() or b.winfo_rootx() + b.winfo_width() > right]
        check(f"[{mode}, {lang}] {len(STEPS)} pages in two small windows: charts, tables, buttons whole", not out, (len(out), out[:6]))
        win.tree.selection_set("s0_0")
        settle(80)
        patches = light_patches(win.right) if mode == "dark" else dark_patches(win.right)
        check(f"[{mode}, {lang}] frames have the theme's colours", not [p for p in patches if "Canvas" not in str(p)], patches[:4])
        win.close()

i18n.set_language("tr", persist=False)
theme.set_mode("light")
win = rw.WorkflowResultsWindow(root, DATA, on_load_structure=lambda p: None)
win.geometry("1500x640+10+10")


def words(w) -> str:
    own = str(w.cget("text")) if isinstance(w, (tk.Label, tk.Button)) else ""
    return " | ".join([own] + [words(c) for c in w.winfo_children()])


win.tree.selection_set("s0_0")
settle(150)
mol = words(win.right)
win.tree.selection_set("s0_1")
settle(150)
cry = words(win.right)
check("molecule in a box: no volume among the results, the cell is called a box; a crystal keeps both", "Hacim" not in mol and "V = 5424" not in mol and "Kutu (molekülün çevresi)" in mol and "Hacim" in cry and "V = 5424" in cry, mol[:300])
win.tree.selection_set("s0_3")
settle(150)
check("molecule in a box: no pressure or stress either", "Basınç" not in words(win.right) and "Gerilme" not in words(win.right))
win.tree.selection_set(f"s0_{len(STEPS) - 1}")
settle(200)
text = words(win.right)
nb_y = win.page.nb.winfo_y()
check("seven warnings: the count and two lines, one line each", "7 uyarı" in text and text.count("• Ön sınama") == 2 and "…" in text, text[:300])
more = next(b for b in (c for f0 in win.page.winfo_children() for c in (f0.winfo_children()[0].winfo_children() if f0.winfo_children() else [])) if isinstance(b, tk.Button))
more.invoke()
settle(250)
text = words(win.right)
check("Show all: every warning in full, the page scrolls", text.count(LONG) == 7 and win.page.nb.winfo_y() > nb_y + 100 and win.page_scroll.vsb.winfo_ismapped(), (text.count(LONG), nb_y, win.page.nb.winfo_y()))
win.tree.selection_set(f"s0_{len(STEPS) - 2}")
settle(200)
check("the next page keeps the open list", words(win.right).count(LONG) == 5)
top0 = win.page_scroll.canvas.yview()[0]
win.page.event_generate("<Button-5>" if sys.platform.startswith("linux") else "<MouseWheel>", **({} if sys.platform.startswith("linux") else {"delta": -120}))
settle(100)
check("the mouse wheel moves the page", win.page_scroll.canvas.yview()[0] > top0)
win.geometry("1500x1000+10+10")
win.tree.selection_set("s0_1")
settle(300)
view, page, need = win.page_scroll.canvas.winfo_height(), win.page.winfo_height(), win.page.winfo_reqheight()
bar = win.page_scroll.vsb.winfo_ismapped()                       # Windows keeps a window inside the screen: compare with the view, not with a fixed height
check("a high window: the page fills it and does not scroll", not bar and view > need and abs(page - view) <= 2, (win.winfo_height(), view, page, need, bar))
win.close()
finish()
