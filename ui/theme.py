"""One look for every window: light / dark / system theme and the soft blue-green-amber palette.

The start screen, MLIP Workbench and MLIP Active Learning Studio read the same choice from
``~/.mlip_studio/settings.json`` (key ``theme``, next to ``language``), so a change in one window is what the
others open with. ``system`` follows the Windows "apps use light theme" switch; elsewhere it means light.

The palette functions need no display (tested in tests/test_workflow.py); ``apply_ttk`` and ``recolor_tree``
import tkinter only when called.
"""
from __future__ import annotations

import json
import sys
from ui.textsize import fnt, install as textsize_install, install_keys as textsize_keys, row_height

MODES = ("light", "dark", "system")

# Shared tokens. The Workbench used the light values as its design tokens before (bg, surface, ink, muted, line,
# accent, accent_dk, ok, err, sel, hover); they stay the same so nothing that was light changes colour.
# Card tints (teal, indigo, sky, amber) are the start screen cards and the soft panels of the sketches.
LIGHT = {
    "bg": "#F4F5F7", "surface": "#FFFFFF", "ink": "#1B2430", "muted": "#5A6575", "line": "#D9DEE5",
    "accent": "#2459D6", "accent_dk": "#1D4AB3", "ok": "#1E8E5A", "err": "#C0392B", "sel": "#E3EBFB",
    "hover": "#EEF1F5", "sash": "#DCE1E8", "shadow": "#DCE1E8", "warn": "#B7791F", "hint": "#EEF3FD", "hint_ink": "#1F4CB6", "field": "#FFFFFF",
    "teal_bg": "#E7F5F1", "teal_line": "#A7D8CB", "teal_ink": "#2A8C7A",
    "indigo_bg": "#ECEEF8", "indigo_line": "#B9C0E3", "indigo_ink": "#4A55A2",
    "sky_bg": "#E8F2FB", "sky_line": "#ADCDEB", "sky_ink": "#2F7CC0",
    "amber_bg": "#FDF3E1", "amber_line": "#EBCB8F", "amber_ink": "#B7791F",
    "badge_bg": "#E3EBFB", "badge_ink": "#1D4AB3", "run_bg": "#1E8E5A", "run_dk": "#176F46",
    "stop_bg": "#C0392B", "stop_dk": "#9E2E22", "tip_bg": "#FFFBE6", "tip_ink": "#1B2430", "tip_line": "#B9AE7C",
}
DARK = {
    "bg": "#1E222A", "surface": "#262B35", "ink": "#E6EDF3", "muted": "#9AA4B2", "line": "#3A4150",
    "accent": "#4C7DF0", "accent_dk": "#3B6AD8", "ok": "#3FB97A", "err": "#E06C5F", "sel": "#2B4C7E",
    "hover": "#303746", "sash": "#3A414E", "shadow": "#15181E", "warn": "#E8B45A", "hint": "#24304A", "hint_ink": "#A9C1FA", "field": "#2C323D",
    "teal_bg": "#1F3833", "teal_line": "#2F6B5E", "teal_ink": "#5CC8B2",
    "indigo_bg": "#272B45", "indigo_line": "#4A5290", "indigo_ink": "#9AA3E8",
    "sky_bg": "#1F3247", "sky_line": "#2F5A85", "sky_ink": "#6FB0EA",
    "amber_bg": "#3A2F1C", "amber_line": "#7A5E2A", "amber_ink": "#E8B45A",
    "badge_bg": "#2B4C7E", "badge_ink": "#DCE7FF", "run_bg": "#2E9E66", "run_dk": "#257F52",
    "stop_bg": "#C94A3C", "stop_dk": "#A83C30", "tip_bg": "#3A4252", "tip_ink": "#F2F5F9", "tip_line": "#6B778C",
}

FONT = "Segoe UI" if sys.platform.startswith("win") else "DejaVu Sans"


def _settings():
    from services.i18n import i18n
    return i18n


def get_mode() -> str:
    """The stored choice: 'light' (default), 'dark' or 'system'."""
    try:
        val = str(_settings()._read_settings().get("theme", "light")).lower()
    except Exception:
        return "light"
    return val if val in MODES else "light"


