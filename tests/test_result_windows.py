"""The other windows that show results, with results in them: the comparison tab, two structures, the reference, the live view of a running job.

Nothing reports an error, nothing is cut, every text of a chart can be read, and a change of language and theme reaches all of it.
The results are those of small real jobs (tests/result_sample.py). Needs a display.

    python tests/test_result_windows.py [--keep=DIR] [--shots=DIR]     DIR of the jobs to use again; pictures of the windows"""
import shutil, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from result_sample import *                                             # noqa: F401,F403 - the jobs, the program, the checks


def shot(name):
    if "shots" in ARGS:
        from PIL import ImageGrab
        ws.pump(root, 0.3)
        ImageGrab.grab(xdisplay=os.environ["DISPLAY"]).save(Path(ARGS["shots"]) / f"{name}.png")


def reads(fig) -> list[str]:
    """Texts of a chart that cannot be read: outside the picture, or in a colour close to the ground they stand on."""
    from matplotlib.colors import to_rgb
    fig.canvas.draw()
    r, (width, height) = fig.canvas.get_renderer(), fig.canvas.get_width_height(physical=True)
    out = []

    def light(c):
        return sum(k * v for k, v in zip((0.3, 0.59, 0.11), to_rgb(c)))
    for ax in fig.axes:
        leg = ax.get_legend()
        parts = [(x, ax.get_facecolor() if x in ax.texts else fig.get_facecolor()) for x in (ax.xaxis.label, ax.yaxis.label, ax.title, *ax.texts)]
        parts += [(x, leg.get_frame().get_facecolor()) for x in leg.get_texts()] if leg else []
        for x, ground in parts:
            if not x.get_text():
                continue
            b = x.get_window_extent(r)
            if b.x0 < -1 or b.y0 < -1 or b.x1 > width + 1 or b.y1 > height + 1:
                out.append(f"{x.get_text()!r} leaves the picture")
            if abs(light(x.get_color()) - light(ground)) < 0.3:
                out.append(f"{x.get_text()!r} has the colour of its ground")
        if len(fig.axes) == 2 and ax is fig.axes[0] and ax.title.get_window_extent(r).overlaps(fig.axes[1].title.get_window_extent(r)):
            out.append("the two titles lie over each other")
    return out


app.root.geometry("1536x864+0+0")
app.set_theme("light")
before = len(errors)
where[0] = "a finished job"
app.open_workflow_results = lambda *_a: None
app._handle_workflow_finished(dict(DATA, job_id="JOB_WF_901"))
comp = app.comp_workspace
app.center_tabs.select(comp)
CURVES = ("EOS", "OPT", "CELL", "MD", "MSD", "RDF")
kinds: dict[str, list[str]] = {}
for rid, res in app.results.items():
    kinds.setdefault(res.kind, []).append(rid)
bad = {}
for lang, mode in (("tr", "light"), ("en", "dark")):
    app.lang_var.set(lang)
    app.set_theme(mode)
    ws.pump(root, 0.3)
    for kind, ids in [(k, v) for k, v in kinds.items() if k in CURVES or k in ("GCMC", "ELASTIC")]:
        for over in (False, True):
            where[0] = f"comparison {kind}"
            comp.left_cb.set(ids[0])
            comp.right_cb.set(ids[-1])
            comp.overlay_var.set(over)
            comp._trigger_compare()
            ws.pump(root, 0.1)
            shot(f"cmp_{lang}_{kind}_{int(over)}")
            for x in reads(comp.fig):
                bad.setdefault(x, []).append(f"{lang} {kind} {'overlay' if over else 'beside'}")
    ws.sweep(comp)
    ws.press(comp, (), lambda text: where.__setitem__(0, f"comparison: {text}"))
    for size in ("1024x768+0+0", "1536x864+0+0"):
        root.geometry(size)
        ws.pump(root, 0.3)
        for x in reads(comp.fig):
            bad.setdefault(x, []).append(size)
        for x in audit(comp):
            bad.setdefault(x, []).append(size)
check(f"comparison of results: {len(CURVES)} kinds with a curve, two without: everything readable, no error", set(CURVES) <= set(kinds) and not bad and len(errors) == before, (sorted(kinds), bad, sorted(set(errors[before:]))[:6]))

