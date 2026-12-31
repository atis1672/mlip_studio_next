"""Window icon shared by all MLIP Active Learning Studio windows (Workbench, Active Learning, Vertical Studio)."""
from __future__ import annotations

import sys
from pathlib import Path


def icon_path() -> Path:
    """assets/app_icon.png in the source tree or, in the installed build, next to the program."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "assets" / "app_icon.png"


def ico_path() -> Path:
    """packaging/icon.ico of the source tree. The installed build has no such file: its .exe carries the icon."""
    return Path(__file__).resolve().parent.parent / "packaging" / "icon.ico"


APP_ID = "MLIP.ActiveLearningStudio"


def set_taskbar_identity() -> bool:
    """Windows groups taskbar buttons by program and shows that program's icon. Started from the source tree the program is
    pythonw.exe, so the button showed the Python icon. An own identity makes Windows take the icon of the window instead.
    To be called before the first window opens. The installed build has its own .exe and needs none."""
    if not sys.platform.startswith("win") or getattr(sys, "frozen", False):
        return False
    try:
        import ctypes

        fn = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
        fn.argtypes, fn.restype = [ctypes.c_wchar_p], ctypes.c_long
        return fn(APP_ID) == 0
    except Exception:
        return False


def apply_app_icon(root) -> None:
    """Give a Tk window the program icon. A missing file or an old Tk is not an error."""
    try:
        import tkinter as tk

        p = icon_path()
        if p.exists():
            img = tk.PhotoImage(file=str(p))
            root.iconphoto(True, img)
            root._app_icon_ref = img  # Tk drops the image if nothing keeps a reference
        ico = ico_path()
        if sys.platform.startswith("win") and ico.exists():
            root.iconbitmap(default=str(ico))  # sharp small sizes in the title bar and the taskbar
    except Exception:
        pass
