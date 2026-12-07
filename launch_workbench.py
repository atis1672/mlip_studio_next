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


def main() -> None:
    root = tk.Tk()
    app = MaterialsWorkbenchApp(root)
    sample = Path(os.environ.get("MLIP_SAMPLE_CIF", "")).expanduser() if os.environ.get("MLIP_SAMPLE_CIF") else (Path.home() / "mlip_projects" / "TiO2_Anatase_12atom.cif")
    if sample.exists():
        try:
            app.load_structure(str(sample))
        except Exception:
            pass
    try:
        if hasattr(app, "refresh_v1_ready_widgets"):
            root.after(150, app.refresh_v1_ready_widgets)
            root.after(600, app.refresh_v1_ready_widgets)
    except Exception:
        pass
    root.mainloop()


if __name__ == "__main__":
    main()
