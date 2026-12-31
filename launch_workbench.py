import os
import sys
import tkinter as tk
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Installed (frozen) build: the program folder may be read-only, so projects and state
# files go to the user's home folder unless MLIP_STUDIO_ROOT says otherwise.
if getattr(sys, "frozen", False) and not os.environ.get("MLIP_STUDIO_ROOT"):
    _root = Path.home() / "MLIP Studio Next"
    try:
        _root.mkdir(parents=True, exist_ok=True)
        os.environ["MLIP_STUDIO_ROOT"] = str(_root)
    except OSError:
        pass

from ui.workbench.workbench_window import MaterialsWorkbenchApp


def _model_arg() -> str | None:
    argv = sys.argv[1:]
    if "--model" in argv and argv.index("--model") + 1 < len(argv):
        return argv[argv.index("--model") + 1]
    return None


def _use_model(app, path: str) -> None:
    """Selects a model file fine-tuned in Active Learning (MACE .model or SevenNet .pth) as the user's own model."""
    p = Path(path).expanduser()
    if not p.exists():
        return
    panel = app.compute_panel
    panel.model_opts["custom_type"] = "sevenn" if p.suffix.lower() == ".pth" else "mace"
    panel.model_opts["custom_path"] = str(p)
    panel.select_model("Custom:file")


def _load_sample(app) -> None:
    """Writes the sample anatase structure into the project's Structures folder and loads it."""
    try:
        app.load_sample_structure()
    except Exception:
        pass


def main() -> None:
    if "--bundletest" in sys.argv[1:]:                         # used by the release workflow on the built program
        from core.bundle_test import run

        sys.exit(run())
    from core.app_icon import set_taskbar_identity
    from core.start_menu import parse_start_args

    set_taskbar_identity()
    args = parse_start_args(sys.argv[1:])
    model = _model_arg()
    project_dir = args["project"]
    if args["start"]:
        # One door to both windows: the start screen starts Active Learning itself, or says to open the Workbench.
        from ui.start_window import run_start_screen

        choice = run_start_screen()
        if not choice or choice.get("action") != "workbench":
            return
        project_dir = choice.get("project") or project_dir
    first = True
    # Switching project closes the window and opens it again with the chosen project.
    while True:
        root = tk.Tk()
        root._mlip_startup_checks = first          # the update question / check, once per start (stage 9)
        app = MaterialsWorkbenchApp(root, project_dir=project_dir, ask_first_project=first)
        sample_env = os.environ.get("MLIP_SAMPLE_CIF", "")
        if sample_env and first:
            sample = Path(sample_env).expanduser()
            if sample.exists():
                try:
                    app.load_structure(str(sample))
                except Exception:
                    pass
        elif args["sample"] and first:
            root.after(200, lambda: _load_sample(app))
        if model and first:
            try:
                root.after(300, lambda: _use_model(app, model))
            except Exception:
                pass
        try:
            if hasattr(app, "refresh_v1_ready_widgets"):
                root.after(150, app.refresh_v1_ready_widgets)
                root.after(600, app.refresh_v1_ready_widgets)
        except Exception:
            pass
        root.mainloop()
        first = False
        project_dir = getattr(root, "_next_project", None)
        if not project_dir:
            break


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):                                # a Windows console (cp1254) cannot show R̂ or ≈: "?" instead of a failed step
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(errors="replace")
    main()
