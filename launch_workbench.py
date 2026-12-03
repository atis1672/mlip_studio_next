import os
import sys
import tkinter as tk
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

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