def set_mode(mode: str) -> str:
    """Store the choice for all windows. Never raises (a failed save must not break a window)."""
    mode = str(mode or "").lower()
    if mode not in MODES:
        return get_mode()
    try:
        i18n = _settings()
        data = i18n._read_settings()
        data["theme"] = mode
        p = i18n.settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return mode


def _windows_light() -> bool | None:
    try:
        import winreg  # noqa: PLC0415
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            val, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
            return int(val) == 1
    except Exception:
        return None


def effective(mode: str | None = None) -> str:
    """'light' or 'dark' for a choice ('system' asks Windows; light where that cannot be read)."""
    mode = (mode or get_mode()).lower()
    if mode == "system":
        light = _windows_light()
        return "dark" if light is False else "light"
    return "dark" if mode == "dark" else "light"


def palette(mode: str | None = None) -> dict:
    return dict(DARK if effective(mode) == "dark" else LIGHT)


def mode_from_label(text: str) -> str:
    """Theme names as shown in the windows (both languages, old Workbench labels too) -> mode."""
    c = str(text or "").strip().lower()
    if "dark" in c or "koyu" in c:
        return "dark"
    if "light" in c or "açık" in c or "acik" in c:
        return "light"
    return "system"


# ---------------------------------------------------------------------------------------------------- Tk helpers
def apply_ttk(root, pal: dict | None = None) -> None:
    """The ttk styles every window shares (clam base, palette colours). Safe to call again after a change."""
    import tkinter as tk
    from tkinter import ttk

    textsize_install(root)                      # the named fonts first: the styles below use them
    install_auto_follow(root)

    p = pal or palette()
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass
    try:
        root.configure(bg=p["bg"])
    except tk.TclError:
        pass
    st.configure(".", font=fnt(FONT, 9), background=p["bg"], foreground=p["ink"], fieldbackground=p["field"])
    for name in ("TFrame", "TPanedwindow"):
        st.configure(name, background=p["bg"])
    st.configure("TLabel", background=p["bg"], foreground=p["ink"])
    st.configure("Muted.TLabel", background=p["bg"], foreground=p["muted"])
    st.configure("Title.TLabel", background=p["bg"], foreground=p["accent"], font=fnt(FONT, 10, "bold"))
    for name in ("TMenubutton", "Tool.TMenubutton"):                # the frame and the arrow of a menu button in the theme's colours
        st.configure(name, background=p["surface"], foreground=p["ink"], arrowcolor=p["ink"], bordercolor=p["line"],
                     lightcolor=p["surface"], darkcolor=p["surface"])
    st.configure("TCheckbutton", background=p["bg"], foreground=p["ink"])
    st.map("TCheckbutton", background=[("active", p["bg"])])
    st.configure("TRadiobutton", background=p["bg"], foreground=p["ink"])
    st.map("TRadiobutton", background=[("active", p["bg"])])
    st.configure("TLabelframe", background=p["bg"], bordercolor=p["line"])
    st.configure("TLabelframe.Label", background=p["bg"], foreground=p["muted"], font=fnt(FONT, 9, "bold"))
    st.configure("TNotebook", background=p["bg"], bordercolor=p["line"])
    st.configure("TNotebook.Tab", padding=(12, 6), font=fnt(FONT, 9), background=p["bg"], foreground=p["muted"])
    st.map("TNotebook.Tab", background=[("selected", p["surface"])], foreground=[("selected", p["ink"])])
    st.configure("TButton", padding=(10, 5), background=p["surface"], foreground=p["ink"], bordercolor=p["line"], relief="flat")
    st.map("TButton", background=[("active", p["hover"]), ("disabled", p["bg"])], foreground=[("disabled", p["muted"])],
                  relief=[("disabled", "solid")], bordercolor=[("disabled", p["line"])])   # disabled: framed, not a bare label
    st.configure("Accent.TButton", padding=(12, 5), background=p["accent"], foreground="#FFFFFF", bordercolor=p["accent"],
                 font=fnt(FONT, 9, "bold"))
    st.map("Accent.TButton", background=[("active", p["accent_dk"]), ("disabled", p["bg"])], foreground=[("disabled", p["muted"])])
    st.configure("Run.TButton", padding=(12, 5), background=p["run_bg"], foreground="#FFFFFF", bordercolor=p["run_bg"],
                 font=fnt(FONT, 9, "bold"))
    st.map("Run.TButton", background=[("disabled", p["bg"]), ("active", p["run_dk"])], foreground=[("disabled", p["muted"])],
           relief=[("disabled", "solid")], bordercolor=[("disabled", p["line"])])
    st.configure("Treeview", font=fnt(FONT, 9), rowheight=row_height(), background=p["surface"], foreground=p["ink"],
                 fieldbackground=p["surface"], bordercolor=p["line"], lightcolor=p["line"], darkcolor=p["line"])
    st.map("Treeview", background=[("selected", p["sel"])], foreground=[("selected", p["ink"])])
    st.configure("Treeview.Heading", background=p["bg"], foreground=p["ink"], font=fnt(FONT, 9, "bold"),
                 bordercolor=p["line"], lightcolor=p["bg"], darkcolor=p["line"])      # no light frame around headings
    st.configure("Horizontal.TProgressbar", troughcolor=p["line"], background=p["accent"], bordercolor=p["line"],
                 lightcolor=p["accent"], darkcolor=p["accent"])
    st.configure("TScrollbar", background=p["line"], troughcolor=p["bg"], bordercolor=p["line"], arrowcolor=p["muted"],
                 lightcolor=p["line"], darkcolor=p["line"])
    # clam paints a scrollbar with nothing to scroll ("disabled") in its own light grey: keep the theme's colours
    st.map("TScrollbar", background=[("disabled", p["bg"]), ("active", p["hover"] if effective() == "dark" else p["shadow"])],
           lightcolor=[("disabled", p["bg"])], darkcolor=[("disabled", p["bg"])], arrowcolor=[("disabled", p["line"])])
    # check boxes and radio buttons: the box itself follows the theme too (clam draws it white)
    st.configure("TCheckbutton", indicatorbackground=p["field"], indicatorforeground=p["ink"])
    st.configure("TRadiobutton", indicatorbackground=p["field"], indicatorforeground=p["ink"])
    st.map("TCheckbutton", indicatorbackground=[("disabled", p["bg"]), ("pressed", p["hover"])])
    st.map("TRadiobutton", indicatorbackground=[("disabled", p["bg"]), ("pressed", p["hover"])])
    st.configure("TCombobox", fieldbackground=p["field"], background=p["surface"], foreground=p["ink"], arrowcolor=p["muted"],
                 bordercolor=p["line"])
    st.map("TCombobox", fieldbackground=[("readonly", p["field"])], foreground=[("readonly", p["ink"])],
           selectbackground=[("readonly", p["field"])], selectforeground=[("readonly", p["ink"])])
    st.configure("TEntry", fieldbackground=p["field"], foreground=p["ink"], bordercolor=p["line"], insertcolor=p["ink"])
    st.map("TEntry", fieldbackground=[("readonly", p["bg"])], foreground=[("readonly", p["ink"])])
    st.configure("TSpinbox", fieldbackground=p["field"], foreground=p["ink"], bordercolor=p["line"], arrowcolor=p["muted"])
    for name in ("TEntry", "TCombobox", "TSpinbox"):      # clam's inner bevel is white: use the theme's line colour
        st.configure(name, lightcolor=p["line"], darkcolor=p["line"])
    from ui import skin
    skin.apply(root, p)                         # rounded buttons, boxes, tabs, tick boxes and scrollbars
    for k, v in (("background", "surface"), ("foreground", "ink"), ("activeBackground", "sel"), ("activeForeground", "ink"), ("selectColor", "ink"),
                 ("borderWidth", None), ("activeBorderWidth", None), ("relief", None)):      # menus of Tk's own drawing (Windows draws its bar itself)
        root.option_add(f"*Menu.{k}", p[v] if v else ("flat" if k == "relief" else 0), "startupFile")
    combobox_lists(root, p)


