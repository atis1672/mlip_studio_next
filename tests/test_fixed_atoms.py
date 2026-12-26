"""NEB from a chosen initial structure, and fixed atoms chosen by clicking in 3D (stage 60). ASE's EMT stands in for a model; the
settings screen and the 3D window are checked when there is a display."""
import os
import sys
import tempfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
os.environ.setdefault("MLIP_STUDIO_ROOT", tempfile.mkdtemp())

import numpy as np
from ase.build import add_adsorbate, bulk, fcc100
from ase.calculators.emt import EMT
from ase.io import write

from core.models.model_registry import get_model
from core.reports.methods_text import step_sentence
from core.workflow.planner import build_plan
from core.workflow.preflight import StructureInfo, has_blockers, run_preflight
from core.workflow.step_params import defaults_for, validate_params
from services.calculators import mlip_worker as w
from services.i18n import i18n
from ui.workbench.atom_pick import group_of, index_text

w.log = lambda *a, **k: None
results = []
tmp = Path(tempfile.mkdtemp())
ctx = lambda: w.Ctx({"model_family": "TEST"}, EMT())  # noqa: E731


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra != "" and not cond) else ""), flush=True)


# ------------------------------------------------------------------------------------------------ atom numbers as text
for idx, text in (([0], "1"), ([0, 1], "1,2"), ([0, 1, 2, 6, 8, 9, 10, 11], "1-3,7,9-12"), ([], "")):
    check(f"atom numbers {text!r}: written and read back", index_text(idx) == text and w.parse_index_list(text, 20) == idx, index_text(idx))

# Au hopping between two hollow sites of Al(100): ASE's NEB example, barrier 0.35-0.39 eV
IS = fcc100("Al", (2, 2, 3), vacuum=10)
add_adsorbate(IS, "Au", 1.7, "hollow")
IS.center(axis=2, vacuum=4)
FS = IS.copy()
FS[-1].x += FS.cell[0, 0] / 2
write(tmp / "is.traj", IS)
write(tmp / "fs.traj", FS)
check("a click on a layer means the 4 atoms of that layer", group_of(IS, 0, "layer") == {0, 1, 2, 3} and group_of(IS, 5, "layer") == {4, 5, 6, 7})
check("a click by element means all atoms of it", group_of(IS, 12, "element") == {12} and len(group_of(IS, 0, "element")) == 12)
check("a click on an atom means that atom", group_of(IS, 7, "atom") == {7})

# ------------------------------------------------------------------------------------------------ the calculation
par = {"final_file": str(tmp / "fs.traj"), "n_images": 3, "method": "neb", "ts_freq_check": False}
a = w.step_neb(ctx(), IS.copy(), par, "slab", 2, tmp / "a")
other = bulk("Cu", cubic=True)                                    # another structure is loaded: the chosen file counts
b = w.step_neb(ctx(), other, {**par, "initial_file": str(tmp / "is.traj")}, "bulk", None, tmp / "b")
check("NEB from an initial file = NEB from the loaded structure", np.allclose(a["results"]["energies_ev"], b["results"]["energies_ev"], atol=1e-6),
      (a["results"]["energies_ev"], b["results"]["energies_ev"]))
check("the barrier is the known one", 0.35 < b["results"]["barrier_forward_ev"] < 0.39, b["results"]["barrier_forward_ev"])
check("the result names the initial file and the number of fixed atoms", b["results"].get("initial_file") == "is.traj" and b["results"]["n_fixed"] == 8
      and "initial_file" not in a["results"], b["results"].get("n_fixed"))
c = w.step_neb(ctx(), IS.copy(), {**par, "fix": "indices", "fix_value": "1-8"}, "slab", 2, tmp / "c")
check("the same atoms given by number: the same path", np.allclose(a["results"]["energies_ev"], c["results"]["energies_ev"], atol=1e-6))
imgs = __import__("ase.io", fromlist=["read"]).read(c["files"][0], ":")
check("fixed atoms stay where they were in every image", all(np.allclose(im.positions[:8], IS.positions[:8], atol=1e-8) for im in imgs))
check("the free ones moved", max(abs(im.positions[12] - IS.positions[12]).max() for im in imgs) > 1.0)
bad = w.step_neb(ctx(), IS.copy(), {**par, "fix": "indices", "fix_value": "1-4,13", "steps": 1, "relax_endpoints": False}, "slab", 2, tmp / "d")
check("a fixed atom with different places at the two ends: a warning names it", any("13" in x and ("sabit" in x.lower() or "fixed" in x.lower()) for x in bad["warnings"]), bad["warnings"])
for what, extra in (("all atoms fixed", {"fix": "indices", "fix_value": "1-13"}), ("missing initial file", {"initial_file": str(tmp / "no.cif")})):
    try:
        w.step_neb(ctx(), IS.copy(), {**par, **extra}, "slab", 2, tmp / "e")
        check(f"{what}: stops with a message", False)
    except (ValueError, FileNotFoundError) as exc:
        check(f"{what}: stops with a message", len(str(exc)) > 20)
