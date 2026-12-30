"""One text size for every window: smaller, normal, larger, largest (Window > Text Size, Ctrl++ / Ctrl+- / Ctrl+0).

Every text of the windows is written in a *named* Tk font made here: ``font=fnt("Segoe UI", 9, "bold")`` in place of the
bare tuple. A named font can be changed while it is in use, so one call makes the text of every open window larger, in
labels, buttons, tables, trees, menus and drawn texts, without building a window again.

The steps are points added to the size a text was designed with: -1, 0, +1 and +2 (9 pt becomes 11 pt at most). The range
is kept short on purpose: at the largest step every window must still fit a 1536x864 laptop screen. The atom labels in
the 3D view and the chemical symbols of the sketcher are part of a picture and grow with its zoom instead.

The choice is kept in ``~/.mlip_studio/settings.json`` (key ``text_size``), next to the theme and the language, so the
start screen, the Workbench and the Active Learning window open with the same one.
"""
from __future__ import annotations

import json
import weakref

STEPS = (-1, 0, 1, 2)
_FONTS: dict[str, tuple[str, int, tuple[str, ...]]] = {}      # name -> (family, designed size, styles)
_BASE = ("TkDefaultFont", "TkTextFont", "TkHeadingFont", "TkMenuFont", "TkFixedFont", "TkCaptionFont", "TkSmallCaptionFont",
         "TkIconFont", "TkTooltipFont")
_ROW = 26                                                     # height of a row in lists and trees at the normal size
_step: int | None = None


def _settings():
    from services.i18n import i18n
    return i18n


def step() -> int:
    """The chosen step, read once from the settings."""
    global _step
    if _step is None:
        try:
            v = int(_settings()._read_settings().get("text_size", 0))
        except Exception:
            v = 0
        _step = v if v in STEPS else 0
    return _step


def _store(value: int) -> None:
    try:
        i18n = _settings()
        data = i18n._read_settings()
        data["text_size"] = value
        p = i18n.settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass                                                  # a failed save must not break a window


def _size(designed: int) -> int:
    """Points (positive) get the step added; pixels (negative, as Tk's own fonts on Linux) grow in the same proportion."""
    if designed >= 0:
        return max(6, designed + step())
    return -max(8, round(-designed * (9 + step()) / 9))


def _make(root, name: str) -> None:
    family, size, styles = _FONTS[name]
    if family == "TkDefaultFont":                             # a named font is not a family: take the family it uses
        family = str(root.tk.call("font", "actual", "TkDefaultFont", "-family"))
    opts = ("-family", family, "-size", _size(size), "-weight", "bold" if "bold" in styles else "normal",
            "-slant", "italic" if "italic" in styles else "roman", "-underline", int("underline" in styles))
    known = root.tk.splitlist(root.tk.call("font", "names"))
    root.tk.call("font", "configure" if name in known else "create", name, *opts)


def fnt(family: str, size: int, *styles: str) -> str:
    """The named font for ``(family, size, *styles)``: use it wherever a font tuple would stand."""
    import tkinter as tk

    styles = tuple(sorted(s for part in styles for s in str(part).split() if s in ("bold", "italic", "underline")))
    name = "mlip_" + "_".join([str(family).replace(" ", ""), str(int(size)), *styles])
    new = name not in _FONTS
    _FONTS[name] = (family, int(size), styles)
    root = getattr(tk, "_default_root", None)
    if root is not None:
        try:
            if new or name not in getattr(root, "_mlip_fonts", ()):
                _make(root, name)
                root._mlip_fonts = {*getattr(root, "_mlip_fonts", ()), name}
        except (tk.TclError, RuntimeError):
            pass
    return name


def install(root) -> None:
    """The fonts of one Tk program: called with the shared styles (ui/theme.py), safe to call again."""
    import tkinter as tk

    root = root._root()
    try:
        if not hasattr(root, "_mlip_tk_sizes"):
            root._mlip_tk_sizes = {}
            for name in _BASE:
                try:
                    root._mlip_tk_sizes[name] = int(root.tk.call("font", "configure", name, "-size"))
                except tk.TclError:
                    pass
        _apply(root)
    except tk.TclError:
        pass


