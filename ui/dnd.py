"""Dropping files and folders from Windows Explorer (or a Linux / macOS file manager) onto a window (plan stage 28).

Tk has no drag and drop of its own; ``tkinterdnd2`` (MIT licence) ships the tkdnd 2.10 library for Windows, Linux and
macOS and loads it into the running Tk. It is installed with the interface (installer/requirements/gui.txt). Without
it nothing breaks: ``register`` returns False and the windows only lose the drop (the Help text says so).

``register(widget, on_drop)`` makes the widget (and, on Windows, every window inside it that has no target of its own)
take dropped files; ``on_drop`` gets a list of path strings. The callback is also kept on the widget as
``widget._mlip_on_drop`` so tests can drop paths without a mouse.
"""
from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import unquote, urlparse

_LOADED: dict[str, object] = {}      # Tk interpreter -> True / error text


def _load(widget) -> bool:
    key = str(widget.tk)
    if key in _LOADED:
        return _LOADED[key] is True
    try:
        import tkinter
        from tkinterdnd2 import TkinterDnD
        TkinterDnD._require(widget.winfo_toplevel())
        # tkinterdnd2 gives its drop methods to every widget but not to the program's own tk.Tk window (it expects
        # its own TkinterDnD.Tk); the main window here is a plain tk.Tk, so it gets the same methods
        for name, val in vars(TkinterDnD.DnDWrapper).items():
            if not name.startswith("__") and not hasattr(tkinter.Tk, name):
                setattr(tkinter.Tk, name, val)
        _LOADED[key] = True
    except Exception as exc:          # not installed, or no tkdnd build for this platform
        _LOADED[key] = f"{type(exc).__name__}: {exc}"
    return _LOADED[key] is True


def available(widget) -> bool:
    """True when files can be dropped onto windows of this Tk."""
    return _load(widget)


def why_not(widget) -> str:
    _load(widget)
    v = _LOADED.get(str(widget.tk))
    return "" if v is True else str(v or "")


def split_paths(widget, data) -> list[str]:
    """The paths in a drop: tkdnd gives a Tcl list ({C:/My Files/a.cif} b.cif); file managers on Linux may give
    file:// addresses. Empty entries are dropped; the order is kept."""
    if isinstance(data, (list, tuple)):
        items = [str(x) for x in data]
    else:
        try:
            items = list(widget.tk.splitlist(str(data or "")))
        except Exception:
            items = str(data or "").split()
    out = []
    for it in items:
        it = str(it).strip()
        if it.startswith("file://"):
            u = urlparse(it)
            it = unquote(u.path)
            if os.name == "nt" and len(it) > 2 and it[0] == "/" and it[2] == ":":
                it = it[1:]
        if it:
            out.append(str(Path(it)))
    return out


def register(widget, on_drop) -> bool:
    """Make ``widget`` take dropped files. ``on_drop(paths)`` is called with the paths; returns True when the drop
    target is in place."""
    widget._mlip_on_drop = on_drop
    if not _load(widget):
        return False
    try:
        from tkinterdnd2 import DND_FILES, TkinterDnD

        def _drop(event):
            on_drop(split_paths(widget, event.data))      # an error goes to the window's error box as usual
            return getattr(event, "action", "copy")

        widget.drop_target_register(DND_FILES)
        widget.dnd_bind("<<Drop>>", _drop)
        return True
    except Exception as exc:
        _LOADED[str(widget.tk) + ":" + str(widget)] = str(exc)
        return False


def drop(widget, paths) -> None:
    """Act as if ``paths`` had been dropped on ``widget`` (tests, and the shortcut window's demo)."""
    cb = getattr(widget, "_mlip_on_drop", None)
    if cb is not None:
        cb([str(p) for p in paths])
