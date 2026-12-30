"""Finds widgets that a window cuts off: squeezed out of the layout, partly outside their parent, or shrunk below the
size their text needs. Widgets inside a scrolling panel count as reachable (the panel scrolls to them).

Used by tests/test_ui_redesign.py to walk every window at a small size; no output on its own."""
from __future__ import annotations

import tkinter as tk

LEAVES = {"TButton", "Button", "TLabel", "Label", "TEntry", "Entry", "TCheckbutton", "Checkbutton", "TRadiobutton",
          "Radiobutton", "TCombobox", "TSpinbox", "Spinbox", "Treeview", "Text", "Canvas", "TProgressbar", "TScale"}


def _rect(w):
    return w.winfo_rootx(), w.winfo_rooty(), w.winfo_width(), w.winfo_height()


def _scroll_ancestor(w) -> bool:
    """Inside a canvas window item that scrolls (ScrollFrame, ui_kit.Scroll): reachable by scrolling."""
    p = w.master
    while p is not None:
        if getattr(p, "_scrollframe_body", None) is not None or p.winfo_class() == "Canvas":
            return True
        p = p.master
    return False


def _ancestors_mapped(w) -> bool:
    p = w.master
    while p is not None and not isinstance(p, (tk.Tk,)):
        try:
            if not p.winfo_ismapped():
                return False
        except tk.TclError:
            return False
        if isinstance(p, tk.Toplevel):
            break
        p = p.master
    return True


def _name(w) -> str:
    try:
        t = w.cget("text")
    except (tk.TclError, AttributeError):
        t = ""
    return f"{w.winfo_class()} '{str(t)[:40]}'" if t else w.winfo_class()


def audit(win, min_visible: float = 0.8) -> list[str]:
    """Problems in ``win`` (a Toplevel or Tk) as short lines; [] when nothing is cut off."""
    win.update_idletasks()
    win.update()
    out: list[str] = []
    stack = list(win.winfo_children())
    while stack:
        w = stack.pop()
        try:
            cls = w.winfo_class()
        except tk.TclError:
            continue
        if isinstance(w, tk.Toplevel) or isinstance(w, tk.Menu):
            continue
        try:
            managed = bool(w.winfo_manager())
        except tk.TclError:
            continue
        if not managed:
            continue
        if cls not in ("Canvas", "Text", "Treeview"):
            stack.extend(w.winfo_children())
        if cls not in LEAVES or not _ancestors_mapped(w):
            continue
        if _scroll_ancestor(w):
            # reachable by scrolling up and down, but a panel does not scroll sideways: a button or text cut at the
            # right-hand edge stays cut
            if w.winfo_ismapped() and cls not in ("Canvas", "Text", "Treeview", "TProgressbar", "TScale"):
                x, _y, ww, _hh = _rect(w)
                vx0, vx1 = x, x + ww
                p = w.master
                while p is not None and not isinstance(p, (tk.Toplevel, tk.Tk)):
                    px, _py, pw, _ph = _rect(p)
                    vx0, vx1 = max(vx0, px), min(vx1, px + pw)
                    p = p.master
                if ww > 4 and vx1 - vx0 < ww - 2:
                    out.append(f"{_name(w)}: cut at the side ({max(0, vx1 - vx0)} of {ww} px wide visible)")
            continue
        if not w.winfo_ismapped():
            out.append(f"{_name(w)}: squeezed out (no room left)")
            continue
        x, y, ww, hh = _rect(w)
        if ww <= 1 or hh <= 1:
            continue
        vx0, vy0, vx1, vy1 = x, y, x + ww, y + hh
        p = w.master
        while p is not None:
            px, py, pw, ph = _rect(p)
            vx0, vy0, vx1, vy1 = max(vx0, px), max(vy0, py), min(vx1, px + pw), min(vy1, py + ph)
            if isinstance(p, (tk.Toplevel, tk.Tk)):
                break
            p = p.master
        vis_h, vis_w = max(0, vy1 - vy0), max(0, vx1 - vx0)
        if vis_h < min_visible * hh - 1 or vis_w < 0.5 * ww - 1:
            out.append(f"{_name(w)}: cut off ({vis_w}x{vis_h} of {ww}x{hh} visible)")
            continue
        if cls in ("TButton", "Button", "TCheckbutton", "TRadiobutton", "TEntry", "TCombobox") and \
                hh < 0.7 * w.winfo_reqheight() - 1:
            out.append(f"{_name(w)}: squashed ({hh} of {w.winfo_reqheight()} px high)")
    return sorted(set(out))