def set_base(root, name: str, family: str, size: int) -> None:
    """Family and designed size of one of Tk's own named fonts (the step is added here)."""
    root = root._root()
    if not hasattr(root, "_mlip_tk_sizes"):
        install(root)
    root._mlip_tk_sizes[name] = size
    root.tk.call("font", "configure", name, "-family", family, "-size", _size(size))


def _apply(root) -> None:
    for name, size in root._mlip_tk_sizes.items():
        root.tk.call("font", "configure", name, "-size", _size(size))
    for name in list(_FONTS):
        _make(root, name)
    root._mlip_fonts = set(_FONTS)


def row_height() -> int:
    """Height of a row in lists and trees: grows with the text."""
    return _ROW + {-1: -2, 0: 0, 1: 2, 2: 5}[step()]


def px(designed: int) -> int:
    """A width or height in pixels that must hold a text: grows with it (never smaller than designed)."""
    return round(designed * max(0, step()) / 9) + designed


_TABLES = weakref.WeakKeyDictionary()                         # table -> widths of its columns as designed


def fit_table(tree):
    """A table whose columns were given widths in pixels: they grow with the text while there is room (or a scroll bar)."""
    cols = ["#0", *tree["columns"]]
    first = tree not in _TABLES
    _TABLES[tree] = {c: int(tree.column(c, "width")) for c in cols}
    _widen(tree)
    if first:                                                  # once more when it is on the screen and its room is known
        tree.bind("<Map>", lambda _e: tree.after_idle(lambda: tree.winfo_exists() and _widen(tree)), add="+")
    return tree


def _widen(tree) -> None:
    grow = max(0, step()) / 9
    base = _TABLES[tree]
    shown = [c for c in base if c != "#0" or "tree" in str(tree.cget("show"))]
    if tree.winfo_ismapped() and not tree.cget("xscrollcommand"):       # no wider than the table itself
        total, room = sum(base[c] for c in shown), tree.winfo_width()
        grow = min(grow, max(0.0, room / total - 1)) if total else 0
    width = {c: round(base[c] * (1 + grow)) for c in shown}
    if "headings" in str(tree.cget("show")):                             # a title is not cut while another column has room to spare
        import tkinter.font as tkfont
        from tkinter import ttk
        name = ttk.Style(tree).lookup((tree.cget("style") or "Treeview") + ".Heading", "font") or "TkHeadingFont"
        font = tkfont.Font(root=tree, font=name)
        need = {c: font.measure(str(tree.heading(c, "text"))) + 12 for c in shown}
        for c in shown:
            for giver in sorted(shown, key=lambda g: need[g] - width[g]):
                lack, spare = need[c] - width[c], width[giver] - need[giver]
                if lack <= 0 or spare <= 0:
                    break
                give = min(lack, spare)
                width[c] += give
                width[giver] -= give
    for c, w in width.items():
        tree.column(c, width=w)


def set_step(root, value: int) -> int:
    """Choose a step for every open window and remember it. Returns the step in use."""
    global _step
    from tkinter import ttk

    value = min(STEPS[-1], max(STEPS[0], int(value)))
    if value == step():
        return value
    _step = value
    _store(value)
    root = root._root()
    install(root)
    st = ttk.Style(root)
    for name in ("Treeview", "Kit.Treeview"):
        st.configure(name, rowheight=row_height())
    for tree in list(_TABLES):
        try:
            if tree.winfo_exists() and tree._root() is root:
                _widen(tree)
        except Exception:                                     # a table of a closed window
            pass
    root.event_generate("<<TextSize>>")
    return value


def change(root, what: str) -> int:
    """``what``: "larger", "smaller" or "normal"."""
    return set_step(root, {"larger": step() + 1, "smaller": step() - 1}.get(what, 0))


KEYS = {"larger": ("<Control-plus>", "<Control-equal>", "<Control-KP_Add>"),
        "smaller": ("<Control-minus>", "<Control-KP_Subtract>"),
        "normal": ("<Control-Key-0>", "<Control-KP_0>")}


def install_keys(root) -> None:
    """Ctrl++ / Ctrl+- / Ctrl+0 in every window of the program."""
    def on(what):
        def run(_event):
            change(root, what)
            return "break"
        return run
    for what, seqs in KEYS.items():
        for seq in seqs:
            root.bind_all(seq, on(what), add="+")