def combobox_lists(root, p: dict | None = None) -> None:
    """The drop-down list of a combobox is a plain Tk listbox that Tk builds on the first click: the option database
    gives new ones the theme's colours, and the lists already built are recoloured here (white lists in the dark theme
    otherwise)."""
    import tkinter as tk

    p = p or palette()
    opts = {"background": p["surface"], "foreground": p["ink"], "selectBackground": p["sel"], "selectForeground": p["ink"]}
    for k, v in opts.items():
        try:
            root.option_add(f"*TCombobox*Listbox.{k}", v, "interactive")
        except tk.TclError:
            pass

    def walk(path: str) -> None:
        try:
            kids = root.tk.splitlist(root.tk.call("winfo", "children", path))
        except tk.TclError:
            return
        for ch in kids:
            ch = str(ch)
            if ch.endswith(".popdown.f.l"):
                try:
                    root.tk.call(ch, "configure", "-background", p["surface"], "-foreground", p["ink"],
                                 "-selectbackground", p["sel"], "-selectforeground", p["ink"])
                except tk.TclError:
                    pass
            walk(ch)

    walk(".")


def keep(widget):
    """Mark a widget whose own colours (a coloured badge, the 3D canvas) must survive ``recolor_tree``."""
    try:
        widget._theme_keep = True
    except Exception:
        pass
    return widget


