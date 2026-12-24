"""The laboratories (Particle Lab, Optics & Laser Lab) stand on their own (stage 47): no import of the Workbench's packages
(core, ui, services, gui, active_learning, plugins), checked in the source and in a fresh interpreter; the copies in lab_common
(theme, copy menu words, settings) match the Workbench's originals; and, with a display, both windows open with F11, the
right-click menu, the stored language and theme, and still without any Workbench module loaded.

Each laboratory is checked in its own child process (python tests/test_lab_independence.py --child particle|optics), so
the modules this test itself imports from the Workbench cannot hide a missing piece."""
import ast
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FORBIDDEN = ("core", "ui", "services", "gui", "active_learning", "plugins")
LAB_DIRS = ("lab_common", "particle_lab", "optics_lab")
LAUNCHERS = ("launch_particle_lab.py", "launch_optics_lab.py")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
results = []


def check(name, ok, info=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  [{info}]"), flush=True)


def loaded_forbidden() -> list:
    return sorted(m for m in sys.modules if m.split(".")[0] in FORBIDDEN)


def lab_files():
    for d in LAB_DIRS:
        yield from sorted((ROOT / d).rglob("*.py"))
    for name in LAUNCHERS:
        yield ROOT / name


# ------------------------------------------------------------------------------------------------ child: one laboratory
def child(lab: str) -> int:
    """Runs in a fresh interpreter: imports every module of the laboratory, then opens its window (when there is a display)."""
    import importlib
    import pkgutil

    pkgs = ("lab_common", lab + "_lab")
    for pkg in pkgs:
        mod = importlib.import_module(pkg)
        for info in pkgutil.walk_packages(mod.__path__, pkg + "."):
            importlib.import_module(info.name)
    check(f"{lab}: every module of {' and '.join(pkgs)} imports without a Workbench module", not loaded_forbidden(), loaded_forbidden())

    from lab_common import theme
    from lab_common.settings import get_language, read_settings
    check(f"{lab}: language and theme come from the settings file", get_language() == "en" and theme.get_mode() == "dark"
          and read_settings().get("theme") == "dark", (get_language(), theme.get_mode()))

    try:
        import tkinter as tk
        root = tk.Tk()
    except Exception as exc:
        print(f"SKIP {lab}: window ({exc})")
        return 0 if all(results) else 1

    App = importlib.import_module(lab + "_lab.gui").App
    errors = []
    root.report_callback_exception = lambda *e: errors.append(repr(e[1]))
    app = App(root)
    root.update()
    check(f"{lab}: window opens without an error", app.failed is None and not errors, (app.failed, errors))
    check(f"{lab}: window helpers installed (no hidden error)", theme.FOLLOW_ERROR is None, repr(theme.FOLLOW_ERROR))
    check(f"{lab}: dark theme as stored", app.pal["bg"] == theme.DARK["bg"], app.pal.get("bg"))

    # F11: whole screen and back (the key is bound once for every window)
    check(f"{lab}: F11 is bound", bool(root.bind_all("<F11>")))
    root.geometry("900x600+0+0")
    root.update()
    app.info_box.focus_force()
    root.update()
    app.info_box.event_generate("<F11>")
    root.update()
    full = getattr(root, "_before_full", None) is not None or root.state() == "zoomed" or int(root.attributes("-fullscreen") or 0) == 1
    app.info_box.event_generate("<F11>")
    root.update()
    back = getattr(root, "_before_full", None) is None and root.state() != "zoomed"
    check(f"{lab}: F11 fills the screen and gives the size back", full and back, (full, back, root.geometry()))

    # right-click menu on the results box, in the window's language, and again after a language switch
    check(f"{lab}: right click is bound for text boxes and entries", bool(root.bind_class("Text", "<Button-3>")) and bool(root.bind_class("TEntry", "<Button-3>")))
    box = app.info_box
    words, shown = {}, []
    real_popup = tk.Menu.tk_popup             # on Windows tk_popup waits until the menu is closed by hand: record it instead
    tk.Menu.tk_popup = lambda self, *a, **k: shown.append(self)
    for lang in ("en", "tr"):
        if app.lang != lang:
            app.set_language(lang)
            root.update()
            box = app.info_box
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("1.0", "laboratory 123")
        box.tag_add("sel", "1.0", "1.10")
        root.update()
        box.event_generate("<Button-3>", x=5, y=5, rootx=box.winfo_rootx() + 5, rooty=box.winfo_rooty() + 5)
        root.update()
        menu = getattr(box, "_copy_menu", None)
        labels = []
        if menu is not None:
            for i in range((menu.index("end") or 0) + 1):
                if menu.type(i) == "command":
                    labels.append(menu.entrycget(i, "label"))
            menu.unpost()
        words[lang] = labels
    tk.Menu.tk_popup = real_popup
    check(f"{lab}: the menu is shown once per right click", len(shown) == 2, len(shown))
    check(f"{lab}: right click opens the copy menu in English", "Copy" in words["en"] and "Select all" in words["en"], words["en"])
    check(f"{lab}: and in Turkish after the language switch", "Kopyala" in words["tr"] and "Tümünü seç" in words["tr"], words["tr"])
    check(f"{lab}: the choice is kept in the settings file", read_settings().get("language") == "tr")

    app.close()
    try:
        root.destroy()
    except Exception:
        pass
    check(f"{lab}: still no Workbench module after using the window", not loaded_forbidden(), loaded_forbidden())
    check(f"{lab}: no error in the window", not errors, errors)
    return 0 if all(results) else 1


if len(sys.argv) > 2 and sys.argv[1] == "--child":
    sys.exit(child(sys.argv[2]))

# ------------------------------------------------------------------------------------------------ source
bad = []
for f in lab_files():
    tree = ast.parse(f.read_text(encoding="utf-8"), str(f))
    for node in ast.walk(tree):
        names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) and not node.level else []
        bad += [f"{f.relative_to(ROOT)}:{node.lineno} {n}" for n in names if n.split(".")[0] in FORBIDDEN]