before, seen_ = len(errors), []
from ui.workbench.geometry_compare_dialog import GeometryCompareDialog
for lang, mode in (("tr", "dark"), ("en", "light")):
    app.lang_var.set(lang)
    app.set_theme(mode)
    pd = Path(app.project.project_dir) / "Runs"
    for k, (name, src) in enumerate((("MACE-MPA-0 medium", "bulk"), ("ORB v3", "expansion"), ("EMT", "bulk"))):
        d = pd / f"JOB_WF_{k + 1:03d}"
        d.mkdir(parents=True, exist_ok=True)
        shutil.copy(JOBS / src / "run" / "final_structure.cif", d / "final_structure.cif")
        (d / "results.json").write_text(json.dumps({"provenance": {"model_name": name}, "structures": [{"name": "Cu", "formula": "Cu4", "natoms": 4 if src == "bulk" else 1, "final_structure": str(d / "final_structure.cif")}]}), encoding="utf-8")
    geo = GeometryCompareDialog(root, test_path=str(JOBS / "bulk" / "run" / "final_structure.cif"), ref_path=str(IN / "Cu.cif"), out_dir=TMP / "Reports")
    ref = app.open_reference_compare(str(IN / "Cu.cif"))
    for name, w in (("two structures", geo), ("reference", ref)):
        where[0] = f"{lang} {name}"
        ws.pump(root, 0.5)
        w.run()
        w.lift()
        ws.pump(root, 0.3)
        shot(f"{name.split()[0]}_{lang}")
        for size in (None, "700x480+20+20"):
            if size:
                w.geometry(size)
                ws.pump(root, 0.2)
            seen_ += [f"{lang} {name}{' small' if size else ''}: {x}" for x in audit(w)]
        ws.sweep(w)
        if w.winfo_exists():
            ws.press(w, ("Büyüt", "Enlarge"), lambda text, name=name: where.__setitem__(0, f"{lang} {name}: {text}"))
        if w.winfo_exists():
            w.destroy()
check("two structures and the reference with results in them: whole, no error", not seen_ and len(errors) == before, (seen_[:8], sorted(set(errors[before:]))[:6]))

before, seen_ = len(errors), []
app._handle_job_finished = lambda *_a, **_k: None
spec = {"job_id": "JOB_WF_902", "structure_path": str(IN / "host.cif"), "output_dir": str(TMP / "live_run"), "model_family": "EMT", "model_variant": "", "device": "cpu", "lang": "tr", "chain": True,
        "on_fail": "stop", "python_executable": sys.executable, "steps": [S("opt", fmax=0.01), S("nvt", steps=6000, temperature_k=600, traj_interval=50)]}
app.lang_var.set("tr")
app.set_theme("dark")
live = app.open_live_view()
where[0] = "live view"
app.job_runner.start(spec)
t0 = time.time()
while time.time() - t0 < 60 and len(live.frames) < 4:
    ws.pump(root, 0.1)
shot("live_tr")
n = ws.sweep(live) + ws.press(live, ("Büyüt", "Enlarge"), lambda text: where.__setitem__(0, f"live view: {text}"))
if live.winfo_exists():
    for i in range(len(live.labels)):
        live.color_var.set(live.labels[i])
        live.arrow_var.set(live.arrow_labels[i % len(live.arrow_labels)])
        live._redraw()
        ws.pump(root, 0.1)
    shot("live_tr2")
    app.set_theme("light")
    app.lang_var.set("en")
    ws.pump(root, 0.5)
    shot("live_en")
    left = [x for x in texts(live) + [live.legend.itemcget(i, "text") for i in live.legend.find_all() if live.legend.type(i) == "text"] + [live.color_var.get()] if set(x) & set("ğşıİçöü") and "tıklayın" not in x]
    seen_ += [f"left in Turkish: {x}" for x in left]
    if live.legend.itemcget(next(i for i in live.legend.find_all() if live.legend.type(i) == "text"), "fill").lower() not in (app._T["ink"].lower(), app._T["muted"].lower()):
        seen_.append("the colour scale is written in the other theme's colour")
    if live.tools:
        live.toggle_tools()
    for size in ("620x440+10+10", "1100x700+10+10"):
        live.geometry(size)
        ws.pump(root, 0.2)
        seen_ += [f"live view {size}: {x}" for x in audit(live)]
got = len(live.frames) if live.winfo_exists() else 0
close(live) if live.winfo_exists() else None                       # while the job runs
app.job_runner.stop() if hasattr(app.job_runner, "stop") else None
ws.pump(root, 0.5)
check("the wheel changes no list, number or slider it passes over", not ws.turned, ws.turned[:8])
check(f"live view of a running job: {got} frames, {n} parts, no error", got >= 4 and not seen_ and len(errors) == before, (got, seen_[:8], sorted(set(errors[before:]))[:6]))
finish()