_BG_KEYS = ("bg", "surface", "line", "sel", "hover", "hint", "field", "shadow", "badge_bg",
            "teal_bg", "teal_line", "indigo_bg", "indigo_line", "sky_bg", "sky_line", "amber_bg", "amber_line")
_FG_KEYS = ("ink", "muted", "teal_ink", "indigo_ink", "sky_ink", "amber_ink", "badge_ink", "hint_ink")
# Tk / Windows default colours and plain whites and blacks of the older windows, read as light-theme colours.
_LEGACY_BG = {"#ffffff": "surface", "white": "surface", "#f4f6f9": "bg", "#f0f0f0": "bg", "#d9d9d9": "bg",
              "systembuttonface": "bg", "systemwindow": "surface", "#fafbfc": "surface", "#f4f4f4": "surface",
              "#eeeeee": "hover", "#f1f2f4": "hover"}
_LEGACY_FG = {"#000000": "ink", "black": "ink", "systembuttontext": "ink", "systemwindowtext": "ink", "#1f2328": "ink",
              "#555": "muted", "#555555": "muted"}


def _status_maps(old: dict, new: dict) -> tuple[dict, dict]:
    """The badge colours (available, caution, no ...) of ui_kit for a change between light and dark."""
    was, now = old.get("bg") == DARK["bg"], new.get("bg") == DARK["bg"]
    if was == now:
        return {}, {}
    from ui.workbench.ui_kit import _DARK_STATUS, _LIGHT_STATUS
    a, b = (_DARK_STATUS, _LIGHT_STATUS) if was else (_LIGHT_STATUS, _DARK_STATUS)
    return ({a[k].lower(): b[k] for k in a if k.endswith("_bg")}, {a[k].lower(): b[k] for k in a if k.endswith("_fg")})


def _swap_maps(old: dict, new: dict) -> tuple[dict, dict]:
    bg, fg = _status_maps(old, new)
    for k in _BG_KEYS:
        if k in old and k in new:
            bg.setdefault(old[k].lower(), new[k])
    for k in _FG_KEYS:
        if k in old and k in new:
            fg.setdefault(old[k].lower(), new[k])
    if old is LIGHT or old == LIGHT:
        for c, k in _LEGACY_BG.items():
            bg.setdefault(c, new[k])
        for c, k in _LEGACY_FG.items():
            fg.setdefault(c, new[k])
    return bg, fg