sf = IS.copy()                                                   # nearest image: an atom across the boundary has not moved
sf.positions[0] += sf.cell[0]
check("an atom written on the other side of the cell has not moved", w.fixed_that_move(IS, sf, [0]) == [] and w.fixed_that_move(IS, FS, [0, 12]) == [12])
txt = step_sentence({"id": "neb", "params": par, "results": b["results"]})
check("methods text: the number of atoms held in place", "with 8 atoms held in place" in txt, txt)
check("methods text: none held", "held" not in step_sentence({"id": "opt", "params": {}, "results": {"n_fixed": 0}}))

# ------------------------------------------------------------------------------------------------ settings and checks before the run
model = get_model("MACE_MP:medium")
check("the initial file may stay empty; a wrong path is caught", not any(n == "initial_file" for n, _ in validate_params("neb", {}, "slab"))
      and ("initial_file", "v_file_not_found") in validate_params("neb", {"initial_file": "/no/such.cif"}, "slab"))
check("empty by default: the loaded structure", defaults_for("neb")["initial_file"] == "")
info = StructureInfo(str(tmp / "is.traj"), len(IS), "slab", 2, tuple(IS.get_chemical_symbols()))
wrong = StructureInfo("cu", 4, "bulk", None, ("Cu",) * 4)
plan = build_plan(["neb"], model, "slab")
fs = {"final_file": str(tmp / "fs.traj")}
keys = lambda s, prm: [i.key for i in run_preflight(plan, {"neb": prm}, model, {}, s)]  # noqa: E731
check("good ends: nothing to stop for", not has_blockers(run_preflight(plan, {"neb": fs}, model, {}, [info])) and "pf_neb_fixed_moves" not in keys([info], fs))
check("another structure loaded: stops without an initial file, not with one", "pf_neb_natoms" in keys([wrong], fs)
      and "pf_neb_natoms" not in keys([wrong], {**fs, "initial_file": str(tmp / "is.traj")}))
check("a moving atom that is fixed is asked about before the run", "pf_neb_fixed_moves" in keys([info], {**fs, "fix": "indices", "fix_value": "13"}))
check("one initial file for several structures is asked about", "pf_neb_is_batch" in keys([info, info], {**fs, "initial_file": str(tmp / "is.traj")}))
(tmp / "junk.cif").write_text("nothing", encoding="utf-8")
check("an unreadable initial file stops the run", "pf_neb_is_unreadable" in keys([info], {**fs, "initial_file": str(tmp / "junk.cif")}))

# ------------------------------------------------------------------------------------------------ the windows
try:
    import tkinter as tk
    root = tk.Tk()
except Exception as exc:
    root = None
    print("NOTE no display, the windows are not checked:", exc)