check("source: the laboratories import nothing from core, ui, services, gui, active_learning or plugins", not bad, bad)

# ------------------------------------------------------------------------------------------------ copies match the originals
from lab_common import clipboard as lab_clip  # noqa: E402
from lab_common import theme as lab_theme  # noqa: E402
from ui import theme as wb_theme  # noqa: E402

check("theme: the same light and dark palettes as the Workbench", lab_theme.LIGHT == wb_theme.LIGHT and lab_theme.DARK == wb_theme.DARK)
check("theme: the same font", lab_theme.FONT == wb_theme.FONT)
from services.i18n.strings import STRINGS  # noqa: E402

_cp = {k: (STRINGS[k]["tr"], STRINGS[k]["en"]) if isinstance(STRINGS[k], dict) else tuple(STRINGS[k]) for k in lab_clip.WORDS if k in STRINGS}
check("copy menu: the same eight words in Turkish and English as the Workbench", len(lab_clip.WORDS) == 8 and _cp == lab_clip.WORDS, {k: (_cp.get(k), v) for k, v in lab_clip.WORDS.items() if _cp.get(k) != v})
check("tcl names of the helpers differ from the Workbench's", lab_clip.FLAG != "::mlip_clipboard")

# ------------------------------------------------------------------------------------------------ the launchers
for name in LAUNCHERS:
    out = subprocess.run([sys.executable, str(ROOT / name), "--version"], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    from lab_common.version import __version__ as lab_version  # noqa: E402
    check(f"{name} --version gives the laboratories' own version", out.returncode == 0 and out.stdout.strip().splitlines()[-1:] == [lab_version], (out.returncode, out.stdout, out.stderr[-300:]))

# ------------------------------------------------------------------------------------------------ each laboratory alone
settings_dir = tempfile.mkdtemp()
Path(settings_dir, "settings.json").write_text(json.dumps({"language": "en", "theme": "dark"}), encoding="utf-8")
env = dict(os.environ, MLIP_STUDIO_SETTINGS_DIR=settings_dir, PYTHONIOENCODING="utf-8")
env.pop("MLIP_STUDIO_LANG", None)
for lab in ("particle", "optics"):
    Path(settings_dir, "settings.json").write_text(json.dumps({"language": "en", "theme": "dark"}), encoding="utf-8")
    p = subprocess.run([sys.executable, __file__, "--child", lab], cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    lines = [ln for ln in p.stdout.splitlines() if ln.startswith(("PASS ", "FAIL ", "SKIP "))]
    for ln in lines:
        print(ln)
        if ln.startswith(("PASS ", "FAIL ")):
            results.append(ln.startswith("PASS "))
    check(f"{lab}: child process ended cleanly", p.returncode == 0 and lines, (p.returncode, p.stderr[-800:]))

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