def recolor_tree(root, pal: dict | None = None, old: dict | None = None) -> None:
    """Re-colour plain Tk widgets (frames, labels, buttons, text boxes, canvases, menus) of ``root`` and its child
    windows.

    With ``old`` (the palette the widgets were built with) only colours of that palette are swapped, background
    colours for backgrounds and text colours for text, so badges, white text on a blue button and other states keep
    their meaning. Without it every plain widget gets the base colours (the old Workbench behaviour). Widgets marked
    with ``keep`` (and their children) are never touched."""
    import tkinter as tk

    from tkinter import ttk

    p = pal or palette()
    bg_map, fg_map = _swap_maps(old, p) if old else ({}, {})
    tag_fg = {**{old[k].lower(): p[k] for k in ("accent", "ok", "err", "warn") if k in old}, **fg_map} if old else {}
    stack = [root]
    seen = set()
    while stack:
        w = stack.pop()
        if id(w) in seen:
            continue
        seen.add(id(w))
        if getattr(w, "_theme_keep", False):
            continue
        try:
            stack.extend(w.winfo_children())
        except Exception:
            pass
        try:
            if isinstance(w, tk.Menu):
                w.configure(bg=p["surface"], fg=p["ink"], activebackground=p["sel"], activeforeground=p["ink"],
                            selectcolor=p["ink"])
                continue
            if old:
                for opts, mp in ((("bg", "highlightbackground", "activebackground", "selectbackground", "troughcolor"), bg_map),
                                 (("fg", "insertbackground", "activeforeground", "selectforeground"), fg_map)):
                    for opt in opts:
                        try:
                            cur = str(w.cget(opt)).lower()
                        except (tk.TclError, AttributeError):
                            continue
                        if cur in mp:
                            w.configure(**{opt: mp[cur]})
                if isinstance(w, tk.Text):                         # headings, links ... inside a text have colours of their own
                    for tag in w.tag_names():
                        for opt, mp in (("foreground", tag_fg), ("background", bg_map)):
                            cur = str(w.tag_cget(tag, opt)).lower()
                            if tag != "sel" and cur in mp:
                                w.tag_configure(tag, **{opt: mp[cur]})
                if isinstance(w, ttk.Treeview):                    # and so have the rows of a table (another licence, a failed step)
                    for tag in w.tk.splitlist(w.tk.call(w._w, "tag", "names")):
                        for opt, mp in (("foreground", tag_fg), ("background", bg_map)):
                            cur = str(w.tag_configure(tag, opt) or "").lower()
                            if cur in mp:
                                w.tag_configure(tag, **{opt: mp[cur]})
                continue
            if isinstance(w, (tk.Text, tk.Listbox)):
                w.configure(bg=p["surface"], fg=p["ink"], insertbackground=p["ink"])
            elif isinstance(w, (tk.Toplevel, tk.Tk, tk.Frame, tk.LabelFrame, tk.PanedWindow)):
                w.configure(bg=p["bg"])
            elif isinstance(w, tk.Label):
                w.configure(bg=p["bg"], fg=p["ink"])
            elif isinstance(w, tk.Button):
                w.configure(bg=p["surface"], fg=p["ink"])
        except Exception:
            pass


def follow(win) -> None:
    """Give a window built with Tk's light default colours (plain frames, white text boxes, black text) the dark
    palette when the dark theme is on. Colours that already belong to the dark palette, and widgets marked with
    ``keep``, stay as they are. Does nothing in the light theme."""
    try:
        if effective() != "dark" or not win.winfo_exists():
            return
    except Exception:
        return
    recolor_tree(win, palette(), old=LIGHT)


def set_titlebar_dark(win, dark: bool | None = None) -> bool:
    """Windows 10/11: a dark (or light again) title bar for ``win`` through DwmSetWindowAttribute
    (DWMWA_USE_IMMERSIVE_DARK_MODE = 20, 19 on older Windows 10 builds). Does nothing elsewhere; never raises.
    Returns True when Windows accepted the change."""
    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes

        if dark is None:
            dark = effective() == "dark"
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        val = ctypes.c_int(1 if dark else 0)
        ok = False
        for attr in (20, 19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val)) == 0:
                ok = True
                break
        if ok:   # repaint the frame now (SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_FRAMECHANGED | SWP_NOACTIVATE)
            ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0020 | 0x0010)
        return ok
    except Exception:
        return False


