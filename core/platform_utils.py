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
        f"MLIP Active Learning Studio {__version__}" + (" (installed build)" if is_frozen() else " (source)"),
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


def active_learning_command() -> list[str]:
    """Command that starts MLIP Active Learning Studio next to this program.

    Installed build: the second executable in the same folder. Source checkout: launch_active_learning.py run with the
    Python that runs this program (pythonw on Windows, so that no console window opens).
    Raises FileNotFoundError with a plain message when it cannot be found.
    """
    if is_frozen():
        folder = Path(sys.executable).resolve().parent
        name = "MLIP Active Learning Studio" + (".exe" if sys.platform.startswith("win") else "")
        exe = folder / name
        if not exe.exists():
            raise FileNotFoundError(f"MLIP Active Learning Studio was not found next to this program: {exe}")
        return [str(exe)]
    script = Path(__file__).resolve().parents[1] / "launch_active_learning.py"
    if not script.exists():
        raise FileNotFoundError(f"launch_active_learning.py was not found: {script}")
    py = Path(sys.executable)
    if sys.platform.startswith("win") and py.name.lower() == "python.exe" and (py.parent / "pythonw.exe").exists():
        py = py.parent / "pythonw.exe"
    return [str(py), str(script)]


def open_active_learning(project=None, demo: bool = False) -> subprocess.Popen:
    """Start MLIP Active Learning Studio as a separate program (it keeps running when this one closes).
    With ``project`` (a folder) the window opens that Active Learning project; with ``demo`` it starts the example
    project (no model environment and no CASTEP needed)."""
    cmd = active_learning_command()
    run_dir = Path(cmd[-1]).resolve().parent
    if project:
        cmd = cmd + ["--project", str(project)]
    elif demo:
        cmd = cmd + ["--demo"]
    flags = 0
    if sys.platform.startswith("win"):
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    return subprocess.Popen(cmd, cwd=str(run_dir), creationflags=flags,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            close_fds=True)


LABS = {"particle": ("Particle Lab", "launch_particle_lab.py"), "optics": ("Optics Lab", "launch_optics_lab.py")}


def lab_command(lab: str) -> list[str]:
    """Command that starts a laboratory window next to this program (same rules as ``active_learning_command``)."""
    name, launcher = LABS[lab]
    if is_frozen():
        exe = Path(sys.executable).resolve().parent / (name + (".exe" if sys.platform.startswith("win") else ""))
        if not exe.exists():
            raise FileNotFoundError(f"{name} was not found next to this program: {exe}")
        return [str(exe)]
    script = Path(__file__).resolve().parents[1] / launcher
    if not script.exists():
        raise FileNotFoundError(f"{launcher} was not found: {script}")
    py = Path(sys.executable)
    if sys.platform.startswith("win") and py.name.lower() == "python.exe" and (py.parent / "pythonw.exe").exists():
        py = py.parent / "pythonw.exe"
    return [str(py), str(script)]


def open_lab(lab: str, page: str | None = None) -> subprocess.Popen:
    """Start a laboratory as a separate program. particle: nuclear, matter, events, ring, crystal; optics: beam, polar, waves,
    film, laser, shg, photon."""
    cmd = lab_command(lab)
    run_dir = Path(cmd[-1]).resolve().parent
    if page:
        cmd = cmd + ["--page", page]
    flags = 0
    if sys.platform.startswith("win"):
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    return subprocess.Popen(cmd, cwd=str(run_dir), creationflags=flags, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, close_fds=True)


def workbench_command() -> list[str]:
    """Command that starts MLIP Workbench next to this program (same rules as ``active_learning_command``)."""
    if is_frozen():
        folder = Path(sys.executable).resolve().parent
        name = "MLIP Workbench" + (".exe" if sys.platform.startswith("win") else "")
        exe = folder / name
        if not exe.exists():
            raise FileNotFoundError(f"MLIP Workbench was not found next to this program: {exe}")
        return [str(exe)]
    script = Path(__file__).resolve().parents[1] / "launch_workbench.py"
    if not script.exists():
        raise FileNotFoundError(f"launch_workbench.py was not found: {script}")
    py = Path(sys.executable)
    if sys.platform.startswith("win") and py.name.lower() == "python.exe" and (py.parent / "pythonw.exe").exists():
        py = py.parent / "pythonw.exe"
    return [str(py), str(script)]


def open_workbench(model=None) -> subprocess.Popen:
    """Start MLIP Workbench as a separate program. With ``model`` (a MACE .model file) it opens with that file selected
    as the user's own model."""
    cmd = workbench_command()
    run_dir = Path(cmd[-1]).resolve().parent
    if model:
        cmd = cmd + ["--model", str(model)]
    flags = 0
    if sys.platform.startswith("win"):
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    return subprocess.Popen(cmd, cwd=str(run_dir), creationflags=flags,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            close_fds=True)
