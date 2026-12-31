"""The command palette (stage 76): Ctrl+K finds every command, calculation and recent file by its Turkish or English name.

A calculation only opens Compute Setup; nothing here may start a job. The search part needs no display.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import os, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
_tmp = Path(tempfile.mkdtemp(prefix="palette_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(_tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(_tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (not cond and str(extra)) else ""))


def finish():
    bad = [n for n, ok in results if not ok]
    print(f"\n{len(results) - len(bad)}/{len(results)} passed")
    sys.exit(1 if bad else 0)


# ---- the search, without a window ----------------------------------------------------------------------------------------------
from core.workflow.calc_catalog import CALCS
from core.workflow.find_command import CALC_WORDS, Entry, find
from services.i18n import i18n

calcs = [Entry("calc:" + c.id, "calc", (i18n.t("calc_" + c.id, "tr"), i18n.t("calc_" + c.id, "en")), words=CALC_WORDS.get(c.id, "")) for c in CALCS]
first = lambda q, es=calcs: (find(q, es) or [Entry("none", "", ("", ""))])[0].key.split(":")[-1]
check("every calculation has other words to find it by", not [c.id for c in CALCS if c.implemented and c.id not in CALC_WORDS])
WORDS = {"eos": "eos", "hal denklemi": "eos", "bulk modulus": "eos", "rdf": "rdf", "msd": "msd", "difüzyon": "msd", "DIFUZYON": "msd", "diffusion": "msd", "fonon": "phon",
         "phonon": "phon", "ısıl iletkenlik": "bte", "isil iletkenlik": "bte", "ISIL İLETKENLİK": "bte", "thermal cond": "bte", "gevşetme": "opt", "relax": "opt",
         "yuzey enerjisi": "surf", "surface energy": "surf", "neb": "neb", "bariyer": "neb", "gcmc": "gcmc", "izoterm": "gcmc", "nvt": "nvt", "elastik": "elastic",
         "elastc": "elastic", "tek nokta": "sp"}
wrong = {q: first(q) for q, want in WORDS.items() if first(q) != want}
check(f"{len(WORDS)} words, abbreviations and spellings find their calculation first", not wrong, wrong)
check("nothing is shown for a word that fits nothing", find("qqqq", calcs) == [])
check("nothing typed: what was used last comes first, then the rest", [e.key for e in find("", calcs, ["calc:rdf", "calc:eos"])][:2] == ["calc:rdf", "calc:eos"] and len(find("", calcs, ["calc:rdf"])) == len(calcs))

# ---- the window ----------------------------------------------------------------------------------------------------------------
import tkinter as tk
from tkinter import ttk
try:
    root = tk.Tk()
except tk.TclError as exc:
    print(f"SKIP window checks: no display ({exc})")
    finish()

from ui import theme
from ui.workbench import menus as M, palette as P
from ui.workbench import workbench_window as W

theme.set_mode("light")
i18n.set_language("en", persist=False)
root.geometry("1366x740+0+0")
app = W.MaterialsWorkbenchApp(root)


def settle(ms=150):
    end = time.time() + ms / 1000
    while time.time() < end:
        root.update()
        time.sleep(0.01)


started = []
app._run_job_from_spec = lambda spec: started.append(spec)
app.compute_panel.on_run_job = app._run_job_from_spec
app._start_job = lambda job: started.append(job)
settle(500)

everything = P.entries(app)
menu = [("/".join((" › ".join(P._both(p)[1] for p in path), P._both(label)[1]))) for path, label in M.commands(app._menubar) if path[-1] not in ("Recent Projects", "Recent Structures")]
keys = [e.key for e in everything]
check(f"all {len(menu)} commands of the menus are in the palette", len(menu) > 80 and not [m for m in menu if "cmd:" + m not in keys], [m for m in menu if "cmd:" + m not in keys][:6])
check("every entry has a key of its own", len(set(keys)) == len(keys), [k for k in keys if keys.count(k) > 1][:4])
lost = [(e.key, n) for e in everything for n in e.names if e not in find(n, everything)[:4]]
check("every entry is found by its Turkish and by its English name, among the first four", not lost, lost[:8])
name = lambda q: (find(q, everything) or [Entry("none", "", ("", ""))])[0].names[1]
NAMES = {"kurulum": "Compute Setup", "hesap kurulumu": "Compute Setup", "setup": "Compute Setup", "yüzey": "Slab and Defect Builder", "surface": "Slab and Defect Builder", "slab": "Slab and Defect Builder",
         "koyu": "Dark", "dark": "Dark", "tam ekran": "Full Screen", "çalıştır": "Run Job", "calistir": "Run Job", "durdur": "Stop Job", "gözenek": "Pore Analysis (MOF)", "xrd": "Powder XRD",
         "kuyruk": "Run the queue", "katalog": "Model Catalogue", "eos": "Equation of state (EOS)", "kısayol": "Keyboard Shortcuts", "yardım": "Workbench Help"}
wrong = {q: name(q) for q, want in NAMES.items() if name(q) != want}
check("words find the command that is meant", not wrong, wrong)
both = {q: {e.names[1] for e in find(q, everything)} & {"Slab and Defect Builder", "Structure and Trajectory Analysis"} for q in ("arayer", "ara yer", "interstitial")}
check("'arayer', the older 'ara yer' and 'interstitial' find the defect builder and the analysis", all(len(v) == 2 for v in both.values()), both)
for q, two in {"dil": {"Türkçe", "English"}, "language": {"Türkçe", "English"}, "tema": {"Light", "Dark", "Same as the System"}, "theme": {"Light", "Dark", "Same as the System"}}.items():
    check(f"'{q}' shows {', '.join(sorted(two))} at the top", {e.names[1] for e in find(q, everything)[:len(two)]} == two, [e.names[1] for e in find(q, everything)[:4]])

# a command added to a menu later
extra = tk.Menu(app._menubar, tearoff=0)
extra.add_command(label="Brand New Command...", command=lambda: started.append("new"))
app._menubar.add_cascade(label="Extra", menu=extra)
check("a command added to the menus is found without a word here", any(e.names[1] == "Brand New Command" for e in P.entries(app)))
app._menubar.delete("end")

# keys: in the window, in a text box, in a child window
entry = app.search_entry
entry.insert(0, "abc def")


def press(w, seq):
    w.focus_force()
    settle(60)
    w.event_generate(seq)
    settle(120)
    return app._palette if app._palette is not None and app._palette.winfo_exists() else None


for w, what in ((root, "the main window"), (entry, "a search box"), (app.notebook_text, "the notebook")):
    if not w.winfo_ismapped():
        app.set_panel("right", True)
        app.right_panel.nb.select(1)
        settle(200)
    if what == "a search box":
        w.icursor(0)
    if what == "the notebook":
        w.delete("1.0", "end")
        w.insert("1.0", "line one")
        w.mark_set("insert", "1.0")
    for seq in ("<Control-k>", "<Control-Shift-P>"):
        p = press(w, seq)
        check(f"{seq} opens the palette from {what}, ready to type", p is not None and root.focus_get() is p.entry, root.focus_get())
        if p is not None:
            p.close()
            settle(60)
printed = []
app.shortcuts.do_report = lambda: printed.append(1)
press(root, "<Control-Shift-P>")
app.shortcuts.do_palette()
check("Ctrl+Shift+P does not print the report, Ctrl+P still does", not printed and (press(root, "<Control-p>") is None) and printed == [1], printed)
check("Ctrl+K deleted nothing in the text boxes", entry.get() == "abc def" and app.notebook_text.get("1.0", "end").strip() == "line one", (entry.get(), app.notebook_text.get("1.0", "end")))
entry.delete(0, "end")
app.set_panel("right", False)

p = press(root, "<Control-k>")
p2 = press(p.entry, "<Control-k>")
check("the same key closes it", p2 is None)
p = app.shortcuts.do_palette()
settle()
stopped = []
app.shortcuts.do_stop = lambda *a, **k: stopped.append(1)
p.entry.event_generate("<Escape>")
settle()
check("Esc closes the palette and does not reach Stop", app._palette is None and not stopped)
app.shortcuts.do_palette()
settle()
app.viewer_3d.canvas.event_generate("<Button-1>", x=20, y=20)
settle()
check("a click beside it closes it", app._palette is None)

# what cannot run now
p = app.shortcuts.do_palette()
p.said.set("Stop Job")
settle()
check("a command that cannot run now is pale, with the reason beside it and below", p.list.item("0", "tags") == ("off",) and i18n.t("sc_nothing_running") in str(p.list.item("0", "values")) and p.foot.cget("text") == i18n.t("sc_nothing_running"))
p.go()
settle()
check("... and Enter does not run it", app._palette is p and not stopped)
p.close()
by_name = {e.names[1]: e for e in P.entries(app)}
loaded = app.active_structure_id in app.structures
check("Run and Save As say that a structure is needed first, until there is one", all(bool(by_name[n].why_not) != loaded for n in ("Run Job", "Save Structure As")) and by_name["Undo"].why_not != "" and by_name["Run the queue"].why_not != "",
      (loaded, by_name["Run Job"].why_not))

# a calculation: setup opens with it ticked, nothing starts
p = app.shortcuts.do_palette()
p.said.set("eos")
settle()
p.entry.event_generate("<Return>")
settle(500)
sw = app.compute_panel.setup_window
check("a calculation opens Compute Setup with it ticked", sw is not None and sw.winfo_exists() and "eos" in app.compute_panel.selected, app.compute_panel.selected)
p = press(sw, "<Control-k>")
check("the palette opens in a child window too", p is not None and p.host is sw)
p.said.set("rdf")
p.go()
settle(300)
check("a second one is added, the first stays ticked", {"eos", "rdf"} <= set(app.compute_panel.selected))
before = list(app.compute_panel.selected)
P.choose_calc(app, "eos")
check("choosing it again does not untick it", app.compute_panel.selected == before)
for c in CALCS:
    P.choose_calc(app, c.id)
settle(200)
check("no calculation of the palette starts a job", not started and not app.jobs and not app.job_runner.is_running(), (started[:1], app.jobs[:1]))
sw.destroy()
app.compute_panel.clear_selection()
settle()
p = app.shortcuts.do_palette()
settle()
check("opened empty: the last used are on top", [e.key for e in p.hits[:2]] == ["calc:rdf", "calc:eos"], [e.key for e in p.hits[:3]])
p.close()
check("what was used last is kept for the next start", [i["name"] for i in type(app.recent)(app.recent.state_dir).data["commands"]][:2] == ["calc:rdf", "calc:eos"])

# keys in the list, both languages and themes, sizes
top_ok, seen = [], []
for mode in ("light", "dark"):
    app.set_theme(mode)
    for lang, word, want in (("tr", "surface energy", "Yüzey enerjisi"), ("en", "yüzey enerjisi", "Surface energy")):
        app.lang_var.set(lang)
        settle(250)
        for size in ("1536x800+0+0", "1366x700+0+0", "1024x600+0+0"):
            root.geometry(size)
            settle(200)
            p = app.shortcuts.do_palette()
            settle(120)
            r = (p.winfo_x(), p.winfo_y(), p.winfo_width(), p.winfo_height())
            mid = abs(r[0] + r[2] / 2 - root.winfo_width() / 2) <= 2
            rows = {w.winfo_y() for w, _g in app.top_flow.items if w.winfo_ismapped()} if hasattr(app.top_flow, "items") else set()
            icon = app.btn_palette
            at_end = icon.winfo_rootx() + icon.winfo_width() >= app.top_flow.winfo_rootx() + app.top_flow.winfo_width() - 3
            if not (mid and r[0] >= 0 and r[1] + r[3] <= root.winfo_height() and app.top_flow.rows() == 1 if callable(getattr(app.top_flow, "rows", None)) else mid) or not at_end:
                top_ok.append((mode, lang, size, r, rows, at_end))
            p.said.set(word)
            settle(60)
            col = lambda c: sum(v / 257 for v in root.winfo_rgb(c)) / 3
            ground, ink = col(p.entry.cget("bg")), col(p.entry.cget("fg"))
            if p.hits[0].names[0 if lang == "tr" else 1] != want or want not in p.list.item("0", "text") or (ground < 100) != (mode == "dark") or abs(ground - ink) < 90:
                seen.append((mode, lang, size, p.hits[0].names, ground, ink))
            p.move(1)
            down = p.list.selection()
            p.move(-1)
            p.move(-1)
            if down != ("1",) or p.list.selection() != (str(len(p.hits) - 1),):
                seen.append(("arrows", down, p.list.selection()))
            p.close()
check("in the middle, inside the window, the search icon at the right end of a one-row bar: 3 sizes, 2 languages, 2 themes", not top_ok, top_ok[:3])
check("found and written in the language of the program, readable in both themes, the arrows go round", not seen, seen[:3])

app.lang_var.set("en")
app.set_theme("light")
settle(200)
tools = next(m for m in (app._menubar.nametowidget(app._menubar.entrycget(i, "menu")) for i in range(app._menubar.index("end") + 1) if app._menubar.type(i) == "cascade" and app._menubar.entrycget(i, "label") == "Tools"))
check("first entry of Tools, with its key", tools.entrycget(0, "label") == "Command Palette..." and tools.entrycget(0, "accelerator") == "Ctrl+K")
from ui.workbench.shortcuts import SHORTCUTS
from gui.manual import MANUAL
check("in the list of keys and in Help", any(label == "Ctrl+K" for _s, label, _a, _k in SHORTCUTS) and all("Ctrl+K" in MANUAL[g] and "Ctrl+Shift+P" in MANUAL[g] for g in ("tr", "en")))
root.destroy()
finish()