def update_titlebars(root) -> None:
    """Title bars of ``root`` and every open child window after a theme change (Windows only)."""
    if not sys.platform.startswith("win"):
        return
    stack = [root]
    while stack:
        w = stack.pop()
        try:
            if w.winfo_class() in ("Tk", "Toplevel"):
                set_titlebar_dark(w)
            stack.extend(w.winfo_children())
        except Exception:
            pass


def _roomy(w) -> None:
    """A window given its size in pixels grows to what its content asks for (a wide font, 125 % scaling), at most to the screen.
    ``_own_size``: a window whose content wraps and scrolls to any width. What it asks for is only known when its texts are wrapped, on a busy
    computer later than this look at it: it would open sometimes at its size and sometimes as wide as the screen."""
    try:
        if not w.winfo_exists() or w.overrideredirect() or getattr(w, "_enlarged", False) or getattr(w, "_own_size", False):
            return
        sw, sh = w.winfo_screenwidth() - 24, w.winfo_screenheight() - 72
        cur = (w.winfo_width(), w.winfo_height())
        wide = w.winfo_reqwidth()                     # a large window keeps its place (beside the explorer); a small one may move
        new = (max(cur[0], min(wide, sw if wide < 0.6 * sw else sw - w.winfo_x())), max(cur[1], min(w.winfo_reqheight(), sh)))
        if new != cur and cur[0] > 1 and str(w.state()) == "normal":
            x, y = (min(p, max(0, s - n)) for p, s, n in ((w.winfo_x(), sw, new[0]), (w.winfo_y(), sh, new[1])))
            w.geometry(f"{new[0]}x{new[1]}+{max(0, x)}+{max(0, y)}")
    except Exception:
        pass


def install_auto_follow(root) -> None:
    """Every child window (Help, Interpret, reports, ...) follows the theme when it first appears, and once more a
    moment later for content its builder adds after the window is shown. Safe to call more than once."""
    try:
        if int(root.tk.call("info", "exists", "::mlip_theme_follow")):     # once per Tk interpreter
            return
        root.tk.call("set", "::mlip_theme_follow", 1)
        from ui import clipboard, edit_actions, maximize, tips
        from ui.widgets import install_pointer_guard, install_timer_sweep, keep_values_from_wheel
        install_timer_sweep(root)               # no timers left over from closed windows
        keep_values_from_wheel(root)            # scrolling a page changes no setting under the pointer
        root._pointer_guard = install_pointer_guard(root)   # Windows: the resize pointer over dividers only
        maximize.install(root)                  # F11: whole screen
        clipboard.install(root)                 # copy, select all and the right-click menu in every window
        textsize_keys(root)                     # Ctrl++ / Ctrl+- / Ctrl+0: larger, smaller, normal text
        edit_actions.install(root)              # undo, redo, cut, copy, paste: keys and icons

        def _on_map(event):
            w = event.widget
            if getattr(w, "_theme_followed", False):
                return
            try:
                w._theme_followed = True
                set_titlebar_dark(w)            # dark title bar on Windows (no-op elsewhere and in light mode)
                if w.winfo_class() == "Tk":
                    return
                follow(w)
                w.after(150, lambda: follow(w))
                w.after(60, lambda: _roomy(w))
                w.after(200, lambda: w.winfo_exists() and maximize.add_button(w))
                w.after(250, lambda: w.winfo_exists() and tips.explain(w))     # what a button or a box is for
            except Exception:
                pass

        root.bind_class("Toplevel", "<Map>", _on_map, add="+")
        root.bind_class("Tk", "<Map>", _on_map, add="+")
    except Exception:
        pass


def apply(root, mode: str | None = None, old: dict | None = None) -> dict:
    """ttk styles + plain widgets of a window for ``mode`` (default: the stored choice). Returns the palette."""
    p = palette(mode)
    try:
        apply_ttk(root, p)
    except Exception:
        pass
    recolor_tree(root, p, old=old)
    return p
