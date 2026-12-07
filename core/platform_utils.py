"""Small cross-platform helpers (Windows, Linux, macOS; source and frozen builds)."""
from __future__ import annotations

import os
import platform
import subprocess
import sys
import webbrowser
from pathlib import Path


def is_frozen() -> bool:
    """True when running from a PyInstaller bundle."""
    return bool(getattr(sys, "frozen", False))


def project_root() -> Path:
    """Folder that holds the bundled data files (LICENSE, INSTALL.md, installer/ ...)."""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parents[1]


def resource_path(*parts: str) -> Path:
    return project_root().joinpath(*parts)


def read_resource_text(name: str, fallback: str = "") -> str:
    """Read a bundled text file (utf-8, BOM tolerated); return *fallback* if missing."""
    try:
        return resource_path(name).read_text(encoding="utf-8-sig")
    except Exception:
        return fallback


def os_label() -> str:
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def open_path(path: str | os.PathLike) -> bool:
    """Open a file or folder with the system's default application."""
    p = str(path)
    try:
        if sys.platform.startswith("win"):
            os.startfile(p)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", p])
        else:
            subprocess.Popen(["xdg-open", p])
        return True
    except Exception:
        return False


def open_url(url: str) -> bool:
    try:
        return bool(webbrowser.open(url))
    except Exception:
        return False


def mono_font() -> str:
    """A fixed-width font that exists on the current system."""
    return {"windows": "Consolas", "macos": "Menlo"}.get(os_label(), "DejaVu Sans Mono")


def ui_font() -> str:
    return {"windows": "Segoe UI", "macos": "Helvetica Neue"}.get(os_label(), "DejaVu Sans")


def system_info() -> str:
    """Multi-line text for bug reports."""
    from core.version import __version__

    lines = [
        f"MLIP Studio Next {__version__}" + (" (installed build)" if is_frozen() else " (source)"),
        f"Python {platform.python_version()} ({platform.architecture()[0]})",
        f"OS: {platform.platform()}",
    ]
    try:
        import tkinter

        lines.append(f"Tk {tkinter.TkVersion}")
    except Exception:
        lines.append("Tk: not available")
    try:
        from core.env_registry import ENV_KEYS, resolve_env_python

        for key in ENV_KEYS:
            if key == "gui":
                continue
            exe = resolve_env_python(key)
            lines.append(f"env {key}: {'OK' if exe.exists() else 'missing'}  {exe}")
    except Exception as exc:  # pragma: no cover
        lines.append(f"envs: {exc}")
    return "\n".join(lines)