def _lum(widget, color: str) -> float:
    try:
        r, g, b = (c / 65535 for c in widget.winfo_rgb(color))
    except tk.TclError:
        return 0.0
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def light_patches(win, limit: float = 0.72) -> list[str]:
    """In the dark theme: plain Tk widgets (text boxes, lists, frames, labels, canvases) still drawn on a light
    background, i.e. bright patches the theme missed. Widgets marked with ``theme.keep`` (and their children) are
    skipped. [] when everything follows the theme."""
    win.update_idletasks()
    out: list[str] = []
    stack = list(win.winfo_children())
    while stack:
        w = stack.pop()
        if getattr(w, "_theme_keep", False) or isinstance(w, (tk.Toplevel, tk.Menu)):
            continue
        try:
            if not w.winfo_ismapped():
                continue
            stack.extend(w.winfo_children())
            if not isinstance(w, (tk.Text, tk.Listbox, tk.Frame, tk.Label, tk.Canvas, tk.LabelFrame)):
                continue
            bg = str(w.cget("bg"))
        except (tk.TclError, AttributeError):
            continue
        if w.winfo_width() > 4 and w.winfo_height() > 4 and _lum(w, bg) > limit:
            out.append(f"{_name(w)}: light background {bg} in the dark theme")
    return sorted(set(out))


def dark_texts(win, limit: float = 0.30) -> list[str]:
    """In the dark theme: labels and buttons whose own text colour is dark (dark text on a dark background)."""
    win.update_idletasks()
    out: list[str] = []
    stack = list(win.winfo_children())
    while stack:
        w = stack.pop()
        if getattr(w, "_theme_keep", False) or isinstance(w, (tk.Toplevel, tk.Menu)):
            continue
        try:
            if not w.winfo_ismapped():
                continue
            stack.extend(w.winfo_children())
            if w.winfo_class() not in ("TLabel", "Label", "TButton", "Button", "TCheckbutton", "Checkbutton"):
                continue
            fg = str(w.cget("foreground"))
            bg = str(w.cget("background")) if w.winfo_class() in ("Label", "Button", "Checkbutton") else ""
        except (tk.TclError, AttributeError):
            continue
        if not fg or not str(w.cget("text")).strip():
            continue
        if _lum(w, fg) < limit and (not bg or _lum(w, bg) < 0.5):
            out.append(f"{_name(w)}: dark text {fg} in the dark theme")
    return sorted(set(out))


def dark_patches(win, limit: float = 0.25) -> list[str]:
    """In the light theme: plain Tk widgets drawn on a dark background (a dark-theme colour left behind)."""
    win.update_idletasks()
    out: list[str] = []
    stack = list(win.winfo_children())
    while stack:
        w = stack.pop()
        if getattr(w, "_theme_keep", False) or isinstance(w, (tk.Toplevel, tk.Menu)):
            continue
        try:
            if not w.winfo_ismapped():
                continue
            stack.extend(w.winfo_children())
            if not isinstance(w, (tk.Text, tk.Listbox, tk.Frame, tk.Label, tk.Canvas, tk.LabelFrame)):
                continue
            bg = str(w.cget("bg"))
        except (tk.TclError, AttributeError):
            continue
        if w.winfo_width() > 4 and w.winfo_height() > 4 and _lum(w, bg) < limit:
            out.append(f"{_name(w)}: dark background {bg} in the light theme")
    return sorted(set(out))


def low_contrast(win, minimum: float = 0.35) -> list[str]:
    """Text boxes, lists, entries and plain labels whose text colour is too close to their background (either theme)."""
    win.update_idletasks()
    out: list[str] = []
    stack = list(win.winfo_children())
    while stack:
        w = stack.pop()
        if getattr(w, "_theme_keep", False) or isinstance(w, (tk.Toplevel, tk.Menu)):
            continue
        try:
            if not w.winfo_ismapped():
                continue
            stack.extend(w.winfo_children())
            if not isinstance(w, (tk.Text, tk.Listbox, tk.Entry, tk.Label)):
                continue
            if isinstance(w, tk.Label) and not str(w.cget("text")).strip():
                continue
            fg, bg = str(w.cget("fg")), str(w.cget("bg"))
        except (tk.TclError, AttributeError):
            continue
        if w.winfo_width() > 4 and w.winfo_height() > 4 and abs(_lum(w, fg) - _lum(w, bg)) < minimum:
            out.append(f"{_name(w)}: text {fg} on {bg} is hard to read")
    return sorted(set(out))


# ---- menus and icons (stage 75) ---------------------------------------------------------------------------------------
def menu_at(bar, *path):
    """The menu under the names of ``path`` (any of the names in a tuple), from the menu bar on; None when there is none."""
    m = bar
    for name in path:
        names = name if isinstance(name, tuple) else (name,)
        end = m.index("end")
        m = next((m.nametowidget(m.entrycget(i, "menu")) for i in range(0 if end is None else end + 1)
                  if m.type(i) == "cascade" and m.entrycget(i, "label") in names), None)
        if m is None:
            return None
    return m


def labels_of(menu) -> list[str]:
    end = menu.index("end")
    return [str(menu.entrycget(i, "label")) for i in range(0 if end is None else end + 1) if menu.type(i) != "separator"]


def icon_of(w) -> str:
    return (getattr(w, "_icon", None) or ("",))[0]