if root is not None:
    from ui.workbench.compute_panel import ComputeSetupPanel
    from ui.workbench.step_screens import StepScreen

    root.geometry("300x200+0+0")

    def settle(n=4):
        for _ in range(n):
            root.update()
            root.after(20)

    for lang in ("tr", "en"):
        i18n.set_language(lang, persist=False)
        panel = ComputeSetupPanel(root)
        panel.pack()
        panel.set_structure("is", str(tmp / "is.traj"))
        panel.set_selection(["neb"])
        panel.step_params["neb"] = dict(fs)
        scr = StepScreen.create(root, panel, "neb", panel.plan.steps[0])
        settle()
        names = scr.sec_names["ss_sec_structures"]
        ys = [scr.boxes[n].winfo_rooty() for n in names]
        check(f"[{lang}] NEB rows from the top: initial, final, guess", names[:2] == ["initial_file", "final_file"] and ys == sorted(ys), (names, ys))
        shown = scr.vars["initial_file"].get()
        check(f"[{lang}] the initial row is filled in with the loaded structure", shown == i18n.t("ss_neb_from_loaded", name="is") and scr.raw()["initial_file"] == "", shown)
        check(f"[{lang}] no way back is offered while nothing was changed", not scr.btn_is_back.winfo_manager())
        scr.vars["initial_file"].set(str(tmp / "fs.traj"))
        settle()
        v = scr.raw()
        check(f"[{lang}] a chosen file is kept, with a button back", v["initial_file"].endswith("fs.traj") and scr.btn_is_back.winfo_manager() == "pack")
        scr.btn_is_back.invoke()
        settle()
        check(f"[{lang}] back to the loaded structure", scr.raw()["initial_file"] == "" and scr.vars["initial_file"].get() == shown)
        check(f"[{lang}] the screen says which atoms are fixed", "(1-8)" in scr.section_hints["ss_sec_fix"].cget("text"), scr.section_hints["ss_sec_fix"].cget("text"))
        why = scr.fix_why.cget("text")
        check(f"[{lang}] what is fixed when: slab and path", i18n.t("ss_fix_why_slab") in why and i18n.t("ss_fix_why_path") in why)

        win = scr.pick_fixed()
        settle(8)
        vw = win.viewer
        check(f"[{lang}] 3D window: the atoms fixed now are marked", vw.marked == set(range(8)) and win.fixed == set(range(8)))
        n8 = sum(1 for it in vw._build_scene(600, 400)[0] if it[0] == "ring")
        check(f"[{lang}] … and drawn (with their copies on the cell's faces)", n8 >= 8, n8)
        vw.redraw()
        x, y, _r, _i = next(h for h in reversed(vw._atom_hits) if vw.disp_origin[h[3]] == 12)
        hit = vw.click(x, y)
        check(f"[{lang}] a click on the picture fixes that atom", 12 in win.fixed and hit.startswith("atom:") and not vw.selected_indices, (hit, win.fixed))
        vw.redraw()
        x, y, _r, _i = next(h for h in reversed(vw._atom_hits) if vw.disp_origin[h[3]] == 12)
        vw.click(x, y)
        check(f"[{lang}] a second click frees it", 12 not in win.fixed)
        win.mode_var.set("layer")
        win.pick(5)
        check(f"[{lang}] a click on a fixed layer frees the layer", win.fixed == {0, 1, 2, 3})
        win.mode_var.set("atom")
        win.pick(12)
        check(f"[{lang}] the numbers are written under the picture", "1-4,13" in win.count_lbl.cget("text"), win.count_lbl.cget("text"))
        win._ok()
        settle()
        v = scr.raw()
        check(f"[{lang}] OK writes the atoms as numbers", (v["fix"], v["fix_value"]) == ("indices", "1-4,13") and scr.fixed_now(v) == [0, 1, 2, 3, 12], (v["fix"], v["fix_value"]))
        check(f"[{lang}] the moving gold atom is fixed now: the screen warns", "Au 13" in scr.section_hints["ss_sec_fix"].cget("text"))
        check(f"[{lang}] the settings window has the input again", scr.grab_current() is not None and str(scr.grab_current()) == str(scr))
        win = scr.pick_fixed()
        win.set_fixed(())
        win._ok()
        settle()
        check(f"[{lang}] no atom chosen: nothing is fixed", scr.raw()["fix"] == "none" and scr.fixed_now(scr.raw()) == [])
        scr.vars["initial_file"].set(str(tmp / "is.traj"))
        scr._ok()
        panel.apply_editor_result("neb", scr)
        panel.refresh()
        check(f"[{lang}] the plan says that both ends are files", panel.plan.steps[0].input_key == "input_neb_files")
        spec = panel.get_job_spec()["steps"][0]["params"]
        check(f"[{lang}] the job gets the initial file", spec["initial_file"].endswith("is.traj") and spec["fix"] == "none")
        panel.step_params.clear()
        panel.set_selection(["opt", "neb"])
        scr = StepScreen.create(root, panel, "neb", panel.plan.steps[-1])
        settle()
        check(f"[{lang}] after a relaxation the initial row names that step", scr.vars["initial_file"].get() == i18n.t("ss_neb_from_step", n=1, calc=i18n.t("calc_opt")), scr.vars["initial_file"].get())
        scr.destroy()
        scr = StepScreen.create(root, panel, "opt", panel.plan.steps[0])
        settle()
        check(f"[{lang}] relaxation has the same 3D choice", scr.btn_pick.winfo_manager() == "pack")
        scr.geometry("800x560")
        settle(8)
        cut = [n for n, b in scr.boxes.items() if b.winfo_ismapped() and b.winfo_rootx() + b.winfo_width() > scr.left.winfo_rootx() + scr.left.winfo_width() + 1]
        check(f"[{lang}] narrow window: no setting is cut at the right edge", not cut, cut)
        scr.destroy()
        panel.destroy()
    root.destroy()

bad = [n for n, k in results if not k]
print(f"{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
