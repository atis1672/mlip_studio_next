"""Window icon shared by all MLIP Active Learning Studio windows (Workbench, Active Learning, Vertical Studio)."""
from __future__ import annotations

import sys
from pathlib import Path


def icon_path() -> Path:
    """assets/app_icon.png in the source tree or, in the installed build, next to the program."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "assets" / "app_icon.png"


def apply_app_icon(root) -> None:
    """Give a Tk window the program icon. A missing file or an old Tk is not an error."""
    try:
        import tkinter as tk

        p = icon_path()
        if p.exists():
            img = tk.PhotoImage(file=str(p))
            root.iconphoto(True, img)
            root._app_icon_ref = img  # Tk drops the image if nothing keeps a reference
    except Exception:
        pass
