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
    """Selects a MACE model file (for example one fine-tuned in Active Learning) as the user's own model."""
    p = Path(path).expanduser()
    if not p.exists():
        return
    panel = app.compute_panel
    panel.model_opts["custom_type"] = "mace"
    panel.model_opts["custom_path"] = str(p)
    panel.select_model("Custom:file")


def main() -> None:
    model = _model_arg()
    # Switching project closes the window and opens it again with the chosen project.
    project_dir = None
    while True:
        root = tk.Tk()
        app = MaterialsWorkbenchApp(root, project_dir=project_dir)
        sample_env = os.environ.get("MLIP_SAMPLE_CIF", "")
        if sample_env and project_dir is None:
            sample = Path(sample_env).expanduser()
            if sample.exists():
                try:
                    app.load_structure(str(sample))
                except Exception:
                    pass
        if model and project_dir is None:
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
        project_dir = getattr(root, "_next_project", None)
        if not project_dir:
            break


if __name__ == "__main__":
    main()
