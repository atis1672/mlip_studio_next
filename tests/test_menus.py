"""The menus by subject and the one look of every window (stage 75).

No command and no key of the old menus is lost, no menu is long, every entry has both languages. One set of drawn icons, one height
for the buttons of a row, one main button in a window; Stop is red only while a job runs; both themes; charts are dark on the screen in
the dark theme and black on white in a saved file. Skips the window checks without a display.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import os, re, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
_tmp = Path(tempfile.mkdtemp(prefix="menus_"))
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


# every command of the menus before stage 75, with its key
OLD = {
    "New Project": "Ctrl+N", "Open Project...": "", "Load Structure (CIF/XYZ/POSCAR)...": "Ctrl+O",
    "Find a Structure Online (COD)...": "", "Save": "Ctrl+S", "Save Structure As...": "Ctrl+Shift+S",
    "Save Notebook Note": "", "Print Report...": "Ctrl+P", "PDF": "", "LaTeX": "", "Markdown": "", "JSON": "",
    "Exit": "Ctrl+Q", "Undo": "Ctrl+Z", "Redo": "Ctrl+Y", "Cut": "Ctrl+X", "Copy": "Ctrl+C", "Paste": "Ctrl+V",
    "Delete": "Del", "Select All": "Ctrl+A", "Run Job": "F5", "Stop Job...": "Esc", "Copy Context to Clipboard": "",
    "Sync to Obsidian / Markdown": "", "Simulation & Workspace Settings...": "", "AI Settings...": "",
    "MD / EOS / RDF / MSD Plots...": "", "Workflow Results...": "", "Geometry Comparison Report...": "",
    "Compare Models with a Reference...": "", "Structure and Trajectory Analysis...": "", "Powder XRD...": "",
    "Pore Analysis (MOF)...": "", "Competing Phases (Materials Project)...": "", "Crystal Builder...": "",
    "Molecule Sketcher...": "", "Slab and Defect Builder...": "", "Interface Builder...": "",
    "Fill the Pores with Molecules...": "", "Batch Screening...": "", "Kinetic Monte Carlo (NEB barriers)...": "",
    "Compute Setup...": "", "Model Catalogue...": "", "Model Weights (Offline Use)...": "", "Voice Commands...": "",
    "Claude Desktop Link...": "", "Compatibility Table...": "", "Active Learning Studio": "",
    "Active Learning in Its Own Window...": "", "Send Structures to Active Learning...": "",
    "Physics Laboratories: Physics Campus...": "", "Project Explorer": "", "Inspector": "", "Jobs Table": "", "Guide": "",
    "Active Learning Workspace": "", "Active Learning Cascade": "", "Pool View": "", "Models View": "",
    "Uncertainty View": "", "Selection View": "", "DFT View": "", "Fine-tune View": "", "Report View": "", "Log View": "",
    "Live View...": "", "Cascade": "", "Tile Horizontally": "", "Tile Vertically": "", "Close All": "", "Larger": "Ctrl++",
    "Smaller": "Ctrl+-", "Normal Size": "Ctrl+0", "Türkçe": "", "English": "", "Light": "", "Dark": "",
    "Same as the System": "", "Show Guide": "", "Path to a Paper...": "", "Workbench Help...": "F1",
    "Keyboard Shortcuts...": "Ctrl+/", "Physics & Mathematics Background...": "", "Installation Guide...": "",
    "FAQ / Troubleshooting...": "", "Licences...": "", "Check for Updates...": "", "Report a Problem...": "",
    "About MLIP Workbench": "",
}
SAME = {"Active Learning Workspace": "Active Learning Studio"}      # two names of one command: one entry now

# ---- texts, without a window ------------------------------------------------------------------------------------------------
from services.i18n.strings import UI_PAIRS

pairs = dict(UI_PAIRS)
check("the nine menus have Turkish names", [pairs.get(n) for n in ("File", "Edit", "Structure", "Calculation", "Analysis", "Active Learning", "Tools", "View", "Help")]
      == ["Dosya", "Düzen", "Yapı", "Hesap", "Analiz", "Aktif Öğrenme", "Araçlar", "Görünüm", "Yardım"])
check("no old command without a Turkish name", not [l for l in OLD if l not in pairs and l not in ("Türkçe", "English", "PDF", "LaTeX", "Markdown", "JSON")])

# places named in the texts exist: "Menu > Command" in the program's own texts and guides
from ui.workbench import menus as M
src = (ROOT / "ui" / "workbench" / "menus.py").read_text(encoding="utf-8")
home = {}
for var, name in (("m_file", "File"), ("m_structure", "Structure"), ("m_calc", "Calculation"), ("m_analysis", "Analysis"), ("m_al", "Active Learning"), ("m_tools", "Tools"), ("m_view", "View")):
    i = src.index(f"    {var} = ")
    ends = [src.find(f"    {v} = ", i + 9) for v in ("m_structure", "m_calc", "m_analysis", "m_al", "m_tools", "m_view", "m_help") if src.find(f"    {v} = ", i + 9) > 0]
    for lab in re.findall(r'"([A-Z][^"\n]{4,})"', src[i:min(ends)]):
        if lab in pairs:
            home.setdefault(lab.rstrip("."), name)
wrong = []
for f in [*ROOT.glob("services/i18n/*.py"), *ROOT.glob("gui/*.py"), ROOT / "README.md", ROOT / "ACTIVE_LEARNING.md", ROOT / "docs" / "WORKFLOW.md"]:
    text = re.sub(r"\s+", " ", f.read_text(encoding="utf-8"))
    for en, menu in home.items():
        tr, menu_tr = pairs[en if en in pairs else en + "..."].rstrip("."), pairs[menu]
        for lab, right in ((en, menu), (tr, menu_tr)):
            for m in re.finditer(r"([\wçğıöşüÇĞİÖŞÜ ]{3,40}) ?[>→] ?" + re.escape(lab) + r"\b", text):
                before = m.group(1).strip()
                if not before.endswith((right, "Documents", "Belgeler", "Arrange Windows", "Pencereleri diz", "Report", "Rapor")):
                    wrong.append((f.name, before[-25:], lab))
check("texts and guides name the menu where a command is now", len(home) > 30 and not wrong, wrong[:8])

try:
    import tkinter as tk
    root = tk.Tk()
except Exception as exc:
    print(f"SKIP window checks: no display ({exc})")
    finish()
from tkinter import ttk

from services.i18n import i18n
from ui import icons, plot_colours, skin, theme
from ui.workbench.workbench_window import MaterialsWorkbenchApp
from ui_audit import audit, dark_patches, icon_of, light_patches, menu_at


def settle(ms=150):
    end = time.time() + ms / 1000
    while time.time() < end:
        root.update()
        time.sleep(0.01)


theme.set_mode("light")
i18n.set_language("en", persist=False)
root.geometry(f"{min(1480, root.winfo_screenwidth() - 20)}x{min(780, root.winfo_screenheight() - 60)}+0+0")
app = MaterialsWorkbenchApp(root)
settle(500)
now = M.commands(app._menubar)
names = [l for _p, l in now]


def walk(menu, path=()):
    end = menu.index("end")
    n = 0
    for i in range(0 if end is None else end + 1):
        kind = menu.type(i)
        if kind in ("separator", "tearoff"):
            continue
        n += 1
        label = str(menu.entrycget(i, "label"))
        if kind == "cascade":
            yield from walk(menu.nametowidget(menu.entrycget(i, "menu")), (*path, label))
        elif kind == "command":
            keys[label] = str(menu.entrycget(i, "accelerator"))
    if path:
        yield path, n


keys = {}
sizes = dict(walk(app._menubar))
lost = [l for l in OLD if SAME.get(l, l) not in names]
check(f"all {len(OLD)} commands of the old menus are in the new ones", not lost, lost)
check("their keys are the same", not [l for l, k in OLD.items() if k and keys.get(l) != k], [(l, k, keys.get(l)) for l, k in OLD.items() if k and keys.get(l) != k])
twice = {l for l in names if names.count(l) > 1 and not l.startswith("(")}
check("no command stands in two menus", not twice, twice)
direct = {p: sum(1 for q, _l in now if q == p) for p in sizes}
check("no menu is long: at most eight commands, ten rows with its submenus", max(direct.values()) <= 8 and max(sizes.values()) <= 10, (direct, sizes))
app.lang_btns["tr"].invoke()
settle(300)
check("the switch at the bottom right turns the program Turkish in one click", i18n.get_language() == "tr" and app.lang_btns["tr"].instate(["selected"]) and not app.lang_btns["en"].instate(["selected"])
      and app.lang_btns["en"].winfo_ismapped())
tr_names = [l for _p, l in M.commands(app._menubar)]
check("the whole menu follows the language", len(tr_names) == len(names) and pairs["Batch Screening..."] in tr_names and menu_at(app._menubar, "Hesap") is not None
      and not [l for l in tr_names if l in pairs and pairs[l] != l and l not in pairs.values()], [l for l in tr_names if l in pairs and pairs[l] != l][:5])
app.lang_btns["en"].invoke()
settle(300)
# the settings window, the switch and the menu always show the same choice
app.open_simulation_settings_window()
settle(300)
box = app._settings_boxes
app.lang_btns["tr"].invoke()
app.set_theme("dark")
settle(300)
seen = (box["lang"].get(), box["theme"].get())
box["lang"].set("English")
box["lang"].event_generate("<<ComboboxSelected>>")
box["theme"].set("Koyu")
settle(300)
check("language and theme are the same in the settings window, the menu and the switch", seen == ("Türkçe", "Koyu") and app._theme_choice.get() == "dark"
      and app.lang_var.get() == "en" and app.lang_btns["en"].instate(["selected"]) and box["theme"].get() == "Dark Mode", (seen, box["theme"].get()))
app._popup_windows["settings"].destroy()

# the menu bar drawn for the dark theme on Windows: the same nine menus with their submenus in the dark colours, a letter for each
os.environ["MLIP_THEMED_MENUBAR"] = "1"
app._sync_menubar()
settle(200)


def submenus(menu):
    end = menu.index("end")
    subs = [menu.nametowidget(menu.entrycget(i, "menu")) for i in range(0 if end is None else end + 1) if menu.type(i) == "cascade"]
    return subs + [x for s in subs for x in submenus(s)]


mb = app._themed_menubar
view = next(m for l, m in mb.items if l.cget("text") == "View")
labels = [view.entrycget(i, "label") for i in range(view.index("end") + 1) if view.type(i) == "cascade"]
light = [str(s) for _l, m in mb.items for s in [m] + submenus(m) if sum(root.winfo_rgb(s.cget("bg"))) > 3 * 32000]
check("dark menu bar: Language, Theme and Text Size are submenus of View here too", [x in labels for x in ("Dil / Language", "Theme", "Text Size")] == [True] * 3, labels)
check("dark menu bar: no light menu", not light, light)
letters = [l.cget("text")[l._letter].lower() for l, _m in mb.items]
check("dark menu bar: every menu has a letter of its own", len(set(letters)) == 9, letters)
os.environ.pop("MLIP_THEMED_MENUBAR")
app.set_theme("light")
settle(200)
check("... and English again; the menu's mark goes with it", i18n.get_language() == "en" and app.lang_var.get() == "en" and app.lang_btns["en"].instate(["selected"]))

check("the project's name stands over the explorer", app.proj_entry.cget("text") != "" and str(app.proj_entry.cget("compound")) == "left" and app.proj_entry.winfo_height() > 14, app.proj_entry.cget("text"))
app.lang_btns["tr"].invoke()
settle(200)
feed = app._ov_feed_txt.get("1.0", "end")
check("the activity list and its filter are in Turkish too", app._feed_filter_var.get() == "Tümü" and "activity" not in feed.lower() and "Loaded" not in feed, feed[:200])
app.lang_btns["en"].invoke()
settle(200)

# ---- icons -------------------------------------------------------------------------------------------------------------------
if icons.draw("undo", 16, "#000000") is not None:
    empty = [n for n in icons.DRAW if not icons.draw(n, 20, "#1B2430").getbbox()]
    check(f"all {len(icons.DRAW)} icons draw something", len(icons.DRAW) >= 45 and not empty, empty)
bar = [app.btn_new, app.btn_open, app.btn_save, app.btn_setup_top, app.btn_run_top, app.btn_stop_top, app.btn_queue_top]
strip = list(app.edit_strip.buttons.values())
check("top bar: every button has its icon, undo to paste too", all(icon_of(b) for b in bar) and list(app.edit_strip.buttons) == ["undo", "redo", "cut", "copy", "paste"], [icon_of(b) for b in bar])
check("top bar: one height for all of them", len({b.winfo_height() for b in bar + strip}) == 1, [b.winfo_height() for b in bar + strip])
GLYPHS = "⚙▶⏹⏭📂◉✎★⤢⤡⏵◀⏸🔍"


def glyphs(w):
    out = []
    for c in w.winfo_children():
        try:
            t_ = str(c.cget("text"))
        except tk.TclError:
            t_ = ""
        if any(g in t_ for g in GLYPHS):
            out.append(t_)
        out += glyphs(c)
    return out


check("main window: no letter used as an icon", not glyphs(root), glyphs(root))

# ---- the top bar: one row at every width, every icon says what it is ------------------------------------------------------
from ui import widgets as W


def tip_of(b) -> str:
    """What the box under the mouse says, also over a button that is off."""
    b.event_generate("<Enter>")
    settle(750)
    box = W.Tooltip._now() if callable(W.Tooltip._now) else W.Tooltip._now
    text = box.current_text() if box is not None else ""
    b.event_generate("<Leave>")
    settle(30)
    return text


from core.voice import models as VM
VM.save_settings(engine="vosk")
app._sync_voice_button()
check("Stop is off while nothing runs, and still says so", "disabled" in app.btn_stop_top.state() and "(Esc)" in tip_of(app.btn_stop_top) and "no calculation" in tip_of(app.btn_stop_top), tip_of(app.btn_stop_top))
scale0 = float(root.tk.call("tk", "scaling"))
wide = root.winfo_screenwidth()
for lang in ("tr", "en"):
    app.lang_btns[lang].invoke()
    settle(200)
    silent = [icon_of(b) for b in bar + [app.btn_open_more, app.btn_voice, app.guide_panel.btn_more, app.btn_jobs_toggle] if not tip_of(b).strip()]
    silent += [n for n in app.edit_strip.buttons if not app.edit_strip.tip(n).strip()]
    check(f"[{lang}] every icon of the bars has its explanation", not silent, silent)
    # the key written in an explanation starts that command
    done = []
    acts = {app.btn_new: "new", app.btn_open: "open", app.btn_save: "save", app.btn_run_top: "run", app.btn_stop_top: "stop"}
    old = {a: getattr(app.shortcuts, "do_" + a) for a in acts.values()}
    for a in old:
        setattr(app.shortcuts, "do_" + a, lambda *_a, x=a: done.append(x))
    from ui.workbench.shortcuts import SHORTCUTS
    seqs = {label: s_[0] for s_, label, _a, _k in SHORTCUTS if s_}
    off = []
    root.focus_force()
    for b, a in acts.items():
        m = re.search(r"\(([^)]+)\)", tip_of(b))
        done.clear()
        if m and m.group(1) in seqs:
            root.event_generate(seqs[m.group(1)])
            settle(40)
        if done != [a]:
            off.append((a, m and m.group(1), list(done)))
    for a, f in old.items():
        setattr(app.shortcuts, "do_" + a, f)
    check(f"[{lang}] the key in the explanation of New, Open, Save, Run and Stop starts that command", not off, off)
    rows, jumps = {}, {}
    for width in (1536, 1366, 1200, 1024):
        for on in (False, True):
            app.btn_stop_top.configure(state="normal" if on else "disabled")
            app.top_flow.relayout(width - 16)
            rows[width, on] = app.top_flow.rows()
            xs = [int(b.place_info()["x"]) for b in (app.btn_setup_top, app.btn_run_top, app.btn_queue_top, app.btn_voice, app.btn_stop_top)] + [int(app.guide_panel.strip.place_info()["x"])]
            if jumps.setdefault(width, xs) != xs:
                jumps[width] = (jumps[width], xs)
            if width == 1024:
                check(f"[{lang}] 1024 px{', a job runs' if on else ''}: icons only, Stop has its word only while a job runs",
                      all(str(b.cget("compound")) == "image" for b in bar[3:5]) and (str(app.btn_stop_top.cget("compound")) == "left") <= on)
    check(f"[{lang}] the top bar is one row from 1024 to 1536 px, with voice and a running job", set(rows.values()) == {1}, rows)
    check(f"[{lang}] no button moves when a job begins", not [v for v in jumps.values() if isinstance(v, tuple)], jumps)
app.btn_stop_top.configure(state="disabled")
VM.save_settings(engine="off")
app._sync_voice_button()
app.top_flow.relayout()
app.jobs.append({"id": "JOB_WF_012", "status": "Running", "elapsed": "00:01:23", "spec": {"calculations": ["opt", "bte"], "calcs": ["opt", "bte"], "steps": [{"id": "opt"}, {"id": "bte"}]}})
app.run_status_var.set(i18n.t("rs_running", j="JOB_WF_012"))
check("the bottom line begins with the running calculation by its name", app._jm_texts["run"].cget("text").startswith("Geometry optimisation (+1) is running"), app._jm_texts["run"].cget("text"))
app.run_status_var.set("Downloading model weights: 5.0 / 20.0 MB (25%)")
check("... or what it is waiting for", "5.0 / 20.0 MB" in app._jm_texts["run"].cget("text"))
app.jobs.pop()
app.run_status_var.set(i18n.t("rs_ready"))
check("... and Idle when nothing runs", app._jm_texts["run"].cget("text") == "Idle")

# ---- windows: one look, light and dark -----------------------------------------------------------------------------------
app.load_sample_structure()
settle(200)
OPEN = {"XRD": app.open_xrd, "pores": app.open_pores, "kMC": app.open_kmc, "screening": app.open_screening, "reference": app.open_reference_compare,
        "builder": app.open_builder, "crystal": app.open_crystal, "molecule": app.open_molecule, "fill": app.open_fill, "AI settings": app.open_ai_settings}


def every(w, cls):
    out = [w] if w.winfo_class() == cls else []
    for c in w.winfo_children():
        if c.winfo_class() != "Toplevel":
            out += every(c, cls)
    return out


def tops(w):
    """Every window of the program that is open, wherever it hangs."""
    out = []
    for c in w.winfo_children():
        if c.winfo_class() == "Toplevel" and not c.overrideredirect():
            out.append(c)
        out += tops(c)
    return out


for mode in ("light", "dark"):
    app.set_theme(mode)
    settle(200)
    faults = {}
    for name, open_ in OPEN.items():
        before = {str(c) for c in tops(root)}
        open_()
        settle(450)
        win = next((c for c in reversed(tops(root)) if str(c) not in before), None)
        if win is None:
            faults[name] = "no window"
            continue
        shown = [b for b in every(win, "TButton") if b.winfo_ismapped()]
        main = [b for b in shown if any(s in str(b.cget("style")) for s in ("Accent", "Run."))]
        heights = {b.winfo_height() for b in shown if str(b.cget("style")) in ("", "TButton", "Accent.TButton", "Run.TButton", "Stop.TButton", "Danger.TButton")}
        bad = []
        if len(main) > 2:
            bad.append(("main buttons", [b.cget("text") for b in main]))
        if heights and max(heights) - min(heights) > 3:
            bad.append(("heights", sorted(heights)))
        if glyphs(win):
            bad.append(("letters as icons", glyphs(win)))
        if every(win, "Button") and [b for b in every(win, "Button") if b.winfo_ismapped()]:
            bad.append(("old buttons", [b.cget("text") for b in every(win, "Button")]))
        bad += audit(win)[:3]
        bad += (light_patches(win) if mode == "dark" else dark_patches(win))[:3]
        if bad:
            faults[name] = bad
        win.destroy()
        settle(60)
    check(f"[{mode}] {len(OPEN)} windows: one main button, one height, drawn icons, nothing cut, the theme's colours", not faults, faults)

# a window given too small a size grows to its content, at most to the screen
w = tk.Toplevel(root)
w.geometry("200x80+30+30")
ttk.Frame(w, width=420, height=260).pack()
settle(500)
check("a window that is too small for its content grows", w.winfo_width() >= 420 and w.winfo_height() >= 260, (w.winfo_width(), w.winfo_height()))
w.destroy()

# ---- charts ------------------------------------------------------------------------------------------------------------------
try:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
except ImportError:
    print("SKIP chart checks: matplotlib is not installed in this Python")
else:
    def chart():
        fig = Figure(figsize=(3, 2), dpi=80)
        FigureCanvasAgg(fig)
        ax = fig.add_subplot(111)
        ax.plot([0, 1, 2], [1, 3, 2], color="#2459D6", label="MLIP")
        ax.set_xlabel("x")
        ax.legend()
        return fig

    def corner(path):
        from PIL import Image
        with Image.open(path) as im:
            return im.convert("RGB").getpixel((2, 2)), im.convert("RGB").tobytes()

    theme.set_mode("light")
    a = chart(); plot_colours.screen(a); a.savefig(_tmp / "a.png")
    theme.set_mode("dark")
    b = chart(); plot_colours.screen(b)
    on_screen = b.get_facecolor()
    b.savefig(_tmp / "b.png")
    check("a chart is dark on the screen in the dark theme", max(on_screen[:3]) < 0.3 and b.get_facecolor() == on_screen, on_screen)
    check("... and saved black on white, the same picture as in the light theme", corner(_tmp / "b.png")[0] == (255, 255, 255) and corner(_tmp / "a.png")[1] == corner(_tmp / "b.png")[1])
theme.set_mode("light")
root.destroy()
finish()
