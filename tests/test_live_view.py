"""Live view (stage 46): the running calculation's own geometries, only while the window is open, without changing the
calculation; the window follows a real worker process. The window parts need a display (xvfb-run on Linux)."""
import json, os, sys, tempfile, time
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "services" / "calculators"))
tmp = Path(tempfile.mkdtemp(prefix="live46_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
os.environ["HOME"] = str(tmp / "home")
import mlip_worker as w
from ase import Atoms, units
from ase.build import bulk
from ase.calculators.emt import EMT
from ase.io import read, write

results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (str(extra) and not cond) else ""), flush=True)


w.log = lambda *a, **k: None
ctx = lambda: w.Ctx({"model_family": "TEST"}, EMT())  # noqa: E731
cu = bulk("Cu", cubic=True, a=3.6).repeat(2)
md = {"steps": 40, "timestep_fs": 2, "temperature_k": 300, "traj_interval": 1, "thermostat": "langevin"}


def run(folder):
    np.random.seed(3)
    w.LIVE.update(dir=folder, next=0.0, phase=0, seq=0, ref=None)
    d = Path(tempfile.mkdtemp())
    w.step_md(ctx(), cu.copy(), md, "bulk", 2, d, "nvt")
    return read(d / "nvt_trajectory.extxyz", ":")


# ---- the worker -----------------------------------------------------------------------------------------------------
live = tmp / "job"
live.mkdir()
plain = run(None)
quiet = run(str(live))
check("without the window nothing is written", not (live / "live.json").exists())
(live / "live.on").touch()
w.LIVE_SECONDS = w.LIVE_REST = 0.0          # every step, whatever the machine is doing
watched = run(str(live))
d = json.loads((live / "live.json").read_text(encoding="utf-8"))
check("watching does not change the calculation", all(np.array_equal(a.positions, b.positions) for a, b in zip(plain, watched)))
k = d["info"]["step"]
check("a frame is a geometry of the calculation itself", np.abs(np.array(d["positions"]) - watched[k].positions).max() < 1e-4, k)
v = watched[k].get_velocities() * units.fs * 1e5
check("MD frame: time, temperature, speeds in m/s, forces, displacements from the start", d["kind"] == "md" and d["info"]["time_fs"] == 2 * k
      and np.allclose(d["velocities_m_s"], v, atol=1.0) and len(d["forces_ev_a"]) == 32
      and np.allclose(d["displacement_a"], np.linalg.norm(watched[k].positions - watched[0].positions, axis=1), atol=2e-3), (d["info"], d["velocities_m_s"][:2], v[:2]))
rms = float(np.sqrt((np.array(d["velocities_m_s"]) ** 2).sum(1).mean()))
check("speeds are physical: rms = sqrt(3 kT / m)", abs(rms / (np.sqrt(3 * units.kB * d["info"]["temperature_k"] / 63.546) * units.fs * 1e5) - 1) < 0.02, rms)
a = cu.copy()
r = w.mc_chain(a, EMT(), 300, 5, 10, method="hmc", seed=0)
d = json.loads((live / "live.json").read_text(encoding="utf-8"))
check("Monte Carlo frame: the last accepted state, no speeds", d["kind"] == "mc" and np.abs(np.array(d["positions"]) - a.positions).max() < 1e-4 and "velocities_m_s" not in d)
b = cu.copy()
b.rattle(0.1, seed=1)
b.calc = EMT()
w.run_optimizer(b, "BFGS", 0.01, 100)
d = json.loads((live / "live.json").read_text(encoding="utf-8"))
check("relaxation frame: fmax and the largest force agree", d["kind"] == "opt" and abs(np.linalg.norm(d["forces_ev_a"], axis=1).max() - d["info"]["fmax_ev_a"]) < 2e-4, d["info"])
w.LIVE["next"] = 0.0
w.live_frame(object())
check("a fault in the picture never stops the calculation", True)
w.LIVE_SECONDS, w.LIVE_REST = 0.1, 30.0
n0 = w.LIVE["seq"]
t0 = time.time()
w.LIVE["next"] = 0.0
while time.time() - t0 < 1.0:
    w.live_frame(b)
check("at most about ten frames a second", 1 <= w.LIVE["seq"] - n0 <= 11, w.LIVE["seq"] - n0)
w.LIVE["dir"] = None

# ---- the window -----------------------------------------------------------------------------------------------------
import tkinter as tk
try:
    root = tk.Tk()
except tk.TclError as exc:
    root = None
    print(f"SKIP window checks: {exc}")
