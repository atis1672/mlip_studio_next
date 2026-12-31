import os
import sys
import tkinter as tk
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.main_window import MlStudioMainWindow


def main() -> None:
    from core.app_icon import set_taskbar_identity

    set_taskbar_identity()
    root = tk.Tk()
    root.title("MLIP Vertical Studio")
    app = MlStudioMainWindow(root)
    sample = Path(os.environ.get("MLIP_SAMPLE_CIF", "")).expanduser() if os.environ.get("MLIP_SAMPLE_CIF") else (Path.home() / "mlip_projects" / "TiO2_Anatase_12atom.cif")
    if sample.exists() and hasattr(app, "load_structure_file"):
        try:
            app.load_structure_file(str(sample))
        except Exception:
            pass
    root.mainloop()


if __name__ == "__main__":
    main()
