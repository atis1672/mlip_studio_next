"""Every window can fill the whole screen (stage 51): F11, and on Windows the □ button of the title bar.

Child windows are "transient" (they stay above the Workbench); Windows gives such windows no maximize button, so it is added here."""
from __future__ import annotations

import sys

WS_MAXIMIZEBOX, WS_THICKFRAME = 0x00010000, 0x00040000
GWL_STYLE = -16


def _resizable(win) -> bool:
    return any(int(v) for v in win.resizable())


def add_button(win) -> bool:
    """The maximize button on the title bar (Windows only; never raises)."""
    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes
        if win.overrideredirect() or not _resizable(win):
            return False
        u = ctypes.windll.user32
        get, put = getattr(u, "GetWindowLongPtrW", u.GetWindowLongW), getattr(u, "SetWindowLongPtrW", u.SetWindowLongW)
        get.restype = put.restype = ctypes.c_ssize_t
        get.argtypes = [ctypes.c_void_p, ctypes.c_int]
        put.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
        u.GetParent.restype = ctypes.c_void_p
        hwnd = u.GetParent(ctypes.c_void_p(win.winfo_id())) or win.winfo_id()
        style = get(hwnd, GWL_STYLE)
        want = style | WS_MAXIMIZEBOX | WS_THICKFRAME
        if want != style:
            put(hwnd, GWL_STYLE, want)
            u.SetWindowPos(ctypes.c_void_p(hwnd), None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0020 | 0x0010)
        return bool(get(hwnd, GWL_STYLE) & WS_MAXIMIZEBOX)
    except Exception:
        return False


def is_full(win) -> bool:
    try:
        if sys.platform.startswith("win"):
            return win.state() == "zoomed"
        if str(win.tk.call("tk", "windowingsystem")) == "aqua":
            return bool(int(win.attributes("-fullscreen")))
    except Exception:
        return False
    return getattr(win, "_before_full", None) is not None


def toggle(win) -> bool:
    """Whole screen, or back to the size before. True when the window now fills the screen."""
    if win.overrideredirect() or not _resizable(win):
        return False
    if sys.platform.startswith("win"):
        full = win.state() != "zoomed"
        win.state("zoomed" if full else "normal")
    elif str(win.tk.call("tk", "windowingsystem")) == "aqua":
        full = not int(win.attributes("-fullscreen"))
        win.attributes("-fullscreen", full)
    else:                                                              # X11: also without a window manager
        old = getattr(win, "_before_full", None)
        full = old is None
        if full:
            win.update_idletasks()
            win._before_full = f"{win.winfo_width()}x{win.winfo_height()}+{win.winfo_x()}+{win.winfo_y()}"
            win.geometry(f"{win.winfo_screenwidth()}x{win.winfo_screenheight()}+0+0")
        else:
            win._before_full = None
            win.geometry(old)
    win.lift()
    return full


def _key(e):
    try:
        w = e.widget.winfo_toplevel()
    except AttributeError:                                             # a menu or a popdown list
        return None
    toggle(w)
    return "break"


def install(root) -> None:
    root.bind_all("<F11>", _key)