if root is not None:
    from services.i18n import i18n
    from ui.workbench.live_window import arrow_scale, ramp
    from ui.workbench.workbench_window import MaterialsWorkbenchApp
    check("colour scale: blue, yellow, red", ramp(0) == (37, 99, 235) and ramp(0.5) == (250, 204, 21) and ramp(1) == (220, 38, 38) == ramp(9))
    check("arrow scale: a round number that makes a typical arrow about 1 Å", arrow_scale("speed", 480.0) == 200 and arrow_scale("force", 0.21) == 0.2)
    root.geometry("1366x768")
    app = MaterialsWorkbenchApp(root)
    i18n.set_language("tr")
    root.update()
    before = (app.loaded_atoms.get("CU_LIVE"), app.active_structure_id)
    app.loaded_atoms["CU_LIVE"], app.active_structure_id = cu, "CU_LIVE"
    win = app.open_live_view()
    check("before the first frame: the structure that is open, not an example", win.viewer.atoms is not cu and len(win.viewer.atoms) == len(cu)
          and set(win.viewer.atoms.get_chemical_symbols()) == {"Cu"} and "Cu" in win.viewer.structure_name, str(win.viewer.atoms))
    app.active_structure_id = before[1]
    app.loaded_atoms.pop("CU_LIVE")
    said = lambda: {str(b.cget("text")) for b in win.viewer.edit_buttons.values()}                    # noqa: E731
    check("its tools speak the program's language", i18n.translate_text("Save as New Structure...", "tr") in said() and "Save as New Structure..." not in said(), str(said()))
    i18n.set_language("en")
    root.update()
    check("and the other one after a change", "Save as New Structure..." in said(), str(said()))
    i18n.set_language("tr")
    root.update()
    check("one window only", app.open_live_view() is win)
    root.update()
    check("without a job: says what it waits for", "bekleniyor" in win.info.cget("text") or win.info.cget("text") == i18n.t("lv_wait"))
    write(tmp / "cu.cif", cu)
    spec = {"job_id": "JOB_WF_001", "structure_path": str(tmp / "cu.cif"), "output_dir": str(tmp / "run"), "model_family": "EMT", "model_variant": "", "device": "cpu",
            "lang": "tr", "chain": True, "on_fail": "stop", "python_executable": sys.executable,
            "steps": [{"id": "nvt", "params": {"steps": 4000, "timestep_fs": 2, "temperature_k": 600, "traj_interval": 50}, "analyses": []}]}
    app._handle_job_finished = lambda *_a, **_k: None
    app.job_runner.start(spec)
    seen, t0 = {}, time.time()
    win.color_var.set(win.labels[2])
    while time.time() - t0 < 90 and (time.time() - t0 < 2 or app.job_runner.is_running()):
        root.update()
        if win.frame is not None and win.frame["seq"] not in seen:
            seen[win.frame["seq"]] = (win.frame["info"].get("time_fs"), win.viewer.disp_pos.copy(), len(win.viewer.disp_symbols), win.viewer.atom_rgb)
        time.sleep(0.01)
    fr = [seen[k] for k in sorted(seen)]
    check(f"the window followed a running job ({len(fr)} frames drawn)", len(fr) >= 4, len(fr))
    if len(fr) >= 4:
        times = [f[0] for f in fr if f[0] is not None]
        check("frames come in order and the atoms move", times == sorted(times) and np.abs(fr[1][1] - fr[-1][1]).max() > 0.01, times)
        check("no atom jumps to the other side of the cell between frames", max(np.abs(x[1] - y[1]).max() for x, y in zip(fr[1:], fr[2:]) if x[2] == y[2]) < 2.0 and len({f[2] for f in fr[1:]}) == 1)
        check("atoms are coloured by speed", fr[-1][3] is not None and len(fr[-1][3]) == 32 and len(set(fr[-1][3])) > 5)
    for _ in range(30):
        root.update()
        time.sleep(0.02)
    check("after the job: the last frame stays and the window says so", i18n.t("lv_ended") in win.info.cget("text"), win.info.cget("text"))
    fr0, n_all = win.frames, len(win.frames)
    win._mute = False
    win._on_slider("2")
    root.update()
    check("slider: an earlier frame of the calculation, picture frozen", win.paused and win.frame is fr0[1] and np.allclose(win.viewer.atoms.positions, fr0[1]["pos"])
          and win.btn_pause.cget("text") == i18n.t("lv_resume"))
    win.toggle_pause()
    check("back to live: the newest frame", not win.paused and win.at == n_all - 1)
    win.trail_var.set(True)
    win.arrow_var.set(win.arrow_labels[1])
    win._redraw()
    x = win._arrow["speed"]
    check("trails are the earlier positions, arrows are velocity times the time written above", win.viewer.trails.shape[1:] == (32, 3)
          and np.allclose(win.viewer.trails[-1], win.frame["pos"]) and np.allclose(win.viewer.vectors, win.frame["v_speed"] * 1e-5 * x)
          and i18n.t("lv_a_speed_scale", x=f"{x:g}") in [win.legend.itemcget(q, "text") for q in win.legend.find_all() if win.legend.type(q) == "text"])
    g = win.graph_series()
    check("graphs: energy and temperature of the frames", [q[0] for q in g] == ["energy", "temperature"] and g[1][2][-1] == win.frame["info"]["temperature_k"])
    png = tmp / "live.png"
    win.viewer.export_png(str(png), scale=1)
    check("the picture with trails and arrows can be saved", png.stat().st_size > 5000)
    folder = app.job_runner.live_dir
    win.destroy()
    check("closing the window ends the writing", not (Path(folder) / "live.on").exists())
    check("the loaded structure of the Workbench is untouched", app.open_live_view().viewer is not getattr(app, "viewer", None))
    app._popup_windows["live"].destroy()
    root.destroy()

bad = [n for n, k in results if not k]
print(f"{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
