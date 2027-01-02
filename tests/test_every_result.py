"""The results window with a real result of every calculation type: nothing reports an error, nothing is cut, no text stays in the old language.

The results are those of small real jobs (tests/result_sample.py). The window opens from the
Workbench as after a job, and on every page and tab: pointer, wheel, keys, right click, buttons, lists (tests/widget_sweep.py), saving the
tables and charts, the analysis window, other window sizes, closing while a page is drawn, a change of language and theme. Needs a display.

    python tests/test_every_result.py                 everything (on Linux with Xvfb in up to four parts side by side)
    python tests/test_every_result.py --part=1/3      one third of the pages
    python tests/test_every_result.py --keep=DIR      keep the jobs there and use them again"""
import os, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
ARGS = dict(a[2:].split("=", 1) for a in sys.argv[1:] if a.startswith("--") and "=" in a)
if "part" not in ARGS and "--jobs" not in sys.argv and shutil.which("xvfb-run") and (os.cpu_count() or 1) > 1:      # Linux: each part on a screen of its own; the first call only runs the jobs
    keep, n = ARGS.get("keep") or tempfile.mkdtemp(prefix="result_jobs_"), min(4, os.cpu_count())
    runs = [["--jobs"]] + [[f"--part={k + 1}/{n}"] for k in range(n)]

    def part(args):
        p = subprocess.run(["xvfb-run", "-a", "-s", "-screen 0 1536x864x24", sys.executable, __file__, f"--keep={keep}", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
        return p.returncode, "".join(f"[{args[0][2:]}] {x}\n" for x in (p.stdout + p.stderr).splitlines())
    done = [part(runs[0])]
    with ThreadPoolExecutor(n) as pool:
        done += pool.map(part, runs[1:])
    print("".join(text for _code, text in done))
    print("all parts passed" if not any(code for code, _t in done) else "FAILED parts: " + ", ".join(r[0][2:] for r, (code, _t) in zip(runs, done) if code))
    sys.exit(any(code for code, _t in done))
from result_sample import *                                             # noqa: F401,F403 - the jobs, the program, the checks
from services.i18n.decimals import shown                                 # noqa: E402

PART, PARTS = map(int, ARGS.get("part", "1/1").split("/"))
PAGES = [(f"s{i}", s["name"]) for i, s in enumerate(DATA["structures"])]
PAGES += [(f"s{i}_{k}", f"{s['name']} {k + 1} {x['id']}") for i, s in enumerate(DATA["structures"]) for k, x in enumerate(s["steps"])]
MINE = [p for n, p in enumerate(PAGES) if n % PARTS == PART - 1]
have = {x["id"] for s in DATA["structures"] for x in s["steps"] if x["status"] == "ok"}
check("there is a real result of every calculation type", set(rw.RENDERERS) <= have, sorted(set(rw.RENDERERS) - have))


def tabs(w) -> list:
    nb = w.page.nb if w.page is not None else None
    return [None] if nb is None else list(nb.tabs())


# ---- nothing is cut: small windows, both languages ------------------------------------------------------------------------
def cut(w) -> list[str]:
    """What a person cannot read on the open tab: also what only the page's own scrolling can never bring into view (too wide)."""
    out = [f"left the window: {x}" for x in audit(w)]
    right = w.page_scroll.canvas.winfo_rootx() + w.page_scroll.canvas.winfo_width() + 1
    font = tkfont.Font(root=root, font=ttk.Style(root).lookup("TNotebook.Tab", "font"))

    def walk(x):
        if not x.winfo_ismapped() or isinstance(x, tk.Toplevel):
            return
        if isinstance(x, ttk.Radiobutton) and x.winfo_rootx() + x.winfo_reqwidth() > right:
            out.append(f"tab name cut: {x.cget('text')}")
        if isinstance(x, tk.Label) and str(x.cget("text")) and (x.winfo_reqwidth() > x.winfo_width() + 2 or x.winfo_rootx() + x.winfo_width() > right):
            out.append(f"text cut: {str(x.cget('text'))[:50]!r}")
        if isinstance(x, ttk.Notebook) and not str(x.cget("style")).startswith("Bare"):
            names = [str(x.tab(k, "text")) for k in x.tabs()]
            seen = max((k for k in range(0, x.winfo_width(), 2) if x.identify(k, 8)), default=0)
            need = sum(font.measure(n) + 10 for n in names)
            if seen and need > seen:
                out.append(f"tab names cut: {need} px in {seen}")
        for c in x.winfo_children():
            walk(c)
    walk(w.page)
    right = w.page_head.winfo_rootx() + w.page_head.winfo_width() + 1
    walk(w.page_head)
    for name, fig in w.page.figures:                                    # axis titles, tick labels and legends inside the picture
        c = fig.canvas.get_tk_widget()
        if not c.winfo_ismapped():
            continue
        fig.canvas.draw()
        r, (width, height) = fig.canvas.get_renderer(), fig.canvas.get_width_height(physical=True)
        for ax in fig.axes:
            for part in [ax.xaxis.label, ax.yaxis.label, ax.get_legend(), *ax.texts]:
                if part is None or not part.get_visible() or (hasattr(part, "get_text") and not part.get_text()):
                    continue
                b = part.get_window_extent(r)
                if b.x0 < -1 or b.y0 < -1 or b.x1 > width + 1 or b.y1 > height + 1:
                    out.append(f"{name}: {part.get_text() if hasattr(part, 'get_text') else 'legend'!r} leaves the picture")
            lo, hi = sorted(ax.get_xlim())
            marks = [m for m in ax.get_xticklabels() if m.get_text() and m.get_visible() and lo <= m.get_position()[0] <= hi]
            boxes = [m.get_window_extent(r) for m in marks]
            if any(boxes[i].x1 > boxes[i + 1].x0 + 1 and boxes[i].x0 < boxes[i + 1].x1 - 1 for i in range(len(boxes) - 1)):
                out.append(f"{name}: numbers under the axis lie over each other: {[m.get_text() for m in marks]}")
    for b in (w.fill_button, w.btn_paper):
        if b.winfo_width() < b.winfo_reqwidth():
            out.append(f"button cut: {b.cget('text')}")
    if w.page_scroll.winfo_width() < 0.6 * w.winfo_width():
        out.append(f"the page has only {w.page_scroll.winfo_width()} of {w.winfo_width()} px")
    return sorted(set(out))


for lang, size in (("tr", "1135x692+299+83"), ("en", "1135x692+299+83"), ("tr", "1000x620+10+40")):
    i18n.set_language(lang, persist=False)
    win = open_window()
    win.geometry(size)
    bad, points, other = {}, {}, {}
    for iid, name in MINE:
        win.tree.selection_set(iid)
        ws.pump(root, 0.08)
        for tb in tabs(win):
            if tb:
                win.page.nb.select(tb)
            ws.pump(root, 0.08)
            faults = cut(win)
            if faults:                                                  # a busy computer: look again when everything has settled
                ws.pump(root, 0.4)
                faults = cut(win)
            for x in faults:
                bad.setdefault(x, []).append(name)
        s_, step_ = win._current()
        spoken = step_ is None or step_["id"] not in ("bte", "ce")        # results kept from an older version know only the language they ran in
        words = texts(win) + [m.get_text() for _n, f in win.page.figures for ax in f.axes for axis in (ax.xaxis, ax.yaxis) for m in axis.get_ticklabels()]
        for x in words:
            if lang == "tr" and shown(x, "tr") != x:
                points.setdefault(x[:90], name)
            if lang == "en" and spoken and re.search("[ğĞışŞİçÇ]", x):              # the jobs ran in Turkish; the program's own pages are English here
                other.setdefault(x[:90], name)
    check(f"[{lang}, {size.split('+')[0]}] {len(MINE)} pages: texts, tabs and tables whole", not bad, "; ".join(f"{k} ({', '.join(v[:3])}{' ...' if len(v) > 3 else ''})" for k, v in list(bad.items())[:20]))
    check(f"[{lang}] the numbers are written as in the language of the window", not points, list(points.items())[:8])
    check(f"[{lang}] what the job wrote is in the language of the window", not other, list(other.items())[:8])
    close(win)
if PART == 1:
    for size in ("1024x768+0+0", "1536x864+0+0"):
        root.geometry(size)
        ws.pump(root, 0.5)
        win = open_window(dict(DATA, output_dir=str(TMP / size)))
        ws.pump(root, 0.3)
        wide, whole = win.winfo_width(), int(size.split("x")[0])
        check(f"program {size.split('+')[0]}: the results open at least {min(int(800 * SCALE), whole)} px wide and inside it",
              wide >= min(800 * SCALE, whole) - 40 and win.winfo_x() >= -2 and win.winfo_x() + wide <= whole + 10, (win.winfo_x(), wide))
        close(win)

# ---- pointer, wheel, keys, buttons ------------------------------------------------------------------------------------------
SKIP = ("Büyüt", "Enlarge", "Eski boyut", "Restore")
for lang, mode in (("tr", "dark"), ("en", "light")):
    i18n.set_language(lang, persist=False)
    app.set_theme(mode)
    win = open_window()
    before, n, t0 = len(errors), 0, time.monotonic()
    for iid, name in MINE:
        where[0] = f"{lang} {name}"
        win.tree.selection_set(iid)
        ws.pump(root, 0.05)
        n += ws.sweep(win.right)
        for b in (win.btn_csv, win.btn_fig, win.btn_folder, win.btn_paper, win.btn_md, win.btn_load):
            if str(b.cget("state")) == "normal":
                b.invoke()
                n += 1
        ws.pump(root, 0.02)
    if win.winfo_exists():
        n += ws.sweep(win) + ws.press(win, SKIP, lambda text: where.__setitem__(0, text))
        close(win)
    check(f"[{lang}, {mode}] {len(MINE)} pages, {n} parts and buttons: no error", len(errors) == before, sorted(set(errors[before:]))[:12])
wrong = [f"{a[0]}: {' '.join(map(str, a[1:]))}" for kind, a in said if kind == "showerror"]
check("no button answered with an error window", not wrong, sorted(set(wrong))[:6])
check("every table and picture was written", saved and all(p.exists() and p.stat().st_size > 0 for p in saved), [p.name for p in saved if not p.exists()][:5])
paper = list((TMP / "al_project").rglob("settings.json"))
check("the paper package got the pages", len(paper) >= len(MINE), len(paper))

# ---- the analysis window from a result ----------------------------------------------------------------------------------------
i18n.set_language("tr", persist=False)
win = open_window()
before, opened = len(errors), 0
for iid, name in [p for p in PAGES if p[1].split()[-1] in ("cell", "nvt", "sp", "gcmc", "neb")][PART - 1::PARTS][:6]:
    where[0] = f"analysis of {name}"
    win.tree.selection_set(iid)
    ws.pump(root, 0.05)
    old = {str(x) for x in root.winfo_children()}
    win.btn_analyse.invoke()
    ws.pump(root, 0.3)
    for x in [x for x in root.winfo_children() if isinstance(x, tk.Toplevel) and str(x) not in old]:
        opened += 1
        ws.sweep(x)
        if x.winfo_exists():
            ws.press(x, ("Kapat", "Close", "Büyüt", "Eski boyut"), lambda text: where.__setitem__(0, f"analysis of {name}: {text}"))
            ws.pump(root, 0.5)
        if x.winfo_exists():
            x.destroy()
check(f"the analysis window from {opened} results: no error", opened and len(errors) == before, (opened, sorted(set(errors[before:]))[:8]))
close(win)


# ---- language and theme while the window is open, sizes, closing while a page is drawn --------------------------------------------
def pages() -> dict:
    """One window for each page, as from several jobs."""
    out = {}
    for iid, name in MINE:
        out[name] = rw.WorkflowResultsWindow(root, DATA, on_load_structure=app.load_structure, on_send_md=lambda p: None, on_paper_project=lambda p: None, on_analyse=lambda p: None)
        out[name].tree.selection_set(iid)
        ws.pump(root, 0.03)
    return out


before, left = len(errors), []
i18n.set_language("tr", persist=False)
old = pages()
for lang in ("en",):
    where[0] = f"the language became {lang}"
    i18n.set_language(lang, persist=False)
    ws.pump(root, 0.3)
    new = pages()
    ws.pump(root, 0.3)
    wide = {w.winfo_width() for w in [*old.values(), *new.values()]}
    for name in old:
        a, b = texts(old[name]), texts(new[name])
        if a != b:
            left.append((lang, name, [x for x in a if x not in b][:4], [x for x in b if x not in a][:4]))
        old[name].close()
    old = new
for w in old.values():
    w.close()
check(f"the language changed with the window open: {len(MINE)} pages read as in a new window", not left, left[:5])
check("every results window opens at the size it is given, however busy the computer is", wide == {min(1400, root.winfo_screenwidth() - 40)}, wide)
w = open_window()
for k, (iid, name) in enumerate(MINE):
    where[0] = f"theme and size on {name}"
    w.tree.selection_set(iid)
    if k % 3 == 0:
        app.set_theme(("dark", "light")[k // 3 % 2])
    for size in ("1500x780+0+0", "600x320+20+20", "1135x692+40+40"):
        w.geometry(size)
        ws.pump(root, 0.03)
    grounds = {f.get_facecolor()[:3] for _n, f in w.page.figures} if w.page else set()
    ws.pump(root, 0.1)
    if len(grounds) > 1:
        errors.append(f"{where[0]}: charts in two themes")
close(w)
for iid, name in MINE:
    where[0] = f"closed while drawing {name}"
    w = open_window(dict(DATA, output_dir=str(TMP / "again")))
    w.tree.selection_set(iid)
    root.update_idletasks()
    w.geometry("900x500+5+5")
    close(w)
ws.pump(root, 0.5)
check("the wheel changes no list, number or slider it passes over", not ws.turned, ws.turned[:8])
check("theme, size and closing while a page is drawn: no error", len(errors) == before, sorted(set(errors[before:]))[:12])
finish()
